"""C154-F55: manual house selection must expose Engine diagnostics."""

from test_c154_f45_semantic_judgment_pipeline import _apply_payload
from test_house_clarification import api
from services.horary.models import SubjectPerspective


def test_manual_named_person_house_reaches_engine_diagnostics(api):
    client, _ = api
    subject = SubjectPerspective(
        questioner_perspective="CLIENT_IS_QUERENT",
        querent_role="CLIENT",
        subject_name="Путін",
        relationship="OTHER",
        subject_base_house=7,
        base_house_source="EXPLICIT_BASE_HOUSE",
        source="EXPLICIT_ASTROLOGER_SELECTION",
        accepted=True,
        perspective_resolved=True,
        reason="manual house selection",
    )
    payload = _apply_payload()
    payload.update({
        "subject_perspective": subject.model_dump(mode="json"),
        "subject_mode": "OTHER_PERSON",
        "house": {"mode": "TURNED", "reference_house": 7, "turned_house_number": 8},
        "house_selection_source": "MANUAL",
        # A manual edit must not retain an old unresolved House Assistant record.
        "semantic_metadata": {},
        "proposition_type": None,
        "event": {
            "datetime": "2026-10-09T18:50:33.833180+02:00",
            "timezone": "Europe/Berlin",
            "latitude": 51.7559549,
            "longitude": 11.462134,
        },
        "question_understood_at": "2026-10-09T18:50:33.833180+02:00",
    })
    response = client.post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]
    assert analysis["chart_calculation"] == "SUCCESS"
    assert analysis["house_resolution"]["radical_house"] == 2
    assert set((analysis.get("significators") or {})) >= {"querent", "quesited"}
    assert analysis["perfection_summary"]["status"] == "NO_VERIFIED_PERFECTION"
    assert analysis["final_judgment"]["status"] == "INDETERMINATE"
    assert analysis["timing_answer"]["status"] == "TIMING_NOT_ELIGIBLE"
