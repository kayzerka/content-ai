"""No local inference and no paid calls in these contract tests."""
import pytest
from scripts.horar_local_expert_v4 import retrieve,validate,schema_for,has_case

def card(sid,profile,question,body,case=False):
    return {"source_id":sid,"profile":profile,"question":question,"source_body":body,
            "case_only":case,"provenance":{"refs":["test"]}}

def test_source_profile_and_case_boundaries():
    p="MARINA_TSAKHLO"
    cards=[
        card("T:1",p,"Що таке падіння та вигнання?",{"answer":"гідність падіння вигнання"}),
        card("T:2",p,"Що таке напрямок рецепції?",{"answer":"рецепція обитель екзальтація"}),
        card("T:3",p,"Рецепція обитель",{"answer":"рецепція обитель","actual_outcome":"x"}),
        card("P:1","COURSE_PRACTICE_MODERN_RULERS","Рецепція обитель",{"answer":"рецепція обитель"}),
        card("T:4",p,"Рецепція обитель",{"answer":"рецепція обитель"},True)]
    result=retrieve(cards,p,"Чи варто починати заняття?")
    assert {r["source_id"] for r in result}=={"T:1","T:2"}
    assert all(r["profile"]==p and r["approved"] is False for r in result)
    assert has_case({"x":[{"final_judgment":"x"}]})

FACTS=[{"id":"ADVISORY:CONTACT","kind":"QUALIFYING"},{"id":"ADVISORY:RECEPTION_1","kind":"SUPPORTING"}]
SOURCES=[{"source_id":"T:1"},{"source_id":"T:2"}]

def response():
    return {"status":"INTERPRETED","arguments":[
        {"interpretation":"Умовне трактування першого фактору.","fact_ids":["ADVISORY:CONTACT"],"source_ids":["T:1"]},
        {"interpretation":"Умовне трактування другого фактору.","fact_ids":["ADVISORY:RECEPTION_1"],"source_ids":["T:2"]}],
        "synthesis":"Тестовий синтез.","limitations":["Потрібна експертна перевірка."]}

def test_structure_not_semantic_approval():
    r=validate(response(),FACTS,SOURCES)
    assert r=={"contract_valid":True,"substantive_candidate":True,"semantic_validated":False}
    assert schema_for(FACTS,SOURCES)["additionalProperties"] is False

@pytest.mark.parametrize("key,value",[("fact_ids",["invented"]),("source_ids",["P:wrong"]),("source_ids",[])])
def test_bad_references(key,value):
    r=response();r["arguments"][0][key]=value
    with pytest.raises(ValueError):validate(r,FACTS,SOURCES)

def test_insufficiency_is_not_a_substantive_pass():
    r=response();r.update(status="INSUFFICIENT",arguments=[])
    assert validate(r,FACTS,SOURCES)["substantive_candidate"] is False
