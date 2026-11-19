"""Form-first identity contract regressions (C154)."""

from services.horary.house_assistant import deterministic_recommendation
from test_house_clarification import api


def _form_subject(*, relationship="OTHER", resolved=True, name="Путін"):
    return {
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "querent_role": "CLIENT",
        "subject_name": name,
        "relationship": relationship,
        "subject_base_house": None,
        "source": "EXPLICIT_ASTROLOGER_SELECTION",
        "explicit": True,
        "accepted": False,
        "perspective_resolved": resolved,
        "reason": "Form values are authoritative.",
    }


def test_prefilled_form_identity_does_not_reopen_identity_clarification(api):
    client, _ = api
    response = client.post("/api/horary/house-assistant", json={
        "question": "Коли помре Путін?",
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "OTHER_PERSON",
        "subject_perspective": _form_subject(),
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["semantic_status"] == "HOUSE_DOCTRINE_UNRESOLVED"
    assert body["subject_perspective"]["subject_name"] == "Путін"
    assert body["subject_perspective"]["relationship"] == "OTHER"
    assert body["resulting_radical_house"] is None
    assert body.get("clarification") is None
    assert "PERSPECTIVE_REQUIRED" not in body["reason_codes"]


def test_form_identity_without_relationship_remains_doctrinally_unresolved():
    # This mirrors the browser's prefilled form before the relationship select
    # is chosen. Identity is known; a house is not inferred from the name.
    from services.horary.models import SubjectPerspective

    subject = SubjectPerspective(**_form_subject(relationship="OTHER"))
    rec = deterministic_recommendation(
        "Коли помре Путін?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        subject_perspective=subject,
    )
    assert rec.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
    assert rec.resulting_radical_house is None
    assert "PERSPECTIVE_REQUIRED" not in rec.reason_codes


def test_frontend_serializes_form_identity_as_resolved_other_subject():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "static/js/horary.js").read_text()
    assert "perspective_resolved: Boolean(role !== 'UNRESOLVED' && subjectName)" in source
    assert "relationship: relationship || (subjectName ? 'OTHER' : null)" in source
    assert "subject_perspective: subjectPerspective()" in source
