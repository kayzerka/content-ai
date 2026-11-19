from datetime import datetime, timezone

import pytest

from horary_engine.dual_timing_inputs import (
    FrawleyApplyingPlanetInput, FrawleyCandidateUnitRange, FrawleyVolitionInput,
    LillyTimingJudgmentInput, TimingUnit, VolitionState,
)
from horary_engine.frawley_direct_timing import resolve_frawley_direct_timing
from horary_engine.lilly_direct_timing import resolve_lilly_direct_timing

from services.horary.adapter import analyze
from services.horary.models import HoraryAnalysisRequest, HoraryAnalysisPayloadV1
from services.horary.serialization import analysis_sha256
from services.horary.timing_system_persistence import build_timing_system_results


def _request():
    return HoraryAnalysisRequest.model_validate({
        "question": "When will the matter complete?",
        "event": {"datetime": "2026-09-22T12:00:00+02:00", "timezone": "Europe/Berlin", "latitude": 51.6586, "longitude": 6.6178},
        "house": {"mode": "RADICAL", "radical_house": 7},
        "timing_intent": "WHEN",
    })


def _evidence():
    return {
        "mechanism": "DIRECT", "route_id": "DIRECT:dual-1", "status": "TIMING_INPUT_READY",
        "querent": "Venus", "quesited": "Mars", "aspect": "TRINE",
        "raw_arc_distance_deg": 4.5, "querent_sign": "Aries", "quesited_sign": "Taurus",
        "querent_house": 1, "quesited_house": 7,
        "querent_house_condition": "ANGULAR", "quesited_house_condition": "ANGULAR",
        "moon_role": "NOT_A_PRIMARY_SIGNIFICATOR",
    }


def _results():
    evidence = _evidence()
    lilly = resolve_lilly_direct_timing(
        evidence,
        LillyTimingJudgmentInput("DIRECT:dual-1", matter_scale="PROJECT", selected_unit=TimingUnit.MONTHS, accepted=True, reason="Astrologer accepted."),
        intent="WHEN",
    )
    frawley = resolve_frawley_direct_timing(
        evidence,
        FrawleyApplyingPlanetInput("DIRECT:dual-1", "Venus", accepted=True),
        FrawleyCandidateUnitRange(TimingUnit.WEEKS, TimingUnit.MONTHS, TimingUnit.YEARS, accepted=True),
        FrawleyVolitionInput(VolitionState.NATURAL_PROCESS, accepted=True),
        intent="WHEN",
    )
    return lilly, frawley


def test_both_engine_results_are_persisted_independently():
    lilly, frawley = _results()
    result = analyze(_request(), lilly_timing_results=lilly, frawley_timing_results=frawley)
    assert result.status == "COMPLETED_ANALYSIS"
    dual = result.analysis.timing_system_results
    assert dual["schema_version"] == "DUAL_TIMING_SYSTEM_RESULTS_V1"
    assert len(dual["lilly"]) == len(dual["frawley"]) == 1
    assert dual["lilly"][0]["route_id"] == dual["frawley"][0]["route_id"] == "DIRECT:dual-1"
    assert dual["lilly"][0]["doctrine_version"] != dual["frawley"][0]["doctrine_version"]
    assert dual["lilly"][0]["symbolic_value"] == 4.5
    assert dual["frawley"][0]["symbolic_value"] == 4.5


def test_one_system_can_fail_without_filling_the_other():
    lilly, frawley = _results()
    missing_lilly = analyze(_request(), frawley_timing_results=frawley)
    assert missing_lilly.analysis.timing_system_results["lilly"][0]["status"] == "LILLY_TIMING_NOT_ELIGIBLE"
    assert missing_lilly.analysis.timing_system_results["frawley"][0]["status"] == frawley.status.value
    missing_frawley = analyze(_request(), lilly_timing_results=lilly)
    assert missing_frawley.analysis.timing_system_results["frawley"][0]["status"] == "FRAWLEY_TIMING_NOT_ELIGIBLE"
    assert missing_frawley.analysis.timing_system_results["lilly"][0]["status"] == lilly.status.value


def test_multiple_routes_are_preserved_and_sorted_only_for_serialization():
    lilly, frawley = _results()
    lilly2 = resolve_lilly_direct_timing(
        {**_evidence(), "route_id": "DIRECT:dual-2", "raw_arc_distance_deg": 2.25},
        LillyTimingJudgmentInput("DIRECT:dual-2", matter_scale="PROJECT", selected_unit=TimingUnit.WEEKS, accepted=True),
        intent="WHEN",
    )
    data = build_timing_system_results([lilly2, lilly], [frawley])
    assert [item["route_id"] for item in data["lilly"]] == ["DIRECT:dual-1", "DIRECT:dual-2"]
    assert data["frawley"][0]["route_id"] == "DIRECT:dual-1"


def test_dual_results_participate_in_hash_and_are_immutable():
    lilly, frawley = _results()
    one = analyze(_request(), lilly_timing_results=lilly, frawley_timing_results=frawley)
    changed = resolve_lilly_direct_timing(
        {**_evidence(), "raw_arc_distance_deg": 5.0},
        LillyTimingJudgmentInput("DIRECT:dual-1", matter_scale="PROJECT", selected_unit=TimingUnit.MONTHS, accepted=True),
        intent="WHEN",
    )
    two = analyze(_request(), lilly_timing_results=changed, frawley_timing_results=frawley)
    assert one.analysis_sha256 != two.analysis_sha256
    with pytest.raises(TypeError):
        one.analysis.timing_system_results["lilly"] = []


def test_legacy_payload_without_dual_field_remains_valid():
    base = analyze(_request())
    dumped = base.analysis.model_dump(mode="python")
    dumped.pop("timing_system_results", None)
    legacy = HoraryAnalysisPayloadV1.model_validate(dumped)
    assert legacy.timing_system_results is None
    assert analysis_sha256(legacy) == analysis_sha256(legacy)
    assert analysis_sha256(legacy) != analysis_sha256(base.analysis)


def test_prediction_snapshot_contains_no_observed_outcome():
    lilly, frawley = _results()
    result = analyze(_request(), lilly_timing_results=lilly, frawley_timing_results=frawley)
    encoded = result.analysis.timing_system_results
    assert all("actual_event_datetime" not in item for branch in ("lilly", "frawley") for item in encoded[branch])
