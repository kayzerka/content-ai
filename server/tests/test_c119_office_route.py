from services.horary.house_assistant import deterministic_recommendation


def test_explicit_office_route_is_canonical_and_house_ten():
    result = deterministic_recommendation(
        "Will the querent obtain the office sought?",
        "OFFICE_DIGNITY_PREFERMENT",
    )
    assert result.semantic_route == "OFFICE_DIGNITY_PREFERMENT"
    assert result.semantic_subroute == "OBTAIN_OFFICE"
    assert result.radical_house == 10


def test_question_text_alone_does_not_activate_office_route():
    result = deterministic_recommendation(
        "Will the office continue?",
        None,
    )
    assert result is None
