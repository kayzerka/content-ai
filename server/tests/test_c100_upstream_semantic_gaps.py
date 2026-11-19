from services.horary.war_start import derive_c99_positive_event_evidence


def _base(**extra):
    value = {
        "proposition_type": "WAR_START",
        "role_bindings": [
            {"role": "COUNTRY_STATE", "radical_house": 10},
            {"role": "OPPOSING_SIDE", "radical_house": 7},
        ],
    }
    value.update(extra)
    return value


def test_no_armed_contact_shortcut_to_semantic_exclusions():
    result = derive_c99_positive_event_evidence(
        _base(armed_contact_diagnostic={"occurrence_status": "ARMED_CONTACT_YES"}),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={"motion_state": "APPLYING", "future_exactness_exists": True},
    )
    assert result["commencement_evidence"] is True
    assert result["negotiation_only"] == "UNKNOWN"
    assert result["isolated_contact_only"] == "UNKNOWN"


def test_missing_semantic_upstream_evidence_fails_closed():
    result = derive_c99_positive_event_evidence(
        _base(),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={"motion_state": "APPLYING", "future_exactness_exists": True},
    )
    assert result["negotiation_only"] == "UNKNOWN"
    assert result["isolated_contact_only"] == "UNKNOWN"


def test_explicit_upstream_semantics_are_consumed_without_target_field_injection():
    result = derive_c99_positive_event_evidence(
        _base(certified_event_semantics={
            "negotiation_state": "NOT_NEGOTIATION_ONLY",
            "isolated_contact_state": "NOT_ISOLATED_CONTACT_ONLY",
        }),
        direct_verified=True,
        direct_evidence={"direct_perfection_verified": True},
        route_context={"motion_state": "APPLYING", "future_exactness_exists": True},
    )
    assert result["negotiation_only"] is False
    assert result["isolated_contact_only"] is False

