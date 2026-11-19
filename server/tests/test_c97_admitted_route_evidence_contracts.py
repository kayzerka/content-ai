from services.horary.war_start import evaluate_war_start_threshold


def _snapshot(**overrides):
    base = {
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
    base.update(overrides)
    return base


def test_engine_evidence_can_reach_yes_when_all_approved_fields_are_supplied():
    result = evaluate_war_start_threshold(
        _snapshot(),
        direct_verified=True,
        selected_route="DIRECT_PERFECTION",
        direct_evidence={"direct_perfection_verified": True},
        resolution_status="CERTIFIED",
    )
    assert result["status"] == "YES"
    assert result["event_evidence_producers"]["COMMENCEMENT_EVIDENCE"]["value"] is True
    assert result["event_evidence_producers"]["NEGOTIATION_EXCLUSION"]["value"] is False
    assert result["event_evidence_producers"]["ISOLATED_CONTACT_EXCLUSION"]["value"] is False


def test_missing_positive_route_discriminator_remains_unknown_and_fail_closed():
    result = evaluate_war_start_threshold(
        _snapshot(commencement_evidence="UNKNOWN"),
        direct_verified=True,
        selected_route="DIRECT_PERFECTION",
        direct_evidence={"direct_perfection_verified": True},
        resolution_status="CERTIFIED",
    )
    assert result["status"] == "CANNOT_DETERMINE"
    assert "COMMENCEMENT_EVIDENCE" in result["applicable_missing_requirements"]


def test_armed_contact_is_supporting_evidence_only():
    result = evaluate_war_start_threshold(
        _snapshot(armed_character_evidence=True),
        direct_verified=True,
        selected_route="DIRECT_PERFECTION",
        direct_evidence={"direct_perfection_verified": True},
        resolution_status="CERTIFIED",
    )
    assert result["status"] == "YES"
    assert result["event_evidence_producers"]["ARMED_CHARACTER_EVIDENCE"]["producer"] == "armed_contact_diagnostic"

