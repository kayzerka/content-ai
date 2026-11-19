import json
from pathlib import Path


DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_directional_repayment_remains_engine_fail_closed():
    matrix = json.loads((DOCS / "C42.17B_REPAYMENT_MATRIX.json").read_text())
    assert len(matrix["rows"]) == 6
    assert {row["certification_status"] for row in matrix["rows"]} == {
        "ENGINE_PROPOSITION_MODEL_INSUFFICIENT"
    }


def test_h2_h7_h8_diagnostic_proves_single_target_difference():
    diagnostic = json.loads(
        (DOCS / "C42.17B_H2_H7_H8_ENGINE_DIAGNOSTIC.json").read_text()
    )
    planets = [
        diagnostic["alternatives"][house]["significators"]["quesited"]["planet"]
        for house in ("H2", "H7", "H8")
    ]
    assert planets == ["Jupiter", "Venus", "Mercury"]
    assert diagnostic["alternatives"]["H2"]["final_judgment"]["status"] == "NOT_EVALUABLE"


def test_ownership_is_not_possession():
    matrix = json.loads((DOCS / "C42.17B_OWNERSHIP_MATRIX.json").read_text())
    assert matrix["rows"][0]["owner"] == "QUESTIONER"
    assert matrix["rows"][0]["holder"] == "SPOUSE"
    assert matrix["rows"][0]["money_house"] == "H2"
