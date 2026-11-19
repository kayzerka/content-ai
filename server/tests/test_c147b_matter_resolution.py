from horary_engine.case_database import CaseDatabase
from services.horary.matter_identity import resolve_exam_pass_identity
from test_horary_api import api  # noqa: F401 - shared API fixture


def test_saved_calculation_exposes_identity_contract(api, horary_request):
    client, app = api
    product_client = app.state.case_database.create_client("identity route", "Test", "DE")
    payload = horary_request.model_dump(mode="json")
    payload.update({
        "proposition_type": "EXAM_PASS",
        "client_id": product_client.id,
        "question_understood_at": payload["event"]["datetime"],
        "matter_target_context": {"exam_instance_id": "exam-a"},
    })
    first = client.post("/api/horary/cases/calculate", json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["matter_identity"]["state"] == "NEW_MATTER"
    payload["matter_identity_choice"] = "SAME_UNCHANGED_MATTER"
    second = client.post("/api/horary/cases/calculate", json=payload)
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["matter_identity"]["state"] == "REPEATED_SAME_MATTER"
    assert body["question_status"] == "REPEATED_SAME_MATTER"
    assert body["authoritative_judgment"]["case_id"] == first.json()["case_id"]


def _case(db, client, question="exam matter"):
    return db.create_case(
        client_id=client.id,
        original_question_text=question,
        question_understood_at="2026-10-07T13:09:50+00:00",
        chart_location="test", chart_timezone="UTC", chart_latitude=0,
        chart_longitude=0, chart_datetime="2026-10-07T13:09:50+00:00",
    )


def test_first_repeat_changed_and_pending_are_typed(tmp_path):
    db = CaseDatabase(tmp_path / "matter.sqlite3")
    client = db.create_client("synthetic", "Test", "DE")
    first = _case(db, client)
    a = resolve_exam_pass_identity(db, case_id=first.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a"})
    assert (a.state, a.authority_status) == ("NEW_MATTER", "AUTHORITATIVE")

    repeat = _case(db, client)
    b = resolve_exam_pass_identity(db, case_id=repeat.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a"}, identity_choice="SAME_UNCHANGED_MATTER")
    assert (b.state, b.authority_status, b.prior_authoritative_case_id) == (
        "REPEATED_SAME_MATTER", "NON_AUTHORITATIVE_REPEAT", first.id)

    changed = _case(db, client)
    c = resolve_exam_pass_identity(db, case_id=changed.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a", "attempt": "retake"},
        identity_choice="CHANGED_CIRCUMSTANCES")
    assert (c.state, c.authority_status) == ("CHANGED_CIRCUMSTANCES", "AUTHORITATIVE")
    assert c.matter_id != a.matter_id and c.prior_authoritative_case_id == first.id

    pending = _case(db, client)
    d = resolve_exam_pass_identity(db, case_id=pending.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a"})
    assert (d.state, d.authority_status, d.clarification_required) == (
        "CANNOT_DETERMINE", "PENDING_IDENTITY", True)
    db.close()


def test_different_exam_and_client_do_not_collide(tmp_path):
    db = CaseDatabase(tmp_path / "matter.sqlite3")
    client_a = db.create_client("a", "Test", "DE")
    client_b = db.create_client("b", "Test", "DE")
    first = _case(db, client_a)
    a = resolve_exam_pass_identity(db, case_id=first.id, client_id=client_a.id,
        target_context={"exam_instance_id": "exam-a"})
    different = _case(db, client_a)
    b = resolve_exam_pass_identity(db, case_id=different.id, client_id=client_a.id,
        target_context={"exam_instance_id": "exam-b"}, identity_choice="DIFFERENT_EXAM")
    assert b.state == "NEW_MATTER" and b.matter_id != a.matter_id
    other = _case(db, client_b)
    c = resolve_exam_pass_identity(db, case_id=other.id, client_id=client_b.id,
        target_context={"exam_instance_id": "exam-a"})
    assert c.state == "NEW_MATTER"
    db.close()


def test_not_sure_and_unknown_do_not_create_authority(tmp_path):
    db = CaseDatabase(tmp_path / "matter.sqlite3")
    client = db.create_client("synthetic", "Test", "DE")
    first = _case(db, client)
    resolve_exam_pass_identity(db, case_id=first.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a"})
    pending = _case(db, client)
    d = resolve_exam_pass_identity(db, case_id=pending.id, client_id=client.id,
        target_context={"exam_instance_id": "exam-a"}, identity_choice="NOT_SURE")
    assert d.authority_status == "PENDING_IDENTITY"
    assert db.get_authoritative_case(d.matter_id) is None
    db.close()
