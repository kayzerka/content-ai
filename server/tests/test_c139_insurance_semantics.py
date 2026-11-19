from services.horary.subject_entity_v21 import EntityRefV21, build_insurance_semantic


def test_insurance_roles_are_explicit_and_distinct():
    insured = EntityRefV21(kind="PERSON", role="INSURED")
    policyholder = EntityRefV21(kind="PERSON", role="POLICYHOLDER")
    claimant = EntityRefV21(kind="PERSON", role="CLAIMANT")
    insurer = EntityRefV21(kind="COMPANY", role="INSURER")
    recipient = EntityRefV21(kind="PERSON", role="PAYMENT_RECIPIENT")
    entity = build_insurance_semantic(
        subtype="CLAIM_PAYMENT",
        insured=insured,
        policyholder=policyholder,
        claimant=claimant,
        insurer=insurer,
        payment_recipient=recipient,
    )
    assert entity.insurance_question_subtype == "CLAIM_PAYMENT"
    assert entity.insured == insured
    assert entity.policyholder == policyholder
    assert entity.claimant == claimant
    assert entity.insurer == insurer
    assert entity.payment_recipient == recipient


def test_unknown_roles_are_not_fabricated():
    entity = build_insurance_semantic(subtype="UNKNOWN")
    assert entity.insured is None
    assert entity.policyholder is None
    assert entity.claimant is None
    assert entity.payment_recipient is None
