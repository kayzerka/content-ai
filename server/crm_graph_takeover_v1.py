"""Persistent contact/channel takeover; caller owns write transaction."""
import os
import sqlite3
from pathlib import Path

def hold_if_specialist(db, contact_id, channel, kind):
    if kind not in ("human_handoff", "manual_sale"):
        return
    db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_takeover_v1(
        contact_id TEXT NOT NULL, channel TEXT NOT NULL,
        PRIMARY KEY(contact_id, channel))""")
    db.execute("INSERT OR IGNORE INTO crm_graph_takeover_v1 VALUES (?,?)",
               (str(contact_id), channel))

def blocked(db, contact_id, channel):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_graph_takeover_v1'").fetchone():
        return False
    return bool(db.execute("SELECT 1 FROM crm_graph_takeover_v1 WHERE contact_id=? AND channel=?",
                           (str(contact_id), channel)).fetchone())

def require_instagram_automation(recipient):
    path = Path(os.getenv("CRM_DB_PATH", str(Path(__file__).resolve().parent / "data/crm_v1.sqlite")))
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        rows = db.execute("SELECT DISTINCT contact_id FROM crm_identities WHERE platform='instagram' AND external_id=?", (str(recipient),)).fetchall()
        if len(rows) != 1 or blocked(db, rows[0][0], "instagram"):
            raise PermissionError("specialist_takeover_or_identity_unverified")

def require_telegram_automation(chat):
    path = Path(os.getenv("CRM_DB_PATH", str(Path(__file__).resolve().parent / "data/crm_v1.sqlite")))
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        rows = db.execute("SELECT DISTINCT contact_id FROM crm_telegram_bindings WHERE chat_id=? AND destination_kind='bot' AND business_connection_id=''", (str(chat),)).fetchall()
        if len(rows) != 1 or blocked(db, rows[0][0], "telegram"):
            raise PermissionError("specialist_takeover_or_identity_unverified")

def automation_allowed(channel, recipient):
    try:
        if channel == "instagram":
            require_instagram_automation(recipient)
        elif channel == "telegram":
            require_telegram_automation(recipient)
        else:
            return False
        return True
    except (PermissionError, sqlite3.Error):
        return False

def release(db, contact_id, channel):
    """Explicit operator action only; caller owns immediate transaction."""
    active = db.execute("""SELECT 1 FROM crm_campaign_graph_sessions_v1
        WHERE contact_id=? AND channel=? AND status IN
        ('awaiting_specialist','paused:awaiting_specialist') LIMIT 1""",
        (str(contact_id), channel)).fetchone()
    if active:
        raise ValueError("specialist_stage_still_active")
    if not blocked(db, contact_id, channel):
        return False
    return bool(db.execute("DELETE FROM crm_graph_takeover_v1 WHERE contact_id=? AND channel=?",
                           (str(contact_id), channel)).rowcount)
