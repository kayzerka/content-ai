
import pytest
from services.horary.explanation import (
    HoraryAIExplanation, build_grounding_payload, validate_provider_response, ExplanationError,
)
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.chart_explanation import enrich_payload
from test_horar_mechanism_authority_v4 import make_career

IDS=["ROLE:QUERENT:PLANET","ROLE:QUESITED:PLANET","PARAM:ASC","JUDGMENT:STATUS"]
ACTUAL="Двигун визначив кверента як Юпітер, а квезита (предмет питання) як Марс."

@pytest.fixture(scope="module")
def payload():
    result=make_career()
    p=enrich_payload(result,build_grounding_payload(result))
    assert p.querent["planet"].casefold()=="jupiter"
    assert p.quesited["planet"].casefold()=="mars"
    return p

def response(text,ids=IDS):
    return HoraryAIExplanation(summary=text,judgment_explanation="Опис збережених даних.",cited_fact_ids=ids)

@pytest.mark.parametrize("text",[
    ACTUAL,
    "Кверента визначено як Юпітер, а квезита як Марс.",
    "Квезита (предмет питання) як Марс, а кверента як Юпітер.",
    "Кверент — Юпітер, а квезит — Марс.",
    "Юпітер (кверент) і Марс (квезит).",
])
def test_correct_compound_role_grammar(payload,text):
    validate_authority_claims(response(text),payload)

@pytest.mark.parametrize("text",[
    "Двигун визначив кверента як Марс, а квезита (предмет питання) як Юпітер.",
    "Двигун визначив кверента як Юпітер, а квезита (предмет питання) як Сатурн.",
    "Двигун визначив кверента як Сатурн, а квезита (предмет питання) як Марс.",
    "Кверент — Сатурн, а кверент — Юпітер.",
    "Квезит — Сатурн, а квезит — Марс.",
])
def test_wrong_or_repeated_role_still_rejected(payload,text):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(text),payload)

@pytest.mark.parametrize("missing",["ROLE:QUERENT:PLANET","ROLE:QUESITED:PLANET"])
def test_each_role_requires_citation(payload,missing):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(ACTUAL,[i for i in IDS if i!=missing]),payload)

def test_full_validator_keeps_logged_summary(payload):
    result=validate_provider_response(response(ACTUAL),payload)
    assert result.summary==ACTUAL
