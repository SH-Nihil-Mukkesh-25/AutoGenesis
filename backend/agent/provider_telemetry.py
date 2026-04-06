"""
Provider telemetry — centralized observability for AI provider calls.

Thread-safe circular buffer stores recent call records.
Provides aggregate summaries for the /metrics endpoint.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field, asdict


@dataclass
class ProviderCallRecord:
    """Single provider API call record."""
    provider: str
    model: str
    mode: str
    latency_ms: float
    success: bool
    error: str = ""
    tokens_used: int = 0
    timestamp: float = field(default_factory=time.time)
    attempt: int = 1
    retries_needed: int = 0


_BUFFER_SIZE = 500
_records: deque[ProviderCallRecord] = deque(maxlen=_BUFFER_SIZE)
_lock = threading.Lock()
_startup_time = time.time()

# Aggregate counters (never reset)
_counters = {
    "total_calls": 0,
    "total_successes": 0,
    "total_failures": 0,
    "total_retries": 0,
    "total_latency_ms": 0.0,
    "total_tokens": 0,
}
_per_provider: dict[str, dict] = {}


def record_call(record: ProviderCallRecord) -> None:
    """Record a provider call for telemetry."""
    with _lock:
        _records.append(record)
        _counters["total_calls"] += 1
        _counters["total_latency_ms"] += record.latency_ms
        _counters["total_tokens"] += record.tokens_used
        _counters["total_retries"] += record.retries_needed
        if record.success:
            _counters["total_successes"] += 1
        else:
            _counters["total_failures"] += 1

        # Per-provider tracking
        provider = record.provider
        if provider not in _per_provider:
            _per_provider[provider] = {
                "calls": 0, "successes": 0, "failures": 0,
                "total_latency_ms": 0.0, "total_tokens": 0,
            }
        prov = _per_provider[provider]
        prov["calls"] += 1
        prov["total_latency_ms"] += record.latency_ms
        prov["total_tokens"] += record.tokens_used
        if record.success:
            prov["successes"] += 1
        else:
            prov["failures"] += 1


def get_telemetry_summary() -> dict:
    """Aggregate telemetry for the /metrics endpoint."""
    with _lock:
        total = _counters["total_calls"] or 1
        provider_summaries = {}
        for prov_name, prov_data in _per_provider.items():
            prov_total = prov_data["calls"] or 1
            provider_summaries[prov_name] = {
                "total_calls": prov_data["calls"],
                "success_rate": round(prov_data["successes"] / prov_total, 4),
                "avg_latency_ms": round(prov_data["total_latency_ms"] / prov_total, 1),
                "total_tokens": prov_data["total_tokens"],
            }

        return {
            "total_calls": _counters["total_calls"],
            "total_successes": _counters["total_successes"],
            "total_failures": _counters["total_failures"],
            "total_retries": _counters["total_retries"],
            "success_rate": round(_counters["total_successes"] / total, 4),
            "avg_latency_ms": round(_counters["total_latency_ms"] / total, 1),
            "total_tokens": _counters["total_tokens"],
            "uptime_seconds": round(time.time() - _startup_time, 1),
            "buffer_size": len(_records),
            "providers": provider_summaries,
        }


def get_recent_calls(limit: int = 50) -> list[dict]:
    """Return the most recent call records for debugging."""
    with _lock:
        recent = list(_records)[-max(1, min(limit, _BUFFER_SIZE)):]
        return [asdict(r) for r in recent]


def get_provider_latency_stats() -> dict[str, dict]:
    """Return per-provider latency statistics from recent buffer."""
    with _lock:
        stats: dict[str, list[float]] = {}
        for record in _records:
            stats.setdefault(record.provider, []).append(record.latency_ms)

        result = {}
        for provider, latencies in stats.items():
            sorted_lat = sorted(latencies)
            count = len(sorted_lat)
            result[provider] = {
                "count": count,
                "avg_ms": round(sum(sorted_lat) / count, 1),
                "p50_ms": round(sorted_lat[count // 2], 1),
                "p95_ms": round(sorted_lat[int(count * 0.95)], 1) if count >= 20 else None,
                "min_ms": round(sorted_lat[0], 1),
                "max_ms": round(sorted_lat[-1], 1),
            }
        return result
