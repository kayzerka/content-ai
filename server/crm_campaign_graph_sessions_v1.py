from crm_graph_takeover_v1 import hold_if_specialist, blocked, release
"""Durable, operator-controlled CRM campaign graph sessions.

This is a manual event bridge, NOT a webhook or outbound sender.
It persists graph snapshots and state transitions atomically in the CRM DB.
Inbound events are recorded as operator-attested until a provider webhook
adapter verifies them. No customer messages or funnel jobs are created.
"""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from crm_campaign_graph_engine_v1 import compile_graph, transition, GraphContractError, block_catalog, node_status, simulate_graph, graph_readiness, compile_channel_routes, simulate_channel_routes, test_all_routes


class GraphAIPreview(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)
    channel: str
    expected_revision: int = Field(ge=0)
    message: str = Field(min_length=1, max_length=8000)
    approved: bool = False
    allow_external: bool = False


def delivery_visit_revision(revision, events):
    for event in events:
        if event[0] not in ("pause","resume","release_automation") or event[1] != event[2]:
            break
        revision -= 1
    if revision < 0:
        raise ValueError("invalid_delivery_visit_revision")
    return revision


def compiled_terminal(session):
    compiled = compile_graph(json.loads(session["graph_json"]))
    return compiled["nodes"][session["node_id"]]["kind"] == "end"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_graph_sessions_v1 (
        campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL,
        channel TEXT NOT NULL, graph_json TEXT NOT NULL,
        node_id TEXT NOT NULL, status TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
        PRIMARY KEY(campaign_id,contact_id,channel)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_graph_events_v1 (
        campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL,
        channel TEXT NOT NULL, event_id TEXT NOT NULL,
        event_type TEXT NOT NULL, node_before TEXT NOT NULL,
        node_after TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(campaign_id,contact_id,channel,event_id)
    )""")


def bind_verified_order(db, *, campaign_id, contact_id, channel, node_id, order_id):
    """Caller owns the graph transaction. One order cannot fund two graph steps."""
    db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_graph_order_links_v1 (
        campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL, channel TEXT NOT NULL,
        node_id TEXT NOT NULL, order_id TEXT NOT NULL UNIQUE,
        PRIMARY KEY(campaign_id,contact_id,channel,node_id))""")
    existing = db.execute("""SELECT campaign_id,contact_id,channel,node_id
        FROM crm_campaign_graph_order_links_v1 WHERE order_id=?""", (order_id,)).fetchone()
    identity = (campaign_id,contact_id,channel,node_id)
    if existing and tuple(existing) != identity:
        raise ValueError("order_already_bound")
    bound = db.execute("""SELECT order_id FROM crm_campaign_graph_order_links_v1
        WHERE campaign_id=? AND contact_id=? AND channel=? AND node_id=?""", identity).fetchone()
    if bound and bound[0] != order_id:
        raise ValueError("payment_step_already_bound")
    db.execute("""INSERT OR IGNORE INTO crm_campaign_graph_order_links_v1
        VALUES(?,?,?,?,?)""", (*identity,order_id))


def verified_course_payment(db, *, contact_id, product_id, order_id):
    """Read only: verify ownership, immutable product binding and ledger total."""
    row = db.execute("""SELECT o.amount_minor,o.currency
        FROM crm_orders o JOIN crm_course_orders_v1 c ON c.order_id=o.id
        WHERE o.id=? AND o.contact_id=? AND c.product_id=?""",
        (order_id, contact_id, product_id)).fetchone()
    if not row or row[0] <= 0 or not row[1]:
        return False
    paid = db.execute("""SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments
        WHERE order_id=? AND currency=?""", (order_id,row[1])).fetchone()[0]
    return paid >= row[0]


def reconcile_graph_enrollment(db, *, campaign_id, contact_id, channel, course_key, order_id):
    """Reuse the paid-order enrollment contract, inside the graph transaction."""
    from crm_course_enrollment_v1 import reconcile_order
    row = db.execute("""SELECT c.product_id FROM crm_campaign_graph_order_links_v1 l
        JOIN crm_course_orders_v1 c ON c.order_id=l.order_id
        WHERE l.campaign_id=? AND l.contact_id=? AND l.channel=?
        AND l.order_id=? AND c.course_key=?""",
        (campaign_id,contact_id,channel,order_id,course_key)).fetchone()
    if not row or not verified_course_payment(db, contact_id=contact_id,
            product_id=row[0], order_id=order_id):
        return False
    if not reconcile_order(db, order_id):
        return False
    return bool(db.execute("""SELECT 1 FROM crm_course_enrollments_v1
        WHERE order_id=? AND contact_id=? AND course_key=?""",
        (order_id,contact_id,course_key)).fetchone())


def prepare_graph_course_access(db, *, campaign_id, contact_id, channel, course_key, order_id):
    """Prepare existing approval-gated delivery; do not claim access was sent."""
    from crm_course_delivery_v1 import plan_delivery
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_campaign_graph_order_links_v1'").fetchone():
        return False
    row = db.execute("""SELECT c.product_id FROM crm_campaign_graph_order_links_v1 l
        JOIN crm_course_orders_v1 c ON c.order_id=l.order_id
        JOIN crm_course_enrollments_v1 e ON e.order_id=l.order_id
        WHERE l.campaign_id=? AND l.contact_id=? AND l.channel=?
        AND l.order_id=? AND c.course_key=? AND e.contact_id=? AND e.course_key=?""",
        (campaign_id,contact_id,channel,order_id,course_key,contact_id,course_key)).fetchone()
    if not row or not verified_course_payment(db, contact_id=contact_id,
            product_id=row[0], order_id=order_id):
        return False
    try:
        return bool(plan_delivery(db, order_id))
    except (PermissionError, ValueError):
        return False


def confirmed_graph_course_access(db, *, campaign_id, contact_id, channel, course_key, order_id):
    """Individual access requires actual first lesson publication.
    Cohort invite delivery alone is not membership evidence: fail closed.
    """
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"crm_campaign_graph_order_links_v1", "crm_course_orders_v1",
            "crm_course_enrollments_v1", "crm_course_delivery_v1",
            "crm_orders", "crm_payments"}.issubset(tables):
        return False
    row = db.execute("""SELECT c.product_id,e.mode FROM crm_campaign_graph_order_links_v1 l
        JOIN crm_course_orders_v1 c ON c.order_id=l.order_id
        JOIN crm_course_enrollments_v1 e ON e.order_id=l.order_id
        WHERE l.campaign_id=? AND l.contact_id=? AND l.channel=?
        AND l.order_id=? AND c.course_key=? AND e.contact_id=? AND e.course_key=?""",
        (campaign_id,contact_id,channel,order_id,course_key,contact_id,course_key)).fetchone()
    if not row or row[1] != "INDIVIDUAL" or not verified_course_payment(
            db, contact_id=contact_id, product_id=row[0], order_id=order_id):
        return False
    return bool(db.execute("""SELECT 1 FROM crm_course_delivery_v1
        WHERE order_id=? AND step='LESSON_1' AND status='PUBLISHED'""",
        (order_id,)).fetchone())


from crm_campaign_graph_engine_v1 import delivery_text, delivery_document
from crm_presentation_pdf_v1 import attach_draft, draft_document, payload_hash, validate_graph_assets


def bind_sent_telegram_message(db, *, campaign_id, contact_id, channel, node, draft_id, expected_revision=None):
    """Advance only on an actual, uniquely consumed outbox delivery receipt."""
    if channel != "telegram" or node["kind"] not in ("message", "question", "presentation"):
        return False
    if node.get("attachment"):
        return False
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_telegram_outbox'").fetchone():
        return False
    row = db.execute("""SELECT message_text,telegram_message_id FROM crm_telegram_outbox
        WHERE id=? AND contact_id=? AND status='sent'""", (draft_id,contact_id)).fetchone()
    if not row or not row[1] or row[0] != delivery_text(node):
        return False
    try:
        document = delivery_document(node)
        if draft_document(db, draft_id) != document:
            return False
        if document:
            if expected_revision is None:
                return False
            events = db.execute("""SELECT event_type,node_before,node_after
                FROM crm_campaign_graph_events_v1 WHERE campaign_id=? AND contact_id=? AND channel=?
                ORDER BY rowid DESC""", (campaign_id,contact_id,channel)).fetchall()
            visit = delivery_visit_revision(expected_revision, events)
            current = db.execute("""SELECT draft_id FROM crm_graph_telegram_drafts_v1
                WHERE campaign_id=? AND contact_id=? AND channel=? AND revision BETWEEN ? AND ?""",
                (campaign_id,contact_id,channel,visit,expected_revision)).fetchall()
            if len(current) != 1 or current[0][0] != draft_id:
                return False
            digest = db.execute("SELECT message_hash FROM crm_telegram_outbox WHERE id=?", (draft_id,)).fetchone()
            if not digest or digest[0] != payload_hash(row[0], document):
                return False
    except ValueError:
        return False
    db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_telegram_receipts_v1 (
        draft_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL,
        channel TEXT NOT NULL, node_id TEXT NOT NULL)""")
    if db.execute("SELECT 1 FROM crm_graph_telegram_receipts_v1 WHERE draft_id=?", (draft_id,)).fetchone():
        return False
    db.execute("INSERT INTO crm_graph_telegram_receipts_v1 VALUES(?,?,?,?,?)",
               (draft_id,campaign_id,contact_id,channel,node["id"]))
    return True


class StartSession(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)
    channel: str
    confirm: bool = False


class OperatorEvent(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)
    channel: str
    event_id: str = Field(min_length=1, max_length=180)
    event_type: str
    expected_revision: int = Field(ge=0)
    approved: bool = False
    branch_label: str | None = None
    order_id: str | None = Field(default=None, min_length=1, max_length=120)
    draft_id: str | None = Field(default=None, min_length=1, max_length=120)


def register_graph_sessions(router, auth, connect):
    from crm_presentation_pdf_v1 import register_pdf_routes
    register_pdf_routes(router, auth, connect)

    @router.post('/marketing-wizard/v3/drafts/{cid}/graph-telegram-draft', dependencies=[Depends(auth)])
    def stage_graph_telegram(cid: str, body: OperatorEvent):
        if not body.approved or body.channel != "telegram":
            raise HTTPException(422, "explicit_telegram_approval_required")
        from crm_telegram_outbox_v1 import init_outbox
        import uuid
        db = connect()
        try:
            init_outbox(db)
            db.execute("BEGIN IMMEDIATE")
            _schema(db)
            _campaign(db, cid, body.channel)
            session = _read_session(db, cid, body.contact_id, body.channel)
            if session["revision"] != body.expected_revision or session["status"].startswith("paused:"):
                raise HTTPException(409, "graph_session_changed_or_paused")
            node = compile_graph(json.loads(session["graph_json"]))["nodes"][session["node_id"]]
            message = delivery_text(node)
            document = delivery_document(node)
            if node["kind"] not in ("message", "question", "presentation") or node.get("attachment") or not message.strip() or len(message)>(1024 if document else 4096):
                raise HTTPException(409, "supported_text_message_required")
            if document:
                try:
                    validate_graph_assets(db, {"nodes":[node]})
                except ValueError as exc:
                    raise HTTPException(409, str(exc)) from exc
            db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_telegram_drafts_v1(
                campaign_id TEXT, contact_id TEXT, channel TEXT, revision INTEGER,
                draft_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY(campaign_id,contact_id,channel,revision))""")
            # Control events increment revision but do not constitute a new visit.
            # Count trailing control events to recover the original visit revision.
            events = db.execute("""SELECT event_type,node_before,node_after
                FROM crm_campaign_graph_events_v1 WHERE campaign_id=? AND contact_id=? AND channel=?
                ORDER BY rowid DESC""",(cid,body.contact_id,body.channel)).fetchall()
            visit_revision = delivery_visit_revision(session["revision"],events)
            key = (cid,body.contact_id,body.channel,visit_revision)
            # Older versions may have staged under a later control revision.
            candidates = db.execute("""SELECT draft_id FROM crm_graph_telegram_drafts_v1
                WHERE campaign_id=? AND contact_id=? AND channel=? AND revision BETWEEN ? AND ?""",
                (*key,session["revision"])).fetchall()
            if len(candidates)>1:
                raise HTTPException(409,"multiple_delivery_drafts_manual_reconciliation_required")
            if candidates:
                db.commit()
                return {"draft_id":candidates[0][0],"duplicate":True,"outbound":False}
            existing = db.execute("""SELECT draft_id FROM crm_graph_telegram_drafts_v1
                WHERE campaign_id=? AND contact_id=? AND channel=? AND revision=?""",key).fetchone()
            if existing:
                db.commit()
                return {"draft_id":existing[0],"duplicate":True,"outbound":False}
            bindings = db.execute("""SELECT DISTINCT chat_id FROM crm_telegram_bindings
                WHERE contact_id=? AND destination_kind='bot' AND business_connection_id=''""",
                (body.contact_id,)).fetchall()
            if len(bindings)!=1:
                raise HTTPException(409, "unique_confirmed_bot_binding_required")
            draft_id = uuid.uuid4().hex
            now = _now()
            db.execute("""INSERT INTO crm_telegram_outbox(
                id,contact_id,destination_kind,chat_id,message_text,message_hash,status,created_by,created_at,updated_at)
                VALUES(?,?,'bot',?,?,?,'draft','graph-operator',?,?)""",
                (draft_id,body.contact_id,bindings[0][0],message,payload_hash(message,document),now,now))
            if document:
                attach_draft(db,draft_id,document)
            db.execute("INSERT INTO crm_graph_telegram_drafts_v1 VALUES(?,?,?,?,?)",(*key,draft_id))
            db.commit()
            return {"draft_id":draft_id,"duplicate":False,"outbound":False}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.get('/marketing-wizard/v3/graph-blocks', dependencies=[Depends(auth)])
    def graph_blocks():
        return {'items': block_catalog(), 'execution_enabled': False}

    @router.get('/marketing-wizard/v3/graph-resources', dependencies=[Depends(auth)])
    def graph_resources():
        """Read existing CRM catalogs; never provision resources."""
        db = connect()
        try:
            result = {}
            for name, table, key in (
                ("products", "crm_products", "id"),
                ("courses", "crm_course_catalog_v1", "course_key"),
                ("campaigns", "crm_marketing_campaign_drafts_v3", "id"),
            ):
                columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
                if key not in columns:
                    result[name] = []
                    continue
                title = next((field for field in ("title", "name", "product_id") if field in columns), key)
                result[name] = [{"id": str(row[0]), "title": str(row[1] or row[0])}
                                for row in db.execute(f"SELECT {key},{title} FROM {table} ORDER BY {title},{key} LIMIT 1000")]
            return {"items": result, "read_only": True}
        finally:
            db.close()

    @router.post('/marketing-wizard/v3/graph-readiness', dependencies=[Depends(auth)])
    def check_graph_readiness(body: dict):
        try:
            graph = body.get("graph")
            if isinstance(graph, dict) and "entries" in graph:
                routes = {channel: graph_readiness(route)
                          for channel, route in compile_channel_routes(graph).items()}
                return {"structurally_valid": True, "manual_execution_ready": False,
                        "automatic_execution_ready": False, "routes": routes,
                        "blockers": [{"reason": "multi_channel_activation_not_connected"}]}
            return graph_readiness(graph)
        except (GraphContractError, TypeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post('/marketing-wizard/v3/graph-simulate', dependencies=[Depends(auth)])
    def graph_simulate(body: dict):
        try:
            graph = body.get("graph")
            if isinstance(graph, dict) and "entries" in graph:
                if "channel" not in body:
                    return simulate_channel_routes(graph, body.get("events_by_channel", {}))
                routes = compile_channel_routes(graph)
                channel = body["channel"]
                if not isinstance(channel, str) or channel not in routes:
                    raise GraphContractError("invalid_simulation_channel")
                graph = routes[channel]
            return simulate_graph(graph, body.get("events", []),
                                  max_steps=body.get("max_steps", 100))
        except (GraphContractError, TypeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post('/marketing-wizard/v3/graph-test-all', dependencies=[Depends(auth)])
    def graph_test_all(body: dict):
        try:
            return test_all_routes(body.get("graph"))
        except (GraphContractError, TypeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

    def _campaign(db, cid, channel):
        if channel not in ("instagram", "telegram"):
            raise HTTPException(422, "unsupported_channel")
        row = db.execute(
            "SELECT id,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",
            (cid,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "campaign_not_found")
        if row["channel"] not in ("all", channel):
            raise HTTPException(422, "campaign_channel_mismatch")

    def _graph(db, cid, channel):
        present = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='crm_campaign_technical_graph_v3'"
        ).fetchone()
        row = (db.execute(
            "SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id=?",
            (cid,)
        ).fetchone() if present else None)
        if not row:
            raise HTTPException(409, "save_technical_graph_first")
        try:
            raw = json.loads(row["graph_json"])
            if "entries" in raw:
                routes = compile_channel_routes(raw)
                if channel not in routes:
                    raise GraphContractError("channel_entry_not_configured")
                raw = routes[channel]
            compiled = compile_graph(raw)
            validate_graph_assets(db,raw)
            return compiled, raw
        except (GraphContractError, ValueError, TypeError) as exc:
            raise HTTPException(422, "invalid_saved_graph: " + str(exc)) from exc

    def _read_session(db, cid, contact_id, channel):
        row = db.execute(
            "SELECT * FROM crm_campaign_graph_sessions_v1 "
            "WHERE campaign_id=? AND contact_id=? AND channel=?",
            (cid, contact_id, channel)
        ).fetchone()
        if not row:
            raise HTTPException(404, "graph_session_not_found")
        return dict(row)

    def _view(session):
        return {k: session[k] for k in (
            "campaign_id", "contact_id", "channel", "node_id",
            "status", "revision", "updated_at"
        )}

    @router.get("/marketing-wizard/v3/graph-ai-providers", dependencies=[Depends(auth)])
    def graph_ai_providers():
        from crm_graph_ai_router_v1 import provider_status
        return {"providers": provider_status(), "outbound": False}

    @router.post("/marketing-wizard/v3/graph-ai-probe", dependencies=[Depends(auth)])
    def graph_ai_probe(allow_external: bool = False):
        from crm_graph_ai_router_v1 import probe_providers
        return {"providers": probe_providers(allow_external=allow_external), "outbound": False}

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-ai-classify", dependencies=[Depends(auth)])
    def graph_ai_classify(cid: str, body: GraphAIPreview):
        from crm_graph_ai_router_v1 import classify_branch
        if not body.approved:
            raise HTTPException(422, "explicit_ai_approval_required")
        db = connect()
        try:
            _campaign(db,cid,body.channel)
            session = _read_session(db,cid,body.contact_id,body.channel)
            if session["revision"] != body.expected_revision or session["status"].startswith("paused:") or compiled_terminal(session):
                raise HTTPException(409,"graph_session_changed_or_paused")
            if blocked(db,body.contact_id,body.channel):
                raise HTTPException(409,"specialist_takeover_active")
            compiled = compile_graph(json.loads(session["graph_json"]))
            node = compiled["nodes"][session["node_id"]]
            labels = [edge["label"] for edge in compiled["outgoing"][session["node_id"]]]
        finally:
            db.close()
        try:
            result = classify_branch(node,body.message,labels,allow_external=body.allow_external)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503,str(exc)) from exc
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            current = _read_session(db,cid,body.contact_id,body.channel)
            if current["revision"] != body.expected_revision or current["node_id"] != session["node_id"]:
                raise HTTPException(409,"graph_session_changed")
            if blocked(db,body.contact_id,body.channel):
                raise HTTPException(409,"specialist_takeover_active")
            outcome = transition(compiled,session["node_id"],"operator_classification",approved=True,branch_label=result["branch_label"])
            if outcome["status"] != "advance":
                raise HTTPException(409,outcome["status"])
            target = outcome["next_node"]
            status = node_status(compiled,target)
            hold_if_specialist(db,body.contact_id,body.channel,compiled["nodes"][target]["kind"])
            stamp = _now()
            db.execute("UPDATE crm_campaign_graph_sessions_v1 SET node_id=?,status=?,revision=revision+1,updated_at=? WHERE campaign_id=? AND contact_id=? AND channel=?",
                       (target,status,stamp,cid,body.contact_id,body.channel))
            db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",
                       (cid,body.contact_id,body.channel,"ai:"+str(body.expected_revision),"ai_classification",session["node_id"],target,stamp))
            db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_ai_results_v1(
                campaign_id TEXT, contact_id TEXT, channel TEXT, node_id TEXT,
                revision INTEGER, provider TEXT, mode TEXT, output TEXT, created_at TEXT)""")
            db.execute("INSERT INTO crm_graph_ai_results_v1 VALUES (?,?,?,?,?,?,?,?,?)",
                       (cid,body.contact_id,body.channel,session["node_id"],session["revision"],result["provider"],result["mode"],result["output"],stamp))
            db.commit()
            return {**result,"node_id":target,"status":status,"revision":body.expected_revision+1}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-ai-preview", dependencies=[Depends(auth)])
    def graph_ai_preview(cid: str, body: GraphAIPreview):
        from crm_graph_ai_router_v1 import run_preview
        if not body.approved:
            raise HTTPException(422, "explicit_ai_approval_required")
        db = connect()
        try:
            _campaign(db, cid, body.channel)
            session = _read_session(db, cid, body.contact_id, body.channel)
            if session["revision"] != body.expected_revision or session["status"].startswith("paused:"):
                raise HTTPException(409, "graph_session_changed_or_paused")
            if compiled_terminal(session):
                raise HTTPException(409, "graph_session_completed")
            node = compile_graph(json.loads(session["graph_json"]))["nodes"][session["node_id"]]
            if blocked(db, body.contact_id, body.channel) and node.get("config", {}).get("ai_mode") not in ("analysis", "draft"):
                raise HTTPException(409, "specialist_takeover_active")
        finally:
            db.close()
        try:
            result = run_preview(node, body.message, allow_external=body.allow_external)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            current = _read_session(db, cid, body.contact_id, body.channel)
            if current["revision"] != body.expected_revision or current["node_id"] != session["node_id"]:
                raise HTTPException(409, "graph_session_changed")
            if blocked(db, body.contact_id, body.channel) and result["mode"] not in ("analysis", "draft"):
                raise HTTPException(409, "specialist_takeover_active")
            db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_ai_results_v1(
                campaign_id TEXT, contact_id TEXT, channel TEXT, node_id TEXT,
                revision INTEGER, provider TEXT, mode TEXT, output TEXT, created_at TEXT)""")
            db.execute("INSERT INTO crm_graph_ai_results_v1 VALUES (?,?,?,?,?,?,?,?,?)",
                (cid,body.contact_id,body.channel,session["node_id"],session["revision"],result["provider"],result["mode"],result["output"],_now()))
            db.commit()
        finally:
            db.close()
        return {**result, "node_id": session["node_id"], "revision": session["revision"], "outbound": False}

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-sessions",
                 dependencies=[Depends(auth)])
    def start_graph_session(cid: str, body: StartSession):
        if not body.confirm:
            raise HTTPException(422, "explicit_confirmation_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            _schema(db)
            _campaign(db, cid, body.channel)
            if not db.execute("SELECT 1 FROM crm_contacts WHERE id=?",
                              (body.contact_id,)).fetchone():
                raise HTTPException(422, "contact_not_found")
            existing = db.execute(
                "SELECT 1 FROM crm_campaign_graph_sessions_v1 "
                "WHERE campaign_id=? AND contact_id=? AND channel=?",
                (cid, body.contact_id, body.channel)
            ).fetchone()
            if existing:
                raise HTTPException(409, "graph_session_already_exists")
            compiled, raw = _graph(db, cid, body.channel)
            stamp = _now()
            initial_status = transition(compiled, compiled["start"], "initialize")["status"]
            hold_if_specialist(db, body.contact_id, body.channel, compiled["nodes"][compiled["start"]]["kind"])
            db.execute(
                "INSERT INTO crm_campaign_graph_sessions_v1 VALUES (?,?,?,?,?,?,?,?)",
                (cid, body.contact_id, body.channel,
                 json.dumps(raw, ensure_ascii=False), compiled["start"],
                 initial_status, 0, stamp)
            )
            db.commit()
            return {"campaign_id": cid, "contact_id": body.contact_id,
                    "channel": body.channel, "node_id": compiled["start"],
                    "status": initial_status, "revision": 0,
                    "outbound": False}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/graph-sessions",
                dependencies=[Depends(auth)])
    def list_graph_sessions(cid: str):
        db = connect()
        try:
            _schema(db)
            rows = db.execute("""SELECT campaign_id,contact_id,channel,node_id,status,
                revision,updated_at,graph_json FROM crm_campaign_graph_sessions_v1
                WHERE campaign_id=? ORDER BY updated_at DESC LIMIT 200""",(cid,)).fetchall()
            items = []
            for row in rows:
                session = dict(row)
                item = _view(session)
                compiled = compile_graph(json.loads(session["graph_json"]))
                node = compiled["nodes"][session["node_id"]]
                item["automation_blocked"] = blocked(db, session["contact_id"], session["channel"])
                item["delivery_permission"] = False
                if item["channel"] == "telegram" and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_graph_delivery_permissions_v1'").fetchone():
                    permission = db.execute("SELECT graph_hash FROM crm_graph_delivery_permissions_v1 WHERE campaign_id=? AND contact_id=?",(cid,item["contact_id"])).fetchone()
                    item["delivery_permission"] = bool(permission and permission[0] == hashlib.sha256(session["graph_json"].encode()).hexdigest())
                item["node_kind"] = node["kind"]
                item["ai_mode"] = node.get("config", {}).get("ai_mode", "off")
                item["ai_provider"] = node.get("config", {}).get("ai_provider", "system")
                item["node_text"] = delivery_text(node) if node["kind"] in ("message","question","presentation") else node.get("text","")
                item["node_document"] = delivery_document(node)
                item["branch_options"] = [
                    edge["label"] for edge in compiled["outgoing"][session["node_id"]]
                ] if node["kind"] == "branch" else []
                item["order_options"] = []
                if node["kind"] in ("payment", "enroll", "course_access"):
                    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if {"crm_orders", "crm_course_orders_v1", "crm_payments"} <= tables:
                        if node["kind"] == "payment":
                            candidates = db.execute("""SELECT o.id,c.product_id FROM crm_orders o
                                JOIN crm_course_orders_v1 c ON c.order_id=o.id
                                WHERE o.contact_id=? AND c.product_id=?""",
                                (session["contact_id"],node["config"]["product_id"])).fetchall()
                        elif "crm_campaign_graph_order_links_v1" in tables:
                            candidates = db.execute("""SELECT l.order_id,c.product_id
                                FROM crm_campaign_graph_order_links_v1 l JOIN crm_course_orders_v1 c ON c.order_id=l.order_id
                                WHERE l.campaign_id=? AND l.contact_id=? AND l.channel=? AND c.course_key=?""",
                                (cid,session["contact_id"],session["channel"],node["config"]["course_key"])).fetchall()
                        else:
                            candidates = []
                        item["order_options"] = [r[0] for r in candidates if verified_course_payment(
                            db,contact_id=session["contact_id"],product_id=r[1],order_id=r[0])]
                items.append(item)
            return {"items": items, "outbound": False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/graph-sessions/{contact_id}/history",
                dependencies=[Depends(auth)])
    def graph_history(cid: str, contact_id: str, channel: str):
        db = connect()
        try:
            _schema(db)
            _campaign(db,cid,channel)
            session = _read_session(db,cid,contact_id,channel)
            rows = db.execute("""SELECT event_id,event_type,node_before,node_after,created_at
                FROM crm_campaign_graph_events_v1 WHERE campaign_id=? AND contact_id=?
                AND channel=? ORDER BY rowid DESC LIMIT 200""",(cid,contact_id,channel)).fetchall()
            messages = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_graph_inbound_messages_v1'").fetchone():
                messages = [dict(row) for row in db.execute("""SELECT event_id,message_text,received_at
                    FROM crm_graph_inbound_messages_v1 WHERE contact_id=? AND channel=?
                    ORDER BY received_at DESC,rowid DESC LIMIT 200""",(contact_id,channel))]
            return {"session": _view(session), "items": [dict(row) for row in rows],
                    "inbound_messages": messages, "outbound": False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/graph-sessions/{contact_id}",
                dependencies=[Depends(auth)])
    def get_graph_session(cid: str, contact_id: str, channel: str):
        db = connect()
        try:
            _schema(db)
            _campaign(db, cid, channel)
            return _view(_read_session(db, cid, contact_id, channel))
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-events",
                 dependencies=[Depends(auth)])
    def apply_graph_event(cid: str, body: OperatorEvent):
        if body.event_type not in (
            "pause", "resume", "publish_continuation", "release_automation", "manual_start", "specialist_completed", "confirm_telegram_delivery", "approved_delivery", "operator_classification", "verified_inbound", "operator_approval", "verify_course_payment", "reconcile_course_enrollment", "prepare_course_access", "confirm_course_access"
        ):
            raise HTTPException(422, "unsupported_event_type")
        # This endpoint is operator-authenticated, not a verified webhook.
        # Never let an operator-supplied event masquerade as provider-verified.
        if body.event_type == "verified_inbound":
            raise HTTPException(409, "provider_verified_inbound_adapter_required")
        if not body.approved:
            raise HTTPException(422, "explicit_operator_approval_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            _schema(db)
            _campaign(db, cid, body.channel)
            session = _read_session(db, cid, body.contact_id, body.channel)
            duplicate = db.execute(
                "SELECT node_after FROM crm_campaign_graph_events_v1 "
                "WHERE campaign_id=? AND contact_id=? AND channel=? AND event_id=?",
                (cid, body.contact_id, body.channel, body.event_id)
            ).fetchone()
            if duplicate:
                db.commit()
                return {**_view(session), "duplicate": True, "outbound": False}
            if session["revision"] != body.expected_revision:
                raise HTTPException(409, "graph_session_revision_changed")
            if body.event_type == "release_automation":
                try:
                    release(db, body.contact_id, body.channel)
                except ValueError as exc:
                    raise HTTPException(409, str(exc)) from exc
                stamp = _now()
                db.execute("UPDATE crm_campaign_graph_sessions_v1 SET revision=revision+1,updated_at=? WHERE campaign_id=? AND contact_id=? AND channel=?", (stamp,cid,body.contact_id,body.channel))
                db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)", (cid,body.contact_id,body.channel,body.event_id,body.event_type,session["node_id"],session["node_id"],stamp))
                db.commit()
                return {**_view(session), "revision":session["revision"]+1,"automation_blocked":False,"outbound":False}
            if body.event_type in ("pause", "resume"):
                paused = session["status"].startswith("paused:")
                if body.event_type == "pause":
                    if paused or compiled_terminal(session):
                        raise HTTPException(409, "session_not_pausable")
                    new_status = "paused:" + session["status"]
                else:
                    if not paused:
                        raise HTTPException(409, "session_not_paused")
                    new_status = session["status"][len("paused:"):]
                stamp = _now()
                db.execute("""UPDATE crm_campaign_graph_sessions_v1
                    SET status=?,revision=revision+1,updated_at=?
                    WHERE campaign_id=? AND contact_id=? AND channel=?""",
                    (new_status,stamp,cid,body.contact_id,body.channel))
                db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",
                    (cid,body.contact_id,body.channel,body.event_id,body.event_type,
                     session["node_id"],session["node_id"],stamp))
                db.commit()
                return {**_view(session),"status":new_status,
                        "revision":session["revision"]+1,"updated_at":stamp,"outbound":False}
            if session["status"].startswith("paused:"):
                raise HTTPException(409, "session_paused")
            if body.event_type == "publish_continuation":
                from crm_campaign_graph_engine_v1 import continuation_target
                if session["status"] != "awaiting_continuation":
                    raise HTTPException(409,"continuation_checkpoint_required")
                if blocked(db,body.contact_id,body.channel):
                    raise HTTPException(409,"specialist_takeover_active")
                compiled, raw = _graph(db,cid,body.channel)
                try:
                    target = continuation_target(json.loads(session["graph_json"]),raw,session["node_id"])
                except GraphContractError as exc:
                    raise HTTPException(409,str(exc)) from exc
                stamp = _now()
                status = node_status(compiled,target)
                hold_if_specialist(db,body.contact_id,body.channel,compiled["nodes"][target]["kind"])
                db.execute("UPDATE crm_campaign_graph_sessions_v1 SET graph_json=?,node_id=?,status=?,revision=revision+1,updated_at=? WHERE campaign_id=? AND contact_id=? AND channel=?",
                    (json.dumps(raw),target,status,stamp,cid,body.contact_id,body.channel))
                db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",
                    (cid,body.contact_id,body.channel,body.event_id,body.event_type,session["node_id"],target,stamp))
                db.commit()
                return {**_view(session),"node_id":target,"status":status,"revision":session["revision"]+1,"updated_at":stamp,"outbound":False}
            try:
                compiled = compile_graph(json.loads(session["graph_json"]))
                if body.event_type == "manual_start":
                    node = compiled["nodes"][session["node_id"]]
                    if node["kind"] != "manual_trigger":
                        raise HTTPException(409, "manual_trigger_required")
                    outcome = {"status": "advance",
                               "next_node": compiled["outgoing"][session["node_id"]][0]["to"]}
                elif body.event_type == "confirm_telegram_delivery":
                    node = compiled["nodes"][session["node_id"]]
                    if not body.draft_id or not bind_sent_telegram_message(
                            db, campaign_id=cid, contact_id=body.contact_id,
                            channel=body.channel, node=node, draft_id=body.draft_id,
                            expected_revision=body.expected_revision):
                        raise HTTPException(409, "matching_unused_sent_telegram_receipt_required")
                    outcome = transition(compiled, session["node_id"], "approved_delivery", approved=True)
                elif body.event_type == "verify_course_payment":
                    node = compiled["nodes"][session["node_id"]]
                    if node["kind"] != "payment" or not body.order_id:
                        raise HTTPException(409, "payment_node_and_order_required")
                    if not verified_course_payment(db, contact_id=body.contact_id,
                            product_id=node["config"]["product_id"], order_id=body.order_id):
                        raise HTTPException(409, "verified_payment_required")
                    try:
                        bind_verified_order(db, campaign_id=cid, contact_id=body.contact_id,
                            channel=body.channel, node_id=session["node_id"], order_id=body.order_id)
                    except ValueError as exc:
                        raise HTTPException(409, str(exc)) from exc
                    outcome = {"status": "advance",
                               "next_node": compiled["outgoing"][session["node_id"]][0]["to"]}
                elif body.event_type == "reconcile_course_enrollment":
                    node = compiled["nodes"][session["node_id"]]
                    if node["kind"] != "enroll" or not body.order_id:
                        raise HTTPException(409, "enrollment_node_and_order_required")
                    if not reconcile_graph_enrollment(db, campaign_id=cid,
                            contact_id=body.contact_id, channel=body.channel,
                            course_key=node["config"]["course_key"], order_id=body.order_id):
                        raise HTTPException(409, "bound_paid_course_order_required")
                    outcome = {"status": "advance",
                               "next_node": compiled["outgoing"][session["node_id"]][0]["to"]}
                elif body.event_type == "prepare_course_access":
                    node = compiled["nodes"][session["node_id"]]
                    if node["kind"] != "course_access" or not body.order_id:
                        raise HTTPException(409, "access_node_and_order_required")
                    if not prepare_graph_course_access(db, campaign_id=cid,
                            contact_id=body.contact_id, channel=body.channel,
                            course_key=node["config"]["course_key"], order_id=body.order_id):
                        raise HTTPException(409, "paid_enrollment_and_delivery_binding_required")
                    # Planning is not delivery. Keep the node held until a trusted
                    # delivery receipt adapter can confirm actual access.
                    db.commit()
                    return {**_view(session), "delivery_prepared": True,
                            "access_confirmed": False, "outbound": False}
                elif body.event_type == "confirm_course_access":
                    node = compiled["nodes"][session["node_id"]]
                    if node["kind"] != "course_access" or not body.order_id:
                        raise HTTPException(409, "access_node_and_order_required")
                    if not confirmed_graph_course_access(db, campaign_id=cid,
                            contact_id=body.contact_id, channel=body.channel,
                            course_key=node["config"]["course_key"], order_id=body.order_id):
                        raise HTTPException(409, "confirmed_course_delivery_required")
                    outcome = {"status": "advance",
                               "next_node": compiled["outgoing"][session["node_id"]][0]["to"]}
                else:
                    outcome = transition(
                        compiled, session["node_id"], body.event_type,
                        approved=body.approved, branch_label=body.branch_label
                    )
            except (GraphContractError, ValueError, TypeError) as exc:
                raise HTTPException(422, "invalid_session_graph") from exc
            if outcome["status"] != "advance":
                raise HTTPException(409, outcome["status"])
            next_id = outcome["next_node"]
            status = node_status(compiled, next_id)
            hold_if_specialist(db, body.contact_id, body.channel, compiled["nodes"][next_id]["kind"])
            db.execute(
                "UPDATE crm_campaign_graph_sessions_v1 SET node_id=?,status=?,"
                "revision=revision+1,updated_at=? "
                "WHERE campaign_id=? AND contact_id=? AND channel=?",
                (next_id, status, _now(), cid, body.contact_id, body.channel)
            )
            db.execute(
                "INSERT INTO crm_campaign_graph_events_v1 VALUES (?,?,?,?,?,?,?,?)",
                (cid, body.contact_id, body.channel, body.event_id,
                 body.event_type, session["node_id"], next_id, _now())
            )
            db.commit()
            return {"campaign_id": cid, "contact_id": body.contact_id,
                    "channel": body.channel, "node_id": next_id, "status": status,
                    "revision": session["revision"] + 1,
                    "outbound": False, "duplicate": False}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-continue-batch", dependencies=[Depends(auth)])
    def continue_batch(cid: str, body: dict):
        import uuid
        if body.get("approved") is not True:
            raise HTTPException(422,"explicit_operator_approval_required")
        channel, checkpoint = body.get("channel"), body.get("node_id")
        if channel not in ("telegram","instagram") or not isinstance(checkpoint,str) or not checkpoint:
            raise HTTPException(422,"channel_and_checkpoint_required")
        db = connect()
        try:
            _schema(db)
            _campaign(db,cid,channel)
            rows = db.execute("""SELECT contact_id,revision FROM crm_campaign_graph_sessions_v1
                WHERE campaign_id=? AND channel=? AND node_id=? AND status='awaiting_continuation'
                ORDER BY contact_id LIMIT 201""",(cid,channel,checkpoint)).fetchall()
            if len(rows)>200:
                raise HTTPException(409,"batch_limit_200_exceeded")
        finally:
            db.close()
        results = []
        for row in rows:
            try:
                result = apply_graph_event(cid,OperatorEvent(contact_id=row["contact_id"],channel=channel,
                    event_id="batch:"+uuid.uuid4().hex,event_type="publish_continuation",
                    expected_revision=row["revision"],approved=True))
                results.append({"contact_id":row["contact_id"],"advanced":True,"node_id":result["node_id"]})
            except HTTPException as exc:
                results.append({"contact_id":row["contact_id"],"advanced":False,"reason":exc.detail})
        return {"items":results,"advanced":sum(r["advanced"] for r in results),
                "held":sum(not r["advanced"] for r in results),"outbound":False}

    # CRM_TELEGRAM_AUDIENCE_V1
    def _telegram_audience(db, cid):
        from crm_telegram_audience_v1 import read_telegram_audience
        from crm_telegram_campaign_invites_v1 import enrich_audience
        _campaign(db, cid, "telegram")
        compiled, raw = _graph(db, cid, "telegram")
        initial = transition(compiled, compiled["start"], "initialize")["status"]
        data = read_telegram_audience(
            db, cid, blocked_contact=lambda contact: blocked(db, contact, "telegram"),
            saved_graph=raw, initial_status=initial)
        return enrich_audience(db, cid, data, raw, compiled), raw, compiled

    @router.get("/marketing-wizard/v3/telegram-contacts", dependencies=[Depends(auth)])
    def telegram_contact_inventory():
        from crm_telegram_audience_v1 import read_telegram_contact_inventory
        db = connect()
        try:
            return read_telegram_contact_inventory(db)
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/telegram-audience", dependencies=[Depends(auth)])
    def telegram_graph_audience(cid: str):
        db = connect()
        try:
            return _telegram_audience(db, cid)[0]
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/telegram-invitations", dependencies=[Depends(auth)])
    def prepare_telegram_campaign(cid: str, body: dict):
        from crm_telegram_campaign_invites_v1 import prepare, template_valid
        ids = body.get("contact_ids")
        if (body.get("approved") is not True or not isinstance(ids, list)
                or not 1 <= len(ids) <= 200 or any(not isinstance(x, str) or not x for x in ids)
                or len(set(ids)) != len(ids) or not template_valid(body.get("template"))):
            raise HTTPException(422, "explicit_audience_confirmation_and_invitation_template_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            data, raw, compiled = _telegram_audience(db, cid)
            if data["graph_hash"] != body.get("expected_graph_hash"):
                raise HTTPException(409, "saved_graph_changed_reload")
            result = prepare(db, cid, data, raw, compiled, ids, body["template"])
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/telegram-invitations/{contact_id}", dependencies=[Depends(auth)])
    def manage_telegram_invitation(cid: str, contact_id: str, body: dict):
        from crm_telegram_campaign_invites_v1 import invitation_action
        if body.get("confirmed") is not True:
            raise HTTPException(422, "explicit_invitation_confirmation_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            _campaign(db, cid, "telegram")
            result = invitation_action(db, cid, contact_id, body.get("action"), body)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-deliver-step", dependencies=[Depends(auth)])
    def deliver_graph_step(cid: str, body: OperatorEvent):
        """Explicit operator delivery using the existing transport and receipt."""
        return _deliver_graph_step(cid, body)

    def _deliver_graph_step(cid, body, *, automatic=False):
        import os
        from functools import partial
        from routes.crm_api_v1 import _telegram_send_explicit, TelegramOperatorIn
        from crm_graph_delivery_scheduler_v1 import require_permission, validate_claim
        from crm_telegram_campaign_invites_v1 import campaign_chat_authorized
        from crm_telegram_outbox_v1 import approve
        if not body.approved or body.channel != "telegram":
            raise HTTPException(422,"explicit_telegram_approval_required")
        if os.getenv("CRM_CLIENT_SEND_ENABLED") != "1":
            raise HTTPException(503,"client_delivery_disabled")
        db = connect()
        try:
            session = _read_session(db,cid,body.contact_id,body.channel)
            if session["revision"] != body.expected_revision or session["status"] != "awaiting_operator_approval":
                raise HTTPException(409,"graph_session_changed_or_not_deliverable")
            if blocked(db,body.contact_id,body.channel):
                raise HTTPException(409,"specialist_takeover_active")
            if automatic:
                require_permission(db,cid,body.contact_id,session)
        finally:
            db.close()
        staged = stage_graph_telegram(cid,body)
        draft_id = staged["draft_id"]
        db = connect()
        try:
            row = db.execute("SELECT * FROM crm_telegram_outbox WHERE id=?",(draft_id,)).fetchone()
            if row["status"] == "draft":
                approve(db,draft_id=draft_id,operator_id="graph-approved-operator",expected_hash=row["message_hash"])
            elif row["status"] not in ("approved","sent"):
                raise HTTPException(409,"delivery_requires_manual_reconciliation")
            already_sent = row["status"] == "sent"
        finally:
            db.close()
        if not already_sent:
            _telegram_send_explicit(draft_id,TelegramOperatorIn(operator_id="graph-delivery-executor"),
                before_claim=partial(validate_claim,campaign_id=cid,contact_id=body.contact_id,
                    revision=body.expected_revision,draft_id=draft_id,automatic=automatic),
                campaign_authorization=partial(campaign_chat_authorized,campaign_id=cid,contact_id=body.contact_id))
        return apply_graph_event(cid,OperatorEvent(contact_id=body.contact_id,channel=body.channel,
            event_id="receipt:"+draft_id,event_type="confirm_telegram_delivery",
            expected_revision=body.expected_revision,approved=True,draft_id=draft_id))

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-delivery-tick", dependencies=[Depends(auth)])
    def graph_delivery_tick(cid: str, body: dict):
        """Bounded execution of explicitly selected, revision-pinned contacts."""
        import os
        import uuid
        if body.get("approved") is not True or os.getenv("CRM_GRAPH_AUTO_DELIVERY_ENABLED") != "1":
            raise HTTPException(403,"graph_delivery_not_enabled_or_approved")
        items = body.get("items")
        if not isinstance(items,list) or not 1 <= len(items) <= 20:
            raise HTTPException(422,"select_1_to_20_sessions")
        requests = []
        seen = set()
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get("contact_id"),str) or type(item.get("revision")) is not int:
                raise HTTPException(422,"invalid_session_selection")
            if item["contact_id"] in seen:
                raise HTTPException(422,"duplicate_contact_selection")
            seen.add(item["contact_id"])
            requests.append(OperatorEvent(contact_id=item["contact_id"],channel="telegram",
                expected_revision=item["revision"],event_id="tick:"+uuid.uuid4().hex,
                event_type="approved_delivery",approved=True))
        results = []
        for request in requests:
            try:
                result = _deliver_graph_step(cid,request,automatic=True)
                results.append({"contact_id":request.contact_id,"advanced":True,"node_id":result["node_id"]})
            except HTTPException as exc:
                results.append({"contact_id":request.contact_id,"advanced":False,"reason":exc.detail})
            except Exception as exc:
                results.append({"contact_id":request.contact_id,"advanced":False,"reason":type(exc).__name__})
        return {"items":results,"advanced":sum(r["advanced"] for r in results)}

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-delivery-permission", dependencies=[Depends(auth)])
    def graph_delivery_permission(cid: str, body: dict):
        """Persist explicit permission for exact contact and pinned graph."""
        if type(body.get("approved")) is not bool or not isinstance(body.get("contact_id"),str):
            raise HTTPException(422,"explicit_contact_and_permission_required")
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            _schema(db)
            db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_delivery_permissions_v1(
                campaign_id TEXT,contact_id TEXT,graph_hash TEXT NOT NULL,
                PRIMARY KEY(campaign_id,contact_id))""")
            contact = body["contact_id"]
            if body["approved"]:
                row = db.execute("""SELECT graph_json,revision FROM crm_campaign_graph_sessions_v1
                    WHERE campaign_id=? AND contact_id=? AND channel='telegram'""",(cid,contact)).fetchone()
                if not row or row["revision"] != body.get("expected_revision") or blocked(db,contact,"telegram"):
                    raise HTTPException(409,"session_changed_or_blocked")
                digest = hashlib.sha256(row["graph_json"].encode()).hexdigest()
                db.execute("INSERT OR REPLACE INTO crm_graph_delivery_permissions_v1 VALUES(?,?,?)",(cid,contact,digest))
            else:
                db.execute("DELETE FROM crm_graph_delivery_permissions_v1 WHERE campaign_id=? AND contact_id=?",(cid,contact))
            db.commit()
            return {"approved":body["approved"],"outbound":False}
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/graph-delivery-permission-batch", dependencies=[Depends(auth)])
    def graph_delivery_permission_batch(cid: str, body: dict):
        items = body.get("items")
        approved = body.get("approved")
        if type(approved) is not bool or not isinstance(items,list) or not 1 <= len(items) <= 200:
            raise HTTPException(422,"explicit_permission_and_1_to_200_contacts_required")
        seen = set()
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get("contact_id"),str) or type(item.get("revision")) is not int or item["contact_id"] in seen:
                raise HTTPException(422,"invalid_or_duplicate_contact")
            seen.add(item["contact_id"])
        results = []
        for item in items:
            try:
                graph_delivery_permission(cid,{"contact_id":item["contact_id"],"expected_revision":item["revision"],"approved":approved})
                results.append({"contact_id":item["contact_id"],"ok":True})
            except HTTPException as exc:
                results.append({"contact_id":item["contact_id"],"ok":False,"reason":exc.detail})
        return {"items":results,"changed":sum(r["ok"] for r in results),"outbound":False}

    def _worker_tick(*, stop=None):
        import uuid
        from crm_graph_delivery_scheduler_v1 import tick
        def deliver(cid, contact, revision):
            return _deliver_graph_step(cid,OperatorEvent(contact_id=contact,channel="telegram",
                expected_revision=revision,event_id="tick:"+uuid.uuid4().hex,
                event_type="approved_delivery",approved=True),automatic=True)
        return tick(connect,deliver,stop=stop)

    @router.post("/marketing-wizard/v3/graph-delivery-worker-tick", dependencies=[Depends(auth)])
    def graph_delivery_worker_tick():
        """Authenticated manual trigger of the same background cycle."""
        return _worker_tick()

    return _worker_tick
