
from types import SimpleNamespace
import pytest
from services.horary.frawley_diagnostic_v24 import (
    PLANETS,VERSION,reception,sign_gate,ContactScan,mechanisms,evaluate)
from services.horary.chart_explanation import enrich_payload,chart_summary
from services.horary.explanation import build_grounding_payload
from test_horar_context_evidence_v14 import result

def chart():
    return {"planets":{p:{"longitude":20., "speed_longitude":float(i+1)} for i,p in enumerate(PLANETS)}}

def test_reception_actor_direction_negative_and_ambivalent():
    c=chart()
    c["planets"]["Moon"]["longitude"]=95.
    c["planets"]["Mars"]["longitude"]=30.
    r=reception(c,"Moon","Mars","DAY")
    ab,ba=r["directions"]
    assert ab["actor"]=="Moon" and ab["target"]=="Mars"
    assert "triplicity" in ab["positive_families"] and "fall" in ab["negative_families"]
    assert ab["polarity"]=="AMBIVALENT"
    assert not r["numerical_score_used"]
    assert not r["aspect_required_for_disposition"]
    assert ba["actor"]=="Mars" and ba["target"]=="Moon"
    assert reception(c,"Moon","Mars","UNRESOLVED")["status"]=="PARTIAL"

def test_no_moiety_gate_and_preceding_contacts():
    c=chart()
    c["planets"]["Moon"]["longitude"]=1.
    c["planets"]["Mars"]["longitude"]=18.
    c["planets"]["Jupiter"]["longitude"]=10.
    def exact(a,b,*,aspect_name,aspect_angle_deg,max_days):
        if aspect_name!="CONJUNCTION":return None
        if {a,b}=={"Moon","Mars"}:t=4.
        elif {a,b}=={"Moon","Jupiter"}:t=2.
        else:return None
        return SimpleNamespace(time_from_chart_days=t,dynamically_verified=True,longitude_a=20.,longitude_b=20.)
    scan=ContactScan(c,exact,lambda *a,**k:None,lambda *a,**k:None).scan()
    r=mechanisms(scan,"Moon","Mars","DAY")
    assert r["direct"]["contact"]["astronomical_elapsed_days"]==4.
    assert r["direct"]["status"]=="INTERVENING_CONTACT_CONTEXT_REQUIRED"
    assert r["direct"]["moiety_gate_used"] is False
    assert not r["route_admitted"] and not r["event_timing_available"]

def test_sign_change_context_not_blanket_rejection():
    c=chart()
    c["planets"]["Moon"]["longitude"]=28.
    c["planets"]["Mars"]["longitude"]=32.
    hit={"t":1.,"longitude_a":32.,"longitude_b":32.}
    assert sign_gate(c,"Moon","Mars",hit,{"Moon":.5},{})=="EARLY_NEXT_SIGN_CONTEXT_REQUIRED"
    assert sign_gate(c,"Moon","Mars",hit,{"Moon":.5},{"Moon":.25})=="STATION_CONTEXT_REVIEW"
    hit["longitude_a"]=hit["longitude_b"]=35.
    assert sign_gate(c,"Moon","Mars",hit,{"Moon":.5},{})=="OUTSIDE_ORDINARY_NEXT_SIGN_LIMIT"

def test_future_translation_and_collection_candidates():
    c=chart()
    for p,v in {"Moon":13.,"Mercury":1.2,"Venus":1.,"Saturn":.05}.items():
        c["planets"][p]["speed_longitude"]=v
    def exact(a,b,*,aspect_name,aspect_angle_deg,max_days):
        if aspect_name!="CONJUNCTION":return None
        pair={a,b}
        t=1. if pair in ({"Moon","Mercury"},{"Saturn","Mercury"}) else 2. if pair in ({"Moon","Venus"},{"Saturn","Venus"}) else None
        return None if t is None else SimpleNamespace(time_from_chart_days=t,dynamically_verified=True,longitude_a=20.,longitude_b=20.)
    scan=ContactScan(c,exact,lambda *a,**k:None,lambda *a,**k:None).scan()
    r=mechanisms(scan,"Mercury","Venus","NIGHT")
    by={x["mediator"]:x for x in r["indirect_candidates"]}
    assert by["Moon"]["kind"]=="TWO_FUTURE_CONTACT_TRANSLATION"
    assert by["Saturn"]["kind"]=="TWO_FUTURE_CONTACT_COLLECTION"
    assert all(not x["route_admitted"] and not x["fixed_reception_threshold_used"] for x in by.values())
    assert "PAST_TO_FUTURE_TRANSLATION" in r["unimplemented_variants"]

def test_absence_of_author_bindings_does_not_inherit_lilly():
    def forbidden(*args,**kwargs):raise AssertionError("No computation without binding")
    r=evaluate(chart(),{"contexts":[{"context_id":"LILLY"}]},exact=forbidden,station=forbidden,ingress=forbidden)
    assert r["status"]=="NO_INDEPENDENT_FRAWLEY_ROLE_BINDINGS"
    assert r["ephemeris_calls"]==0 and not r["contexts"]

def test_actual_engine_integration(result):
    a=result.analysis
    r=a.doctrine_comparison["event_specific_doctrine"]["frawley_diagnostic_v24"]
    assert r["schema_version"]==VERSION
    assert {x["context_id"] for x in r["contexts"]}=={"FRAWLEY","FRAWLEY_H8"}
    assert r["independent_reception_interpretation"] and r["independent_contact_topology"]
    assert r["shared_dignity_table"] and r["shared_ephemeris"]
    assert not r["full_author_engine_complete"]
    assert r["ephemeris_calls"]==105
    assert not r["event_judgment_changed"] and not r["event_timing_changed"]
    p=enrich_payload(result,build_grounding_payload(result))
    f=next(f for f in p.qualifying_evidence if f.fact_id=="PARAM:EVENT_DOCTRINE_V22:FRAWLEY")
    assert f.value["value"]["frawley_diagnostic_v24"]==r
    for other in p.qualifying_evidence:
        if other.fact_id in {"PARAM:EVENT_DOCTRINE_V22:LILLY","PARAM:EVENT_DOCTRINE_V22:TIMING"}:
            assert "frawley_diagnostic_v24" not in other.value["value"]
    v=chart_summary(result)["chart_interpretation"]["event_interpretation_v22"]
    assert "V24: окремий алгоритм Фроулі" in next(x["text"] for x in v["sections"] if x["section_id"]=="FRAWLEY")
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
