import os
import shutil
import json
import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from agent.orchestrator import get_pipeline_status, get_pipeline_metrics, run_pipeline, run_pipeline_streaming


class Prompt(BaseModel):
    idea: str
    improve: bool = False


class OptimizeRequest(BaseModel):
    idea: str


class FixRequest(BaseModel):
    code: str
    error: str = ""


class ExplainRequest(BaseModel):
    code: str
    language: str = "Python"


class DeployRequest(BaseModel):
    project_name: str = "autogenesis-project"
    target: Literal["vercel", "docker"] = "vercel"
    project_path: str = "output"
    image_name: str = "autogenesis-generated:latest"
    push_image: bool = False


class FeedbackRequest(BaseModel):
    idea: str
    code: str
    rating: int = Field(ge=1, le=5)
    provider: str = ""
    generated_files: list[str] = []
    auto_train: bool = True
    user_issues: str = ""


class KestraSummaryRequest(BaseModel):
    memory_path: str = "storage/memory.json"
    reason: str = "manual"


class PreviewRequest(BaseModel):
    project_path: str = "output"


LOGGER = logging.getLogger("autogenesis.api")
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

_STARTUP_TIME = time.time()


def _log_startup_state() -> None:
    groq = os.getenv("GROQ_API_KEY")
    gemini = os.getenv("GEMINI_API_KEY")
    ccapi = os.getenv("CCAPI_API_KEY")
    mock = os.getenv("MOCK_MODE")
    LOGGER.info("Autogenesis backend starting")
    LOGGER.info("GEMINI_KEY=%s", "[FOUND]" if gemini else "[MISSING]")
    LOGGER.info("GROQ_KEY=%s", "[FOUND]" if groq else "[MISSING]")
    LOGGER.info("CCAPI_KEY=%s", "[FOUND]" if ccapi else "[MISSING]")
    LOGGER.info("MOCK_MODE=%s", mock)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _log_startup_state()
    yield
    LOGGER.info("Autogenesis backend shutdown complete")


app = FastAPI(lifespan=lifespan)


def _parse_csv_env(var_name: str, default: str) -> list[str]:
    raw = os.getenv(var_name, default)
    values = [part.strip() for part in raw.split(",") if part.strip()]
    # Never allow wildcard origins when credentials are enabled.
    return [item for item in values if item != "*"]


def _bool_env(var_name: str, default: bool = False) -> bool:
    value = os.getenv(var_name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


cors_origins = _parse_csv_env(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
)
if not cors_origins:
    cors_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

allowed_hosts = _parse_csv_env("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver")
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=allowed_hosts,
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if _bool_env("ENABLE_HSTS", default=False):
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=63072000; includeSubDomains; preload",
        )
    return response


# ---------------------------------------------------------------------------
# Request Timing Middleware
# ---------------------------------------------------------------------------
_request_counter = 0
_request_timings: list[float] = []


@app.middleware("http")
async def request_timing_middleware(request, call_next):
    global _request_counter
    _request_counter += 1
    start = time.monotonic()
    response = await call_next(request)
    elapsed_ms = (time.monotonic() - start) * 1000
    _request_timings.append(elapsed_ms)
    if len(_request_timings) > 1000:
        _request_timings.pop(0)
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.1f}"
    return response


# ---------------------------------------------------------------------------
# Rate Limiting Middleware
# ---------------------------------------------------------------------------
_rate_limit_store: dict[str, list[float]] = defaultdict(list)


@app.middleware("http")
async def rate_limit_middleware(request, call_next):
    try:
        limit_per_minute = int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "0"))
    except Exception:
        limit_per_minute = 0

    if limit_per_minute <= 0:
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = _rate_limit_store[client_ip]
    # Prune old entries
    _rate_limit_store[client_ip] = [t for t in window if now - t < 60]
    window = _rate_limit_store[client_ip]

    if len(window) >= limit_per_minute:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Try again later."},
        )
    window.append(now)
    return await call_next(request)


# ---------------------------------------------------------------------------
# Auth Middleware Helper
# ---------------------------------------------------------------------------
def _check_api_auth(request: Request) -> None:
    """Check API auth token for sensitive endpoints."""
    api_token = os.getenv("API_AUTH_TOKEN", "").strip()
    if not api_token:
        return  # Auth not configured, allow all

    # Skip auth for safe endpoints
    safe_paths = {"/", "/ping", "/status", "/templates", "/memory", "/intelligence",
                  "/skills", "/run", "/run-stream", "/export", "/explain", "/optimize",
                  "/fix", "/feedback", "/feedback/stats", "/preview/status", "/metrics"}
    if request.url.path in safe_paths:
        return

    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    if token != api_token:
        x_token = request.headers.get("X-API-Token", "").strip()
        if x_token != api_token:
            raise HTTPException(status_code=401, detail="Unauthorized: invalid or missing API token")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    LOGGER.warning("HTTPException %s %s -> %s", request.method, request.url.path, exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    trace_id = uuid4().hex[:12]
    LOGGER.exception(
        "Unhandled exception trace_id=%s method=%s path=%s",
        trace_id,
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "trace_id": trace_id},
    )


def _validated_idea(idea: str) -> str:
    normalized = (idea or "").strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="idea must not be empty")
    if len(normalized) > 20000:
        raise HTTPException(status_code=400, detail="idea is too long")
    return normalized


def _resolve_project_path(path_value: str) -> Path:
    raw = Path((path_value or "").strip())
    if not str(raw):
        raise HTTPException(status_code=400, detail="project_path is required")

    resolved = (Path.cwd() / raw).resolve() if not raw.is_absolute() else raw.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise HTTPException(status_code=400, detail=f"Project path does not exist: {path_value}")

    if not _bool_env("ALLOW_DEPLOY_EXTERNAL_PATHS", default=False):
        root = Path.cwd().resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"project_path must be within backend working directory: {root}",
            )
    return resolved


@app.get("/")
async def root():
    return {
        "status": "Autogenesis Backend Running",
        "endpoints": ["/run", "/run-stream", "/export", "/templates", "/ping", "/metrics", "/status"],
    }


@app.get("/metrics")
async def get_metrics():
    """Observability endpoint — provider telemetry, pipeline metrics, request stats."""
    from agent.provider_telemetry import get_telemetry_summary, get_provider_latency_stats

    pipeline_metrics = get_pipeline_metrics()
    telemetry = get_telemetry_summary()
    latency_stats = get_provider_latency_stats()

    avg_req_time = round(sum(_request_timings) / max(1, len(_request_timings)), 1) if _request_timings else 0

    return {
        "provider_telemetry": telemetry,
        "provider_latency_stats": latency_stats,
        "pipeline": pipeline_metrics,
        "requests": {
            "total_requests": _request_counter,
            "avg_response_time_ms": avg_req_time,
            "recent_samples": len(_request_timings),
        },
        "system": {
            "uptime_seconds": round(time.time() - _STARTUP_TIME, 1),
        },
    }


@app.get("/templates")
async def get_templates():
    from agent.templates import get_templates

    return get_templates()


@app.get("/memory")
async def get_memory():
    from agent.memory import get_memory_history

    return get_memory_history()


@app.post("/run")
async def run(prompt: Prompt):
    idea = _validated_idea(prompt.idea)
    LOGGER.info("Run request improve=%s idea_len=%s", prompt.improve, len(idea))
    result = run_pipeline(idea, improve_mode=prompt.improve)
    return {"result": result}


@app.post("/run-stream")
async def run_stream(prompt: Prompt):
    idea = _validated_idea(prompt.idea)
    LOGGER.info("Run-stream request improve=%s idea_len=%s", prompt.improve, len(idea))

    def generate():
        try:
            for update in run_pipeline_streaming(idea, improve_mode=prompt.improve):
                yield f"data: {update}\n\n"
        except Exception as exc:
            LOGGER.exception("run-stream failed")
            payload = {
                "step": "error",
                "message": f"Pipeline execution failed: {exc}",
                "percent": 100,
                "data": {},
            }
            yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/export")
async def export_project():
    output_dir = "output"
    if not os.path.exists(output_dir):
        return {"error": "No project generated yet."}

    try:
        shutil.make_archive("project", "zip", output_dir)
    except Exception as exc:
        LOGGER.exception("Failed to export project zip")
        raise HTTPException(status_code=500, detail=f"Failed to export project: {exc}")
    return FileResponse(
        "project.zip",
        media_type="application/zip",
        filename="autogenesis_project.zip",
    )


@app.get("/ping")
async def ping():
    return {"message": "pong"}


@app.get("/intelligence")
async def get_intelligence():
    from agent.intelligence import get_intelligence

    return get_intelligence()


@app.get("/skills")
async def get_skills():
    from agent.intelligence import get_intelligence
    from agent.skills import get_skill_tree_data

    intelligence = get_intelligence()
    return get_skill_tree_data(intelligence["level"])


@app.post("/optimize")
async def optimize_prompt(req: OptimizeRequest):
    from agent.agent import GenerationFailed, run_agent

    try:
        result = run_agent(req.idea, mode="optimize")
    except GenerationFailed as exc:
        raise HTTPException(status_code=502, detail=f"Prompt optimization failed: {exc}")
    return {"optimized_prompt": result.get("response", req.idea)}


@app.post("/fix")
async def auto_fix(req: FixRequest):
    from agent.capabilities import auto_fix_code

    try:
        return auto_fix_code(req.code, req.error)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Auto-fix failed: {exc}")


@app.get("/status")
async def get_status():
    from agent.agent import MOCK_MODE, USE_GEMINI, USE_GROQ, get_active_provider, is_rate_limited
    from agent.agents import get_agent_provider_map
    from agent.preview import get_preview_status

    pipeline = get_pipeline_status()
    return {
        "rate_limited": is_rate_limited(),
        "provider": get_active_provider(),
        "mock_mode": MOCK_MODE,
        "provider_map": get_agent_provider_map(),
        "pipeline": pipeline,
        "preview": get_preview_status(),
        "generation_mode": pipeline.get("generation_mode", ""),
        "files_generated": pipeline.get("files_generated", 0),
        "runtime_success": pipeline.get("runtime_success", False),
        "quality_score": pipeline.get("quality_score", 0.0),
        "env_check": {
            "GEMINI": bool(USE_GEMINI),
            "GROQ": bool(USE_GROQ),
        },
    }


@app.post("/explain")
async def explain_code(req: ExplainRequest):
    from agent.agent import GenerationFailed, run_agent

    prompt = f"""Explain this {req.language} code line by line in simple terms.
Be concise. Format as a list of explanations.

CODE:
{req.code}

Return JSON: {{"explanations": [{{"line": 1, "code": "...", "explanation": "..."}}]}}"""

    try:
        result = run_agent(prompt, mode="review")
    except GenerationFailed as exc:
        raise HTTPException(status_code=502, detail=f"Explain failed: {exc}")
    if "explanations" in result:
        return result

    lines = req.code.strip().split("\n")
    explanations = []
    for index, line in enumerate(lines[:10], 1):
        if line.strip():
            explanations.append(
                {
                    "line": index,
                    "code": line[:50],
                    "explanation": f"Line {index}: {line.strip()[:30]}...",
                }
            )
    return {"explanations": explanations}


@app.post("/preview/start")
async def preview_start(req: PreviewRequest):
    from agent.preview import start_preview

    resolved_project_path = _resolve_project_path(req.project_path)
    return start_preview(str(resolved_project_path))


@app.post("/preview/stop")
async def preview_stop():
    from agent.preview import stop_preview

    return stop_preview()


@app.get("/preview/status")
async def preview_status():
    from agent.preview import get_preview_status

    return get_preview_status()


@app.delete("/reset")
async def reset_demo(x_admin_token: str | None = Header(default=None)):
    admin_token = os.getenv("ADMIN_RESET_TOKEN", "").strip()
    if not admin_token:
        raise HTTPException(
            status_code=503,
            detail="Reset endpoint is disabled. Set ADMIN_RESET_TOKEN to enable.",
        )
    if x_admin_token != admin_token:
        raise HTTPException(status_code=401, detail="Unauthorized")

    deleted = []
    files_to_remove = [
        "storage/memory.json",
        "storage/memory_summary.json",
        "storage/intelligence.json",
        "storage/feedback.json",
        "storage/rlhf_meta.json",
        "storage/oumi_dataset.jsonl",
        "storage/kestra_runs.json",
    ]
    for path in files_to_remove:
        if os.path.exists(path):
            os.remove(path)
            deleted.append(path)

    if os.path.exists("output"):
        shutil.rmtree("output")
        deleted.append("output/")

    return {
        "success": True,
        "message": "Demo state reset successfully. Reload frontend to see 0% state.",
        "deleted": deleted,
    }


@app.post("/feedback")
async def submit_feedback(req: FeedbackRequest, background_tasks: BackgroundTasks):
    from agent.feedback import record_feedback, run_training_cycle

    LOGGER.info("Feedback request rating=%s files=%s", req.rating, len(req.generated_files))

    entry = record_feedback(
        idea=req.idea,
        code=req.code,
        rating=req.rating,
        provider=req.provider,
        generated_files=req.generated_files,
        user_issues=req.user_issues,
    )

    auto_train_enabled = _bool_env("RLHF_AUTO_TRAIN", default=True)
    try:
        min_feedback_for_train = int(os.getenv("RLHF_MIN_FEEDBACK_FOR_TRAIN", "10"))
    except Exception:
        min_feedback_for_train = 10

    scheduled = bool(req.auto_train and auto_train_enabled)
    if scheduled:
        background_tasks.add_task(run_training_cycle, min_feedback_for_train)

    return {
        "success": True,
        "feedback_id": entry["id"],
        "scheduled_training": scheduled,
        "min_feedback_for_train": min_feedback_for_train,
    }


@app.get("/feedback/stats")
async def feedback_stats():
    from agent.feedback import get_feedback_stats

    return get_feedback_stats()


@app.post("/deploy")
async def deploy_project(req: DeployRequest):
    from agent.deployer import build_docker_image, deploy_to_vercel

    resolved_project_path = _resolve_project_path(req.project_path)
    project_path = str(resolved_project_path)
    LOGGER.info("Deploy request target=%s project_path=%s", req.target, project_path)

    if req.target == "vercel":
        vercel_token = os.getenv("VERCEL_TOKEN", "").strip()
        interactive_allowed = _bool_env("VERCEL_ALLOW_INTERACTIVE", default=False)
        if not vercel_token and not interactive_allowed:
            raise HTTPException(
                status_code=400,
                detail="Missing VERCEL_TOKEN. Set VERCEL_ALLOW_INTERACTIVE=true to use CLI login mode.",
            )

        result = deploy_to_vercel(project_path=project_path, token=vercel_token)
        if not result.get("success"):
            raise HTTPException(status_code=502, detail=result.get("message", "Vercel deployment failed"))
        return {
            "success": True,
            "target": "vercel",
            "url": result.get("url"),
            "message": result.get("message", "Deployed"),
        }

    result = build_docker_image(
        project_path=project_path,
        image_name=req.image_name,
        push=req.push_image,
    )
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("message", "Docker build failed"))
    return {
        "success": True,
        "target": "docker",
        "image": result.get("image"),
        "message": result.get("message", "Docker build completed"),
    }


@app.post("/kestra/summarize")
async def kestra_summarize(req: KestraSummaryRequest):
    from agent.kestra import trigger_memory_summary

    result = trigger_memory_summary(memory_path=req.memory_path, reason=req.reason)
    if not result.get("success"):
        status_code = 503 if result.get("status") in {"disabled", "misconfigured"} else 502
        raise HTTPException(status_code=status_code, detail=result.get("message", "Failed to trigger Kestra workflow"))
    return result


@app.get("/kestra/status")
async def kestra_status(refresh: bool = Query(default=False)):
    from agent.kestra import fetch_execution, get_kestra_status

    status = get_kestra_status()
    if refresh:
        for run in status.get("runs", [])[:3]:
            execution_id = str(run.get("execution_id", "")).strip()
            if execution_id:
                fetch_execution(execution_id)
        status = get_kestra_status()
    return status


# ---------------------------------------------------------------------------
# Document Ingestion Engine
# ---------------------------------------------------------------------------


from fastapi import UploadFile, File

@app.post("/ingest")
async def ingest_document(file: UploadFile = File(...)):
    """
    Ingest a document (PDF, PNG, JPG, TXT) and stream parsing progress via SSE.
    """
    from agent.ingestion.document_loader import ingest_stream

    # Read the file content immediately before the request finishes
    # FastApi StreamingResponse closes the file object if we try to read it lazily
    content = await file.read()
    filename = file.filename

    async def event_generator():
        try:
            async for event in ingest_stream(content, filename):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            LOGGER.exception("Ingest stream failed")
            payload = {
                "step": "error",
                "message": f"Ingestion failed: {e}",
                "data": {}
            }
            yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Resume Signal Engine
# ---------------------------------------------------------------------------


class SignalRequest(BaseModel):
    project_path: str = "output"


@app.post("/signals/generate")
async def generate_signals(req: SignalRequest):
    """Generate resume signal artifacts for an existing project."""
    from agent.resume_signal import generate_resume_signals
    from agent.memory import read_memory

    project_path = _resolve_project_path(req.project_path)

    # Load latest memory entry as the result context
    memory = read_memory()
    if not memory:
        raise HTTPException(status_code=404, detail="No generation history found. Generate a project first.")

    latest = memory[-1] if isinstance(memory, list) else memory
    if not latest.get("all_code"):
        raise HTTPException(status_code=404, detail="No generated code found in memory.")

    signals = generate_resume_signals(latest, str(project_path))
    return signals


@app.get("/signals/latest")
async def get_latest_signals():
    """Get the most recently generated signal artifacts."""
    artifacts_dir = Path("output/artifacts")
    if not artifacts_dir.exists():
        raise HTTPException(status_code=404, detail="No signal artifacts found. Generate a project first.")

    artifacts = {}
    for f in artifacts_dir.iterdir():
        if f.is_file():
            try:
                content = f.read_text(encoding="utf-8")
                key = f.stem
                if f.suffix == ".json":
                    try:
                        artifacts[key] = json.loads(content)
                    except json.JSONDecodeError:
                        artifacts[key] = content
                else:
                    artifacts[key] = content
            except OSError:
                continue

    if not artifacts:
        raise HTTPException(status_code=404, detail="No signal artifacts found.")

    return {
        "success": True,
        "artifacts": artifacts,
        "files": [f.name for f in artifacts_dir.iterdir() if f.is_file()],
    }

