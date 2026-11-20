"""Telegram Business update normalization for CRM.

No user-account login, no MTProto scraping, no outbound messages.
Only process updates delivered to a bot via authorized Business connection.
See https://core.telegram.org/bots/api
"""
from __future__ import annotations

import hashlib
import hmac
import json


def verify_webhook_secret(header_value: str | None, expected: str) -> bool:
    if not expected or len(expected) < 16 or not header_value:
        return False
    return hmac.compare_digest(header_value, expected)


def normalize_business_update(update: dict, *, owner_user_id: int | None = None) -> dict | None:
    """Return lead activity for incoming private customer messages only.

    Business connections are namespaced to avoid conflating accounts.
    Edits/deletions are not treated as new inquiries.
    """
    message = update.get("business_message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    connection = message.get("business_connection_id")
    message_id = message.get("message_id")
    if chat.get("type") != "private" or not connection or message_id is None:
        return None
    if owner_user_id is None or sender.get("is_bot") or not sender.get("id") or str(sender["id"]) == str(owner_user_id):
        return None
    # Private incoming Business chats must identify the same customer as sender.
    # Never attribute forwarded or mismatched chat identities to a customer.
    if not chat.get("id") or str(chat["id"]) != str(sender["id"]):
        return None
    # A business owner's own outgoing messages must not create customer leads.
    if message.get("sender_business_bot") or message.get("is_automatic_forward"):
        return None
    return {
        "platform": "telegram_business:" + str(connection),
        "external_id": str(sender["id"]),
        "event_id": str(chat.get("id")) + ":" + str(message_id),
        "display_name": " ".join(
            str(sender.get(k) or "").strip()
            for k in ("first_name", "last_name")
        ).strip()[:200],
        "event_type": "inquiry",
        "message_id": str(message_id),
        "business_connection_id": str(connection),
    }


def normalize_bot_private_update(update: dict) -> dict | None:
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or sender.get("is_bot"):
        return None
    if not sender.get("id") or message.get("message_id") is None:
        return None
    return {
        "platform": "telegram_bot",
        "external_id": str(sender["id"]),
        "event_id": str(chat.get("id")) + ":" + str(message["message_id"]),
        "display_name": " ".join(
            str(sender.get(k) or "").strip()
            for k in ("first_name", "last_name")
        ).strip()[:200],
        "event_type": "inquiry",
    }


def safe_ingest_update(db, update: dict, *, business_enabled: bool = False,
                       owner_user_id: int | None = None) -> str | None:
    """Caller must verify webhook secret and authorized business connection.

    business_enabled is only set by trusted server configuration.
    """
    normalized = (
        normalize_business_update(update, owner_user_id=owner_user_id) if business_enabled
        else normalize_bot_private_update(update)
    )
    if not normalized:
        return None
    from crm_core_v1 import ingest_lead
    allowed = ("platform", "external_id", "event_id", "display_name", "event_type")
    return ingest_lead(db, **{k: normalized[k] for k in allowed})
