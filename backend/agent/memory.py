from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path


MEMORY_FILE = Path("storage/memory.json")
MEMORY_SUMMARY_FILE = Path("storage/memory_summary.json")

_MEMORY_LOCK = threading.Lock()
_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except Exception:
        value = default
    return max(minimum, value)


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(default, list) and isinstance(parsed, list):
            return parsed
        if isinstance(default, dict) and isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return default


def _atomic_write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp_path.replace(path)


def _normalize_review(review: dict) -> dict:
    errors = review.get("errors")
    issues = review.get("issues")
    if not isinstance(errors, list):
        errors = issues if isinstance(issues, list) else []
    normalized = dict(review)
    normalized["errors"] = errors
    normalized["issues"] = errors
    normalized["has_errors"] = bool(errors)
    normalized["summary"] = str(review.get("summary", ""))
    return normalized


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def _update_pruned_summary(pruned_items: list[dict]) -> None:
    if not pruned_items:
        return

    summary = _safe_read_json(MEMORY_SUMMARY_FILE, {})
    summary["total_pruned"] = int(summary.get("total_pruned", 0)) + len(pruned_items)
    summary["last_pruned_at"] = _utc_now_iso()

    ideas = [str(item.get("idea", "")).strip() for item in pruned_items if str(item.get("idea", "")).strip()]
    if ideas:
        recent = summary.get("recent_pruned_ideas", [])
        if not isinstance(recent, list):
            recent = []
        recent.extend(ideas[-5:])
        summary["recent_pruned_ideas"] = recent[-10:]

    _atomic_write_json(MEMORY_SUMMARY_FILE, summary)


def save_memory(data: dict) -> None:
    """
    Persist project result memory with bounded retention.
    """
    max_items = _int_env("MAX_MEMORY_ITEMS", default=200, minimum=1)
    summarize_interval = _int_env("KESTRA_SUMMARY_INTERVAL", default=10, minimum=1)

    with _MEMORY_LOCK:
        memory = _safe_read_json(MEMORY_FILE, [])
        entry = dict(data or {})
        entry.setdefault("timestamp", _utc_now_iso())
        if isinstance(entry.get("review"), dict):
            entry["review"] = _normalize_review(entry["review"])

        memory.append(entry)
        pruned_count = max(0, len(memory) - max_items)
        if pruned_count:
            pruned = memory[:pruned_count]
            memory = memory[-max_items:]
            _update_pruned_summary(pruned)

        _atomic_write_json(MEMORY_FILE, memory)
        current_size = len(memory)

    if _bool_env("KESTRA_AUTO_SUMMARIZE", default=False) and current_size % summarize_interval == 0:
        try:
            from .kestra import trigger_memory_summary

            trigger_memory_summary(reason="auto_interval")
        except Exception:
            # Memory writes should never fail because Kestra is unavailable.
            pass


def read_memory() -> list[dict]:
    """
    Read all persisted projects.
    """
    with _MEMORY_LOCK:
        memory = _safe_read_json(MEMORY_FILE, [])
        return list(memory)


def get_similar_projects(idea: str, limit: int = 3) -> list[dict]:
    """
    Find similar projects by keyword overlap.
    """
    memory = read_memory()
    if not memory:
        return []

    idea_tokens = _tokenize(idea)
    if not idea_tokens:
        return []

    scored: list[tuple[int, dict]] = []
    for project in memory:
        overlap = len(idea_tokens & _tokenize(str(project.get("idea", ""))))
        if overlap > 0:
            scored.append((overlap, project))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [project for _, project in scored[: max(1, limit)]]


def _extract_review_issues(project: dict) -> list[str]:
    review = project.get("review", {})
    if not isinstance(review, dict):
        return []
    issues = review.get("errors")
    if not isinstance(issues, list):
        issues = review.get("issues", [])
    if not isinstance(issues, list):
        return []
    compact: list[str] = []
    for item in issues[:3]:
        if isinstance(item, dict):
            compact.append(str(item.get("message") or item.get("error_type") or "Issue"))
        else:
            compact.append(str(item))
    return [item for item in compact if item]


def get_learning_context(idea: str) -> str:
    """
    Build concise prompt context from relevant prior projects.
    """
    similar = get_similar_projects(idea, limit=_int_env("LEARNING_CONTEXT_PROJECTS", default=3, minimum=1))
    summary = _safe_read_json(MEMORY_SUMMARY_FILE, {})
    lines: list[str] = []

    if similar:
        lines.append("Lessons from similar prior projects:")
        for project in similar:
            project_idea = str(project.get("idea", "")).strip() or "Untitled project"
            code_files = project.get("code_files", [])
            file_count = len(code_files) if isinstance(code_files, list) else 0
            score = project.get("review", {}).get("score", "n/a") if isinstance(project.get("review"), dict) else "n/a"
            lines.append(f"- {project_idea[:80]} | files={file_count} | quality_score={score}")
            issues = _extract_review_issues(project)
            if issues:
                lines.append(f"  avoid: {', '.join(issues)}")

    total_pruned = int(summary.get("total_pruned", 0)) if isinstance(summary, dict) else 0
    if total_pruned > 0:
        lines.append(f"Historical archive exists: {total_pruned} older projects were summarized/pruned.")

    context = "\n".join(lines).strip()
    if not context:
        return ""
    char_limit = _int_env("LEARNING_CONTEXT_CHAR_LIMIT", default=2000, minimum=200)
    return context[:char_limit]


def get_memory_history() -> list[dict]:
    """
    Return recent memory items formatted for the dashboard.
    """
    memory = read_memory()
    history_limit = _int_env("MEMORY_HISTORY_LIMIT", default=20, minimum=1)
    history: list[dict] = []

    for index, project in enumerate(memory):
        idea = str(project.get("idea", "Unknown project"))
        xp = int(project.get("xp_gained", 0) or 0)
        files = project.get("code_files", [])
        files = files if isinstance(files, list) else []

        plan = project.get("plan", {})
        tech = plan.get("tech_stack", []) if isinstance(plan, dict) else []
        if not isinstance(tech, list):
            tech = []
        if not tech:
            inferred = []
            for filename in files:
                if filename.endswith(".py"):
                    inferred.append("Python")
                elif filename.endswith(".html"):
                    inferred.append("HTML")
                elif filename.endswith(".css"):
                    inferred.append("CSS")
                elif filename.endswith(".js"):
                    inferred.append("JavaScript")
            tech = sorted(set(inferred))

        timestamp = str(project.get("timestamp", ""))[:10]
        if not timestamp:
            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        review = project.get("review", {})
        quality_score = 8
        if isinstance(review, dict):
            if "score_10" in review:
                try:
                    quality_score = float(review.get("score_10", 8))
                except Exception:
                    quality_score = 8
            else:
                try:
                    raw = float(review.get("score", 8))
                    quality_score = raw * 10 if raw <= 1 else raw
                except Exception:
                    quality_score = 8

        history.append(
            {
                "id": index + 1,
                "idea": idea[:60] + ("..." if len(idea) > 60 else ""),
                "xp_gained": xp,
                "languages": tech[:3],
                "file_count": len(files),
                "files": files[:5],
                "quality_score": quality_score,
                "timestamp": timestamp,
            }
        )

    history.reverse()
    return history[:history_limit]
