from services.horary.war_start import evaluate_war_start_threshold


def _snapshot(**overrides):
    value = {
        "proposition_type": "WAR_START",
        "role_bindings": [
            {"role": "COUNTRY_STATE", "radical_house": 10},
            {"role": "OPPOSING_SIDE", "radical_house": 7},
        ],
        "translation_evidence": [
            {
                "status": "INVALID_DYNAMIC_TRANSLATION_SEQUENCE",
                "upstream_status": "SOURCE_OUTSIDE_ORB",
                "source_orb": {"inside": False},
                "target_orb": {"inside": False},
            }
        ],
        "collection_evidence": [
            {
                "status": "COLLECTION_NOT_VERIFIED",
                "dynamic_contacts_verified": False,
                "motion_gate_passed": False,
                "refranation_clear": True,
                "reception_gate_passed": False,
                "strength_gate_passed": False,
                "collection_verified": False,
            }
        ],
    }
    value.update(overrides)
    return value


def test_route_exhaustion_is_not_shown_without_real_world_claims():
    result = evaluate_war_start_threshold(
        _snapshot(),
        direct_verified=False,
        selected_route=None,
        direct_evidence={"status": "NO_PRIMARY_PERFECTION", "applying_state": "SEPARATING"},
        resolution_status="NO_VERIFIED_PERFECTION",
        route_context={"motion_state": "SEPARATING"},
    )
    assert result["route_truth"] == {
        **result["route_truth"],
        "direct": "FALSE",
        "translation": "FALSE",
        "collection": "FALSE",
    }
    assert result["status"] == "NOT_SHOWN"
    assert "ALL_CERTIFIED_WAR_START_ROUTES_FALSE" in result["reason_codes"]


def test_unknown_route_still_fails_closed():
    result = evaluate_war_start_threshold(
        _snapshot(translation_evidence=[{"status": "TARGET_OWNERSHIP_UNRESOLVED"}]),
        direct_verified=False,
        selected_route=None,
        direct_evidence={"status": "NO_PRIMARY_PERFECTION", "applying_state": "SEPARATING"},
        resolution_status="NO_VERIFIED_PERFECTION",
        route_context={"motion_state": "SEPARATING"},
    )
    assert result["route_truth"]["translation"] == "UNKNOWN"
    assert result["status"] == "CANNOT_DETERMINE"


def test_admitted_route_with_certified_blocker_remains_prevented():
    result = evaluate_war_start_threshold(
        _snapshot(),
        direct_verified=False,
        selected_route=None,
        direct_evidence={
            "status": "PROHIBITION_VERIFIED",
            "primary_dynamic_event": {"exact": True},
        },
        resolution_status="NO_VERIFIED_PERFECTION",
        blockers=[{"terminal": True, "blocker_type": "PROHIBITION"}],
        route_context={"within_current_orb": True, "future_exactness_exists": True},
    )
    assert result["status"] == "PREVENTED"

