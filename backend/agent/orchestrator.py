"""
Top-tier orchestrator with multi-pass quality-gated generation.

Enhancements:
- Per-file fix iteration (feeds review issues back to coder)
- Per-phase timing metrics
- Sandbox execution integration
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from copy import deepcopy

from .agent import GenerationFailed, get_last_provider_used
from .agents import ArchitectAgent, CoderAgent, DevOpsAgent, ReviewerAgent, get_agent_provider_map
from .coder import fix_code
from .feedback import get_adapter_inference_context
from .intelligence import add_project_xp, get_intelligence
from .intent import analyze_intent, MODE_SIMPLE, MODE_PRODUCTION
from .memory import get_learning_context, save_memory
from .quality_gate import evaluate_quality_gate
from .validators import (
    validate_dockerfile_content,
    validate_plan_schema,
    validate_test_content,
    validate_yaml_content,
)


LOGGER = logging.getLogger("autogenesis.orchestrator")

_LAST_RUN_LOCK = threading.Lock()
_LAST_RUN_STATUS = {
    "running": False,
    "attempt": 0,
    "max_attempts": 0,
    "quality_score": 0.0,
    "quality_threshold": 0.0,
    "provider_map": {},
    "retry_reason": "",
    "top_tier_mode": False,
    "last_error": "",
    "generation_mode": "",
    "files_generated": 0,
    "runtime_success": False,
}

# Pipeline-level metrics (reset per run)
_pipeline_metrics: dict = {}


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except Exception:
        value = default
    return max(minimum, value)


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except Exception:
        return default


def _update_last_run_status(update: dict) -> None:
    with _LAST_RUN_LOCK:
        _LAST_RUN_STATUS.update(update)


def get_pipeline_status() -> dict:
    with _LAST_RUN_LOCK:
        return dict(_LAST_RUN_STATUS)


def _safe_write(path: str, content: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def _build_artifact_with_retry(
    *,
    name: str,
    build_fn,
    validate_fn,
    max_attempts: int = 3,
) -> tuple[dict, dict | None]:
    last_reason = ""
    artifact = {}
    for attempt in range(1, max_attempts + 1):
        artifact = build_fn()
        is_valid, reason = validate_fn(artifact)
        if is_valid:
            artifact["_validation"] = {"valid": True, "attempts": attempt}
            return artifact, None
        last_reason = reason

    issue = {
        "artifact": name,
        "error": last_reason or "validation_failed",
        "attempts": max_attempts,
    }
    fallback_artifact = {
        "path": artifact.get("path", name),
        "content": "",
        "type": artifact.get("type", name),
        "_validation": {"valid": False, "attempts": max_attempts, "error": last_reason},
    }
    return fallback_artifact, issue


def run_pipeline_streaming(idea: str, auto_deploy: bool = False, improve_mode: bool = False):
    """Generator yielding structured SSE progress updates."""
    global _pipeline_metrics
    pipeline_start = time.monotonic()
    _pipeline_metrics = {
        "pipeline_start": time.time(),
        "phase_timings": {},
        "total_generation_ms": 0,
        "total_attempts": 0,
        "files_fixed_in_loop": 0,
    }

    def progress(step: str, message: str, percent: int, data: dict | None = None):
        return json.dumps(
            {
                "step": step,
                "message": message,
                "percent": max(0, min(100, percent)),
                "data": data or {},
            }
        )

    top_tier_mode = _bool_env("TOP_TIER_MODE", default=False)
    max_attempts = _int_env("TOP_TIER_MAX_ATTEMPTS", default=3 if top_tier_mode else 1, minimum=1)
    quality_threshold = _float_env("TOP_TIER_QUALITY_THRESHOLD", 0.85)
    artifact_retry_attempts = _int_env("TOP_TIER_ARTIFACT_RETRIES", default=2, minimum=1)

    provider_map = get_agent_provider_map()
    intel_start = get_intelligence()
    mode_label = "TOP-TIER" if top_tier_mode else "standard"
    pipeline_start_time = time.time()

    _update_last_run_status(
        {
            "running": True,
            "attempt": 0,
            "max_attempts": max_attempts,
            "quality_score": 0.0,
            "quality_threshold": quality_threshold,
            "provider_map": provider_map,
            "retry_reason": "",
            "top_tier_mode": top_tier_mode,
            "last_error": "",
            "generation_mode": "",
            "files_generated": 0,
            "runtime_success": False,
        }
    )

    yield progress(
        "start",
        f"Starting {mode_label} build... (Level {intel_start['level']}%)",
        3,
        {
            "intelligence": intel_start,
            "top_tier_mode": top_tier_mode,
            "max_attempts": max_attempts,
            "provider_map": provider_map,
        },
    )

    output_dir = "output"
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    yield progress("learning", "Building learning context...", 5)
    learning_context = get_learning_context(idea)
    adapter_context = get_adapter_inference_context()
    if adapter_context:
        learning_context = (learning_context + "\n\n" + adapter_context).strip()
    learned = bool(learning_context)

    # ── Intent Analysis (new first stage) ─────────────────────────
    intent = analyze_intent(idea)
    generation_mode = intent["generation_mode"]
    LOGGER.info("intent analysis: mode=%s type=%s confidence=%.2f", generation_mode, intent["project_type"], intent["confidence"])

    yield progress("intent", f"Detected {intent['complexity']} {intent['project_type']} project", 8, {
        "agent": "intent_analyzer",
        "generation_mode": generation_mode,
        "intent": intent,
    })

    _update_last_run_status({"generation_mode": generation_mode})

    # ── Low-confidence clarification event ───────────────────────
    if intent.get("needs_clarification"):
        yield progress("needs_clarification", 
            f"Low confidence ({intent['confidence']:.0%}) in classifying this prompt. Consider rephrasing for better results.",
            8, {
                "type": "needs_clarification",
                "confidence": intent["confidence"],
                "detected_mode": generation_mode,
                "intent": intent,
            })

    # ── Complexity warning for production ───────────────────────
    if generation_mode == MODE_PRODUCTION:
        yield progress("complexity_warning",
            "This project requires backend infrastructure and production architecture.",
            9, {
                "type": "complexity_warning",
                "message": "This project requires backend and infrastructure. Generation will include Docker, CI/CD, and deployment configs.",
                "generation_mode": generation_mode,
                "requires_backend": intent.get("requires_backend", False),
                "requires_infra": intent.get("requires_infra", False),
            })

    # ── SIMPLE mode: single-pass, no retries ─────────────────────
    if generation_mode == MODE_SIMPLE:
        max_attempts = 1
        quality_threshold = min(quality_threshold, 0.70)
    elif generation_mode != MODE_PRODUCTION:
        quality_threshold = min(quality_threshold, 0.80)

    architect = ArchitectAgent()
    coder = CoderAgent()
    reviewer = ReviewerAgent()
    devops = DevOpsAgent()

    attempt_summaries: list[dict] = []
    pending_plan: dict | None = None
    best_attempt_payload: dict | None = None
    best_quality_score = -1.0

    for attempt in range(1, max_attempts + 1):
        _update_last_run_status({"attempt": attempt, "retry_reason": ""})
        yield progress(
            "attempt",
            f"Attempt {attempt}/{max_attempts} started",
            6 + int(((attempt - 1) / max_attempts) * 10),
            {
                "attempt": attempt,
                "max_attempts": max_attempts,
                "provider_map": provider_map,
            },
        )
        LOGGER.info(
            "top-tier attempt=%s/%s improve=%s provider_map=%s",
            attempt,
            max_attempts,
            improve_mode,
            provider_map,
        )

        attempt_generated_files: dict[str, str] = {}
        languages_used = set()
        artifact_validation_issues: list[dict] = []
        stage_providers: dict[str, str] = {}
        review = {}
        quality_gate = {}
        plan = {}

        try:
            if pending_plan and isinstance(pending_plan.get("files"), list) and pending_plan.get("files"):
                plan = pending_plan
                pending_plan = None
            else:
                plan = architect.build_plan(
                    idea=idea,
                    improve_mode=improve_mode or attempt > 1,
                    learning_context=learning_context,
                    generation_mode=generation_mode,
                )
                stage_providers["architect"] = get_last_provider_used() or getattr(architect, "provider", provider_map.get("architect", "unknown"))

            yield progress("plan", f"[Architect Agent] Plan received — {len(plan.get('files', []))} files designed", 14, {
                "attempt": attempt,
                "agent": "architect",
                "provider": stage_providers.get("architect", "gemini"),
                "files_planned": len(plan.get("files", [])),
            })

            plan_ok, plan_reason = validate_plan_schema(plan)
            if not plan_ok:
                raise GenerationFailed(f"Plan schema invalid: {plan_reason}")

            files_to_generate = plan.get("files", [])
            if not files_to_generate:
                raise GenerationFailed("Plan returned zero files")

            for index, file_info in enumerate(files_to_generate, 1):
                file_path = file_info.get("path", f"file_{index}.txt")
                file_desc = file_info.get("description", "")
                file_lang = file_info.get("language", "Text")
                languages_used.add(file_lang)
                phase_percent = 15 + int((index / max(1, len(files_to_generate))) * 35)
                yield progress(
                    "coding",
                    f"[Coder Agent] Writing {file_path} ({index}/{len(files_to_generate)})",
                    phase_percent,
                    {"attempt": attempt, "file": file_path, "agent": "coder", "provider": getattr(coder, 'provider', 'gemini'), "file_index": index, "total_files": len(files_to_generate)},
                )
                other_files = [f.get("path", "") for f in files_to_generate if f.get("path") != file_path]
                try:
                    code = coder.build_file(
                        idea=idea,
                        file_path=file_path,
                        file_desc=file_desc,
                        file_lang=file_lang,
                        other_files=other_files,
                        improve_mode=improve_mode or attempt > 1,
                        learning_context=learning_context,
                        generation_mode=generation_mode,
                    )
                except GenerationFailed as gen_exc:
                    # Handle file-type policy rejections gracefully (skip file)
                    if "not allowed in" in str(gen_exc):
                        LOGGER.warning("Skipping file %s: %s", file_path, gen_exc)
                        continue
                    raise
                stage_providers["coder"] = get_last_provider_used() or getattr(coder, "provider", provider_map.get("coder", "unknown"))
                if not (code or "").strip():
                    raise GenerationFailed(f"Empty code generated for {file_path}")
                attempt_generated_files[file_path] = code
                _safe_write(os.path.join(output_dir, file_path), code)

            candidates = [f for f in attempt_generated_files.keys() if f.endswith(('.py', '.js', '.ts', '.jsx', '.tsx'))]
            main_file = candidates[0] if candidates else list(attempt_generated_files.keys())[0]
            main_code = attempt_generated_files[main_file]

            # ── Conditional artifact generation based on mode ────
            project_type = "python" if any("Python" in lang for lang in languages_used) else "javascript"
            test_result = {}
            cicd_result = {}
            docker_result = {}

            if generation_mode != MODE_SIMPLE:
                yield progress("testing", f"[DevOps Agent] Generating unit tests...", 55, {"attempt": attempt, "agent": "devops", "task": "unit_tests"})
                test_result, test_issue = _build_artifact_with_retry(
                    name="tests",
                    build_fn=lambda: devops.build_tests(main_code, main_file),
                    validate_fn=lambda artifact: validate_test_content(
                        artifact.get("path", ""),
                        artifact.get("content", ""),
                    ),
                    max_attempts=artifact_retry_attempts,
                )
                stage_providers["devops_tests"] = get_last_provider_used() or getattr(devops, "provider", provider_map.get("devops", "unknown"))
                if test_issue:
                    artifact_validation_issues.append(test_issue)
                if test_result.get("content"):
                    test_path = test_result["path"]
                    attempt_generated_files[test_path] = test_result["content"]
                    _safe_write(os.path.join(output_dir, test_path), test_result["content"])

                yield progress("cicd", f"[DevOps Agent] Generating CI/CD pipeline...", 65, {"attempt": attempt, "agent": "devops", "task": "cicd"})
                cicd_result, cicd_issue = _build_artifact_with_retry(
                    name="cicd",
                    build_fn=lambda: devops.build_cicd(project_type, list(attempt_generated_files.keys())),
                    validate_fn=lambda artifact: validate_yaml_content(artifact.get("content", "")),
                    max_attempts=artifact_retry_attempts,
                )
                stage_providers["devops_cicd"] = get_last_provider_used() or getattr(devops, "provider", provider_map.get("devops", "unknown"))
                if cicd_issue:
                    artifact_validation_issues.append(cicd_issue)
                if cicd_result.get("content"):
                    cicd_path = cicd_result["path"]
                    attempt_generated_files[cicd_path] = cicd_result["content"]
                    _safe_write(os.path.join(output_dir, cicd_path), cicd_result["content"])

                yield progress("deploy", f"[DevOps Agent] Generating Dockerfile...", 75, {"attempt": attempt, "agent": "devops", "task": "dockerfile"})
                docker_result, docker_issue = _build_artifact_with_retry(
                    name="dockerfile",
                    build_fn=lambda: devops.build_dockerfile(project_type, list(attempt_generated_files.keys())),
                    validate_fn=lambda artifact: validate_dockerfile_content(artifact.get("content", "")),
                    max_attempts=artifact_retry_attempts,
                )
                stage_providers["devops_docker"] = get_last_provider_used() or getattr(devops, "provider", provider_map.get("devops", "unknown"))
                if docker_issue:
                    artifact_validation_issues.append(docker_issue)
                if docker_result.get("content"):
                    attempt_generated_files["Dockerfile"] = docker_result["content"]
                    _safe_write(os.path.join(output_dir, "Dockerfile"), docker_result["content"])
            else:
                yield progress("skip_infra", f"[Simple Mode] Skipping tests, CI/CD, Dockerfile — not needed", 75, {
                    "agent": "intent_analyzer",
                    "generation_mode": generation_mode,
                    "skipped": ["tests", "cicd", "dockerfile"],
                })

            review_input = "\n\n".join(
                [f"// === {path} ===\n{content}" for path, content in attempt_generated_files.items()]
            )

            # ── Review step ──────────────────────────────────────────────
            # SIMPLE mode: skip slow LLM review, use fast static analysis
            if generation_mode == MODE_SIMPLE:
                from .reviewer import analyze_code_basic, normalize_review_result
                review = normalize_review_result(analyze_code_basic(review_input))
                stage_providers["reviewer"] = "static_analysis"
            else:
                review = reviewer.review(review_input, learning_context=learning_context, generation_mode=generation_mode)
                stage_providers["reviewer"] = get_last_provider_used() or getattr(reviewer, "provider", provider_map.get("reviewer", "unknown"))

            yield progress("review", f"[Reviewer Agent] Code reviewed — score: {review.get('score', 0)}", 85, {
                "attempt": attempt,
                "agent": "reviewer",
                "provider": stage_providers.get("reviewer", "gemini"),
                "review_score": review.get("score", 0),
                "issues_found": len(review.get("errors", review.get("issues", []))),
            })

            quality_gate = evaluate_quality_gate(
                output_dir=output_dir,
                generated_files=attempt_generated_files,
                review=review,
                artifact_validation_issues=artifact_validation_issues,
                threshold=quality_threshold,
                hinted_project_type=project_type,
                generation_mode=generation_mode,
            )
            quality_score = float(quality_gate.get("quality_score", 0.0))
            _update_last_run_status(
                {
                    "quality_score": quality_score,
                    "last_error": "",
                }
            )

            yield progress(
                "quality_gate",
                f"[Attempt {attempt}] quality score={quality_score:.2f}",
                88,
                {
                    "attempt": attempt,
                    "quality_gate": quality_gate,
                    "providers_used": stage_providers,
                },
            )

            attempt_summary = {
                "attempt": attempt,
                "providers_used": stage_providers,
                "quality_score": quality_score,
                "quality_gate": quality_gate,
                "artifact_validation": artifact_validation_issues,
                "review_score": review.get("score", 0.0),
                "review_summary": review.get("summary", ""),
            }
            attempt_summaries.append(attempt_summary)

            if quality_score > best_quality_score:
                best_quality_score = quality_score
                best_attempt_payload = {
                    "plan": deepcopy(plan),
                    "generated_files": deepcopy(attempt_generated_files),
                    "review": deepcopy(review),
                    "artifact_validation": deepcopy(artifact_validation_issues),
                    "quality_gate": deepcopy(quality_gate),
                    "project_type": project_type,
                    "providers_used": deepcopy(stage_providers),
                    "extras": {
                        "tests": test_result.get("path", "") if test_result.get("content") else "",
                        "cicd": cicd_result.get("path", "") if cicd_result.get("content") else "",
                        "dockerfile": "Dockerfile" if docker_result.get("content") else "",
                    },
                }

            if (not top_tier_mode) or quality_gate.get("passed"):
                issues_count = len(review.get("errors", review.get("issues", [])))
                yield progress("learning", "Updating intelligence...", 92, {"attempt": attempt})
                xp_result = add_project_xp(
                    files_generated=len(attempt_generated_files),
                    issues_found=issues_count,
                    languages=list(languages_used),
                )
                intel_end = get_intelligence()
                result = {
                    "success": True,
                    "failed": False,
                    "idea": idea,
                    "plan": plan,
                    "code_files": list(attempt_generated_files.keys()),
                    "all_code": attempt_generated_files,
                    "final_code": "\n\n".join([f"// === {k} ===\n{v}" for k, v in attempt_generated_files.items()]),
                    "review": review,
                    "quality_gate": quality_gate,
                    "attempts": attempt_summaries,
                    "total_attempts": attempt,
                    "iterations": [
                        {
                            "iteration": attempt,
                            "issues_found": issues_count,
                            "summary": review.get("summary", ""),
                            "quality_score": quality_score,
                        }
                    ],
                    "total_iterations": attempt,
                    "deploy": {
                        "success": not artifact_validation_issues,
                        "message": "Deployment artifacts ready"
                        if not artifact_validation_issues
                        else "One or more deployment artifacts failed validation",
                    },
                    "learned_from": learned,
                    "xp_gained": xp_result["xp_gained"],
                    "intelligence": intel_end,
                    "artifact_validation": artifact_validation_issues,
                    "extras": best_attempt_payload["extras"] if best_attempt_payload else {"tests": "", "cicd": "", "dockerfile": ""},
                    "provider_map": provider_map,
                }
                save_memory(result)

                # ── Resume Signal Generation ──────────────────────────
                yield progress("signals", "Generating resume signals...", 94, {
                    "attempt": attempt,
                    "agent": "resume_signal",
                    "generation_mode": generation_mode,
                })
                try:
                    from .resume_signal import generate_resume_signals
                    gen_time = time.time() - pipeline_start_time
                    signals = generate_resume_signals(result, output_dir, generation_time=gen_time)
                    result["signals"] = signals
                    yield progress("signals", f"Resume signals ready — {len(signals.get('artifacts', {}))} artifacts", 97, {
                        "agent": "resume_signal",
                        "complexity_score": signals.get("complexity_score", {}).get("total", 0),
                        "artifacts_count": len(signals.get("artifacts", {})),
                    })
                except Exception as sig_exc:
                    LOGGER.error("Resume signal generation failed: %s", sig_exc)
                    result["signals"] = {"success": False, "error": str(sig_exc)}

                _update_last_run_status(
                    {
                        "running": False,
                        "attempt": attempt,
                        "quality_score": quality_score,
                        "retry_reason": "",
                        "files_generated": len(attempt_generated_files),
                        "runtime_success": quality_gate.get("checks", {}).get("runtime", {}).get("success", False),
                    }
                )
                yield progress("complete", f"Done! {len(attempt_generated_files)} files", 100, result)
                return

            retry_reason = "; ".join(quality_gate.get("failure_reasons", [])[:3]) or "quality gate not satisfied"
            LOGGER.info(
                "top-tier retry attempt=%s quality=%.3f reason=%s",
                attempt,
                quality_score,
                retry_reason,
            )
            _update_last_run_status({"retry_reason": retry_reason})
            if attempt < max_attempts:
                # --- Per-file fix iteration ---
                review_issues = review.get("issues", review.get("errors", []))
                if isinstance(review_issues, list) and review_issues:
                    yield progress(
                        "fixing",
                        f"[Attempt {attempt}] Fixing {len(review_issues)} review issues...",
                        87,
                        {"attempt": attempt, "issues_count": len(review_issues)},
                    )
                    for file_path, code in list(attempt_generated_files.items()):
                        file_issues = []
                        for issue in review_issues:
                            snippet = str(issue.get("code_snippet", "") or issue.get("message", ""))
                            if snippet and (file_path in snippet or not snippet):
                                msg = issue.get("message", "") or issue.get("error_type", "")
                                if msg:
                                    file_issues.append(msg)
                        if file_issues:
                            try:
                                fixed = fix_code(
                                    code=code,
                                    issues=file_issues,
                                    idea=idea,
                                    filename=file_path,
                                    preferred_provider=coder.provider,
                                )
                                if fixed and fixed.strip() != code.strip():
                                    attempt_generated_files[file_path] = fixed
                                    _safe_write(os.path.join(output_dir, file_path), fixed)
                                    _pipeline_metrics["files_fixed_in_loop"] += 1
                                    LOGGER.info("Fixed file %s (%d issues)", file_path, len(file_issues))
                            except Exception as fix_exc:
                                LOGGER.warning("Fix failed for %s: %s", file_path, fix_exc)

                pending_plan = reviewer.improve_plan(
                    idea=idea,
                    existing_plan=plan,
                    review=review,
                    quality_gate=quality_gate,
                )
                yield progress(
                    "retry",
                    f"Retrying due to quality gate: {retry_reason}",
                    90,
                    {"attempt": attempt, "retry_reason": retry_reason},
                )
        except Exception as exc:
            error_message = str(exc)
            LOGGER.exception("attempt %s failed: %s", attempt, error_message)
            quality_gate = {
                "passed": False,
                "quality_score": 0.0,
                "threshold": quality_threshold,
                "failure_reasons": [error_message],
                "checks": {},
            }
            attempt_summary = {
                "attempt": attempt,
                "providers_used": stage_providers,
                "quality_score": 0.0,
                "quality_gate": quality_gate,
                "artifact_validation": artifact_validation_issues,
                "review_score": review.get("score", 0.0) if isinstance(review, dict) else 0.0,
                "review_summary": review.get("summary", "") if isinstance(review, dict) else "",
                "error": error_message,
            }
            attempt_summaries.append(attempt_summary)
            if best_attempt_payload is None:
                best_attempt_payload = {
                    "plan": deepcopy(plan),
                    "generated_files": deepcopy(attempt_generated_files),
                    "review": deepcopy(review) if isinstance(review, dict) else {},
                    "artifact_validation": deepcopy(artifact_validation_issues),
                    "quality_gate": quality_gate,
                    "project_type": "unknown",
                    "providers_used": deepcopy(stage_providers),
                    "extras": {"tests": "", "cicd": "", "dockerfile": ""},
                }
            _update_last_run_status({"last_error": error_message, "retry_reason": error_message})
            if attempt < max_attempts:
                yield progress(
                    "retry",
                    f"Attempt {attempt} failed: {error_message}. Retrying...",
                    90,
                    {"attempt": attempt, "error": error_message},
                )

    best_attempt_payload = best_attempt_payload or {
        "plan": {},
        "generated_files": {},
        "review": {},
        "artifact_validation": [],
        "quality_gate": {
            "passed": False,
            "quality_score": 0.0,
            "threshold": quality_threshold,
            "failure_reasons": ["No successful generation attempts"],
            "checks": {},
        },
        "project_type": "unknown",
        "providers_used": {},
        "extras": {"tests": "", "cicd": "", "dockerfile": ""},
    }
    best_quality = best_attempt_payload.get("quality_gate", {})
    failure_reasons = best_quality.get("failure_reasons", [])
    failure_reason = "; ".join(failure_reasons[:3]) if failure_reasons else "quality gate failed"

    intel_end = get_intelligence()
    result = {
        "success": False,
        "failed": True,
        "failure_reason": failure_reason,
        "idea": idea,
        "plan": best_attempt_payload.get("plan", {}),
        "code_files": list(best_attempt_payload.get("generated_files", {}).keys()),
        "all_code": best_attempt_payload.get("generated_files", {}),
        "final_code": "\n\n".join(
            [f"// === {k} ===\n{v}" for k, v in best_attempt_payload.get("generated_files", {}).items()]
        ),
        "review": best_attempt_payload.get("review", {}),
        "quality_gate": best_quality,
        "attempts": attempt_summaries,
        "total_attempts": max_attempts,
        "iterations": [
            {
                "iteration": item.get("attempt", 0),
                "issues_found": len(item.get("quality_gate", {}).get("failure_reasons", [])),
                "summary": item.get("review_summary", ""),
                "quality_score": item.get("quality_score", 0.0),
            }
            for item in attempt_summaries
        ],
        "total_iterations": max_attempts,
        "deploy": {
            "success": False,
            "message": "Quality gate failed after max attempts",
        },
        "learned_from": learned,
        "xp_gained": 0,
        "intelligence": intel_end,
        "artifact_validation": best_attempt_payload.get("artifact_validation", []),
        "extras": best_attempt_payload.get("extras", {"tests": "", "cicd": "", "dockerfile": ""}),
        "provider_map": provider_map,
    }
    save_memory(result)
    _update_last_run_status(
        {
            "running": False,
            "attempt": max_attempts,
            "quality_score": float(best_quality.get("quality_score", 0.0)),
            "retry_reason": failure_reason,
            "last_error": failure_reason,
        }
    )
    _pipeline_metrics["total_generation_ms"] = (time.monotonic() - pipeline_start) * 1000
    _pipeline_metrics["total_attempts"] = max_attempts
    result["pipeline_metrics"] = dict(_pipeline_metrics)
    yield progress("complete", f"Generation failed after {max_attempts} attempt(s)", 100, result)


def get_pipeline_metrics() -> dict:
    """Return pipeline-level metrics for the /metrics endpoint."""
    return dict(_pipeline_metrics)


def run_pipeline(idea: str, auto_deploy: bool = False, improve_mode: bool = False):
    """Non-streaming wrapper."""
    result = None
    for update in run_pipeline_streaming(idea, auto_deploy, improve_mode):
        payload = json.loads(update)
        if payload["step"] == "complete":
            result = payload["data"]
    return result
