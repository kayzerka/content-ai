
import pytest
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph,GRAPH_SYSTEM_PROMPT
from services.horary.house_assistant import HouseAssistantRequest,QuestionTargetRecommendation,recommendation_hash
from test_house_assistant import api

Q="Коли я отримаю гроші?"
P="ASTROLOGER_IS_QUERENT"
NOTE="Джерело та сума грошей не вказані"

def graph(question=Q,**changes):
    return SemanticQuestionGraph.model_validate({
        "normalized_question":question,"subject_scope":"SELF","subject_label":"я",
        "subject_relationship":None,"matter_code":"MONEY",
        "matter_description":"Отримання грошей запитувачем",
        "event_kind":"RECEIVE","event_description":"Отримання грошей",
        "entities":[{"entity_id":"q","label":"я","kind":"PERSON","role":"subject"}],
        "ambiguity":[NOTE],**changes})

def req(question=Q,**changes):
    return HouseAssistantRequest.model_validate({"question":question,"subject_mode":"SELF",
        "questioner_perspective":P,**changes})

@pytest.mark.parametrize("event",["RECEIVE","OCCUR"])
def test_logged_ambiguity_is_optional_for_generic_receipt(event):
    g=graph(event_kind=event)
    r=resolve_semantic_graph(g,req())
    assert r.proposition_type=="PROFIT_OR_GAIN"
    assert r.house_source=="RADICAL" and r.radical_house==r.resulting_radical_house==2
    assert r.timing_intent=="WHEN" and r.timing_requested
    assert r.semantic_status=="HOUSE_RECOMMENDATION_READY"
    assert "GENERIC_MONEY_OPTIONAL_DETAILS_V291" in r.reason_codes
    assert g.ambiguity==[NOTE] # immutable provider evidence, not silently mutated
    assert r.recommendation_hash==recommendation_hash(r.model_copy(update={"recommendation_hash":None}))

@pytest.mark.parametrize("question",[
    "Коли я отримаю гроші від боржника?",
    "Коли я отримаю гроші від роботодавця?",
    "Коли я отримаю гроші у спадщину?",
    "Коли я поверну гроші?",
    "Коли я переказую гроші?",
    "Коли моя дружина отримає гроші?",
    "Коли отримаю гроші або позику?",
])
def test_specific_or_other_owner_does_not_clear_ambiguity(question):
    r=resolve_semantic_graph(graph(question),req(question))
    assert r.house_source=="AMBIGUOUS" and r.resulting_radical_house is None

@pytest.mark.parametrize("changes",[
    {"ambiguity":[NOTE,"Не визначено отримувача грошей"]},
    {"ambiguity":["Неясно, чи це борг"]},
    {"event_kind":"TRANSFER"},
    {"event_kind":"UNKNOWN"},
    {"matter_code":"NO_CERTIFIED_RULE"},
    {"subject_scope":"UNRESOLVED"},
    {"entities":[{"entity_id":"other","label":"Петро","kind":"PERSON","role":"recipient"}]},
])
def test_genuine_semantic_uncertainty_remains_blocked(changes):
    r=resolve_semantic_graph(graph(**changes),req())
    assert r.house_source=="AMBIGUOUS" and r.resulting_radical_house is None

def test_other_subject_mode_does_not_clear_note():
    r=resolve_semantic_graph(graph(),req(subject_mode="OTHER_PERSON"))
    assert r.resulting_radical_house is None

def test_graph_prompt_explains_optional_details():
    assert "unspecified payer/source and amount" in GRAPH_SYSTEM_PROMPT

def test_live_route_contract_with_one_mock_graph_call(api,monkeypatch):
    client,app=api
    calls=[]
    class Provider:
        def classify_graph(self,question):
            calls.append(question)
            return graph(question)
    monkeypatch.setenv("HORARY_GRAPH_V3_ENABLED","1")
    monkeypatch.setattr(app.state,"horary_semantic_provider_v2",Provider())
    response=client.post("/api/horary/house-assistant",json={
        "question":Q,"subject_mode":"SELF","questioner_perspective":P},
        headers={"X-Horary-Request":"1"})
    assert response.status_code==200,response.text
    r=QuestionTargetRecommendation.model_validate(response.json())
    assert calls==[Q]
    assert r.proposition_type=="PROFIT_OR_GAIN" and r.radical_house==2
    assert r.timing_intent=="WHEN" and not r.clarification_required
    assert r.lilly_house_recommendation["apply_allowed"] is True
    assert r.recommendation_hash==recommendation_hash(r.model_copy(update={"recommendation_hash":None}))
