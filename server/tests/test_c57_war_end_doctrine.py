import json
from pathlib import Path

import pytest

from services.horary.armed_contact import bind_armed_contact_roles
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import classify_subject_entity_v21


DOCTRINE = Path(__file__).parents[2] / "docs" / "C57.WAR_END_ARMED_CONFLICT_H1_H7.json"


@pytest.fixture(params=[
    ("Коли закінчиться війна України з Росією?", "Ukraine", "Russia"),
    ("Коли закінчиться війна Росії з Україною?", "Russia", "Ukraine"),
    ("When will the war between Ukraine and Russia end?", "Ukraine", "Russia"),
])
def explicit_case(request):
    question, first, second = request.param
    entity = classify_subject_entity_v21(
        question,
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    return entity, first, second


def test_c57_contract_is_frozen_and_composes_c4237():
    contract = json.loads(DOCTRINE.read_text())
    assert contract["doctrine_id"] == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    assert contract["status"] == "CERTIFIED_COMPOSITION"
    assert contract["subject"] == "ARMED_CONFLICT"
    assert contract["structure"] == "TWO_SIDED_CONFLICT"
    assert contract["roles"]["HOME_SIDE"]["radical_house"] == 1
    assert contract["roles"]["OPPOSING_SIDE"]["radical_house"] == 7
    assert contract["intent"]["WAR_END"]["house_effect"] == "NONE"
    assert contract["intent"]["WHEN"]["house_effect"] == "NONE"
    assert contract["country_state_h10"]["must_not_override_conflict_side_role"] is True


def test_explicit_home_side_maps_roles_and_houses(explicit_case):
    entity, first, second = explicit_case
    assert entity.proposition_type == "WAR_END"
    assert entity.timing_intent == "WHEN"
    # The semantic contract canonicalizes the resolved HOME_SIDE first; text
    # mention order is retained only as input and never controls houses.
    assert {entity.primary_subject.name, entity.counterparty.name} == {first, second}
    assert entity.primary_subject.name == "Ukraine"
    assert entity.primary_subject.role == "HOME_SIDE"
    assert entity.counterparty.name == "Russia"
    assert entity.counterparty.role == "OPPOSING_SIDE"
    bindings = bind_armed_contact_roles(entity)
    assert [(b.role, b.entity, b.house) for b in bindings] == [
        ("CONFLICT_SIDE", "Ukraine", 1),
        ("OPPOSING_SIDE", "Russia", 7),
        ("COUNTRY_STATE", "Ukraine", 10),
    ]
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.semantic_status == "HOUSE_BINDING_READY"
    assert recommendation.doctrine_refs[0] == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    assert { (b["role"], b["radical_house"]) for b in recommendation.evidence_role_bindings } == {
        ("CONFLICT_SIDE", 1), ("OPPOSING_SIDE", 7)
    }
    assert all(b["radical_house"] != 10 for b in recommendation.evidence_role_bindings)
    assert [(b["role"], b["radical_house"]) for b in recommendation.supporting_role_bindings] == [("COUNTRY_STATE", 10)]


def test_neutral_perspective_remains_fail_closed():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна між Україною та Росією?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.semantic_status == "PERSPECTIVE_REQUIRED"
    assert recommendation.house_source == "UNSUPPORTED"
    assert "ARMED_CONTACT_HOME_SIDE_REQUIRED" in recommendation.reason_codes


@pytest.mark.parametrize("question", [
    "Коли закінчиться війна?",
    "Коли закінчиться війна України?",
    "Коли закінчиться війна України з Росією та Польщею?",
])
def test_incomplete_or_ambiguous_sides_do_not_apply(question):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    recommendation = recommendation_from_subject_entity_v21(entity)
    assert recommendation.house_source in {"UNSUPPORTED", "AMBIGUOUS"}
    assert recommendation.semantic_status != "HOUSE_BINDING_READY"


def test_war_end_and_when_do_not_create_h10_side_binding():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    rec = recommendation_from_subject_entity_v21(entity)
    assert [b["radical_house"] for b in rec.evidence_role_bindings] == [1, 7]
    assert [b["radical_house"] for b in rec.supporting_role_bindings] == [10]
    assert rec.timing_intent == "WHEN"


def test_swapped_roles_are_rejected_by_certified_binder():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    swapped = entity.model_copy(update={
        "primary_subject": entity.primary_subject.model_copy(update={"role": "OPPOSING_SIDE"}),
        "counterparty": entity.counterparty.model_copy(update={"role": "HOME_SIDE"}),
    })
    assert bind_armed_contact_roles(swapped) == ()
