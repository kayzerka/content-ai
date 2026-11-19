from services.horary.subject_entity_v21 import (
    build_inheritance_semantic,
)


def test_explicit_inheritance_roles_are_typed_without_house_assignment():
    entity = build_inheritance_semantic(
        subtype="RECEIPT",
        relationship="FATHER",
    )
    assert entity.matter == "INHERITANCE"
    assert entity.inheritance_subtype == "RECEIPT"
    assert entity.relationship_to_deceased == "FATHER"
    assert entity.deceased is None
    assert entity.estate is None


def test_missing_roles_remain_missing_for_fail_closed_consumers():
    entity = build_inheritance_semantic(
        subtype="HEIRSHIP",
        relationship="UNKNOWN",
    )
    assert entity.heir_or_beneficiary is None
    assert entity.relationship_to_deceased == "UNKNOWN"
