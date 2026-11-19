from services.horary.explanation import deterministic_safe_summary


def test_c61_armed_contact_fallback_preserves_roles_and_answers_without_prediction(horary_completed):
    analysis = horary_completed.analysis.model_copy(update={
        "final_judgment": None,
        "house_resolution": {
            "source": "TURNED", "reference_house": 1,
            "turned_house_number": 7, "radical_house": 7,
        },
        "proposition": {
            "proposition_family": "ARMED_CONTACT",
            "armed_contact": {
                "side_roles": [
                    {"entity": "Alpha", "role": "CONFLICT_SIDE", "house": 1},
                    {"entity": "Beta", "role": "OPPOSING_SIDE", "house": 7},
                ],
                "application_state": "SEPARATING",
                "reason": "No source-certified direct conjunction, square or opposition route.",
            },
        },
        "timing_requested": True,
        "moon_void_of_course": True,
    })
    completed = horary_completed.model_copy(update={"analysis": analysis})
    result = deterministic_safe_summary(completed, reason="AI_EXPLANATION_GROUNDING_REJECTED")
    explanation = result["explanation"]
    assert "не може надійно визначити дату" in explanation["summary"]
    assert "Alpha (CONFLICT_SIDE) — H1" in explanation["judgment_explanation"]
    assert "Beta (OPPOSING_SIDE) — H7" in explanation["judgment_explanation"]
    assert "радикальний H7" not in explanation["judgment_explanation"]
    assert "не є твердженням, що подія не завершиться" in explanation["judgment_explanation"]
    assert "Сертифікований строк" not in explanation["timing_explanation"]

