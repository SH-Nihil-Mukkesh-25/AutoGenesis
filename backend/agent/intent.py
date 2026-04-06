"""
Intent Analyzer — classifies user prompts into generation modes.

Uses heuristics first (fast, no API call) with optional LLM fallback
for ambiguous prompts.

Generation modes:
  MODE_SIMPLE      — minimal output, no infra artifacts
  MODE_STANDARD    — normal project structure, optional infra
  MODE_PRODUCTION  — full infra, CI/CD, deployment, security
"""
from __future__ import annotations

import logging
import re

LOGGER = logging.getLogger("autogenesis.intent")

MODE_SIMPLE = "simple"
MODE_STANDARD = "standard"
MODE_PRODUCTION = "production"


# ── keyword sets ──────────────────────────────────────────────────────

_SIMPLE_SIGNALS = {
    "calculator", "todo", "counter", "clock", "timer", "stopwatch",
    "greeting", "hello world", "landing page", "form", "quiz",
    "tic tac toe", "tictactoe", "game", "portfolio", "blog",
    "weather app", "notes app", "simple", "basic", "beginner",
    "mini", "small", "quick", "static", "resume",
}

_PRODUCTION_SIGNALS = {
    "saas", "production", "scalable", "microservice", "enterprise",
    "auth", "authentication", "payment", "stripe", "subscription",
    "database", "postgres", "mongodb", "redis", "docker",
    "kubernetes", "k8s", "ci/cd", "deploy", "deployment",
    "monitoring", "observability", "security", "oauth", "jwt",
    "multi-tenant", "real-time", "websocket",
}

_FRONTEND_SIGNALS = {
    "html", "css", "js", "javascript", "react", "next", "vue",
    "angular", "svelte", "astro", "frontend", "website", "webpage", "web page",
    "ui", "interface", "tailwind",
}

_BACKEND_SIGNALS = {
    "api", "rest", "graphql", "backend", "server", "fastapi", "flask",
    "express", "django", "endpoint", "microservice",
}

_INFRA_SIGNALS = {
    "docker", "kubernetes", "terraform", "helm", "ci/cd", "pipeline",
    "infrastructure", "devops", "aws", "gcp", "azure",
}


def _count_matches(text: str, signal_set: set[str]) -> int:
    """Count how many signal keywords appear in the lowered text."""
    return sum(1 for kw in signal_set if kw in text)


def analyze_intent(prompt: str) -> dict:
    """
    Classify a user prompt into project type, complexity, and generation mode.

    Returns a dict with:
      - project_type:  frontend_app | backend_api | fullstack | library | infra
      - complexity:    simple | moderate | production
      - generation_mode: MODE_SIMPLE | MODE_STANDARD | MODE_PRODUCTION
      - estimated_files: int
      - requires_deployment: bool
      - requires_database: bool
      - requires_auth: bool
      - confidence: float (0.0 – 1.0)
    """
    text = prompt.lower().strip()
    words = set(re.findall(r"[a-z0-9/\-]+", text))

    simple_hits = _count_matches(text, _SIMPLE_SIGNALS)
    prod_hits = _count_matches(text, _PRODUCTION_SIGNALS)
    frontend_hits = _count_matches(text, _FRONTEND_SIGNALS)
    backend_hits = _count_matches(text, _BACKEND_SIGNALS)
    infra_hits = _count_matches(text, _INFRA_SIGNALS)

    # ── project type ──────────────────────────────────────────────
    if infra_hits >= 2:
        project_type = "infra"
    elif frontend_hits > 0 and backend_hits > 0:
        project_type = "fullstack"
    elif backend_hits > 0:
        project_type = "backend_api"
    elif frontend_hits > 0:
        project_type = "frontend_app"
    else:
        # Default heuristic: short prompts → frontend, long → fullstack
        project_type = "frontend_app" if len(text) < 120 else "fullstack"

    # ── feature flags ─────────────────────────────────────────────
    requires_auth = bool(_count_matches(text, {"auth", "authentication", "login", "signup", "oauth", "jwt"}))
    requires_database = bool(_count_matches(text, {"database", "db", "postgres", "mongodb", "mysql", "sqlite", "redis", "supabase"}))
    requires_deployment = bool(_count_matches(text, {"deploy", "deployment", "vercel", "docker", "aws", "production"}))
    requires_backend = bool(backend_hits) or requires_database or requires_auth
    requires_infra = bool(infra_hits >= 2) or requires_deployment

    # ── complexity classification ─────────────────────────────────
    # Strong simple signal: few words, simple keywords, pure frontend
    word_count = len(text.split())

    if prod_hits >= 2 or (requires_auth and requires_database):
        complexity = "production"
        confidence = min(1.0, 0.7 + prod_hits * 0.1)
    elif simple_hits >= 1 and prod_hits == 0 and project_type in ("frontend_app",):
        complexity = "simple"
        confidence = min(1.0, 0.75 + simple_hits * 0.1)
    elif word_count <= 15 and prod_hits == 0 and project_type in ("frontend_app",):
        # Short prompts without production signals → simple
        complexity = "simple"
        confidence = 0.7
    elif word_count <= 15 and prod_hits == 0:
        complexity = "moderate" if backend_hits > 0 else "simple"
        confidence = 0.65
    else:
        complexity = "moderate"
        confidence = 0.6

    # ── generation mode ───────────────────────────────────────────
    if complexity == "simple":
        generation_mode = MODE_SIMPLE
    elif complexity == "production":
        generation_mode = MODE_PRODUCTION
    else:
        generation_mode = MODE_STANDARD

    # ── estimated files ───────────────────────────────────────────
    if complexity == "simple":
        estimated_files = max(2, min(5, frontend_hits + 2))
    elif complexity == "production":
        estimated_files = max(8, min(20, frontend_hits + backend_hits + infra_hits + 5))
    else:
        estimated_files = max(4, min(12, frontend_hits + backend_hits + 3))

    # ── recommended stack ─────────────────────────────────────────
    if complexity == "simple" and project_type == "frontend_app":
        recommended_stack = "html_css_js"
    elif project_type == "backend_api":
        recommended_stack = "python_fastapi"
    elif project_type == "fullstack":
        recommended_stack = "react_python"
    elif project_type == "infra":
        recommended_stack = "docker_k8s"
    else:
        recommended_stack = "html_css_js"

    # ── low-confidence clarification ─────────────────────────────
    needs_clarification = confidence < 0.7

    result = {
        "project_type": project_type,
        "complexity": complexity,
        "generation_mode": generation_mode,
        "estimated_files": estimated_files,
        "requires_deployment": requires_deployment,
        "requires_database": requires_database,
        "requires_auth": requires_auth,
        "requires_backend": requires_backend,
        "requires_infra": requires_infra,
        "recommended_stack": recommended_stack,
        "needs_clarification": needs_clarification,
        "confidence": round(confidence, 2),
    }

    LOGGER.info(
        "intent analysis: complexity=%s mode=%s type=%s confidence=%.2f prompt_len=%d",
        complexity, generation_mode, project_type, confidence, len(text),
    )
    return result
