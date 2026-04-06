"""
RLHF feedback persistence and training orchestration.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from oumi_rl import FEEDBACK_FILE, get_rl_stats, prepare_rl_dataset, train_with_oumi


RLHF_META_FILE = Path("storage/rlhf_meta.json")
RLHF_DATASET_FILE = Path("storage/oumi_dataset.jsonl")

_FEEDBACK_LOCK = threading.Lock()
_TRAINING_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def _read_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(path)


def _update_rlhf_meta(update: dict) -> dict:
    current = _read_json_dict(RLHF_META_FILE)
    current.update(update)
    _atomic_write(RLHF_META_FILE, json.dumps(current, indent=2))
    return current


def record_feedback(
    *,
    idea: str,
    code: str,
    rating: int,
    provider: str = "",
    generated_files: list[str] | None = None,
    user_issues: str = "",
) -> dict:
    if rating < 1 or rating > 5:
        raise ValueError("rating must be between 1 and 5")

    generated_files = generated_files or []
    with _FEEDBACK_LOCK:
        feedback = _read_json_list(FEEDBACK_FILE)
        feedback_entry = {
            "id": len(feedback) + 1,
            "timestamp": _utc_now_iso(),
            "idea": idea,
            "code": code[:6000],
            "rating": rating,
            "is_positive": rating >= 4,
            "provider": provider,
            "generated_files": generated_files,
            "file_count": len(generated_files),
            "user_issues": user_issues.strip() if user_issues else "",
        }
        feedback.append(feedback_entry)
        _atomic_write(FEEDBACK_FILE, json.dumps(feedback, indent=2))

    _update_rlhf_meta(
        {
            "last_feedback_at": feedback_entry["timestamp"],
            "last_feedback_id": feedback_entry["id"],
            "feedback_count": len(feedback),
        }
    )
    return feedback_entry


def get_feedback_stats() -> dict:
    stats = get_rl_stats()
    meta = _read_json_dict(RLHF_META_FILE)
    return {
        "feedback_count": stats.get("feedback_count", 0),
        "positive_examples": stats.get("positive_examples", 0),
        "negative_examples": stats.get("negative_examples", 0),
        "model_checkpoints": stats.get("model_checkpoints", 0),
        "adapter_version": meta.get("adapter_version", "v0"),
        "training_runs": meta.get("training_runs", 0),
        "last_trained_at": meta.get("last_trained_at"),
        "last_training_status": meta.get("last_training_status", "never"),
    }


def _write_oumi_dataset(pairs: list[dict]) -> int:
    RLHF_DATASET_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(p, ensure_ascii=False) for p in pairs]
    _atomic_write(RLHF_DATASET_FILE, "\n".join(lines) + ("\n" if lines else ""))
    return len(lines)


def run_training_cycle(min_feedback_for_train: int = 10) -> dict:
    """Runs an asynchronous-safe training cycle. Returns status metadata."""
    if not _TRAINING_LOCK.acquire(blocking=False):
        return {"status": "skipped", "reason": "training_already_running"}

    try:
        stats = get_rl_stats()
        feedback_count = int(stats.get("feedback_count", 0))
        if feedback_count < min_feedback_for_train:
            meta = _update_rlhf_meta(
                {
                    "last_training_status": "skipped_insufficient_feedback",
                    "last_training_feedback_count": feedback_count,
                    "last_trained_at": _utc_now_iso(),
                }
            )
            return {"status": "skipped", "reason": "insufficient_feedback", "meta": meta}

        pairs = prepare_rl_dataset()
        dataset_size = _write_oumi_dataset(pairs)
        if dataset_size == 0:
            meta = _update_rlhf_meta(
                {
                    "last_training_status": "skipped_empty_dataset",
                    "last_training_feedback_count": feedback_count,
                    "last_trained_at": _utc_now_iso(),
                    "last_dataset_size": 0,
                }
            )
            return {"status": "skipped", "reason": "empty_dataset", "meta": meta}

        train_with_oumi()
        current_meta = _read_json_dict(RLHF_META_FILE)
        runs = int(current_meta.get("training_runs", 0)) + 1
        adapter_version = f"v{runs}"
        meta = _update_rlhf_meta(
            {
                "training_runs": runs,
                "adapter_version": adapter_version,
                "last_trained_at": _utc_now_iso(),
                "last_training_feedback_count": feedback_count,
                "last_dataset_size": dataset_size,
                "last_training_status": "ok",
            }
        )
        return {"status": "ok", "adapter_version": adapter_version, "meta": meta}
    except Exception as exc:
        meta = _update_rlhf_meta(
            {
                "last_trained_at": _utc_now_iso(),
                "last_training_status": "failed",
                "last_training_error": str(exc),
            }
        )
        return {"status": "failed", "error": str(exc), "meta": meta}
    finally:
        _TRAINING_LOCK.release()


def get_adapter_inference_context(max_examples: int = 5) -> str:
    """
    Build concise prompt guidance from RLHF metadata/feedback history.
    Enabled by default — provides learning signals to improve generation quality.
    """
    enabled = os.getenv("ENABLE_ADAPTER_INFERENCE", "true").strip().lower() in {"1", "true", "yes", "on"}
    if not enabled:
        return ""

    meta = _read_json_dict(RLHF_META_FILE)
    feedback = _read_json_list(FEEDBACK_FILE)
    if not feedback:
        return ""

    recent = feedback[-max(1, max_examples) :]
    positives = [item for item in recent if item.get("is_positive")]
    negatives = [item for item in recent if not item.get("is_positive")]

    lines = ["RLHF adapter guidance:"]
    adapter_version = str(meta.get("adapter_version", "v0"))
    training_runs = int(meta.get("training_runs", 0) or 0)
    lines.append(f"- adapter_version={adapter_version}, training_runs={training_runs}")
    lines.append(f"- recent_feedback: positive={len(positives)}, negative={len(negatives)}")

    if positives:
        positive_ideas = [str(item.get("idea", "")).strip() for item in positives if str(item.get("idea", "")).strip()]
        positive_ratings = [item.get("rating", 0) for item in positives]
        if positive_ideas:
            lines.append(f"- reinforce patterns from positively-rated prompts: {', '.join(positive_ideas[:3])}")
        if positive_ratings:
            avg_pos = sum(positive_ratings) / len(positive_ratings)
            lines.append(f"- positive avg rating: {avg_pos:.1f}/5")
    if negatives:
        negative_ideas = [str(item.get("idea", "")).strip() for item in negatives if str(item.get('idea', '')).strip()]
        negative_ratings = [item.get("rating", 0) for item in negatives]
        if negative_ideas:
            lines.append(f"- avoid weaknesses seen in low-rated prompts: {', '.join(negative_ideas[:3])}")
        if negative_ratings:
            avg_neg = sum(negative_ratings) / len(negative_ratings)
            lines.append(f"- negative avg rating: {avg_neg:.1f}/5 — identify and avoid common failure patterns")

    # Include user-reported issues as specific learning signals
    user_issue_items = [
        item for item in feedback[-20:]
        if item.get("user_issues", "").strip()
    ]
    if user_issue_items:
        lines.append("- USER-REPORTED ISSUES TO AVOID:")
        for item in user_issue_items[-5:]:
            issue_text = item["user_issues"].strip()[:200]
            idea_text = item.get("idea", "")[:60]
            lines.append(f"  * [{idea_text}]: {issue_text}")

    # Overall quality trend
    all_ratings = [item.get("rating", 0) for item in feedback[-20:]]
    if len(all_ratings) >= 3:
        avg_overall = sum(all_ratings) / len(all_ratings)
        lines.append(f"- overall recent quality trend: {avg_overall:.1f}/5 over last {len(all_ratings)} generations")

    context = "\n".join(lines).strip()
    try:
        char_limit = int(os.getenv("ADAPTER_CONTEXT_CHAR_LIMIT", "1200"))
    except Exception:
        char_limit = 1200
    return context[: max(200, char_limit)]
