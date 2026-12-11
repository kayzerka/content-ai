
import pytest
from services.horary.serialization import serialize_structure
from services.horary.explanation import (
    HoraryAIExplanation, build_grounding_payload, validate_provider_response, ExplanationError,
)
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.chart_explanation import enrich_payload, recover_chart_sections
import test_horar_derived_house_timing_v7 as v7

BLOCKERS=("Колекція є заблокованим механізмом. "
          "Прямий механізм і трансляції не є заблокованими; вони залишаються невирішеними. "
          "Відсутність сертифікованої перфекції не перетворюється на остаточну перешкоду для судження.")
TIMING=("Строк запитувався, але не сертифіковано. "
        "Статус часового запиту — TIMING_NOT_ELIGIBLE. "
        "Система Ліллі: LILLY_TIMING_NOT_ELIGIBLE. "
        "Система Фроулі: FRAWLEY_TIMING_NOT_ELIGIBLE. "
        "Канонічний часовий результат Horar Engine недоступний. "
        "Жодної дати, тривалості чи вікна не встановлено.")

@pytest.fixture(scope="module")
def payload():
    # Replay the logged chart epoch using the existing fictional subject
    # fixture. No paid API request is needed to reproduce the validator bug.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(v7,"EVENT",{**v7.EVENT,"datetime":"2026-12-03T19:28:11.785893+01:00"})
        result=v7.result.__wrapped__()
    assert result.status=="COMPLETED_ANALYSIS"
    p=enrich_payload(result,build_grounding_payload(result))
    pom=p.perfection_of_matter
    assert pom["direct"]["status"]=="NOT_EVALUABLE"
    assert pom["translations"] and all(r["status"]=="NOT_EVALUABLE" for r in pom["translations"])
    assert pom["collections"] and all(r["status"]=="BLOCKED" for r in pom["collections"])
    assert p.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    return p

def citations(p):
    # Reproduce the actual cited family catalogues; only one translation
    # route was cited in the log. The complete catalogue covers the family.
    ids={"POM:STATUS","POM:CERTIFIED_MECHANISMS","POM:BLOCKED_MECHANISMS",
         "POM:UNRESOLVED_MECHANISMS","PARAM:TIMING_STATUS","JUDGMENT:STATUS","PARAM:ASC"}
    ids.update(i for i in p.fact_ids if i.startswith("TIMING_STATUS:") and i.endswith(":STATUS"))
    assert ids<=p.fact_ids
    return sorted(ids)

def response(p,**updates):
    values={"summary":"Пояснення карти. Строк запитувався, але не сертифіковано.",
            "judgment_explanation":"Остаточне судження: INDETERMINATE.",
            "blockers_explanation":BLOCKERS,"timing_explanation":TIMING,
            "cited_fact_ids":citations(p)}
    values.update(updates)
    return HoraryAIExplanation.model_validate(values)

def test_exact_two_logged_sections_full_validator(payload):
    raw=response(payload)
    checked=validate_provider_response(raw,payload)
    assert checked.blockers_explanation==BLOCKERS
    assert checked.timing_explanation==TIMING

def test_negated_blocking_rejects_actual_block(payload):
    pom=serialize_structure(payload.perfection_of_matter)
    pom["direct"]["status"]="BLOCKED"
    assert payload.perfection_of_matter["direct"]["status"]=="NOT_EVALUABLE"
    p=payload.model_copy(update={"perfection_of_matter":pom})
    with pytest.raises(SemanticClaimError,match="Contradicts canonical evidence: Прямий механізм"):
        validate_authority_claims(response(p),p)

def test_negative_claim_cannot_downgrade_certified_route_to_unresolved(payload):
    pom=serialize_structure(payload.perfection_of_matter)
    pom["translations"][0]["status"]="CERTIFIED"
    assert payload.perfection_of_matter["translations"][0]["status"]=="NOT_EVALUABLE"
    p=payload.model_copy(update={"perfection_of_matter":pom})
    with pytest.raises(SemanticClaimError,match="Contradicts canonical evidence: вони залишаються невирішеними"):
        validate_authority_claims(response(p),p)

@pytest.mark.parametrize("missing",["POM:BLOCKED_MECHANISMS","POM:UNRESOLVED_MECHANISMS"])
def test_negative_requires_complete_citations(payload,missing):
    raw=response(payload,cited_fact_ids=[i for i in citations(payload) if i!=missing])
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(raw,payload)

def test_wrong_positive_block_claim_rejected(payload):
    raw=response(payload,blockers_explanation=BLOCKERS.replace("не є заблокованими","є заблокованими"))
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(raw,payload)

@pytest.mark.parametrize("false_code",["TIMING_CERTIFIED","TIMING_NOT_REQUESTED","LILLY_TIMING_CERTIFIED","FRAWLEY_TIMING_CERTIFIED"])
def test_fabricated_timing_status_rejected(payload,false_code):
    original="TIMING_NOT_ELIGIBLE"
    if false_code.startswith("LILLY_"):original="LILLY_TIMING_NOT_ELIGIBLE"
    if false_code.startswith("FRAWLEY_"):original="FRAWLEY_TIMING_NOT_ELIGIBLE"
    raw=response(payload,timing_explanation=TIMING.replace(original,false_code,1))
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(raw,payload)

def test_explicit_timing_code_requires_status_citation(payload):
    raw=response(payload,cited_fact_ids=[i for i in citations(payload) if not i.startswith("TIMING_STATUS:FRAWLEY:")])
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(raw,payload)

def test_recovery_keeps_entire_valid_timing_field(payload):
    raw=response(payload,significators_explanation="Кверент — Сатурн.")
    with pytest.raises(ExplanationError):
        validate_provider_response(raw,payload)
    recovery=recover_chart_sections(raw,payload)
    assert recovery is not None
    checked,rejected,kept=recovery
    assert checked.timing_explanation==TIMING
    assert "timing_explanation" not in rejected
    assert "significators_explanation" in rejected
