"""Pull durable Meta events from Render into local CRM."""

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

from crm_instagram_ingest import ingest_instagram_event


def api_call(endpoint, payload):
    base = os.environ["META_QUEUE_BASE_URL"].rstrip("/")
    token = os.environ["META_QUEUE_SYNC_TOKEN"]

    request = urllib.request.Request(
        base + "/api/meta-queue/" + endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def extract_events(payload):
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value") or {}
            sender = value.get("from") or {}

            event_id = (
                value.get("comment_id")
                or value.get("id")
                or value.get("mid")
            )

            if not event_id:
                event_id = hashlib.sha256(
                    json.dumps(
                        {"entry_id": entry.get("id"), "change": change},
                        sort_keys=True,
                        ensure_ascii=False,
                    ).encode("utf-8")
                ).hexdigest()

            yield {
                "external_user_id": str(
                    sender.get("id")
                    or value.get("sender_id")
                    or value.get("user_id")
                    or ""
                ),
                "external_event_id": str(event_id),
                "event_type": str(change.get("field") or "change"),
                "text": str(
                    value.get("text")
                    or value.get("message")
                    or value.get("comment")
                    or ""
                ),
                "username": str(
                    sender.get("username")
                    or value.get("username")
                    or ""
                ),
                "is_echo": False,
            }

        for message_event in entry.get("messaging", []) or []:
            message = message_event.get("message") or {}

            event_id = message.get("mid")
            if not event_id:
                event_id = hashlib.sha256(
                    json.dumps(
                        message_event,
                        sort_keys=True,
                        ensure_ascii=False,
                    ).encode("utf-8")
                ).hexdigest()

            yield {
                "_account_id": str(entry.get("id") or ""),
                "_recipient_id": str((message_event.get("recipient") or {}).get("id") or ""),
                "external_user_id": str(
                    (message_event.get("sender") or {}).get("id") or ""
                ),
                "external_event_id": str(event_id),
                "event_type": "message",
                "_timestamp": message_event.get("timestamp"),
                "text": str(message.get("text") or ""),
                "username": "",
                "is_echo": bool(
                    message_event.get("is_echo")
                    or message.get("is_echo")
                ),
            }


def process_adaptive_dm(event, result, timestamp, account_id=None):
    """Only fresh, authenticated queue DMs for a single approved active session."""
    import time
    import sqlite3
    from pathlib import Path
    from crm_adaptive_live_state_v1 import connect, draft, dispatch_drafted, authorize_turn
    from crm_outbox_telegram_bridge_v1 import _run_db
    from crm_campaign_run_approval_v1 import get_run
    from datetime import datetime
    if os.getenv("CRM_ADAPTIVE_INSTAGRAM_ENABLED") != "1" or os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") != "1":
        return
    if event["event_type"] != "message" or not event["text"].strip() or not timestamp:
        return
    ts = float(timestamp) / 1000
    if not 0 <= time.time() - ts < 86400:
        return
    recipient = event["external_user_id"]
    inbound_id = event["external_event_id"]
    c = connect()
    try:
        matches = []
        for row in c.execute("SELECT run_id FROM sessions WHERE recipient=? AND status='active'", (recipient,)):
            with _run_db() as approvals:
                run = get_run(approvals, row["run_id"])
            if run and run["status"] == "approved" and run["snapshot"].get("execution_mode") == "adaptive_v1":
                trigger=run["snapshot"].get("trigger_event")
                if trigger and trigger.get("account_id")!=account_id:
                    continue
                if ts > datetime.fromisoformat(run["approved_at"]).timestamp():
                    matches.append(run)
        if len(matches) != 1:
            return
        run = matches[0]
        rid = run["run_id"]
        cid = run["snapshot"]["generated_campaign_id"]
        if run["snapshot"].get("trigger_event"):
            from datetime import timezone
            from crm_instagram_triggers_v1 import record_run_stage
            row=c.execute("SELECT state FROM sessions WHERE run_id=? AND recipient=?",(rid,recipient)).fetchone()
            state=json.loads(row[0])
            opened=state.get("opening_accepted_at")
            if not opened or ts<=datetime.fromisoformat(opened).timestamp(): return
            stamp=datetime.fromtimestamp(ts,timezone.utc).isoformat()
            state["last_verified_reply_at"]=max(state.get("last_verified_reply_at",stamp),stamp)
            with c: c.execute("UPDATE sessions SET state=? WHERE run_id=? AND recipient=?",(json.dumps(state),rid,recipient))
            record_run_stage(run["snapshot"],"REPLY_RECEIVED",inbound_id)
            if event["text"].strip().casefold() in {"стоп","stop","відписка","не пишіть","не цікавить","відмовляюсь"}:
                with c: c.execute("UPDATE sessions SET status='stop' WHERE run_id=? AND recipient=?",(rid,recipient))
                import funnel_core as funnel
                contact=funnel.get_contact_by_external(int(run["campaign_id"]),"instagram",recipient)
                funnel.update_contact_state(contact["id"],{"opted_out":True})
                record_run_stage(run["snapshot"],"COMPLETED","client_opt_out")
                return
        authorize_turn(rid, recipient, cid)
        prior = c.execute("SELECT status FROM turns WHERE run_id=? AND recipient=? AND inbound_id=?", (rid, recipient, inbound_id)).fetchone()
        db = sqlite3.connect(os.getenv("CRM_DB_PATH", str(Path(__file__).resolve().parent / "data/crm_v1.sqlite")), timeout=30)
        db.row_factory = sqlite3.Row
        try:
            if not prior:
                if draft(c, db, cid, rid, recipient, inbound_id, event["text"]) is None:
                    raise RuntimeError("adaptive_session_busy")
            elif prior["status"] != "drafted":
                return
            outcome = dispatch_drafted(c, cid, rid, recipient, inbound_id)
            print("ADAPTIVE DM:", outcome["status"], flush=True)
        finally:
            db.close()
    finally:
        c.close()


def sync_once():
    batch = api_call("claim", {})
    lease_id = batch["lease_id"]

    for item in batch["events"]:
        event_id = item["id"]
        payload = item["payload"]

        try:
            accepted=[]
            for event in extract_events(payload):
                if event.pop("is_echo"):
                    continue

                account=event.pop("_account_id",None)
                destination=event.pop("_recipient_id",None)
                if account and (destination!=account or event["external_user_id"]==account): continue
                timestamp = event.pop("_timestamp", None)
                result = ingest_instagram_event(**event, crm_path=os.getenv("CRM_DB_PATH") or None)

                if result["status"] not in (
                    "created",
                    "updated",
                    "duplicate",
                    "skipped",
                ):
                    raise RuntimeError(
                        "Unexpected CRM result: " + repr(result)
                    )

                if result["status"] in ("created", "updated", "duplicate"):
                    accepted.append((event,result,timestamp,account))

            # Resolve CRM identities before collecting marketing candidates.
            from crm_instagram_triggers_v1 import connect as trigger_connect, ingest_payload
            trigger_db=trigger_connect()
            try: ingest_payload(trigger_db,payload,event_id)
            finally: trigger_db.close()
            for event,result,timestamp,account in accepted:
                if os.getenv("CRM_GRAPH_INBOUND_ENABLED") == "1" and account and event["event_type"] == "message" and event["text"].strip() and timestamp:
                    import time
                    from routes.crm_api_v1 import db_connect
                    from crm_campaign_graph_inbound_v1 import accept_verified_inbound
                    if 0 <= time.time() - float(timestamp)/1000 < 86400:
                        graph_result = accept_verified_inbound(db_connect,channel="instagram",
                            provider_sender_id=event["external_user_id"],provider_event_id="instagram:"+event["external_event_id"],
                            verified_by_adapter=True,message_text=event["text"])
                        if graph_result.get("advanced") or graph_result.get("duplicates"):
                            continue
                        from crm_graph_takeover_v1 import blocked
                        db = db_connect()
                        try:
                            if graph_result.get("contact_id") and blocked(db,graph_result["contact_id"],"instagram"):
                                continue
                        finally:
                            db.close()
                process_adaptive_dm(event,result,timestamp,account)

            api_call("ack", {
                "event_id": event_id,
                "lease_id": lease_id,
            })

            print("ACK:", event_id, flush=True)

        except Exception as exc:
            print(
                "SYNC FAILED:",
                event_id,
                type(exc).__name__,
                str(exc)[:200],
                file=sys.stderr,
                flush=True,
            )
            # No ACK: event becomes available after lease expiry.

    return len(batch["events"])


if __name__ == "__main__":
    print("CLAIMED:", sync_once())
    # Keep CRM V2 message history in sync with evidenced context without
    # requiring a second launch agent. Never block Meta queue processing.
    # Disable with CRM_CONTEXT_HISTORY_AUTO_BACKFILL=0 if required.
    if os.getenv("CRM_CONTEXT_HISTORY_AUTO_BACKFILL", "1") == "1":
        try:
            from pathlib import Path
            from crm_context_history_backfill_v1 import run as backfill_context
            db_path = Path(os.getenv(
                "CRM_DB_PATH",
                str(Path(__file__).resolve().parent / "data/crm_v1.sqlite")
            ))
            stats = backfill_context(db_path, apply=True)
            print("CRM CONTEXT BACKFILL:", stats, flush=True)
        except Exception as exc:
            print("CRM CONTEXT BACKFILL FAILED:",
                  type(exc).__name__, str(exc)[:160],
                  file=sys.stderr, flush=True)
