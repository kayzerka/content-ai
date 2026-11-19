import pytest

from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.house_assistant import recommendation_from_subject_entity_v21


CASES = (
    "Чи отримаю я гроші?",
    "Чи збільшиться мій дохід?",
)


@pytest.mark.parametrize("question", CASES)
def test_c50h10c_first_person_income_semantic_contract(question):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )

    assert entity.primary_subject is not None
    assert entity.primary_subject.kind == "QUESTIONER"
    assert entity.primary_subject.role == "CLIENT_IS_QUERENT"

    assert entity.counterparty is None

    assert entity.object_entity is not None
    assert entity.object_entity.kind == "MONEY"
    assert entity.object_entity.role == "INCOME"

    assert entity.matter == "INCOME"
    assert entity.matter_direction == "PRIMARY_INCOME_EVENT"

    assert str(entity.semantic_status) in {
        "READY",
        "SEMANTIC_STRUCTURE_READY",
    } or getattr(entity.semantic_status, "value", None) in {
        "READY",
        "SEMANTIC_STRUCTURE_READY",
    }


@pytest.mark.parametrize("question", CASES)
def test_c50h10c_first_person_income_house_contract(question):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.house_source == "RADICAL"
    assert rec.structure_type == "SINGLE_TARGET"
    assert rec.radical_house == 2
    assert "LILLY_H2" in rec.doctrine_refs
