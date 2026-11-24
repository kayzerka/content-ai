"""Explicitly invoked campaign scheduler (one operator approval per run).

This module never runs on import. Use --preview or --once from a deliberate
worker process. Live sending stays disabled unless the autorun feature flag
is explicitly enabled in the worker environment.
"""
import argparse
import json
import os

from crm_outbox_telegram_bridge_v1 import _run_db
from crm_campaign_run_approval_v1 import ensure_schema
from crm_campaign_autorun_v1 import tick


def approved_run_ids():
    with _run_db() as db:
        ensure_schema(db)
        rows = db.execute(
            "SELECT run_id FROM crm_campaign_run_approvals_v1 "
            "WHERE status='approved' ORDER BY approved_at ASC"
        ).fetchall()
    return [row[0] for row in rows]


def execute_cycle(*, dry_run=True):
    results = []
    for run_id in approved_run_ids():
        results.append(tick(run_id, dry_run=dry_run))
    return {"dry_run": dry_run, "runs": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true", help="read-only campaign inspection")
    parser.add_argument("--once", action="store_true", help="run one explicitly enabled worker cycle")
    args = parser.parse_args()
    if args.preview == args.once:
        parser.error("choose exactly one of --preview or --once")
    if args.once and os.getenv("CRM_CAMPAIGN_AUTORUN_ENABLED") != "1":
        parser.error("live worker cycle disabled by CRM_CAMPAIGN_AUTORUN_ENABLED")
    print(json.dumps(execute_cycle(dry_run=args.preview), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
