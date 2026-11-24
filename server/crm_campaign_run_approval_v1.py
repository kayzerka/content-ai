"""Persistent, campaign-level approval registry.

A single operator approval authorizes the immutable campaign snapshot, not
individual messages. This module never sends messages. Delivery workers MUST
check is_authorized() before every outbound step and enforce channel policies,
recipient consent, stop/opt-out and platform messaging windows separately.
"""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone


def _canonical(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be a dictionary")
    required = ("campaign_id", "audience", "steps", "channel")
    if any(not snapshot.get(key) for key in required):
        raise ValueError("campaign_id, audience, steps and channel required")
    if not isinstance(snapshot["steps"], list) or not snapshot["steps"]:
        raise ValueError("nonempty steps required")
    if not isinstance(snapshot["audience"], list) or not snapshot["audience"]:
        raise ValueError("explicit recipient snapshot required")
    return json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(snapshot):
    return hashlib.sha256(_canonical(snapshot).encode("utf-8")).hexdigest()


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_run_approvals_v1 (
        run_id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL,
        snapshot_hash TEXT NOT NULL,
        snapshot_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','paused','revoked')),
        approved_by TEXT,
        approved_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")


def stage(db, run_id, snapshot):
    if not run_id or not isinstance(run_id, str):
        raise ValueError("run_id required")
    raw = _canonical(snapshot)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc).isoformat()
    with db:
        ensure_schema(db)
        db.execute("""INSERT OR IGNORE INTO crm_campaign_run_approvals_v1
            (run_id,campaign_id,snapshot_hash,snapshot_json,status,created_at,updated_at)
            VALUES (?,?,?,?, 'pending',?,?)""",
            (run_id, str(snapshot["campaign_id"]), digest, raw, now, now))
        row = db.execute(
            "SELECT snapshot_hash,status FROM crm_campaign_run_approvals_v1 WHERE run_id=?",
            (run_id,)
        ).fetchone()
        if row[0] != digest:
            raise ValueError("run_id already bound to a different campaign snapshot")
    return {"run_id": run_id, "snapshot_hash": digest, "status": row[1]}


def decide(db, run_id, actor, decision):
    if decision not in ("approved", "rejected", "paused", "revoked"):
        raise ValueError("invalid decision")
    if not actor:
        raise ValueError("operator identity required")
    now = datetime.now(timezone.utc).isoformat()
    with db:
        ensure_schema(db)
        if decision in ("approved", "rejected"):
            n = db.execute("""UPDATE crm_campaign_run_approvals_v1
                SET status=?,approved_by=?,approved_at=?,updated_at=?
                WHERE run_id=? AND status='pending'""",
                (decision, str(actor), now, now, run_id)).rowcount
        else:
            n = db.execute("""UPDATE crm_campaign_run_approvals_v1
                SET status=?,updated_at=?
                WHERE run_id=? AND status IN ('approved','paused')""",
                (decision, now, run_id)).rowcount
        if n != 1:
            raise ValueError("invalid or already decided run")
    return {"run_id": run_id, "status": decision}


def is_authorized(db, run_id, snapshot, recipient_id):
    """Fail closed on any mutation, unknown recipient or inactive approval."""
    ensure_schema(db)
    row = db.execute(
        "SELECT status,snapshot_hash,snapshot_json FROM crm_campaign_run_approvals_v1 WHERE run_id=?",
        (run_id,)
    ).fetchone()
    if not row or row[0] != "approved" or row[1] != fingerprint(snapshot):
        return False
    audience = snapshot["audience"]
    return str(recipient_id) in {str(r) for r in audience}

def get_run(db, run_id):
    """Read an approved/pending run and its immutable recipient/step snapshot."""
    ensure_schema(db)
    row = db.execute(
        "SELECT run_id,campaign_id,snapshot_hash,snapshot_json,status,approved_by,approved_at "
        "FROM crm_campaign_run_approvals_v1 WHERE run_id=?", (run_id,)
    ).fetchone()
    if row is None:
        return None
    return {
        "run_id": row[0], "campaign_id": row[1], "snapshot_hash": row[2],
        "snapshot": json.loads(row[3]), "status": row[4],
        "approved_by": row[5], "approved_at": row[6]
    }


def find_approved_run(db, campaign_id, recipient_id, snapshot=None):
    """Return the active immutable run for one recipient, fail closed on ambiguity."""
    ensure_schema(db)
    rows = db.execute(
        "SELECT run_id,snapshot_json FROM crm_campaign_run_approvals_v1 "
        "WHERE campaign_id=? AND status='approved' ORDER BY approved_at DESC",
        (str(campaign_id),)
    ).fetchall()
    matches = []
    for run_id, raw in rows:
        current = json.loads(raw)
        if snapshot is not None and fingerprint(current) != fingerprint(snapshot):
            continue
        if str(recipient_id) in {str(item) for item in current["audience"]}:
            matches.append(run_id)
    return matches[0] if len(matches) == 1 else None

def reconcile_adaptive_completion(db, run_id):
    """Close only approved single-recipient adaptive runs with settled terminal sessions."""
    from crm_adaptive_live_state_v1 import connect
    run = get_run(db, run_id)
    if not run or run["status"] != "approved":
        return False
    snap = run["snapshot"]
    if snap.get("execution_mode") != "adaptive_v1" or len(snap["audience"]) != 1:
        return False
    c = connect()
    try:
        row = c.execute("SELECT status,state FROM sessions WHERE run_id=? AND recipient=?", (run_id,str(snap["audience"][0]))).fetchone()
        if not row or row[0] not in ("stop","handoff"):
            return False
        if c.execute("SELECT 1 FROM turns WHERE run_id=? AND status IN ('claimed','drafted','sending','unknown') LIMIT 1",(run_id,)).fetchone():
            return False
        booking = json.loads(row[1]).get("booking") or {}
        outcome = "converted" if booking.get("phase") == "confirmed" and booking.get("booking_id") and booking.get("google_event_id") else "completed"
    finally:
        c.close()
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_run_completion_v1 (
            run_id TEXT PRIMARY KEY, outcome TEXT NOT NULL, completed_at TEXT NOT NULL)""")
        now = datetime.now(timezone.utc).isoformat()
        changed = db.execute("UPDATE crm_campaign_run_approvals_v1 SET status='revoked',updated_at=? WHERE run_id=? AND status='approved'",(now,run_id)).rowcount
        if changed:
            db.execute("INSERT OR IGNORE INTO crm_campaign_run_completion_v1 VALUES (?,?,?)",(run_id,outcome,now))
    return bool(changed)
