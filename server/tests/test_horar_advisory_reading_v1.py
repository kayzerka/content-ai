"""Scoped advisory tests with independent synthetic fixture; no paid calls."""
import pytest
from services.horary.advisory_reading_v1 import reading,scoped_payload,validate_plan,render_plan,CONTEXT_ID,GRAPH_ID
from services.horary.explanation import GroundedHoraryExplanationPayload,GroundedFact

def fixture():
    row={"context_id":"OPERATOR_ADVISORY","authority":"DIAGNOSTIC_ONLY",
         "event_interpretation_allowed":False,"calculation_status":"MATHEMATICAL_EVALUATED",
         "subject_house":5,"event_house":7,"subject_planet":"Saturn","event_planet":"Mars",
         "aspect_geometry":{"planet_1_longitude":7.953,"planet_2_longitude":153.741},
         "aspect_motion":{"planet_1":"Saturn","planet_2":"Mars","state":"SEPARATING","aspect_name":"TRINE",
                          "mathematical_applying":False,"speed_1_deg_per_day":-0.009,"speed_2_deg_per_day":0.34},
         "reception":{"sect":"NIGHT","mutual_in_evaluated_families":False,"directions":[
             {"receiver":"Saturn","received":"Mars","by_family":{"domicile":False,"face":False}},
             {"receiver":"Mars","received":"Saturn","by_family":{"domicile":True,"face":True}}]},
         "direct_status":"NO_PRIMARY_PERFECTION","translations":[{"planet":"Moon","status":"INVALID_DYNAMIC_TRANSLATION_SEQUENCE"}],
         "collections":[{"planet":"Mercury","status":"COLLECTION_NOT_VERIFIED"}]}
    facts=(GroundedFact(fact_id=CONTEXT_ID,category="CHART_PARAMETER",value={"authority":"diagnostic","value":row},source="context"),
           GroundedFact(fact_id=GRAPH_ID,category="SEMANTIC_CONTEXT",value={"question_intent":"ADVISABILITY","ambiguity":[]},source="semantic"),
           GroundedFact(fact_id="ROLE:QUERENT:PLANET",category="ROLE",value="Venus",source="significators.querent.planet"))
    return GroundedHoraryExplanationPayload(analysis_sha256="b"*64,question="Should the child take lessons?",
        timing_intent="NONE",house_resolution={"source":"TURNED","reference_house":5,"radical_house":7},
        querent={"planet":"Venus"},final_judgment={},perfection_of_matter={},decisive_evidence=facts)

def test_primary_context_and_condition_direction():
    p=fixture()
    report=reading(p)
    assert (report["subject_planet"],report["matter_planet"])==("Saturn","Mars")
    assert report["ai_generated"] is False
    factors={f["id"]:f for f in report["factors"]}
    assert "fall" in factors["ADVISORY:SUBJECT_CONDITION"]["values"]["flags"]
    assert factors["ADVISORY:SUBJECT_CONDITION"]["values"]["retrograde"]
    assert factors["ADVISORY:RECEPTION_1"]["values"]["receiver"]=="Mars"
    assert factors["ADVISORY:CONTACT"]["values"]["state"]=="SEPARATING"
    scoped=scoped_payload(p,report)
    assert scoped.querent is None
    assert "ROLE:QUERENT:PLANET" not in scoped.fact_ids
    assert "ROLE:QUERENT:PLANET" in p.fact_ids
    response,bindings=render_plan(report,["ADVISORY:CONTACT","ADVISORY:RECEPTION_1"])
    assert set(response.cited_fact_ids)<=scoped.fact_ids
    assert set(response.cited_fact_ids)=={x for v in bindings.values() for x in v}
    assert "Венера" not in response.model_dump_json()
    assert len(response.supporting_factors)==1

@pytest.mark.parametrize("changes",[
    {"final_judgment":{"status":"YES"}},{"perfection_of_matter":{"status":"CERTIFIED"}},
    {"certified_mechanisms":("DIRECT",)},{"timing_intent":"WHEN"},
    {"house_resolution":{"source":"TURNED","reference_house":5,"radical_house":9}},
])
def test_advisory_does_not_replace_other_authority(changes):
    assert reading(fixture().model_copy(update=changes)) is None

def test_plan_only_selects_existing_factors():
    p=fixture();report=reading(p)
    good={"analysis_sha256":p.analysis_sha256,"focus_ids":["ADVISORY:CONTACT","ADVISORY:RECEPTION_1"]}
    assert validate_plan(good,p,report)==good["focus_ids"]
    for raw in ({**good,"summary":"prediction"},{**good,"analysis_sha256":"a"*64},
                {**good,"focus_ids":["ADVISORY:CONTACT","ROLE:QUERENT:PLANET"]},
                {**good,"focus_ids":["ADVISORY:CONTACT","ADVISORY:CONTACT"]}):
        with pytest.raises(ValueError):validate_plan(raw,p,report)
