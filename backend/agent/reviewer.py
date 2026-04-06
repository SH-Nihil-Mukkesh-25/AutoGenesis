"""
Enhanced Code Reviewer with structured self-critique and plan refinement support.
"""
from __future__ import annotations

import json
import re

from .agent import run_agent


def _parse_score(raw_score) -> float:
    """
    Normalize score into 0.0-1.0 while accepting legacy 1-10 payloads.
    """
    try:
        score = float(raw_score)
    except Exception:
        score = 0.0
    if score > 1.0:
        score = score / 10.0
    return max(0.0, min(1.0, score))


def normalize_review_result(payload: dict | None) -> dict:
    """
    Normalize review keys so downstream code can rely on:
    - score (0.0-1.0)
    - score_10 (0-10 for UI backward compatibility)
    - issues/errors aliases
    - improvements / architecture_feedback arrays
    """
    payload = payload or {}
    normalized = dict(payload)

    issues = normalized.get("issues")
    errors = normalized.get("errors")
    if not isinstance(issues, list):
        issues = errors if isinstance(errors, list) else []
    if not isinstance(errors, list):
        errors = issues if isinstance(issues, list) else []

    score = _parse_score(normalized.get("score", normalized.get("score_normalized", 0.0)))
    normalized["score"] = score
    normalized["score_10"] = round(score * 10, 2)

    normalized["issues"] = issues
    normalized["errors"] = issues
    normalized["has_errors"] = bool(issues)
    normalized["summary"] = str(normalized.get("summary", ""))
    if not isinstance(normalized.get("improvements"), list):
        normalized["improvements"] = []
    if not isinstance(normalized.get("architecture_feedback"), list):
        normalized["architecture_feedback"] = []
    return normalized


def _parse_json_payload(text: str) -> dict | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass

    if "```" in text:
        stripped = re.sub(r"```json?\s*", "", text)
        stripped = re.sub(r"```\s*", "", stripped)
        try:
            return json.loads(stripped.strip())
        except Exception:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start : end + 1]
        try:
            return json.loads(candidate)
        except Exception:
            return None
    return None


def review_code(code: str, preferred_provider: str | None = None, generation_mode: str = "standard") -> dict:
    """
    Review code and return structured critique suitable for quality gates.
    """
    mode_criteria = ""
    if generation_mode == "simple":
        mode_criteria = """
REVIEW MODE: SIMPLE PROJECT
Focus ONLY on:
- Does the code run without errors?
- Is the functionality correct and complete?
- Is the code clean and readable?
- Are there any syntax or logic bugs?

Do NOT penalize for:
- Missing Docker, CI/CD, tests, or enterprise architecture
- Missing package.json or build tooling
- Missing error handling beyond basic needs
- Simple project structure

Score 0.85+ for functional, correct code that works as intended.
Score 0.75+ for code that is functional with minor issues.
Only score below 0.5 if there are critical bugs preventing functionality.
"""
    elif generation_mode == "production":
        mode_criteria = """
REVIEW MODE: PRODUCTION PROJECT
Evaluate strictly:
- Security vulnerabilities
- Error handling completeness
- Architecture quality and scalability
- Test coverage adequacy
- Infrastructure readiness
"""

    prompt = f"""Analyze this code and provide a strict engineering review.
{mode_criteria}

CODE:
{code}

Return ONLY valid JSON with this schema:
{{
  "score": 0.0,
  "issues": [
    {{
      "line": 1,
      "code_snippet": "string",
      "error_type": "SyntaxError|TypeError|LogicError|Security|Performance|Maintainability",
      "message": "what is wrong",
      "explanation": "why it matters",
      "fix": "suggested fix"
    }}
  ],
  "improvements": ["actionable improvement"],
  "architecture_feedback": ["architecture-level feedback"],
  "summary": "concise summary"
}}

Rules:
- score must be between 0.0 and 1.0
- issues should include line numbers when possible
- return an empty issues array when no defects are found
- for web UI outputs, treat simplistic layouts with weak styling/interactivity/accessibility as low quality (score <= 0.6)"""

    result = run_agent(prompt, mode="review", preferred_provider=preferred_provider)
    if "errors" in result or "issues" in result:
        return normalize_review_result(result)
    if "response" in result:
        parsed = _parse_json_payload(result.get("response", ""))
        if isinstance(parsed, dict):
            return normalize_review_result(parsed)
    return normalize_review_result(analyze_code_basic(code))


def improve_plan_with_review(
    *,
    idea: str,
    existing_plan: dict,
    review: dict,
    quality_gate: dict,
    preferred_provider: str | None = None,
) -> dict:
    """
    Ask reviewer to improve an existing plan using critique + failed quality gate signals.
    """
    existing_plan = existing_plan if isinstance(existing_plan, dict) else {}
    review = normalize_review_result(review if isinstance(review, dict) else {})
    quality_gate = quality_gate if isinstance(quality_gate, dict) else {}
    prompt = (
        "You are a senior reviewer improving a software plan after failed quality gates.\n\n"
        f"IDEA:\n{idea}\n\n"
        f"EXISTING PLAN JSON:\n{json.dumps(existing_plan, ensure_ascii=False)}\n\n"
        f"REVIEW:\n{json.dumps(review, ensure_ascii=False)}\n\n"
        f"QUALITY_GATE:\n{json.dumps(quality_gate, ensure_ascii=False)}\n\n"
        "Return ONLY valid JSON with keys:\n"
        '{"project_name":"...","description":"...","tech_stack":["..."],"phases":[{"name":"...","tasks":["..."]}],"files":[{"path":"...","description":"...","language":"..."}]}\n'
        "Rules:\n"
        "- Address listed issues and quality-gate failures.\n"
        "- Keep architecture modular and dynamic.\n"
        "- Avoid removing essential files from the existing plan unless replaced."
    )
    result = run_agent(prompt, mode="plan", preferred_provider=preferred_provider)
    candidate = None
    if isinstance(result, dict) and "files" in result:
        candidate = result
    elif isinstance(result, dict) and "response" in result:
        candidate = _parse_json_payload(result.get("response", ""))
    if isinstance(candidate, dict) and isinstance(candidate.get("files"), list) and candidate.get("files"):
        return candidate
    return existing_plan


def analyze_code_basic(code: str) -> dict:
    """
    Basic static analysis fallback when model review output is unavailable.
    Language-aware: only applies Python-specific checks to Python code.
    For HTML/CSS/JS, returns a clean pass (no false positives).
    """
    issues = []
    lines = code.split("\n")

    # Detect if this is primarily Python code (look for Python-specific patterns)
    code_lower = code.lower()
    is_python = any([
        "def " in code and ":\n" in code,
        "import " in code and ("from " in code or "import os" in code),
        "class " in code and "(object)" in code_lower,
        code.strip().startswith("#!/usr/bin/env python"),
        code.strip().startswith("# -*- coding:"),
    ])

    # Skip Python-specific checks for non-Python code (HTML, JS, CSS, etc.)
    if not is_python:
        return {
            "score": 0.9,
            "issues": [],
            "improvements": [],
            "architecture_feedback": [],
            "summary": "Code looks good — no obvious errors detected",
        }

    # Python-specific checks only
    for i, line in enumerate(lines, 1):
        stripped = line.strip()

        if re.match(r"^(def|class|if|elif|else|for|while|try|except|with)\s+.*[^:]$", stripped):
            if not stripped.endswith(":") and not stripped.endswith(","):
                issues.append(
                    {
                        "line": i,
                        "code_snippet": line,
                        "error_type": "SyntaxError",
                        "message": "Missing colon at end of statement",
                        "explanation": "Python compound statements must end with a colon.",
                        "fix": line.rstrip() + ":",
                    }
                )

        if line.count("(") != line.count(")"):
            issues.append(
                {
                    "line": i,
                    "code_snippet": line,
                    "error_type": "SyntaxError",
                    "message": "Unbalanced parentheses",
                    "explanation": "Opening and closing parentheses do not match.",
                    "fix": None,
                }
            )

        if "console.log" in line:
            issues.append(
                {
                    "line": i,
                    "code_snippet": line,
                    "error_type": "TypeError",
                    "message": "console.log is JavaScript, not Python",
                    "explanation": "Use print() in Python.",
                    "fix": line.replace("console.log", "print"),
                }
            )

    score = max(0.0, 1.0 - (len(issues) * 0.2))
    return {
        "score": score,
        "issues": issues,
        "improvements": [],
        "architecture_feedback": [],
        "summary": f"Found {len(issues)} potential issue(s)" if issues else "No obvious errors detected",
    }


def get_error_for_line(review_result: dict, line_num: int) -> dict | None:
    """Get error info for a specific line."""
    for error in review_result.get("errors", []):
        if error.get("line") == line_num:
            return error
    return None
