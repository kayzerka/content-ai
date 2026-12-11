from services.horary.explanation import HoraryAIExplanation, build_grounding_payload
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.chart_explanation import enrich_payload, normalize_chart_citations
from test_horar_explicit_ruler_bridge_v1 import money_result
from services.horary.calculation import calculate
from services.horary.models import ChartCalculationRequest
import pytest

def make_career():
    return calculate(ChartCalculationRequest.model_validate({
        "question":"Чи отримаю я підвищення на роботі?",
        "event":{"datetime":"2026-12-03T09:42:14+01:00","timezone":"Europe/Berlin",
                 "latitude":51.6576909,"longitude":6.617087,"location_name":"Wesel"},
        "house":{"mode":"RADICAL","radical_house":10},"proposition_type":"SUCCESS_OF_ACTION",
        "questioner_perspective":"ASTROLOGER_IS_QUERENT"}))

def check(payload, sentence, ids):
    response=HoraryAIExplanation(summary="Опис карти.",judgment_explanation=sentence,cited_fact_ids=ids)
    validate_authority_claims(response,payload)

@pytest.fixture(scope="module")
def career():
    c=make_career()
    return enrich_payload(c,build_grounding_payload(c))

@pytest.fixture(scope="module")
def money():
    c=money_result()
    return enrich_payload(c,build_grounding_payload(c))

def test_logged_career_separate_pom_and_direct(career):
    assert career.perfection_of_matter["status"]=="CERTIFIED"
    assert career.perfection_of_matter["direct"]["status"]!="CERTIFIED"
    check(career,"Статус детермінований, перфекцію підтверджено, механізм — TRANSLATION, перешкоджальних факторів не зафіксовано.",
          ["POM:STATUS"])
    check(career,"Прямий механізм перфекції не підтверджено (NO_PRIMARY_PERFECTION).",
          ["POM:CERTIFIED_MECHANISMS","DIRECT:DIRECT_PERFECTION_VERIFIED"])
    with pytest.raises(SemanticClaimError):
        check(career,"Перфекцію не підтверджено.",["POM:STATUS"])
    with pytest.raises(SemanticClaimError):
        check(career,"Прямий механізм підтверджено.",["POM:CERTIFIED_MECHANISMS"])
    with pytest.raises(SemanticClaimError):
        check(career,"Прямий механізм не підтверджено.",[])

def test_career_certified_translation_with_unrelated_negation(career):
    check(career,"Ці фактори не скасовують сертифікованої перфекції через переведення світла.",
          ["POM:STATUS","POM:CERTIFIED_MECHANISMS"])
    with pytest.raises(SemanticClaimError):
        check(career,"Переведення світла не підтверджено.",["POM:CERTIFIED_MECHANISMS"])

def test_money_collection_family_citations(money):
    assert money.perfection_of_matter["status"]!="CERTIFIED"
    check(money,"Статус перфекції матерії — NOT_EVALUABLE; прямий механізм не має підтвердженої перфекції, а колекції не верифіковані.",
          ["POM:STATUS","POM:CERTIFIED_MECHANISMS","DIRECT:DIRECT_PERFECTION_VERIFIED"])
    with pytest.raises(SemanticClaimError):
        check(money,"Колекції підтверджені.",["POM:CERTIFIED_MECHANISMS"])
    with pytest.raises(SemanticClaimError):
        check(money,"Колекції не підтверджені.",["POM:STATUS"])

def test_house_panel_citation_maps_only_same_value(money):
    raw={"cited_fact_ids":["PARAM:HOUSE:RADICAL_HOUSE"]}
    fixed=normalize_chart_citations(raw,money)
    assert "HOUSE:RADICAL_HOUSE" in fixed["cited_fact_ids"]
    assert "PARAM:HOUSE:RADICAL_HOUSE" in fixed["cited_fact_ids"]
    modified=money.model_copy(update={"decisive_evidence":tuple(
        f.model_copy(update={"value":{**f.value,"value":"H12"}}) if f.fact_id=="PARAM:HOUSE:RADICAL_HOUSE" else f
        for f in money.decisive_evidence)})
    assert "HOUSE:RADICAL_HOUSE" not in normalize_chart_citations(raw,modified)["cited_fact_ids"]


def test_unknown_only_citations_stop_after_one_provider_call():
    from test_horar_explicit_ruler_bridge_v1 import explanation_response
    class Provider:
        model="fixture-unknown-citations"
        calls=0
        def generate(self, *, system_prompt, payload):
            self.calls+=1
            return {"summary":"Статус пояснено.",
                    "judgment_explanation":"Пояснення відтворює збережений статус.",
                    "cited_fact_ids":["UNKNOWN_FACT"]}
    provider=Provider()
    response=explanation_response(money_result(),provider)
    assert provider.calls==1
    assert response["validation_status"]=="SAFE_FALLBACK"
    assert response["chart_interpretation"]["mode"]=="DETERMINISTIC_FACTS"
    assert response["chart_interpretation"]["items"]
    assert "UNKNOWN_FACT" not in response["explanation"]["cited_fact_ids"]
    assert response["user_result"]
