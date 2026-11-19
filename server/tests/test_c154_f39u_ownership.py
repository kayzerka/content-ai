"""C154-F39U named-subject ownership boundary regressions."""

import pytest

from test_house_clarification import SemanticProvider, answer, start, api


def test_questioner_only_answer_does_not_promote_named_subject_to_h1(api):
    answer_text = "я кверент"
    client, app = api
    context, initial = start(client, "Коли помре Путін?")
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Путін?",
        "clarification_question": None,
    })

    result = answer(client, context, initial, answer_text)

    subject = result["subject_perspective"]
    assert result["questioner_perspective"] == "CLIENT_IS_QUERENT"
    assert subject["subject_name"] == "Путін"
    assert subject["relationship"] == "OTHER"
    assert subject["subject_base_house"] is None
    assert subject["accepted"] is False
    assert result["resulting_radical_house"] is None
    assert result["semantic_status"] == "HOUSE_DOCTRINE_UNRESOLVED"


def test_explicit_subject_is_querent_still_reaches_f33(api):
    client, app = api
    context, initial = start(client, "Коли помре Путін?")
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Путін?",
        "clarification_question": None,
    })

    result = answer(client, context, initial, "так він є кверент")

    subject = result["subject_perspective"]
    assert subject["subject_name"] == "Путін"
    assert subject["relationship"] is None
    assert subject["accepted"] is True
    assert subject["subject_base_house"] == 1
    assert (result["base_house"], result["turned_house"], result["resulting_radical_house"]) == (1, 8, 8)


def test_subject_correction_overrides_questioner_only_interpretation(api):
    client, app = api
    context, initial = start(client, "Коли помре Путін?")
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Путін?",
        "clarification_question": None,
    })

    result = answer(client, context, initial, "Я помилився: названа особа — це я, я кверент")

    assert result["subject_perspective"]["accepted"] is True
    assert result["subject_perspective"]["subject_base_house"] == 1
    assert result["resulting_radical_house"] == 8


def test_resolved_questioner_keeps_questioner_and_subject_separate(api):
    client, app = api
    context, initial = start(client, "Коли помре Путін?")
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Путін?",
        "clarification_question": None,
    })

    result = answer(client, context, initial, "я кверент")
    assert result["clarification"]["status"] == "DOCTRINE_UNRESOLVED"
    assert result["clarification"]["continuation_token"] is None
    assert result["subject_perspective"]["relationship"] == "OTHER"
    assert result["subject_perspective"]["subject_base_house"] is None


def test_named_person_reports_precise_unresolved_doctrine(api):
    client, app = api
    context, initial = start(
        client, "Коли помре Іван Петренко?",
        questioner_perspective="CLIENT_IS_QUERENT",
    )
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Іван Петренко?",
        "clarification_question": None,
    })

    result = answer(client, context, initial, "стороння людина")

    assert result["subject_role"] == "NAMED_PERSON"
    assert result["matter_role"] == "DEATH_MATTER_OF_PERSON"
    assert result["resulting_radical_house"] is None
    assert "NAMED_PERSON_BASE_HOUSE_REQUIRED" in result["reason_codes"]
    assert set([
        "C40.HOUSE.FROZEN_POLICY",
        "C42.15D_PERSON_DOCTRINE_V1",
        "C154_F33_DERIVED_DEATH_HOUSE_V1",
    ]).issubset(result["doctrine_refs"])
