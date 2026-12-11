"""V4.4 regression: typed topic bindings, not chart judgment."""
import pytest
from services.horary.semantic_graph_v3 import SemanticQuestionGraph, resolve_semantic_graph
from services.horary.house_topic_catalog_v44 import TOPICS, MEDICAL_BOUNDARY
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import SubjectPerspective

P="ASTROLOGER_IS_QUERENT"

def graph(code,question,scope="SELF",label="querent",rel=None,**extra):
    return SemanticQuestionGraph(normalized_question=question,subject_scope=scope,
        subject_label=label,subject_relationship=rel,matter_code=code,
        matter_description=code,event_kind="STATE",event_description=code,
        **extra)

def accepted(base,rel,name="Subject"):
    return SubjectPerspective(questioner_perspective=P,querent_role="ASTROLOGER",
        subject_name=name,relationship=rel,subject_base_house=base,accepted=True,
        explicit=True,perspective_resolved=True,reason="Explicit operator choice")

def request_other(base,rel,question="Що стосується стану цієї особи?"):
    return HouseAssistantRequest(question=question,subject_mode="OTHER_PERSON",
        questioner_perspective=P,subject_perspective=accepted(base,rel))

@pytest.mark.parametrize("code",list(TOPICS))
def test_every_typed_topic_without_provider_house(code):
    q="Символічна тема питання."
    rec=resolve_semantic_graph(graph(code,q),HouseAssistantRequest(question=q))
    assert rec.house_source=="UNSUPPORTED" and rec.resulting_radical_house is None
    assert rec.judgment_status=="JUDGMENT_NOT_CERTIFIED"
    assert rec.timing_status=="TIMING_NOT_CERTIFIED"
    assert not rec.clarification_required
    p=rec.alternatives[-1]
    assert p["topic_code"]==code
    assert p["resulting_radical_house"]==TOPICS[code].house
    assert p["requires_owner_approval"] and p["status"]=="ADVISORY_NOT_CERTIFIED"
    assert p["historical_source"]==TOPICS[code].source

def test_all_twelve_houses_covered():
    assert {t.house for t in TOPICS.values()}==set(range(1,13))

@pytest.mark.parametrize("base,rel",[(5,"CHILD"),(7,"SPOUSE"),(4,"FATHER"),
    (10,"MOTHER"),(3,"SIBLING"),(11,"FRIEND")])
@pytest.mark.parametrize("code",[c for c,t in TOPICS.items() if t.medical])
def test_medical_turned_houses(base,rel,code):
    req=request_other(base,rel)
    g=graph(code,req.question,"RELATED_PERSON","Subject",rel)
    rec=resolve_semantic_graph(g,req)
    p=rec.alternatives[-1]
    assert p["base_house"]==base and p["turned_house"]==TOPICS[code].house
    assert p["resulting_radical_house"]==(base+TOPICS[code].house-2)%12+1
    assert MEDICAL_BOUNDARY in rec.explanation
    assert rec.resulting_radical_house is None

def test_catalogue_overrides_wrong_single_numeric_hint():
    q="Стан здоров'я моєї дитини?"
    req=request_other(5,"CHILD",q)
    g=graph("HEALTH_STATE",q,"RELATED_PERSON","Subject","CHILD",advisory_matter_house=6)
    p=resolve_semantic_graph(g,req).alternatives[-1]
    assert p["turned_house"]==1 and p["resulting_radical_house"]==5

def test_nested_conflict_not_flattened():
    q="Здоров'я друга дитини?"
    req=request_other(5,"CHILD",q)
    g=graph("HEALTH_STATE",q,"RELATED_PERSON","Subject","CHILD",advisory_house_path=[11,6])
    rec=resolve_semantic_graph(g,req)
    assert not rec.alternatives
    assert "V44_NESTED_TOPIC_CONFLICT" in rec.reason_codes

def test_nested_correct_path_uses_engine_arithmetic():
    q="Здоров'я друга дитини?"
    req=request_other(5,"CHILD",q)
    g=graph("HEALTH_STATE",q,"RELATED_PERSON","Subject","CHILD",advisory_house_path=[11,1])
    p=resolve_semantic_graph(g,req).alternatives[-1]
    assert p["composition"]["steps"]==[11,1] and p["resulting_radical_house"]==3

def test_no_guess_for_unconfirmed_patient():
    q="Який стан здоров'я Олексія?"
    g=graph("HEALTH_STATE",q,"UNRELATED_PERSON","Олексій","OTHER")
    rec=resolve_semantic_graph(g,HouseAssistantRequest(question=q,subject_mode="OTHER_PERSON"))
    assert not rec.alternatives and rec.resulting_radical_house is None

def test_no_override_of_explicit_other_person_identity():
    q="Який стан здоров'я іншої людини?"
    req=request_other(5,"CHILD",q)
    g=graph("HEALTH_STATE",q,"RELATED_PERSON","Wrong person","CHILD")
    rec=resolve_semantic_graph(g,req)
    assert not rec.alternatives

def test_comparison_does_not_collapse_to_single_treatment():
    q="Який із двох методів лікування кращий?"
    g=graph("MEDICAL_TREATMENT",q,question_intent="COMPARISON")
    rec=resolve_semantic_graph(g,HouseAssistantRequest(question=q))
    assert not rec.alternatives and rec.resulting_radical_house is None

def test_ambiguous_matter_not_forced():
    q="Що з ним буде?"
    g=graph("HEALTH_STATE",q,ambiguity=["unknown subject or matter"])
    rec=resolve_semantic_graph(g,HouseAssistantRequest(question=q))
    assert not rec.alternatives


# Real route transport with a local stub, not a paid-provider test.
from test_house_assistant import api

def test_api_health_graph_uses_existing_open_house_transport(api,monkeypatch):
    client,app=api
    q="Який загальний стан мого здоров'я?"
    class Provider:
        def classify_graph(self,question):
            assert question==q
            return graph("HEALTH_STATE",q)
    monkeypatch.setenv("HORARY_GRAPH_V3_ENABLED","1")
    monkeypatch.setattr(app.state,"horary_semantic_provider_v2",Provider())
    res=client.post("/api/horary/house-assistant",json={
        "question":q,"subject_mode":"SELF","questioner_perspective":P},
        headers={"X-Horary-Request":"1"})
    assert res.status_code==200,res.text
    data=res.json()
    assert data["semantic_graph"]["graph"]["matter_code"]=="HEALTH_STATE"
    assert data["alternatives"][-1]["resulting_radical_house"]==1
    assert data["alternatives"][-1]["requires_owner_approval"]
    assert data["resulting_radical_house"] is None
    assert data["judgment_status"]=="JUDGMENT_NOT_CERTIFIED"
    assert data["timing_status"]=="TIMING_NOT_CERTIFIED"
    assert not data["clarification_required"]
    assert data["recommendation_hash"]
    assert not data["lilly_house_recommendation"]["apply_allowed"]

def test_catalogue_schema_contains_all_topics():
    from typing import get_args
    from services.horary.semantic_graph_v3 import MatterCode
    assert set(TOPICS)<=set(get_args(MatterCode))


@pytest.mark.parametrize("code,house",[("OWNED_MOVABLE",2),("HOME_LAND",4),("SMALL_ANIMAL",6),("LARGE_ANIMAL",12)])
def test_direct_nonperson_matter(code,house):
    q="Питання про явно вибраний предмет."
    g=graph(code,q,"NON_PERSON","Object")
    req=HouseAssistantRequest(question=q,subject_mode="OTHER")
    rec=resolve_semantic_graph(g,req)
    assert rec.alternatives[-1]["resulting_radical_house"]==house
    assert rec.resulting_radical_house is None

def test_named_patient_identity_guard_preserved():
    q="Який стан здоров'я Alex?"
    form=accepted(7,"OTHER",name="Other")
    req=HouseAssistantRequest(question=q,subject_mode="OTHER_PERSON",
        questioner_perspective=P,subject_perspective=form)
    rec=resolve_semantic_graph(graph("HEALTH_STATE",q,"UNRELATED_PERSON","Other","OTHER"),req)
    assert not rec.alternatives and rec.resulting_radical_house is None
