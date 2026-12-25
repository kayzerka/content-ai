"""Conservative one-approval funnel worker.

Runs are explicitly approved in Telegram. Each dispatch verifies immutable
recipient/step text, channel allowlists and live state before claiming a send.
Sending is disabled unless CRM_CAMPAIGN_AUTORUN_ENABLED=1. Call tick() via a
separately configured worker; import alone does not run or send anything.
"""
import os
import sqlite3
import time
from pathlib import Path

import funnel_core as funnel
from crm_campaign_run_approval_v1 import get_run, is_authorized
from crm_outbox_telegram_bridge_v1 import _run_db
from crm_instagram_outbox_v1 import create_draft, approve_and_send

SEND_TYPES = {"send_message", "send_dm", "send_telegram_invite", "send_free_gift", "send_cta"}
_DB = Path(__file__).resolve().parent / "data" / "crm_campaign_delivery_ledger.sqlite3"


def _ledger():
    _DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("""CREATE TABLE IF NOT EXISTS campaign_dispatch_ledger(
        run_id TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        step_order INTEGER NOT NULL,
        status TEXT NOT NULL,
        info TEXT,
        PRIMARY KEY(run_id, recipient_id, step_order)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS campaign_step_deadlines(
        run_id TEXT NOT NULL, recipient_id TEXT NOT NULL, step_order INTEGER NOT NULL,
        due_ts INTEGER NOT NULL, PRIMARY KEY(run_id,recipient_id,step_order)
    )""")
    return conn


def _claim(run_id, recipient, order):
    conn = _ledger()
    try:
        with conn:
            n = conn.execute("""INSERT OR IGNORE INTO campaign_dispatch_ledger
                (run_id,recipient_id,step_order,status) VALUES (?,?,?,'claimed')""",
                (run_id, str(recipient), order)).rowcount
        return bool(n)
    finally:
        conn.close()


def _status(run_id, recipient, order, status, info=None):
    conn = _ledger()
    try:
        with conn:
            conn.execute("""UPDATE campaign_dispatch_ledger SET status=?,info=?
                WHERE run_id=? AND recipient_id=? AND step_order=?""",
                (status, info, run_id, str(recipient), order))
    finally:
        conn.close()


def _has_ledger(run_id, recipient, order):
    conn = _ledger()
    try:
        row = conn.execute("""SELECT status FROM campaign_dispatch_ledger
            WHERE run_id=? AND recipient_id=? AND step_order=?""",
            (run_id, str(recipient), order)).fetchone()
        return row["status"] if row else None
    finally:
        conn.close()


def _schedule_wait(run_id, recipient, order, delay, now=None):
    if not isinstance(delay, int) or delay < 0 or delay > 365 * 86400:
        raise ValueError("invalid delay")
    now = int(time.time()) if now is None else int(now)
    conn = _ledger()
    try:
        with conn:
            conn.execute("""INSERT OR IGNORE INTO campaign_step_deadlines
                (run_id,recipient_id,step_order,due_ts) VALUES(?,?,?,?)""",
                (run_id, str(recipient), order, now + delay))
            row = conn.execute("""SELECT due_ts FROM campaign_step_deadlines
                WHERE run_id=? AND recipient_id=? AND step_order=?""",
                (run_id, str(recipient), order)).fetchone()
        return row["due_ts"]
    finally:
        conn.close()


def _record_advance(funnel_id, contact_id, order, next_order, event, payload):
    """Advance conditionally; never overwrite a concurrently changed contact."""
    conn = funnel.db()
    try:
        with conn:
            changed = conn.execute("""UPDATE funnel_contacts SET current_step=?
                WHERE id=? AND funnel_id=? AND current_step=?""",
                (next_order, contact_id, funnel_id, order)).rowcount
            if changed:
                conn.execute("""INSERT INTO funnel_events
                    (funnel_id,contact_id,event_type,payload_json,created_ts)
                    VALUES(?,?,?,?,?)""",
                    (funnel_id, contact_id, event, funnel.jdump(payload), funnel.now_ts()))
        return bool(changed)
    finally:
        conn.close()


def _approved_step(snapshot, order):
    return next((s for s in snapshot["steps"] if s.get("step_order") == order), None)


def _blocked(contact):
    state = funnel.jload(contact.get("state_json"))
    tags = funnel.jload(contact.get("tags_json"), [])
    return bool(state.get("opted_out") or state.get("unsubscribed") or
                state.get("do_not_contact") or state.get("blocked") or
                any(str(x).lower() in {"opted_out","unsubscribed","do_not_contact"} for x in tags))


def _explicit_consent(contact):
    state = funnel.jload(contact.get("state_json"))
    return state.get("instagram_messaging_opt_in") is True


def _telegram_chat(contact):
    """Only the verified /start-bound customer chat is eligible."""
    state = funnel.jload(contact.get("state_json"))
    chat = str(state.get("telegram_chat_id") or "").strip()
    bound = state.get("telegram_bound_ts")
    if not chat or not chat.lstrip("-").isdigit() or not isinstance(bound, (int, float)):
        return None
    if state.get("telegram_opted_out") is True or state.get("do_not_contact") is True:
        return None
    return chat


def _message_for_step(funnel_id, recipient, step):
    cfg = step.get("config") or {}
    base = str(cfg.get("text") or cfg.get("title") or "")
    url = str(cfg.get("url") or "")
    if step["step_type"] == "send_telegram_invite" and not url:
        url = funnel.build_telegram_start_link(
            cfg.get("bot_username"), funnel_id, recipient
        )
    return (base + ("\n" + url if url else "")).strip()


def _send_telegram_step(run_id, recipient, contact, step, approved, snapshot, *, dry_run):
    """Send once with a persisted claim. Unknown delivery is never auto-retried."""
    order = int(step["step_order"])
    chat = _telegram_chat(contact)
    if not chat:
        return {"recipient": recipient, "status": "telegram_not_opted_in", "step": order}
    from crm_graph_takeover_v1 import automation_allowed
    if not dry_run and not automation_allowed("telegram", chat):
        return {"recipient": recipient, "status": "specialist_takeover_or_identity_unverified", "step": order}
    cfg = step.get("config") or {}
    text = _message_for_step(int(contact["funnel_id"]), recipient, step)
    if not text or len(text) > 4000 or approved.get("text") != text:
        return {"recipient": recipient, "status": "telegram_text_mismatch", "step": order}
    prior = _has_ledger(run_id, recipient, order)
    if prior:
        return {"recipient": recipient, "status": prior, "step": order}
    if dry_run:
        return {"recipient": recipient, "status": "telegram_ready", "step": order}
    # The shared legacy Telegram transport defaults to unverified TLS. Never
    # dispatch approved campaigns through it unless verification is enabled.
    if os.getenv("TELEGRAM_SSL_VERIFY") != "1":
        return {"recipient": recipient, "status": "telegram_verified_tls_required", "step": order}
    if not os.getenv("TELEGRAM_BOT_TOKEN", "").strip():
        return {"recipient": recipient, "status": "telegram_bot_not_configured", "step": order}
    # Recheck contact and approval immediately before irreversible claim.
    with _run_db() as db:
        if not is_authorized(db, run_id, snapshot, recipient):
            return {"recipient": recipient, "status": "revoked", "step": order}
    fresh = funnel.get_contact_by_external(int(contact["funnel_id"]), str(contact["platform"]), recipient)
    if not fresh or _blocked(fresh) or int(fresh["current_step"]) != order or _telegram_chat(fresh) != chat:
        return {"recipient": recipient, "status": "contact_changed", "step": order}
    if not _claim(run_id, recipient, order):
        return {"recipient": recipient, "status": "already_claimed", "step": order}
    # Fail closed: persist the claim BEFORE Telegram network call.
    try:
        if not automation_allowed("telegram", chat):
            _status(run_id, recipient, order, "manual_reconciliation", "specialist_takeover_or_identity_unverified")
            return {"recipient": recipient, "status": "specialist_takeover_or_identity_unverified", "step": order}
        result = funnel.send_telegram_message(chat, text, parse_mode=cfg.get("parse_mode"))
    except Exception:
        _status(run_id, recipient, order, "unknown", "Telegram call raised; manual reconciliation required")
        return {"recipient": recipient, "status": "unknown", "step": order}
    if result.get("ok") and isinstance(result.get("response"), dict):
        mid = (result["response"].get("result") or {}).get("message_id")
        if mid:
            _status(run_id, recipient, order, "accepted", str(mid))
            moved = _record_advance(int(contact["funnel_id"]), contact["id"], order, order + 1,
                                    "campaign_telegram_accepted",
                                    {"run_id": run_id, "message_id": str(mid), "step_order": order})
            return {"recipient": recipient, "status": "accepted" if moved else "accepted_step_changed", "step": order}
    _status(run_id, recipient, order, "unknown", "Telegram result not confirmed; manual reconciliation required")
    return {"recipient": recipient, "status": "unknown", "step": order}


def _ai_draft_text(run_id, recipient, contact, step, approved, snapshot, *, dry_run):
    """Validate the approved AI step, without generation or delivery.

    Dynamic output requires an additional content contract. This remains
    blocked until that contract is implemented and verified.
    """
    cfg = step.get("config") or {}
    order = int(step["step_order"])
    if approved.get("prompt") != cfg.get("prompt"):
        return {"recipient": recipient, "status": "ai_prompt_changed", "step": order}
    channel = cfg.get("delivery") or cfg.get("send_via") or "telegram"
    if approved.get("delivery") != channel:
        return {"recipient": recipient, "status": "ai_delivery_changed", "step": order}
    # A deterministic, operator-approved message is the only AI-step delivery
    # contract supported here. Free-form model output remains disabled.
    exact = approved.get("approved_text")
    if not isinstance(exact, str) or not exact.strip() or len(exact) > 4000:
        if dry_run:
            return {"recipient": recipient, "status": "ai_draft_preview", "step": order}
        return {"recipient": recipient, "status": "ai_requires_delivery_contract", "step": order}
    if cfg.get("approved_text") != exact:
        return {"recipient": recipient, "status": "ai_approved_text_changed", "step": order}
    if channel != "telegram":
        return {"recipient": recipient, "status": "ai_instagram_delivery_not_supported", "step": order}
    static_step = {**step, "step_type": "send_message",
                   "config": {"text": exact, "delivery": "telegram"}}
    static_approval = {**approved, "text": exact}
    return _send_telegram_step(run_id, recipient, contact, static_step,
                               static_approval, snapshot, dry_run=dry_run)


def tick(run_id, *, dry_run=True, max_recipients=1000):
    """Process one approved run. Never re-send unknown or previously claimed work."""
    if max_recipients < 1 or max_recipients > 1000:
        raise ValueError("max_recipients must be 1..1000")
    with _run_db() as c:
        run = get_run(c, run_id)
    if not run:
        raise ValueError("unknown run")
    if run["status"] != "approved":
        return {"run_id": run_id, "status": run["status"], "processed": []}
    if not dry_run and os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") != "1":
        raise PermissionError("campaign auto-run explicitly disabled")
    live_funnel = funnel.get_funnel(int(run["campaign_id"]))
    if not live_funnel or live_funnel.get("status") != "active":
        return {"run_id": run_id, "status": "funnel_paused_or_missing", "processed": []}
    snap = run["snapshot"]
    platform = str(snap["channel"]).lower()
    if platform not in {"instagram", "telegram"}:
        return {"run_id": run_id, "status": "unsupported_channel", "processed": []}
    out = []
    for recipient in snap["audience"][:max_recipients]:
        recipient = str(recipient)
        with _run_db() as c:
            if not is_authorized(c, run_id, snap, recipient):
                out.append({"recipient": recipient, "status": "not_authorized"})
                continue
        contact = funnel.get_contact_by_external(int(run["campaign_id"]), platform, recipient)
        if not contact or _blocked(contact):
            out.append({"recipient": recipient, "status": "missing_or_opted_out"})
            continue
        from crm_graph_takeover_v1 import automation_allowed
        identity = _telegram_chat(contact) if platform == "telegram" else recipient
        if not dry_run and not automation_allowed(platform, identity):
            out.append({"recipient": recipient, "status": "specialist_takeover_or_identity_unverified"})
            continue
        if snap.get("execution_mode") == "adaptive_v1":
            if os.getenv("CRM_ADAPTIVE_INSTAGRAM_ENABLED") != "1":
                out.append({"recipient": recipient, "status": "adaptive_disabled"})
                continue
            if _has_ledger(run_id, recipient, 1) == "accepted":
                if not dry_run:
                    from crm_adaptive_live_state_v1 import connect, open_session
                    session_db = connect()
                    try:
                        open_session(session_db, run_id, recipient, snap["opening_next_node"], snap["steps"][0]["text"])
                    finally:
                        session_db.close()
                out.append({"recipient": recipient, "status": "awaiting_inbound"})
                continue
            if int(contact.get("current_step") or 1) != 1:
                out.append({"recipient": recipient, "status": "adaptive_opening_reconciliation_required"})
                continue
        order = int(contact.get("current_step") or 1)
        step = funnel.get_step(int(run["campaign_id"]), order)
        if not step:
            out.append({"recipient": recipient, "status": "complete"})
            continue
        approved = _approved_step(snap, order)
        if not approved or approved.get("step_type") != step["step_type"]:
            out.append({"recipient": recipient, "status": "step_not_approved", "step": order})
            continue
        cfg = step.get("config") or {}
        if step["step_type"] == "wait_delay":
            delay = int(cfg.get("delay_seconds") or 3600)
            if approved.get("delay_seconds") != delay:
                out.append({"recipient": recipient, "status": "changed_delay", "step": order})
                continue
            if dry_run:
                out.append({"recipient": recipient, "status": "delay_preview", "step": order, "delay_seconds": delay})
                continue
            due = _schedule_wait(run_id, recipient, order, delay)
            if int(time.time()) < due:
                out.append({"recipient": recipient, "status": "waiting", "step": order, "due_ts": due})
                continue
            with _run_db() as approvals:
                if not is_authorized(approvals, run_id, snap, recipient):
                    out.append({"recipient": recipient, "status": "revoked", "step": order})
                    continue
            advanced = _record_advance(int(run["campaign_id"]), contact["id"], order, order+1,
                                       "campaign_delay_elapsed", {"run_id": run_id, "delay_seconds": delay})
            out.append({"recipient": recipient, "status": "delay_elapsed" if advanced else "step_changed", "step": order})
            continue
        if step["step_type"] == "send_ai_message":
            out.append(_ai_draft_text(run_id, recipient, contact, step, approved, snap, dry_run=dry_run))
            continue
        if step["step_type"] not in SEND_TYPES:
            out.append({"recipient": recipient, "status": "unsupported_step", "step": order})
            continue
        delivery = cfg.get("delivery") or cfg.get("send_via") or "instagram"
        if delivery == "telegram":
            out.append(_send_telegram_step(run_id, recipient, contact, step, approved, snap, dry_run=dry_run))
            continue
        if delivery != "instagram":
            out.append({"recipient": recipient, "status": "unsupported_delivery", "step": order})
            continue
        if snap.get("trigger_event"):
            from crm_instagram_outbox_v1 import _step_text
            from instagram_private_reply_v1 import send_approved_trigger, check_window
            from crm_instagram_triggers_v1 import record_run_stage
            if order!=1 or approved.get("text")!=_step_text(step):
                out.append({"recipient":recipient,"status":"trigger_opening_mismatch"});continue
            check_window(snap["trigger_event"])
            if dry_run:
                out.append({"recipient":recipient,"status":"ready_to_claim"});continue
            if not _claim(run_id,recipient,order):
                out.append({"recipient":recipient,"status":_has_ledger(run_id,recipient,order)});continue
            try:
                if not automation_allowed("instagram", recipient):
                    raise PermissionError("specialist_takeover_or_identity_unverified")
                result=send_approved_trigger(run_id,snap)
                status="accepted" if result.get("status")=="accepted" and (result.get("result") or {}).get("message_id") else "unknown"
                _status(run_id,recipient,order,status)
                record_run_stage(snap,"MESSAGE_SENT" if status=="accepted" else "BLOCKED", "" if status=="accepted" else "transport_outcome_unknown_manual_reconciliation")
                if status=="accepted":
                    from crm_adaptive_live_state_v1 import connect, open_session
                    session_db=connect()
                    try: open_session(session_db,run_id,recipient,snap["opening_next_node"],snap["steps"][0]["text"])
                    finally: session_db.close()
                    record_run_stage(snap,"WAITING_FOR_REPLY")
                out.append({"recipient":recipient,"status":status});continue
            except Exception as exc:
                _status(run_id,recipient,order,"manual_reconciliation",type(exc).__name__)
                record_run_stage(snap,"BLOCKED",str(exc)[:300])
                out.append({"recipient":recipient,"status":"manual_reconciliation"});continue
        if not (snap.get("execution_mode") == "adaptive_v1" and snap.get("warm_crm_recipient") is True) and not _explicit_consent(contact):
            out.append({"recipient": recipient, "status": "recipient_consent_unverified"})
            continue
        # The CRM must confirm the actual Meta messaging eligibility window
        # from authenticated inbound events. A missing state blocks dispatch.
        state = funnel.jload(contact.get("state_json"))
        if not (snap.get("execution_mode") == "adaptive_v1" and snap.get("warm_crm_recipient") is True) and state.get("instagram_send_window_verified") is not True:
            out.append({"recipient": recipient, "status": "platform_window_unverified"})
            continue
        from crm_instagram_outbox_v1 import _step_text
        if approved.get("text") != _step_text(step):
            out.append({"recipient": recipient, "status": "changed_text", "step": order})
            continue
        ledger_status = _has_ledger(run_id, recipient, order)
        if ledger_status:
            out.append({"recipient": recipient, "status": ledger_status, "step": order})
            continue
        if dry_run:
            out.append({"recipient": recipient, "status": "ready_to_claim", "step": order})
            continue
        if (os.getenv("CRM_INSTAGRAM_OUTBOX_ENABLED") != "1" or
                not os.getenv("META_OUTBOUND_TOKEN", "").strip()):
            out.append({"recipient": recipient, "status": "instagram_outbox_not_configured", "step": order})
            continue
        if not _claim(run_id, recipient, order):
            out.append({"recipient": recipient, "status": "already_claimed", "step": order})
            continue
        try:
            draft = create_draft(int(run["campaign_id"]), recipient, campaign_run_id=run_id)
            if draft["status"] == "accepted":
                _status(run_id, recipient, order, "accepted")
                out.append({"recipient": recipient, "status": "accepted", "step": order})
                continue
            if draft["status"] != "pending_approval":
                _status(run_id, recipient, order, "manual_reconciliation", draft["status"])
                out.append({"recipient": recipient, "status": "manual_reconciliation", "step": order})
                continue
            if not automation_allowed("instagram", recipient):
                raise PermissionError("specialist_takeover_or_identity_unverified")
            result = approve_and_send(draft["id"], "campaign:" + run_id, campaign_run_id=run_id)
            _status(run_id, recipient, order, result["status"])
            out.append({"recipient": recipient, "status": result["status"], "step": order})
        except Exception as exc:
            _status(run_id, recipient, order, "manual_reconciliation", type(exc).__name__)
            out.append({"recipient": recipient, "status": "manual_reconciliation", "step": order})
    return {"run_id": run_id, "status": "reviewed", "dry_run": dry_run, "processed": out}
