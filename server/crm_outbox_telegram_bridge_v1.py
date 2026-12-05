"""Content Planner callbacks for Instagram CRM outbox (same existing poller)."""
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager
import requests
from crm_campaign_run_approval_v1 import get_run, decide, stage
from crm_instagram_outbox_v1 import approve_and_send, reject

def _allowed(cb):
    chat = str(((cb.get("message") or {}).get("chat") or {}).get("id") or "")
    user = str((cb.get("from") or {}).get("id") or "")
    allowed_chat = os.getenv("CRM_OUTBOX_ADMIN_CHAT_ID", "").strip()
    allowed_users = {x.strip() for x in os.getenv("CRM_OUTBOX_ADMIN_USER_IDS", "").split(",") if x.strip()}
    if not allowed_chat or not allowed_users or chat != allowed_chat or user not in allowed_users:
        raise PermissionError("Telegram administrator not authorized")
    return user

def handle_crm_outbox_callback(cb):
    actor = _allowed(cb)
    callback_data = str(cb.get("data") or "")
    if callback_data.startswith("crmrun:"):
        parts = callback_data.split(":")
        if len(parts) != 3 or parts[1] not in {"y", "n"} or len(parts[2]) != 32 or any(c not in "0123456789abcdef" for c in parts[2]):
            raise ValueError("invalid CRM campaign button")
        with _run_db() as db:
            run = get_run(db, parts[2])
            if not run:
                raise ValueError("campaign run not found")
            result = decide(db, parts[2], actor, "approved" if parts[1] == "y" else "rejected")
        from crm_instagram_triggers_v1 import record_run_stage
        record_run_stage(run["snapshot"],"APPROVAL_GRANTED" if result["status"]=="approved" else "BLOCKED","" if result["status"]=="approved" else "operator_rejected")
        if result["status"] == "approved" and run["snapshot"].get("execution_mode") == "adaptive_v1":
            if os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") == "1" and os.getenv("CRM_ADAPTIVE_INSTAGRAM_ENABLED") == "1":
                from crm_campaign_autorun_v1 import tick
                try:
                    outcome = tick(parts[2], dry_run=False, max_recipients=1)
                    processed = outcome.get("processed") or []
                    if processed and processed[0].get("status") == "accepted":
                        outcome = tick(parts[2], dry_run=False, max_recipients=1)
                        processed = outcome.get("processed") or []
                    return {"message": "CRM кампанія: approved · " + str(processed[0].get("status") if processed else outcome.get("status"))}
                except Exception as exc:
                    return {"message": "CRM кампанія: approved · execution requires review: " + type(exc).__name__}
        return {"message": "CRM кампанія: " + result["status"] + " (без негайної відправки)"}
    parts = callback_data.split(":")
    if len(parts) != 3 or parts[0] != "crmout" or parts[1] not in {"y", "n"} or len(parts[2]) != 32:
        raise ValueError("invalid CRM button")
    draft_id = parts[2]
    if not all(c in "0123456789abcdef" for c in draft_id):
        raise ValueError("invalid draft identifier")
    if parts[1] == "n":
        reject(draft_id, actor)
        return {"message": "CRM: відхилено"}
    result = approve_and_send(draft_id, actor)
    return {"message": "Instagram: " + result["status"]}

def notify_admin(draft):
    """Send a review request to configured admin chat, never to a customer."""
    chat = os.getenv("CRM_OUTBOX_ADMIN_CHAT_ID", "").strip()
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("TG_BOT_TOKEN") or "").strip()
    if not chat or not token or not os.getenv("CRM_OUTBOX_ADMIN_USER_IDS"):
        raise PermissionError("Content Planner admin chat, users or token missing")
    text = ("🔔 Instagram CRM · підтвердження\n"
            "Воронка: " + str(draft["funnel_id"]) + "\n"
            "Крок: " + str(draft["step_order"]) + "\n"
            "Recipient ID: " + str(draft["recipient_id"]) + "\n\n"
            + draft["text"])
    keyboard = {"inline_keyboard": [[
        {"text": "✅ Підтвердити і відправити", "callback_data": "crmout:y:" + draft["id"]},
        {"text": "❌ Відхилити", "callback_data": "crmout:n:" + draft["id"]}
    ]]}
    r = requests.post("https://api.telegram.org/bot" + token + "/sendMessage",
        json={"chat_id": chat, "text": text, "reply_markup": keyboard}, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError("Telegram notification failed")
    return {"notified": True, "telegram_message_id": (data.get("result") or {}).get("message_id")}

@contextmanager
def _run_db():
    """Campaign approvals are independent from per-message Instagram outbox."""
    path = Path(__file__).resolve().parent / "data" / "crm_campaign_run_approvals.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=15)
    db.execute("PRAGMA busy_timeout=15000")
    try:
        with db:
            yield db
    finally:
        db.close()


def stage_campaign_and_notify(run_id, snapshot):
    """Stage immutable batch; one Telegram confirmation for the whole run.

    Caller must supply explicit, permissioned recipient IDs and all steps.
    No outbound to customers takes place here.
    """
    with _run_db() as db:
        run = stage(db, run_id, snapshot)
    if run["status"] != "pending":
        return {**run, "notified": False, "reason": "not_pending"}
    chat = os.getenv("CRM_OUTBOX_ADMIN_CHAT_ID", "").strip()
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("TG_BOT_TOKEN") or "").strip()
    if not chat or not token or not os.getenv("CRM_OUTBOX_ADMIN_USER_IDS"):
        raise PermissionError("Content Planner admin chat, users or token missing")
    # Reserve notification before network I/O; ambiguous Telegram timeouts need review.
    with _run_db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS crm_run_notifications_v1(run_id TEXT PRIMARY KEY,status TEXT NOT NULL)")
        if not db.execute("INSERT OR IGNORE INTO crm_run_notifications_v1 VALUES(?,'sending')",(run_id,)).rowcount:
            return {**run,"notified":False,"reason":"notification_already_claimed"}
    preview = [str(x.get("text") or x.get("title") or x.get("type") or x.get("step_type") or "")[:160]
               for x in snapshot["steps"]]
    text = ("📋 CRM · погодження всієї кампанії\n"
            "Кампанія: " + str(snapshot["campaign_id"]) + "\n"
            "Канал: " + str(snapshot["channel"]) + "\n"
            "Отримувачів: " + str(len(snapshot["audience"])) + "\n"
            "Кроків: " + str(len(snapshot["steps"])) + "\n"
            "Сценарій: \n" + "\n".join(str(i + 1) + ". " + v for i, v in enumerate(preview)) +
            "\n\nПісля погодження застосовуються всі затверджені кроки. "
            "Надсилання дозволене лише після окремих перевірок згоди, правил каналу та відмов.")
    keyboard = {"inline_keyboard": [[
        {"text": "✅ Схвалити всю кампанію", "callback_data": "crmrun:y:" + run_id},
        {"text": "❌ Відхилити", "callback_data": "crmrun:n:" + run_id}
    ]]}
    response = requests.post("https://api.telegram.org/bot" + token + "/sendMessage",
        json={"chat_id": chat, "text": text[:3900], "reply_markup": keyboard}, timeout=15)
    response.raise_for_status()
    body = response.json()
    if not body.get("ok"):
        raise RuntimeError("Telegram campaign notification failed")
    with _run_db() as db:
        db.execute("UPDATE crm_run_notifications_v1 SET status='sent' WHERE run_id=?",(run_id,))
    return {**run, "notified": True, "telegram_message_id": (body.get("result") or {}).get("message_id")}
