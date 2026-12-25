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
