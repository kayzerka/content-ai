from datetime import datetime, timezone

from horary_engine.chart import build_chart_from_event
from horary_engine.event import HoraryEvent
from horary_engine.multi_role import HoraryPropositionV1, PropositionFamily, resolve_multi_role_proposition
from services.horary.adapter import analyze
from services.horary.explanation import build_grounding_payload, explanation_provider_prompt
from services.horary.models import CompletedAnalysis, HoraryAnalysisRequest
from services.horary.multi_role import resolve_directional_proposition
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.serialization import analysis_sha256


def _request(entity, question="Чи поверне чоловік мені мої гроші?"):
    return HoraryAnalysisRequest.model_validate({
        "question": question,
        "event": {"datetime": "2026-09-22T12:00:00+02:00", "timezone": "Europe/Berlin", "latitude": 51.6586, "longitude": 6.6178},
        "house": {"mode": "RADICAL", "radical_house": 1},
        "subject_entity_v2_1": entity.model_dump(mode="json"),
    })


def test_directional_fixture_resolves_all_role_houses_and_judgment_is_not_certified():
    entity = classify_subject_entity_v21("Чи поверне чоловік мені мої гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity))
    roles = {item["role_id"]: item for item in result.analysis.proposition["roles"]}
    assert {key: roles[key]["resulting_radical_house"] for key in ("creditor", "owned_money", "debtor", "debtor_resources")} == {"creditor": 1, "owned_money": 2, "debtor": 7, "debtor_resources": 8}
    assert result.analysis.proposition["judgment_status"] == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"
    assert result.analysis.final_judgment is None


def test_grounding_exposes_roles_without_outcome_judgment():
    entity = classify_subject_entity_v21("Чи поверне чоловік мені мої гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity))
    payload = build_grounding_payload(CompletedAnalysis(analysis=result.analysis, analysis_sha256=result.analysis_sha256))
    assert payload.proposition["proposition_family"] == "MULTI_ROLE_DIRECTIONAL"
    assert "ROLE:creditor:HOUSE" in payload.fact_ids
    assert payload.final_judgment["status"] == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"
    prompt = explanation_provider_prompt(payload)
    assert "FINAL_JUDGMENT_AVAILABLE=NO" in prompt
    assert "MULTI_ROLE_BOUNDARY" in prompt


def test_reversed_direction_reverses_owner_and_role_houses():
    entity = classify_subject_entity_v21("Чи поверну я чоловікові його гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity, "Чи поверну я чоловікові його гроші?"))
    roles = {item["role_id"]: item for item in result.analysis.proposition["roles"]}
    assert roles["creditor"]["resulting_radical_house"] == 7
    assert roles["owned_money"]["resulting_radical_house"] == 8
    assert roles["debtor"]["resulting_radical_house"] == 1
    assert roles["debtor_resources"]["resulting_radical_house"] == 2


def test_cross_turned_question_preserves_questioner_without_making_them_creditor():
    entity = classify_subject_entity_v21("Чи поверне чоловік дитині її гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity, "Чи поверне чоловік дитині її гроші?"))
    roles = {item["role_id"]: item for item in result.analysis.proposition["roles"]}
    assert result.analysis.subject_entity_v2_1.questioner["role"] == "CLIENT_IS_QUERENT"
    assert roles["creditor"]["resulting_radical_house"] == 5
    assert roles["owned_money"]["resulting_radical_house"] == 6
    assert roles["debtor"]["resulting_radical_house"] == 7
    assert roles["debtor_resources"]["resulting_radical_house"] == 8


def test_same_planet_roles_remain_distinct():
    event = HoraryEvent.from_utc(utc_datetime=datetime(2024, 1, 1, tzinfo=timezone.utc), timezone_name="Europe/Berlin", latitude=51.65, longitude=6.61)
    chart = build_chart_from_event(event)
    prop = HoraryPropositionV1("HORARY_PROPOSITION_V1", PropositionFamily.MULTI_ROLE_DIRECTIONAL.value, {}, None, None, (), None, (), "NONE", "TEST", "C42.18", "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED", ())
    resolved = resolve_multi_role_proposition(chart=chart, proposition=prop, role_specs=(
        {"role_id": "role_a", "role_type": "CREDITOR", "entity_ref": {"kind": "PERSON"}, "base_house": 1, "relative_house": None, "doctrine_rule_id": "TEST"},
        {"role_id": "role_b", "role_type": "DEBTOR", "entity_ref": {"kind": "PERSON"}, "base_house": 8, "relative_house": None, "doctrine_rule_id": "TEST"},
    ))
    assert resolved.roles[0].role_id != resolved.roles[1].role_id
    assert resolved.roles[0].planet == resolved.roles[1].planet == "Venus"
    assert resolved.role_pair_evidence[0].status == "SAME_PLANET_ROLE_COLLISION"


def test_certified_brother_relationship_binds_without_judgment():
    entity = classify_subject_entity_v21("Чи поверне брат мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    proposition, status = resolve_directional_proposition(entity, build_chart_from_event(HoraryEvent.from_utc(utc_datetime=datetime(2026, 9, 22, 10, tzinfo=timezone.utc), timezone_name="Europe/Berlin", latitude=51.6586, longitude=6.6178)))
    assert proposition is not None
    assert status == "MULTI_ROLE_READY_FOR_EVIDENCE"
    assert proposition.judgment_status == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"


def test_house_assistant_labels_multi_role_without_single_house_lie():
    entity = classify_subject_entity_v21("Чи поверне чоловік мені мої гроші?", questioner_role="CLIENT_IS_QUERENT")
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.structure_type == "MULTI_ROLE"
    assert recommendation.radical_house is None
    assert "CREDITOR" in recommendation.role_requirements


def test_new_proposition_is_hash_bound_and_round_trippable():
    entity = classify_subject_entity_v21("Чи поверне чоловік мені мої гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity))
    assert result.analysis_sha256 == analysis_sha256(result.analysis)
    dumped = result.analysis.model_dump(mode="json")
    assert "proposition" in dumped
    assert dumped["proposition"]["schema_version"] == "HORARY_PROPOSITION_V1"


def test_multi_role_timing_is_not_eligible_without_composite_judgment():
    entity = classify_subject_entity_v21("Коли чоловік поверне мені мої гроші?", questioner_role="CLIENT_IS_QUERENT")
    result = analyze(_request(entity, "Коли чоловік поверне мені мої гроші?"))
    assert result.analysis.timing_answer["status"] == "MULTI_ROLE_FINAL_JUDGMENT_NOT_CERTIFIED"
    assert result.analysis.timing_candidates == []
