"""
C46.4C.24 — EXISTING DOCTRINE WIRING CONTRACT / RED

TEST ONLY.

Purpose:
    Freeze the exact V21 -> existing certified doctrine wiring contract
    before modifying house_assistant.py.

Expected state before production patch:
    Positive direct/derived cases expose the currently missing wiring and
    therefore produce RED failures.

Safety:
    * no production mutation
    * no new doctrine
    * no WAR_END wiring
    * no neutral-perspective inference
    * no judgment escalation
    * no timing escalation
    * no fake single-house collapse for multi-role propositions
"""

from __future__ import annotations

import pytest

from server.services.horary.subject_entity_v21 import classify_subject_entity_v21
from server.services.horary.house_assistant import recommendation_from_subject_entity_v21


def classify(question: str):
    return classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
    )


def recommend(question: str):
    return recommendation_from_subject_entity_v21(classify(question))


# =====================================================================
# POSITIVE DIRECT CONTRACT
# =====================================================================

DIRECT_CASES = [
    pytest.param(
        "Чи отримаю я цю роботу?",
        "CAREER",
        10,
        id="JOB_H10",
    ),
    pytest.param(
        "Чи буде успішним мій бізнес?",
        "BUSINESS_SUCCESS",
        10,
        id="BUSINESS_SUCCESS_H10",
    ),
    pytest.param(
        "Чи принесе мій бізнес прибуток?",
        "BUSINESS_PROFIT",
        2,
        id="BUSINESS_PROFIT_H2",
    ),
    pytest.param(
        "Чи куплю я квартиру?",
        "PROPERTY_PURCHASE",
        4,
        id="BUY_PROPERTY_H4",
    ),
    pytest.param(
        "Чи продам я квартиру?",
        "PROPERTY_SALE",
        4,
        id="SELL_PROPERTY_H4",
    ),
    pytest.param(
        "Чи поїду я за кордон?",
        "TRAVEL",
        9,
        id="TRAVEL_H9",
    ),
    pytest.param(
        "Чи переїду я в іншу країну?",
        "RELOCATION",
        9,
        id="RELOCATION_H9",
    ),
    pytest.param(
        "Чи покращиться моє здоров'я?",
        "HEALTH",
        6,
        id="HEALTH_H6",
    ),
]


@pytest.mark.parametrize(
    "question, expected_matter, expected_house",
    DIRECT_CASES,
)
def test_c464c24_existing_direct_doctrine_wiring(
    question,
    expected_matter,
    expected_house,
):
    entity = classify(question)

    assert entity.matter == expected_matter

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.house_source == "RADICAL"
    assert rec.radical_house == expected_house
    assert rec.resulting_radical_house == expected_house

    assert rec.base_house is None
    assert rec.turned_house is None

    assert rec.semantic_status == "HOUSE_RECOMMENDATION_READY"

    # Wiring must consume existing doctrine, not certify outcome/timing.
    assert rec.judgment_status != "CERTIFIED"
    assert rec.timing_status != "CERTIFIED"


# =====================================================================
# POSITIVE DERIVED CONTRACT
# =====================================================================

DERIVED_CASES = [
    pytest.param(
        "Чи отримає моя дитина роботу?",
        "CHILD",
        "CAREER",
        5,
        10,
        id="CHILD_JOB_H10_FROM_H5",
    ),
    pytest.param(
        "Чи продасть моя мама квартиру?",
        "MOTHER",
        "PROPERTY_SALE",
        10,
        4,
        id="MOTHER_PROPERTY_H4_FROM_H10",
    ),
]


@pytest.mark.parametrize(
    "question, expected_role, expected_matter, expected_base, expected_turned",
    DERIVED_CASES,
)
def test_c464c24_existing_derived_doctrine_wiring(
    question,
    expected_role,
    expected_matter,
    expected_base,
    expected_turned,
):
    entity = classify(question)

    assert entity.primary_subject.role == expected_role
    assert entity.matter == expected_matter

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.house_source == "DERIVED"
    assert rec.base_house == expected_base
    assert rec.turned_house == expected_turned

    assert rec.radical_house is None
    assert rec.resulting_radical_house is not None

    assert rec.semantic_status == "HOUSE_RECOMMENDATION_READY"

    assert rec.judgment_status != "CERTIFIED"
    assert rec.timing_status != "CERTIFIED"


def test_c464c24_other_job_requires_certified_person_base():
    """
    Generic OTHER_JOB must never invent a base house.

    The producer may understand CAREER, but unless the person's relationship
    supplies an already-certified base, the recommendation must fail closed.
    """
    entity = classify(
        "Чи отримає Олександр роботу?"
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.house_source in {"UNSUPPORTED", "AMBIGUOUS"}
    assert rec.radical_house is None
    assert rec.resulting_radical_house is None

    assert (
        "RELATIONSHIP_BASE_HOUSE_UNCERTIFIED" in rec.reason_codes
        or "PRIMARY_COUNTERPARTY_UNCLEAR" in rec.reason_codes
        or rec.semantic_status in {
            "HOUSE_DOCTRINE_UNRESOLVED",
            "PERSPECTIVE_REQUIRED",
            "SEMANTICALLY_UNCLEAR",
        }
    )


# =====================================================================
# NEGATIVE EXCLUSION CONTRACT
# =====================================================================

EXCLUDED_CASES = [
    pytest.param(
        "Коли чоловік поверне мені борг?",
        "DEBT",
        id="BORROWING_OR_DEBT",
    ),
    pytest.param(
        "Коли буде припинення вогню?",
        "CEASEFIRE",
        id="CEASEFIRE",
    ),
    pytest.param(
        "Чи виграю я суд?",
        "COURT",
        id="COURT",
    ),
    pytest.param(
        "Чи повернуть мені борг?",
        "DEBT",
        id="DEBT",
    ),
    pytest.param(
        "Чи любить мене чоловік?",
        "LOVE",
        id="LOVE",
    ),
    pytest.param(
        "Чи одружимося ми?",
        "MARRIAGE",
        id="MARRIAGE",
    ),
    pytest.param(
        "Чи буде успішним наше партнерство?",
        "PARTNERSHIP",
        id="PARTNERSHIP",
    ),
    pytest.param(
        "Чи отримаю я оплату?",
        "PAYMENT",
        id="PAYMENT",
    ),
    pytest.param(
        "Чи продовжаться наші стосунки?",
        "RELATIONSHIP_CONTINUE",
        id="RELATIONSHIP_CONTINUE",
    ),
    pytest.param(
        "Чи здам я квартиру в оренду?",
        "RENT_PROPERTY",
        id="RENT_PROPERTY",
    ),
    pytest.param(
        "Чи отримаю я зарплату?",
        "SALARY",
        id="SALARY",
    ),
    pytest.param(
        "Коли буде перемир'я?",
        "TRUCE",
        id="TRUCE",
    ),
]


@pytest.mark.parametrize("question, family", EXCLUDED_CASES)
def test_c464c24_multi_role_families_are_not_collapsed_to_single_house(
    question,
    family,
):
    rec = recommend(question)

    # Exact proposition/matter production can evolve independently.
    # This contract freezes the important safety property:
    # these families cannot become a fake direct/derived single-house answer.
    assert not (
        rec.house_source in {"RADICAL", "DERIVED"}
        and rec.structure_type != "MULTI_ROLE"
    ), family


def test_c464c24_war_end_remains_unwired():
    entity = classify("Коли закінчиться війна в Україні?")

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.proposition_type == "WAR_END"

    assert rec.house_source in {"UNSUPPORTED", "AMBIGUOUS"}
    assert rec.radical_house is None
    assert rec.resulting_radical_house is None

    assert rec.judgment_status != "CERTIFIED"
    assert rec.timing_status != "CERTIFIED"


def test_c464c24_war_end_neutral_perspective_remains_fail_closed():
    entity = classify(
        "Коли закінчиться війна між Францією та Іспанією?"
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert rec.house_source in {"UNSUPPORTED", "AMBIGUOUS"}
    assert rec.radical_house is None
    assert rec.resulting_radical_house is None

    assert rec.judgment_status != "CERTIFIED"
    assert rec.timing_status != "CERTIFIED"


def test_c464c24_generic_two_party_is_not_promoted_to_single_house():
    entity = classify(
        "Чи укладуть компанія Альфа та компанія Бета угоду?"
    )

    rec = recommendation_from_subject_entity_v21(entity)

    assert not (
        rec.house_source in {"RADICAL", "DERIVED"}
        and rec.structure_type != "MULTI_ROLE"
    )


# =====================================================================
# GLOBAL SAFETY INVARIANTS
# =====================================================================

@pytest.mark.parametrize(
    "question",
    [
        "Чи буде успішною моя кар'єра?",
        "Чи принесе мій бізнес прибуток?",
        "Чи куплю я квартиру?",
        "Чи продам я квартиру?",
        "Чи поїду я за кордон?",
        "Чи переїду я в іншу країну?",
        "Чи покращиться моє здоров'я?",
        "Чи отримає моя дитина роботу?",
        "Чи продасть моя мама квартиру?",
    ],
)
def test_c464c24_wiring_never_certifies_judgment_or_timing(question):
    rec = recommend(question)

    assert rec.judgment_status != "CERTIFIED"
    assert rec.timing_status != "CERTIFIED"


def test_c464c24_contract_inventory():
    assert len(DIRECT_CASES) == 8
    assert len(DERIVED_CASES) == 2
    assert len(EXCLUDED_CASES) == 12

    # + OTHER_JOB = 3 derived contract families.
    assert len(DERIVED_CASES) + 1 == 3

    # + WAR_END + WAR_END_NEUTRAL + GENERIC_TWO_PARTY = 15 exclusions.
    assert len(EXCLUDED_CASES) + 3 == 15
