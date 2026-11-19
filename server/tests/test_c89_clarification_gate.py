import pytest

from test_horary_api import api


def _request(question, **extra):
    return {
        "question": question,
        "questioner_perspective": "UNRESOLVED",
        "subject_mode": "SELF",
        **extra,
    }


def test_complete_neutral_war_start_requires_no_clarification_and_binds_state_houses(api):
    client, _ = api
    response = client.post(
        "/api/horary/house-assistant",
        json=_request("Чи почнетьься війна Германії з Росією у 2028 році?"),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["proposition_type"] == "WAR_START"
    assert body["semantic_status"] == "HOUSE_BINDING_READY"
    assert body["clarification_required"] is False
    assert "clarification" not in body
    assert body["missing_fields"] == []
    assert body["ambiguity_fields"] == []
    assert [(item["entity"], item["radical_house"]) for item in body["role_bindings"]] == [
        ("Germany", 10), ("Russia", 7)
    ]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Чи почнеться війна між Німеччиною та Росією?", "WAR_START"),
        ("Чи почнеться війна Німеччини з Росією у 2028 році?", "WAR_START"),
        ("Чи почнеться війна Германії з Росією у 2028 році?", "WAR_START"),
        ("Чи нападе Росія на Німеччину у 2028 році?", "FOREIGN_ATTACK_ON_COUNTRY"),
        ("Чи буде збройне зіткнення між Німеччиною та Росією?", "ARMED_CONTACT_BETWEEN_SIDES"),
    ],
)
def test_conflict_proposition_identity_does_not_trigger_redundant_prompt(api, question, expected):
    client, _ = api
    body = client.post("/api/horary/house-assistant", json=_request(question)).json()
    assert body["proposition_type"] == expected
    if expected != "ARMED_CONTACT_BETWEEN_SIDES":
        assert body.get("clarification_required") is False
        assert "clarification" not in body


def test_incomplete_war_start_asks_only_for_participants(api):
    client, _ = api
    body = client.post(
        "/api/horary/house-assistant",
        json=_request("Чи почнеться війна у 2028 році?"),
    ).json()
    assert body["clarification_required"] is True
    assert body["missing_fields"] == ["participants"]
    assert body["ambiguity_fields"] == []
    prompt = body["clarification"]["messages"][0]["text"]
    assert "Між якими сторонами" in prompt
    assert "зв’язок із вами" not in prompt
    assert "яку конкретну подію" not in prompt


def test_neutral_war_start_does_not_mutate_into_attack_after_redundant_clarification_gate(api):
    client, _ = api
    body = client.post(
        "/api/horary/house-assistant",
        json=_request("Чи почнеться війна Германії з Росією у 2028 році?"),
    ).json()
    assert body["proposition_type"] == "WAR_START"
    assert body.get("clarification") is None
