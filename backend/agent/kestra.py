"""
Kestra workflow integration utilities.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import requests


KESTRA_RUNS_FILE = Path("storage/kestra_runs.json")
_RUNS_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def _config() -> dict:
    return {
        "enabled": _bool_env("KESTRA_ENABLED", default=False),
        "api_url": (os.getenv("KESTRA_API_URL", "http://localhost:8080") or "").rstrip("/"),
        "namespace": (os.getenv("KESTRA_NAMESPACE", "company.autogenesis") or "").strip(),
        "flow_id": (os.getenv("KESTRA_FLOW_ID", "autogenesis-ai-summarizer") or "").strip(),
        "api_token": (os.getenv("KESTRA_API_TOKEN", "") or "").strip(),
        "timeout_seconds": _int_env("KESTRA_TIMEOUT_SECONDS", default=15, minimum=1),
    }


def _read_runs() -> list[dict]:
    if not KESTRA_RUNS_FILE.exists():
        return []
    try:
        parsed = json.loads(KESTRA_RUNS_FILE.read_text(encoding="utf-8"))
        if isinstance(parsed, list):
            return parsed
    except Exception:
        pass
    return []


def _write_runs(runs: list[dict]) -> None:
    KESTRA_RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = KESTRA_RUNS_FILE.with_suffix(KESTRA_RUNS_FILE.suffix + ".tmp")
    tmp.write_text(json.dumps(runs, indent=2), encoding="utf-8")
    tmp.replace(KESTRA_RUNS_FILE)


def _append_run(run: dict) -> None:
    with _RUNS_LOCK:
        runs = _read_runs()
        runs.append(run)
        max_records = _int_env("KESTRA_RUN_HISTORY_LIMIT", default=200, minimum=10)
        if len(runs) > max_records:
            runs = runs[-max_records:]
        _write_runs(runs)


def _update_run(execution_id: str, updates: dict) -> None:
    with _RUNS_LOCK:
        runs = _read_runs()
        for index in range(len(runs) - 1, -1, -1):
            if runs[index].get("execution_id") == execution_id:
                runs[index].update(updates)
                _write_runs(runs)
                return


def _headers(token: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def is_kestra_enabled() -> bool:
    return bool(_config()["enabled"])


def trigger_memory_summary(
    *,
    memory_path: str = "storage/memory.json",
    reason: str = "manual",
) -> dict:
    """
    Trigger the configured Kestra summarization workflow.
    """
    cfg = _config()
    if not cfg["enabled"]:
        return {"success": False, "status": "disabled", "message": "KESTRA_ENABLED is false"}

    if not cfg["api_url"] or not cfg["namespace"] or not cfg["flow_id"]:
        return {
            "success": False,
            "status": "misconfigured",
            "message": "Missing one of KESTRA_API_URL, KESTRA_NAMESPACE, KESTRA_FLOW_ID",
        }

    endpoint = f"{cfg['api_url']}/api/v1/executions/{cfg['namespace']}/{cfg['flow_id']}"
    payload = {
        "inputs": {"memory_path": memory_path},
        "labels": [
            {"key": "source", "value": "autogenesis"},
            {"key": "reason", "value": reason[:80] or "manual"},
        ],
    }

    try:
        response = requests.post(
            endpoint,
            json=payload,
            headers=_headers(cfg["api_token"]),
            timeout=cfg["timeout_seconds"],
        )
        data = {}
        try:
            data = response.json() if response.content else {}
        except Exception:
            data = {"raw": response.text[:400]}

        if response.status_code >= 400:
            run = {
                "timestamp": _utc_now_iso(),
                "status": "failed",
                "reason": reason,
                "memory_path": memory_path,
                "http_status": response.status_code,
                "message": data.get("message") if isinstance(data, dict) else response.text[:400],
            }
            _append_run(run)
            return {"success": False, "status": "failed", "message": run["message"], "http_status": response.status_code}

        execution_id = ""
        if isinstance(data, dict):
            execution_id = (
                str(data.get("id") or "")
                or str(data.get("executionId") or "")
                or str((data.get("execution") or {}).get("id") or "")
            ).strip()

        run = {
            "timestamp": _utc_now_iso(),
            "status": "triggered",
            "reason": reason,
            "memory_path": memory_path,
            "execution_id": execution_id,
            "http_status": response.status_code,
        }
        _append_run(run)
        return {
            "success": True,
            "status": "triggered",
            "execution_id": execution_id or None,
            "http_status": response.status_code,
        }
    except requests.RequestException as exc:
        run = {
            "timestamp": _utc_now_iso(),
            "status": "failed",
            "reason": reason,
            "memory_path": memory_path,
            "message": str(exc),
        }
        _append_run(run)
        return {"success": False, "status": "failed", "message": str(exc)}


def fetch_execution(execution_id: str) -> dict:
    """
    Fetch execution status from Kestra and persist latest state.
    """
    cfg = _config()
    if not cfg["enabled"]:
        return {"success": False, "status": "disabled", "message": "KESTRA_ENABLED is false"}
    if not execution_id:
        return {"success": False, "status": "invalid", "message": "execution_id is required"}

    endpoint = f"{cfg['api_url']}/api/v1/executions/{execution_id}"
    try:
        response = requests.get(
            endpoint,
            headers=_headers(cfg["api_token"]),
            timeout=cfg["timeout_seconds"],
        )
        data = {}
        try:
            data = response.json() if response.content else {}
        except Exception:
            data = {"raw": response.text[:400]}

        if response.status_code >= 400:
            return {
                "success": False,
                "status": "failed",
                "message": data.get("message") if isinstance(data, dict) else response.text[:400],
                "http_status": response.status_code,
            }

        state = ""
        if isinstance(data, dict):
            state = str((data.get("state") or {}).get("current") or data.get("state") or "").lower()
        update = {
            "status": state or "unknown",
            "last_checked_at": _utc_now_iso(),
            "http_status": response.status_code,
        }
        _update_run(execution_id, update)
        return {"success": True, "status": state or "unknown", "execution_id": execution_id, "data": data}
    except requests.RequestException as exc:
        return {"success": False, "status": "failed", "message": str(exc)}


def get_kestra_status(limit: int = 10) -> dict:
    """
    Return current Kestra config summary and run history.
    """
    cfg = _config()
    with _RUNS_LOCK:
        runs = _read_runs()
        trimmed = list(reversed(runs[-max(1, limit) :]))
    return {
        "enabled": cfg["enabled"],
        "api_url": cfg["api_url"],
        "namespace": cfg["namespace"],
        "flow_id": cfg["flow_id"],
        "has_api_token": bool(cfg["api_token"]),
        "runs": trimmed,
    }
