
import pytest
from services.horary.explanation import build_user_result, deterministic_safe_summary, _result_timing_requested
from test_horar_derived_house_timing_v7 import result
from test_horar_mechanism_authority_v4 import make_career
from types import SimpleNamespace

def test_ordinary_when_without_deadline():
    r=make_career()
    a=r.analysis.model_copy(update={"timing_requested":True,
        "timing_answer":{"status":"TIMING_NOT_ELIGIBLE","intent":"WHEN","candidate_count":0,"candidate_route_ids":[]}})
    # Presentation tests only; do not persist a modified analysis/hash.
    a=a.model_copy(update={"timing_intent":None})
    view=build_user_result(r.model_copy(update={"analysis":a}),certified_timing=False)
    assert view["timing"]["requested"] is True
    assert view["timing"]["deadline_status"]=="TIMING_UNAVAILABLE"
    assert "Строк запитано" in view["timing"]["deadline_text"]

def test_no_timing_request():
    view=build_user_result(make_career())
    assert view["timing"]["requested"] is False
    assert view["timing"]["deadline_status"]=="NOT_REQUESTED"

def test_when_intent_survives_stale_boolean():
    a=SimpleNamespace(timing_requested=False,timing_intent=None,timing_answer={"intent":"WHEN"})
    assert _result_timing_requested(a)

def test_named_event_has_explicit_missing_rule(result):
    a=result.analysis
    view=build_user_result(result)
    assert view["answer_status"]=="CANNOT_DETERMINE"
    assert view["perfection"]["status"]=="DOCTRINE_UNRESOLVED"
    assert view["timing"]["requested"] is True
    assert view["timing"]["available"] is False
    assert view["timing"]["deadline_status"]=="TIMING_UNAVAILABLE"
    assert view["technical_details"]["event_admission"]["status"]=="NOT_ADMITTED"
    assert "Суб’єкт:" in view["judgment_reason"]
    assert view["judgment"]==a.final_judgment["status"]
    assert deterministic_safe_summary(result)["user_result"]==view
