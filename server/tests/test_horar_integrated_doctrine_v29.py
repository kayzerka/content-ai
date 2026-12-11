
import itertools
from types import SimpleNamespace
import pytest
from services.horary.integrated_doctrine_v26_v29 import (
    conflict,relative_scale,timing,planet_position,principal_pair,VERSION,compact_conflict,lilly_hard_translation)
from services.horary.chart_explanation import enrich_payload,chart_summary,chart_prompt
from services.horary.explanation import build_grounding_payload
from services.horary.event_interpretation_v22 import catalogue,template,resolve,panel
from test_horar_context_evidence_v14 import result

def chart():
    return {"cusps":[float(i*30) for i in range(12)],
        "planets":{p:{"longitude":x,"speed_longitude":1.} for p,x in
          zip(("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn"),(15.,45.,75.,195.,5.,245.,275.))}}

def fixture(kind):
    c=chart()
    a,b=("Saturn","Venus") if kind=="WAR_START" else ("Mars","Venus")
    h=10 if kind=="WAR_START" else 1
    roles=[{"role":"COUNTRY_STATE" if h==10 else "CONFLICT_SIDE","entity":"Alpha","radical_house":h},
        {"role":"OPPOSING_SIDE","entity":"Beta","radical_house":7}]
    ctx={"status":"MATHEMATICAL_EVALUATED","significators":{"querent":{"planet":a,"radical_house":h},
          "quesited":{"planet":b,"radical_house":7}},"perfection":{"direct":{"direct_perfection_verified":True,"aspect_type":"OPPOSITION"}}}
    return c,{"event_kind":kind,"role_pair":roles,"party_context":ctx,"engine_judgment_status":"NOT_EVALUABLE"}

def no_root(*a,**kw):return None

def evaluate_war(c,r,s=None):
    return conflict(c,r,s or {},{"sect":{"sect":"DAY"}},exact=no_root,station=no_root,ingress=no_root)

def test_war_state_context_not_substituted_for_author_side():
    c,r=fixture("WAR_START")
    v=evaluate_war(c,r,{"existing_conflict_state":"NO_KNOWN_EXISTING_CONFLICT"})
    assert v["party_calculation_verified"]
    assert v["lilly"]["status"]=="H1_H7_AUTHOR_CONTEXT_REQUIRED"
    assert v["frawley"]["status"]=="EXPLICIT_H1_H7_PERSPECTIVE_REQUIRED"
    assert "NEW_COMMENCEMENT_EVIDENCE" in v["unresolved_requirements"]
    assert not v["contact_is_commencement"] and not v["event_judgment_changed"]

def test_war_end_distinct_author_evaluation_and_terminal_gate():
    c,r=fixture("WAR_END")
    v=evaluate_war(c,r,{"existing_conflict_state":"KNOWN_EXISTING_CONFLICT"})
    assert v["party_calculation_verified"]
    assert v["lilly"]["testimonies"][0]["status"]=="HISTORICAL_HARD_CONTACT_TESTIMONY"
    assert v["frawley"]["ephemeris_calls"]==105
    assert v["frawley"]["planets"]==["Mars","Venus"]
    assert "SOURCE_SUPPORTED_TERMINAL_RULE" in v["unresolved_requirements"]
    assert not v["terminal_rule_certified"] and not v["contact_is_termination"]
    assert not v["event_timing_changed"]

def test_lilly_translation_reception_exception_and_hard_legs():
    c=chart()
    # Venus is the more ponderous of Moon and Venus in the declared
    # traditional order. Mercury at 45 degrees is in Venus's domicile.
    c["planets"]["Mercury"]["longitude"]=45.
    t={"status":"TRANSLATION_VERIFIED","translation_verified":True,"dynamic_ephemeris_verified":True,
       "chronology_verified":True,"motion_verified":True,"translator":"Mercury",
       "source_planet":"Moon","target_planet":"Venus",
       "source_orb":{"aspect":"SQUARE"},"target_orb":{"aspect":"OPPOSITION"}}
    r=lilly_hard_translation(c,"Moon","Venus",t,"DAY")
    assert r["status"]=="HISTORICAL_COMPOSITION_EXCEPTION_TESTIMONY"
    assert r["ponderous_planet"]=="Venus" and "domicile" in r["reception_families"]
    c["planets"]["Mercury"]["longitude"]=65.
    assert lilly_hard_translation(c,"Moon","Venus",t,"DAY")["status"]=="HISTORICAL_HARD_TRANSLATION_TESTIMONY"
    t["target_orb"]["aspect"]="TRINE"
    assert lilly_hard_translation(c,"Moon","Venus",t,"DAY")["status"]=="BOTH_HARD_LEGS_NOT_ESTABLISHED"
    t["dynamic_ephemeris_verified"]=False
    assert lilly_hard_translation(c,"Moon","Venus",t,"DAY") is None

def test_mismatched_roles_and_duplicate_entity_do_not_compute():
    c,r=fixture("WAR_END")
    r["party_context"]["significators"]["querent"]["planet"]="Jupiter"
    v=evaluate_war(c,r)
    assert not v["party_calculation_verified"]
    assert "ephemeris_calls" not in v["frawley"]
    r["role_pair"][1]["entity"]=" alpha "
    assert not evaluate_war(c,r)["party_pair"]

@pytest.mark.parametrize("sign,h,natural,active",[
    ("Aries",3,"SHORT","MIDDLE"),("Aries",1,"MIDDLE","SHORT"),
    ("Taurus",1,"LONG","MIDDLE"),("Taurus",3,"MIDDLE","LONG"),
    ("Gemini",1,"MIDDLE","MIDDLE"),("Taurus",2,"MIDDLE","MIDDLE")])
def test_relative_scale_source_examples(sign,h,natural,active):
    assert relative_scale(sign,h,"NATURAL_UNFOLDING")==natural
    assert relative_scale(sign,h,"WILLING_AND_ABLE")==active
    assert relative_scale(sign,h,"UNKNOWN") is None

def timing_args():
    return dict(kind=None,proposition="PROFIT_OR_GAIN",intent="WHEN",
        event={"event_id":"E","selected_perfection_route":"DIRECT_PERFECTION","timing_allowed":True,"timing_eligible":True},
        answer={"status":"TIMING_CERTIFIED","candidate_route_ids":["R"]},system_results={},
        candidates=[{"route_id":"R","source_event_id":"E","timing_event_id":"TIMING:E:DIRECT_PERFECTION",
            "mechanism":"DIRECT","symbolic_timing":{"status":"UNIT_CERTIFIED"},
            "raw_timing_evidence":{"querent":"Mars","quesited":"Venus","applying_planet":"Mars","raw_arc_distance_deg":3.}}])

def test_timing_uses_actual_house_not_role_house_or_ai_scale():
    c=chart();args=timing_args()
    v=timing(c,**args)
    assert v["status"]=="SOURCE_SCALE_REVIEWED"
    f=v["frawley"]
    assert f["applicant"]["house"]==1 and f["applicant"]["sign"]=="Aries"
    assert f["relative_scales"]=={"NATURAL_UNFOLDING":"MIDDLE","WILLING_AND_ABLE":"SHORT"}
    assert f["selected_unit_for_research"] is None
    args["frawley_inputs"]=[{"route_id":"R","applying_planet":"Mars","applying_planet_accepted":True,
         "applying_planet_source":"ASTROLOGER_JUDGMENT","candidate_unit_range":{"accepted":True,
         "source":"ASTROLOGER_JUDGMENT","short_unit":"DAYS","middle_unit":"WEEKS","long_unit":"MONTHS"},
         "volition":{"accepted":True,"source":"ASTROLOGER_JUDGMENT","state":"HAS_POWER_AND_WILL"}}]
    from services.horary.models import FrawleyTimingInputRequest
    args["frawley_inputs"]=[FrawleyTimingInputRequest.model_validate(args["frawley_inputs"][0]).model_dump(mode="json")]
    assert timing(c,**args)["frawley"]["selected_unit_for_research"]=="DAYS"
    args["frawley_inputs"][0]["volition"]["source"]="AI_RECOMMENDATION"
    assert timing(c,**args)["frawley"]["selected_unit_for_research"] is None
    args["frawley_inputs"][0]["volition"]["source"]="ASTROLOGER_JUDGMENT"
    args["frawley_inputs"][0]["candidate_unit_range"]["middle_unit"]="YEARS"
    assert timing(c,**args)["frawley"]["selected_unit_for_research"] is None

def test_timing_fail_closed_by_identity_and_scope():
    args=timing_args();c=chart()
    args["candidates"][0]["source_event_id"]="OTHER"
    assert timing(c,**args)["status"]=="UNIQUE_CANONICAL_CANDIDATE_REQUIRED"
    args["kind"]="WAR_END"
    assert timing(c,**args)["status"]=="SPECIAL_EVENT_TIMING_NOT_EXTENDED"
    args["kind"]=None;args["intent"]="DURATION"
    assert timing(c,**args)["status"]=="INTENT_OUTSIDE_DIRECT_SCALE_SCOPE"
    args["intent"]="NONE"
    assert timing(c,**args) is None

def test_real_control_grounding_and_legacy_authority(result):
    a=result.analysis
    r=a.doctrine_comparison["symbolic_timing_research_v27"]
    assert r["status"]=="SPECIAL_EVENT_TIMING_NOT_EXTENDED"
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    p=enrich_payload(result,build_grounding_payload(result))
    assert "PARAM:TIMING_RESEARCH_V27" in p.fact_ids
    cat=catalogue(p)
    raw=template(cat)["event_references"]
    assert resolve(raw,p)==raw
    assert VERSION in chart_prompt(p,"BASE")
    assert chart_summary(result)["chart_interpretation"]["symbolic_timing_research_v27"]==r
    v=panel(result,raw)
    assert v["ai_selected_count"]==4
    assert not v["event_authority_changed"]
    assert "V27" in next(x["text"] for x in v["sections"] if x["section_id"]=="TIMING")

@pytest.mark.parametrize("kind",["WAR_START","WAR_END"])
def test_real_conflict_engine_path(kind):
    from services.horary.subject_entity_v21 import classify_subject_entity_v21
    from services.horary.models import EventRequest,HoraryAnalysisRequest,RadicalHouseRequest
    from services.horary.adapter import analyze
    q=("Коли почнеться війна між Німеччиною та Росією?" if kind=="WAR_START" else
       "Коли закінчиться війна України з Росією?")
    e=classify_subject_entity_v21(q,questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Germany" if kind=="WAR_START" else "Ukraine")
    a=analyze(HoraryAnalysisRequest(question=q,event=EventRequest(datetime="2026-09-26T12:00:00+02:00",
        timezone="Europe/Berlin",latitude=51.65,longitude=6.62),house=RadicalHouseRequest(mode="RADICAL",radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",subject_entity_v2_1=e,
        timing_requested=True,timing_intent="WHEN")).analysis
    r=a.doctrine_comparison["event_specific_doctrine"]["conflict_doctrine_v26"]
    assert r["event_kind"]==kind
    assert not r["event_judgment_changed"] and not r["event_timing_changed"]
    assert not r["terminal_rule_certified"]
    assert a.doctrine_comparison["symbolic_timing_research_v27"]["status"]=="SPECIAL_EVENT_TIMING_NOT_EXTENDED"
