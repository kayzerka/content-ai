"""Regression tests for the publication strategy schema and bounded repair."""
import sys
from pathlib import Path
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import marketing_campaign_planner_v1 as planner


def valid_strategy():
    return {key: "Текст " + key for key in planner.STRATEGY_KEYS}


def test_valid_strategy_needs_one_generation(monkeypatch):
    calls = []
    def generate(context, kind):
        calls.append((context, kind))
        return valid_strategy()
    monkeypatch.setattr(planner, "generate", generate)
    assert planner.generate_valid_strategy({"sales_method": {"id": "stories"}}) == valid_strategy()
    assert len(calls) == 1


def test_invalid_strategy_repaired_without_losing_context(monkeypatch):
    calls = []
    invalid = valid_strategy()
    invalid["pillars"] = ["not a string"]
    del invalid["metrics"]
    def generate(context, kind):
        calls.append((context, kind))
        return invalid if len(calls) == 1 else valid_strategy()
    monkeypatch.setattr(planner, "generate", generate)
    context = {"sales_method": {"id": "stories"}, "sales_days": [0, 1, 2, 3],
               "linked_crm_campaign": {"offer": "Approved offer"},
               "required_corrections": [{"reason": "review"}]}
    assert planner.generate_valid_strategy(context) == valid_strategy()
    assert len(calls) == 2
    assert all(calls[1][0][key] == value for key, value in context.items())
    assert calls[1][0]["strategy_schema_errors"] == [
        "pillars: expected string, got list", "metrics: missing"]


def test_invalid_strategy_still_rejected_after_two_attempts(monkeypatch):
    calls = []
    def generate(context, kind):
        calls.append(context)
        return {"strategy": valid_strategy()}
    monkeypatch.setattr(planner, "generate", generate)
    with pytest.raises(HTTPException) as exc:
        planner.generate_valid_strategy({})
    assert exc.value.status_code == 502
    assert "positioning: missing" in exc.value.detail
    assert len(calls) == 2
