from services.horary.war_start import evaluate_war_start_threshold
from services.horary.war_start import derive_c99_positive_event_evidence


def _snapshot(**extra):
    value = {
        "proposition_type": "WAR_START",
        "role_bindings": [
            {"role": "COUNTRY_STATE", "radical_house": 10},
            {"role": "OPPOSING_SIDE", "radical_house": 7},
        ],
        "existing_conflict_state": "NO_KNOWN_EXISTING_CONFLICT",
        "commencement_evidence": True,
        "armed_character_evidence": True,
        "negotiation_only": False,
        "isolated_contact_only": False,
        "continuation_of_existing_war": False,
    }
    value.update(extra)
    return value


def _evaluate(snapshot):
    return evaluate_war_start_threshold(
        snapshot,
        direct_verified=True,
        selected_route="DIRECT_PERFECTION",
        direct_evidence={"direct_perfection_verified": True},
        resolution_status="CERTIFIED",
    )


def test_negotiation_only_false_is_the_positive_exclusion_value():
    assert _evaluate(_snapshot())['status'] == 'YES'
    assert _evaluate(_snapshot(negotiation_only=True))['status'] == 'CANNOT_DETERMINE'


def test_isolated_contact_only_false_is_the_positive_exclusion_value():
    assert _evaluate(_snapshot())['status'] == 'YES'
    assert _evaluate(_snapshot(isolated_contact_only=True))['status'] == 'CANNOT_DETERMINE'


def test_c99_producer_bridge_requires_certified_armed_future_route():
    evidence = derive_c99_positive_event_evidence(
        _snapshot(armed_contact_diagnostic={"occurrence_status": "ARMED_CONTACT_YES"}),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={
            "motion_state": "APPLYING",
            "future_exactness_exists": True,
            "exactness_before_sign_change": True,
            "exactness_before_station": True,
            "refranation_clear": True,
        },
    )
    assert evidence["commencement_evidence"] is True
    assert evidence["negotiation_only"] == "UNKNOWN"
    assert evidence["isolated_contact_only"] == "UNKNOWN"


def test_c99_independent_semantic_signals_resolve_polarity():
    evidence = derive_c99_positive_event_evidence(
        _snapshot(
            certified_event_semantics={
                "negotiation_state": "NOT_NEGOTIATION_ONLY",
                "isolated_contact_state": "NOT_ISOLATED_CONTACT_ONLY",
            }
        ),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={"motion_state": "APPLYING", "future_exactness_exists": True},
    )
    assert evidence["negotiation_only"] is False
    assert evidence["isolated_contact_only"] is False


def test_c99_admitted_separating_route_is_negative_commencement_evidence():
    evidence = derive_c99_positive_event_evidence(
        _snapshot(),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={"motion_state": "SEPARATING", "future_exactness_exists": False},
    )
    assert evidence["commencement_evidence"] is False
    assert evidence["negotiation_only"] == "UNKNOWN"
    assert evidence["isolated_contact_only"] == "UNKNOWN"
