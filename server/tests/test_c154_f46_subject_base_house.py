"""C154-F46: explicit named-person base-house transport and UI contract."""

from pathlib import Path

from test_c154_f43_house_assistant_flow import _payload
from test_house_clarification import api


def test_other_person_explicit_h7_is_derived_through_real_api(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json=_payload(7))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["semantic_status"] == "HOUSE_RECOMMENDATION_READY"
    assert body["house_source"] == "DERIVED"
    assert body["base_house"] == 7
    assert body["turned_house"] == 8
    assert body["resulting_radical_house"] == 2
    assert body["subject_perspective"]["base_house_source"] == "EXPLICIT_BASE_HOUSE"


def test_other_person_without_house_remains_fail_closed(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json=_payload(None, accepted=False))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["semantic_status"] == "HOUSE_DOCTRINE_UNRESOLVED"
    assert body["resulting_radical_house"] is None


def test_template_exposes_manual_house_selector_and_cache_bust():
    root = Path(__file__).parents[1]
    template = (root / "templates/horary.html").read_text()
    script = (root / "static/js/horary.js").read_text()
    assert 'id="subject-base-house"' in template
    assert 'aria-describedby="subject-base-house-help"' in template
    assert 'horary.js?v=c154-f54c' in template
    assert "addEventListener('change', handleSubjectStateChange)" in script
    assert "Необов’язковий експертний вибір H1–H12" in template
    assert "Для «Інше» спочатку використайте AI-рекомендацію." in template
    assert "ensureSubjectBaseHouseOptions" in script
    assert "ensureSubjectBaseHouseOptions" in script
