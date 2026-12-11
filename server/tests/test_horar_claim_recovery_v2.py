from services.horary.chart_explanation import enrich_payload, recover_chart_sections, chart_prompt
from services.horary.explanation import (
    build_grounding_payload, HoraryAIExplanation, ExplanationError,
    validate_provider_response,
)
from services.horary.explanation_claims import (
    validate_final_judgment_claims, validate_authority_claims, SemanticClaimError,
)
from test_horar_explicit_ruler_bridge_v1 import money_result, explanation_response
import pytest


def payload_for_money():
    result=money_result()
    return enrich_payload(result,build_grounding_payload(result))


def test_ukrainian_indeterminate_is_not_not_evaluable():
    payload=payload_for_money()
    assert payload.final_judgment["status"]=="INDETERMINATE"
    response=HoraryAIExplanation(summary="Пояснення карти.",
        judgment_explanation="Впевненість обмежена: остаточне судження невизначене, перфекцію не підтверджено, часові результати відсутні.",
        cited_fact_ids=["JUDGMENT:STATUS"])
    validate_final_judgment_claims(response,payload)
    with pytest.raises(SemanticClaimError):
        validate_final_judgment_claims(response.model_copy(update={
            "judgment_explanation":"Остаточне судження: YES."}),payload)


def test_absent_timing_not_requested_has_real_citation():
    payload=payload_for_money()
    assert payload.timing_answer["status"]=="TIMING_NOT_REQUESTED"
    response=HoraryAIExplanation(summary="Пояснення карти.",
        judgment_explanation="Дані карти.",
        timing_explanation="Сертифікованих результатів за системами Ліллі та Фроулі немає, канонічний часовий результат Horar Engine також недоступний.",
        cited_fact_ids=["PARAM:TIMING_STATUS"])
    validate_authority_claims(response,payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response.model_copy(update={"cited_fact_ids":[]}),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response.model_copy(update={
            "timing_explanation":"Сертифіковані результати за системою Ліллі встановлено."}),payload)


def sample_raw(payload):
    q=payload.querent["planet"]
    names={"JUPITER":"Юпітер","SATURN":"Сатурн","MARS":"Марс","VENUS":"Венера",
           "MERCURY":"Меркурій","SUN":"Сонце","MOON":"Місяць"}
    actual=names[q.upper()]
    wrong=next(x for x in names.values() if x!=actual)
    return {
        "summary":"Опис карти.",
        "judgment_explanation":"Остаточне судження: "+payload.final_judgment["status"]+".",
        "significators_explanation":"Кверент — "+actual+". Кверент — "+wrong+".",
        "moon_explanation":"Місяць є співсигніфікатором.",
        "cited_fact_ids":["JUDGMENT:STATUS","ROLE:QUERENT:PLANET","ROLE:MOON:PLANET","PARAM:ASC","PARAM:TIMING_STATUS"],
    },actual,wrong


def test_recovery_keeps_valid_ai_text_and_removes_wrong_planet():
    payload=payload_for_money()
    raw,actual,wrong=sample_raw(payload)
    with pytest.raises(ExplanationError):
        validate_provider_response(raw,payload)
    recovered=recover_chart_sections(raw,payload)
    assert recovered is not None
    text,rejected,kept=recovered
    assert text.significators_explanation=="Кверент — "+actual+"."
    assert wrong not in text.significators_explanation
    assert "significators_explanation" in rejected
    assert "moon_explanation" in kept
    assert validate_provider_response(text,payload)==text
    assert recover_chart_sections({**raw,"declared_status":"YES"},payload) is None
    assert recover_chart_sections({**raw,"cited_fact_ids":["PARAM:FAKE"]},payload) is None


def test_recovery_api_persists_partial_not_full():
    result=money_result()
    class Provider:
        model="fixture-partial-recovery"
        calls=0
        def generate(self,*,system_prompt,payload):
            self.calls+=1
            return sample_raw(payload)[0]
    provider=Provider()
    response=explanation_response(result,provider)
    assert provider.calls==1
    assert response["validation_status"]=="PARTIALLY_VALIDATED"
    assert response["chart_interpretation"]["mode"]=="AI_VALIDATED_SECTIONS"
    assert "significators_explanation" in response["chart_interpretation"]["rejected_sections"]
    assert response["user_result"]
    assert response["explanation"]["significators_explanation"]


def test_prompt_no_redundant_timing_claims():
    payload=payload_for_money()
    assert "Строк не запитувався." in chart_prompt(payload,"base")
