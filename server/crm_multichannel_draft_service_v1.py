
"""Prepare CRM multichannel drafts. No network or DB writes."""

from crm_channel_router_v2 import resolve_contact_channel
from crm_platform_content_adapter_v1 import prepare_content

CONTENT_TYPES = {
    "instagram": "direct",
    "telegram": "chat",
    "facebook": "messenger",
    "youtube": "comment_reply",
}

def prepare_contact_draft(
    contact_id,
    text,
    incoming_channel=None,
    db_path=None,
    youtube_context=None,
):
    route = resolve_contact_channel(
        contact_id,
        incoming_channel=incoming_channel,
        db_path=db_path,
        youtube_context=youtube_context,
    )

    platform = route["selected_channel"]

    if not platform:
        return {
            "contact_id": contact_id,
            "status": "CHANNEL_SELECTION_REQUIRED",
            "available_channels": route["available_channels"],
            "requires_approval": True,
            "automatic_send_allowed": False,
        }

    destination = route["available_channels"][platform]

    if route["status"] != "CHANNEL_SELECTED":
        return {
            "contact_id": contact_id,
            "platform": platform,
            "status": route["status"],
            "requires_approval": True,
            "automatic_send_allowed": False,
        }

    prepared = prepare_content(
        platform,
        CONTENT_TYPES[platform],
        text,
    )

    return {
        "contact_id": contact_id,
        "platform": platform,
        "destination_id": destination["destination_id"],
        "content_type": prepared["content_type"],
        "message_text": prepared["text"],
        "status": "PENDING_MANUAL_APPROVAL",
        "requires_approval": True,
        "automatic_send_allowed": False,
        "delivery_enabled": False,
    }
