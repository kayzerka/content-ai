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
        if c.execute("SELECT 1 FROM turns WHERE run_id=? AND recipient=? AND status IN ('claimed','drafted','sending','unknown')", (run_id,recipient)).fetchone():
            return None
        n = c.execute("INSERT OR IGNORE INTO turns VALUES (?,?,?,'claimed',NULL)", (run_id,recipient,inbound_id)).rowcount
        return dict(session) if n else None

def draft(c, crm_db, campaign_id, run_id, recipient, inbound_id, message):
    from crm_campaign_funnel_integration_v1 import AdaptiveSandboxInput, adaptive_live_draft
    run = authorize_turn(run_id, recipient, campaign_id)
    from crm_campaign_funnel_integration_v1 import _saved_canvas_graph
    import hashlib
    graph = _saved_canvas_graph(crm_db, campaign_id)
    digest = hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if run["snapshot"].get("graph_hash") != digest:
        raise PermissionError("approved_graph_changed")
    session = claim(c, run_id, recipient, inbound_id)
    if session is None:
        return None
    try:
        body = AdaptiveSandboxInput(node_id=session["node_id"], message=message,
            history=json.loads(session["history"])[-40:], conversation_state=json.loads(session["state"]))
        # The CRM identity is verified by the approved, single-recipient run.
        # Pass it to the live calendar workflow; sandbox writes stay disabled.
        identity = crm_db.execute(
            "SELECT contact_id FROM crm_identities WHERE platform='instagram' AND external_id=?",
            (str(recipient),)
        ).fetchone()
        if not identity:
            raise PermissionError("instagram_crm_identity_missing")
        def before_calendar_lookup():
            import os, ssl, certifi, urllib.request
            from crm_instagram_outbox_v1 import RENDER_URL
            authorize_turn(run_id, recipient, campaign_id)
            token = os.getenv('META_OUTBOUND_TOKEN', '').strip()
            if not token or os.getenv('CRM_INSTAGRAM_OUTBOX_ENABLED') != '1' or os.getenv('CRM_CAMPAIGN_AUTORUN_ENABLED') != '1':
                raise PermissionError('live_transport_disabled')
            request_id = 'adaptive_wait_' + hashlib.sha256(json.dumps([run_id,recipient,inbound_id]).encode()).hexdigest()
            payload = json.dumps({'recipient_id':recipient,'text':'Одну хвилинку, будь ласка 🙌 Я перевірю свій графік.','request_id':request_id,'confirmed':True},ensure_ascii=False).encode()
            req = urllib.request.Request(RENDER_URL,data=payload,method='POST',headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=35,context=ssl.create_default_context(cafile=certifi.where())) as response:
                data = json.loads(response.read().decode())
            if not (data.get('ok') and data.get('status') == 'accepted' and (data.get('result') or {}).get('message_id')):
                raise RuntimeError('calendar_wait_message_unverified')
        result = adaptive_live_draft(
            crm_db, campaign_id, body,
            live_contact_id=str(identity[0]), live_run_id=run_id, before_calendar_lookup=before_calendar_lookup
        )
        result["inbound_text"] = message
        # Keep transport evidence outside AI-controlled state updates.
        evidence=json.loads(session["state"])
        state=result.setdefault("conversation_state",{})
        for key in ("opening_accepted_at","last_verified_reply_at"):
            if key in evidence: state[key]=evidence[key]
        from crm_instagram_triggers_v1 import record_run_stage
        record_run_stage(run["snapshot"],"AI_DECISION",inbound_id)
        with c:
            c.execute("UPDATE turns SET status='drafted',result=? WHERE run_id=? AND recipient=? AND inbound_id=? AND status='claimed'",
                (json.dumps(result,ensure_ascii=False),run_id,recipient,inbound_id))
        return result
    except Exception:
        with c:
            c.execute("UPDATE turns SET status='unknown' WHERE run_id=? AND recipient=? AND inbound_id=?", (run_id,recipient,inbound_id))
        raise

def settle(c, run_id, recipient, inbound_id, *, accepted, expected_status='drafted'):
    """Only call accepted after confirmed transport delivery or intentional stop."""
    with c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT result FROM turns WHERE run_id=? AND recipient=? AND inbound_id=? AND status=?", (run_id,recipient,inbound_id,expected_status)).fetchone()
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
        booking = result.get("conversation_state", {}).get("booking", {})
        if booking.get("phase") == "confirmed" and booking.get("booking_id") and booking.get("google_event_id"):
            status = "stop"
        c.execute("UPDATE sessions SET node_id=?,history=?,state=?,status=? WHERE run_id=? AND recipient=?",
            (result.get("next_node_id") or session["node_id"],json.dumps(history[-40:],ensure_ascii=False),json.dumps(result.get("conversation_state",{}),ensure_ascii=False),status,run_id,recipient))
        c.execute("UPDATE turns SET status='settled' WHERE run_id=? AND recipient=? AND inbound_id=?", (run_id,recipient,inbound_id))
    from crm_outbox_telegram_bridge_v1 import _run_db
    from crm_campaign_run_approval_v1 import get_run
    from crm_instagram_triggers_v1 import record_run_stage
    with _run_db() as approvals:
        run=get_run(approvals,run_id)
    if run: record_run_stage(run["snapshot"],"COMPLETED" if status in ('stop','handoff') else "NEXT_NODE",result.get("next_node_id") or status)
    if status in ('stop','handoff'):
        from crm_outbox_telegram_bridge_v1 import _run_db
        from crm_campaign_run_approval_v1 import reconcile_adaptive_completion
        with _run_db() as approvals:
            reconcile_adaptive_completion(approvals, run_id)
    return True


def open_session(c, run_id, recipient, node_id, opening_text):
    """Initialize only after the approved opening message was accepted."""
    from crm_outbox_telegram_bridge_v1 import _run_db
    from crm_campaign_run_approval_v1 import get_run, is_authorized
    from crm_instagram_outbox_v1 import _eligible
    from crm_campaign_autorun_v1 import _has_ledger, _blocked, _explicit_consent
    import funnel_core as funnel
    import os
    if os.getenv("CRM_ADAPTIVE_INSTAGRAM_ENABLED") != "1":
        raise PermissionError("adaptive_live_disabled")
    with _run_db() as approvals:
        run = get_run(approvals, run_id)
        if not run or run["status"] != "approved":
            raise PermissionError("run_not_approved")
        snap = run["snapshot"]
        if snap.get("execution_mode") != "adaptive_v1" or snap.get("opening_next_node") != node_id or snap.get("channel") != "instagram" or snap.get("audience") != [recipient]:
            raise PermissionError("single_instagram_recipient_required")
        if not is_authorized(approvals, run_id, snap, recipient) or not _eligible(recipient):
            raise PermissionError("recipient_not_authorized")
    contact = funnel.get_contact_by_external(int(run["campaign_id"]), "instagram", recipient)
    if not contact or _blocked(contact) or (not snap.get("trigger_event") and snap.get("warm_crm_recipient") is not True and not _explicit_consent(contact)):
        raise PermissionError("contact_not_eligible")
    if _has_ledger(run_id, recipient, 1) != "accepted":
        raise PermissionError("opening_delivery_not_confirmed")
    opening = next((step for step in snap["steps"] if step.get("step_order") == 1), None)
    if not opening or opening.get("text") != opening_text:
        raise ValueError("opening_text_mismatch")
    from datetime import datetime, timezone
    with c:
        return bool(c.execute("INSERT OR IGNORE INTO sessions(run_id,recipient,node_id,history,state) VALUES(?,?,?,?,?)",
            (run_id,recipient,node_id,json.dumps([{"role":"assistant","text":opening_text}],ensure_ascii=False),json.dumps({"opening_accepted_at":datetime.now(timezone.utc).isoformat()}))).rowcount)


def authorize_turn(run_id, recipient, campaign_id):
    """Recheck live authorization for every turn; never trust session alone."""
    import os
    import funnel_core as funnel
    from crm_outbox_telegram_bridge_v1 import _run_db
    from crm_campaign_run_approval_v1 import get_run, is_authorized
    from crm_instagram_outbox_v1 import _eligible
    from crm_campaign_autorun_v1 import _blocked, _explicit_consent
    if os.getenv("CRM_ADAPTIVE_INSTAGRAM_ENABLED") != "1":
        raise PermissionError("adaptive_live_disabled")
    with _run_db() as approvals:
        run = get_run(approvals, run_id)
        if not run or run["status"] != "approved":
            raise PermissionError("run_not_approved")
        snap = run["snapshot"]
        if (snap.get("execution_mode") != "adaptive_v1" or snap.get("channel") != "instagram" or snap.get("audience") != [recipient]
                or str(snap.get("generated_campaign_id")) != str(campaign_id)
                or not is_authorized(approvals, run_id, snap, recipient)
                or not _eligible(recipient)):
            raise PermissionError("recipient_or_campaign_not_authorized")
    fid = int(run["campaign_id"])
    active = funnel.get_funnel(fid)
    contact = funnel.get_contact_by_external(fid, "instagram", recipient)
    if not active or active.get("status") != "active" or not contact or _blocked(contact) or (not snap.get("trigger_event") and snap.get("warm_crm_recipient") is not True and not _explicit_consent(contact)):
        raise PermissionError("funnel_or_contact_not_eligible")
    if snap.get("trigger_event"):
        from crm_instagram_triggers_v1 import require_reply_window
        require_reply_window(run_id,recipient)
    if not snap.get("trigger_event") and snap.get("warm_crm_recipient") is not True and funnel.jload(contact.get("state_json")).get("instagram_send_window_verified") is not True:
        raise PermissionError("instagram_window_unverified")
    from crm_graph_takeover_v1 import require_instagram_automation
    require_instagram_automation(recipient)
    return run


def dispatch_drafted(c, campaign_id, run_id, recipient, inbound_id):
    """Dispatch a persisted adaptive draft once through the existing Render transport."""
    import os
    import hashlib
    import ssl
    import certifi
    import urllib.request
    from crm_instagram_outbox_v1 import RENDER_URL
    authorize_turn(run_id, recipient, campaign_id)
    token = os.getenv("META_OUTBOUND_TOKEN", "").strip()
    if os.getenv("CRM_INSTAGRAM_OUTBOX_ENABLED") != "1" or os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") != "1" or not token:
        raise PermissionError("live_transport_disabled")
    row = c.execute("SELECT result FROM turns WHERE run_id=? AND recipient=? AND inbound_id=? AND status='drafted'", (run_id,recipient,inbound_id)).fetchone()
    if not row:
        return {"status":"not_drafted"}
    result = json.loads(row["result"])
    # Revalidate the immutable approved graph immediately before transport.
    from crm_campaign_funnel_integration_v1 import _saved_canvas_graph
    from crm_outbox_telegram_bridge_v1 import _run_db
    from crm_campaign_run_approval_v1 import get_run
    import sqlite3
    crm_path = os.getenv("CRM_DB_PATH", str(Path(__file__).resolve().parent / "data/crm_v1.sqlite"))
    with sqlite3.connect(crm_path) as crm:
        graph = _saved_canvas_graph(crm, campaign_id)
    with _run_db() as approvals:
        current_run = get_run(approvals, run_id)
    digest = hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if not current_run or digest != current_run["snapshot"].get("graph_hash"):
        raise PermissionError("approved_graph_changed_before_dispatch")
    message = result.get("response_draft", "").strip()
    if result.get("action") in {"stop","handoff"}:
        if message:
            raise ValueError("unexpected_terminal_message")
        settle(c,run_id,recipient,inbound_id,accepted=True)
        return {"status":result["action"]}
    if not message or len(message)>1000:
        raise ValueError("invalid_instagram_draft")
    # Calendar availability/selection is handled by the live booking adapter
    # during draft().  A pending owner approval is not a confirmed event.
    booking = result.get("conversation_state", {}).get("booking", {})
    if booking.get("phase") == "unavailable":
        # A deterministic failure or disabled-feature explanation is safe to
        # deliver; never imply a booked appointment.
        allowed = ("Не вдалося підтвердити доступність календаря.",
                   "Зараз запис через календар недоступний.")
        if not message.startswith(allowed):
            return {"status":"calendar_unavailable_manual_review"}
    with c:
        n = c.execute("UPDATE turns SET status='sending' WHERE run_id=? AND recipient=? AND inbound_id=? AND status='drafted'",(run_id,recipient,inbound_id)).rowcount
        if not n:
            return {"status":"already_claimed"}
    request_id = "adaptive_" + hashlib.sha256(json.dumps([run_id,recipient,inbound_id]).encode()).hexdigest()
    accepted = False
    try:
        authorize_turn(run_id, recipient, campaign_id)
        body = json.dumps({"recipient_id":recipient,"text":message,"request_id":request_id,"confirmed":True},ensure_ascii=False).encode()
        req = urllib.request.Request(RENDER_URL,data=body,method="POST",headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=35,context=ssl.create_default_context(cafile=certifi.where())) as response:
            data = json.loads(response.read().decode())
        accepted = bool(data.get("ok") and data.get("status")=="accepted" and (data.get("result") or {}).get("message_id"))
    finally:
        settle(c,run_id,recipient,inbound_id,accepted=accepted,expected_status="sending")
    return {"status":"accepted" if accepted else "unknown"}
