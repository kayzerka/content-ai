"""Authenticated endpoints for immutable, one-click approved campaign runs.

Creating a run notifies the operator in Telegram. No customer delivery occurs.
For scheduled dispatch use a separately configured worker; disabled by default.
"""
import hmac
import os
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from crm_campaign_run_approval_v1 import get_run
from crm_outbox_telegram_bridge_v1 import _run_db, stage_campaign_and_notify
from crm_campaign_autorun_v1 import tick

router = APIRouter(prefix="/api/crm/campaign-runs", tags=["crm-campaign-runs"])


def require_admin(authorization: str = Header(default="")):
    token = os.getenv("CRM_INSTAGRAM_OUTBOX_ADMIN_TOKEN", "").strip()
    if not token or not hmac.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(401, "admin token required")


class CampaignSnapshot(BaseModel):
    campaign_id: str = Field(min_length=1)
    channel: str = Field(min_length=1)
    audience: list[str] = Field(min_length=1)
    steps: list[dict] = Field(min_length=1)


@router.post("")
def stage_run(body: CampaignSnapshot, _: None = Depends(require_admin)):
    if len(body.audience) > 1000 or len(body.steps) > 100:
        raise HTTPException(422, "campaign too large")
    snapshot = body.model_dump() if hasattr(body, "model_dump") else body.dict()
    if snapshot["channel"] != "instagram":
        raise HTTPException(422, "only Instagram preview supported in V1")
    if not snapshot["campaign_id"].isdigit():
        raise HTTPException(422, "numeric funnel id required")
    if len(set(snapshot["audience"])) != len(snapshot["audience"]):
        raise HTTPException(422, "duplicate recipient IDs")
    if any(not recipient.isdigit() for recipient in snapshot["audience"]):
        raise HTTPException(422, "Instagram recipient IDs must be numeric")
    if any(not isinstance(step.get("step_order"), int) or
           not isinstance(step.get("step_type"), str) or
           (step.get("step_type") not in {"wait_delay", "send_ai_message"} and not isinstance(step.get("text"), str))
           for step in snapshot["steps"]):
        raise HTTPException(422, "each message step requires step_order, step_type and text")
    if len({step["step_order"] for step in snapshot["steps"]}) != len(snapshot["steps"]):
        raise HTTPException(422, "duplicate step orders")
    if sorted(step["step_order"] for step in snapshot["steps"]) != list(range(1, len(snapshot["steps"])+1)):
        raise HTTPException(422, "campaign must include contiguous steps starting at 1")
    # Preview the exact live configuration before operator confirmation.
    from crm_instagram_outbox_v1 import _step_text
    import funnel_core
    for step in snapshot["steps"]:
        live = funnel_core.get_step(int(snapshot["campaign_id"]), step["step_order"])
        if not live or live["step_type"] != step["step_type"]:
            raise HTTPException(409, "live step mismatch")
        if step["step_type"] in {"send_message", "send_dm", "send_telegram_invite", "send_free_gift", "send_cta"}:
            from crm_campaign_autorun_v1 import _message_for_step
            cfg = live.get("config") or {}
            delivery = cfg.get("delivery") or cfg.get("send_via") or "instagram"
            if delivery not in {"instagram", "telegram"}:
                raise HTTPException(409, "unsupported delivery channel")
            for recipient in snapshot["audience"]:
                actual_text = (_message_for_step(int(snapshot["campaign_id"]), recipient, live)
                               if delivery == "telegram" else _step_text(live))
                if step["text"] != actual_text:
                    raise HTTPException(409, "live step text mismatch")
            if step.get("delivery", delivery) != delivery:
                raise HTTPException(409, "live delivery channel mismatch")
        elif step["step_type"] == "wait_delay":
            if step.get("delay_seconds") != int((live.get("config") or {}).get("delay_seconds") or 3600):
                raise HTTPException(409, "delay changed")
        elif step["step_type"] == "send_ai_message":
            cfg = live.get("config") or {}
            if (step.get("prompt") != cfg.get("prompt") or
                    step.get("delivery") != (cfg.get("delivery") or cfg.get("send_via") or "telegram")):
                raise HTTPException(409, "AI prompt/delivery changed")
            if step.get("approved_text") is not None:
                if (step.get("delivery") != "telegram" or
                        not isinstance(step["approved_text"], str) or
                        not 0 < len(step["approved_text"].strip()) <= 4000 or
                        cfg.get("approved_text") != step["approved_text"]):
                    raise HTTPException(409, "AI message must match exact approved Telegram text")
        else:
            raise HTTPException(409, "unsupported step type")
    # A campaign is approved as a complete ordered scenario, never a partial
    # fragment that could skip earlier steps or omit terminal CTA.
    from crm_campaign_autorun_v1 import SEND_TYPES
    from crm_instagram_outbox_v1 import _eligible
    if any(not _eligible(recipient) for recipient in snapshot["audience"]):
        raise HTTPException(409, "recipient not on verified Meta allowlist")
    if any(step["step_type"] not in SEND_TYPES | {"wait_delay", "send_ai_message"} for step in snapshot["steps"]):
        raise HTTPException(409, "unsupported campaign step")
    run_id = uuid.uuid4().hex
    try:
        return stage_campaign_and_notify(run_id, snapshot)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(409, str(exc))


@router.get("/{run_id}")
def read_run(run_id: str, _: None = Depends(require_admin)):
    with _run_db() as db:
        run = get_run(db, run_id)
    if not run:
        raise HTTPException(404, "campaign run not found")
    return run


@router.post("/{run_id}/preview")
def preview(run_id: str, _: None = Depends(require_admin)):
    try:
        return tick(run_id, dry_run=True)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(409, str(exc))
