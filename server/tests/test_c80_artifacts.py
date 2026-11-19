import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_c80_acceptance_separates_promoted_and_fail_closed():
    data = json.loads((DOCS / "C80.PROD_ACCEPTANCE_RESULTS.json").read_text())
    assert data["total"] >= 1500
    assert data["prod_ready_pass"] > 0
    assert data["expected_fail_closed"] > 0
    assert data["unexpected_fail"] == 0


def test_c80_timing_unit_resolver_does_not_guess():
    data = json.loads((DOCS / "C80.CONTEXTUAL_TIMING_UNIT_DOCTRINE.json").read_text())
    assert data["automatic_selection"] == "NOT_CERTIFIED"
    assert data["never_default"] == "days"


def test_c80_public_event_boundary_keeps_war_end_separate():
    data = json.loads((DOCS / "C80.PUBLIC_EVENT_DECOMPOSITION.json").read_text())
    assert data["armed_contact_equals_war_end"] is False
    assert "WAR_CESSATION" in data["events"]
