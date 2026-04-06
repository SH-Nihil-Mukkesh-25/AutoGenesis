"""
Autogenesis AI Agent — Production-grade provider routing.

Supports CCAPI, Gemini, Groq with:
- Per-call exponential backoff retry
- Provider telemetry recording
- Structured error propagation (no silent mock fallback)
- Per-provider cooldown after rate limiting
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass

from dotenv import load_dotenv

# Respect externally supplied environment variables (CLI, container, CI)
# while still loading defaults from .env.
load_dotenv(override=False)

LOGGER = logging.getLogger("autogenesis.agent")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


GROQ_API_KEY = (os.getenv("GROQ_API_KEY") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
OPENROUTER_API_KEY = (os.getenv("OPENROUTER_API_KEY") or "").strip()
CCAPI_API_KEY = (os.getenv("CCAPI_API_KEY") or "").strip()
MOCK_MODE = _as_bool(os.getenv("MOCK_MODE"), default=False)
ENABLE_PRELOADED_DEMOS = _as_bool(os.getenv("ENABLE_PRELOADED_DEMOS"), default=False)
ALLOW_MOCK_FALLBACK = _as_bool(os.getenv("ALLOW_MOCK_FALLBACK"), default=False)
PREFERRED_AI_PROVIDER = (os.getenv("PREFERRED_AI_PROVIDER", "gemini") or "gemini").strip().lower()
GEMINI_MODEL = (os.getenv("GEMINI_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash").strip()
GROQ_MODEL = (os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile") or "llama-3.3-70b-versatile").strip()
CCAPI_MODEL = (os.getenv("CCAPI_MODEL", "minimax/MiniMax-M2.5") or "minimax/MiniMax-M2.5").strip()

try:
    RATE_LIMIT_COOLDOWN_SECONDS = max(5, int(os.getenv("RATE_LIMIT_COOLDOWN_SECONDS", "60")))
except Exception:
    RATE_LIMIT_COOLDOWN_SECONDS = 60

try:
    MAX_RETRIES_PER_PROVIDER = max(1, int(os.getenv("MAX_RETRIES_PER_PROVIDER", "3")))
except Exception:
    MAX_RETRIES_PER_PROVIDER = 3

USE_GROQ = bool(GROQ_API_KEY)
USE_GEMINI = bool(GEMINI_API_KEY)
USE_CCAPI = bool(CCAPI_API_KEY)

_gemini_client = None
_groq_client = None
_ccapi_client = None
_rate_limited = False
_last_provider_used = None
_provider_cooldown_until: dict[str, float] = {"gemini": 0.0, "groq": 0.0, "ccapi": 0.0}


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
class GenerationFailed(RuntimeError):
    """Raised when all configured providers fail and fallback is disabled."""


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def log_agent_error(msg: str) -> None:
    LOGGER.error("Agent error: %s", msg)
    try:
        with open("agent_last_error.log", "w", encoding="utf-8") as f:
            f.write(str(msg))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Provider Initialization
# ---------------------------------------------------------------------------
if USE_GEMINI:
    try:
        from openai import OpenAI  # type: ignore

        _gemini_client = OpenAI(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=GEMINI_API_KEY,
        )
        LOGGER.info("Gemini provider initialized (model=%s)", GEMINI_MODEL)
    except Exception as e:
        USE_GEMINI = False
        log_agent_error(f"Gemini init error: {e}")

if USE_GROQ:
    try:
        from groq import Groq  # type: ignore

        _groq_client = Groq(api_key=GROQ_API_KEY)
        LOGGER.info("Groq provider initialized (model=%s)", GROQ_MODEL)
    except Exception as e:
        USE_GROQ = False
        log_agent_error(f"Groq init error: {e}")

if USE_CCAPI:
    try:
        from openai import OpenAI  # type: ignore

        _ccapi_client = OpenAI(
            base_url="https://api.ccapi.ai/api/v1",
            api_key=CCAPI_API_KEY,
        )
        LOGGER.info("CCAPI provider initialized (model=%s)", CCAPI_MODEL)
    except Exception as e:
        USE_CCAPI = False
        log_agent_error(f"CCAPI init error: {e}")

if not USE_GEMINI and not USE_GROQ and not USE_CCAPI and not MOCK_MODE:
    LOGGER.warning("No usable AI provider found. Set CCAPI_API_KEY, GEMINI_API_KEY, or GROQ_API_KEY")


# ---------------------------------------------------------------------------
# Provider Status Helpers
# ---------------------------------------------------------------------------
def is_rate_limited() -> bool:
    """Check if currently rate limited."""
    return _rate_limited


def get_last_provider_used() -> str | None:
    return _last_provider_used


def _provider_available(provider: str) -> bool:
    if provider not in _provider_cooldown_until:
        return True
    return time.time() >= _provider_cooldown_until[provider]


def _mark_provider_rate_limited(provider: str) -> None:
    _provider_cooldown_until[provider] = time.time() + RATE_LIMIT_COOLDOWN_SECONDS
    LOGGER.warning("Provider %s rate-limited, cooldown %ss", provider, RATE_LIMIT_COOLDOWN_SECONDS)


def get_active_provider() -> str:
    """Resolve active provider with preference-based ordering."""
    if MOCK_MODE:
        return "mock"

    order = ["ccapi", "gemini", "groq"]
    if PREFERRED_AI_PROVIDER == "groq":
        order = ["groq", "ccapi", "gemini"]
    elif PREFERRED_AI_PROVIDER == "gemini":
        order = ["gemini", "ccapi", "groq"]

    for provider in order:
        if provider == "ccapi" and USE_CCAPI and _provider_available("ccapi"):
            return "ccapi"
        if provider == "gemini" and USE_GEMINI and _provider_available("gemini"):
            return "gemini"
        if provider == "groq" and USE_GROQ and _provider_available("groq"):
            return "groq"

    for provider in order:
        if provider == "ccapi" and USE_CCAPI:
            return "ccapi"
        if provider == "gemini" and USE_GEMINI:
            return "gemini"
        if provider == "groq" and USE_GROQ:
            return "groq"
    return "mock"


# ---------------------------------------------------------------------------
# Text Extraction Utilities
# ---------------------------------------------------------------------------
def _extract_code(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    if "```" not in text:
        return text
    match = re.search(r"```\w*\n([\s\S]*?)```", text)
    if match:
        return match.group(1).strip()
    lines = text.split("\n")
    cleaned = [l for l in lines if not l.strip().startswith("```")]
    return "\n".join(cleaned).strip()


def _extract_first_json(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : i + 1]
                    try:
                        return json.loads(candidate)
                    except Exception:
                        break
        start = text.find("{", start + 1)
    return None


# ---------------------------------------------------------------------------
# Prompt Engineering
# ---------------------------------------------------------------------------
def _normalize_prompt(prompt_text: str, mode: str) -> str:
    prompt_text = (prompt_text or "").strip()
    if mode == "optimize" and "prompt engineer" not in prompt_text.lower():
        return (
            "You are an expert Prompt Engineer. Rewrite this idea into a detailed, "
            "high-impact software-development prompt.\n"
            "Focus on dynamic architecture, modern UI quality, robustness, and production readiness.\n"
            "Return ONLY the rewritten prompt text.\n\n"
            f"IDEA:\n{prompt_text}"
        )
    if mode == "code":
        return (
            f"{prompt_text}\n\n"
            "GLOBAL QUALITY RULES:\n"
            "- Generate production-grade code with clean structure and maintainable abstractions.\n"
            "- Avoid hardcoded business/runtime data; prefer configuration, state, or environment-driven behavior.\n"
            "- CRITICAL UI REQUIREMENT: For UI files, produce polished, visually stunning, modern premium interfaces. "
            "Reject basic minimal implementations. Include responsive design, modern palettes, layout grids, "
            "micro-animations, and accessible interactions. WOW the user at first glance.\n"
            "- Return only code with no markdown fences."
        )
    if mode == "plan":
        return (
            f"{prompt_text}\n\n"
            "GLOBAL PLANNING RULES:\n"
            "- Prefer modular architecture and dynamic behavior over static/hardcoded behavior.\n"
            "- Include files needed for polished visualization when UI is involved.\n"
            "- Return valid JSON only."
        )
    return prompt_text


# ---------------------------------------------------------------------------
# Mock Fallback (ONLY when explicitly enabled)
# ---------------------------------------------------------------------------
def mock_response(idea: str, mode: str, error_msg: str = ""):
    """Fallback response when providers are unavailable. Only called when ALLOW_MOCK_FALLBACK=true."""
    idea_lower = (idea or "").lower()
    is_web = any(w in idea_lower for w in ["web", "website", "html", "landing", "portfolio", "page", "chatbot", "calculator", "todo", "ui"])
    is_api = any(w in idea_lower for w in ["api", "flask", "backend", "rest", "server", "crud"])

    if mode == "plan":
        if is_web:
            files = [
                {"path": "index.html", "description": "Main page structure", "language": "HTML"},
                {"path": "styles.css", "description": "Responsive UI styling", "language": "CSS"},
                {"path": "main.js", "description": "Dynamic interactivity/state logic", "language": "JavaScript"},
            ]
            tech = ["HTML", "CSS", "JavaScript"]
        elif is_api:
            files = [
                {"path": "app.py", "description": "API entry point", "language": "Python"},
                {"path": "routes.py", "description": "Route handlers", "language": "Python"},
                {"path": "models.py", "description": "Data models", "language": "Python"},
            ]
            tech = ["Python", "FastAPI"]
        else:
            files = [{"path": "main.py", "description": "Main module", "language": "Python"}]
            tech = ["Python"]
        return {
            "project_name": "autogenesis-project",
            "description": (idea or "")[:120],
            "tech_stack": tech,
            "phases": [
                {"name": "Phase 1: Architecture", "tasks": ["Define modules", "Define interfaces"]},
                {"name": "Phase 2: Implementation", "tasks": ["Build core features", "Add validation"]},
                {"name": "Phase 3: Polish", "tasks": ["Improve UX", "Finalize tests"]},
            ],
            "files": files,
        }
    if mode == "optimize":
        return {
            "response": (
                f"Build a production-ready solution for: {idea}. "
                "Use modular architecture, dynamic state/data flow, robust error handling, "
                "and a polished responsive UI where relevant."
            )
        }
    if mode == "code":
        filename = ""
        for line in (idea or "").split("\n"):
            if "FILE TO CREATE:" in line or "FILE:" in line:
                filename = line.split(":")[-1].strip()
                break
        if filename.endswith(".html"):
            return {"code": '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="UTF-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n  <title>Autogenesis App</title>\n  <link rel="stylesheet" href="styles.css" />\n</head>\n<body>\n  <main id="app" class="app-shell"></main>\n  <script src="main.js"></script>\n</body>\n</html>'}
        if filename.endswith(".css"):
            return {"code": ':root {\n  --bg: #0a0a0a;\n  --panel: #141414;\n  --text: #f5f5f5;\n  --accent: #22c55e;\n}\n* { box-sizing: border-box; }\nbody { margin: 0; background: var(--bg); color: var(--text); font-family: system-ui, sans-serif; }\n.app-shell { max-width: 980px; margin: 0 auto; padding: 24px; }'}
        if filename.endswith(".js"):
            return {"code": 'const state = { title: "Autogenesis Runtime App", items: [] };\nconst app = document.getElementById("app");\napp.innerHTML = `<h1>${state.title}</h1><p>Dynamic UI initialized.</p>`;'}
        return {
            "code": (
                '"""Autogenesis fallback module"""\n\n'
                "def main() -> None:\n"
                "    print('Autogenesis fallback execution')\n\n"
                "if __name__ == '__main__':\n"
                "    main()\n"
            )
        }
    if mode == "review":
        return {"has_errors": False, "errors": [], "summary": f"Fallback review mode ({error_msg or 'no provider'})", "score": 7}
    return {"response": idea}


# ---------------------------------------------------------------------------
# Post-processing
# ---------------------------------------------------------------------------
def _post_process(mode: str, text: str) -> dict:
    if mode in {"plan", "review"}:
        parsed = _extract_first_json(text)
        if isinstance(parsed, dict):
            return parsed
        return {"response": (text or "").strip()}
    if mode == "code":
        return {"code": _extract_code(text)}
    return {"response": (text or "").strip()}


# ---------------------------------------------------------------------------
# Retry Helpers
# ---------------------------------------------------------------------------
def _is_retryable_error(error_msg: str) -> bool:
    """Determine if an error is transient and worth retrying."""
    retryable_patterns = ["429", "500", "502", "503", "504", "timeout", "connection", "rate", "overloaded"]
    msg_lower = error_msg.lower()
    return any(pattern in msg_lower for pattern in retryable_patterns)


def _is_rate_limit_error(error_msg: str) -> bool:
    """Detect rate limiting errors specifically."""
    msg_lower = error_msg.lower()
    return any(pattern in msg_lower for pattern in ["429", "quota", "rate", "limit", "403", "402"])


# ---------------------------------------------------------------------------
# Provider Request Functions (with retry + telemetry)
# ---------------------------------------------------------------------------
def gemini_request(prompt_text: str, mode: str) -> dict:
    """Use Gemini via OpenAI SDK with exponential backoff retry."""
    from .provider_telemetry import ProviderCallRecord, record_call

    if not USE_GEMINI or _gemini_client is None:
        return {"error": "Gemini unavailable"}

    prompt = _normalize_prompt(prompt_text, mode)
    last_error = ""

    for attempt in range(1, MAX_RETRIES_PER_PROVIDER + 1):
        start_time = time.monotonic()
        try:
            response = _gemini_client.chat.completions.create(
                extra_headers={
                    "HTTP-Referer": "http://localhost:3000",
                    "Referer": "http://localhost:3000",
                },
                model=GEMINI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
            )
            text = response.choices[0].message.content or ""
            latency_ms = (time.monotonic() - start_time) * 1000
            tokens = getattr(response.usage, "total_tokens", 0) if response.usage else 0

            record_call(ProviderCallRecord(
                provider="gemini", model=GEMINI_MODEL, mode=mode,
                latency_ms=latency_ms, success=True, tokens_used=tokens,
                attempt=attempt, retries_needed=attempt - 1,
            ))
            LOGGER.info("Gemini success mode=%s latency=%.0fms tokens=%d attempt=%d", mode, latency_ms, tokens, attempt)
            return _post_process(mode, text)

        except Exception as e:
            last_error = str(e)
            latency_ms = (time.monotonic() - start_time) * 1000

            record_call(ProviderCallRecord(
                provider="gemini", model=GEMINI_MODEL, mode=mode,
                latency_ms=latency_ms, success=False, error=last_error,
                attempt=attempt, retries_needed=attempt - 1,
            ))

            if _is_rate_limit_error(last_error):
                LOGGER.warning("Gemini rate-limited attempt=%d: %s", attempt, last_error)
                return {"error": last_error, "_rate_limited": True}

            if attempt < MAX_RETRIES_PER_PROVIDER and _is_retryable_error(last_error):
                wait = min(2 ** (attempt - 1), 8)
                LOGGER.warning("Gemini retry %d/%d after %.1fs: %s", attempt, MAX_RETRIES_PER_PROVIDER, wait, last_error)
                time.sleep(wait)
                continue

            log_agent_error(f"Gemini error: {last_error}")
            return {"error": last_error}

    log_agent_error(f"Gemini exhausted {MAX_RETRIES_PER_PROVIDER} retries: {last_error}")
    return {"error": last_error}


def groq_request(prompt_text: str, mode: str) -> dict:
    """Use Groq API with exponential backoff retry."""
    from .provider_telemetry import ProviderCallRecord, record_call

    if not USE_GROQ or _groq_client is None:
        return {"error": "Groq unavailable"}

    prompt = _normalize_prompt(prompt_text, mode)
    last_error = ""

    for attempt in range(1, MAX_RETRIES_PER_PROVIDER + 1):
        start_time = time.monotonic()
        try:
            response = _groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=4096,
            )
            text = response.choices[0].message.content or ""
            latency_ms = (time.monotonic() - start_time) * 1000
            tokens = getattr(response.usage, "total_tokens", 0) if response.usage else 0

            record_call(ProviderCallRecord(
                provider="groq", model=GROQ_MODEL, mode=mode,
                latency_ms=latency_ms, success=True, tokens_used=tokens,
                attempt=attempt, retries_needed=attempt - 1,
            ))
            LOGGER.info("Groq success mode=%s latency=%.0fms tokens=%d attempt=%d", mode, latency_ms, tokens, attempt)
            return _post_process(mode, text)

        except Exception as e:
            last_error = str(e)
            latency_ms = (time.monotonic() - start_time) * 1000

            record_call(ProviderCallRecord(
                provider="groq", model=GROQ_MODEL, mode=mode,
                latency_ms=latency_ms, success=False, error=last_error,
                attempt=attempt, retries_needed=attempt - 1,
            ))

            if _is_rate_limit_error(last_error):
                LOGGER.warning("Groq rate-limited attempt=%d: %s", attempt, last_error)
                return {"error": last_error, "_rate_limited": True}

            if attempt < MAX_RETRIES_PER_PROVIDER and _is_retryable_error(last_error):
                wait = min(2 ** (attempt - 1), 8)
                LOGGER.warning("Groq retry %d/%d after %.1fs: %s", attempt, MAX_RETRIES_PER_PROVIDER, wait, last_error)
                time.sleep(wait)
                continue

            log_agent_error(f"Groq error: {last_error}")
            return {"error": last_error}

    log_agent_error(f"Groq exhausted {MAX_RETRIES_PER_PROVIDER} retries: {last_error}")
    return {"error": last_error}


def ccapi_request(prompt_text: str, mode: str) -> dict:
    """Use CCAPI gateway with exponential backoff retry."""
    from .provider_telemetry import ProviderCallRecord, record_call

    if not USE_CCAPI or _ccapi_client is None:
        return {"error": "CCAPI unavailable"}

    prompt = _normalize_prompt(prompt_text, mode)
    last_error = ""

    for attempt in range(1, MAX_RETRIES_PER_PROVIDER + 1):
        start_time = time.monotonic()
        try:
            response = _ccapi_client.chat.completions.create(
                extra_headers={
                    "HTTP-Referer": "http://localhost:3000",
                    "X-Title": "AutoGenesis",
                },
                model=CCAPI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
            )
            text = response.choices[0].message.content or ""
            latency_ms = (time.monotonic() - start_time) * 1000
            tokens = getattr(response.usage, "total_tokens", 0) if response.usage else 0

            record_call(ProviderCallRecord(
                provider="ccapi", model=CCAPI_MODEL, mode=mode,
                latency_ms=latency_ms, success=True, tokens_used=tokens,
                attempt=attempt, retries_needed=attempt - 1,
            ))
            LOGGER.info("CCAPI success mode=%s latency=%.0fms tokens=%d attempt=%d", mode, latency_ms, tokens, attempt)
            return _post_process(mode, text)

        except Exception as e:
            last_error = str(e)
            latency_ms = (time.monotonic() - start_time) * 1000

            record_call(ProviderCallRecord(
                provider="ccapi", model=CCAPI_MODEL, mode=mode,
                latency_ms=latency_ms, success=False, error=last_error,
                attempt=attempt, retries_needed=attempt - 1,
            ))

            if _is_rate_limit_error(last_error):
                LOGGER.warning("CCAPI rate-limited attempt=%d: %s", attempt, last_error)
                return {"error": last_error, "_rate_limited": True}

            if attempt < MAX_RETRIES_PER_PROVIDER and _is_retryable_error(last_error):
                wait = min(2 ** (attempt - 1), 8)
                LOGGER.warning("CCAPI retry %d/%d after %.1fs: %s", attempt, MAX_RETRIES_PER_PROVIDER, wait, last_error)
                time.sleep(wait)
                continue

            log_agent_error(f"CCAPI error: {last_error}")
            return {"error": last_error}

    log_agent_error(f"CCAPI exhausted {MAX_RETRIES_PER_PROVIDER} retries: {last_error}")
    return {"error": last_error}


# ---------------------------------------------------------------------------
# Preloaded Demos
# ---------------------------------------------------------------------------
def _maybe_get_preloaded(idea: str, mode: str):
    if not ENABLE_PRELOADED_DEMOS or mode == "optimize":
        return None
    from .preloaded import get_preloaded_project

    preloaded = get_preloaded_project(idea)
    if not preloaded:
        return None

    LOGGER.info("Using preloaded demo for: %s", idea[:60])
    if mode == "plan":
        return preloaded
    if mode == "code":
        filename = "main.py"
        for line in idea.split("\n"):
            if "FILE TO CREATE:" in line or "FILE:" in line:
                filename = line.split(":")[-1].strip()
                break
        for pre_file, content in preloaded.get("all_code", {}).items():
            if filename.endswith(pre_file):
                return {"code": content}
    return None


# ---------------------------------------------------------------------------
# Main Agent Entry Point
# ---------------------------------------------------------------------------
def run_agent(
    idea: str,
    mode: str = "plan",
    preferred_provider: str | None = None,
) -> dict:
    """
    Main agent function.
    Routes to providers in preference order with retry.
    Raises GenerationFailed if all providers fail and mock fallback is disabled.
    """
    global _rate_limited, _last_provider_used
    _rate_limited = False
    _last_provider_used = None

    preloaded = _maybe_get_preloaded(idea, mode)
    if preloaded:
        return preloaded

    if MOCK_MODE:
        return mock_response(idea, mode)

    requested_provider = (preferred_provider or "").strip().lower()
    if requested_provider in {"ccapi", "gemini", "groq"}:
        provider_order = [requested_provider] + [p for p in ["ccapi", "gemini", "groq"] if p != requested_provider]
    else:
        provider_order = ["ccapi", "gemini", "groq"]
        if PREFERRED_AI_PROVIDER == "groq":
            provider_order = ["groq", "ccapi", "gemini"]
        elif PREFERRED_AI_PROVIDER == "gemini":
            provider_order = ["gemini", "ccapi", "groq"]

    last_error = None
    force_try_next_provider = False

    for provider in provider_order:
        if (provider == "ccapi" and not USE_CCAPI) or \
           (provider == "gemini" and not USE_GEMINI) or \
           (provider == "groq" and not USE_GROQ):
               continue

        if not _provider_available(provider) and not force_try_next_provider:
            LOGGER.debug("Skipping %s (cooldown active)", provider)
            continue
        force_try_next_provider = False

        if provider == "ccapi":
            result = ccapi_request(idea, mode)
        elif provider == "gemini":
            result = gemini_request(idea, mode)
        elif provider == "groq":
            result = groq_request(idea, mode)

        if result.get("_rate_limited"):
            _rate_limited = True
            _mark_provider_rate_limited(provider)
            force_try_next_provider = True

        if "error" not in result:
            _last_provider_used = provider
            enriched = dict(result)
            enriched.setdefault("_provider", provider)
            return enriched

        last_error = result["error"]

    if last_error:
        log_agent_error(f"Provider fallback exhausted. Last error: {last_error}")

    if ALLOW_MOCK_FALLBACK:
        LOGGER.warning("All providers failed, using mock fallback (ALLOW_MOCK_FALLBACK=true)")
        return mock_response(idea, mode, error_msg=last_error or "No provider configured")

    raise GenerationFailed(last_error or "No AI provider configured or all providers failed")
