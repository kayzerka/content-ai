"""Scoped diagnostic events for synchronous local Director requests.
No transcript, credentials, or request body in progress/logs.
"""
import logging
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar

LOG=logging.getLogger("uvicorn.error")
ACTIVE=ContextVar("director_progress",default=None)
STATES={}
LOCK=threading.Lock()


def report(stage, **fields):
    key=ACTIVE.get()
    previous=None
    if key is not None:
        with LOCK:
            row=STATES.get(key)
            if row:
                now=time.monotonic()
                previous=(row["stage"],round(now-row["stage_started"],2))
                if stage=="deepseek_request" and row["stage"]=="rank_batch":
                    fields={**row["details"],**fields}
                row.update(stage=stage, details=fields, stage_started=now)
    if previous:
        LOG.info("director stage_finished=%s seconds=%s",*previous)
    LOG.info("director stage=%s %s",stage," ".join(f"{k}={v}" for k,v in fields.items()))


@contextmanager
def track(cid,tid,revision,operation_id):
    if not operation_id:
        yield
        return
    key=(cid,tid,revision,operation_id)
    now=time.monotonic()
    with LOCK:
        for old,row in list(STATES.items()):
            if row["stage"] in ("done","failed") and now-row["stage_started"]>900:
                STATES.pop(old,None)
        # Bound retained terminal events without evicting active requests.
        terminal=[k for k,r in STATES.items() if r["stage"] in ("done","failed")]
        for old in terminal[:max(0,len(STATES)-128)]:
            STATES.pop(old,None)
        STATES[key]={"stage":"checking","started":now,"stage_started":now,"details":{}}
    token=ACTIVE.set(key)
    try:
        yield
    except BaseException:
        report("failed")
        raise
    else:
        report("done")
    finally:
        ACTIVE.reset(token)


def status(cid,tid,revision,operation_id):
    with LOCK:
        row=STATES.get((cid,tid,revision,operation_id))
        if not row:
            return {"stage":"pending"}
        now=time.monotonic()
        return {"stage":row["stage"],"elapsed_seconds":round(now-row["started"],1),
                "stage_seconds":round(now-row["stage_started"],1),"details":dict(row["details"])}
