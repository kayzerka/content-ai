
"""Integration regression: explicit role survives the calculation boundary."""
import pytest
from services.horary.models import ChartCalculationRequest, SubjectPerspective
from services.horary.house_assistant import deterministic_recommendation, apply_explicit_lilly_role
from services.horary.calculation import _explicit_ruler_calculation_bridge
from types import SimpleNamespace

@pytest.mark.parametrize("word",["помре","здохне"])
def test_explicit_ruler_bridge(word):
    question="Коли "+word+" тестовий правитель?"
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="тестовий правитель",
        relationship="OTHER",perspective_resolved=True,reason="BASE_HOUSE_NOT_SELECTED")
    baseline=deterministic_recommendation(question,None,"ASTROLOGER_IS_QUERENT",form,"OTHER_PERSON")
    rec=apply_explicit_lilly_role(baseline,"FOREIGN_RULER")
    assert rec.resulting_radical_house==5
    req=SimpleNamespace(question=question,house=SimpleNamespace(mode="TURNED",reference_house=10,turned_house_number=8))
    metadata={"operator_subject_role":"FOREIGN_RULER","subject_perspective":form.model_dump(mode="json"),
              "subject_mode":"OTHER_PERSON","questioner_perspective":"ASTROLOGER_IS_QUERENT"}
    entity,accepted,questioner=_explicit_ruler_calculation_bridge(req,metadata,rec)
    assert entity["matter"]=="DEATH"
    assert accepted.subject_perspective.accepted
    assert accepted.subject_perspective.subject_base_house==10
    assert questioner=="ASTROLOGER_IS_QUERENT"
    req.house.turned_house_number=7
    from services.horary.house_assistant import HouseAssistantError
    with pytest.raises(HouseAssistantError):
        _explicit_ruler_calculation_bridge(req,metadata,rec)

EVENT = {"datetime":"2026-12-03T09:42:14+01:00","timezone":"Europe/Berlin",
         "latitude":51.6576909,"longitude":6.617087,"location_name":"Wesel"}


def test_complete_ruler_calculation_and_summary():
    from services.horary.calculation import calculate
    from services.horary.house_assistant import attach_dual_doctrine_recommendations
    from services.horary.explanation import deterministic_safe_summary
    question="Коли помре тестовий правитель?"
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="тестовий правитель",
        relationship="OTHER",perspective_resolved=True,reason="BASE_HOUSE_NOT_SELECTED")
    rec=attach_dual_doctrine_recommendations(apply_explicit_lilly_role(
        deterministic_recommendation(question,None,"ASTROLOGER_IS_QUERENT",form,"OTHER_PERSON"),"FOREIGN_RULER"))
    payload=ChartCalculationRequest.model_validate({"question":question,"event":EVENT,
        "house":{"mode":"TURNED","reference_house":10,"turned_house_number":8},
        "house_selection_source":"AI_RECOMMENDED_ACCEPTED","house_recommendation_hash":rec.recommendation_hash,
        "semantic_metadata":{"operator_subject_role":"FOREIGN_RULER","house_assistant":rec.model_dump(mode="json")},
        "subject_mode":"OTHER_PERSON","questioner_perspective":"ASTROLOGER_IS_QUERENT",
        "subject_perspective":form.model_dump(mode="json"),"proposition_type":"EVENT_OCCURRENCE"})
    result=calculate(payload)
    assert result.status=="COMPLETED_ANALYSIS"
    a=result.analysis
    assert a.semantic_metadata.get("semantic_status")=="HOUSE_RECOMMENDATION_READY"
    assert a.semantic_metadata["subject_perspective"]["subject_base_house"]==10
    assert a.perfection_summary.get("reason")!="SEMANTIC_READINESS_UNRESOLVED"
    assert len(a.chart["cusps"])==12
    summary=deterministic_safe_summary(result)
    assert summary["explanation"]["summary"]
    print("RULER CALCULATION:",a.doctrine_status,"reason:",a.perfection_summary.get("reason"))


def money_result():
    from services.horary.calculation import calculate
    payload=ChartCalculationRequest.model_validate({
        "question":"Чи отримаю я прибуток?","event":EVENT,
        "house":{"mode":"RADICAL","radical_house":2},
        "proposition_type":"PROFIT_OR_GAIN","questioner_perspective":"ASTROLOGER_IS_QUERENT"})
    result=calculate(payload)
    assert result.status=="COMPLETED_ANALYSIS"
    assert result.analysis.chart.get("planets")
    return result


def explanation_response(result, provider=None):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routes.horary_api import router
    class ReadOnlyRepository:
        def get(self, hash):
            assert hash==result.analysis_sha256
            return result
        def save_explanation(self, record):
            pass
    app=FastAPI()
    app.include_router(router)
    app.state.horary_worker=object()
    app.state.horary_repository=ReadOnlyRepository()
    app.state.horary_explanation_provider=provider
    with TestClient(app) as client:
        response=client.post("/api/horary/analyses/"+result.analysis_sha256+"/explanation",
                             json={},headers={"X-Horary-Request":"1"})
        assert response.status_code==200,response.text
        return response.json()


def test_calculation_to_explanation_endpoint():
    result=money_result()
    body=explanation_response(result)
    assert body["explanation"]["summary"]
    assert body["explanation"]["judgment_explanation"]
    assert body["user_result"]
    print("MONEY CALCULATION:",result.analysis.doctrine_status,
          "reason:",result.analysis.perfection_summary.get("reason"),
          "explanation:",body.get("validation_status"))


def test_graph_spouse_default_form_shadow():
    from services.horary.calculation import _reconcile_graph_relative
    from services.horary.house_assistant import _result, validate_recommendation
    question="Чи отримає мій чоловік підвищення на роботі?"
    rec=validate_recommendation(_result("DERIVED","SUCCESS_OF_ACTION","чоловік","career",
        ["HORAR_SEMANTIC_QUESTION_GRAPH_V3"],"Кар’єра чоловіка.",base=7,turned=10,timing_question=question))
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",querent_role="ASTROLOGER",
        subject_base_house=1,source="QUESTIONER_PERSPECTIVE",accepted=True,reason="Default querent")
    metadata={"house_assistant":rec.model_dump(mode="json"),"subject_perspective":form.model_dump(mode="json"),
              "questioner_perspective":"ASTROLOGER_IS_QUERENT","subject_mode":"SELF"}
    req=SimpleNamespace(question=question,house_selection_source="AI_RECOMMENDED_ACCEPTED",
         house_recommendation_hash=rec.recommendation_hash,house=SimpleNamespace(mode="TURNED",reference_house=7,turned_house_number=10))
    _reconcile_graph_relative(req,metadata)
    assert metadata["subject_perspective"]["subject_base_house"]==7
    assert metadata["subject_mode"]=="OTHER_PERSON"


if __name__=="__main__":
    from services.horary.explanation import configured_explanation_provider
    provider=configured_explanation_provider()
    if provider is None:
        print("LIVE EXPLANATION: provider not configured")
    else:
        body=explanation_response(money_result(),provider)
        print("LIVE EXPLANATION:",body.get("validation_status"),"fallback:",body.get("fallback_reason"))
        print("EXPLANATION SUMMARY:",body["explanation"]["summary"])

