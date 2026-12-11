
import pytest
from types import SimpleNamespace
from services.horary import adapter
from services.horary.explanation import build_grounding_payload,build_user_result
from services.horary.chart_explanation import enrich_payload,chart_prompt
from test_horar_derived_house_timing_v7 import result

def test_named_event_has_own_unadmitted_authority(result):
    a=result.analysis
    assert a.final_judgment["authority_scope"]=="EVENT_SPECIFIC_DOCTRINE_UNRESOLVED"
    assert a.final_judgment["reason_codes"]==["EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED"]
    assert a.significators["generic_query_judgment_diagnostic"]
    assert a.event_contract["selected_perfection_route"] is None
    assert a.event_contract["timing_eligible"] is False
    assert a.event_contract["timing_allowed"] is False
    assert not a.timing_candidates
    assert a.timing_answer["intent"]=="WHEN"
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    p=enrich_payload(result,build_grounding_payload(result))
    assert {"PARAM:EVENT_SCOPE","PARAM:EVENT_ADMISSION_REASON"}<=p.fact_ids
    assert not [i for i in p.fact_ids if i.startswith("TIMING:") and i.endswith((":WINDOW",":DURATION"))]
    prompt=chart_prompt(p,"base")
    for marker in ("EVENT SCOPE:","REQUESTED TIMING:","MECHANISM SCOPE:"):
        assert marker in prompt
    view=build_user_result(result)
    assert view["timing"]["requested"] is True
    assert view["timing"]["available"] is False

def test_no_arbitrary_future_square(monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError("A separating relationship must not start a square search")
    monkeypatch.setattr(adapter,"find_dynamic_exact_aspect",forbidden)
    context={"significators":{"querent":{"planet":"Jupiter"},"quesited":{"planet":"Mars"}},
             "aspect_geometry":{"aspect_name":"CONJUNCTION","aspect_angle_deg":0.0,"absolute_delta_deg":6.0},
             "aspect_motion":{"state":"SEPARATING","mathematical_applying":False}}
    d=adapter._c154_f60_aspect_diagnostic(None,context,None)
    assert d["aspect_name"]=="CONJUNCTION"
    assert d["timing_rejection_reason"]=="NO_APPLYING_PRIMARY_CONTACT"
    assert d["astronomical_aspect_date"] is None
    assert d["horary_event_timing_candidate"] is None

def test_actual_aspect_search_not_fixed_square(monkeypatch):
    seen=[]
    def solver(chart,a,b,**kw):
        seen.append((a,b,kw))
        return None
    monkeypatch.setattr(adapter,"find_dynamic_exact_aspect",solver)
    context={"significators":{"querent":{"planet":"Moon"},"quesited":{"planet":"Venus"}},
             "aspect_geometry":{"aspect_name":"SEXTILE","aspect_angle_deg":60.0,"absolute_delta_deg":3.0},
             "aspect_motion":{"state":"APPLYING","mathematical_applying":True}}
    d=adapter._c154_f60_aspect_diagnostic(None,context,None)
    assert len(seen)==1 and seen[0][2]["aspect_name"]=="SEXTILE"
    assert seen[0][2]["aspect_angle_deg"]==60.0
    assert d["perfection_admitted"] is False
    assert d["horary_event_timing_candidate"] is None
