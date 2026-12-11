"""Provider-independent ontology and transport contracts (no live model calls)."""
import json
import pytest
from services.horary import expert_knowledge_v1 as k
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import SubjectPerspective
from services.horary.house_semantics_v2 import DeepSeekSemanticProvider,SemanticProviderError
from horary_engine.houses import resolve_turned_house

def graph(topic, *, nested=False, legacy_code="NO_CERTIFIED_RULE", **changes):
    entities=[{"entity_id":"s","label":"Child","kind":"PERSON","role":"SUBJECT"},
              {"entity_id":"m","label":"Matter","kind":"EVENT","role":"MATTER"}]
    owner="s"
    relations=[]
    path=[]
    if nested:
        entities.append({"entity_id":"f","label":"Friend","kind":"PERSON","role":"RELATED_OWNER"})
        relations.append({"source_id":"s","target_id":"f","relation":"HAS_FRIEND"})
        path.append({"topic":"FRIEND","owner_id":"s","target_id":"f"})
        owner="f"
    relations.append({"source_id":owner,"target_id":"m","relation":"HAS_MATTER"})
    path.append({"topic":topic,"owner_id":owner,"target_id":"m"})
    raw=dict(normalized_question="Question",subject_scope="RELATED_PERSON",subject_label="Child",
        subject_relationship="CHILD",matter_code=legacy_code,matter_description="Matter",
        event_kind="BEGIN",event_description="Matter",question_intent="ADVISABILITY",
        timing_intent="NONE",entities=entities,relations=relations,knowledge_path=path)
    raw.update(changes)
    return SemanticQuestionGraph.model_validate(raw)

def request():
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="Child",relationship="CHILD",
        subject_base_house=5,accepted=True,explicit=True,perspective_resolved=True,reason="Operator")
    return HouseAssistantRequest(question="Question",subject_mode="OTHER_PERSON",
        questioner_perspective="ASTROLOGER_IS_QUERENT",subject_perspective=form)

def test_registry_and_no_house_numbers_in_prompt_topics():
    assert k.validate_registry()
    assert len(k.RULES)==24
    assert {r.relative_house for r in k.RULES}==set(range(1,13))
    assert "ELEMENTARY_INSTRUCTION" in k.topic_prompt()
    assert "H3" not in k.topic_prompt()

@pytest.mark.parametrize("rule",k.RULES,ids=lambda r:r.code)
def test_all_topics_all_bases(rule):
    g=graph(rule.code)
    for base in range(1,13):
        result=k.resolve_topic_path(g,base)
        assert result["composition"]["resulting_radical_house"]==resolve_turned_house(base,rule.relative_house).radical_house
        assert result["rule_ids"]==[rule.rule_id]
        assert result["authority"]=="ADVISORY_NOT_CERTIFIED"

@pytest.mark.parametrize("legacy_code",["SHORT_TRAVEL_OR_MESSAGE","LONG_TRAVEL_OR_FOREIGN_LEARNING","NO_CERTIFIED_RULE"])
def test_typed_lesson_overrides_conflicting_legacy_category(legacy_code):
    g=graph("ELEMENTARY_INSTRUCTION",legacy_code=legacy_code)
    rec=resolve_semantic_graph(g,request())
    p=rec.alternatives[-1]
    assert (p["base_house"],p["turned_house"],p["resulting_radical_house"])==(5,3,7)
    assert p["proposal_origin"]=="EXPERT_KNOWLEDGE_V1"
    assert p["knowledge_resolution"]["resolved_matter_code"]=="SHORT_TRAVEL_OR_MESSAGE"
    assert rec.resulting_radical_house is None

def test_nested_path_and_explicit_empty_path():
    g=graph("ELEMENTARY_INSTRUCTION",nested=True)
    p=resolve_semantic_graph(g,request()).alternatives[-1]
    assert p["composition"]["steps"]==[11,3]
    assert p["resulting_radical_house"]==5
    assert not resolve_semantic_graph(g.model_copy(update={"knowledge_path":[]}),request()).alternatives

@pytest.mark.parametrize("topic",["HIGHER_EDUCATION","FOREIGN_STUDY"])
def test_advanced_learning_not_elementary(topic):
    p=resolve_semantic_graph(graph(topic),request()).alternatives[-1]
    assert p["turned_house"]==9 and p["resulting_radical_house"]==1

def test_repeated_subject_and_missing_edge_rejected():
    g=graph("ELEMENTARY_INSTRUCTION")
    step=g.knowledge_path[0]
    with pytest.raises(ValueError):
        k.resolve_topic_path(g.model_copy(update={"knowledge_path":[step.model_copy(update={"target_id":"s"})]}),5)
    assert not resolve_semantic_graph(g.model_copy(update={"relations":[]}),request()).alternatives
    assert not resolve_semantic_graph(g,request().model_copy(update={"subject_perspective":None})).alternatives

def test_numeric_and_typed_fields_are_incompatible():
    with pytest.raises(ValueError):
        graph("ELEMENTARY_INSTRUCTION",advisory_matter_house=9)

def test_new_provider_transport_and_no_numeric_fallback(monkeypatch):
    monkeypatch.setenv("HORAR_EXPERT_KNOWLEDGE_V1","1")
    raw=graph("ELEMENTARY_INSTRUCTION").model_dump(mode="json")
    calls=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):return {"choices":[{"message":{"content":json.dumps(raw)}}]}
    def post(*args,**kw):
        calls.append(kw["json"]["messages"][0]["content"])
        return Response()
    monkeypatch.setattr("services.horary.house_semantics_v2.requests.post",post)
    provider=DeepSeekSemanticProvider("test","test","https://example.invalid")
    result=provider.classify_graph("Question")
    assert result.knowledge_path[0].topic=="ELEMENTARY_INSTRUCTION"
    assert len(calls)==1
    assert "knowledge_path" in calls[0]
    raw["advisory_matter_house"]=9
    with pytest.raises(SemanticProviderError):
        provider.classify_graph("Question")
    assert len(calls)==3


@pytest.mark.parametrize("code,topic,house,kind",[
    ("CAREER","CAREER_OFFICE",10,"ACQUIRE"),
    ("PROPERTY","HOME_LAND",4,"ACQUIRE"),
    ("MONEY","OWN_RESOURCES",2,"RECEIVE"),
])
def test_catalogue_recovers_omitted_direct_path(code,topic,house,kind):
    g=graph(topic,legacy_code=code,knowledge_path=[],event_kind=kind)
    p=resolve_semantic_graph(g,request()).alternatives[-1]
    result=p["knowledge_resolution"]
    assert result["resolution_mode"]=="CATALOGUE_DIRECT_FALLBACK"
    assert result["topics"]==[topic]
    assert p["turned_house"]==house
    assert g.knowledge_path==[]
    assert p["status"]=="ADVISORY_NOT_CERTIFIED"

def test_observed_self_promotion_empty_path():
    g=graph("CAREER_OFFICE",legacy_code="CAREER",knowledge_path=[],event_kind="ACQUIRE",
        subject_scope="SELF",subject_relationship=None,subject_label="SELF",
        entities=[{"entity_id":"s","label":"SELF","kind":"PERSON","role":"SUBJECT"},
                  {"entity_id":"m","label":"Promotion","kind":"EVENT","role":"MATTER"}])
    req=HouseAssistantRequest(question="Should I accept the promotion?",subject_mode="SELF")
    p=resolve_semantic_graph(g,req).alternatives[-1]
    assert p["resulting_radical_house"]==10
    assert p["knowledge_resolution"]["provider_path_empty"] is True

@pytest.mark.parametrize("code,kind",[
    ("MONEY","TRANSFER"),("MONEY","ACQUIRE"),("CAREER","UNKNOWN"),
    ("RELATIONSHIP","STATE"),("SHORT_TRAVEL_OR_MESSAGE","BEGIN"),
    ("LONG_TRAVEL_OR_FOREIGN_LEARNING","BEGIN"),("NO_CERTIFIED_RULE","STATE"),
])
def test_no_catalogue_recovery_for_non_unique_or_unresolved_topic(code,kind):
    g=graph("CAREER_OFFICE",legacy_code=code,knowledge_path=[],event_kind=kind)
    assert not resolve_semantic_graph(g,request()).alternatives

def test_empty_path_does_not_invent_nested_owner_or_comparison():
    g=graph("CAREER_OFFICE",legacy_code="CAREER",nested=True,knowledge_path=[])
    assert not resolve_semantic_graph(g,request()).alternatives
    g=graph("CAREER_OFFICE",legacy_code="CAREER",knowledge_path=[],question_intent="COMPARISON")
    assert not resolve_semantic_graph(g,request()).alternatives
    g=graph("CAREER_OFFICE",legacy_code="CAREER",knowledge_path=[],relations=[])
    assert not resolve_semantic_graph(g,request()).alternatives

def test_prompt_distinguishes_decision_and_effect():
    prompt=k.semantic_prompt()
    assert "Lohnt sich" in prompt
    assert "promotion decision needs CAREER_OFFICE" in prompt
