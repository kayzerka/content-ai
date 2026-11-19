from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def test_real_war_start_exposes_route_subconditions_without_orb_bypass():
    q = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(q, armed_contact_home_side="Germany")
    analysis = analyze(HoraryAnalysisRequest(
        question=q,
        event=EventRequest(datetime="2026-09-26T12:00:00+02:00", timezone="Europe/Berlin", latitude=51.65, longitude=6.62),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )).analysis
    route = analysis.final_judgment["valid_future_event_route"]
    assert route["canonical_principals_valid"] is True
    assert route["major_aspect_relation"] == "CONJUNCTION"
    assert route["applying"] is True
    assert route["within_current_orb"] is False
    assert route["effective_orb_deg"] == 7.0
    assert route["future_exactness_exists"] is True
    assert route["exactness_before_station"] is False
    assert route["refranation_clear"] is False
    assert route["route_admitted"] is False
    assert route["decisive_failure"] == "CURRENT_ORB_GATE"
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"


def test_unknown_conflict_state_is_explicit_and_fail_closed():
    q = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(q, armed_contact_home_side="Germany")
    analysis = analyze(HoraryAnalysisRequest(
        question=q,
        event=EventRequest(datetime="2026-09-26T12:00:00+02:00", timezone="Europe/Berlin", latitude=51.65, longitude=6.62),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )).analysis
    assert analysis.proposition["existing_conflict_state"] == "UNKNOWN"
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"
    assert any(item["rule_id"] == "PM_H2.1" and item["root_cause_class"] == "J"
               for item in analysis.final_judgment["atomic_trace"])
