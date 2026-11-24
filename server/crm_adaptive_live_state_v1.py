"""Durable live dialogue state. No network dispatch or booking on import."""
import json
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent / "data" / "crm_adaptive_live.sqlite3"

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS sessions(
        run_id TEXT NOT NULL, recipient TEXT NOT NULL, node_id TEXT NOT NULL,
        history TEXT NOT NULL DEFAULT '[]', state TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'active', PRIMARY KEY(run_id,recipient))""")
    c.execute("""CREATE TABLE IF NOT EXISTS turns(
        run_id TEXT NOT NULL, recipient TEXT NOT NULL, inbound_id TEXT NOT NULL,
        status TEXT NOT NULL, result TEXT, PRIMARY KEY(run_id,recipient,inbound_id))""")
    c.commit()
    return c

def claim(c, run_id, recipient, inbound_id):
    if not inbound_id:
        raise ValueError("inbound_id_required")
    with c:
        c.execute("BEGIN IMMEDIATE")
        session = c.execute("SELECT * FROM sessions WHERE run_id=? AND recipient=?", (run_id,recipient)).fetchone()
        if not session or session["status"] != "active":
            return None
        if c.execute("SELECT 1 FROM turns WHERE run_id=? AND recipient=? AND status IN ('claimed','drafted','unknown')", (run_id,recipient)).fetchone():
            return None
        n = c.execute("INSERT OR IGNORE INTO turns VALUES (?,?,?,'claimed',NULL)", (run_id,recipient,inbound_id)).rowcount
        return dict(session) if n else None

def draft(c, crm_db, campaign_id, run_id, recipient, inbound_id, message):
    from crm_campaign_funnel_integration_v1 import AdaptiveSandboxInput, adaptive_live_draft
    session = claim(c, run_id, recipient, inbound_id)
    if session is None:
        return None
    try:
        body = AdaptiveSandboxInput(node_id=session["node_id"], message=message,
            history=json.loads(session["history"])[-40:], conversation_state=json.loads(session["state"]))
        result = adaptive_live_draft(crm_db, campaign_id, body)
        result["inbound_text"] = message
        with c:
            c.execute("UPDATE turns SET status='drafted',result=? WHERE run_id=? AND recipient=? AND inbound_id=? AND status='claimed'",
                (json.dumps(result,ensure_ascii=False),run_id,recipient,inbound_id))
        return result
    except Exception:
        with c:
            c.execute("UPDATE turns SET status='unknown' WHERE run_id=? AND recipient=? AND inbound_id=?", (run_id,recipient,inbound_id))
        raise

def settle(c, run_id, recipient, inbound_id, *, accepted):
    """Only call accepted after confirmed transport delivery or intentional stop."""
    with c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT result FROM turns WHERE run_id=? AND recipient=? AND inbound_id=? AND status='drafted'", (run_id,recipient,inbound_id)).fetchone()
        if not row:
            return False
        if not accepted:
            c.execute("UPDATE turns SET status='unknown' WHERE run_id=? AND recipient=? AND inbound_id=?", (run_id,recipient,inbound_id))
            return False
        result = json.loads(row["result"])
        session = c.execute("SELECT * FROM sessions WHERE run_id=? AND recipient=?", (run_id,recipient)).fetchone()
        history = json.loads(session["history"])
        history.append({"role":"client","text":result["inbound_text"]})
        if result.get("response_draft"):
            history.append({"role":"assistant","text":result["response_draft"]})
        status = result["action"] if result["action"] in {"stop","handoff"} else "active"
        c.execute("UPDATE sessions SET node_id=?,history=?,state=?,status=? WHERE run_id=? AND recipient=?",
            (result.get("next_node_id") or session["node_id"],json.dumps(history[-40:],ensure_ascii=False),json.dumps(result.get("conversation_state",{}),ensure_ascii=False),status,run_id,recipient))
        c.execute("UPDATE turns SET status='settled' WHERE run_id=? AND recipient=? AND inbound_id=?", (run_id,recipient,inbound_id))
        return True
