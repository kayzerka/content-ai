"""Store incoming Telegram Business messages in CRM V2.

No outbound operations. Business identities remain namespaced.
"""

from datetime import datetime, timezone


def store_business_message(db, *, message, normalized, contact_id):
    if not isinstance(message, dict):
        raise ValueError("invalid_message")

    platform = normalized["platform"]
    if not platform.startswith("telegram_business:"):
        raise ValueError("invalid_business_platform")

    connection = str(message.get("business_connection_id") or "")
    if platform != "telegram_business:" + connection:
        raise ValueError("connection_mismatch")

    chat = message.get("chat") or {}
    sender = message.get("from") or {}

    chat_id = str(chat.get("id") or "")
    sender_id = str(sender.get("id") or "")
    message_id = str(message.get("message_id") or "")

    if (
        chat.get("type") != "private"
        or not chat_id
        or not sender_id
        or chat_id != sender_id
        or sender_id != normalized["external_id"]
        or message_id != normalized["message_id"]
    ):
        raise ValueError("message_identity_mismatch")

    body = message.get("text")
    if not isinstance(body, str):
        body = message.get("caption")

    if not isinstance(body, str):
        body = ""

    timestamp = message.get("date")
    if isinstance(timestamp, (int, float)):
        occurred_at = datetime.fromtimestamp(
            timestamp, timezone.utc
        ).isoformat()
    else:
        occurred_at = datetime.now(timezone.utc).isoformat()

    existing = db.execute(
        """
        SELECT contact_id
        FROM crm_v2_messages
        WHERE platform=? AND chat_id=? AND message_id=?
        """,
        (platform, chat_id, message_id),
    ).fetchone()

    if existing:
        if existing[0] != contact_id:
            raise ValueError("existing_message_contact_mismatch")
        return "duplicate"

    db.execute(
        """
        INSERT INTO crm_v2_messages
        (platform, chat_id, message_id, contact_id,
         direction, message_text, occurred_at, classification)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            platform,
            chat_id,
            message_id,
            contact_id,
            "incoming",
            body,
            occurred_at,
            "unclassified",
        ),
    )

    return "created"
