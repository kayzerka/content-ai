import pytest

from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.house_assistant import recommendation_from_subject_entity_v21


EXPLICIT_PROJECT_SUCCESS = (
    "Чи буде успішним мій проєкт?",
    "Чи буде проєкт успішним?",
    "Чи матиме мій проєкт успіх?",
    "Чи дасть мій проєкт хороший результат?",
)


@pytest.mark.parametrize("question", EXPLICIT_PROJECT_SUCCESS)
def test_explicit_project_success_has_semantic_structure_but_house_fails_closed(question):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.proposition_type == "EVENT_OCCURRENCE"
    assert entity.matter == "PROJECT_SUCCESS"
    assert entity.matter_direction == "PRIMARY_PROJECT_OUTCOME"

    assert entity.primary_subject is not None
    assert entity.primary_subject.kind == "QUESTIONER"
    assert entity.primary_subject.role == "CLIENT_IS_QUERENT"

    assert entity.object_entity is not None
    assert entity.object_entity.kind == "PROJECT"
    assert entity.object_entity.role == "OWN_PROJECT"

    assert "PROJECT_OUTCOME_EVENT_EXPLICIT" in entity.reason_codes

    # Semantic recognition is certified, but house doctrine is intentionally
    # still fail-closed. PROJECT_SUCCESS must not silently become H10 or H2.
    assert rec.proposition_type == "EVENT_OCCURRENCE"
    assert rec.house_source == "UNSUPPORTED"

    assert rec.radical_house is None
    assert rec.base_house is None
    assert rec.turned_house is None
    assert rec.resulting_radical_house is None

    assert rec.structure_type == "MULTI_ROLE"
    assert rec.judgment_status == "JUDGMENT_NOT_CERTIFIED"


GENERIC_SUCCESS_WITHOUT_PROJECT_OBJECT = (
    "Чи буде успіх?",
    "Чи буде це успішно?",
    "Чи буде хороший результат?",
)


@pytest.mark.parametrize("question", GENERIC_SUCCESS_WITHOUT_PROJECT_OBJECT)
def test_generic_success_without_project_object_still_fails_closed(question):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTICALLY_UNCLEAR"
    assert entity.proposition_type == "EVENT_OCCURRENCE"
    assert entity.matter == "UNRESOLVED"

    assert rec.house_source == "UNSUPPORTED"
    assert rec.radical_house is None
    assert rec.base_house is None
    assert rec.turned_house is None
    assert rec.resulting_radical_house is None


def test_explicit_project_completion_remains_h10():
    entity = classify_subject_entity_v21(
        "Чи вдасться мені завершити цей проєкт?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.proposition_type == "SUCCESS_OF_ACTION"
    assert entity.matter == "own project completion"
    assert entity.matter_direction == "PRIMARY_COMPLETES_OWN_PROJECT"

    assert rec.proposition_type == "SUCCESS_OF_ACTION"
    assert rec.house_source == "RADICAL"
    assert rec.radical_house == 10
    assert rec.resulting_radical_house == 10
    assert rec.structure_type == "SINGLE_TARGET"
    assert rec.confidence_class == "DETERMINISTIC"

    assert "LILLY_H10" in rec.doctrine_refs


def test_successful_project_completion_is_completion_not_generic_project_success():
    entity = classify_subject_entity_v21(
        "Чи успішно я завершу проєкт?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.proposition_type == "SUCCESS_OF_ACTION"
    assert entity.matter == "own project completion"
    assert entity.matter_direction == "PRIMARY_COMPLETES_OWN_PROJECT"

    assert "OWN_PROJECT_COMPLETION_EXPLICIT" in entity.reason_codes
    assert "SUCCESS_OF_ACTION_EXPLICIT" in entity.reason_codes

    assert rec.house_source == "RADICAL"
    assert rec.radical_house == 10
    assert rec.resulting_radical_house == 10


def test_explicit_project_profit_remains_h2():
    entity = classify_subject_entity_v21(
        "Чи принесе мій проєкт прибуток?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.proposition_type == "PROFIT_OR_GAIN"
    assert entity.matter == "BUSINESS_PROFIT"

    assert rec.proposition_type == "PROFIT_OR_GAIN"
    assert rec.house_source == "RADICAL"
    assert rec.radical_house == 2
    assert rec.resulting_radical_house == 2
    assert rec.structure_type == "SINGLE_TARGET"
    assert rec.confidence_class == "DETERMINISTIC"

    assert "LILLY_H2" in rec.doctrine_refs
