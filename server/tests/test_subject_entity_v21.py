import pytest

from services.horary.subject_entity_v21 import (
    V21SemanticStatus,
    classify_subject_entity_v21,
)
from services.horary.house_assistant import recommendation_from_subject_entity_v21


def test_brother_pays_questioner_direction():
    x = classify_subject_entity_v21("Чи поверне брат мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "BROTHER"
    assert x.counterparty.kind == "QUESTIONER"
    assert x.object_entity.kind == "MONEY"
    assert x.matter == "DEBT_REPAYMENT"
    assert x.matter_direction == "MONEY_FROM_PRIMARY_TO_COUNTERPARTY"


def test_questioner_pays_brother_is_not_same_direction():
    x = classify_subject_entity_v21("Чи поверну я гроші брату?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.kind == "QUESTIONER"
    assert x.counterparty.role == "BROTHER"
    assert x.matter_direction == "MONEY_FROM_PRIMARY_TO_COUNTERPARTY"


def test_spouse_employer_legal_counterparty():
    x = classify_subject_entity_v21("Чи виграє чоловік суд проти роботодавця?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "SPOUSE"
    assert x.counterparty.role == "EMPLOYER"
    assert x.object_entity.kind == "LEGAL_CASE"
    assert x.matter == "LEGAL_OUTCOME"


def test_property_buyer_seller_are_distinct():
    x = classify_subject_entity_v21("Чи купить чоловік квартиру у брата?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "SPOUSE"
    assert x.counterparty.role == "BROTHER"
    assert x.object_entity.kind == "PROPERTY"
    assert x.matter == "PROPERTY_PURCHASE"


def test_named_partner_is_counterparty():
    x = classify_subject_entity_v21("Чи одружиться донька з Олександром?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "CHILD"
    assert x.counterparty.role == "NAMED_PERSON"
    assert x.counterparty.name == "Олександром"
    assert x.matter == "RELATIONSHIP"


def test_company_and_country_are_entities_without_house_doctrine():
    company = classify_subject_entity_v21("Чи візьме компанія мене на роботу?", questioner_role="CLIENT_IS_QUERENT")
    countries = classify_subject_entity_v21("Чи буде війна між Францією та Іспанією у 2027 році?", questioner_role="CLIENT_IS_QUERENT")
    assert company.primary_subject.kind == "QUESTIONER"
    assert company.counterparty.kind == "COMPANY"
    assert company.counterparty.proposition_role == "PROSPECTIVE_EMPLOYER"
    assert company.matter_direction == "COMPANY_EMPLOYS_PRIMARY"
    assert countries.primary_subject.name == "France"
    assert countries.counterparty.name == "Spain"
    assert countries.timing_intent == "BY_DEADLINE"


def test_country_event_taxonomy_and_war_context_are_distinct():
    germany = classify_subject_entity_v21("Чи буде війна в Німеччині у 2027 році?", questioner_role="CLIENT_IS_QUERENT")
    assert germany.primary_subject.kind == "COUNTRY"
    assert germany.primary_subject.name == "Germany"
    assert germany.primary_subject.role == "EVENT_LOCATION"
    assert germany.object_entity.role == "ARMED_CONFLICT"
    assert germany.matter == "ARMED_CONFLICT"
    assert germany.proposition_type == "WAR_IN_COUNTRY_AMBIGUOUS"
    assert germany.timing_intent == "BY_DEADLINE"
    attack = classify_subject_entity_v21("Чи нападе Росія на Німеччину?", questioner_role="CLIENT_IS_QUERENT")
    assert attack.primary_subject.name == "Russia" and attack.primary_subject.role == "ATTACKER"
    assert attack.counterparty.name == "Germany" and attack.counterparty.role == "DEFENDER"
    assert attack.proposition_type == "FOREIGN_ATTACK_ON_COUNTRY"
    property_context = classify_subject_entity_v21("Чи буде пошкоджено мій будинок через війну?", questioner_role="CLIENT_IS_QUERENT")
    assert property_context.matter == "PROPERTY_DAMAGE"
    assert property_context.context == ("ARMED_CONFLICT",)
    relocation_context = classify_subject_entity_v21("Чи переїду я через війну?", questioner_role="CLIENT_IS_QUERENT")
    assert relocation_context.matter == "RELOCATION"
    assert relocation_context.context == ("ARMED_CONFLICT",)


def test_armed_conflict_scope_disambiguation_is_typed():
    ambiguous = classify_subject_entity_v21("Чи буде війна в Німеччині у 2027 році?", questioner_role="CLIENT_IS_QUERENT")
    assert ambiguous.semantic_status is V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED
    assert ambiguous.proposition_type == "WAR_IN_COUNTRY_AMBIGUOUS"
    state = classify_subject_entity_v21("Чи буде Німеччина втягнута у війну у 2027 році?", questioner_role="CLIENT_IS_QUERENT")
    assert state.semantic_status is V21SemanticStatus.READY
    assert state.proposition_type == "WAR_STATE_INVOLVEMENT"
    assert state.primary_subject.role == "SUBJECT_COUNTRY"
    territory = classify_subject_entity_v21("Чи буде війна на території Німеччини?", questioner_role="CLIENT_IS_QUERENT")
    assert territory.proposition_type == "WAR_ON_TERRITORY"
    assert territory.primary_subject.role == "TERRITORY"
    civil = classify_subject_entity_v21("Чи буде громадянська війна в Німеччині?", questioner_role="CLIENT_IS_QUERENT")
    assert civil.proposition_type == "CIVIL_WAR_IN_COUNTRY"


def test_ambiguous_multi_entity_fails_closed():
    x = classify_subject_entity_v21("Що буде з боргом?", questioner_role="CLIENT_IS_QUERENT")
    assert x.semantic_status is V21SemanticStatus.SEMANTICALLY_UNCLEAR
    assert x.counterparty is None


@pytest.mark.parametrize(
    "question, first, second",
    [
        ("Коли закінчиться війна України з Росією?", "Ukraine", "Russia"),
        ("Коли завершиться війна між Україною та Росією?", "Ukraine", "Russia"),
        ("Коли закінчиться війна Росії з Україною?", "Russia", "Ukraine"),
        ("Війна Росії проти України — коли вона закінчиться?", "Russia", "Ukraine"),
        ("When will the war between Ukraine and Russia end?", "Ukraine", "Russia"),
        ("When will the Russia-Ukraine war end?", "Russia", "Ukraine"),
    ],
)
def test_war_end_preserves_both_conflict_sides_without_assigning_houses(
    question, first, second,
):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")

    assert entity.matter == "ARMED_CONFLICT"
    assert entity.proposition_type == "WAR_END"
    assert entity.timing_intent == "WHEN"
    assert entity.semantic_status is V21SemanticStatus.READY
    assert entity.primary_subject.name == first
    assert entity.primary_subject.role == "CONFLICT_SIDE"
    assert entity.counterparty is not None
    assert entity.counterparty.name == second
    assert entity.counterparty.role == "CONFLICT_SIDE"
    assert entity.matter_direction == "SIDE_TO_SIDE_CONFLICT_END"


@pytest.mark.parametrize(
    "question",
    [
        "Коли закінчиться війна?",
        "Коли закінчиться війна України?",
        "Коли закінчиться війна України з невідомою стороною?",
        "Коли закінчиться війна України, Росії та Франції?",
    ],
)
def test_war_end_without_exactly_two_supported_sides_does_not_infer_pair(question):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")

    assert not (
        entity.proposition_type == "WAR_END"
        and entity.primary_subject.role == "CONFLICT_SIDE"
        and entity.counterparty is not None
    )
    if "України з невідомою" in question or "України, Росії та Франції" in question:
        assert entity.semantic_status is not V21SemanticStatus.READY


def test_war_end_two_sides_remains_fail_closed_with_specific_house_reason():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(entity)

    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.semantic_status == "PERSPECTIVE_REQUIRED"
    assert recommendation.radical_house is None
    assert recommendation.resulting_radical_house is None
    assert recommendation.role_requirements == ["HOME_SIDE", "OPPOSING_SIDE"]
    assert recommendation.perspective_options == ["Ukraine", "Russia"]
    assert "PERSPECTIVE_REQUIRED" in recommendation.reason_codes
    assert "ARMED_CONTACT_HOME_SIDE_REQUIRED" in recommendation.reason_codes


def test_context_does_not_replace_matter():
    x = classify_subject_entity_v21("Чи втратить чоловік роботу через війну?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "SPOUSE"
    assert x.matter == "CAREER"
    assert x.context == ("ARMED_CONFLICT",)


def test_financial_roles_distinguish_owner_debtor_creditor_and_flow():
    incoming = classify_subject_entity_v21("Чи поверне дружина мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    outgoing = classify_subject_entity_v21("Чи поверну я дружині її гроші?", questioner_role="CLIENT_IS_QUERENT")
    assert incoming.financial_owner.kind == "QUESTIONER"
    assert incoming.debtor.role == "SPOUSE" and incoming.creditor.kind == "QUESTIONER"
    assert incoming.payer.role == "SPOUSE" and incoming.recipient.kind == "QUESTIONER"
    assert outgoing.financial_owner.role == "SPOUSE"
    assert outgoing.debtor.kind == "QUESTIONER" and outgoing.creditor.role == "SPOUSE"
    assert outgoing.payer.kind == "QUESTIONER" and outgoing.recipient.role == "SPOUSE"
    assert incoming.matter_direction == outgoing.matter_direction == "MONEY_FROM_PRIMARY_TO_COUNTERPARTY"


def test_explicit_debt_ownership_is_distinct_from_repayment():
    owed_to_me = classify_subject_entity_v21("Брат винен мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    owed_by_me = classify_subject_entity_v21("Я винен брату гроші?", questioner_role="CLIENT_IS_QUERENT")
    assert owed_to_me.matter == owed_by_me.matter == "DEBT"
    assert owed_to_me.matter_direction == "DEBT_OWED_BY_COUNTERPARTY_TO_PRIMARY"
    assert owed_by_me.matter_direction == "DEBT_OWED_BY_PRIMARY_TO_COUNTERPARTY"
    assert owed_to_me.debtor.role == "BROTHER" and owed_by_me.debtor.kind == "QUESTIONER"


def test_financial_semantics_have_no_house_authority():
    x = classify_subject_entity_v21("Чи поверне брат мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    assert not hasattr(x, "base_house")
    assert not hasattr(x, "relative_house")
    assert not hasattr(x, "radical_house")


def test_bank_borrowing_is_not_income_or_person_doctrine():
    x = classify_subject_entity_v21("Чи дасть банк мені кредит?", questioner_role="CLIENT_IS_QUERENT")
    assert x.primary_subject.role == "BANK"
    assert x.matter == "BORROWING"
    assert x.object_entity.kind == "LOAN"


def test_directional_finance_uses_certified_multi_role_binding_when_evidence_complete():
    x = classify_subject_entity_v21(
        "Чи поверне брат мені гроші?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(x)

    assert x.matter == "DEBT_REPAYMENT"
    assert recommendation.semantic_status == "HOUSE_BINDING_READY"
    assert recommendation.structure_type == "MULTI_ROLE"
    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.radical_house is None
    assert recommendation.resulting_radical_house is None

    assert recommendation.role_requirements == [
        "CREDITOR",
        "OWNED_MONEY",
        "DEBTOR",
        "DEBTOR_RESOURCES",
        "PAYER",
        "RECIPIENT",
    ]

    assert recommendation.role_bindings

    roles = {
        binding["role"]
        for binding in recommendation.role_bindings
    }

    assert {
        "CREDITOR",
        "OWNED_MONEY",
        "DEBTOR",
        "DEBTOR_RESOURCES",
        "PAYER",
        "RECIPIENT",
    }.issubset(roles)

    assert "MULTI_ROLE_READY_FOR_EVIDENCE" in recommendation.reason_codes
    assert "DIRECTIONAL_FINANCIAL_ROLE_BINDINGS_READY" in recommendation.reason_codes
    assert "DIRECTIONAL_FINANCIAL_DOCTRINE_UNCERTIFIED" not in recommendation.reason_codes
    assert "RELATIONSHIP_BASE_HOUSE_UNCERTIFIED" not in recommendation.reason_codes

    assert recommendation.judgment_status == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"
    assert recommendation.timing_status == "MULTI_ROLE_FINAL_JUDGMENT_NOT_CERTIFIED"

def test_c50h7r_prospective_employer_relational_forms():
    questions = [
        "Чи буде ця компанія моїм роботодавцем?",
        "Чи стане ця компанія моїм роботодавцем?",
    ]

    for question in questions:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.matter == "EMPLOYMENT"
        assert result.semantic_status == V21SemanticStatus.READY
        assert result.confidence == "DETERMINISTIC"

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "COMPANY"
        assert result.primary_subject.role == "EMPLOYER"
        assert result.primary_subject.proposition_role == "PROSPECTIVE_EMPLOYER"

        assert result.counterparty is not None
        assert result.counterparty.kind == "QUESTIONER"

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"
        assert result.object_entity.role == "EMPLOYMENT"

        assert result.relationship_direction == "EMPLOYER_OF_PRIMARY_SUBJECT"
        assert result.matter_direction == "EMPLOYMENT_PRIMARY_EMPLOYS_COUNTERPARTY"




def test_c50h8n15_named_person_job_acquisition_preserves_person_subject():
    cases = [
        ("Чи отримає Олександр роботу?", "Олександр"),
        ("Чи отримає Марія роботу?", "Марія"),
        ("Чи знайде Олександр роботу?", "Олександр"),
        ("Чи знайде Марія роботу?", "Марія"),
    ]

    for question, expected_name in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "PERSON"
        assert result.primary_subject.name == expected_name
        assert result.primary_subject.role == "NAMED_PERSON"

        assert result.counterparty is None

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"
        assert result.object_entity.role == "EMPLOYMENT"

        assert result.matter == "CAREER"
        assert result.matter_direction == "PRIMARY_CAREER_EVENT"


def test_c50h8n15_named_person_patch_does_not_steal_questioner_job_case():
    result = classify_subject_entity_v21(
        "Чи отримаю я роботу?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    assert result.primary_subject is not None

    assert not (
        result.primary_subject.kind == "PERSON"
        and result.primary_subject.name == "Я"
    )


def test_c50h8n15_named_person_patch_does_not_steal_explicit_company_hiring():
    cases = [
        "Чи найме компанія Олександра?",
        "Чи найме компанія Марію?",
        "Чи візьме компанія Олександра на роботу?",
        "Чи візьме компанія Марію на роботу?",
    ]

    for question in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "COMPANY"
        assert result.primary_subject.role == "EMPLOYER"

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"

        assert result.matter == "EMPLOYMENT"


def test_c50h8n15_existing_child_career_semantics_remain_frozen():
    result = classify_subject_entity_v21(
        "Чи отримає дитина роботу?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    assert result.primary_subject is not None
    assert result.primary_subject.kind == "PERSON"
    assert result.primary_subject.name == "Дитина"
    assert result.primary_subject.role == "CHILD"

    assert result.object_entity is not None
    assert result.object_entity.kind == "JOB"

    assert result.matter == "CAREER"
    assert result.matter_direction == "PRIMARY_CAREER_EVENT"


# ==================================================================================================
# C50H9C3 — JOB_H10 / EMPLOYER-SIDE EMPLOYMENT PRECEDENCE CONTRACT
# ==================================================================================================


def test_c50h9c3_questioner_job_acquisition_is_career_event():
    cases = [
        "Чи отримаю я цю роботу?",
        "Чи отримаю я роботу?",
        "Чи знайду я роботу?",
    ]

    for question in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "QUESTIONER"

        assert result.counterparty is None

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"

        assert result.matter == "CAREER"
        assert result.matter_direction == "PRIMARY_CAREER_EVENT"


def test_c50h9c3_named_person_job_acquisition_remains_career_event():
    cases = [
        ("Чи отримає Олександр роботу?", "Олександр"),
        ("Чи отримає Марія роботу?", "Марія"),
    ]

    for question, expected_name in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "PERSON"
        assert result.primary_subject.name == expected_name

        assert result.counterparty is None

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"

        assert result.matter == "CAREER"
        assert result.matter_direction == "PRIMARY_CAREER_EVENT"


def test_c50h9c3_explicit_employer_side_propositions_remain_employment():
    cases = [
        "Чи буде ця компанія моїм роботодавцем?",
        "Чи найме мене ця компанія?",
        "Чи візьме мене ця компанія на роботу?",
    ]

    for question in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "COMPANY"

        assert result.counterparty is not None
        assert result.counterparty.kind == "QUESTIONER"

        assert result.object_entity is not None
        assert result.object_entity.kind == "JOB"

        assert result.matter == "EMPLOYMENT"
        assert (
            result.matter_direction
            == "EMPLOYMENT_PRIMARY_EMPLOYS_COUNTERPARTY"
        )


# ==================================================================================================
# C50H9E3 — explicit LOVE propositions are two-party semantics
# ==================================================================================================


def test_c50h9e3_explicit_spouse_love_is_two_party_relationship():
    cases = [
        ("Чи любить мене чоловік?", "Чоловік", "SPOUSE"),
        ("Чи любить мене дружина?", "Дружина", "SPOUSE"),
        ("Чи кохає мене чоловік?", "Чоловік", "SPOUSE"),
    ]

    for question, expected_name, expected_role in cases:
        result = classify_subject_entity_v21(
            question,
            questioner_role="CLIENT_IS_QUERENT",
        )

        assert result.primary_subject is not None
        assert result.primary_subject.kind == "QUESTIONER"

        assert result.counterparty is not None
        assert result.counterparty.kind == "PERSON"
        assert result.counterparty.name == expected_name
        assert result.counterparty.role == expected_role

        assert result.object_entity is not None
        assert result.object_entity.kind == "RELATIONSHIP"
        assert result.object_entity.role == "LOVE"

        assert result.matter == "RELATIONSHIP"

        assert (
            result.matter_direction
            == "RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY"
        )

        assert (
            "TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT"
            in result.reason_codes
        )

def test_bank_loan_approval_wording_preserves_borrowing_semantics():
    """C50F1 — bank approval wording preserves bank-specific BORROWING."""
    control = classify_subject_entity_v21(
        "Чи дасть банк мені кредит?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    target = classify_subject_entity_v21(
        "Чи схвалить банк мені кредит?",
        questioner_role="CLIENT_IS_QUERENT",
    )

    # V21 public semantic fields are plain strings.
    assert target.matter == control.matter == "BORROWING"
    assert (
        target.matter_direction
        == control.matter_direction
        == "MONEY_FROM_PRIMARY_TO_COUNTERPARTY"
    )
    assert (
        target.semantic_status
        == control.semantic_status
        == "SEMANTIC_STRUCTURE_READY"
    )

    assert target.primary_subject is not None
    assert control.primary_subject is not None
    assert (
        target.primary_subject.kind
        == control.primary_subject.kind
        == "ORGANIZATION"
    )
    assert (
        target.primary_subject.role
        == control.primary_subject.role
        == "BANK"
    )

    assert target.counterparty is not None
    assert control.counterparty is not None
    assert (
        target.counterparty.kind
        == control.counterparty.kind
        == "QUESTIONER"
    )
    assert (
        target.counterparty.role
        == control.counterparty.role
        == "CLIENT_IS_QUERENT"
    )

    assert target.object_entity is not None
    assert control.object_entity is not None
    assert (
        target.object_entity.kind
        == control.object_entity.kind
        == "LOAN"
    )
    assert (
        target.object_entity.role
        == control.object_entity.role
        == "CREDIT"
    )

    assert target.payer is not None
    assert control.payer is not None
    assert target.payer.role == control.payer.role == "BANK"

    assert target.recipient is not None
    assert control.recipient is not None
    assert (
        target.recipient.role
        == control.recipient.role
        == "CLIENT_IS_QUERENT"
    )

    assert (
        target.reason_codes
        == control.reason_codes
        == ("LOAN_OWNERSHIP_NOT_CERTIFIED",)
    )
