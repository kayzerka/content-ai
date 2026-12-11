
import pytest
from services.horary.models import ChartCalculationRequest, SubjectPerspective
from services.horary.house_assistant import (
    deterministic_recommendation, apply_explicit_lilly_role, attach_dual_doctrine_recommendations,
)
from services.horary.calculation import calculate
from services.horary.explanation import (
    HoraryAIExplanation, build_grounding_payload, validate_provider_response, ExplanationError,
)
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.chart_explanation import enrich_payload, chart_prompt, normalize_chart_citations
from test_horar_explicit_ruler_bridge_v1 import EVENT

HOUSE_TEXT="Дім питання визначено як похідний: восьмий дім від десятого радикального дому дає п’ятий радикальний дім."
HOUSE_IDS=["HOUSE:SOURCE","HOUSE:REFERENCE_HOUSE","HOUSE:TURNED_HOUSE_NUMBER","HOUSE:RADICAL_HOUSE"]

@pytest.fixture(scope="module")
def result():
    question="Коли помре тестовий правитель?"
    form=SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER",subject_name="тестовий правитель",
        relationship="OTHER",perspective_resolved=True,reason="BASE_HOUSE_NOT_SELECTED")
    rec=attach_dual_doctrine_recommendations(apply_explicit_lilly_role(
        deterministic_recommendation(question,None,"ASTROLOGER_IS_QUERENT",form,"OTHER_PERSON"),
        "FOREIGN_RULER"))
    return calculate(ChartCalculationRequest.model_validate({
        "question":question,"event":EVENT,
        "house":{"mode":"TURNED","reference_house":10,"turned_house_number":8},
        "house_selection_source":"AI_RECOMMENDED_ACCEPTED","house_recommendation_hash":rec.recommendation_hash,
        "semantic_metadata":{"operator_subject_role":"FOREIGN_RULER","house_assistant":rec.model_dump(mode="json")},
        "subject_mode":"OTHER_PERSON","questioner_perspective":"ASTROLOGER_IS_QUERENT",
        "subject_perspective":form.model_dump(mode="json"),"proposition_type":"EVENT_OCCURRENCE",
        "timing_requested":True,"timing_intent":"WHEN"}))

@pytest.fixture(scope="module")
def payload(result):
    assert result.status=="COMPLETED_ANALYSIS"
    return enrich_payload(result,build_grounding_payload(result))

def response(sentence,ids=HOUSE_IDS,**kw):
    return HoraryAIExplanation(summary=sentence,judgment_explanation="Опис збережених даних.",
        cited_fact_ids=ids,**kw)

@pytest.mark.parametrize("text",[
    HOUSE_TEXT,
    "Похідна структура: H8 від H10 (радикальний результат H5).",
    "8-й дім від 10-го дому дає 5-й радикальний дім.",
])
def test_derived_house_words_and_digits(payload,text):
    validate_authority_claims(response(text),payload)

@pytest.mark.parametrize("text",[
    HOUSE_TEXT.replace("восьмий","сьомий"),
    HOUSE_TEXT.replace("десятого","дев’ятого"),
    HOUSE_TEXT.replace("п’ятий","шостий"),
    "H8 від H10 (радикальний результат H6).",
])
def test_wrong_derived_house_rejected(payload,text):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(text),payload)

@pytest.mark.parametrize("missing",HOUSE_IDS)
def test_derived_claim_requires_each_house_fact(payload,missing):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(HOUSE_TEXT,[i for i in HOUSE_IDS if i!=missing]),payload)

def test_timing_requested_not_eligible_not_no_request(payload):
    assert payload.timing_intent=="WHEN"
    assert payload.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    ids=["PARAM:TIMING_STATUS"]
    ids += [i for i in payload.fact_ids if i.startswith("TIMING_STATUS:") and i.endswith(":STATUS")]
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response("Строк не запитувався.",ids),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response("Питання стосується події, а не строку.",ids),payload)
    prompt=chart_prompt(payload,"base")
    assert "TIMING REQUEST CONTRACT: timing was requested." in prompt
    assert "H8 від H10" in prompt
    checked=validate_provider_response(response(HOUSE_TEXT,HOUSE_IDS+ids,
        timing_explanation="Строк запитувався, але не сертифіковано."),payload)
    assert checked.summary==HOUSE_TEXT
    assert checked.timing_explanation=="Строк запитувався, але не сертифіковано."

def test_timing_status_aliases_only_match_persisted_status(payload):
    aliases=[i for i in payload.fact_ids if i.startswith("TIMING:") and i.endswith(":STATUS")]
    assert aliases
    normalized=normalize_chart_citations({"cited_fact_ids":aliases},payload)
    canonical=[i for i in normalized["cited_fact_ids"] if i.startswith("TIMING_STATUS:")]
    assert canonical
    assert set(normalized["cited_fact_ids"])<=payload.fact_ids
    assert normalize_chart_citations(normalized,payload)==normalized

def test_named_person_event_admission_stays_closed(result):
    a=result.analysis
    diagnostic=a.significators["named_person_event_perfection_diagnostic"]
    assert diagnostic["event_occurrence_certified"] is False
    assert diagnostic["timing_eligible"] is False
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
