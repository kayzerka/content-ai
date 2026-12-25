"""Provider-verified inbound to durable CRM graph sessions.

Call ONLY after the existing Telegram/Instagram webhook signature or bot-update
authentication has succeeded. This module never trusts a user-supplied CRM
contact ID, classifies eligible local AI branches, and never sends outbound messages.
"""
import json
from datetime import datetime, timezone

from crm_campaign_graph_engine_v1 import compile_graph, transition, node_status
from crm_campaign_graph_sessions_v1 import _schema
from crm_graph_takeover_v1 import hold_if_specialist, blocked


def accept_verified_inbound(connect, *, channel, provider_sender_id, provider_event_id,
                            verified_by_adapter=False, message_text=None):
    if verified_by_adapter is not True:
        raise PermissionError("authenticated_provider_adapter_required")
    if channel not in ("telegram", "instagram"):
        raise ValueError("unsupported_channel")
    sender = str(provider_sender_id or "").strip()
    event_id = str(provider_event_id or "").strip()
    if not sender or not event_id or len(event_id) > 180:
        raise ValueError("provider_identity_and_event_id_required")
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        _schema(db)
        if channel == "instagram":
            rows = db.execute(
                "SELECT DISTINCT contact_id FROM crm_identities "
                "WHERE lower(platform) LIKE 'instagram%' AND external_id=?",
                (sender,)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT DISTINCT contact_id FROM crm_telegram_bindings "
                "WHERE chat_id=? AND destination_kind='bot' "
                "AND business_connection_id=''",
                (sender,)
            ).fetchall()
        if len(rows) != 1:
            db.commit()
            return {"status": "identity_missing_or_ambiguous", "advanced": 0}
        contact_id = str(rows[0]["contact_id"])
        sessions = db.execute(
            "SELECT * FROM crm_campaign_graph_sessions_v1 "
            "WHERE contact_id=? AND channel=?",
            (contact_id, channel)
        ).fetchall()
        owned = blocked(db, contact_id, channel) or any(row['status'] != 'completed' for row in sessions)
        db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_inbound_messages_v1(
            contact_id TEXT NOT NULL, channel TEXT NOT NULL, event_id TEXT NOT NULL,
            message_text TEXT NOT NULL, received_at TEXT NOT NULL,
            PRIMARY KEY(contact_id,channel,event_id))""")
        if owned and isinstance(message_text,str) and message_text.strip():
            db.execute("INSERT OR IGNORE INTO crm_graph_inbound_messages_v1 VALUES (?,?,?,?,?)",
                (contact_id,channel,event_id,message_text[:8000],datetime.now(timezone.utc).isoformat()))
        advanced = 0
        duplicates = 0
        for session in sessions:
            if blocked(db, contact_id, channel):
                break
            cid = session["campaign_id"]
            existing = db.execute(
                "SELECT 1 FROM crm_campaign_graph_events_v1 "
                "WHERE campaign_id=? AND contact_id=? AND channel=? AND event_id=?",
                (cid, contact_id, channel, event_id)
            ).fetchone()
            if existing:
                duplicates += 1
                continue
            if session["status"] != "waiting_for_verified_inbound":
                continue
            compiled = compile_graph(json.loads(session["graph_json"]))
            outcome = transition(compiled, session["node_id"], "verified_inbound")
            if outcome["status"] != "advance":
                continue
            target = outcome["next_node"]
            status = node_status(compiled, target)
            hold_if_specialist(db, contact_id, channel, compiled["nodes"][target]["kind"])
            stamp = datetime.now(timezone.utc).isoformat()
            db.execute(
                "UPDATE crm_campaign_graph_sessions_v1 "
                "SET node_id=?,status=?,"
                "revision=revision+1,updated_at=? "
                "WHERE campaign_id=? AND contact_id=? AND channel=?",
                (target, status, stamp, cid, contact_id, channel)
            )
            db.execute(
                "INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",
                (cid, contact_id, channel, event_id, "verified_inbound",
                 session["node_id"], target, stamp)
            )
            advanced += 1
        db.commit()
        if isinstance(message_text, str) and message_text.strip():
            classified = classify_inbound_local(connect, contact_id, channel, event_id, message_text[:8000])
            advanced += classified
        return {"status": "processed", "advanced": advanced, "duplicates": duplicates,
                "contact_id": contact_id, "outbound": False, "graph_owned": owned or bool(duplicates)}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def classify_inbound_local(connect, contact_id, channel, event_id, message):
    """Claim each verified event before model I/O; no implicit external API."""
    from crm_graph_ai_router_v1 import classify_branch
    db = connect()
    jobs = []
    try:
        db.execute("BEGIN IMMEDIATE")
        if blocked(db,contact_id,channel):
            return 0
        db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_inbound_ai_claims_v1(
            campaign_id TEXT,contact_id TEXT,channel TEXT,event_id TEXT,
            PRIMARY KEY(campaign_id,contact_id,channel,event_id))""")
        for session in db.execute("SELECT * FROM crm_campaign_graph_sessions_v1 WHERE contact_id=? AND channel=?",(contact_id,channel)).fetchall():
            if session["status"].startswith("paused:") or session["status"] == "completed":
                continue
            compiled = compile_graph(json.loads(session["graph_json"]))
            node = compiled["nodes"][session["node_id"]]
            cfg = node.get("config",{})
            if node["kind"] != "branch" or cfg.get("ai_mode") not in ("auto","hybrid"):
                continue
            if cfg.get("ai_provider") != "local":
                continue
            cid = session["campaign_id"]
            if db.execute("INSERT OR IGNORE INTO crm_graph_inbound_ai_claims_v1 VALUES (?,?,?,?)",(cid,contact_id,channel,event_id)).rowcount:
                jobs.append((dict(session),compiled,node))
        db.commit()
    finally:
        db.close()
    advanced = 0
    for session,compiled,node in jobs:
        cid = session["campaign_id"]
        db = connect()
        try:
            if blocked(db,contact_id,channel):
                break
        finally:
            db.close()
        try:
            result = classify_branch(node,message,[e["label"] for e in compiled["outgoing"][session["node_id"]]])
        except (ValueError,RuntimeError):
            continue
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM crm_campaign_graph_sessions_v1 WHERE campaign_id=? AND contact_id=? AND channel=?",(cid,contact_id,channel)).fetchone()
            if not current or current["revision"] != session["revision"] or blocked(db,contact_id,channel):
                db.rollback()
                continue
            outcome = transition(compiled,session["node_id"],"operator_classification",approved=True,branch_label=result["branch_label"])
            if outcome["status"] != "advance":
                db.rollback()
                continue
            target = outcome["next_node"]
            stamp = datetime.now(timezone.utc).isoformat()
            hold_if_specialist(db,contact_id,channel,compiled["nodes"][target]["kind"])
            db.execute("UPDATE crm_campaign_graph_sessions_v1 SET node_id=?,status=?,revision=revision+1,updated_at=? WHERE campaign_id=? AND contact_id=? AND channel=?",(target,node_status(compiled,target),stamp,cid,contact_id,channel))
            db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",(cid,contact_id,channel,"inbound-ai:"+event_id,"ai_classification",session["node_id"],target,stamp))
            db.commit()
            advanced += 1
        finally:
            db.close()
    return advanced
