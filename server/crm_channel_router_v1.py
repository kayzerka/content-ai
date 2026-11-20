
import sqlite3
from pathlib import Path

DB_PATH = (
    Path(__file__).resolve().parent
    / "data/crm_v1.sqlite"
)

SUPPORTED_CHANNELS = (
    "instagram",
    "telegram",
    "facebook",
)

def resolve_contact_channel(
    contact_id,
    incoming_channel=None,
    db_path=None,
):
    path = Path(db_path) if db_path else DB_PATH

    connection = sqlite3.connect(
        f"file:{path.resolve()}?mode=ro",
        uri=True,
    )

    try:
        identities = connection.execute(
            """
            SELECT platform, external_id
            FROM crm_identities
            WHERE contact_id=?
            """,
            (contact_id,),
        ).fetchall()

        bindings = connection.execute(
            """
            SELECT destination_kind, chat_id,
                   business_connection_id
            FROM crm_telegram_bindings
            WHERE contact_id=?
              AND confirmed_at IS NOT NULL
            """,
            (contact_id,),
        ).fetchall()
    finally:
        connection.close()

    channels = {}

    for platform, external_id in identities:
        if platform == "instagram" and external_id:
            channels["instagram"] = {
                "destination_id": external_id,
                "configured": True,
                "send_ready": False,
                "reason": "META_SEND_PERMISSION_NOT_VERIFIED",
            }

        if platform == "facebook" and external_id:
            channels["facebook"] = {
                "destination_id": external_id,
                "configured": False,
                "send_ready": False,
                "reason": "FACEBOOK_NOT_CONNECTED",
            }

    if bindings:
        kind, chat_id, business_id = bindings[0]

        if chat_id:
            channels["telegram"] = {
                "destination_id": str(chat_id),
                "destination_kind": kind,
                "business_connection_id": business_id,
                "configured": True,
                "send_ready": False,
                "reason": "EXPLICIT_APPROVAL_REQUIRED",
            }

    if incoming_channel == "telegram" and "telegram" in channels:
        selected = "telegram"
    elif incoming_channel == "instagram" and "instagram" in channels:
        selected = "instagram"
    elif incoming_channel == "facebook" and "facebook" in channels:
        selected = "facebook"
    elif len(channels) == 1:
        selected = next(iter(channels))
    else:
        selected = None

    return {
        "contact_id": contact_id,
        "available_channels": channels,
        "selected_channel": selected,
        "requires_approval": True,
        "automatic_send_allowed": False,
        "status": (
            "CHANNEL_SELECTED"
            if selected
            else "CHANNEL_SELECTION_REQUIRED"
        ),
    }
