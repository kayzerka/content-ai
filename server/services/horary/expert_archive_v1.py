"""Persist only reviewed Expert generations in the existing HORAR SQLite database."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

SCHEMA = """
CREATE TABLE IF NOT EXISTS horary_expert_generations (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    generation_id TEXT UNIQUE NOT NULL,
    analysis_sha256 TEXT NOT NULL REFERENCES horary_analyses(analysis_sha256) ON DELETE CASCADE,
    generated_at TEXT NOT NULL,
    expert_json TEXT NOT NULL,
    content_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS horary_expert_generations_latest
ON horary_expert_generations(analysis_sha256, sequence DESC);
"""

def accepted(result):
    if not isinstance(result, dict):
        return False
    if result.get("mode") != "AI_VALIDATED_PROSE" or result.get("expert_review") != {"accepted": True, "issues": []}:
        return False
    draft = result.get("expert_draft") or {}
    if not result.get("primary_status") or draft.get("primary_status") != result["primary_status"]:
        return False
    rows = draft.get("paragraphs")
    if not isinstance(rows, list) or not rows or not result.get("sections"):
        return False
    client = next((r for r in rows if r.get("section") == "CLIENT_EXPLANATION"), None)
    if client is not None:
        text = client.get("text", "").strip()
        if not text or result.get("client_answer") != text or (result.get("client_explanation") or {}).get("text") != text:
            return False
    return True

def envelope(h, result, generation_id, stamp, digest, sequence):
    return {"analysis_sha256": h, "expert_interpretation": result,
            "expert_generation": {"generation_id": generation_id, "generated_at": stamp,
                                  "content_sha256": digest, "sequence": sequence}}

def latest(repository, h):
    from .repository import PersistenceFailure, validate_hash
    validate_hash(h)
    con = repository._connect()
    try:
        row = con.execute(
            "SELECT g.* FROM horary_expert_generations g JOIN horary_analyses a "
            "ON a.analysis_sha256=g.analysis_sha256 WHERE g.analysis_sha256=? "
            "ORDER BY g.sequence DESC LIMIT 1", (h,)).fetchone()
        if row is None:
            return None
        raw = row["expert_json"]
        if hashlib.sha256(raw.encode()).hexdigest() != row["content_sha256"]:
            raise PersistenceFailure("Expert archive integrity failure")
        result = json.loads(raw)
        if not accepted(result):
            raise PersistenceFailure("Stored Expert generation is not reviewed")
        return envelope(h, result, row["generation_id"], row["generated_at"], row["content_sha256"], row["sequence"])
    except (sqlite3.Error, ValueError, TypeError) as exc:
        raise PersistenceFailure("Cannot read Expert generation") from exc
    finally:
        con.close()

def save(repository, h, result):
    from .repository import PersistenceFailure, validate_hash
    validate_hash(h)
    if not accepted(result):
        raise PersistenceFailure("Refusing unreviewed Expert generation")
    raw = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    gid = str(uuid4())
    stamp = datetime.now(timezone.utc).isoformat()
    con = repository._connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM horary_analyses WHERE analysis_sha256=?", (h,)).fetchone() is None:
                raise PersistenceFailure("Expert parent analysis missing")
            cur = con.execute(
                "INSERT INTO horary_expert_generations(generation_id,analysis_sha256,generated_at,expert_json,content_sha256) VALUES(?,?,?,?,?)",
                (gid,h,stamp,raw,digest))
            seq = cur.lastrowid
        return envelope(h,result,gid,stamp,digest,seq)
    except sqlite3.Error as exc:
        raise PersistenceFailure("Cannot save Expert generation") from exc
    finally:
        con.close()

def complete_response(repository, h, result):
    if accepted(result):
        return save(repository,h,result)
    previous = latest(repository,h)
    if previous is not None:
        previous["generation_attempt"] = {"status":"REJECTED_PREVIOUS_RETAINED"}
        return previous
    return {"analysis_sha256":h,"expert_interpretation":result,
            "generation_attempt":{"status":"REJECTED_NO_PREVIOUS"}}

# HORAR_ADVISORY_RUNTIME_V12_R2
_previous_complete_response_v12_r2=complete_response

def complete_response(repository,h,result):
    response=_previous_complete_response_v12_r2(repository,h,result)
    attempt=response.get("generation_attempt")
    if attempt is None:
        return response
    # Retain the old reviewed generation, but never confuse it with the
    # newly rejected attempt or discard the reason of the rejection.
    if not isinstance(result,dict):
        result={}
    histories=result.get("scoped_attempt_history") or result.get("expert_attempt_history") or []
    stats=next((r.get("provider_call_budget") for r in reversed(histories)
                if isinstance(r,dict) and isinstance(r.get("provider_call_budget"),dict)),None)
    diagnostic=str(result.get("diagnostic") or "REJECTED_WITHOUT_DIAGNOSTIC")[:1200]
    detail={**attempt,"diagnostic":diagnostic,"new_generation_saved":False,
            "returned_generation_id":(response.get("expert_generation") or {}).get("generation_id"),
            "returned_sequence":(response.get("expert_generation") or {}).get("sequence")}
    if stats:
        detail["provider_call_budget"]={k:stats.get(k) for k in ("version","limit","calls","stages","error")}
    import logging
    logging.getLogger(__name__).warning("EXPERT_GENERATION_REJECTED hash=%s %s",h,json.dumps(detail,ensure_ascii=False))
    return {**response,"generation_attempt":detail}
