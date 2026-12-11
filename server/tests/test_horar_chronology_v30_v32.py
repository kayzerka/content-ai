
import pytest
from services.horary.chronology_v30_v32 import bounded_scan,topology,timing_gate,compact,coverage,report
from services.horary.context_evidence import PLANETS
from services.horary.chart_explanation import enrich_payload,chart_summary
from services.horary.explanation import build_grounding_payload
from test_horar_context_evidence_v14 import result

def sample(p,t):
    # Synthetic linear ephemeris: Moon reaches Mars at -1 then Venus at +1.
    starts={"Moon":100.,"Mars":90.,"Venus":110.,"Sun":142.,"Mercury":145.,"Jupiter":137.,"Saturn":145.}
    speeds={"Moon":10.,"Mars":0.,"Venus":0.,"Sun":1.,"Mercury":1.,"Jupiter":0.,"Saturn":0.}
    return ((starts[p]+speeds[p]*t)%360,speeds[p])

def test_past_future_translation_and_boundary_dedup():
    scan=bounded_scan(sample,span=2.,step=.125)
    t=topology(scan,"Mars","Venus")
    r=[x for x in t["indirect_candidates"] if x["mediator"]=="Moon"]
    assert len(r)==1 and r[0]["kind"]=="PAST_TO_FUTURE_TRANSLATION"
    assert [x["astronomical_offset_days"] for x in r[0]["legs"]]==[-1.,1.]
    assert not r[0]["route_admitted"] and not t["event_timing_available"]
    assert len([x for x in scan["roots"] if x["pair"]==["Moon","Mars"] and x["aspect"]=="CONJUNCTION"])==1

def test_two_roots_around_relative_reversal_and_wrap():
    def ep(p,t):
        if p=="Mercury":return ((359.9+t*t)%360,2*t)
        if p=="Venus":return (0.,0.)
        return sample(p,t)
    scan=bounded_scan(ep,span=1.,step=.125)
    hits=[x for x in scan["roots"] if set(x["pair"])=={"Mercury","Venus"} and x["aspect"]=="CONJUNCTION"]
    assert [x["t"] for x in hits]==pytest.approx([-.1**.5,.1**.5],abs=1e-7)
    assert topology(scan,"Mercury","Venus")["repeated_aspect_types"]==["CONJUNCTION"]

def test_all_supported_indirect_variants_without_guessing_prevention():
    def edge(p,q,t,ps,qs):
        return {"pair":[p,q],"aspect":"SEXTILE","t":t,"speeds":{p:ps,q:qs},"residual_deg":0.}
    for label,first,second in [
        ("TWO_FUTURE_CONTACT_TRANSLATION",edge("Moon","Mars",1,10,1),edge("Moon","Venus",2,10,2)),
        ("TWO_FUTURE_CONTACT_COLLECTION",edge("Saturn","Mars",1,.1,1),edge("Saturn","Venus",2,.1,2)),
        ("PAST_LEG_COLLECTION",edge("Saturn","Mars",-1,.1,1),edge("Saturn","Venus",2,.1,2)),
        ("CHAIN_REACTION_TRANSLATION",edge("Mercury","Mars",1,1,2),edge("Mercury","Venus",2,1,.5))]:
        scan={"roots":[first,second],"stations":[],"ingresses":[]}
        r=topology(scan,"Mars","Venus")["indirect_candidates"]
        assert [x["kind"] for x in r]==[label]
        assert r[0]["status"]=="CONTEXT_REVIEW_REQUIRED" and not r[0]["route_admitted"]

def test_exact_gate_reason_and_coverage():
    r=timing_gate({"timing_eligible":False,"timing_allowed":True,"judgment_status":"INDETERMINATE"},
        {"status":"TIMING_NOT_ELIGIBLE","intent":"WHEN"},"EVENT_NOT_CERTIFIED")
    assert r["admission_reason"]=="EVENT_NOT_CERTIFIED" and not r["authority_changed"]
    v=coverage({"mode":"AI_VALIDATED_SECTIONS","retained_sections":["a","b"],"rejected_sections":["b","c"]},"PARTIALLY_VALIDATED")
    assert v["fully_retained_fields"]==["a"] and v["partially_retained_fields"]==["b"]
    assert v["fully_rejected_fields"]==["c"] and not v["full_prose_validated"]

def test_actual_chart_and_snapshot_grounding(result):
    a=result.analysis
    r=a.doctrine_comparison["frawley_chronology_v30"]
    assert r["status"]=="BOUNDED_CHRONOLOGY_EVALUATED",r
    assert r["epoch_positions_verified"]
    assert {x["context_id"] for x in r["contexts"]}=={"FRAWLEY","FRAWLEY_H8"}
    assert not r["event_judgment_changed"] and not r["event_timing_changed"]
    gate=a.doctrine_comparison["timing_gate_v31"]
    assert gate["timing_eligible"] is False
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    p=enrich_payload(result,build_grounding_payload(result))
    f=next(x for x in p.qualifying_evidence if x.fact_id=="PARAM:CHRONOLOGY_V30")
    assert f.value["value"]==compact(r)
    assert "astronomical_offset_days" not in str(f.value)
    v=chart_summary(result)["chart_interpretation"]
    assert v["timing_gate_v31"]==gate
    assert "ai_coverage_v32" in v
