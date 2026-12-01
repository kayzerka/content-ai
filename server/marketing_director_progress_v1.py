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
    if stage in ("mobile_phase","whisper_percent","cut_video_progress","cut_audio_progress","render_frames") and (key is None or key[0]!="mobile"):
        return
    previous=None
    if key is not None:
        with LOCK:
            row=STATES.get(key)
            if row:
                now=time.monotonic()
                previous=(row["stage"],round(now-row["stage_started"],2))
                if stage=="deepseek_request" and row["stage"]=="rank_batch":
                    fields={**row["details"],**fields}
                if key[0]=="mobile":
                    if stage=="mobile_phase" and fields["phase"]!=row.get("phase"):
                        if row.get("phase"):
                            row.setdefault("phase_durations",{})[row["phase"]]=round(now-row["phase_started"],2)
                        row.update(phase=fields["phase"],phase_started=now,phase_fraction=None,rate_seconds=None)
                    if stage in ("done","failed"):
                        if row.get("phase"):
                            row.setdefault("phase_durations",{})[row["phase"]]=round(now-row["phase_started"],2)
                        row["finished"]=now
                    # Preserve elapsed time for repeated counter updates.
                    if stage==row["stage"]:
                        previous=None
                    else:
                        row["stage_started"]=now
                    row.update(stage=stage,details=fields)
                    if stage in ("whisper_percent","rank_batch_done","cut_video_progress","cut_audio_progress","render_frames"):
                        if stage=="whisper_percent":
                            fraction=fields.get("percent",0)/100
                        else:
                            fraction=fields.get("done",fields.get("batch",0))/max(1,fields.get("total",fields.get("batches",1)))
                        fraction=max(0,min(1,fraction))
                        elapsed=now-row.get("phase_started",row["started"])
                        row["phase_fraction"]=fraction
                        row["rate_seconds"]=round(elapsed*(1-fraction)/fraction,1) if fraction>=.05 and elapsed>=1 else None
                    elif stage in ("whisper_cache","select_passages"):
                        row.update(phase_fraction=1.0,rate_seconds=0.0)
                    elif stage=="provider_failed":
                        row.update(phase_fraction=None,rate_seconds=None,phase_started=now)
                else:
                    row.update(stage=stage, details=fields, stage_started=now)
    if previous:
        LOG.info("director stage_finished=%s seconds=%s",*previous)
    if stage in ("whisper_percent","cut_video_progress","cut_audio_progress","render_frames") and (key is None or key[0]!="mobile"):
        return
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
        now=row.get("finished",time.monotonic())
        return {"stage":row["stage"],"elapsed_seconds":round(now-row["started"],1),
                "stage_seconds":round(now-row["stage_started"],1),"details":dict(row["details"]),
                **({"phase":row.get("phase"),"phase_seconds":round(now-row.get("phase_started",row["started"]),1),
                    "phase_fraction":row.get("phase_fraction"),"stage_eta_seconds":row.get("rate_seconds"),
                    "phase_durations":dict(row.get("phase_durations",{}))} if cid=="mobile" else {})}
