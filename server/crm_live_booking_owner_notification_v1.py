"""Best-effort, idempotent owner alert for pending live CRM consultations.

Never approves a booking or creates a Google Calendar event. The owner uses
the existing authenticated CRM consultation confirmation endpoint.
"""
import os
import sqlite3

def notify_pending_booking(db, booking_id, contact_id, campaign, start, end, kind, run_id):
    from crm_consultation_booking_v1 import ALLOWED_KINDS
    import requests
    chat = os.getenv("CRM_OUTBOX_ADMIN_CHAT_ID", "").strip()
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("TG_BOT_TOKEN") or "").strip()
    if not chat or not token or not os.getenv("CRM_OUTBOX_ADMIN_USER_IDS", "").strip():
        return {"status":"not_configured"}
    db.execute("""CREATE TABLE IF NOT EXISTS crm_booking_pending_owner_alerts_v1 (
        booking_id TEXT PRIMARY KEY, sent_at TEXT NOT NULL
    )""")
    db.commit()
    if db.execute("SELECT 1 FROM crm_booking_pending_owner_alerts_v1 WHERE booking_id=?",(booking_id,)).fetchone():
        return {"status":"already_sent"}
    row = db.execute("SELECT status FROM crm_consultation_bookings WHERE booking_id=?",(booking_id,)).fetchone()
    if not row or row[0] != "pending":
        return {"status":"not_pending"}
    try:
        contact = db.execute("SELECT display_name FROM crm_contacts WHERE id=?",(str(contact_id),)).fetchone()
    except sqlite3.OperationalError:
        contact = None
    name = str(contact[0] or contact_id)[:160] if contact else str(contact_id)[:160]
    product = str(campaign.get("product_name") or "")[:160]
    message = ("📅 CRM · нова заявка на консультацію (ПОТРІБНЕ ПОГОДЖЕННЯ)"
        + "\nКлієнт: " + name
        + "\nПродукт: " + product
        + "\nПочаток: " + start.strftime("%d.%m.%Y о %H:%M")
        + "\nЗавершення: " + end.strftime("%H:%M")
        + "\nЧасовий пояс: Europe/Berlin"
        + "\nТривалість: " + str(ALLOWED_KINDS[kind]) + " хв"
        + "\nBooking ID: " + str(booking_id)
        + "\nCRM contact ID: " + str(contact_id)
        + "\nCampaign run: " + str(run_id)
        + "\n\nЗаявка лише pending. Подію в Google Calendar НЕ створено."
        + "\nПідтвердження: авторизований CRM API POST /api/crm/consultations/{booking_id}/confirm"
        + "\nТіло: owner_approved=true; для БВ додатково learning_interest_verified=true після перевірки."
    )
    response = requests.post("https://api.telegram.org/bot" + token + "/sendMessage",
        json={"chat_id":chat,"text":message[:4000]},timeout=15)
    response.raise_for_status()
    value = response.json()
    if not value.get("ok") or not (value.get("result") or {}).get("message_id"):
        raise RuntimeError("pending_booking_alert_not_confirmed")
    db.execute("INSERT OR IGNORE INTO crm_booking_pending_owner_alerts_v1(booking_id,sent_at) VALUES(?,datetime('now'))",(booking_id,))
    db.commit()
    return {"status":"sent"}
