"""CRM monitoring and follow-up scheduling; no automatic outbound messaging."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4


def init_monitoring_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS crm_followups (
            id TEXT PRIMARY KEY,
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            due_at TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK(status IN ('open','done','cancelled')),
            created_at TEXT NOT NULL,
            completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS crm_followups_due_idx
            ON crm_followups(status,due_at);
        CREATE TABLE IF NOT EXISTS crm_consents (
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            purpose TEXT NOT NULL,
            granted INTEGER NOT NULL CHECK(granted IN (0,1)),
            evidence TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(contact_id,purpose)
        );
    """)


def schedule_followup(db, *, contact_id, due_at, reason):
    parsed = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone-aware due_at required")
    if not reason.strip():
        raise ValueError("reason required")
    item_id = uuid4().hex
    with db:
        db.execute(
            "INSERT INTO crm_followups(id,contact_id,due_at,reason,created_at) VALUES(?,?,?,?,?)",
            (item_id, contact_id, parsed.astimezone(timezone.utc).isoformat(),
             reason, datetime.now(timezone.utc).isoformat()))
    return item_id


def due_followups(db, now=None, limit=100):
    now = now or datetime.now(timezone.utc)
    return [dict(row) for row in db.execute("""
        SELECT f.id,f.contact_id,f.due_at,f.reason,c.lifecycle,c.display_name
        FROM crm_followups f JOIN crm_contacts c ON c.id=f.contact_id
        WHERE f.status='open' AND f.due_at<=?
        ORDER BY f.due_at ASC LIMIT ?
    """, (now.astimezone(timezone.utc).isoformat(), max(1, min(limit, 500))))]


def mark_followup_done(db, followup_id):
    with db:
        result = db.execute(
            "UPDATE crm_followups SET status='done',completed_at=? "
            "WHERE id=? AND status='open'",
            (datetime.now(timezone.utc).isoformat(), followup_id))
    return result.rowcount == 1


def set_consent(db, *, contact_id, purpose, granted, evidence):
    if purpose not in ("marketing", "birthday", "messaging"):
        raise ValueError("unknown consent purpose")
    if not evidence.strip():
        raise ValueError("consent evidence required")
    with db:
        db.execute("""
            INSERT INTO crm_consents(contact_id,purpose,granted,evidence,updated_at)
            VALUES(?,?,?,?,?)
            ON CONFLICT(contact_id,purpose) DO UPDATE SET
            granted=excluded.granted,evidence=excluded.evidence,
            updated_at=excluded.updated_at
        """, (contact_id, purpose, int(bool(granted)), evidence,
              datetime.now(timezone.utc).isoformat()))


def eligible_birthday_contacts(db, today=None):
    """Read-only selection for future existing-birthday-module bridge."""
    today = today or datetime.now(timezone.utc).date()
    mmdd = today.strftime("%m-%d")
    return [dict(row) for row in db.execute("""
        SELECT c.id,c.display_name,c.birthday
        FROM crm_contacts c JOIN crm_consents s ON s.contact_id=c.id
        WHERE c.lifecycle='warm' AND c.birthday IS NOT NULL
          AND substr(c.birthday,6,5)=?
          AND s.purpose='birthday' AND s.granted=1
    """, (mmdd,))]
