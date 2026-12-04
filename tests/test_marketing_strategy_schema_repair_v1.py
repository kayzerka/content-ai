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

def stories_plan_fixture():
    from datetime import date, timedelta
    from types import SimpleNamespace
    start = date(2026, 12, 4)
    draft = SimpleNamespace(sales_algorithm=planner.stories.KEY, story_counts=[1, 2, 1, 1],
                            platforms=["instagram"], start_date=start)
    dates = [(start + timedelta(days=i)).isoformat() for i in range(4)]
    items = [dict(date=dates[day], platform="instagram", product_id="p", format="story",
                  topic="Тема", hook="Готовий текст", cta=cta)
             for day, cta in [(0, "🔥"), (1, ""), (1, "+"), (2, ""), (3, "Напишіть мені")]]
    return draft, dates, {"items": items}


def test_stories_intermediate_cta_can_be_empty():
    draft, dates, value = stories_plan_fixture()
    value["items"][3]["cta"] = None
    rows = planner.validate_plan(value, dates, {"p"}, {"instagram"}, max_items=5, stories_mode=True)
    assert rows[1]["cta"] == rows[3]["cta"] == ""
    assert rows[0]["cta"] == "🔥"
    assert rows[2]["cta"] == "+"
    with pytest.raises(HTTPException) as exc:
        planner.validate_plan(value, dates, {"p"}, {"instagram"}, max_items=5)
    assert "items[2].cta" in exc.value.detail


def test_plan_retry_preserves_method_scope_and_counts(monkeypatch):
    draft, dates, valid = stories_plan_fixture()
    calls = []
    bad = {"items": [dict(row) for row in valid["items"]]}
    bad["items"][1]["hook"] = ["invalid"]
    def generate(context, kind):
        calls.append((context, kind))
        return bad if len(calls) == 1 else valid
    monkeypatch.setattr(planner, "generate", generate)
    context = {"sales_days": dates, "linked_crm_campaign": {"offer": "Approved offer"}}
    rows = planner.generate_valid_plan(context, draft, dates, {"p"})
    assert len(calls) == 2
    assert "items[2].hook" in calls[1][0]["plan_schema_error"]
    assert calls[1][0]["linked_crm_campaign"] == context["linked_crm_campaign"]
    assert [row["campaign_day"] for row in rows] == [0, 1, 1, 2, 3]


def test_plan_wrong_daily_count_retried_and_rejected(monkeypatch):
    draft, dates, value = stories_plan_fixture()
    value["items"][2]["date"] = dates[2]
    calls = []
    def generate(context, kind):
        calls.append(context)
        return value
    monkeypatch.setattr(planner, "generate", generate)
    with pytest.raises(HTTPException) as exc:
        planner.generate_valid_plan({}, draft, dates, {"p"})
    assert exc.value.status_code == 422
    assert len(calls) == 2
    assert "День 1" in calls[1]["plan_schema_error"]


def test_plan_wrong_product_reports_exact_field():
    draft, dates, value = stories_plan_fixture()
    value["items"][0]["product_id"] = "other"
    with pytest.raises(HTTPException) as exc:
        planner.validate_plan(value, dates, {"p"}, {"instagram"}, max_items=5, stories_mode=True)
    assert "items[1].product_id" in exc.value.detail
