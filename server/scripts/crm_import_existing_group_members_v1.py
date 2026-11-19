"""One-time import of EXISTING members using an authorized Telegram user session.

Requires explicit operator authorization and Telegram API credentials stored locally.
Never sends messages, joins groups, or reads message bodies.
Install optional dependency: pip install telethon
"""
from __future__ import annotations
import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import load_dotenv
from crm_core_v1 import connect, ingest_lead
from crm_context_memory_v1 import add_fact

async def run(args):
    # CRM_EXCLUSION_LIST_LOAD_V1
    _crm_exclusion_file = ROOT / 'data/crm_excluded_telegram_ids.txt'
    if not _crm_exclusion_file.is_file():
        raise RuntimeError('CRM exclusion list missing; import blocked')
    _crm_excluded_ids = {
        value.strip()
        for value in _crm_exclusion_file.read_text(encoding='utf-8').splitlines()
        if value.strip()
    }
    if len(_crm_excluded_ids) < 8 or not all(value.isdigit() for value in _crm_excluded_ids):
        raise RuntimeError('CRM exclusion list invalid; import blocked')
    try:
        from telethon import TelegramClient
    except ImportError as exc:
        raise SystemExit("Install Telethon in the server venv: pip install telethon") from exc
    api_id=os.getenv("TELEGRAM_API_ID","").strip()
    api_hash=os.getenv("TELEGRAM_API_HASH","").strip()
    group=os.getenv("CRM_WARM_GROUP_CHAT_ID","").strip()
    if not api_id or not api_hash or not group:
        raise SystemExit("Set TELEGRAM_API_ID, TELEGRAM_API_HASH and CRM_WARM_GROUP_CHAT_ID in .env")
    session=Path(os.getenv("CRM_TELEGRAM_USER_SESSION",str(ROOT/"data"/"crm_member_import.session")))
    session.parent.mkdir(parents=True,exist_ok=True)
    async with TelegramClient(str(session),int(api_id),api_hash) as client:
        me=await client.get_me()
        if getattr(me,"bot",False):
            raise SystemExit("An authorized user account is required, not a bot token")
        entity=await client.get_entity(int(group))
        if getattr(entity,"broadcast",False) or not getattr(entity,"megagroup",False) and not getattr(entity,"title",None):
            raise SystemExit("Configured destination is not a group")
        db=connect(os.getenv("CRM_DB_PATH",str(ROOT/"data"/"crm_v1.sqlite")))
        scanned=created=existing=skipped=0
        try:
            async for user in client.iter_participants(entity):
                scanned+=1
                if getattr(user,"bot",False) or getattr(user,"deleted",False):
                    skipped+=1
                    continue
                uid=str(user.id)
                row=db.execute("SELECT contact_id FROM crm_identities WHERE platform=? AND external_id=?",
                               ("telegram_user",uid)).fetchone()
                name=(" ".join(filter(None,[user.first_name,user.last_name]))
                      or user.username or "")[:200]
                if args.dry_run:
                    created+=not bool(row)
                    existing+=bool(row)
                    continue
                # CRM_TELEGRAM_EXCLUSION_GUARD_V1
                if str(uid) in _crm_excluded_ids:
                    continue
                contact=ingest_lead(db,platform="telegram_user",external_id=uid,
                                    event_id="warm-group:"+group+":"+uid,
                                    display_name=name,event_type="warm_group_member")
                add_fact(db,contact_id=contact,kind="interest",value="warm_group_member",
                         source="telegram_group_membership",
                         evidence_ref="group:"+group+":user:"+uid)
                if row: existing+=1
                else: created+=1
            print({"group_id":group,"scanned":scanned,"created":created,
                   "existing":existing,"skipped":skipped,"dry_run":args.dry_run,
                   "outbound_sent":0,"scope":"members_visible_to_authorized_account"},flush=True)
        finally:
            db.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    if args.dry_run==args.apply:
        p.error("Specify exactly one of --dry-run or --apply")
    load_dotenv(ROOT/".env")
    asyncio.run(run(args))

if __name__=="__main__":
    main()
