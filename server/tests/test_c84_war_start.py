from datetime import datetime, timezone

from services.horary.war_start import evaluate_war_start_threshold
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.models import CompletedAnalysis, EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.adapter import analyze
from services.horary.explanation import build_user_result


def _snapshot(**overrides):
    base = {
        "proposition_type": "WAR_START",
        "role_bindings": [
            {"role": "COUNTRY_STATE", "entity": "A", "radical_house": 10, "ruler": "Mars"},
            {"role": "OPPOSING_SIDE", "entity": "B", "radical_house": 7, "ruler": "Moon"},
        ],
        "existing_conflict_state": "NO_KNOWN_EXISTING_CONFLICT",
        "commencement_evidence": True,
        "armed_character_evidence": True,
        "negotiation_only": False,
        "isolated_contact_only": False,
        "continuation_of_existing_war": False,
    }
    base.update(overrides)
    return base


def test_complete_direct_threshold_returns_yes_without_astronomical_recalculation():
    result = evaluate_war_start_threshold(
        _snapshot(), direct_verified=True, selected_route="DIRECT_PERFECTION",
        direct_evidence={"direct_perfection_verified": True}, resolution_status="CERTIFIED",
    )
    assert result["status"] == "YES"
    assert "COMMENCEMENT_THRESHOLD_SATISFIED" in result["reason_codes"]


def test_existing_conflict_and_isolated_contact_are_not_war_start():
    existing = evaluate_war_start_threshold(
        _snapshot(existing_conflict_state="EXISTING_CONFLICT"), direct_verified=True,
        selected_route="DIRECT_PERFECTION", direct_evidence={}, resolution_status="CERTIFIED",
    )
    contact = evaluate_war_start_threshold(
        _snapshot(isolated_contact_only=True), direct_verified=True,
        selected_route="DIRECT_PERFECTION", direct_evidence={}, resolution_status="CERTIFIED",
    )
    assert existing["status"] == contact["status"] == "CANNOT_DETERMINE"


def test_terminal_blocker_returns_prevented_only_for_admitted_route():
    result = evaluate_war_start_threshold(
        _snapshot(), direct_verified=True, selected_route="DIRECT_PERFECTION",
        direct_evidence={}, resolution_status="CERTIFIED",
        blockers=({"blocker_type": "PROHIBITION", "terminal": True},),
    )
    assert result["status"] == "PREVENTED"


def test_war_start_semantics_are_distinct_from_contact_and_attack():
    war = classify_subject_entity_v21("Чи почнеться війна між Німеччиною та Росією?")
    contact = classify_subject_entity_v21("Чи буде збройне зіткнення між Німеччиною та Росією?")
    attack = classify_subject_entity_v21("Чи нападе Росія на Німеччину?")
    assert war.proposition_type == "WAR_START"
    assert contact.proposition_type == "ARMED_CONTACT_BETWEEN_SIDES"
    assert attack.proposition_type == "FOREIGN_ATTACK_ON_COUNTRY"


def test_real_c82_path_is_human_readable_and_fail_closed():
    question = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(question, armed_contact_home_side="Germany")
    result = analyze(HoraryAnalysisRequest(
        question=question,
        event=EventRequest(datetime="2026-09-26T12:00:00+02:00", timezone="Europe/Berlin", latitude=51.65, longitude=6.62),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT", subject_entity_v2_1=entity,
    ))
    assert result.analysis.final_judgment["status"] == "CANNOT_DETERMINE"
    user = build_user_result(CompletedAnalysis(analysis=result.analysis, analysis_sha256=result.analysis_sha256))
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert "сертифікованих даних" not in user["judgment_reason"]
    assert user["timing"]["available"] is False
