"""Worker runner. Transport adapters must be explicitly supplied by deployment."""
import logging
import os
import threading
from marketing_publication_worker_v1 import claim, finish, expire, heartbeat
from marketing_campaign_content_v1 import get

log=logging.getLogger(__name__)

def run_once(connect, transports):
    db=connect()
    try:
        expire(db)
        job=claim(db,set(transports))
        if not job:
            return False
        item=get(db,job["campaign_id"],job["content_id"])
    finally:
        db.close()
    stop=threading.Event()
    lost=threading.Event()
    def renew():
        while not stop.wait(30):
            try:
                conn=connect()
                try:
                    if not heartbeat(conn,job["id"],job["token"]):
                        lost.set()
                        return
                finally:
                    conn.close()
            except Exception:
                log.exception("Publication lease renewal failed")
                lost.set()
                return
    thread=threading.Thread(target=renew,daemon=True)
    thread.start()
    result={}
    try:
        if item["revision"]!=job["content_revision"] or item["status"]!="APPROVED":
            raise ValueError("approved_content_revision_changed")
        account_id=os.getenv("IG_USER_ID","").strip() if job["platform"]=="instagram" else None
        external_id=transports[job["platform"]](job,item)
        if not isinstance(external_id,str) or not external_id.strip():
            raise ValueError("missing_external_confirmation")
        result={"external_id":external_id,"account_id":account_id}
    except Exception as exc:
        log.warning("Publication outcome requires reconciliation: %s",type(exc).__name__)
        result={"error":type(exc).__name__}
    finally:
        stop.set()
        thread.join()
    if not lost.is_set():
        db=connect()
        try:
            finish(db,job["id"],job["token"],**result)
        finally:
            db.close()
    return True

def run_forever(connect, transports, stop, interval=5):
    if interval<1:
        raise ValueError("invalid_poll_interval")
    while not stop.is_set():
        try:
            run_once(connect,transports)
        except Exception:
            log.exception("Marketing publication worker iteration failed")
        stop.wait(interval)
