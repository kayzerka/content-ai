
"""Store multichannel drafts. No sending or approval."""

import sqlite3
import uuid
from datetime import datetime, timezone

ALLOWED_PLATFORMS = {
    "instagram", "telegram", "facebook", "youtube"
}

def save_draft(db_path, draft):
    if draft.get("status") != "PENDING_MANUAL_APPROVAL":
        raise ValueError("Draft is not ready for storage")

    if draft.get("automatic_send_allowed") is not False:
        raise PermissionError("Automatic sending must be disabled")

    if draft.get("delivery_enabled") is not False:
        raise PermissionError("Delivery must be disabled")

    platform = draft.get("platform")

    if platform not in ALLOWED_PLATFORMS:
        raise ValueError("Unsupported platform")

    contact_id = draft.get("contact_id")
    destination_id = draft.get("destination_id")
    message_text = draft.get("message_text")

    if not all((contact_id, destination_id, message_text)):
        raise ValueError("Missing required draft fields")

    draft_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(db_path) as db:
        db.execute(
            """
            INSERT INTO crm_v2_message_drafts(
                id, contact_id, platform, destination_id,
                message_text, status, created_at, approved_at
            ) VALUES (?, ?, ?, ?, ?, 'draft', ?, NULL)
            """,
            (
                draft_id, contact_id, platform,
                destination_id, message_text, now
            ),
        )

    return {
        "draft_id": draft_id,
        "platform": platform,
        "status": "draft",
        "sent": False,
    }
