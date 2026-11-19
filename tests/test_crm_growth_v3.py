import sqlite3
import pytest
from crm_growth_v3 import init_v3, create_token, consume, process_callback


def test_token_is_one_time_and_chat_bound():
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    # Minimal existing V1 schema for V2 transitions, no customer data.
    db.execute('CREATE TABLE crm_growth_plans_v1 (id TEXT PRIMARY KEY,status TEXT,updated_at TEXT)')
    db.execute('CREATE TABLE crm_growth_audit_v1 (id TEXT,plan_id TEXT,event_type TEXT,detail_json TEXT,created_at TEXT)')
    # V2 init calls V1 init; it expects actual CRM schema; use existing connect.
    from crm_core_v1 import connect
    db.close();db=connect(':memory:');db.row_factory=sqlite3.Row
    from crm_context_memory_v1 import init as init_memory
    init_memory(db)
    init_v3(db)
    from crm_core_v1 import ingest_lead
    contact_id = ingest_lead(
        db,
        platform="telegram",
        external_id="growth-v3-test-contact",
        event_id="growth-v3-test-event",
        display_name="Test Contact",
    )
    columns = db.execute(
        "PRAGMA table_info(crm_growth_plans_v1)"
    ).fetchall()

    values = {
        "id": "p1",
        "contact_id": contact_id,
        "status": "PENDING_APPROVAL",
        "segment": "warm",
        "updated_at": "2026-11-18T15:00:00Z",
        "created_at": "2026-11-18T15:00:00Z",
            'rationale': 'Test plan for approval workflow',
            'evidence_json': '[]',
            'steps_json': '[]',
    }

    required = [
        row["name"] for row in columns
        if row["notnull"] and row["dflt_value"] is None
        and row["pk"] == 0
    ]

    missing = [name for name in required if name not in values]
    if missing:
        raise AssertionError(
            "TEST_FIXTURE_MISSING_REQUIRED_COLUMNS: " + repr(missing)
        )

    names = [row["name"] for row in columns if row["name"] in values]
    placeholders = ",".join("?" for _ in names)
    sql = (
        "INSERT INTO crm_growth_plans_v1 ("
        + ",".join(names)
        + ") VALUES (" + placeholders + ")"
    )
    db.execute(sql, [values[name] for name in names])
    token=create_token(db,'p1','123')
    with pytest.raises(ValueError,match='unauthorized_operator'):
        consume(db,token,'APPROVE','999')
    result=consume(db,token,'APPROVE','123')
    assert result['status']=='APPROVED'
    with pytest.raises(ValueError,match='already_consumed'):
        consume(db,token,'APPROVE','123')
    assert process_callback(db,{'data':'unrelated'},'123') is None
    db.close()
