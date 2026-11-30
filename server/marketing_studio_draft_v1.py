"""Carry private revision-zero studio work into the first saved text revision.

Never promote a draft asset to public/verified status. Keep original voice files.
Called inside the existing first-text-version database transaction.
"""
import json
import shutil
from uuid import uuid4

from fastapi import HTTPException


def carry_first_studio_revision(db, cid, tid):
    from marketing_voice_zonos3_v1 import LOCK, scope

    if not LOCK.acquire(blocking=False):
        raise HTTPException(409, "studio_voice_busy_save_text_later")
    try:
        original, target = scope(cid, tid, 0), scope(cid, tid, 1)
        if original.is_dir() and not target.exists():
            temporary = target.parent / (target.name + ".draft-copy-" + uuid4().hex)
            try:
                shutil.copytree(original, temporary, ignore=shutil.ignore_patterns("*.pointer"))
                for path in temporary.glob("*.json"):
                    item = json.loads(path.read_text())
                    if isinstance(item, dict) and item.get("revision") == 0:
                        item["revision"] = 1
                        path.write_text(json.dumps(item, ensure_ascii=False))
                temporary.rename(target)
            except (OSError, ValueError):
                shutil.rmtree(temporary, ignore_errors=True)
                raise HTTPException(409, "studio_draft_voice_copy_failed") from None
        # The studio tables might not exist yet for a text-only installation.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marketing_studio_card_v1'").fetchone():
            db.execute("""UPDATE marketing_studio_card_v1 AS s SET revision=1
                WHERE s.campaign_id=? AND s.content_id=? AND s.revision=0
                  AND NOT EXISTS (SELECT 1 FROM marketing_verified_asset_v1 v WHERE v.asset_id=s.asset_id)
                  AND NOT EXISTS (SELECT 1 FROM marketing_selected_asset_v1 x WHERE x.asset_id=s.asset_id)""",
                       (cid, tid))
        from marketing_director_project_v1 import carry_first_revision
        carry_first_revision(db,cid,tid)
    finally:
        LOCK.release()
