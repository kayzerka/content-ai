"""Narrow recovery regressions: no actual provider calls."""
import pytest
from services.horary.semantic_graph_v3 import SemanticQuestionGraph, resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import SubjectPerspective
from services.horary.explanation import ExplanationError, DeepSeekExplanationProvider
from services.horary import expert_interpretation as e

def _graph(q, **updates):
    values=dict(normalized_question=q,subject_scope="SELF",subject_label="querent",
        subject_relationship=None,matter_code="CAREER",matter_description="career",
        event_kind="STATE",event_description="evaluate decision",question_intent="ADVISABILITY")
    values.update(updates)
    return SemanticQuestionGraph(**values)

def test_known_topic_missing_optional_proposal():
    q="Чи варто змінити роботу?"
    rec=resolve_semantic_graph(_graph(q),HouseAssistantRequest(question=q))
    assert rec.house_source=="UNSUPPORTED" and rec.resulting_radical_house is None
    proposal=rec.alternatives[-1]
    assert proposal["resulting_radical_house"]==10
    assert proposal["proposal_origin"]=="KNOWN_TOPIC_CATALOGUE"
    assert proposal["requires_owner_approval"] is True

def test_missing_proposal_child_known_subject():
    q="Чи корисні моїй дитині додаткові уроки?"
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="Child",relationship="CHILD",
        subject_base_house=5,accepted=True,explicit=True,perspective_resolved=True,reason="Operator")
    req=HouseAssistantRequest(question=q,subject_mode="OTHER_PERSON",
        questioner_perspective="ASTROLOGER_IS_QUERENT",subject_perspective=form)
    graph=_graph(q,subject_scope="RELATED_PERSON",subject_label="Child",subject_relationship="CHILD",
        matter_code="SHORT_TRAVEL_OR_MESSAGE")
    p=resolve_semantic_graph(graph,req).alternatives[-1]
    assert (p["base_house"],p["turned_house"],p["resulting_radical_house"])==(5,3,7)

@pytest.mark.parametrize("changes",[
    {"question_intent":"COMPARISON"},
    {"matter_code":"RELATIONSHIP"},
    {"matter_code":"NO_CERTIFIED_RULE"},
    {"ambiguity":["Missing matter"]},
    {"event_kind":"UNKNOWN"},
])
def test_no_catalogue_guess_for_complex_or_unclear(changes):
    q="Чи варто це робити?"
    rec=resolve_semantic_graph(_graph(q,**changes),HouseAssistantRequest(question=q))
    assert not rec.alternatives

def test_unconfirmed_subject_not_inferred():
    q="Чи корисні Алексію уроки?"
    graph=_graph(q,subject_scope="RELATED_PERSON",subject_label="Alex",
        subject_relationship="CHILD",matter_code="SHORT_TRAVEL_OR_MESSAGE")
    rec=resolve_semantic_graph(graph,HouseAssistantRequest(question=q,subject_mode="OTHER_PERSON"))
    assert not rec.alternatives

def test_repair_uses_same_payload_and_never_waives_validator(monkeypatch):
    monkeypatch.setenv("HORAR_EXPERT_REPAIR","1")
    provider=DeepSeekExplanationProvider("test","test","https://example.invalid")
    calls=[]
    def generate(**kw):
        calls.append(kw)
        return {"attempt":len(calls)}
    def validate(raw,payload):
        if raw["attempt"]==1:raise ExplanationError("TEST_REJECT","Invalid citation")
        return "validated",{"summary":["FACT"]}
    monkeypatch.setattr(provider,"generate",generate)
    monkeypatch.setattr(e,"validate_expert",validate)
    payload=object()
    raw,result,evidence,count=e._generate_checked(provider,payload)
    assert count==1 and result=="validated" and len(calls)==2
    assert calls[0]["payload"] is calls[1]["payload"] is payload
    assert "Invalid citation" in calls[1]["system_prompt"]

def test_repeat_rejection_and_insufficiency(monkeypatch):
    monkeypatch.setenv("HORAR_EXPERT_REPAIR","1")
    provider=DeepSeekExplanationProvider("test","test","https://example.invalid")
    calls=[]
    def generate(**kw):
        calls.append(kw)
        return {"bad":True}
    def reject(*args):
        raise ExplanationError("TEST_REJECT","Invalid")
    monkeypatch.setattr(provider,"generate",generate)
    monkeypatch.setattr(e,"validate_expert",reject)
    with pytest.raises(ExplanationError):e._generate_checked(provider,object())
    assert len(calls)==2
    monkeypatch.setattr(provider,"generate",lambda **kw:{"insufficient_evidence":True})
    assert e._generate_checked(provider,object())[1:]==(None,None,0)


def _duplicate_base_graph():
    q="Чи варто дитині брати додаткові уроки німецькою?"
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="Child",relationship="CHILD",
        subject_base_house=5,accepted=True,explicit=True,perspective_resolved=True,reason="Operator")
    req=HouseAssistantRequest(question=q,subject_mode="OTHER_PERSON",
        questioner_perspective="ASTROLOGER_IS_QUERENT",subject_perspective=form)
    graph=_graph(q,subject_scope="RELATED_PERSON",subject_label="Child",subject_relationship="CHILD",
        matter_code="SHORT_TRAVEL_OR_MESSAGE",event_kind="BEGIN",advisory_house_path=[5,3],
        entities=[{"entity_id":"child","label":"Child","kind":"PERSON","role":"SUBJECT"},
                  {"entity_id":"lesson","label":"Lessons","kind":"EVENT","role":"MATTER"}],
        relations=[{"source_id":"child","target_id":"lesson","relation":"WOULD_TAKE"}])
    return graph,req

def test_observed_duplicate_subject_base_is_corrected():
    graph,req=_duplicate_base_graph()
    p=resolve_semantic_graph(graph,req).alternatives[-1]
    assert (p["base_house"],p["turned_house"],p["resulting_radical_house"])==(5,3,7)
    assert p["original_advisory_house_path"]==[5,3]
    assert p["proposal_origin"]=="DUPLICATE_SUBJECT_BASE_REMOVED"
    assert graph.advisory_house_path==[5,3]

def test_distinct_nested_owner_not_flattened():
    graph,req=_duplicate_base_graph()
    graph=graph.model_copy(update={"advisory_house_path":[11,3]})
    p=resolve_semantic_graph(graph,req).alternatives[-1]
    assert p["composition"]["steps"]==[11,3]
    assert p["resulting_radical_house"]==5

def test_expert_pom_absence_not_false_contradiction():
    from services.horary.explanation import GroundedHoraryExplanationPayload, GroundedFact, HoraryAIExplanation
    from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
    ids=["INTERPRETATION:CANONICAL_POM_ABSENT","INTERPRETATION:JUDGMENT_ABSENT"]
    payload=GroundedHoraryExplanationPayload(analysis_sha256="b"*64,question="test",
        final_judgment={},perfection_of_matter={},house_resolution={},
        decisive_evidence=tuple(GroundedFact(fact_id=k,category="LIMITATION",value=True,source="test") for k in ids))
    response=HoraryAIExplanation(summary="не містять остаточного судження чи підтвердженого механізму перфекції.",
        judgment_explanation=" ",cited_fact_ids=ids)
    validate_authority_claims(response,payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response.model_copy(update={"cited_fact_ids":[]}),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response.model_copy(update={"summary":"Підтверджено перфекцію."}),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response,payload.model_copy(update={"perfection_of_matter":{"status":"CERTIFIED"}}))


@pytest.mark.parametrize("q",[
    "Чи варто дитині брати додаткові уроки німецькою?",
    "Стоит ли ребёнку брать дополнительные уроки немецкого?",
    "Should my child take extra lessons in German?",
    "Soll mein Kind Nachhilfe in Deutsch nehmen?",
])
def test_direct_child_tutoring_corrects_h9_without_changing_raw_graph(q):
    graph, req = _duplicate_base_graph()
    req = req.model_copy(update={"question":q})
    graph = graph.model_copy(update={"normalized_question":q,"matter_code":"LONG_TRAVEL_OR_FOREIGN_LEARNING",
        "advisory_house_path":None,"advisory_matter_house":9,
        "relations":[graph.relations[0].model_copy(update={"relation":"CONSIDERS_TAKING"})]})
    p = resolve_semantic_graph(graph,req).alternatives[-1]
    assert (p["base_house"],p["turned_house"],p["resulting_radical_house"])==(5,3,7)
    assert p["proposal_origin"]=="DIRECT_CHILD_TUTORING_TOPIC_H3"
    assert p["provider_matter_code"]=="LONG_TRAVEL_OR_FOREIGN_LEARNING"
    assert graph.advisory_matter_house==9

@pytest.mark.parametrize("q",[
    "Чи варто дитині брати додаткові уроки за кордоном?",
    "Should my child take extra lessons at university?",
    "Soll mein Kind Nachhilfe im Ausland nehmen?",
    "Чи варто другу дитини брати додаткові уроки?",
    "Чи варто братові дитини брати додаткові уроки?",
    "Стоит ли брату ребёнка брать дополнительные уроки?",
    "Стоит ли одному из братьев ребёнка брать дополнительные уроки?",
])
def test_tutoring_correction_does_not_override_other_owners_or_advanced_context(q):
    graph,req=_duplicate_base_graph()
    req=req.model_copy(update={"question":q})
    graph=graph.model_copy(update={"normalized_question":q,"matter_code":"LONG_TRAVEL_OR_FOREIGN_LEARNING",
        "advisory_house_path":None,"advisory_matter_house":9})
    p=resolve_semantic_graph(graph,req).alternatives[-1]
    assert p["proposal_origin"]!="DIRECT_CHILD_TUTORING_TOPIC_H3"

def test_combined_absence_and_server_owned_limits():
    from services.horary.explanation import GroundedHoraryExplanationPayload, GroundedFact, HoraryAIExplanation
    from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
    ids=["INTERPRETATION:CANONICAL_POM_ABSENT","INTERPRETATION:JUDGMENT_ABSENT"]
    payload=GroundedHoraryExplanationPayload(analysis_sha256="b"*64,question="test",
        final_judgment={},perfection_of_matter={},house_resolution={},
        decisive_evidence=tuple(GroundedFact(fact_id=k,category="LIMITATION",value=True,source="test") for k in ids))
    response=HoraryAIExplanation(summary="У збережених даних карта має діагностичний характер: канонічного судження та перфекції не встановлено",
        judgment_explanation=" ",cited_fact_ids=ids)
    validate_authority_claims(response,payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response.model_copy(update={"cited_fact_ids":ids[:1]}),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response,payload.model_copy(update={"perfection_of_matter":{"status":"CERTIFIED"}}))
    response2,bindings=e._attach_canonical_limits(response,{},payload)
    assert response2.limitations==["Канонічне судження відсутнє.","Канонічну перфекцію не встановлено."]
    assert bindings=={"limitations.0":[ids[1]],"limitations.1":[ids[0]]}
    assert e._attach_canonical_limits(response2,bindings,payload)==(response2,bindings)
