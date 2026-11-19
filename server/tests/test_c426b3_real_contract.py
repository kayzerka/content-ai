"""Real FastAPI contract matrix built from the current horary.js payload shape."""
from test_horary_api import api


def _base(request, question):
    payload = request.model_dump(mode="json")
    payload.update({
        "question": question, "questioner_perspective": "ASTROLOGER_IS_QUERENT",
        "client_name": "Особистий хорар", "client_city": "Не вказано", "client_country": "Не вказано",
        "question_channel": "OTHER", "is_first_asking_this_question": "UNKNOWN",
        "chart_time_source": "SERVER_NOW", "question_understood_at": None,
        "chart_input_country": "Німеччина", "chart_input_place": "Wesel",
        "horizon_mode": "NONE", "horizon_amount": None, "horizon_unit": None, "horizon_deadline": None,
        "lilly_timing_inputs": [], "frawley_timing_inputs": [],
        "event": {**payload["event"], "location_name": "Wesel, Deutschland"},
        "house": {"mode": "RADICAL", "radical_house": 2},
    })
    return payload


def test_real_frontend_payload_matrix_persists_and_reloads(api, horary_request):
    client, _ = api
    spouse = {
        "schema_version": "SUBJECT_PERSPECTIVE_V1", "questioner_perspective": "ASTROLOGER_IS_QUERENT",
        "querent_role": "ASTROLOGER", "querent_name": "Oleksii", "querent_base_house": 1,
        "subject_name": "Daria", "relationship": "SPOUSE", "subject_base_house": 7,
        "base_house_source": "RELATIONSHIP_POLICY", "source": "EXPLICIT_ASTROLOGER_SELECTION",
        "accepted": True, "explicit": True, "reason": "Explicit spouse selection",
        "provenance": "HORARY_ENGINE_DOCTRINE_V2_SECTION_17",
    }
    cases = [
        ("A", _base(horary_request, "Чи отримаю я цю роботу?")),
        ("B", {**_base(horary_request, "Коли я почну заробляти онлайн?"), "questioner_perspective": "CLIENT_IS_QUERENT"}),
        ("C", _base(horary_request, "Коли я почну заробляти онлайн?")),
        ("D", {**_base(horary_request, "Коли Дарія почне заробляти онлайн?"), "subject_perspective": spouse, "house": {"mode": "TURNED", "reference_house": 7, "turned_house_number": 2}}),
        ("E", {**_base(horary_request, "Чи отримаю я цю роботу?"), "house": {"mode": "RADICAL", "radical_house": 10}}),
        ("F", {**_base(horary_request, "Коли дружина знайде роботу?"), "subject_perspective": spouse, "house": {"mode": "TURNED", "reference_house": 7, "turned_house_number": 10}}),
        ("G", {**_base(horary_request, "Чи отримаю я цю роботу?"), "house_selection_source": "AI_RECOMMENDED_ACCEPTED", "house_assistant_version": "HORARY_HOUSE_ASSISTANT_PROMPT_V1", "house_recommendation_hash": "a" * 64}),
        ("H", _base(horary_request, "Чи отримаю я цю роботу?")),
        ("I", {**_base(horary_request, "Чи отримаю я гроші протягом трьох днів?"), "horizon_mode": "RELATIVE", "horizon_amount": 3, "horizon_unit": "DAY"}),
        ("J", {**_base(horary_request, "Чи отримаю я гроші до кінця року?"), "horizon_mode": "DEADLINE", "horizon_deadline": "2026-12-31T22:59:59+00:00"}),
        ("K", {**_base(horary_request, "Коли я почну заробляти у 2027 році?"), "horizon_mode": "DEADLINE", "horizon_deadline": "2027-12-31T22:59:59+00:00"}),
        ("L", _base(horary_request, "Коли я почну заробляти онлайн?")),
    ]
    timing = [{"route_id": "DIRECT-TEST", "matter_scale": "MEDIUM", "selected_unit": "DAYS", "selected_range": [], "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "Human judgment", "doctrine_version": "HORAR_LILLY_TIMING_DOCTRINE_V1"}]
    frawley = [{"route_id": "DIRECT-TEST", "applying_planet": "Mercury", "applying_planet_source": "ASTROLOGER_JUDGMENT", "applying_planet_accepted": True, "applying_planet_reason": "Human judgment", "candidate_unit_range": {"short_unit": "DAYS", "middle_unit": "WEEKS", "long_unit": "MONTHS", "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "Human judgment", "doctrine_version": "HORAR_FRAWLEY_TIMING_DOCTRINE_V1"}, "volition": {"state": "HAS_POWER_AND_WILL", "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "Human judgment", "reception_evidence": []}}]
    cases.append(("M", {**_base(horary_request, "Коли я почну заробляти онлайн?"), "lilly_timing_inputs": timing, "frawley_timing_inputs": frawley}))

    results = {}
    for case_id, payload in cases:
        response = client.post("/api/horary/cases/calculate", json=payload)
        assert response.status_code == 200, f"{case_id}: {response.text}"
        body = response.json()
        assert body["status"] == "SAVED_CALCULATION"
        assert len(body["analysis"]["analysis_sha256"]) == 64
        detail = client.get(f"/api/horary/cases/{body['case_id']}")
        assert detail.status_code == 200
        results[case_id] = body
    # The canonical identifier returned by calculation is the reload identifier.
    analysis_hash = results["K"]["analysis"]["analysis_sha256"]
    reopened = client.get(f"/api/horary/analyses/{analysis_hash}")
    assert reopened.status_code == 200
    assert reopened.json()["analysis_sha256"] == analysis_hash
