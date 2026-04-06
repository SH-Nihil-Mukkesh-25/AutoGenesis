"""
Explicit multi-agent roles for orchestration.
"""
from __future__ import annotations

import json
import os

from .planner import generate_plan
from .coder import generate_file
from .reviewer import improve_plan_with_review, review_code
from .capabilities import generate_cicd_pipeline, generate_unit_tests, generate_dockerfile


DEFAULT_AGENT_PROVIDER_MAP = {
    "architect": "gemini",
    "coder": "gemini",
    "reviewer": "gemini",
    "devops": "gemini",
}
_VALID_PROVIDERS = {"gemini", "groq", "ccapi"}


def _normalize_provider(provider: str | None, fallback: str) -> str:
    value = (provider or "").strip().lower()
    if value in _VALID_PROVIDERS:
        return value
    return fallback


def get_agent_provider_map() -> dict[str, str]:
    """
    Resolve agent -> provider routing from env.
    Priority:
    1) AGENT_PROVIDER_MAP JSON object
    2) AGENT_PROVIDER_<ROLE> env
    3) defaults
    """
    resolved = dict(DEFAULT_AGENT_PROVIDER_MAP)

    raw_map = os.getenv("AGENT_PROVIDER_MAP", "").strip()
    if raw_map:
        try:
            parsed = json.loads(raw_map)
            if isinstance(parsed, dict):
                for role, provider in parsed.items():
                    role_key = str(role).strip().lower()
                    if role_key in resolved:
                        resolved[role_key] = _normalize_provider(str(provider), resolved[role_key])
        except Exception:
            # Invalid JSON should not break runtime; defaults remain in place.
            pass

    for role in list(resolved.keys()):
        env_key = f"AGENT_PROVIDER_{role.upper()}"
        resolved[role] = _normalize_provider(os.getenv(env_key), resolved[role])

    return resolved


def get_provider_for_agent(role: str) -> str:
    role_key = (role or "").strip().lower()
    mapping = get_agent_provider_map()
    fallback = DEFAULT_AGENT_PROVIDER_MAP.get(role_key, "gemini")
    return mapping.get(role_key, fallback)


class ArchitectAgent:
    """Plans project structure and architecture."""

    def __init__(self, provider: str | None = None):
        self.provider = _normalize_provider(provider, get_provider_for_agent("architect"))

    def build_plan(self, idea: str, improve_mode: bool = False, learning_context: str = "", generation_mode: str = "standard") -> dict:
        context_block = f"\n\nPAST LEARNING CONTEXT:\n{learning_context}" if learning_context else ""
        improve_block = (
            "\n\nIMPROVEMENT MODE:\nPrioritize stronger modularity, clearer boundaries, and extensibility."
            if improve_mode
            else ""
        )
        prompt = (
            f"{idea}{context_block}{improve_block}\n\n"
            "ARCHITECT ROLE RULES:\n"
            "- Create a complete but minimal file plan.\n"
            "- Favor configurable/dynamic behavior over hardcoded values.\n"
            "- Include clear responsibilities per file."
        )
        return generate_plan(prompt, preferred_provider=self.provider, generation_mode=generation_mode)


class CoderAgent:
    """Generates implementation code per file."""

    def __init__(self, provider: str | None = None):
        self.provider = _normalize_provider(provider, get_provider_for_agent("coder"))

    def build_file(
        self,
        idea: str,
        file_path: str,
        file_desc: str,
        file_lang: str,
        other_files: list[str],
        improve_mode: bool = False,
        learning_context: str = "",
        generation_mode: str = "standard",
    ) -> str:
        improve_block = (
            "\nIMPROVEMENT MODE:\nProduce a cleaner, production-ready revision with stronger UX and resilience."
            if improve_mode
            else ""
        )
        context_block = f"\nPAST LEARNING CONTEXT:\n{learning_context}\n" if learning_context else ""
        prompt = (
            f"PROJECT: {idea}\n"
            f"FILE: {file_path}\n"
            f"PURPOSE: {file_desc}\n"
            f"LANGUAGE: {file_lang}\n"
            f"OTHER FILES: {other_files}\n"
            f"{context_block}"
            "CODER ROLE RULES:\n"
            "- Keep implementation dynamic and configurable.\n"
            "- Respect inter-file contracts and avoid dead code.\n"
            "- Return complete runnable content for this file only."
            f"{improve_block}"
        )
        return generate_file(prompt, file_path, preferred_provider=self.provider, generation_mode=generation_mode)


class ReviewerAgent:
    """Performs code quality and issue analysis."""

    def __init__(self, provider: str | None = None):
        self.provider = _normalize_provider(provider, get_provider_for_agent("reviewer"))

    def review(self, code: str, learning_context: str = "", generation_mode: str = "standard") -> dict:
        context_block = f"\n\nPAST LEARNING CONTEXT:\n{learning_context}" if learning_context else ""
        prompt = (
            f"{code}\n\n"
            f"{context_block}"
            "REVIEWER ROLE RULES:\n"
            "- Return precise, actionable findings.\n"
            "- Include line-level issues when possible.\n"
            "- Prefer correctness and security over style-only remarks."
        )
        return review_code(prompt, preferred_provider=self.provider, generation_mode=generation_mode)

    def improve_plan(
        self,
        *,
        idea: str,
        existing_plan: dict,
        review: dict,
        quality_gate: dict | None = None,
    ) -> dict:
        return improve_plan_with_review(
            idea=idea,
            existing_plan=existing_plan,
            review=review,
            quality_gate=quality_gate or {},
            preferred_provider=self.provider,
        )


class DevOpsAgent:
    """Generates tests, CI/CD, and container artifacts."""

    def __init__(self, provider: str | None = None):
        self.provider = _normalize_provider(provider, get_provider_for_agent("devops"))

    def build_tests(self, code: str, filename: str) -> dict:
        return generate_unit_tests(code, filename, preferred_provider=self.provider)

    def build_cicd(self, project_type: str, files: list[str]) -> dict:
        return generate_cicd_pipeline(project_type, files, preferred_provider=self.provider)

    def build_dockerfile(self, project_type: str, files: list[str]) -> dict:
        return generate_dockerfile(project_type, files, preferred_provider=self.provider)
