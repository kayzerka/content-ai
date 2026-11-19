from services.horary.armed_contact import (
    bind_armed_contact_roles,
    evaluate_armed_contact,
    resolve_armed_contact_significators,
)
from services.horary.public_event_binder import fixed_diagnostic_chart
from services.horary.subject_entity_v21 import (
    V21SemanticStatus,
    classify_subject_entity_v21,
)


def test_explicit_home_side_binds_h1_h7_and_preserves_h10():
    entity = classify_subject_entity_v21("Чи будуть воювати наша країна Німеччина та Росія?")
    assert entity.proposition_type == "ARMED_CONTACT_BETWEEN_SIDES"
    bindings = bind_armed_contact_roles(entity)
    assert [(b.role, b.house) for b in bindings] == [
        ("CONFLICT_SIDE", 1), ("OPPOSING_SIDE", 7), ("COUNTRY_STATE", 10)
    ]
    resolved = resolve_armed_contact_significators(fixed_diagnostic_chart(), bindings)
    assert resolved["CONFLICT_SIDE"]["ruler"] == "Mars"
    assert resolved["OPPOSING_SIDE"]["ruler"] == "Venus"
    assert resolved["COUNTRY_STATE"]["ruler"] == "Mercury"


def test_fixed_chart_is_evidence_only_when_engine_orb_gate_fails():
    entity = classify_subject_entity_v21("Чи будуть воювати наша країна Німеччина та Росія?")
    result = evaluate_armed_contact(fixed_diagnostic_chart(), bind_armed_contact_roles(entity))
    assert result.occurrence_status == "NOT_EVALUABLE"
    assert result.directional_initiation_status == "NOT_CERTIFIED"
    assert result.aspect["geometry"]["aspect_name"] == "SQUARE"
    assert result.aspect["motion"]["state"] == "APPLYING"


def test_neutral_contact_requires_perspective():
    entity = classify_subject_entity_v21("Чи будуть воювати Франція та Іспанія?")
    assert entity.proposition_type == "ARMED_CONTACT_BETWEEN_SIDES"
    assert entity.semantic_status is V21SemanticStatus.PERSPECTIVE_REQUIRED
    assert bind_armed_contact_roles(entity) == ()


def test_directional_attack_never_uses_armed_contact_evaluator():
    entity = classify_subject_entity_v21("Чи нападе Росія на Німеччину?")
    assert entity.proposition_type == "FOREIGN_ATTACK_ON_COUNTRY"
    assert bind_armed_contact_roles(entity) == ()

