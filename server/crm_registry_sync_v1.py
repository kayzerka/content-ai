"""Idempotent read-only Telegram registry -> CRM lead intake.

This imports *bot-known private chats*, NOT personal Telegram account DMs.
No outbound, no marketing consent, no chat binding, no message bodies.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from crm_core_v1 import ingest_lead

def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_registry_sync_runs (
      id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
      scanned INTEGER NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL,
      skipped INTEGER NOT NULL, finished_at TEXT NOT NULL
    )""")

def sync_registry(db, registry_path: str):
    path = Path(registry_path).expanduser().resolve()
    if not path.is_file():
        raise ValueError("Telegram registry does not exist")
    # sqlite read-only connection; never alter source database.
    src = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    src.row_factory = sqlite3.Row
    try:
        rows = src.execute("""SELECT chat_id,type,title,username,first_name,last_name,
                                     role,enabled
                              FROM telegram_chats""").fetchall()
    except sqlite3.Error as exc:
        raise ValueError("Cannot read telegram_chats schema") from exc
    finally:
        src.close()
    _schema(db)
    created=updated=skipped=0
    for r in rows:
        cid=str(r["chat_id"] or "").strip()
        role=str(r["role"] or "")
        # Exclude channels, groups, internal planner and known non-client roles.
        if r["type"] != "private" or not cid or role == "internal_planner":
            skipped += 1
            continue
        display=(" ".join(filter(None,[r["first_name"],r["last_name"]])).strip()
                 or r["title"] or r["username"] or "")
        platform="telegram_bot"
        existing=db.execute("SELECT contact_id FROM crm_identities WHERE platform=? AND external_id=?",
                            (platform,cid)).fetchone()
        # Idempotent event, one event per chat ID; does not imply marketing consent.
        contact_id=ingest_lead(db,platform=platform,external_id=cid,
                               event_id="registry-private:"+cid,
                               display_name=str(display)[:200],event_type="bot_chat_seen")
        if existing:
            updated += 1
            if display:
                with db:
                    db.execute("""UPDATE crm_contacts SET display_name=?,updated_at=?
                                  WHERE id=? AND (display_name='' OR display_name=?)""",
                               (str(display)[:200],datetime.now(timezone.utc).isoformat(),
                                contact_id,str(display)[:200]))
        else:
            created += 1
    now=datetime.now(timezone.utc).isoformat()
    with db:
        db.execute("""INSERT INTO crm_registry_sync_runs
                      (source,scanned,created,updated,skipped,finished_at)
                      VALUES(?,?,?,?,?,?)""",
                   ("telegram_registry",len(rows),created,updated,skipped,now))
    return {"source":"telegram_registry","scanned":len(rows),"created":created,
            "existing":updated,"skipped":skipped,"finished_at":now,
            "outbound_sent":0,"marketing_consent_inferred":False,
            "scope":"existing_bot_private_chats_only"}

def registry_status(db):
    _schema(db)
    row=db.execute("SELECT * FROM crm_registry_sync_runs ORDER BY id DESC LIMIT 1").fetchone()
    return {"last_run":dict(row) if row else None,
            "scope":"existing_bot_private_chats_only",
            "personal_account_monitoring":False,"outbound_sent":0}
