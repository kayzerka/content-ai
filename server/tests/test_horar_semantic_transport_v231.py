
import pytest
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest,apply_explicit_lilly_role
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from test_house_assistant import api

P="ASTROLOGER_IS_QUERENT"
LIFE="Коли помре тестовий правитель?"
START="Коли почнеться нова війна між вигаданими державами Альфа та Бета?"
END="Коли закінчиться війна між державою Альфа та державою Бета?"

def life_request(**updates):
    raw={"question":LIFE,"subject_mode":"OTHER_PERSON","questioner_perspective":P,
         "known_subject_role":"FOREIGN_RULER","subject_perspective":{
         "questioner_perspective":P,"querent_role":"ASTROLOGER",
         "subject_name":"тестовий правитель","relationship":"OTHER",
         "perspective_resolved":True,"reason":"BASE_HOUSE_NOT_SELECTED"}}
    return HouseAssistantRequest.model_validate({**raw,**updates})

def life_graph(**updates):
    return SemanticQuestionGraph.model_validate({
        "normalized_question":LIFE,"subject_scope":"UNRELATED_PERSON",
        "subject_label":"тестовий правитель","subject_relationship":"OTHER",
        "matter_code":"DEATH","matter_description":"Timing of the death of a named ruler figure",
        "event_kind":"OCCUR","event_description":"death of identified subject",
        "entities":[],"ambiguity":["identity of 'тестовий правитель' is unspecified"],**updates})

def test_exact_logged_graph_with_explicit_operator_role():
    req=life_request()
    rec=apply_explicit_lilly_role(resolve_semantic_graph(life_graph(),req),req.known_subject_role)
    assert rec.proposition_type=="EVENT_OCCURRENCE"
    assert (rec.base_house,rec.turned_house,rec.resulting_radical_house)==(10,8,5)
    assert rec.timing_intent=="WHEN"
    assert "GRAPH_EXPLICIT_IDENTITY_MATCH_V231" in rec.reason_codes
    assert not rec.clarification_required

@pytest.mark.parametrize("changes",[
    {"subject_label":"інша людина"},
    {"matter_code":"CAREER"},
    {"event_kind":"UNKNOWN"},
    {"entities":[{"entity_id":"other","label":"інша людина","kind":"PERSON","role":"subject"}]},
])
def test_no_house_from_mismatched_graph(changes):
    req=life_request()
    rec=apply_explicit_lilly_role(resolve_semantic_graph(life_graph(**changes),req),req.known_subject_role)
    assert rec.resulting_radical_house is None

def test_missing_operator_role_stays_unresolved():
    req=life_request(known_subject_role=None)
    rec=apply_explicit_lilly_role(resolve_semantic_graph(life_graph(),req),req.known_subject_role)
    assert rec.resulting_radical_house is None

def test_generic_war_end_needs_explicit_side():
    entity=classify_subject_entity_v21(END,questioner_role=P)
    assert entity.proposition_type=="WAR_END"
    assert entity.primary_subject.name=="державою Альфа"
    assert entity.counterparty.name=="державою Бета"
    assert entity.primary_subject.role==entity.counterparty.role=="CONFLICT_SIDE"
    rec=recommendation_from_subject_entity_v21(entity)
    assert rec.semantic_status=="PERSPECTIVE_REQUIRED"
    assert not rec.role_bindings

@pytest.mark.parametrize("selected,home",[
    ("first","державою Альфа"),("second","державою Бета")])
def test_generic_war_end_explicit_side(selected,home):
    entity=classify_subject_entity_v21(END,questioner_role=P,armed_contact_home_side=selected)
    assert entity.primary_subject.role=="HOME_SIDE" and entity.primary_subject.name==home
    assert entity.counterparty.role=="OPPOSING_SIDE"
    rec=recommendation_from_subject_entity_v21(entity)
    assert rec.proposition_type=="WAR_END"
    assert rec.semantic_status=="HOUSE_BINDING_READY"
    assert {(x["role"],x["radical_house"]) for x in rec.evidence_role_bindings}=={("CONFLICT_SIDE",1),("OPPOSING_SIDE",7)}
    assert rec.timing_status=="PUBLIC_EVENT_TIMING_NOT_CERTIFIED"

def test_generic_war_end_three_sides_not_reduced():
    entity=classify_subject_entity_v21(
        "Коли закінчиться війна між Альфа та Бета та Гамма?",
        questioner_role=P,armed_contact_home_side="first")
    assert entity.proposition_type=="WAR_END"
    assert entity.semantic_status.value=="SEMANTICALLY_UNCLEAR"

@pytest.mark.parametrize("question,prop,home",[(START,"WAR_START",None),(END,"WAR_END","first")])
def test_real_graph_http_transport(api,monkeypatch,question,prop,home):
    client,app=api
    graph=SemanticQuestionGraph.model_validate({
        "normalized_question":question,"subject_scope":"PUBLIC_EVENT",
        "subject_label":"conflict","subject_relationship":None,
        "matter_code":"NO_CERTIFIED_RULE","matter_description":"armed conflict",
        "event_kind":"BEGIN" if prop=="WAR_START" else "END","event_description":"conflict event",
    })
    class Provider:
        def classify_graph(self,question):return graph
    monkeypatch.setenv("HORARY_GRAPH_V3_ENABLED","1")
    monkeypatch.setattr(app.state,"horary_semantic_provider_v2",Provider())
    res=client.post("/api/horary/house-assistant",json={
        "question":question,"subject_mode":"OTHER","questioner_perspective":P,
        "armed_contact_home_side":home},headers={"X-Horary-Request":"1"})
    assert res.status_code==200,res.text
    r=res.json()
    assert r["proposition_type"]==prop
    assert r["semantic_status"]=="HOUSE_BINDING_READY"
    assert r["semantic_result"]["proposition_type"]==prop
    assert r["semantic_result"]["timing_intent"]=="WHEN"
    assert r["recommendation_hash"]
    assert not r["clarification_required"]
    # No provider-side fabricated or duplicated house values in the semantic result.
    from services.horary.house_assistant import QuestionTargetRecommendation,recommendation_hash
    model=QuestionTargetRecommendation.model_validate(r)
    assert recommendation_hash(model.model_copy(update={"recommendation_hash":None}))==model.recommendation_hash
