"""Opt-in standalone course runtime; no Telegram polling or server restart."""
import os
import time
import logging
import fcntl
from pathlib import Path
from crm_course_worker_v1 import tick
from crm_course_delivery_v1 import init_delivery

def run_once(connect, *, worker=tick):
    if os.getenv('CRM_COURSE_WORKER_ENABLED') != '1':
        return []
    db=connect()
    try:
        with db:
            init_delivery(db)
        return worker(db)
    finally:
        db.close()

def main():
    if os.getenv('CRM_COURSE_WORKER_ENABLED') != '1':
        return
    from routes.crm_api_v1 import db_connect, _crm_db_path
    lock_path=Path(str(_crm_db_path().resolve())+'.course-worker.lock')
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            try:
                for order,step,status in run_once(db_connect):
                    logging.info('course order=%s step=%s status=%s',order,step,status)
            except Exception as exc:
                logging.error('course tick failed: %s',type(exc).__name__)
            time.sleep(30)

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    main()
