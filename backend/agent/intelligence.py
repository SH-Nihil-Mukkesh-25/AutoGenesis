"""
Intelligence system for XP and progression tracking.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path


STATS_FILE = Path("storage/intelligence.json")
_STATS_LOCK = threading.RLock()


STAGES = [
    {"min": 0, "name": "Baby", "emoji": "baby", "desc": "Just born, learning basics"},
    {"min": 10, "name": "Child", "emoji": "child", "desc": "Starting to understand"},
    {"min": 25, "name": "Teen", "emoji": "teen", "desc": "Getting competent"},
    {"min": 50, "name": "Adult", "emoji": "adult", "desc": "Skilled developer"},
    {"min": 75, "name": "Expert", "emoji": "expert", "desc": "Master of code"},
    {"min": 95, "name": "Sage", "emoji": "sage", "desc": "Legendary AI"},
]


def _default_stats() -> dict:
    return {
        "total_projects": 0,
        "total_files": 0,
        "total_issues_found": 0,
        "total_issues_fixed": 0,
        "languages_used": [],
        "xp": 0,
        "level": 0,
    }


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _sanitize_stats(stats: dict) -> dict:
    base = _default_stats()
    if not isinstance(stats, dict):
        return base

    merged = dict(base)
    merged.update(stats)
    merged["total_projects"] = int(merged.get("total_projects", 0) or 0)
    merged["total_files"] = int(merged.get("total_files", 0) or 0)
    merged["total_issues_found"] = int(merged.get("total_issues_found", 0) or 0)
    merged["total_issues_fixed"] = int(merged.get("total_issues_fixed", 0) or 0)
    merged["xp"] = int(merged.get("xp", 0) or 0)
    merged["level"] = int(merged.get("level", 0) or 0)
    if not isinstance(merged.get("languages_used"), list):
        merged["languages_used"] = []
    return merged


def get_stats() -> dict:
    """Load persisted intelligence stats."""
    with _STATS_LOCK:
        if STATS_FILE.exists():
            try:
                data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
                return _sanitize_stats(data)
            except Exception:
                pass
        return _default_stats()


def save_stats(stats: dict) -> None:
    """Persist intelligence stats atomically."""
    with _STATS_LOCK:
        _atomic_write(STATS_FILE, _sanitize_stats(stats))


def calculate_level(xp: int) -> int:
    """Calculate normalized level percentage (0-100) from XP."""
    import math

    return min(100, int(math.sqrt(max(0, xp)) * 10))


def get_stage(level: int) -> dict:
    """Return current stage object for a level value."""
    current_stage = STAGES[0]
    for stage in STAGES:
        if level >= stage["min"]:
            current_stage = stage
    return current_stage


def add_project_xp(files_generated: int, issues_found: int, languages: list[str]) -> dict:
    """
    Add XP for a completed project and persist updated stats.
    """
    with _STATS_LOCK:
        stats = get_stats()

        xp_gained = 10
        xp_gained += max(0, int(files_generated)) * 2

        if issues_found <= 0:
            xp_gained += 15
        elif issues_found <= 2:
            xp_gained += 5

        for language in languages or []:
            if language and language not in stats["languages_used"]:
                xp_gained += 10
                stats["languages_used"].append(language)

        stats["total_projects"] += 1
        stats["total_files"] += max(0, int(files_generated))
        stats["total_issues_found"] += max(0, int(issues_found))
        stats["xp"] += xp_gained
        stats["level"] = calculate_level(stats["xp"])

        _atomic_write(STATS_FILE, stats)

    return {
        "xp_gained": xp_gained,
        "total_xp": stats["xp"],
        "level": stats["level"],
        "stage": get_stage(stats["level"]),
        "stats": stats,
    }


def get_intelligence() -> dict:
    """Get current intelligence/status payload for API/UI."""
    stats = get_stats()
    level = calculate_level(stats["xp"])
    stage = get_stage(level)
    return {
        "level": level,
        "xp": stats["xp"],
        "stage_name": stage["name"],
        "stage_emoji": stage["emoji"],
        "stage_desc": stage["desc"],
        "total_projects": stats["total_projects"],
        "total_files": stats["total_files"],
        "languages": stats["languages_used"],
        "next_stage": get_next_stage(level),
    }


def get_next_stage(level: int) -> dict | None:
    """Return next stage details or None when max stage reached."""
    for stage in STAGES:
        if stage["min"] > level:
            return {
                "name": stage["name"],
                "emoji": stage["emoji"],
                "xp_needed": stage["min"] - level,
            }
    return None
