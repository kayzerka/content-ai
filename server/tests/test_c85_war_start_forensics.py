from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest, CompletedAnalysis
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.explanation import build_user_result
from services.horary.serialization import analysis_sha256


def _real(question: str):
    entity = classify_subject_entity_v21(question, armed_contact_home_side="Germany")
    return analyze(HoraryAnalysisRequest(
        question=question,
        event=EventRequest(datetime="2026-09-26T12:00:00+02:00", timezone="Europe/Berlin", latitude=51.65, longitude=6.62),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )).analysis


def test_c85_threshold_trace_is_atomic_and_preserves_event_pair():
    analysis = _real("Чи почнеться війна між Німеччиною та Росією у 2027 році?")
    judgment = analysis.final_judgment
    ids = {item["rule_id"] for item in judgment["atomic_trace"]}
    assert {"PM_H1.1", "PM_H1.3", "PM_H1.10", "PM_H2.1", "PM_H3.1"} <= ids
    event = analysis.event_contract
    assert [(r["role"], r["radical_house"]) for r in event["roles"][:2]] == [
        ("COUNTRY_STATE", 10), ("OPPOSING_SIDE", 7)
    ]
    assert event["significators"]["querent"]["planet"] == "Mercury"
    assert event["significators"]["quesited"]["planet"] == "Venus"
    assert analysis.perfection["direct"]["querent_planet"] == "Mercury"
    assert analysis.perfection["direct"]["quesited_planet"] == "Venus"


def test_c85_reason_exposes_first_decisive_failure_and_does_not_claim_no():
    analysis = _real("Чи почнеться війна між Німеччиною та Росією у 2027 році?")
    judgment = analysis.final_judgment
    assert judgment["status"] == "CANNOT_DETERMINE"
    assert judgment["atomic_trace"]
    first = next(item for item in judgment["atomic_trace"] if item["status"] in {"FAIL", "UNRESOLVED"})
    assert first["rule_id"] == "PM_H1.3"
    assert first["root_cause_class"] in {"A", "K"}
    assert "exactness" in judgment["deterministic_reason"]
    user = build_user_result(CompletedAnalysis(analysis=analysis, analysis_sha256=analysis_sha256(analysis)))
    assert "exactness" not in user["answer_summary"]
    assert "exactness" in user["technical_details"]["deterministic_reason"]


def test_c85_contact_diagnostic_remains_separate_from_war_start():
    analysis = _real("Чи почнеться війна між Німеччиною та Росією у 2027 році?")
    diagnostic = analysis.proposition["armed_contact_diagnostic"]
    assert diagnostic["proposition_family"] == "ARMED_CONTACT_BETWEEN_SIDES"
    assert analysis.final_judgment["status"] != "YES"
    assert analysis.event_contract["intent"] == "WAR_START"
