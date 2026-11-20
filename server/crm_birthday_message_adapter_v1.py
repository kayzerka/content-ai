"""Normalize professional CRM messages for birthday capture.

This adapter does not send messages, authorize chats, or create contacts.
"""

from crm_v2_core import ingest_message

PLATFORMS = frozenset(
    ("instagram", "telegram", "facebook")
)


def process_professional_message(
    db, *,
    platform,
    chat_id,
    message_id,
    contact_id,
    direction,
    text,
    occurred_at=None,
):
    if platform not in PLATFORMS:
        return {
            "status": "skipped",
            "reason": "unsupported_platform",
        }

    if direction not in ("incoming", "outgoing"):
        return {
            "status": "skipped",
            "reason": "invalid_direction",
        }

    if not all((
        str(chat_id or "").strip(),
        str(message_id or "").strip(),
        str(contact_id or "").strip(),
    )):
        return {
            "status": "skipped",
            "reason": "missing_identity",
        }

    # The existing CRM enforces professional-chat allowlisting,
    # contact existence, and message deduplication.
    # Birthday capture is invoked by ingest_message only
    # after these checks succeed.
    return ingest_message(
        db,
        platform=platform,
        chat_id=str(chat_id),
        message_id=str(message_id),
        contact_id=str(contact_id),
        direction=direction,
        text=str(text or ""),
        occurred_at=occurred_at,
    )


def meta_message_identity(event, *, owner_id):
    """Resolve Meta message direction without guessing client identity.

    Supports Instagram and Facebook Messenger webhook messaging events.
    """
    message = event.get("message") or {}
    sender = str(
        (event.get("sender") or {}).get("id") or ""
    )
    recipient = str(
        (event.get("recipient") or {}).get("id") or ""
    )
    owner = str(owner_id or "")

    if not owner or not sender or not recipient:
        return None

    is_echo = bool(
        message.get("is_echo")
        or event.get("is_echo")
    )

    if is_echo:
        if sender != owner or recipient == owner:
            return None
        direction = "outgoing"
        client_id = recipient
    else:
        if recipient != owner or sender == owner:
            return None
        direction = "incoming"
        client_id = sender

    mid = str(message.get("mid") or "")

    if not mid:
        return None

    return {
        "client_external_id": client_id,
        "message_id": mid,
        "direction": direction,
        "text": str(message.get("text") or ""),
    }
