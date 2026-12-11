
import pytest
from services.horary.explanation import (
    HoraryAIExplanation, build_grounding_payload, validate_provider_response, ExplanationError,
)
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.chart_explanation import enrich_payload
from test_horar_mechanism_authority_v4 import make_career

ROLE="Питання стосується отримання підвищення на роботі; Engine розв'язав його через радикальний десятий дім із кверентом Юпітером і квезитом Марсом."
RECEPTION="Відсутність рецепції тут не скасовує підтвердженої перфекції."
COLLECTION="Заблокованими є лише механізми колекції, і вони не є частиною підтвердженого шляху перфекції, тому не перетворюються на блокери остаточного судження."

@pytest.fixture(scope="module")
def payload():
    result=make_career()
    return enrich_payload(result,build_grounding_payload(result))

def citations(p):
    # These are the exact source families cited in the logged response.
    base={"ROLE:QUERENT:PLANET","ROLE:QUESITED:PLANET","HOUSE:SOURCE","HOUSE:RADICAL_HOUSE",
          "POM:STATUS","PARAM:RECEPTION","PARAM:ASC","POM:BLOCKED_MECHANISMS",
          "POM:CERTIFIED_MECHANISMS","JUDGMENT:STATUS"}
    base.update(i for i in p.fact_ids if i.startswith("MECHANISM:COLLECTION:") and i.endswith(":STATUS"))
    assert base<=p.fact_ids
    return sorted(base)

def response(summary="Опис карти.",**kw):
    return HoraryAIExplanation(summary=summary,judgment_explanation="Опис збережених даних.",**kw)

@pytest.mark.parametrize("text",[ROLE,RECEPTION,COLLECTION])
def test_exact_logged_claims(payload,text):
    validate_authority_claims(response(text,cited_fact_ids=citations(payload)),payload)

def test_replay_three_rejected_fields_full_validator(payload):
    raw=response(ROLE,reception_explanation=RECEPTION,blockers_explanation=COLLECTION,
                 cited_fact_ids=citations(payload))
    checked=validate_provider_response(raw,payload)
    assert checked.summary==ROLE
    assert checked.reception_explanation==RECEPTION
    assert checked.blockers_explanation==COLLECTION

@pytest.mark.parametrize("text",[
    ROLE.replace("Юпітером","Сатурном"),
    ROLE.replace("Марсом","Венерою"),
    "Кверентом Марсом і квезитом Юпітером.",
])
def test_wrong_role_remains_rejected(payload,text):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(text,cited_fact_ids=citations(payload)),payload)

@pytest.mark.parametrize("claim,missing",[
    (ROLE,"ROLE:QUERENT:PLANET"),(ROLE,"ROLE:QUESITED:PLANET"),
    (RECEPTION,"PARAM:RECEPTION"),(RECEPTION,"POM:STATUS"),(COLLECTION,"POM:STATUS"),
])
def test_required_citations_not_bypassed(payload,claim,missing):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(claim,cited_fact_ids=[i for i in citations(payload) if i!=missing]),payload)

def test_false_reception_or_pom_still_rejected(payload):
    r={**(payload.reception_evidence or {}),"mutual":True,"mutual_reception":True}
    wrong=payload.model_copy(update={"reception_evidence":r})
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(RECEPTION,cited_fact_ids=citations(payload)),wrong)
    wrong=payload.model_copy(update={"perfection_of_matter":{**payload.perfection_of_matter,"status":"NOT_EVALUABLE"}})
    for claim in (RECEPTION,COLLECTION):
        with pytest.raises(SemanticClaimError):
            validate_authority_claims(response(claim,cited_fact_ids=citations(payload)),wrong)

def test_nonblocked_collection_still_rejected(payload):
    pom=payload.perfection_of_matter
    altered=[{**r,"status":"CERTIFIED"} for r in pom["collections"]]
    wrong=payload.model_copy(update={"perfection_of_matter":{**pom,"collections":altered}})
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(COLLECTION,cited_fact_ids=citations(payload)),wrong)
