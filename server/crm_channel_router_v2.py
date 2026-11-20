"""CRM multichannel routing. No outbound network operations."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data/crm_v1.sqlite"

CHANNEL_TYPES = {
    "instagram": "direct",
    "telegram": "chat",
    "facebook": "messenger",
    "youtube": "comment_reply",
}

# These indicate integration configuration, NOT permission to send.
CONFIGURED = {"instagram", "telegram"}


def resolve_contact_channel(
    contact_id,
    incoming_channel=None,
    db_path=None,
    youtube_context=None,
):
    if not contact_id:
        raise ValueError("contact_id required")

    if incoming_channel is not None and incoming_channel not in CHANNEL_TYPES:
        raise ValueError("unsupported incoming channel")

    path = Path(db_path) if db_path else DB_PATH

    with sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
    ) as db:
        identities = db.execute(
            """
            SELECT platform, external_id
            FROM crm_identities
            WHERE contact_id=?
            """,
            (contact_id,),
        ).fetchall()

        bindings = db.execute(
            """
            SELECT destination_kind, chat_id,
                   business_connection_id
            FROM crm_telegram_bindings
            WHERE contact_id=?
              AND confirmed_at IS NOT NULL
            """,
            (contact_id,),
        ).fetchall()

    available = {}

    for platform, external_id in identities:
        if platform not in CHANNEL_TYPES or not external_id:
            continue

        # Do not silently choose among conflicting identities.
        if platform in available:
            available[platform]["ambiguous"] = True
            continue

        available[platform] = {
            "destination_id": str(external_id),
            "channel_type": CHANNEL_TYPES[platform],
            "configured": platform in CONFIGURED,
            "send_ready": False,
            "ambiguous": False,
        }

    if len(bindings) == 1:
        kind, chat_id, business_id = bindings[0]
        if chat_id and kind in ("bot", "business"):
            available["telegram"] = {
                "destination_id": str(chat_id),
                "channel_type": "chat",
                "destination_kind": kind,
                "business_connection_id": business_id,
                "configured": True,
                "send_ready": False,
                "ambiguous": False,
            }

    elif len(bindings) > 1:
        available["telegram"] = {
            "destination_id": None,
            "channel_type": "chat",
            "configured": True,
            "send_ready": False,
            "ambiguous": True,
        }

    context = youtube_context or {}

    if "youtube" in available:
        available["youtube"]["context"] = {
            "video_id": context.get("video_id"),
            "comment_id": context.get("comment_id"),
            "parent_comment_id": context.get("parent_comment_id"),
        }

    if incoming_channel is not None:
        selected = (
            incoming_channel
            if incoming_channel in available
            else None
        )
    elif len(available) == 1:
        selected = next(iter(available))
    else:
        selected = None

    selected_info = available.get(selected, {})

    if not selected:
        status = "CHANNEL_SELECTION_REQUIRED"
    elif selected_info.get("ambiguous"):
        status = "AMBIGUOUS_DESTINATION"
    elif not selected_info.get("configured"):
        status = "NOT_CONNECTED"
    elif selected == "youtube" and not context.get("comment_id"):
        status = "COMMENT_CONTEXT_REQUIRED"
    else:
        status = "CHANNEL_SELECTED"

    return {
        "contact_id": contact_id,
        "available_channels": available,
        "selected_channel": selected,
        "status": status,
        "requires_approval": True,
        "automatic_send_allowed": False,
    }
