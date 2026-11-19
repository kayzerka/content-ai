import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


def test_c77_inventory_has_explicit_terminal_states():
    data = json.loads((DOCS / "C77.MASTER_PROPOSITION_INVENTORY.json").read_text())
    allowed = {"PROD_READY", "DOCTRINE_BLOCKED", "SOURCE_BLOCKED", "SEMANTIC_BLOCKED", "UNSUPPORTED_BY_PRODUCT"}
    assert data["propositions"]
    assert all(row["prod_status"] in allowed for row in data["propositions"])


def test_c77_acceptance_is_real_client_result_corpus():
    data = json.loads((DOCS / "C77.PROD_ACCEPTANCE_RESULTS.json").read_text())
    assert data["total"] >= 500
    assert data["failed"] == 0
    assert data["passed"] == data["total"]
    assert all(row.get("client_answer") for row in data["rows"])


def test_c77_timing_boundary_remains_fail_closed():
    data = json.loads((DOCS / "C77.TIMING_BOUNDARY.json").read_text())
    assert data["automatic_unit_selection"] == "DOCTRINE_UNRESOLVED"
    assert data["gate_bypass_count"] == 0
