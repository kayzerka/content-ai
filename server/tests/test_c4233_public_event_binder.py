from services.horary.public_event_binder import (
    bind_public_event_roles,
    binding_completeness,
    fixed_diagnostic_chart,
    resolve_public_event_significators,
)
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def test_state_involvement_binds_h10_and_resolves_engine_planet():
    entity = classify_subject_entity_v21("Чи буде Німеччина втягнута у війну у 2027 році?")
    bindings = bind_public_event_roles(entity)
    assert binding_completeness(entity, bindings) == "HOUSE_BINDING_READY"
    assert bindings[0].radical_house == 10
    assert bindings[0].rule_id == "C42.30-COUNTRY-STATE-H10"
    sigs = resolve_public_event_significators(fixed_diagnostic_chart(), bindings)
    assert len(sigs) == 1
    assert sigs[0].ruler == "Mercury"
    assert sigs[0].house == 10


def test_foreign_attack_binds_both_roles_and_reverses_by_role():
    for question, subject, counterparty in [
        ("Чи нападе Росія на Німеччину?", "Russia", "Germany"),
        ("Чи нападе Німеччина на Росію?", "Germany", "Russia"),
    ]:
        entity = classify_subject_entity_v21(question)
        bindings = bind_public_event_roles(entity)
        assert binding_completeness(entity, bindings) == "HOUSE_BINDING_READY"
        assert [(b.role, b.entity, b.radical_house) for b in bindings] == [
            ("SUBJECT_COUNTRY", counterparty, 10),
            ("OPEN_OPPOSING_PARTY", subject, 7),
        ]
        assert len(resolve_public_event_significators(fixed_diagnostic_chart(), bindings)) == 2


def test_ambiguous_territory_and_civil_war_fail_closed():
    ambiguous = classify_subject_entity_v21("Чи буде війна в Німеччині у 2027 році?")
    assert binding_completeness(ambiguous, bind_public_event_roles(ambiguous)) == "PROPOSITION_CLARIFICATION_REQUIRED"
    territory = classify_subject_entity_v21("Чи буде війна на території Німеччини?")
    assert binding_completeness(territory, bind_public_event_roles(territory)) == "HOUSE_DOCTRINE_UNRESOLVED"
    civil = classify_subject_entity_v21("Чи буде громадянська війна в Німеччині?")
    assert binding_completeness(civil, bind_public_event_roles(civil)) == "HOUSE_BINDING_PARTIAL"
    assert all(b.role != "OPEN_OPPOSING_PARTY" for b in bind_public_event_roles(civil))
