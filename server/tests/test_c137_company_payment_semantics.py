from services.horary.subject_entity_v21 import (
    EntityRefV21,
    build_business_financial_semantic,
    build_company_payment_semantic,
    classify_subject_entity_v21,
)


def test_superior_payment_direction_is_explicit():
    payer = EntityRefV21(kind="ORGANIZATION", role="EMPLOYER")
    recipient = EntityRefV21(kind="PERSON", role="QUESTIONER")
    entity = build_company_payment_semantic(
        subtype="SUPERIOR_PAYMENT_TO_QUERENT",
        payer=payer,
        recipient=recipient,
        payment_type="SALARY_OR_WAGES",
        payer_relationship="SUPERIOR_OR_EMPLOYER",
    )
    assert entity.company_payment_subtype == "SUPERIOR_PAYMENT_TO_QUERENT"
    assert entity.payer == payer
    assert entity.recipient == recipient
    assert entity.matter_direction == "MONEY_FROM_PAYER_TO_RECIPIENT"


def test_reverse_or_unknown_payment_directions_remain_typed_without_astrology():
    entity = build_company_payment_semantic(subtype="QUERENT_PAYMENT_TO_COMPANY")
    assert entity.company_payment_subtype == "QUERENT_PAYMENT_TO_COMPANY"
    assert entity.matter_direction is None


def test_business_subtypes_are_explicit_and_do_not_assign_houses():
    entity = build_business_financial_semantic(
        subtype="OWNER_PERSONAL_INCOME",
        business=EntityRefV21(kind="BUSINESS", role="OWN_BUSINESS"),
    )
    assert entity.business_financial_subtype == "OWNER_PERSONAL_INCOME"
    assert entity.business_role.role == "OWN_BUSINESS"


def test_company_debt_classifier_preserves_unresolved_relationship():
    entity = classify_subject_entity_v21("Чи поверне мені компанія борг?")
    assert entity.proposition_type == "COMPANY_PAYMENT"
    assert entity.company_payment_subtype == "COMPANY_DEBT_REPAYMENT_TO_QUERENT"
    assert entity.relationship_direction == "RELATIONSHIP_UNRESOLVED"


def test_employer_debt_classifier_routes_to_existing_superior_branch():
    entity = classify_subject_entity_v21("Чи поверне роботодавець мені борг?")
    assert entity.proposition_type == "COMPANY_PAYMENT"
    assert entity.company_payment_subtype == "SUPERIOR_PAYMENT_TO_QUERENT"
    assert entity.relationship_direction == "SUPERIOR_OR_EMPLOYER_PAYMENT"
