"""Immutable transport for doctrine-specific Engine timing results."""
from __future__ import annotations

from typing import Any


DUAL_TIMING_RESULTS_SCHEMA_VERSION = "DUAL_TIMING_SYSTEM_RESULTS_V1"


def _items(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _snapshot(system: str, result: Any) -> dict[str, Any]:
    if not hasattr(result, "to_dict"):
        raise TypeError(f"{system} timing result must expose to_dict()")
    data = result.to_dict()
    if not isinstance(data, dict):
        raise TypeError(f"{system} timing result serialization must be an object")
    snapshot = dict(data)
    snapshot.setdefault("system", system)
    snapshot.setdefault("mechanism", "DIRECT")
    if snapshot["system"] != system:
        raise ValueError("timing result system does not match its persistence branch")
    if not snapshot.get("doctrine_version") or "status" not in snapshot:
        raise ValueError("timing result doctrine and status are required")
    return snapshot


def build_timing_system_results(
    lilly_results: Any = None,
    frawley_results: Any = None,
    *,
    source_event_id: str | None = None,
    timing_event_id: str | None = None,
) -> dict[str, Any]:
    """Build route-preserving dual timing data without calculating astrology."""
    def branch(system: str, values: Any) -> list[dict[str, Any]]:
        records = [_snapshot(system, value) for value in _items(values)]
        if source_event_id is not None:
            for record in records:
                record.setdefault("source_event_id", source_event_id)
                if timing_event_id is not None:
                    record.setdefault("timing_event_id", timing_event_id)
        records.sort(key=lambda item: (
            str(item.get("route_id") or ""),
            str(item.get("mechanism") or ""),
            str(item.get("status") or ""),
        ))
        return records

    return {
        "schema_version": DUAL_TIMING_RESULTS_SCHEMA_VERSION,
        "lilly": branch("LILLY", lilly_results),
        "frawley": branch("FRAWLEY", frawley_results),
    }


__all__ = ["DUAL_TIMING_RESULTS_SCHEMA_VERSION", "build_timing_system_results"]
