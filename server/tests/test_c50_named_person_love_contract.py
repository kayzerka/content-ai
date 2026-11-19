import pytest

from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.house_assistant import recommendation_from_subject_entity_v21


NAMED_PERSON_LOVE_CASES = (
    ("Чи любить мене Олександр?", "Олександр"),
    ("Чи кохає мене Олександр?", "Олександр"),
    ("Чи любить Олександр мене?", "Олександр"),
    ("Чи кохає Олександр мене?", "Олександр"),
    ("Любить мене Олександр?", "Олександр"),
    ("Олександр любить мене?", "Олександр"),
)


@pytest.mark.parametrize("question,expected_name", NAMED_PERSON_LOVE_CASES)
def test_named_person_love_semantics_are_explicit_two_party_relationship(
    question,
    expected_name,
):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.confidence == "DETERMINISTIC"

    assert entity.primary_subject.kind == "QUESTIONER"
    assert entity.primary_subject.role == "CLIENT_IS_QUERENT"

    assert entity.counterparty is not None
    assert entity.counterparty.kind == "PERSON"
    assert entity.counterparty.name == expected_name
    assert entity.counterparty.role == "NAMED_PERSON"

    assert entity.object_entity is not None
    assert entity.object_entity.kind == "RELATIONSHIP"
    assert entity.object_entity.role == "LOVE"

    assert entity.matter == "RELATIONSHIP"
    assert (
        entity.matter_direction
        == "RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY"
    )

    assert entity.reason_codes == (
        "TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT",
    )


@pytest.mark.parametrize("question,_expected_name", NAMED_PERSON_LOVE_CASES)
def test_named_person_love_remains_fail_closed_at_house_layer(
    question,
    _expected_name,
):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(entity)

    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.structure_type == "MULTI_ROLE"

    assert recommendation.radical_house is None
    assert recommendation.base_house is None
    assert recommendation.turned_house is None
    assert recommendation.resulting_radical_house is None

    assert (
        "MULTI_ENTITY_DOCTRINE_UNRESOLVED"
        in recommendation.reason_codes
    )


@pytest.mark.parametrize(
    "question,expected_name,expected_role",
    (
        ("Чи любить мене чоловік?", "Чоловік", "SPOUSE"),
        ("Чи кохає мене чоловік?", "Чоловік", "SPOUSE"),
    ),
)
def test_existing_spouse_love_semantics_remain_unchanged(
    question,
    expected_name,
    expected_role,
):
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(entity)

    assert entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
    assert entity.confidence == "DETERMINISTIC"

    assert entity.primary_subject.kind == "QUESTIONER"
    assert entity.primary_subject.role == "CLIENT_IS_QUERENT"

    assert entity.counterparty is not None
    assert entity.counterparty.kind == "PERSON"
    assert entity.counterparty.name == expected_name
    assert entity.counterparty.role == expected_role

    assert entity.object_entity is not None
    assert entity.object_entity.kind == "RELATIONSHIP"
    assert entity.object_entity.role == "LOVE"

    assert entity.matter == "RELATIONSHIP"
    assert (
        entity.matter_direction
        == "RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY"
    )
    assert entity.reason_codes == (
        "TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT",
    )

    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.structure_type == "MULTI_ROLE"
    assert recommendation.radical_house is None
    assert recommendation.base_house is None
    assert recommendation.turned_house is None
    assert recommendation.resulting_radical_house is None


def test_named_person_love_does_not_invent_relationship_base_house():
    entity = classify_subject_entity_v21(
        "Чи любить мене Олександр?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(entity)

    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.structure_type == "MULTI_ROLE"

    assert recommendation.base_house is None
    assert recommendation.turned_house is None
    assert recommendation.resulting_radical_house is None
