from datetime import datetime, timezone

from services.horary.adapter import analyze
from services.horary.explanation import build_user_result
from services.horary.models import (
    CompletedAnalysis,
    EventRequest,
    HoraryAnalysisRequest,
    RadicalHouseRequest,
)
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from horary_engine.chart import build_chart_from_event
from horary_engine.event import HoraryEvent
from horary_engine.integration import resolve_canonical_event_significators
from horary_engine.moon_contact_evidence import _role as resolve_moon_contact_role


def _request(question: str, entity=None):
    return HoraryAnalysisRequest(
        question=question,
        event=EventRequest(
            datetime="2026-09-26T12:00:00+02:00",
            timezone="Europe/Berlin",
            latitude=51.65,
            longitude=6.62,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )


def test_war_start_real_path_keeps_canonical_roles_and_fails_closed_for_missing_doctrine():
    question = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Germany",
    )
    result = analyze(_request(question, entity))
    assert result.status == "COMPLETED_ANALYSIS"
    analysis = result.analysis
    event = analysis.event_contract
    assert entity.proposition_type == "WAR_START"
    assert entity.timing_intent == "BY_DEADLINE"
    assert {role["entity"] for role in event["roles"]} >= {"Germany", "Russia"}
    assert event["significators"]["querent"]["role"] == "COUNTRY_STATE"
    assert event["significators"]["quesited"]["role"] == "OPPOSING_SIDE"
    assert analysis.perfection["querent_planet"] == event["significators"]["querent"]["planet"]
    assert analysis.perfection["quesited_planet"] == event["significators"]["quesited"]["planet"]
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"
    assert analysis.final_judgment["event_id"] == event["event_id"]
    assert event["timing_event"] is None

    user = build_user_result(
        CompletedAnalysis(analysis=analysis, analysis_sha256=result.analysis_sha256)
    )
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert "Карта не дозволяє" in user["answer_label"]
    assert user["timing"]["available"] is False


def test_war_start_is_not_armed_contact_yes_or_war_end():
    question = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Germany",
    )
    analysis = analyze(_request(question, entity)).analysis
    assert analysis.event_contract["proposition_family"] == "WAR_START"
    assert analysis.event_contract["event_type"] != "END_EVENT_UNRESOLVED"
    assert (analysis.proposition or {}).get("judgment_status") != "WAR_START_YES"
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"


def test_deadline_changes_timing_intent_only():
    with_deadline = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    without_deadline = "Чи почнеться війна між Німеччиною та Росією?"
    a = classify_subject_entity_v21(with_deadline, armed_contact_home_side="Germany")
    b = classify_subject_entity_v21(without_deadline, armed_contact_home_side="Germany")
    assert a.proposition_type == b.proposition_type == "WAR_START"
    assert a.primary_subject.name == b.primary_subject.name == "Germany"
    assert a.counterparty.name == b.counterparty.name == "Russia"
    assert a.timing_intent == "BY_DEADLINE"
    assert b.timing_intent == "NONE"


def test_war_end_remains_separate_and_fail_closed():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна між Німеччиною та Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Germany",
    )
    analysis = analyze(_request("Коли закінчиться війна між Німеччиною та Росією?", entity)).analysis
    assert entity.proposition_type == "WAR_END"
    assert analysis.event_contract["proposition_family"] == "WAR_END"
    assert analysis.event_contract["event_type"] == "WAR_END"
    assert analysis.event_contract["timing_event"] is None
    assert analysis.final_judgment is None


def test_directional_public_event_gets_structured_cannot_determine_judgment():
    question = "Чи нападе Росія на Німеччину?"
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = analyze(_request(question, entity))
    assert result.status == "COMPLETED_ANALYSIS"
    analysis = result.analysis
    event = analysis.event_contract
    assert entity.proposition_type == "FOREIGN_ATTACK_ON_COUNTRY"
    assert event["proposition_family"] == "DIRECTIONAL_PUBLIC_EVENT"
    assert event["significators"]["querent"]["radical_house"] == 10
    assert event["significators"]["quesited"]["radical_house"] == 7
    assert analysis.perfection["querent_planet"] == event["significators"]["querent"]["planet"]
    assert analysis.perfection["quesited_planet"] == event["significators"]["quesited"]["planet"]
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"
    assert analysis.final_judgment["event_id"] == event["event_id"]
    assert analysis.final_judgment["reason_codes"] == ["JUDGMENT_DOCTRINE_MISSING"]

    user = build_user_result(
        CompletedAnalysis(analysis=analysis, analysis_sha256=result.analysis_sha256)
    )
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert "Система перевірила" in user["judgment_reason"]


def test_moon_evidence_resolves_canonical_event_role_for_contacted_planet():
    chart = build_chart_from_event(
        HoraryEvent.from_utc(
            utc_datetime=datetime(2026, 9, 26, 10, tzinfo=timezone.utc),
            timezone_name="Europe/Berlin",
            latitude=51.65,
            longitude=6.62,
        )
    )
    significators = resolve_canonical_event_significators(
        chart, 10, 7, principal_a_role="SUBJECT_COUNTRY", principal_b_role="OPEN_OPPOSING_PARTY"
    )
    subject_planet = significators.querent.planet
    assert resolve_moon_contact_role(subject_planet, significators) == "SUBJECT_COUNTRY"
