
from services.horary.source_research_v23 import (
    alternative_review,conflict_review,independent_contexts,frawley_relative_scale,rules_for)
from services.horary.chart_explanation import enrich_payload,chart_summary
from services.horary.explanation import build_grounding_payload
from services.horary.event_interpretation_v22 import PREFIX,catalogue
from test_horar_context_evidence_v14 import result

def test_independent_replay_and_no_authority_change(result):
    a=result.analysis
    c=a.doctrine_comparison
    r=c["event_specific_doctrine"]["source_research_v23"]
    assert r["independence"]["status"]=="MATCH",r["independence"]
    assert len(r["independence"]["rows"])==4
    assert r["independence"]["independent_author_perfection_algorithms"] is False
    assert r["judgment_changed"] is False and r["timing_changed"] is False
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    p=enrich_payload(result,build_grounding_payload(result))
    for f in p.qualifying_evidence:
        if f.fact_id.startswith(PREFIX):assert f.value["value"]["source_research_v23"]==r
    v=chart_summary(result)["chart_interpretation"]["event_interpretation_v22"]
    assert any("Повторна перевірка" in x["text"] for x in v["sections"])

def test_ownership_mutation_detected(result):
    from services.horary.serialization import serialize_structure
    a=result.analysis
    original=a.doctrine_comparison["context_evidence"]
    c=serialize_structure(original)
    before=original["contexts"][0]["subject_planet"]
    c["contexts"][0]["subject_planet"]="Saturn" if before!="Saturn" else "Moon"
    assert original["contexts"][0]["subject_planet"]==before
    assert independent_contexts(a.chart,c)["status"]=="REVIEW_REQUIRED"
    assert independent_contexts(a.chart,original)["status"]=="MATCH"

def test_alternative_requires_unique_verified_barrier():
    rows=[{"context_id":"FRAWLEY","subject_planet":"Jupiter","event_planet":"Moon"},
          {"context_id":"FRAWLEY_H8","subject_planet":"Jupiter","event_planet":"Saturn"}]
    c={"context_id":"FRAWLEY","alternative_significator_review_required":True,
       "status":"NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON"}
    assert alternative_review(rows,[c])[0]["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED"
    c.update(status="BARRIER_BEFORE_OR_AT_CONTACT",barriers=[{"planet":"Moon","kind":"STATION"}])
    v=alternative_review(rows,[c])[0]
    assert v["retained_planet"]=="Jupiter"
    assert v["candidate_contexts"][0]["pair"]==["Jupiter","Saturn"]
    assert v["selected_candidate"] is None
    assert v["historical_candidates"][0]["pair"]==["Jupiter","Saturn"]
    seen=[]
    def evaluate(a,b):
        seen.append((a,b));return {"status":"CONTACT_FOUND_WITHOUT_DETECTED_BARRIER","contacts":[{"astronomical_elapsed_days":2}],"barriers":[]}
    trial=alternative_review(rows,[c],contact_evaluator=evaluate)[0]
    assert seen==[("Jupiter","Saturn")]
    assert trial["historical_candidates"][0]["contact_research"]=={"status":"CONTACT_FOUND_WITHOUT_DETECTED_BARRIER","verified_contact_count":1,"barrier_kinds":[]}
    c["barriers"].append({"planet":"Jupiter","kind":"STATION"})
    assert alternative_review(rows,[c])[0]["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED"

def test_conflict_identity():
    start=conflict_review("WAR_START",{}, {})
    end=conflict_review("WAR_END",{}, {})
    assert "NEW_ARMED_COMMENCEMENT" in start["required_identity"]
    assert "EXPLICIT_TERMINATION_KIND" in end["required_identity"]
    assert start["contact_is_event"] is False and end["contact_is_event"] is False
    assert not start["party_binding_complete"]
    assert all(x["source"].startswith("https://") for x in rules_for("WAR_END"))

def test_historical_relative_scales():
    assert frawley_relative_scale("Aries",3,"NATURAL_UNFOLDING")=="SHORT"
    assert frawley_relative_scale("Taurus",1,"NATURAL_UNFOLDING")=="LONG"
    assert frawley_relative_scale("Taurus",3,"NATURAL_UNFOLDING")=="MEDIUM"
    assert frawley_relative_scale("Aries",1,"WILLING_AND_ABLE")=="SHORT"
    assert frawley_relative_scale("Aries",1,"UNKNOWN") is None
