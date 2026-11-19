"""C154-F47: independent timing-system transport at the real calculation boundary."""

from test_c154_f45_semantic_judgment_pipeline import _apply_payload
from services.horary.adapter import analyze
from services.horary.models import ChartCalculationRequest


def test_requested_timing_exposes_lilly_frawley_and_engine_independently():
    request = ChartCalculationRequest.model_validate(_apply_payload())
    result = analyze(request)
    assert result.status == "COMPLETED_ANALYSIS"
    analysis = result.analysis
    branches = analysis.timing_system_results
    assert set((branches or {}).keys()) >= {"schema_version", "lilly", "frawley"}
    assert branches["lilly"][0]["system"] == "LILLY"
    assert branches["frawley"][0]["system"] == "FRAWLEY"
    assert branches["lilly"][0]["status"] == "LILLY_TIMING_NOT_ELIGIBLE"
    assert branches["frawley"][0]["status"] == "FRAWLEY_TIMING_NOT_ELIGIBLE"
    assert branches["lilly"][0]["doctrine_version"] == "HORAR_LILLY_TIMING_DOCTRINE_V1"
    assert branches["frawley"][0]["doctrine_version"] == "HORAR_FRAWLEY_TIMING_DOCTRINE_V1"
    # The canonical Engine route remains its own evidence stream. No source
    # system can manufacture a date when the event/perfection gate is closed.
    assert analysis.timing_answer["status"] == "TIMING_NOT_ELIGIBLE"
    assert analysis.timing_candidates[0]["symbolic_timing"]["status"] != "UNIT_CERTIFIED"
    assert all(record.get("symbolic_value") is None for key in ("lilly", "frawley") for record in branches[key])


def test_f57_runs_two_isolated_canonical_engine_contexts():
    payload = _apply_payload()
    payload["semantic_metadata"] = {"proposition": {
        "lilly_subject_base_house": 10,
        "lilly_event_house": 5,
        "frawley_subject_role": "FOREIGN_RULER",
        "foreign_context_confirmed": True,
    }}
    analysis = analyze(ChartCalculationRequest.model_validate(payload)).analysis
    assert analysis.lilly["engine_result"]["doctrine"] == "WILLIAM_LILLY"
    assert (analysis.lilly["engine_result"]["subject_house"], analysis.lilly["engine_result"]["event_house"]) == (10, 5)
    assert analysis.frawley["engine_result"]["doctrine"] == "JOHN_FRAWLEY"
    assert (analysis.frawley["engine_result"]["subject_house"], analysis.frawley["engine_result"]["event_house"]) == (6, 1)
    assert analysis.frawley["engine_result"]["additional_event_houses"] == [8]
    assert analysis.frawley["engine_result"]["additional_event_results"][0]["event_house"] == 8
    assert analysis.lilly["engine_result"]["timing_diagnostics"][0]["querent"] == "Mercury"
    assert analysis.lilly["engine_result"]["timing_diagnostics"][0]["quesited"] == "Mars"
    assert analysis.lilly["engine_result"]["event_interpretation_allowed"] is False
    assert analysis.frawley["engine_result"]["prediction_certified"] is False
