"""C154-F43 UI-to-API house assistant contract tests."""

import pytest

from test_house_clarification import api


def _payload(base, *, accepted=True, questioner="CLIENT_IS_QUERENT", name="Путін"):
    return {
        "question": "Коли помре Путін?",
        "questioner_perspective": questioner,
        "subject_mode": "OTHER_PERSON",
        "subject_perspective": {
            "questioner_perspective": questioner,
            "querent_role": "CLIENT",
            "subject_name": name,
            "relationship": "OTHER",
            "subject_base_house": base,
            "base_house_source": "EXPLICIT_BASE_HOUSE" if base else None,
            "source": "EXPLICIT_ASTROLOGER_SELECTION",
            "explicit": True,
            "accepted": accepted,
            "perspective_resolved": True,
            "reason": "Оператор явно підтвердив кверента і базовий дім.",
        },
    }


@pytest.mark.parametrize("base,expected", [(1, 8), (7, 2), (10, 5)])
def test_real_api_preserves_explicit_named_person_base_and_turns(api, base, expected):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json=_payload(base))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["house_source"] == "DERIVED"
    assert body["semantic_status"] == "HOUSE_RECOMMENDATION_READY"
    assert body["base_house"] == base
    assert body["turned_house"] == 8
    assert body["resulting_radical_house"] == expected
    assert body["subject_perspective"]["subject_base_house"] == base
    assert body["subject_perspective"]["base_house_source"] == "EXPLICIT_BASE_HOUSE"


def test_real_api_without_base_remains_fail_closed(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json=_payload(None, accepted=False))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["semantic_status"] == "HOUSE_DOCTRINE_UNRESOLVED"
    assert body["house_source"] == "UNSUPPORTED"
    assert body["resulting_radical_house"] is None


def test_real_api_rejects_unconfirmed_querent_for_selected_base(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json=_payload(7, accepted=False))
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "PERSPECTIVE_REQUIRED"


def test_real_api_missing_subject_perspective_does_not_invent_base(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json={
        "question": "Коли помре Путін?",
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "OTHER_PERSON",
        "subject_perspective": None,
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["resulting_radical_house"] is None
    assert body["semantic_status"] in {"PERSPECTIVE_REQUIRED", "HOUSE_DOCTRINE_UNRESOLVED"}


def test_horary_template_loads_current_house_assistant_asset():
    from pathlib import Path

    template = (Path(__file__).parents[1] / "templates/horary.html").read_text()
    assert '/static/js/horary.js?v=c154-f54c' in template
    assert 'horary.js?v=clarification-20260929' not in template
