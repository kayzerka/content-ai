"""Provider-verified inbound to durable CRM graph sessions.

Call ONLY after the existing Telegram/Instagram webhook signature or bot-update
authentication has succeeded. This module never trusts a user-supplied CRM
contact ID, never classifies reply text, and never sends outbound messages.
"""
import json
from datetime import datetime, timezone

from crm_campaign_graph_engine_v1 import compile_graph, transition, node_status
from crm_campaign_graph_sessions_v1 import _schema
from crm_graph_takeover_v1 import hold_if_specialist


def accept_verified_inbound(connect, *, channel, provider_sender_id, provider_event_id,
                            verified_by_adapter=False):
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
        advanced = 0
        duplicates = 0
        for session in sessions:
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
        return {"status": "processed", "advanced": advanced, "duplicates": duplicates,
                "contact_id": contact_id, "outbound": False}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
