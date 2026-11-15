"""Content-layer adapter for independently persisted timing systems."""
from __future__ import annotations

from horary_engine.dual_timing import DualTimingStatus, TimingSystem

LILLY_POLICY_VERSION = "LILLY_SYMBOLIC_TIMING_V1"
FRAWLEY_POLICY_VERSION = "FRAWLEY_SYMBOLIC_TIMING_V1"


def _result(system, policy, candidate, event_semantics, timing_intent):
    raw = candidate.get("raw_timing_evidence") or {}
    symbolic = candidate.get("symbolic_timing") or {}
    status = symbolic.get("status")
    if timing_intent in {"BY_DEADLINE", "WITHIN_PERIOD", "WHEN_DID_IT_HAPPEN", "TIME_SINCE", "REMAINING_DURATION"}:
        result_status = DualTimingStatus.INTENT_NOT_IMPLEMENTED.value
    elif status in {"SYMBOLIC_TIMING_NOT_ELIGIBLE", "TIMING_NOT_ELIGIBLE"} or not candidate.get("route_id"):
        result_status = DualTimingStatus.NOT_ELIGIBLE.value
    elif status == "UNIT_AMBIGUOUS":
        result_status = DualTimingStatus.UNIT_AMBIGUOUS.value
    elif status == "UNIT_NOT_EVALUABLE":
        result_status = DualTimingStatus.NOT_EVALUABLE.value
    elif status == "UNIT_CERTIFIED":
        # No source-frozen Lilly/Frawley unit resolver has been approved yet.
        # Preserve the common evidence without relabelling project policy.
        result_status = DualTimingStatus.DOCTRINE_UNRESOLVED.value
    else:
        result_status = DualTimingStatus.NOT_EVALUABLE.value
    return {
        "system": system, "policy_version": policy,
        "doctrine_provenance": "DOCTRINE_UNRESOLVED" if result_status == "DOCTRINE_UNRESOLVED" else system,
        "status": result_status, "route_id": candidate.get("route_id"),
        "mechanism": candidate.get("mechanism"), "event_semantics": event_semantics,
        "timing_intent": timing_intent,
        "raw_arc_distance_deg": raw.get("raw_arc_distance_deg"),
        "natural_scale": symbolic.get("natural_scale"),
        "symbolic_duration_value": None,
        "symbolic_duration_unit": None,
        "calendar_window_start": None, "calendar_window_end": None,
        "central_estimate": None, "confidence_class": None,
        "reason_codes": ["DOCTRINE_UNRESOLVED"] if result_status == "DOCTRINE_UNRESOLVED" else [result_status],
        "input_evidence_refs": [str(x) for x in raw.get("reason_codes", [])],
        "source_event_id": candidate.get("source_event_id"),
        "timing_event_id": candidate.get("timing_event_id"),
    }


def build_dual_timing_comparison(candidate: dict, *, event_semantics: str, timing_intent: str) -> dict:
    return {
        "lilly": _result(TimingSystem.LILLY.value, LILLY_POLICY_VERSION, candidate, event_semantics, timing_intent),
        "frawley": _result(TimingSystem.FRAWLEY.value, FRAWLEY_POLICY_VERSION, candidate, event_semantics, timing_intent),
    }


def build_dual_timing_candidates(candidates: list[dict], *, event_semantics: str, timing_intent: str) -> list[dict]:
    return [
        {"route_id": candidate.get("route_id"), "mechanism": candidate.get("mechanism"),
         "source_event_id": candidate.get("source_event_id"),
         "timing_event_id": candidate.get("timing_event_id"),
         "lilly": build_dual_timing_comparison(candidate, event_semantics=event_semantics, timing_intent=timing_intent)["lilly"],
         "frawley": build_dual_timing_comparison(candidate, event_semantics=event_semantics, timing_intent=timing_intent)["frawley"]}
        for candidate in candidates
    ]
