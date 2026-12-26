"""Fair, opt-in scheduler for approved Telegram graph visits.

The attempt timestamp is a scheduling hint, not a delivery receipt. The outbox
claim remains the single atomic send reservation. No ambiguous send is retried.
"""
import hashlib
import logging
import os
import time

from fastapi import HTTPException
from crm_graph_takeover_v1 import blocked

log = logging.getLogger(__name__)
BATCH_SIZE = 20
INTERVAL_SECONDS = 60


def enabled():
    return (os.getenv("CRM_GRAPH_AUTO_DELIVERY_ENABLED") == "1"
            and os.getenv("CRM_CLIENT_SEND_ENABLED") == "1")


def require_permission(db, campaign_id, contact_id, session):
    if not enabled():
        raise HTTPException(403, "graph_delivery_not_enabled")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_graph_delivery_permissions_v1'").fetchone():
        raise HTTPException(403, "delivery_permission_required")
    permission = db.execute("""SELECT graph_hash FROM crm_graph_delivery_permissions_v1
        WHERE campaign_id=? AND contact_id=?""", (campaign_id, contact_id)).fetchone()
    if not permission or permission[0] != hashlib.sha256(session["graph_json"].encode()).hexdigest():
        raise HTTPException(403, "delivery_permission_missing_or_stale")


def validate_claim(db, *, campaign_id, contact_id, revision, draft_id, automatic):
    """Run inside the SAME immediate transaction as the outbox claim."""
    from crm_campaign_graph_sessions_v1 import delivery_visit_revision
    from crm_campaign_graph_engine_v1 import compile_graph, delivery_text, delivery_document
    from crm_presentation_pdf_v1 import draft_document, payload_hash
    import json

    if not db.in_transaction:
        raise RuntimeError("graph claim requires transaction")
    row = db.execute("""SELECT * FROM crm_campaign_graph_sessions_v1
        WHERE campaign_id=? AND contact_id=? AND channel='telegram'""",
        (campaign_id, contact_id)).fetchone()
    if not row or row["revision"] != revision or row["status"] != "awaiting_operator_approval":
        raise HTTPException(409, "graph_session_changed_or_not_deliverable")
    if blocked(db, contact_id, "telegram"):
        raise HTTPException(409, "specialist_takeover_active")
    if automatic:
        require_permission(db, campaign_id, contact_id, row)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_memory_facts'").fetchone() and db.execute(
            "SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'", (contact_id,)).fetchone():
        raise HTTPException(403, "contact_opted_out")
    events = db.execute("""SELECT event_type,node_before,node_after
        FROM crm_campaign_graph_events_v1 WHERE campaign_id=? AND contact_id=?
        AND channel='telegram' ORDER BY rowid DESC""", (campaign_id, contact_id)).fetchall()
    visit = delivery_visit_revision(revision, events)
    drafts = db.execute("""SELECT draft_id FROM crm_graph_telegram_drafts_v1
        WHERE campaign_id=? AND contact_id=? AND channel='telegram'
        AND revision BETWEEN ? AND ?""", (campaign_id, contact_id, visit, revision)).fetchall()
    if len(drafts) != 1 or drafts[0][0] != draft_id:
        raise HTTPException(409, "graph_delivery_draft_not_current")
    node = compile_graph(json.loads(row["graph_json"]))["nodes"][row["node_id"]]
    message = delivery_text(node)
    document = delivery_document(node)
    try:
        stored_document = draft_document(db,draft_id)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    draft = db.execute("SELECT * FROM crm_telegram_outbox WHERE id=?", (draft_id,)).fetchone()
    if (node["kind"] not in ("message", "question", "presentation") or node.get("attachment")
            or not draft or draft["contact_id"] != contact_id or draft["destination_kind"] != "bot"
            or stored_document != document or draft["message_text"] != message
            or draft["message_hash"] != payload_hash(message,document)):
        raise HTTPException(409, "graph_delivery_payload_changed")
    bindings = db.execute("""SELECT DISTINCT contact_id,chat_id FROM crm_telegram_bindings
        WHERE destination_kind='bot' AND business_connection_id=''
        AND (contact_id=? OR chat_id=?)""", (contact_id, draft["chat_id"])).fetchall()
    if len(bindings) != 1 or tuple(bindings[0]) != (contact_id, draft["chat_id"]):
        raise HTTPException(409, "unique_confirmed_bot_binding_required")


def select_attempts(connect, *, now=None):
    """Claim a bounded, fair batch of attempts across campaigns and processes."""
    stamp = time.time() if now is None else now
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"crm_campaign_graph_sessions_v1", "crm_graph_delivery_permissions_v1"} <= tables:
            return []
        db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_delivery_attempts_v1 (
            campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL,
            revision INTEGER NOT NULL, attempted_at REAL NOT NULL,
            PRIMARY KEY(campaign_id,contact_id))""")
        rows = db.execute("""SELECT s.campaign_id,s.contact_id,s.revision,s.graph_json,p.graph_hash
            FROM crm_campaign_graph_sessions_v1 s
            JOIN crm_graph_delivery_permissions_v1 p
              ON p.campaign_id=s.campaign_id AND p.contact_id=s.contact_id
            LEFT JOIN crm_graph_delivery_attempts_v1 a
              ON a.campaign_id=s.campaign_id AND a.contact_id=s.contact_id AND a.revision=s.revision
            WHERE s.channel='telegram' AND s.status='awaiting_operator_approval'
              AND (a.attempted_at IS NULL OR a.attempted_at<=?)
            ORDER BY COALESCE(a.attempted_at,0),s.updated_at,s.campaign_id,s.contact_id""",
            (stamp-INTERVAL_SECONDS,)).fetchall()
        selected = []
        for row in rows:
            cid, contact, revision, raw, digest = tuple(row)
            if hashlib.sha256(raw.encode()).hexdigest() != digest or blocked(db, contact, "telegram"):
                continue
            db.execute("""INSERT OR REPLACE INTO crm_graph_delivery_attempts_v1
                VALUES(?,?,?,?)""", (cid, contact, revision, stamp))
            selected.append((cid, contact, revision))
            if len(selected) == BATCH_SIZE:
                break
        db.commit()
        return selected
    finally:
        db.close()


def tick(connect, deliver, *, stop=None):
    if not enabled():
        return {"enabled": False, "advanced": 0, "items": []}
    results = []
    for cid, contact, revision in select_attempts(connect):
        if (stop is not None and stop.is_set()) or not enabled():
            break
        result = {"campaign_id": cid, "contact_id": contact, "advanced": False}
        try:
            progress = deliver(cid, contact, revision)
            result.update(advanced=True, node_id=progress["node_id"])
        except HTTPException as exc:
            result["reason"] = exc.detail
        except Exception as exc:
            # No contact data, payload or transport token in logs.
            result["reason"] = type(exc).__name__
        results.append(result)
    return {"enabled": True, "advanced": sum(r["advanced"] for r in results), "items": results}


def run_forever(worker_tick, stop):
    while not stop.is_set():
        try:
            worker_tick(stop=stop)
        except Exception as exc:
            log.warning("CRM graph delivery cycle: %s", type(exc).__name__)
        stop.wait(INTERVAL_SECONDS)
