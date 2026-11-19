import pytest

from horary_engine.houses import resolve_turned_house
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.multi_role import build_directional_proposition
from services.horary.subject_entity_v2 import classify_subject_entity, resolve_house_doctrine_v2
from services.horary.subject_entity_v21 import EntityRefV21, SubjectEntityV21, classify_subject_entity_v21


@pytest.mark.parametrize("matter,relative", [
    ("INCOME", 2), ("CAREER", 10), ("PROPERTY", 4),
    ("PROPERTY_PURCHASE", 4), ("PROPERTY_SALE", 4), ("EDUCATION", 9),
    ("FOREIGN_TRAVEL", 9), ("RELOCATION", 9), ("RELATIONSHIP", 7),
    ("HEALTH", 6),
])
def test_c4224_friend_composes_only_through_engine(matter, relative):
    entity = classify_subject_entity(
        "Чи одужає мій друг?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        relationship="FRIEND",
    ).model_copy(update={"matter": matter})
    result = resolve_house_doctrine_v2(entity)
    assert result.status.value == "HOUSE_RECOMMENDATION_READY"
    assert result.base_house == 11
    assert result.derived_house_number == relative
    assert result.resulting_radical_house == resolve_turned_house(11, relative).radical_house
    assert "C42.24_BASE_FRIEND_H11" in result.reason_codes
    assert "C42.24_ROLE_DOCTRINE_V1" in result.provenance


@pytest.mark.parametrize("role", ["EMPLOYER", "EMPLOYEE", "CLIENT", "BUSINESS_PARTNER", "DOCTOR", "TEACHER"])
def test_c4224_occupational_roles_do_not_get_person_bases(role):
    entity = classify_subject_entity(
        "Чи одужає ця людина?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        relationship=role if role in {"EMPLOYER", "EMPLOYEE", "BUSINESS_PARTNER", "DOCTOR", "TEACHER"} else "OTHER",
    )
    result = resolve_house_doctrine_v2(entity)
    assert result.status.value != "HOUSE_RECOMMENDATION_READY"


def test_c4224_friend_repayment_stays_multi_role_fail_closed():
    entity = classify_subject_entity_v21("Чи поверне друг мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    proposition, specs, status = build_directional_proposition(entity)
    assert status == "MULTI_ROLE_READY_FOR_EVIDENCE"
    assert proposition is not None
    assert proposition.judgment_status == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"
    assert {s["role_id"]: s["base_house"] for s in specs}["debtor"] == 11


def test_c4224_same_person_preserves_relationship_and_proposition_role():
    person = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE", proposition_role="EMPLOYER")
    assert person.role == "SPOUSE"
    assert person.proposition_role == "EMPLOYER"


@pytest.mark.parametrize("question", [
    "Чи допоможе цей лікар моїй дитині?",
    "Чи допоможе цей викладач мені скласти іспит?",
    "Чи візьме цей роботодавець мене на роботу?",
    "Чи зателефонує мені Олена?",
])
def test_c4224_counterparty_or_unknown_person_does_not_invent_house(question):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    recommendation = recommendation_from_subject_entity_v21(entity)

    if entity.matter == "EMPLOYMENT":
        # C50H9H: employment H10 is now certified by the direct doctrine.
        assert recommendation.house_source == "RADICAL"
        assert recommendation.radical_house == 10
        assert "LILLY_H10" in recommendation.doctrine_refs
    else:
        assert recommendation.radical_house is None
