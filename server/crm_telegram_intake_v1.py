"""Safe Telegram-to-CRM intake.

No Telegram API calls, outbound messages, orders or payments.
"""
import os
from pathlib import Path

from crm_core_v1 import connect, ingest_lead

ROOT = Path(__file__).resolve().parent
EXCLUSIONS = ROOT / "data/crm_excluded_telegram_ids.txt"


def capture_inbound_context(db, **kwargs):
    # Older deployments may not include the optional context extension.
    try:
        from crm_auto_context_capture_v1 import capture_inbound_context as capture
    except ModuleNotFoundError as exc:
        if exc.name != "crm_auto_context_capture_v1":
            raise
        return None
    return capture(db, **kwargs)


def excluded_ids():
    if not EXCLUSIONS.is_file():
        raise RuntimeError("CRM exclusion list is missing")
    return {
        line.strip()
        for line in EXCLUSIONS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def intake_update(update, db_path=None):
    if not isinstance(update, dict):
        return {"handled": False, "reason": "invalid_update"}

    message = update.get("message")
    if not isinstance(message, dict):
        return {"handled": False, "reason": "not_new_message"}

    chat = message.get("chat") or {}
    sender = message.get("from") or {}

    if chat.get("type") != "private":
        return {"handled": False, "reason": "not_private"}

    if sender.get("is_bot"):
        return {"handled": False, "reason": "bot_sender"}

    user_id = str(sender.get("id") or "").strip()
    chat_id = str(chat.get("id") or "").strip()
    message_id = str(message.get("message_id") or "").strip()

    if not user_id or not chat_id or not message_id:
        return {"handled": False, "reason": "missing_identity"}

    if user_id != chat_id:
        return {"handled": False, "reason": "identity_mismatch"}

    if user_id in excluded_ids():
        return {"handled": False, "reason": "excluded"}

    name = " ".join(
        str(sender.get(key) or "").strip()
        for key in ("first_name", "last_name")
    ).strip()[:200]

    if not name:
        name = str(sender.get("username") or "").strip()[:200]

    path = db_path or os.getenv(
        "CRM_DB_PATH", str(ROOT / "data/crm_v1.sqlite")
    )

    db = connect(path)
    try:
        # Preserve existing historical Telegram identity platforms.
        matches = db.execute(
            """
            SELECT DISTINCT contact_id
            FROM crm_identities
            WHERE external_id=?
              AND platform IN ('telegram', 'telegram_user', 'telegram_bot')
            """,
            (user_id,),
        ).fetchall()

        if len(matches) > 1:
            return {
                "handled": False,
                "reason": "identity_conflict",
            }

        existing = matches[0] if matches else None

        if existing:
            contact_id = existing["contact_id"]

            # Link bot identity to the existing CRM contact.
            with db:
                db.execute(
                    """
                    INSERT OR IGNORE INTO crm_identities
                    (platform, external_id, contact_id)
                    VALUES ('telegram_bot', ?, ?)
                    """,
                    (user_id, contact_id),
                )

                db.execute(
                    """
                    INSERT OR IGNORE INTO crm_events
                    (id, contact_id, source, event_type,
                     external_event_id, occurred_at)
                    VALUES (
                        lower(hex(randomblob(16))),
                        ?, 'telegram_bot', 'inquiry', ?,
                        strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    )
                    """,
                    (contact_id, f"{chat_id}:{message_id}"),
                )
        else:
            contact_id = ingest_lead(
                db,
                platform="telegram_bot",
                external_id=user_id,
                event_id=f"{chat_id}:{message_id}",
                display_name=name,
                event_type="inquiry",
            )

        with db:
            capture_inbound_context(
                db, contact_id=contact_id,
                text=message.get("text") or message.get("caption") or "",
                source="telegram_bot", evidence_ref=f"{chat_id}:{message_id}",
            )
        return {
            "handled": True,
            "contact_id": contact_id,
            "existing": bool(existing),
        }
    finally:
        db.close()


def intake_business_update(update, db_path=None):
    """Opt-in Telegram Business intake with connection allowlist and owner guard.

    Does not merge Business identities with bot identities, does not send.
    Webhook authentication must be enforced by the caller before this function.
    """
    from crm_telegram_business_v1 import normalize_business_update
    if not isinstance(update, dict) or not isinstance(update.get("business_message"), dict):
        return {"handled": False, "reason": "not_business_message"}
    if os.getenv("CRM_TELEGRAM_BUSINESS_ENABLED") != "1":
        return {"handled": False, "reason": "business_disabled"}
    allowed = {v.strip() for v in os.getenv("CRM_TELEGRAM_BUSINESS_CONNECTION_IDS", "").split(",") if v.strip()}
    owner = os.getenv("CRM_TELEGRAM_BUSINESS_OWNER_USER_ID", "").strip()
    if not allowed or not owner.isdecimal():
        return {"handled": False, "reason": "business_configuration_missing"}
    message = update["business_message"]
    if str(message.get("business_connection_id") or "") not in allowed:
        return {"handled": False, "reason": "business_connection_not_allowed"}
    normalized = normalize_business_update(update, owner_user_id=int(owner))
    if normalized is None:
        return {"handled": False, "reason": "business_message_ineligible"}
    if normalized["external_id"] in excluded_ids():
        return {"handled": False, "reason": "excluded"}
    path = db_path or os.getenv("CRM_DB_PATH", str(ROOT / "data/crm_v1.sqlite"))
    db = connect(path)
    try:
        # Namespaced identities: never automatically merge bot and business users.
        cid = ingest_lead(db, **{key: normalized[key] for key in
            ("platform", "external_id", "event_id", "display_name", "event_type")})
        from crm_telegram_business_message_storage_v1 import store_business_message
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS crm_v2_messages (
                platform TEXT NOT NULL, chat_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
                direction TEXT NOT NULL, message_text TEXT NOT NULL,
                occurred_at TEXT NOT NULL, classification TEXT NOT NULL,
                PRIMARY KEY(platform, chat_id, message_id)
            )""")
            store_business_message(db, message=message, normalized=normalized,
                                   contact_id=cid)
            capture_inbound_context(
                db, contact_id=cid,
                text=message.get("text") or message.get("caption") or "",
                source="telegram_business",
                evidence_ref=normalized["platform"] + ":" + normalized["event_id"],
            )
        return {"handled": True, "contact_id": cid, "platform": "telegram_business"}
    finally:
        db.close()
