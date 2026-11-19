import pytest

from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import classify_subject_entity_v21


@pytest.mark.parametrize("question,matter,direction", [
    ("Чи візьме ця компанія мене на роботу?", "EMPLOYMENT", "COMPANY_EMPLOYS_PRIMARY"),
    ("Чи звільнить мене роботодавець?", "EMPLOYMENT", "EMPLOYER_DISMISSES_PRIMARY"),
    ("Чи виплатить роботодавець мені зарплату?", "SALARY_PAYMENT", "EMPLOYER_PAYS_PRIMARY"),
    ("Чи заплатить клієнт мені?", "SERVICE_PAYMENT", "CLIENT_PAYS_PRIMARY"),
    ("Чи купить клієнт мою послугу?", "CUSTOMER_PURCHASE", "CLIENT_PURCHASES_FROM_PRIMARY"),
    ("Чи буде моя компанія прибутковою?", "COMPANY_PROFITABILITY", "COMPANY_EARNS"),
])
def test_c4225_directional_semantics_are_structured_without_houses(question, matter, direction):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    assert entity.matter == matter
    assert entity.matter_direction == direction
    recommendation = recommendation_from_subject_entity_v21(entity)

    if matter == "EMPLOYMENT":
        # C50H9H: direct querent employment events now use certified H10.
        assert recommendation.house_source == "RADICAL"
        assert recommendation.radical_house == 10
        assert "LILLY_H10" in recommendation.doctrine_refs
    else:
        assert recommendation.radical_house is None


def test_c4225_spouse_and_employer_roles_coexist():
    entity = classify_subject_entity_v21(
        "Мій чоловік є моїм роботодавцем. Чи звільнить він мене?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    assert entity.counterparty.role == "SPOUSE"
    assert entity.counterparty.proposition_role == "EMPLOYER"
    assert entity.relationship_direction == "SPOUSE_OF_QUESTIONER"


@pytest.mark.parametrize("question", [
    "Чи виплатить компанія чоловікові зарплату?",
    "Чи поверне компанія мені борг?",
    "Чи поверне роботодавець мені особистий борг?",
])
def test_c4225_payment_and_debt_do_not_become_career(question):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    assert entity.matter not in {"CAREER", "INCOME"}
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.radical_house is None


def test_c4225_unknown_company_proposition_fails_closed():
    entity = classify_subject_entity_v21("Що буде з цією компанією?", questioner_role="CLIENT_IS_QUERENT")
    assert entity.semantic_status.value in {"SEMANTICALLY_UNCLEAR", "SEMANTIC_STRUCTURE_READY"}
    assert recommendation_from_subject_entity_v21(entity).radical_house is None
