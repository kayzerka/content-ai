"""Immutable archive repair linkage; no replacement of old analysis bytes."""
from datetime import datetime
import json
from .models import CompletedAnalysis, ChartCalculationRequest, parse_stored_request
from .serialization import analysis_sha256

SCHEMA = """
CREATE TABLE IF NOT EXISTS horary_analysis_repairs_v2 (
    source_hash TEXT PRIMARY KEY NOT NULL REFERENCES horary_analyses(analysis_sha256),
    result_hash TEXT NOT NULL REFERENCES horary_analyses(analysis_sha256),
    created_at TEXT NOT NULL,
    CHECK(source_hash <> result_hash)
);
"""

def primary_error(completed):
    p=completed.primary_result or {}
    return p.get("model")=="MODERN_10" and p.get("status")=="CALCULATION_ERROR"

def current(repository, h):
    from .repository import validate_hash, PersistenceFailure
    validate_hash(h)
    first=repository.get(h)
    if first is None:return None
    con=repository._connect()
    try:
        row=con.execute("SELECT result_hash FROM horary_analysis_repairs_v2 WHERE source_hash=?",(h,)).fetchone()
    finally:con.close()
    if row is None:return first
    if not primary_error(first):raise PersistenceFailure("Repair source is not an errored analysis")
    result=repository.get(row["result_hash"])
    if result is None:raise PersistenceFailure("Repair target missing")
    verify(first,result)
    return result

def prepare(repository, h):
    from .repository import PersistenceFailure
    old=repository.get(h)
    if old is None:raise LookupError("Analysis not found")
    if not primary_error(old):raise ValueError("Only a technical calculation error is eligible for repair")
    con=repository._connect()
    try:
        row=con.execute("SELECT request_json FROM horary_analyses WHERE analysis_sha256=?",(h,)).fetchone()
        if row is None:raise LookupError("Stored request missing")
        request=parse_stored_request(row["request_json"])
    finally:con.close()
    if not isinstance(request,ChartCalculationRequest):raise ValueError("Stored typed request required")
    a=old.analysis.model_dump(mode="json");e=a["event"]
    if (request.question!=a["question"] or request.event.timezone!=e["timezone"]
            or request.event.latitude!=e["latitude"] or request.event.longitude!=e["longitude"]):
        raise ValueError("Archived request identity mismatch")
    dt=datetime.fromisoformat(e["local_datetime"])
    if dt.tzinfo is None or dt!=datetime.fromisoformat(e["utc_datetime"]):raise ValueError("Invalid archive instant")
    q=request.model_copy(update={"chart_time_source":"MANUAL","question_understood_at":dt,
        "event":request.event.model_copy(update={"datetime":dt})})
    q=ChartCalculationRequest.model_validate_json(q.model_dump_json())
    if q.semantic_metadata!=request.semantic_metadata or q.house!=request.house:
        raise ValueError("Repair changed stored semantic contract")
    return old,q

def verify(old,new):
    if not isinstance(new,CompletedAnalysis):raise ValueError("Recalculation incomplete")
    a=old.analysis.model_dump(mode="json");b=new.analysis.model_dump(mode="json")
    if not primary_error(old) or old.analysis_sha256==new.analysis_sha256:
        raise ValueError("No repaired revision")
    if any(a[k]!=b[k] for k in ("question","event","chart","house_resolution")):
        raise ValueError("Repair changed original question, instant, chart or house")
    if analysis_sha256(new.analysis)!=new.analysis_sha256:
        raise ValueError("Repair integrity mismatch")
    p=new.primary_result or {}
    if p.get("model")!="MODERN_10" or p.get("status")=="CALCULATION_ERROR":
        raise ValueError("MODERN_10 calculation still unavailable")
    return new

def persist(repository,old,request,new):
    from datetime import timezone
    verify(old,new)
    # First persist via existing validated immutable repository contract.
    # An interruption before linking cannot rewrite or damage the source.
    repository.save(request,new)
    con=repository._connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT INTO horary_analysis_repairs_v2(source_hash,result_hash,created_at) VALUES(?,?,?) ON CONFLICT(source_hash) DO NOTHING",
                (old.analysis_sha256,new.analysis_sha256,datetime.now(timezone.utc).isoformat()))
    finally:con.close()
    return current(repository,old.analysis_sha256)
