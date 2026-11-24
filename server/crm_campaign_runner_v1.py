"""Explicit campaign worker. One Telegram approval covers the full immutable run.

Start with --loop only after enabling CRM_CAMPAIGN_AUTORUN_ENABLED=1.
Single-process lock prevents duplicate loops on the same Mac.
"""
import argparse
import fcntl
import json
import os
import time
from pathlib import Path

# Load the same configuration as FastAPI BEFORE importing funnel_core.
# Otherwise a separate worker may silently open a different SQLite DB.
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env", override=False)

from crm_outbox_telegram_bridge_v1 import _run_db
from crm_campaign_run_approval_v1 import ensure_schema
from crm_campaign_autorun_v1 import tick


def approved_run_ids():
    """Only new, explicitly generated campaign funnels may run in this worker."""
    import funnel_core as funnel
    funnel.init_funnel_db()
    with funnel.db() as fc:
        found = fc.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='crm_generated_campaign_funnels_v1'"
        ).fetchone()
        if not found:
            return []
        allowed = {
            str(row[0]): str(row[1]) for row in fc.execute(
                "SELECT funnel_id,campaign_id FROM crm_generated_campaign_funnels_v1"
            ).fetchall()
        }
    if not allowed:
        return []
    with _run_db() as db:
        ensure_schema(db)
        rows = db.execute(
            "SELECT run_id,campaign_id,snapshot_json FROM crm_campaign_run_approvals_v1 "
            "WHERE status='approved' ORDER BY approved_at ASC"
        ).fetchall()
    verified = []
    for run_id, funnel_id, raw in rows:
        if str(funnel_id) not in allowed:
            continue
        try:
            snapshot = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if (snapshot.get("source") == "generated_campaign_v1"
                and snapshot.get("generated_campaign_id") == allowed[str(funnel_id)]):
            verified.append(run_id)
    return verified


def execute_cycle(*, dry_run=True):
    results = []
    for run_id in approved_run_ids():
        results.append(tick(run_id, dry_run=dry_run))
    return {"dry_run": dry_run, "runs": results}


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preview", action="store_true")
    group.add_argument("--once", action="store_true")
    group.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=int, default=30,
                        help="poll interval, seconds (10..3600)")
    args = parser.parse_args()
    if not 10 <= args.interval <= 3600:
        parser.error("--interval must be between 10 and 3600 seconds")
    if (args.once or args.loop) and os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") != "1":
        parser.error("live worker disabled by CRM_CAMPAIGN_AUTORUN_ENABLED")
    if args.preview or args.once:
        print(json.dumps(execute_cycle(dry_run=args.preview), ensure_ascii=False, indent=2))
        return

    path = Path(__file__).resolve().parent / "data" / "crm_campaign_worker.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("another campaign worker is already running")
        print("CRM CAMPAIGN WORKER: RUNNING (no action without approved runs)", flush=True)
        while True:
            try:
                report = execute_cycle(dry_run=False)
                print(json.dumps(report, ensure_ascii=False), flush=True)
            except Exception as exc:
                print("CRM CAMPAIGN WORKER ERROR:", type(exc).__name__, flush=True)
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
