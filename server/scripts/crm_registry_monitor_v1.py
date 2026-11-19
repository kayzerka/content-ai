"""Run CRM Telegram registry monitor independently of FastAPI.

python scripts/crm_registry_monitor_v1.py --once
python scripts/crm_registry_monitor_v1.py --interval 300
Never calls Telegram getUpdates; safe alongside existing bot polling/webhook.
"""
import argparse
import os
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import load_dotenv
from crm_core_v1 import connect
from crm_registry_sync_v1 import sync_registry

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--once",action="store_true")
    p.add_argument("--interval",type=int,default=300)
    args=p.parse_args()
    if not args.once and not 60 <= args.interval <= 86400:
        p.error("interval must be 60..86400 seconds")
    load_dotenv(ROOT/".env")
    registry=os.getenv("TELEGRAM_DB_PATH","").strip()
    if not registry:
        raise SystemExit("TELEGRAM_DB_PATH not configured")
    crm=os.getenv("CRM_DB_PATH",str(ROOT/"data"/"crm_v1.sqlite"))
    while True:
        try:
            db=connect(crm)
            try:
                result=sync_registry(db,registry)
                print(result,flush=True)
            finally:
                db.close()
        except Exception as exc:
            print("CRM REGISTRY MONITOR ERROR:",type(exc).__name__,str(exc)[:200],flush=True)
            if args.once:
                raise
        if args.once:
            break
        time.sleep(args.interval)

if __name__=="__main__":
    main()
