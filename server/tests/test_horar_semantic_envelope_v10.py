
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routes import horary_api
from services.horary.house_assistant import (
    deterministic_recommendation, recommendation_hash, classify_timing_intent
)

@pytest.mark.parametrize("question,expected",[
    ("Коли я отримаю підвищення на роботі?","WHEN"),
    ("Чи отримаю я підвищення на роботі?","NONE"),
    ("Чи отримаю я підвищення до кінця року?","BY_DEADLINE"),
])
def test_graph_early_return_preserves_timing(monkeypatch,question,expected):
    rec=deterministic_recommendation("Чи отримаю я підвищення на роботі?",None,"ASTROLOGER_IS_QUERENT")
    rec=rec.model_copy(update={"timing_intent":"NONE","timing_requested":False,
                               "questioner_perspective":"UNRESOLVED","event_semantics":"UNKNOWN"})
    async def resolve(payload,request,**kwargs):
        return rec
    monkeypatch.setattr(horary_api,"_resolve_house_recommendation",resolve)
    app=FastAPI()
    app.include_router(horary_api.router)
    app.state.horary_worker=object()
    app.state.horary_repository=object()
    with TestClient(app) as client:
        response=client.post("/api/horary/house-assistant",json={
            "question":question,"questioner_perspective":"ASTROLOGER_IS_QUERENT"})
    assert response.status_code==200,response.text
    data=response.json()
    assert data["timing_intent"]==expected
    assert data["timing_requested"]==(expected!="NONE")
    assert data["questioner_perspective"]=="ASTROLOGER_IS_QUERENT"
    assert data["house_source"]==rec.house_source
    assert data["resulting_radical_house"]==rec.resulting_radical_house
    model=horary_api.QuestionTargetRecommendation.model_validate(data)
    assert model.recommendation_hash==recommendation_hash(model.model_copy(update={"recommendation_hash":None}))

def test_unresolved_house_not_promoted(monkeypatch):
    rec=deterministic_recommendation("Коли Наталія почне заробляти онлайн?",None,"ASTROLOGER_IS_QUERENT",None,"OTHER_PERSON")
    rec=rec.model_copy(update={"timing_intent":"NONE","timing_requested":False})
    async def resolve(payload,request,**kwargs):
        return rec
    monkeypatch.setattr(horary_api,"_resolve_house_recommendation",resolve)
    app=FastAPI()
    app.include_router(horary_api.router)
    app.state.horary_worker=object()
    app.state.horary_repository=object()
    with TestClient(app) as client:
        response=client.post("/api/horary/house-assistant",json={
            "question":"Коли Наталія почне заробляти онлайн?",
            "subject_mode":"OTHER_PERSON","questioner_perspective":"ASTROLOGER_IS_QUERENT"})
    assert response.status_code==200,response.text
    data=response.json()
    assert data["timing_intent"]=="WHEN"
    assert data["house_source"]==rec.house_source
    assert data["resulting_radical_house"]==rec.resulting_radical_house
