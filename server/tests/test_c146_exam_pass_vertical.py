from services.horary.calculation import calculate
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.models import ChartCalculationRequest, EventRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


REAL_EVENT = dict(
    datetime="2026-10-07T15:09:50.972336+02:00",
    timezone="Europe/Berlin",
    latitude=51.7559549,
    longitude=11.462134,
    location_name="Aschersleben, Salzlandkreis, Sachsen-Anhalt, Germany",
)


def _request(question: str):
    entity = classify_subject_entity_v21(question)
    return ChartCalculationRequest(
        question=question,
        event=EventRequest(**REAL_EVENT),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=9),
        semantic_metadata={
            "semantic_status": "SEMANTIC_STRUCTURE_READY",
            "subject_entity_v2_1": entity.model_dump(mode="json"),
            "proposition_type": entity.proposition_type,
        },
    )


def test_exam_pass_language_variants_share_typed_proposition_and_h9():
    for question in ("Чи здам я екзамен?", "Чи складу я іспит?", "Сдам ли я экзамен?", "Will I pass the exam?"):
        entity = classify_subject_entity_v21(question)
        recommendation = recommendation_from_subject_entity_v21(entity)
        assert entity.proposition_type == "EXAM_PASS"
        assert recommendation.proposition_type == "EXAM_PASS"
        assert recommendation.radical_house == 9


def test_real_exam_question_reaches_moon_l9_terminal_and_serialization():
    analysis = calculate(_request("Чи здам я екзамен?")).analysis
    assert analysis.proposition_type == "EXAM_PASS"
    assert analysis.final_judgment is not None
    assert analysis.final_judgment["status"] == "YES"
    assert analysis.final_judgment["reason_codes"] == ["EXAM_PASS_CERTIFIED_CO_SIGNIFICATOR_PERFECTION"]
    co = analysis.perfection["exam_co_significator_perfection"]
    assert co["resolution"]["status"] == "SINGLE_VERIFIED_PERFECTION"
    assert co["direct"]["querent_planet"] == "Moon"
    assert co["direct"]["quesited_planet"] == "Venus"


def test_exam_pass_does_not_require_h10():
    analysis = calculate(_request("Чи здам я екзамен?")).analysis
    assert analysis.house_resolution["radical_house"] == 9
    assert analysis.final_judgment["status"] == "YES"
