from services.horary.explanation import build_user_result, deterministic_safe_summary
from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest


def test_c72_fallback_exposes_human_result_contract(horary_completed):
    analysis = horary_completed.analysis.model_copy(update={"timing_requested": True})
    completed = horary_completed.model_copy(update={"analysis": analysis})
    result = deterministic_safe_summary(completed, reason="AI_EXPLANATION_GROUNDING_REJECTED")
    user = result["user_result"]
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert "Карта не дозволяє" in user["answer_summary"]
    assert user["timing"]["available"] is False
    assert "надійно визначити" in user["timing"]["human_range"]


def test_c72_yes_judgment_is_projected_without_recalculation(horary_completed):
    analysis = horary_completed.analysis.model_copy(update={
        "final_judgment": {"status": "YES", "outcome_status": "YES"},
        "timing_requested": False,
    })
    completed = horary_completed.model_copy(update={"analysis": analysis})
    user = build_user_result(completed)
    assert user["answer_status"] == "YES"
    assert user["answer_label"] == "Так"
    assert user["timing"]["requested"] is False


def test_c72_unresolved_doctrine_never_becomes_no(horary_completed):
    analysis = horary_completed.analysis.model_copy(update={
        "final_judgment": {"status": "NOT_EVALUABLE", "reason_codes": ["DOCTRINE_UNRESOLVED"]},
        "timing_requested": True,
    })
    completed = horary_completed.model_copy(update={"analysis": analysis})
    user = build_user_result(completed)
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert user["answer_status"] != "NO"
    assert user["timing"]["status"] == "TIMING_NOT_AVAILABLE_FOR_THIS_CHART"


def test_c72_natural_language_production_path_reaches_client_answer():
    request = HoraryAnalysisRequest(
        question="Чи отримаю я гроші?",
        event=EventRequest(
            datetime="2026-01-07T12:00:00+00:00",
            timezone="UTC", latitude=51.65, longitude=6.62,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=2),
    )
    completed = analyze(request)
    assert completed.status == "COMPLETED_ANALYSIS"
    user = build_user_result(completed)
    assert completed.analysis.subject_entity_v2_1.proposition_type == "PROFIT_OR_GAIN"
    assert completed.analysis.final_judgment["status"] == "YES"
    assert user["answer_label"] == "Так"
    assert user["timing"]["status"] == "TIMING_NOT_AVAILABLE_FOR_THIS_CHART"


def test_c74_certified_house_assistant_refines_generic_event_proposition():
    for question, house, proposition in (
        ("Чи знайду я роботу?", 10, "SUCCESS_OF_ACTION"),
        ("Чи продам я квартиру?", 4, "ACQUISITION"),
    ):
        completed = analyze(HoraryAnalysisRequest(
            question=question,
            event=EventRequest(
                datetime="2026-09-26T12:00:00+02:00",
                timezone="Europe/Berlin", latitude=51.65, longitude=6.62,
            ),
            house=RadicalHouseRequest(mode="RADICAL", radical_house=house),
            questioner_perspective="CLIENT_IS_QUERENT",
        ))
        assert completed.status == "COMPLETED_ANALYSIS"
        assert completed.analysis.subject_entity_v2_1.proposition_type == proposition
        assert completed.analysis.event_contract["proposition_family"] == proposition
        assert build_user_result(completed)["answer_status"] in {"YES", "NO", "CANNOT_DETERMINE"}


def test_c75_certified_matter_vocabulary_is_shared_across_direct_families():
    # These are ordinary lexical variants of already certified H4/H9 matters;
    # the resolver must use the same generic doctrine target, without a
    # question-string branch in the adapter.
    for question, proposition, house in (
        ("Чи зможу я продати житло?", "ACQUISITION", 4),
        ("Коли я оформлю продаж?", "ACQUISITION", 4),
        ("Коли саме я вирушу за кордон?", "EVENT_OCCURRENCE", 9),
        ("Чи полечу я в іншу країну?", "EVENT_OCCURRENCE", 9),
    ):
        completed = analyze(HoraryAnalysisRequest(
            question=question,
            event=EventRequest(
                datetime="2026-09-26T12:00:00+02:00",
                timezone="Europe/Berlin", latitude=51.65, longitude=6.62,
            ),
            house=RadicalHouseRequest(mode="RADICAL", radical_house=house),
            questioner_perspective="CLIENT_IS_QUERENT",
        ))
        assert completed.status == "COMPLETED_ANALYSIS"
        assert completed.analysis.subject_entity_v2_1.proposition_type == proposition
        assert completed.analysis.event_contract["proposition_family"] == proposition


def test_c76_certified_direct_family_boundaries_are_generic_and_fail_closed():
    cases = (
        ("Чи одужаю я?", 6, "EVENT_OCCURRENCE"),
        ("Коли я переїду?", 9, "EVENT_OCCURRENCE"),
        ("Чи одружимося ми?", 7, "RELATIONSHIP_UNION"),
    )
    for question, house, proposition in cases:
        completed = analyze(HoraryAnalysisRequest(
            question=question,
            event=EventRequest(
                datetime="2026-09-26T12:00:00+02:00",
                timezone="Europe/Berlin", latitude=51.65, longitude=6.62,
            ),
            house=RadicalHouseRequest(mode="RADICAL", radical_house=house),
            questioner_perspective="CLIENT_IS_QUERENT",
        ))
        assert completed.status == "COMPLETED_ANALYSIS"
        assert completed.analysis.event_contract["proposition_family"] == proposition
        assert completed.analysis.event_contract["event_owner"] == "QUESTIONER"
        assert build_user_result(completed)["answer_status"] in {"YES", "NO", "CANNOT_DETERMINE"}


def test_c76_health_treatment_effectiveness_remains_fail_closed():
    completed = analyze(HoraryAnalysisRequest(
        question="Чи допоможе мені це лікування?",
        event=EventRequest(
            datetime="2026-09-26T12:00:00+02:00",
            timezone="Europe/Berlin", latitude=51.65, longitude=6.62,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=6),
    ))
    assert completed.status == "COMPLETED_ANALYSIS"
    assert completed.analysis.event_contract["selected_perfection_route"] is None
    assert build_user_result(completed)["answer_status"] == "CANNOT_DETERMINE"


def test_c72_war_end_stays_unresolved_without_termination_doctrine():
    request = HoraryAnalysisRequest(
        question="Коли закінчиться війна України з Росією?",
        event=EventRequest(
            datetime="2026-01-07T12:00:00+00:00",
            timezone="UTC", latitude=51.65, longitude=6.62,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=2),
    )
    completed = analyze(request)
    assert completed.status == "COMPLETED_ANALYSIS"
    event = completed.analysis.event_contract
    assert event["selected_perfection_route"] is None
    assert completed.analysis.final_judgment is None
    user = build_user_result(completed)
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert user["perfection"]["status"] == "DOCTRINE_UNRESOLVED"
    assert user["timing"]["available"] is False
