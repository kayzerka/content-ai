from services.horary.armed_contact import bind_armed_contact_roles
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import EntityRefV21, SubjectEntityV21


def armed_entity(primary, counterparty):
    return SubjectEntityV21(
        questioner={"perspective": "UNRESOLVED"},
        primary_subject=EntityRefV21(
            kind="COUNTRY", name=primary, role="HOME_SIDE", proposition_role="CONFLICT_SIDE"
        ),
        counterparty=EntityRefV21(
            kind="COUNTRY", name=counterparty, role="OPPOSING_SIDE", proposition_role="CONFLICT_SIDE"
        ),
        matter="ARMED_CONFLICT",
        proposition_type="ARMED_CONTACT_BETWEEN_SIDES",
        timing_intent="NONE",
        semantic_status="SEMANTIC_STRUCTURE_READY",
    )


def test_armed_contact_evidence_is_separate_from_form_bindings():
    entity = armed_entity("Orion", "Vega")
    recommendation = recommendation_from_subject_entity_v21(entity)

    evidence = recommendation.evidence_role_bindings
    assert [(item["entity"], item["radical_house"]) for item in evidence] == [
        ("Orion", 1), ("Vega", 7)
    ]
    assert all(item["binding_scope"] == "EVIDENCE" for item in evidence)
    assert recommendation.supporting_role_bindings[0]["radical_house"] == 10
    assert all(item.get("binding_scope") != "FORM" for item in recommendation.role_bindings)
    assert [(item.role, item.house) for item in bind_armed_contact_roles(entity)] == [
        ("CONFLICT_SIDE", 1), ("OPPOSING_SIDE", 7), ("COUNTRY_STATE", 10)
    ]


def test_evidence_roles_cannot_be_mistaken_for_two_house_form_binding():
    entity = armed_entity("Alpha", "Beta")
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.semantic_status == "HOUSE_BINDING_READY"
    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.resulting_radical_house is None
    assert recommendation.evidence_role_bindings
    assert recommendation.supporting_role_bindings
