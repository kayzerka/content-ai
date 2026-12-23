"""Explicit, audited CRM ↔ Telegram chat binding.

Read-only inspection of Content AI's existing chat registry; never copies
messages, never infers identities from names or usernames.
"""
from __future__ import annotations
import sqlite3
from datetime import datetime, timezone


def init_bindings(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS crm_telegram_bindings (
      contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
      destination_kind TEXT NOT NULL CHECK(destination_kind IN ('bot','business')),
      chat_id TEXT NOT NULL,
      business_connection_id TEXT NOT NULL DEFAULT '',
      confirmed_by TEXT NOT NULL,
      evidence TEXT NOT NULL,
      confirmed_at TEXT NOT NULL,
      PRIMARY KEY(destination_kind,chat_id,business_connection_id),
      UNIQUE(contact_id,destination_kind,business_connection_id)
    );
    """)


def bind_chat(db, *, contact_id: str, destination_kind: str, chat_id: str,
              confirmed_by: str, evidence: str, business_connection_id: str = ""):
    if destination_kind not in ("bot", "business"):
        raise ValueError("invalid destination")
    if not all((contact_id, chat_id, confirmed_by, evidence)):
        raise ValueError("explicit binding and evidence required")
    if destination_kind == "business" and not business_connection_id:
        raise ValueError("business connection required")
    if destination_kind == "bot" and business_connection_id:
        raise ValueError("bot cannot have business connection")
    with db:
        if not db.execute("SELECT 1 FROM crm_contacts WHERE id=?",
                          (contact_id,)).fetchone():
            raise ValueError("unknown CRM contact")
        existing = db.execute("""
            SELECT contact_id FROM crm_telegram_bindings
            WHERE destination_kind=? AND chat_id=? AND business_connection_id=?
        """, (destination_kind, chat_id, business_connection_id)).fetchone()
        if existing and existing["contact_id"] != contact_id:
            raise ValueError("chat already bound to another contact")
        db.execute("""
            INSERT INTO crm_telegram_bindings
              (contact_id,destination_kind,chat_id,business_connection_id,
               confirmed_by,evidence,confirmed_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(destination_kind,chat_id,business_connection_id)
            DO UPDATE SET confirmed_by=excluded.confirmed_by,
                          evidence=excluded.evidence,confirmed_at=excluded.confirmed_at
        """, (contact_id, destination_kind, chat_id, business_connection_id,
              confirmed_by, evidence[:500], datetime.now(timezone.utc).isoformat()))
        if destination_kind == 'bot':
            from crm_course_delivery_v1 import plan_contact_orders
            plan_contact_orders(db, contact_id)


def ensure_bound(db, *, contact_id, destination_kind, chat_id,
                 business_connection_id=""):
    row = db.execute("""
        SELECT 1 FROM crm_telegram_bindings
        WHERE contact_id=? AND destination_kind=? AND chat_id=?
          AND business_connection_id=?
    """, (contact_id, destination_kind, str(chat_id),
          business_connection_id or "")).fetchone()
    if not row:
        raise PermissionError("Telegram destination is not verified for this contact")


def read_existing_chats(registry_db_path: str, limit=100):
    """Read Content AI's telegram_chats table without altering its database."""
    uri = "file:" + __import__("pathlib").Path(registry_db_path).resolve().as_posix() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=3)
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute("""
            SELECT chat_id,type,title,username,role,enabled
            FROM telegram_chats ORDER BY title LIMIT ?
        """, (max(1, min(int(limit), 200)),)).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()
