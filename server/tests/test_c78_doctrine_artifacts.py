import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_c78_every_remaining_proposition_has_explicit_doctrine_state():
    data = json.loads((DOCS / "C78.REMAINING_PROPOSITION_DOCTRINE_MATRIX.json").read_text())
    assert data["rows"]
    assert all(row["status"] in {"DOCTRINE_BLOCKED", "SOURCE_BLOCKED"} for row in data["rows"])
    assert all(row["event_definition"] == "UNRESOLVED" for row in data["rows"])


def test_c78_acceptance_separates_supported_and_fail_closed_results():
    data = json.loads((DOCS / "C78.PROD_ACCEPTANCE_RESULTS.json").read_text())
    assert data["total"] >= 1000
    assert data["prod_ready_pass"] > 0
    assert data["expected_fail_closed"] > 0
    assert data["unexpected_fail"] == 0


def test_c78_timing_units_remain_fail_closed_without_doctrine():
    data = json.loads((DOCS / "C78.TIMING_UNIT_CERTIFICATION.json").read_text())
    assert data["automatic_selection"] == "DOCTRINE_UNRESOLVED"
    assert data["fallback"] == "UNIT_AMBIGUOUS; never default to days"
