"""C154-F33 certified derived death-house contract regressions."""

import pytest

from services.horary.house_assistant import deterministic_recommendation
from services.horary.models import SubjectPerspective
from test_house_clarification import api
from test_house_clarification import answer, start, SemanticProvider


def _subject(role: str, name: str, base: int | None = None, *, accepted: bool = True):
    return SubjectPerspective(
        questioner_perspective="CLIENT_IS_QUERENT",
        querent_role="CLIENT",
        subject_name=name,
        relationship=role,
        subject_base_house=base,
        accepted=accepted,
        perspective_resolved=True,
        reason="C154-F33 certified subject evidence",
    )


@pytest.mark.parametrize(
    ("role", "name", "base", "expected"),
    [
        (None, "querent", 1, 8),
        ("SPOUSE", "spouse", 7, 2),
        ("CHILD", "child", 5, 12),
        ("MOTHER", "mother", 10, 5),
        ("FATHER", "father", 4, 11),
    ],
)
def test_certified_death_house_derivation(role, name, base, expected):
    perspective = None if role is None else _subject(role, name, base)
    recommendation = deterministic_recommendation(
        "Коли помру я?" if role is None else f"Коли помре моя {name}?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_perspective=perspective,
    )
    assert recommendation.house_source == "DERIVED"
    assert recommendation.matter_role == "DEATH_MATTER_OF_PERSON"
    assert recommendation.base_house == base
    assert recommendation.turned_house == 8
    assert recommendation.resulting_radical_house == expected
    assert recommendation.semantic_status == "HOUSE_RECOMMENDATION_READY"
    assert any("C154_F33_DERIVED_DEATH_HOUSE_V1" in ref for ref in recommendation.doctrine_refs)


def test_named_other_person_has_no_implicit_h7():
    recommendation = deterministic_recommendation(
        "Коли помре Путін?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_perspective=_subject("OTHER", "Путін", accepted=False),
    )
    assert recommendation.house_source == "UNSUPPORTED"
    assert recommendation.resulting_radical_house is None
    assert "HOUSE_DOCTRINE_UNRESOLVED" in recommendation.reason_codes
    alternatives = {item["id"]: item for item in recommendation.alternatives}
    assert "CERTIFIED_RELATIONSHIP_BASE" in alternatives
    assert "EXPLICIT_OPERATOR_BASE_HOUSE" in alternatives
    assert alternatives["HISTORICAL_UNRELATED_QUESITED_H7"]["apply_allowed"] is False


def test_named_subject_explicitly_identified_as_querent_uses_h1_then_h8():
    recommendation = deterministic_recommendation(
        "Коли помре Путін?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_perspective=SubjectPerspective(
            questioner_perspective="CLIENT_IS_QUERENT",
            querent_role="CLIENT",
            subject_name="Путін",
            subject_base_house=1,
            source="QUESTIONER_PERSPECTIVE",
            accepted=True,
            perspective_resolved=True,
            reason="The named subject is explicitly the querent.",
        ),
    )
    assert recommendation.base_house == 1
    assert recommendation.turned_house == 8
    assert recommendation.resulting_radical_house == 8


def test_http_self_death_uses_certified_derived_contract(api):
    client, _ = api
    response = client.post(
        "/api/horary/house-assistant",
        json={"question": "Коли помру я?", "questioner_perspective": "CLIENT_IS_QUERENT"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["house_source"] == "DERIVED"
    assert (body["base_house"], body["turned_house"], body["resulting_radical_house"]) == (1, 8, 8)
    assert body["timing_intent"] == "WHEN"
    assert body["semantic_status"] == "HOUSE_RECOMMENDATION_READY"


def test_http_exposes_lilly_primary_and_frawley_control_without_cross_contamination(api):
    client, _ = api
    response = client.post(
        "/api/horary/house-assistant",
        json={"question": "Коли помре Путін?", "questioner_perspective": "CLIENT_IS_QUERENT",
              "subject_mode": "OTHER_PERSON",
              "subject_perspective": {
                  "questioner_perspective": "CLIENT_IS_QUERENT", "querent_role": "CLIENT",
                  "subject_name": "Путін", "relationship": "OTHER", "subject_base_house": 7,
                  "accepted": True, "perspective_resolved": True, "reason": "EXPLICIT_OPERATOR_BASE_HOUSE",
              }},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["primary_doctrine"] == "WILLIAM_LILLY"
    assert body["control_doctrine"] == "JOHN_FRAWLEY"
    assert body["lilly_house_recommendation"]["base_house"] == 7
    assert body["lilly_house_recommendation"]["radical_house"] == 2
    assert body["frawley_house_recommendation"]["apply_allowed"] is False
    assert body["frawley_house_recommendation"]["base_house"] is None
    assert body["selected_frontend_doctrine"] == "WILLIAM_LILLY"


@pytest.mark.parametrize("text", ["так вин є кверент", "так він є кверент"])
def test_http_named_subject_ownership_reaches_f33_contract(api, text):
    client, app = api
    context, initial = start(client, "Коли помре Путін?")
    app.state.horary_house_assistant_provider = SemanticProvider({
        "clarified_question": "Коли помре Путін?",
        "clarification_question": None,
    })
    result = answer(client, context, initial, text)
    assert result["questioner_perspective"] == "CLIENT_IS_QUERENT"
    assert result["subject_perspective"]["perspective_resolved"] is True
    assert result["subject_perspective"]["subject_name"] == "Путін"
    assert result["house_source"] == "DERIVED"
    assert (result["base_house"], result["turned_house"], result["resulting_radical_house"]) == (1, 8, 8)
    assert result["clarification"]["status"] == "RESOLVED"


def test_explicit_foreign_ruler_death_role_validates_canonical_proposition():
    from services.horary.house_assistant import (
        apply_explicit_lilly_role, validate_recommendation,
        attach_dual_doctrine_recommendations,
    )
    baseline = deterministic_recommendation(
        "Коли помре Путін?", questioner_perspective="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
    )
    assert baseline.proposition_type == "AMBIGUOUS"
    explicit = apply_explicit_lilly_role(
        baseline.model_copy(update={"matter_role": "DEATH_MATTER_OF_PERSON"}),
        "FOREIGN_RULER",
    )
    result = attach_dual_doctrine_recommendations(validate_recommendation(explicit))
    assert result.proposition_type == "EVENT_OCCURRENCE"
    assert (result.base_house, result.turned_house, result.resulting_radical_house) == (10, 8, 5)
    assert result.semantic_status == "HOUSE_RECOMMENDATION_READY"
    assert result.frawley_house_recommendation["apply_allowed"] is False


def test_http_explicit_foreign_ruler_death_route(api):
    client, _ = api
    response = client.post(
        "/api/horary/house-assistant",
        json={
            "question": "Коли помре Путін?",
            "questioner_perspective": "CLIENT_IS_QUERENT",
            "subject_mode": "OTHER_PERSON",
            "known_subject_role": "FOREIGN_RULER",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["proposition_type"] == "EVENT_OCCURRENCE"
    assert (body["base_house"], body["turned_house"], body["resulting_radical_house"]) == (10, 8, 5)
    assert body["lilly_house_recommendation"]["apply_allowed"] is True
    assert body["frawley_house_recommendation"]["apply_allowed"] is False
