"""Authenticated Telegram update adapter for CRM campaign graph inbound.

Not a public route. The hosting Telegram webhook must pass its configured
X-Telegram-Bot-Api-Secret-Token header to this adapter and use the same bot
whose private-chat bindings exist in CRM. No outgoing Telegram calls.
"""
import hmac

from crm_campaign_graph_inbound_v1 import accept_verified_inbound


def accept_telegram_update(connect, update, *, received_secret, configured_secret):
    if not isinstance(configured_secret, str) or not configured_secret:
        raise PermissionError("telegram_webhook_secret_not_configured")
    if not isinstance(received_secret, str) or not hmac.compare_digest(
        received_secret, configured_secret
    ):
        raise PermissionError("invalid_telegram_webhook_secret")
    if not isinstance(update, dict):
        raise ValueError("telegram_update_must_be_object")
    update_id = update.get("update_id")
    if type(update_id) is not int or update_id < 0:
        raise ValueError("telegram_update_id_required")
    message = update.get("message")
    if not isinstance(message, dict):
        return {"status": "ignored_non_message", "advanced": 0}
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if (chat.get("type") != "private" or sender.get("is_bot") or
            str(chat.get("id") or "") != str(sender.get("id") or "")):
        return {"status": "ignored_non_private_or_bot", "advanced": 0}
    if not isinstance(message.get("text"), str) or not message["text"].strip():
        return {"status": "ignored_non_text", "advanced": 0}
    if type(message.get("message_id")) is not int:
        return {"status": "ignored_missing_message_id", "advanced": 0}
    from crm_telegram_campaign_invites_v1 import handle_verified_start
    invitation = handle_verified_start(connect, update, verified_by_adapter=True)
    if invitation is not None:
        return invitation
    return accept_verified_inbound(
        connect, channel="telegram", provider_sender_id=str(chat["id"]),
        provider_event_id="telegram:" + str(update_id),
        verified_by_adapter=True, message_text=message['text']
    )
