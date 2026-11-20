
"""CRM multichannel API. Draft creation only; no delivery."""

import sqlite3
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from routes.crm_api_v1 import admin_auth
from crm_channel_router_v2 import (
    resolve_contact_channel,
)
from crm_multichannel_draft_service_v1 import (
    prepare_contact_draft,
)
from crm_multichannel_draft_repository_v1 import (
    save_draft,
)

DB_PATH = (
    Path(__file__).resolve().parent
    / "data/crm_v1.sqlite"
)

router = APIRouter(
    prefix="/api/crm/multichannel",
    tags=["crm-multichannel"],
    dependencies=[Depends(admin_auth)],
)

class DraftRequest(BaseModel):
    contact_id: str = Field(min_length=1)
    message_text: str = Field(min_length=1)
    incoming_channel: str | None = None

@router.get("/contacts/{contact_id}/channels")
def contact_channels(contact_id: str):
    try:
        return resolve_contact_channel(
            contact_id,
            db_path=DB_PATH,
        )
    except (ValueError, sqlite3.Error) as exc:
        raise HTTPException(422, str(exc)) from exc

@router.post("/drafts")
def create_multichannel_draft(item: DraftRequest):
    try:
        draft = prepare_contact_draft(
            item.contact_id,
            item.message_text,
            incoming_channel=item.incoming_channel,
            db_path=DB_PATH,
        )

        if draft["status"] != "PENDING_MANUAL_APPROVAL":
            raise HTTPException(
                409,
                detail={
                    "status": draft["status"],
                    "sent": False,
                },
            )

        saved = save_draft(DB_PATH, draft)

        return {
            **saved,
            "requires_approval": True,
            "delivery_enabled": False,
        }

    except HTTPException:
        raise
    except (ValueError, PermissionError, sqlite3.Error) as exc:
        raise HTTPException(422, str(exc)) from exc

@router.get("/drafts")
def list_multichannel_drafts(limit: int = 50):
    limit = max(1, min(limit, 100))

    with sqlite3.connect(
        DB_PATH.resolve().as_uri() + "?mode=ro",
        uri=True,
    ) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT id,contact_id,platform,destination_id,
                   message_text,status,created_at,approved_at
            FROM crm_v2_message_drafts
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return {
        "items": [dict(row) for row in rows],
        "count": len(rows),
    }
