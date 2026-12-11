
from types import SimpleNamespace
import pytest
from services.horary.event_specific_doctrine_v20 import (
    scope,party_pair,frawley_contact_research,historical_context_text,admitted_windows,report)
from test_horar_context_evidence_v14 import result

@pytest.mark.parametrize("prop,matter,intent,expected",[
    ("WAR_START","ARMED_CONFLICT","WHEN","WAR_START"),
    ("WAR_END","ARMED_CONFLICT","WHEN","WAR_END"),
    ("EVENT_OCCURRENCE","DEATH","WHEN","DEATH_TIMING"),
    ("EVENT_OCCURRENCE","DEATH","NONE","DEATH_OCCURRENCE"),
    ("EVENT_OCCURRENCE","INHERITANCE","WHEN",None),
])
def test_scope(prop,matter,intent,expected):
    assert scope(prop,matter,intent)==expected

def test_war_end_and_start_do_not_share_roles():
    snap={"role_bindings":[{"role":"CONFLICT_SIDE","entity":"A","radical_house":1},
                           {"role":"COUNTRY_STATE","entity":"A","radical_house":10},
                           {"role":"OPPOSING_SIDE","entity":"B","radical_house":7}]}
    assert [x["radical_house"] for x in party_pair("WAR_END",snap)]==[1,7]
    assert [x["radical_house"] for x in party_pair("WAR_START",snap)]==[10,7]
    snap["role_bindings"].pop()
    assert party_pair("WAR_END",snap) is None

def test_frawley_special_contact_checks_station_and_sun():
    def exact(chart,a,b,*,aspect_name,aspect_angle_deg,max_days):
        if b=="Sun" or aspect_name!="TRINE":return None
        return SimpleNamespace(time_from_chart_days=3.0,dynamically_verified=True)
    no=lambda *a,**k:None
    good=frawley_contact_research(None,"Jupiter","Mars",exact=exact,station=no)
    assert good["status"]=="CONTACT_FOUND_WITHOUT_DETECTED_BARRIER"
    assert good["contacts"][0]["astronomical_elapsed_days"]==3
    assert good["event_date"] is None
    def station(chart,p,*,max_days):
        return SimpleNamespace(time_from_chart_days=1.0) if p=="Mars" else None
    bad=frawley_contact_research(None,"Jupiter","Mars",exact=exact,station=station)
    assert bad["status"]=="BARRIER_BEFORE_OR_AT_CONTACT"
    assert bad["alternative_significator_review_required"]
    assert not bad["event_timing_available"]

def test_no_calendar_from_astronomical_contact():
    e={"event_id":"E","selected_perfection_route":"DIRECT_PERFECTION","timing_eligible":False}
    c={"source_event_id":"E","timing_event_id":"TIMING:E:DIRECT_PERFECTION",
       "symbolic_timing":{"status":"UNIT_CERTIFIED"},
       "calendar_projection":{"window_start_local":"2027-01-01","window_end_local":"2027-02-01"}}
    assert admitted_windows(e,{"status":"TIMING_CERTIFIED"},[c])==[]
    e["timing_eligible"]=True
    assert len(admitted_windows(e,{"status":"TIMING_CERTIFIED"},[c]))==1
    assert admitted_windows(e,{"status":"TIMING_CERTIFIED"},[{**c,"source_event_id":"OTHER"}])==[]

def test_v20_stored_report_and_rendered_contexts(result):
    from services.horary.chart_explanation import chart_summary
    a=result.analysis
    r=a.doctrine_comparison["event_specific_doctrine"]
    assert r["event_kind"]=="DEATH_TIMING"
    assert {x["context_id"] for x in r["context_interpretations"]}=={"GENERIC_QUERY","LILLY","FRAWLEY","FRAWLEY_H8"}
    assert len(r["frawley_contact_research"])==2
    lilly=next(x["text"] for x in r["context_interpretations"] if x["context_id"]=="LILLY")
    assert "підтверджено передачу світла" in lilly and "Венера" in lilly
    assert not r["event_timing_available"]
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    assert chart_summary(result)["chart_interpretation"]["event_specific_doctrine"]==r
