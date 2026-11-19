import pytest
from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, QuestionerPerspective, TimingIntent, TurnedHouseRequest

from services.horary.doctrine_registry import REGISTRY, resolve_doctrine
from services.horary.subject_entity_v21 import classify_subject_entity_v21


@pytest.mark.parametrize("question", [
    "Коли закінчиться війна України з Росією?",
    "Коли закінчиться війна Росії з Україною?",
    "When will the war between Ukraine and Russia end?",
])
def test_c57_registry_match_without_perspective_is_fail_closed(question):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    result = resolve_doctrine(entity)
    assert result.match is True
    assert result.doctrine_id == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    assert result.doctrine_status == "CERTIFIED"
    assert result.perspective_required is True
    assert result.clarification_required is True
    assert result.apply_allowed is False
    assert result.failure_reason == "PERSPECTIVE_REQUIRED_HOME_SIDE"


def test_c57_registry_explicit_home_side_returns_only_certified_h1_h7():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    result = resolve_doctrine(entity)
    assert result.match is True
    assert result.apply_allowed is True
    assert [(b.role, b.entity, b.house) for b in result.house_bindings] == [
        ("HOME_SIDE", "Ukraine", 1),
        ("OPPOSING_SIDE", "Russia", 7),
    ]


def test_registry_does_not_use_mention_order_as_perspective():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна Росії з Україною?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = resolve_doctrine(entity)
    assert result.doctrine_id == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    assert result.apply_allowed is False


def test_unknown_semantic_family_has_no_match():
    entity = classify_subject_entity_v21(
        "Чи буде війна в Німеччині у 2027 році?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = resolve_doctrine(entity)
    assert result.match is False
    assert result.doctrine_status == "UNSUPPORTED"
    assert result.apply_allowed is False


def test_unsupported_semantic_family_is_distinct_from_unresolved_doctrine():
    entity = classify_subject_entity_v21(
        "Чи одружиться брат?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = resolve_doctrine(entity)
    assert result.match is False
    assert result.doctrine_status == "UNRESOLVED"


def test_semantically_incomplete_family_is_unsupported():
    entity = classify_subject_entity_v21(
        "Що буде з боргом?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = resolve_doctrine(entity)
    assert result.match is False
    assert result.doctrine_status == "UNSUPPORTED"


def test_registry_contains_only_certified_entries():
    assert REGISTRY
    assert all(contract.status == "CERTIFIED" for contract in REGISTRY)


def _engine_request(entity):
    return HoraryAnalysisRequest(
        question="Коли закінчиться війна України з Росією?",
        event=EventRequest(
            datetime="2026-01-01T12:00:00+00:00",
            timezone="UTC", latitude=50.45, longitude=30.52,
        ),
        house=TurnedHouseRequest(mode="TURNED", reference_house=1, turned_house_number=7),
        proposition_type="WAR_END", timing_requested=True,
        timing_intent=TimingIntent.WHEN,
        questioner_perspective=QuestionerPerspective.CLIENT_IS_QUERENT,
        subject_entity_v2_1=entity,
    )


def test_engine_rejects_unresolved_c57_binding_at_admission_boundary():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = analyze(_engine_request(entity))
    assert result.status == "COMPLETED_ANALYSIS"
    assert result.analysis.proposition["judgment_status"] == "PERSPECTIVE_REQUIRED"
    assert result.analysis.proposition["role_bindings"] == []


def test_engine_receives_only_registry_certified_c57_bindings():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    result = analyze(_engine_request(entity))
    proposition = result.analysis.proposition
    assert proposition["doctrine_rule_id"] == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    assert [(item["role"], item["radical_house"]) for item in proposition["role_bindings"][:2]] == [
        ("CONFLICT_SIDE", 1), ("OPPOSING_SIDE", 7)
    ]
