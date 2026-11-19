from services.horary.war_start import evaluate_war_start_threshold


def _snapshot(**overrides):
    value = {
        "proposition_type": "WAR_START",
        "role_bindings": [
            {"role": "COUNTRY_STATE", "entity": "A", "radical_house": 10},
            {"role": "OPPOSING_SIDE", "entity": "B", "radical_house": 7},
        ],
        "existing_conflict_state": "NO_KNOWN_EXISTING_CONFLICT",
        "commencement_evidence": False,
        "armed_character_evidence": False,
        "negotiation_only": False,
        "isolated_contact_only": False,
        "continuation_of_existing_war": False,
    }
    value.update(overrides)
    return value


def test_exhausted_false_routes_can_emit_not_shown_without_binary_no():
    result = evaluate_war_start_threshold(
        _snapshot(), direct_verified=False, selected_route=None,
        direct_evidence={"status": "NO_PRIMARY_PERFECTION"},
        resolution_status="NO_VERIFIED_PERFECTION",
    )
    assert result["status"] == "NOT_SHOWN"
    assert result["result"] == result["outcome_status"] == "NOT_SHOWN"


def test_unknown_required_state_remains_cannot_determine():
    result = evaluate_war_start_threshold(
        _snapshot(existing_conflict_state="UNKNOWN", commencement_evidence="UNKNOWN"),
        direct_verified=False, selected_route=None,
        direct_evidence={"status": "NO_PRIMARY_PERFECTION"},
        resolution_status="NO_VERIFIED_PERFECTION",
    )
    assert result["status"] == "CANNOT_DETERMINE"
    assert result["result"] == result["outcome_status"] == "CANNOT_DETERMINE"


def test_blocker_is_prevented_only_after_candidate_route_exists():
    result = evaluate_war_start_threshold(
        _snapshot(), direct_verified=True, selected_route="DIRECT_PERFECTION",
        direct_evidence={"status": "PROHIBITION_VERIFIED"},
        resolution_status="CERTIFIED",
        blockers=({"blocker_type": "PROHIBITION", "terminal": True},),
        route_context={"within_current_orb": True, "future_exactness_exists": True},
    )
    assert result["status"] == "PREVENTED"
    assert result["result"] == result["outcome_status"] == "PREVENTED"

