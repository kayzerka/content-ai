import json,os,copy
from pathlib import Path
from dataclasses import asdict
import pytest
from horary_engine.chart import Chart,PlanetPosition,PLANETS
from services.horary.universal_bridge_v73 import build,select_roles

def fixture(intent="STATE"):
    c=Chart(2461381.5,{p:PlanetPosition(p, float(i*41+5),0.,1.,1.) for i,p in enumerate(PLANETS)},
          tuple(float(x) for x in range(0,360,30)),0.,270.,51.65,6.6)
    return {"chart":asdict(c),"house_resolution":{"radical_house":2,"source":"RADICAL"},
            "subject_mode":"SELF","questioner_perspective":"CLIENT_IS_QUERENT",
            "significators":{"querent":{"radical_house":1},"quesited":{"radical_house":2}},
            "semantic_metadata":{"house_assistant":{"semantic_graph":{"graph":{
                "schema_version":"HORAR_SEMANTIC_QUESTION_GRAPH_V3","question_intent":intent,"matter_code":"MONEY"}}}}}
@pytest.mark.parametrize("intent,status",[
    ("STATE","SYMBOLIC_CONDITION_ASSESSED"),("QUALITY","SYMBOLIC_CONDITION_ASSESSED"),
    ("ADVISABILITY","SYMBOLIC_TRADEOFFS_ASSESSED"),("BENEFIT_HARM","SYMBOLIC_TRADEOFFS_ASSESSED"),
    ("COMPARISON","TWO_OPTION_BINDINGS_REQUIRED"),("OTHER","SYMBOLIC_CONTEXT_ASSESSED_INTENT_UNRESOLVED"),
    ("EVENT","ROLE_BINDING_NOT_ADMITTED")])
def test_intent_dispatch_and_no_mutation(intent,status):
    a=fixture(intent);old=copy.deepcopy(a)
    r=build(a)
    assert a==old and r["status"]==status
    assert len(r["sections"])==3 and not r["canonical_judgment_changed"]
    assert r["role_binding"]=="VERIFIED_ARCHIVED_ROLES"

def test_derived_owner_not_relabelled_as_querent():
    a=fixture()
    a["house_resolution"]={"radical_house":8,"source":"TURNED","reference_house":7,"turned_house_number":2}
    a["subject_mode"]="OTHER_PERSON"
    a["subject_perspective"]={"accepted":True,"subject_base_house":7}
    assert select_roles(a)[:3]==(7,8,"VERIFIED_ARCHIVED_ROLES")
    r=build(a)
    assert r["subject_house"]==7 and r["matter_house"]==8
    a["house_resolution"]["radical_house"]=9
    assert build(a)["status"]=="ASSESSMENT_UNAVAILABLE"

def test_explicit_comparison_no_winner():
    r=build(fixture("COMPARISON"),(2,7))
    assert r["status"]=="SYMBOLIC_COMPARISON_ASSESSED"
    assert all(x["comparison"]["winner"] is None for x in r["models"].values())

def test_v71_archive_real_condition():
    path=os.getenv("HORAR_V73_ARCHIVE")
    if not path:pytest.skip("Set HORAR_V73_ARCHIVE")
    a=json.loads(Path(path).read_text())["analysis"]
    old=copy.deepcopy(a);r=build(a)
    assert a==old and r["status"]!="ASSESSMENT_UNAVAILABLE",r
    assert r["subject_planet"]=="Sun" and r["matter_planet"]=="Mercury"
    for m in r["models"].values():
        assert "detriment" in m["roles"]["matter"]["negative_families"]
        assert m["roles"]["matter"]["occupied_house"]==4
    assert not r["event_prediction_certified"]
    if r["role_binding"]=="VERIFIED_ARCHIVED_ROLES":
        for model in r["models"].values():
            rt=model["route_testimony"]
            assert all("AUTHOR_ROLES_NOT_CONFIRMED" not in row.get("blockers",[]) for row in rt["primary"])
    print("V73 ARCHIVE",json.dumps(r["sections"],ensure_ascii=False))
