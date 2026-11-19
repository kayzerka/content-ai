from services.horary.subject_entity_v21 import (
    EntityRefV21,
    build_property_transaction_semantic,
    build_tenancy_semantic,
)


def test_property_transaction_roles_are_explicit():
    buyer = EntityRefV21(kind="PERSON", role="QUESTIONER")
    seller = EntityRefV21(kind="PERSON", role="SELLER")
    property_object = EntityRefV21(kind="PROPERTY", role="REAL_PROPERTY")
    entity = build_property_transaction_semantic(
        object_class="REAL_PROPERTY",
        perspective="QUERENT_BUYER",
        buyer=buyer,
        seller=seller,
        property_object=property_object,
    )
    assert entity.transaction_object_class == "REAL_PROPERTY"
    assert entity.transaction_perspective == "QUERENT_BUYER"
    assert entity.buyer == buyer
    assert entity.seller == seller


def test_tenancy_subtype_is_typed_without_house_assignment():
    tenant = EntityRefV21(kind="PERSON", role="TENANT")
    entity = build_tenancy_semantic(subtype="LEASE_FORMATION", tenant=tenant)
    assert entity.tenancy_subtype == "LEASE_FORMATION"
    assert entity.tenant == tenant
    assert entity.landlord is None
