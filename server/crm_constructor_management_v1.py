"""Authenticated constructor list management. Never sends or erases execution history."""
from datetime import datetime, timezone

from fastapi import Depends, HTTPException

DRAFTS = "crm_marketing_campaign_drafts_v3"
ARCHIVE = "crm_constructor_archive_v1"
GRAPH = "crm_campaign_technical_graph_v3"
SESSIONS = "crm_campaign_graph_sessions_v1"


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _active_sessions(db, cid, tables):
    if SESSIONS not in tables:
        return 0
    return db.execute(
        f"SELECT COUNT(*) FROM {SESSIONS} WHERE campaign_id=? "
        "AND status != 'completed' AND status NOT LIKE 'paused:%'", (cid,)
    ).fetchone()[0]


def _referenced(db, cid, tables):
    # A constructor may have sessions, receipts, approvals, funnel bindings,
    # course links or future CRM records. Do not cascade into any of them.
    for table in sorted(tables - {DRAFTS, ARCHIVE, GRAPH}):
        if not table.startswith("crm_"):
            continue
        columns = [r[1] for r in db.execute("PRAGMA table_info(" + _quote(table) + ")")]
        refs = {c for c in columns if c.endswith("campaign_id") or c in
                ("draft_id", "campaign_draft_id", "wizard_draft_id")}
        refs.update(r[3] for r in db.execute("PRAGMA foreign_key_list(" + _quote(table) + ")")
                    if r[2] == DRAFTS)
        for column in refs:
            if db.execute("SELECT 1 FROM " + _quote(table) + " WHERE " +
                          _quote(column) + "=? LIMIT 1", (cid,)).fetchone():
                return True
    if GRAPH in tables and db.execute(
        f"SELECT 1 FROM {GRAPH} WHERE campaign_id<>? AND instr(graph_json,?)>0 LIMIT 1",
        (cid, cid)
    ).fetchone():
        return True
    return False


def register_constructor_management(router, auth, connect, ensure_drafts):
    @router.get("/marketing-wizard/v3/constructor-drafts", dependencies=[Depends(auth)])
    def constructor_list():
        db = connect()
        try:
            ensure_drafts(db)
            tables = _tables(db)
            archived = ({r[0] for r in db.execute(f"SELECT campaign_id FROM {ARCHIVE}")}
                        if ARCHIVE in tables else set())
            rows = db.execute(
                f"SELECT id,title,product_id,scenario,audience,goal,channel,status,updated_at "
                f"FROM {DRAFTS} ORDER BY created_at DESC"
            ).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                item["archived"] = item["id"] in archived
                items.append(item)
            return {"items": items, "outbound": False}
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/constructor-drafts/{cid}/manage", dependencies=[Depends(auth)])
    def manage_constructor(cid: str, body: dict):
        action = body.get("action")
        if action not in ("archive", "restore", "delete") or body.get("confirmed") is not True:
            raise HTTPException(422, "explicit_constructor_confirmation_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            ensure_drafts(db)
            row = db.execute(f"SELECT * FROM {DRAFTS} WHERE id=?", (cid,)).fetchone()
            if not row:
                raise HTTPException(404, "campaign_not_found")
            if row["title"] != body.get("expected_title"):
                raise HTTPException(409, "draft_changed_reload")
            tables = _tables(db)
            if action == "archive":
                if _active_sessions(db, cid, tables):
                    raise HTTPException(409, "pause_or_complete_graph_sessions_first")
                # Even a paused session may have a transport claim in flight.
                if {"crm_graph_telegram_drafts_v1", "crm_telegram_outbox"} <= tables:
                    if db.execute("""SELECT 1 FROM crm_graph_telegram_drafts_v1 g
                         JOIN crm_telegram_outbox o ON o.id=g.draft_id
                         WHERE g.campaign_id=? AND o.status='sending' LIMIT 1""", (cid,)).fetchone():
                        raise HTTPException(409, "delivery_in_progress")
                db.execute(f"CREATE TABLE IF NOT EXISTS {ARCHIVE} ("
                           "campaign_id TEXT PRIMARY KEY, archived_at TEXT NOT NULL)")
                db.execute(f"INSERT OR IGNORE INTO {ARCHIVE} VALUES(?,?)",
                           (cid, datetime.now(timezone.utc).isoformat()))
            elif action == "restore":
                if ARCHIVE in tables:
                    db.execute(f"DELETE FROM {ARCHIVE} WHERE campaign_id=?", (cid,))
            else:
                if row["scenario"] != "constructor" or row["status"] != "draft":
                    raise HTTPException(409, "only_unused_constructor_drafts_can_be_deleted")
                if _referenced(db, cid, tables):
                    raise HTTPException(409, "campaign_has_history_archive_instead")
                # The only removable child is the unused technical draft itself.
                if GRAPH in tables:
                    db.execute(f"DELETE FROM {GRAPH} WHERE campaign_id=?", (cid,))
                if ARCHIVE in tables:
                    db.execute(f"DELETE FROM {ARCHIVE} WHERE campaign_id=?", (cid,))
                db.execute(f"DELETE FROM {DRAFTS} WHERE id=?", (cid,))
            db.commit()
            return {"id": cid, "action": action, "outbound": False}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
