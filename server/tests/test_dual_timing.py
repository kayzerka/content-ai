from services.horary.dual_timing import build_dual_timing_candidates


def test_common_candidate_produces_both_independent_policy_results():
    result = build_dual_timing_candidates([
        {
            "mechanism": "DIRECT",
            "route_id": "DIRECT:test",
            "raw_timing_evidence": {"raw_arc_distance_deg": 3.25},
            "symbolic_timing": {"status": "UNIT_CERTIFIED", "natural_scale": "SHORT"},
        },
    ], event_semantics="BEGIN", timing_intent="WHEN")
    assert {item["system"] for item in (result[0]["lilly"], result[0]["frawley"])} == {"LILLY", "FRAWLEY"}
    assert result[0]["lilly"]["status"] == "DOCTRINE_UNRESOLVED"
    assert result[0]["frawley"]["status"] == "DOCTRINE_UNRESOLVED"
    assert result[0]["lilly"]["route_id"] == result[0]["frawley"]["route_id"] == "DIRECT:test"


def test_ineligible_common_candidate_fails_closed_on_both_sides():
    result = build_dual_timing_candidates([
        {"mechanism": "DIRECT", "route_id": None, "symbolic_timing": {"status": "TIMING_NOT_ELIGIBLE"}},
    ], event_semantics="BEGIN", timing_intent="WHEN")
    assert result[0]["lilly"]["status"] == "NOT_ELIGIBLE"
    assert result[0]["frawley"]["status"] == "NOT_ELIGIBLE"
