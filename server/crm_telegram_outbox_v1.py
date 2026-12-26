"""Human-approved CRM Telegram outbox, isolated from existing auto-senders.

Never calls Telegram from create/approve. Sending requires a distinct explicit
operator action, exact approved payload and configured delivery transport.
"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
import hashlib
import json
import sqlite3
import uuid


def init_outbox(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS crm_telegram_outbox (
      id TEXT PRIMARY KEY,
      contact_id TEXT NOT NULL,
      destination_kind TEXT NOT NULL CHECK(destination_kind IN ('bot','business')),
      chat_id TEXT NOT NULL,
      business_connection_id TEXT,
      message_text TEXT NOT NULL,
      message_hash TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','approved','sending','sent','failed','cancelled','unknown')),
      created_by TEXT NOT NULL,
      approved_by TEXT,
      approved_at TEXT,
      sent_at TEXT,
      telegram_message_id TEXT,
      error TEXT,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS crm_telegram_outbox_status
      ON crm_telegram_outbox(status,created_at);
    """)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_draft(db, *, contact_id, destination_kind, chat_id, message_text,
                 created_by, business_connection_id=None):
    if destination_kind not in ("bot", "business"):
        raise ValueError("unsupported destination")
    if not all((contact_id, chat_id, created_by)) or not message_text.strip():
        raise ValueError("missing required draft fields")
    if len(message_text) > 4096:
        raise ValueError("Telegram message exceeds limit")
    if destination_kind == "business" and not business_connection_id:
        raise ValueError("business connection required")
    if destination_kind == "bot" and business_connection_id:
        raise ValueError("unexpected business connection")
    mid = uuid.uuid4().hex
    now = _now()
    with db:
        db.execute("""
          INSERT INTO crm_telegram_outbox(
            id,contact_id,destination_kind,chat_id,business_connection_id,
            message_text,message_hash,status,created_by,created_at,updated_at)
          VALUES(?,?,?,?,?,?,?,'draft',?,?,?)
        """, (mid, contact_id, destination_kind, str(chat_id),
              business_connection_id, message_text, _digest(message_text),
              created_by, now, now))
    return mid


def approve(db, *, draft_id, operator_id, expected_hash):
    if not operator_id or not expected_hash:
        raise ValueError("operator and preview hash required")
    with db:
        changed = db.execute("""
          UPDATE crm_telegram_outbox
          SET status='approved',approved_by=?,approved_at=?,updated_at=?
          WHERE id=? AND status='draft' AND message_hash=?
        """, (operator_id, _now(), _now(), draft_id, expected_hash)).rowcount
    if changed != 1:
        raise ValueError("draft not found, changed or already approved")


def cancel(db, *, draft_id):
    with db:
        changed = db.execute("""
          UPDATE crm_telegram_outbox SET status='cancelled',updated_at=?
          WHERE id=? AND status IN ('draft','approved','failed')
        """, (_now(), draft_id)).rowcount
    if not changed:
        raise ValueError("cannot cancel message in this state")


def _sync_course_step(db, draft_id, status):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_course_outbox_links_v1'").fetchone():
        return
    db.execute("""UPDATE crm_course_delivery_v1 SET status=?
        WHERE (order_id,step) IN (SELECT order_id,step FROM crm_course_outbox_links_v1 WHERE draft_id=?)""",
        ('OUTBOX_' + status.upper(), draft_id))
    if status == 'sent':
        from crm_launch_schedule_v1 import next_lesson
        for (order,) in db.execute("SELECT order_id FROM crm_course_outbox_links_v1 WHERE draft_id=? AND step='WELCOME_GIFT'",(draft_id,)).fetchall():
            db.execute("UPDATE crm_course_delivery_v1 SET due_at=? WHERE step='LESSON_1' AND status='PENDING_APPROVAL' AND order_id=?",
                (next_lesson(db,order,datetime.now(timezone.utc)).isoformat(),order))


def claim_send(db, *, draft_id, operator_id):
    """Claim one approved item for an explicit send request.

    Ambiguous network results become 'unknown', never silently retried.
    """
    if not operator_id:
        raise PermissionError("operator required")
    with db:
        changed = db.execute("""
          UPDATE crm_telegram_outbox SET status='sending',updated_at=?
          WHERE id=? AND status='approved' AND approved_by IS NOT NULL
        """, (_now(), draft_id)).rowcount
        if changed != 1:
            raise ValueError("message is not approved or already claimed")
        row = db.execute(
            "SELECT * FROM crm_telegram_outbox WHERE id=?", (draft_id,)
        ).fetchone()
        _sync_course_step(db, draft_id, 'sending')
    return dict(row)


def finish_send(db, *, draft_id, telegram_message_id=None, error=None,
                uncertain=False):
    status = "unknown" if uncertain else ("sent" if telegram_message_id else "failed")
    with db:
        changed = db.execute("""
          UPDATE crm_telegram_outbox
          SET status=?,telegram_message_id=?,error=?,sent_at=?,updated_at=?
          WHERE id=? AND status='sending'
        """, (status, str(telegram_message_id) if telegram_message_id else None,
              (str(error)[:1000] if error else None),
              _now() if status == "sent" else None, _now(), draft_id)).rowcount
        if changed != 1:
            raise ValueError("message was not in sending state")
        _sync_course_step(db, draft_id, status)
    return status


def build_telegram_payload(item):
    payload = {"chat_id": item["chat_id"], "text": item["message_text"]}
    if item["destination_kind"] == "business":
        if not item.get("business_connection_id"):
            raise ValueError("missing business connection")
        payload["business_connection_id"] = item["business_connection_id"]
    return payload


def list_outbox(db, status=None, limit=100):
    if status is not None and status not in (
        "draft", "approved", "sending", "sent", "failed", "cancelled", "unknown"
    ):
        raise ValueError("invalid status")
    sql = ("SELECT id,contact_id,destination_kind,chat_id,message_text,"
           "message_hash,status,created_by,approved_by,approved_at,sent_at,"
           "telegram_message_id,error,created_at FROM crm_telegram_outbox")
    params = []
    if status:
        sql += " WHERE status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 200)))
    items = [dict(r) for r in db.execute(sql, params).fetchall()]
    from crm_presentation_pdf_v1 import draft_document
    for item in items:
        try:
            document = draft_document(db,item["id"])
            if document:
                item["document"] = document
        except ValueError:
            item["document_error"] = "presentation_pdf_unavailable"
    return items
