import sqlite3
import pytest

from crm_growth_v3 import (
    init_v3,
    create_token,
    process_callback,
)
from crm_growth_v2 import request_review


CHAT = "123456789"
OTHER_CHAT = "999999999"


def make_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")

    db.execute("""
        CREATE TABLE crm_contacts (
            id TEXT PRIMARY KEY
        )
    """)

    db.execute("""
        CREATE TABLE crm_products (
            id TEXT PRIMARY KEY
        )
    """)

    init_v3(db)

    db.execute(
        "INSERT INTO crm_contacts(id) VALUES(?)",
        ("test-contact",),
    )

    for plan_id in ("approve-plan", "reject-plan"):
        db.execute("""
            INSERT INTO crm_growth_plans_v1 (
                id, contact_id, product_id,
                segment, status, rationale,
                evidence_json, steps_json,
                created_at, updated_at
            )
            VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)
        """, (
            plan_id,
            "test-contact",
            "cold",
            "DRAFT",
            "Isolated test",
            "{}",
            "[]",
            "2026-11-18T00:00:00Z",
            "2026-11-18T00:00:00Z",
        ))

        request_review(db, plan_id)

    db.commit()
    return db


def callback(token, decision, chat=CHAT):
    return {
        "data": f"gr3:{decision}:{token}",
        "message": {"chat": {"id": int(chat)}},
        "from": {"id": 111222333},
    }


def test_growth_v38_full_cycle():
    db = make_db()

    try:
        approve_token = create_token(db, "approve-plan", CHAT)
        reject_token = create_token(db, "reject-plan", CHAT)
        db.commit()

        with pytest.raises(ValueError, match="unauthorized_operator"):
            process_callback(
                db,
                callback(approve_token, "A", OTHER_CHAT),
                CHAT,
            )

        assert process_callback(
            db, callback(approve_token, "A"), CHAT
        )["status"] == "APPROVED"

        assert process_callback(
            db, callback(reject_token, "R"), CHAT
        )["status"] == "REJECTED"

        with pytest.raises(ValueError, match="already_consumed"):
            process_callback(
                db, callback(approve_token, "A"), CHAT
            )

        with pytest.raises(ValueError, match="already_consumed"):
            process_callback(
                db, callback(reject_token, "R"), CHAT
            )

        statuses = {
            row["id"]: row["status"]
            for row in db.execute(
                "SELECT id,status FROM crm_growth_plans_v1"
            )
        }

        assert statuses == {
            "approve-plan": "APPROVED",
            "reject-plan": "REJECTED",
        }

        approvals = db.execute(
            "SELECT COUNT(*) FROM crm_growth_approvals_v2"
        ).fetchone()[0]
        assert approvals == 2

        consumed = db.execute("""
            SELECT COUNT(*)
            FROM crm_growth_planner_tokens_v3
            WHERE consumed_at IS NOT NULL
        """).fetchone()[0]
        assert consumed == 2

        audit = db.execute("""
            SELECT event_type
            FROM crm_growth_audit_v1
            WHERE event_type IN ('APPROVED','REJECTED')
        """).fetchall()

        assert {r["event_type"] for r in audit} == {
            "APPROVED", "REJECTED"
        }

        assert process_callback(
            db,
            {"data": "unrelated:callback"},
            CHAT,
        ) is None

    finally:
        db.close()
