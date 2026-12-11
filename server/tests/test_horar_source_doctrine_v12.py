
from services.horary.source_doctrine import ruler_house_plan,method_scope
from services.horary.frawley_house_doctrine import resolve_frawley_house
from test_horar_derived_house_timing_v7 import result

def test_source_plans_explicit_role_only():
    assert ruler_house_plan("UNRESOLVED") is None
    plan=ruler_house_plan("FOREIGN_RULER")
    assert plan["lilly"]["subject_house"]==10
    assert plan["lilly"]["event_houses"]==[5]
    assert plan["frawley"]["subject_house"]==6
    assert plan["frawley"]["event_houses"]==[1,8]
    assert ruler_house_plan("RULER")["frawley"]["subject_house"]==10
    assert not plan["prediction_certified"]
    assert not method_scope("WHEN")["event_timing_available"]

def test_control_rule_confirmed_but_not_admitted():
    decision=resolve_frawley_house("",subject_role="FOREIGN_RULER",foreign_context=True)
    assert decision.status=="SOURCE_RULE_CONFIRMED"
    assert not decision.apply_allowed
    assert resolve_frawley_house("",subject_role="FOREIGN_RULER",foreign_context=False).base_house is None

def test_both_frawley_contexts_reach_engine(result):
    a=result.analysis
    ctx=a.doctrine_engine_results["frawley"]
    assert ctx["subject_house"]==6 and ctx["event_house"]==1
    assert ctx["status"]=="MATHEMATICAL_EVALUATED"
    assert ctx["source_rule"]["event_houses"]==[1,8]
    assert ctx["additional_event_results"][0]["event_house"]==8
    assert ctx["additional_event_results"][0]["status"]=="MATHEMATICAL_EVALUATED"
    assert not ctx["event_interpretation_allowed"]
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
