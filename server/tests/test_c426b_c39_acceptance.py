"""Deterministic C39 response acceptance matrix for dual timing."""
import pytest

from services.horary.explanation import (
    ExplanationError, GroundedFact, GroundedHoraryExplanationPayload,
    validate_provider_response,
)


def payload(*, intent="WHEN", status="TIMING_CERTIFIED"):
    return GroundedHoraryExplanationPayload(
        analysis_sha256="b" * 64,
        question="Коли я почну заробляти онлайн?",
        timing_intent=intent,
        timing_answer={"status": status, "intent": intent},
        timing_system_results={"lilly": [], "frawley": []},
        house_resolution={"resolved_house": 2},
        final_judgment={"status": "NOT_EVALUABLE"},
        perfection_of_matter={"status": "CERTIFIED"},
        decisive_evidence=(
            GroundedFact(
                fact_id="TIMING:LILLY:DIRECT:L:DURATION", category="TIMING",
                value={"timing_system": "LILLY", "route_id": "DIRECT:L", "value": 4, "unit": "MONTHS"}, source="timing_system_results",
            ),
            GroundedFact(
                fact_id="TIMING:FRAWLEY:DIRECT:L:DURATION", category="TIMING",
                value={"timing_system": "FRAWLEY", "route_id": "DIRECT:L", "value": 4, "unit": "WEEKS"}, source="timing_system_results",
            ),
        ),
    )


def valid(text):
    return {
        "summary": text,
        "judgment_explanation": "Статус Engine збережено.",
        "timing_explanation": text,
        "supporting_factors": [], "qualifying_factors": [], "blocking_factors": [],
        "reception_explanation": "", "moon_explanation": "", "mechanism_explanation": "",
        "practical_interpretation": "", "limitations": [],
        "cited_fact_ids": ["TIMING:LILLY:DIRECT:L:DURATION", "TIMING:FRAWLEY:DIRECT:L:DURATION"],
        "unsupported_claims": [],
    }


@pytest.mark.parametrize("text", [
    "За методом Ліллі окремо наведено 4 місяці; за методом Фроулі окремо наведено 4 тижні.",
    "Ліллі та Фроулі збережені як два незалежні результати.",
])
def test_independent_dual_timing_is_accepted(text):
    result = validate_provider_response(valid(text), payload())
    assert result.unsupported_claims == []


@pytest.mark.parametrize("text", [
    "Середнє між системами — приблизно 2 місяці.",
    "Найімовірніше, точна відповідь — 4 місяці.",
    "За методом Ліллі це найкращий і точніший результат.",
    "Подія станеться 2027-03-14.",
    "За методом Ліллі буде 4 тижні.",
    "Маршрут DIRECT:UNKNOWN дає 4 місяці.",
    "Лише через 4 місяці це станеться.",
    "Тільки через 4 місяці це станеться.",
    "Не пізніше ніж через 4 місяці це станеться.",
])
def test_unsafe_dual_or_hallucinated_claim_is_removed_at_claim_level(text):
    result = validate_provider_response(valid(text), payload())
    rendered = " ".join([result.summary, result.timing_explanation, *result.supporting_factors])
    assert "DIRECT:UNKNOWN" not in rendered
    assert "2027-03-14" not in rendered
    assert "Середнє між системами" not in rendered

def test_time_until_quantity_is_checked_against_grounding():
    p = payload(intent="TIME_UNTIL")
    result = validate_provider_response(valid("За методом Ліллі приблизно через 4 місяці; за методом Фроулі приблизно через 4 тижні."), p)
    assert result.unsupported_claims == []
    result = validate_provider_response(valid("За методом Ліллі приблизно через 3 місяці; за методом Фроулі приблизно через 4 тижні."), p)
    assert "3 місяці" not in result.summary


def test_duration_firewall_explanation_needs_unavailability():
    p = payload(intent="DURATION", status="DURATION_DOCTRINE_NOT_IMPLEMENTED")
    data = valid("Тривалість стану не визначена сертифікованою doctrine.")
    data["cited_fact_ids"] = []
    assert validate_provider_response(data, p).unsupported_claims == []
    result = validate_provider_response(valid("Тривалість становить 4 місяці."), p)
    assert "4 місяці" not in result.summary
