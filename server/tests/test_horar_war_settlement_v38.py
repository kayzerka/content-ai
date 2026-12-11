
import copy
import pytest
from services.horary.war_settlement_v38 import (
    evaluate,composition_analogy,war_outcome_pattern,mediated,diplomacy,SOURCES,VERSION)
from services.horary.context_evidence import pair_reception
from test_horar_integrated_doctrine_v29 import fixture,evaluate_war

def setup():
    chart,r=fixture("WAR_END")
    r["conflict_doctrine_v26"]=evaluate_war(chart,r,{"existing_conflict_state":"KNOWN_EXISTING_CONFLICT"})
    return chart,{"event_specific_doctrine":r,"context_evidence":{"sect":{"sect":"DAY"}}}

def test_positive_war_pattern_not_terminal():
    c,r=setup()
    # Construct a transparent narrow source pattern. Jupiter in Pisces on
    # the home side, exact sextile H2, but not a selected adverse-house ruler.
    # Choose cusps H6 Leo, H8 Scorpio, H12 Aquarius (opposite pairs).
    c["cusps"]=[0.,30.,60.,90.,120.,145.,180.,210.,240.,270.,300.,325.]
    c["planets"]["Mars"]["longitude"]=5.
    c["planets"]["Venus"]["longitude"]=15.
    c["planets"]["Jupiter"]["longitude"]=330.
    c["planets"]["Sun"]["longitude"]=100.
    # H8 is Scorpio, H6 Leo, H12 Aquarius: none ruled by Jupiter.
    w=war_outcome_pattern(c,"Mars","Venus","DAY")
    assert w["status"]=="CONSERVATIVE_SOURCE_PATTERN_MATCHED",w
    assert w["historical_alternatives"]==["VICTORY","ATTEMPTED_RECONCILIATION"]
    assert not w["actual_outcome_identified"] and not w["absence_disproves_rule"]
    c["planets"]["Jupiter"]["longitude"]=330.1
    assert war_outcome_pattern(c,"Mars","Venus","DAY")["status"]!="CONSERVATIVE_SOURCE_PATTERN_MATCHED"

@pytest.mark.parametrize("aspect,n,complete,expected",[
    ("TRINE",2,True,"EASY_COMPOSITION_ANALOGY"),
    ("SQUARE",2,True,"COMPOSITION_AFTER_DISPUTE_ANALOGY"),
    ("SEXTILE",1,True,"THIRD_PARTY_INTERCESSION_ANALOGY"),
    ("TRINE",0,True,"COMPOSITION_AFTER_DISPUTE_ANALOGY"),
    ("OPPOSITION",0,True,"NO_POSITIVE_COMPOSITION_RULE_MATCHED"),
    ("SEXTILE",0,False,"RECEPTION_COMPLETENESS_REQUIRED")])
def test_composition_source_scope(aspect,n,complete,expected):
    rec={"status":"COMPLETE" if complete else "PARTIAL","mutual_in_evaluated_families":n==2,
        "directions":[{"reception_types":["domicile"] if i<n else []} for i in range(2)]}
    direct={"direct_perfection_verified":True,"aspect_type":aspect}
    v=composition_analogy(direct,rec)
    assert v["status"]==expected and not v["war_termination_inferred"]
    assert composition_analogy({**direct,"direct_perfection_verified":False},rec)["status"]=="DIRECT_COMPOSITION_CONDITION_NOT_ESTABLISHED"

def test_mediation_requires_exact_pair_and_all_gates():
    c,r=setup()
    a,b="Mars","Venus"
    p="Saturn" # H11 ruler in fixture
    t={"status":"TRANSLATION_VERIFIED","translator":p,"source_planet":a,"target_planet":b,
       "translation_verified":True,"dynamic_ephemeris_verified":True,"chronology_verified":True,"motion_verified":True}
    k={"status":"COLLECTION_VERIFIED","collector":"Jupiter","querent_planet":a,"quesited_planet":b,
       "collection_verified":True,"dynamic_contacts_verified":True,"motion_gate_passed":True,
       "refranation_clear":True,"reception_gate_passed":True,"strength_gate_passed":True}
    perf={"translations":[t],"collections":[k]}
    d=diplomacy(c,a,b,perf,{},"DAY")
    assert len(d["verified_party_mediation"])==2 and d["verified_party_mediation"][0]["h11_ruler_match"]
    assert not d["explicit_embassy_identity_established"] and not d["alliance_renewal_established"]
    assert not mediated({"translations":[{**t,"source_planet":"Moon"}],"collections":[{**k,"reception_gate_passed":False}]},a,b)

def test_bonatti_distinct_historical_reception_and_durability():
    from services.horary.war_settlement_v38 import bonatti_review
    c,r=setup()
    d={"aspect_type":"TRINE","direct_perfection_verified":True}
    rec={"status":"COMPLETE","directions":[{"receiver":"Mars","received":"Venus","reception_types":["term","face"]},
        {"receiver":"Venus","received":"Mars","reception_types":[]}]}
    v=bonatti_review(c,"Mars","Venus",d,rec,True)
    assert v["status"]=="BEFORE_CLASH_PATTERN_OUTSIDE_ONGOING_WAR" and len(v["perfect_receptions"])==1
    d["aspect_type"]="SQUARE"
    v=bonatti_review(c,"Mars","Venus",d,rec,True)
    assert v["status"]=="AFTER_CONTENTION_RECONCILIATION_PATTERN_CONDITIONAL"
    assert v["durability_testimony"]=="HISTORICAL_FIRM_PEACE_TESTIMONY_CONDITIONAL"
    c["planets"]["Venus"]["speed_longitude"]=-1.
    v=bonatti_review(c,"Mars","Venus",d,rec,True)
    assert v["durability_testimony"]=="HISTORICAL_UNSTABLE_PEACE_TESTIMONY_CONDITIONAL"
    assert not v["author_role_scope_verified"] and not v["actual_peace_confirmed"] and not v["real_person_intent_inferred"]
    d["direct_perfection_verified"]=False
    assert bonatti_review(c,"Mars","Venus",d,rec,True)["status"]=="PEACE_PATTERN_NOT_ESTABLISHED"

def test_actual_scoped_report_and_no_terminal_promotion():
    c,r=setup()
    before=copy.deepcopy(r)
    v=evaluate(c,r)
    assert r==before and v["status"]=="SOURCE_SCOPED_SUBEVENTS_EVALUATED"
    assert len(v["subevents"])==6 and v["terminal_assessment"]=="INDETERMINATE"
    assert v["bonatti"]["author_role_scope_verified"] is False
    assert not v["terminal_event_rule_certified"] and not v["event_timing_changed"]
    assert not v["h4_context"]["automatically_selected_as_terminal_significator"]
    assert v["frawley"]["current_reception"]["directions"][0]["actor"]=="Mars"
    r["event_specific_doctrine"]["party_context"]["significators"]["querent"]["planet"]="Moon"
    assert evaluate(c,r)["status"]=="DISTINCT_H1_H7_PARTY_CALCULATION_REQUIRED"
    assert evaluate(c,{}) is None

def test_frawley_contact_epoch_reception_and_separation():
    c,r=setup()
    r["frawley_chronology_v30"]={"status":"BOUNDED_CHRONOLOGY_EVALUATED","epoch_positions_verified":True,
        "contact_motion_v35":[{"pair":["Mars","Venus"],"aspect":"TRINE","astronomical_offset_days":-1.,
            "exact_longitudes_deg":{"Mars":20.,"Venus":140.}},
            {"pair":["Mars","Venus"],"aspect":"OPPOSITION","astronomical_offset_days":2.,
            "exact_longitudes_deg":{"Mars":40.,"Venus":220.}}]}
    f=evaluate(c,r)["frawley"]
    assert f["future_contact_aspect"]=="OPPOSITION"
    assert f["reception_at_future_contact"]["directions"][0]["actor_sign"]=="Taurus"
    assert f["future_reception_triplicity_unassessed"]
    assert not f["historical_contact_is_terminal_event"]

def test_real_adapter_and_four_grounded_sections():
    from services.horary.subject_entity_v21 import classify_subject_entity_v21
    from services.horary.models import EventRequest,HoraryAnalysisRequest,RadicalHouseRequest
    from services.horary.adapter import analyze
    from services.horary.chart_explanation import enrich_payload,chart_summary,parameter_only_payload
    from services.horary.event_interpretation_v22 import catalogue,template,panel
    # Existing proven regression question; only technical source-scope
    # assertions. No factual or temporal prediction is made.
    q="Коли закінчиться війна України з Росією?"
    e=classify_subject_entity_v21(q,questioner_role="CLIENT_IS_QUERENT",armed_contact_home_side="Ukraine")
    completed=analyze(HoraryAnalysisRequest(question=q,event=EventRequest(datetime="2026-09-26T12:00:00+02:00",
        timezone="Europe/Berlin",latitude=51.65,longitude=6.62),house=RadicalHouseRequest(mode="RADICAL",radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",subject_entity_v2_1=e,timing_requested=True,timing_intent="WHEN"))
    a=completed.analysis
    v=a.doctrine_comparison["event_specific_doctrine"]["war_settlement_v38"]
    assert v["status"]=="SOURCE_SCOPED_SUBEVENTS_EVALUATED",v
    assert not a.event_contract["timing_eligible"] and a.final_judgment is None
    p=enrich_payload(completed,parameter_only_payload(completed))
    cat=catalogue(p)
    assert set(cat)=={"LILLY","FRAWLEY","COMPARISON","TIMING"}
    refs=template(cat)["event_references"]
    x=panel(completed,refs)
    assert x["ai_selected_count"]==4 and all("V38." in row["text"] for row in x["sections"])
    assert "PARAM:WAR_SETTLEMENT_V38" in p.fact_ids
    assert chart_summary(completed)["chart_interpretation"]["war_settlement_v38"]==v
