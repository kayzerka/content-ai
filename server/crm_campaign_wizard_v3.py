"""Universal, operator-controlled CRM campaign drafts. Never delivers messages."""
import json
import os
import uuid
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from crm_soft_sales_methodology_v1 import METHODOLOGY_VERSION, system_instructions
from crm_campaign_quality_gate_v1 import validate_campaign, audit_metadata
import stories_sales_method_v1 as stories

SCENARIOS = {"first_sale", "nurture", "cross_sell", "upsell", "downsell", "reactivation"}
GOALS = {"purchase", "booking", "nurture", "repeat_purchase"}
AUDIENCES = {"all", "cold", "warm"}
BLOCK_NAMES = ["Сегмент і гіпотеза", "Стратегія", "Офер", "Перший контакт",
               "Прогрів", "Заперечення", "CTA", "План каналів"]
MAX_BLOCKS = 12


class ConstructorDraftV3(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    channel: str = "all"


class GenerateV3(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    product_id: str = Field(min_length=1, max_length=100)
    scenario: str
    audience: str
    goal: str
    interest_product_id: str | None = Field(default=None, max_length=100)
    channel: str = "all"
    sales_algorithm: str | None = None
    sales_offer: str = Field(default="", max_length=4000)


class UpdateV3(BaseModel):
    blocks: list[dict] = Field(min_length=1, max_length=MAX_BLOCKS)
    expected_updated_at: str
    # Optional for older clients; when provided, persist with the same optimistic lock.
    audience: str | None = None
    channel: str | None = None


class CampaignTechnicalGraphV3(BaseModel):
    entries: dict[str, str] | None = None
    start: str | None = Field(default=None, min_length=1, max_length=120)
    nodes: list[dict]
    edges: list[dict]
    channel: str | None = None


class CampaignDeliveryV3(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)
    operator_id: str = Field(min_length=1, max_length=128)
    expected_text: str = Field(min_length=1, max_length=4096)
    channel: str
    confirm: bool = False


class CampaignFunnelBindingV3(BaseModel):
    funnel_id: int = Field(gt=0)
    expected_updated_at: str = Field(min_length=1)
    confirm: bool = False


class CampaignRunPreviewV3(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)


def compile_campaign_steps(draft):
    """Deterministic, review-only funnel projection from the campaign's eight blocks.

    Marketing copy is not an executable automation specification. Unknown replies
    always require operator review; never invent timing or send permissions.
    """
    blocks = draft["blocks"]
    def text_at(index):
        return str(blocks[index].get("text", "")).strip() if len(blocks) > index else ""
    return [
        {"key": "initial_contact", "type": "operator_review", "content": text_at(3),
         "next": "await_response", "requires_approval": True},
        {"key": "await_response", "type": "wait_for_inbound", "timeout": None,
         "branches": {"interested": "offer", "question": "objection_review",
                      "not_interested": "stop", "unknown": "operator_review"}},
        {"key": "offer", "type": "operator_review", "content": text_at(2),
         "next": "call_to_action", "requires_approval": True},
        {"key": "objection_review", "type": "operator_review", "content": text_at(5),
         "next": "await_response", "requires_approval": True},
        {"key": "call_to_action", "type": "operator_review", "content": text_at(6),
         "next": "stop", "requires_approval": True},
        {"key": "stop", "type": "terminal"},
    ]


def register(router, auth, connect):
    def schema(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_marketing_campaign_drafts_v3 (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, product_id TEXT NOT NULL,
            scenario TEXT NOT NULL, audience TEXT NOT NULL, goal TEXT NOT NULL,
            interest_product_id TEXT, channel TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
            blocks_json TEXT NOT NULL, report_json TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")

    def catalog(db):
        return [dict(r) for r in db.execute(
            "SELECT id,name,description FROM crm_products "
            "WHERE active=1 ORDER BY name").fetchall()]

    def eligible(db, audience, interest):
        # Return counts only; no contact data is transferred to the AI provider.
        params = []
        where = []
        if audience != "all":
            where.append("c.lifecycle=?")
            params.append(audience)
        if interest:
            where.append("""(
                EXISTS (SELECT 1 FROM crm_v2_product_interests p
                        WHERE p.contact_id=c.id AND p.product_id=?)
                OR EXISTS (SELECT 1 FROM crm_memory_facts f
                        WHERE f.contact_id=c.id AND f.kind='interest' AND f.value=?)
            )""")
            params.extend([interest, "product:" + interest])
        sql = "SELECT COUNT(*) FROM crm_contacts c"
        if where:
            sql += " WHERE " + " AND ".join(where)
        return int(db.execute(sql, params).fetchone()[0])

    def load(db, cid):
        schema(db)
        row = db.execute("SELECT * FROM crm_marketing_campaign_drafts_v3 WHERE id=?", (cid,)).fetchone()
        if row is None:
            raise HTTPException(404, "campaign_not_found")
        result = dict(row)
        result["blocks"] = json.loads(result.pop("blocks_json"))
        result["report"] = json.loads(result.pop("report_json"))
        return result

    from crm_constructor_management_v1 import register_constructor_management
    register_constructor_management(router, auth, connect, schema)

    @router.get("/marketing-wizard/v3/options", dependencies=[Depends(auth)])
    def options():
        db = connect()
        try:
            products = catalog(db)
            return {
                "products": [{"id": p["id"], "name": p["name"]} for p in products],
                "interest_groups": [{"id": p["id"], "name": p["name"]} for p in products],
                "scenarios": sorted(SCENARIOS), "goals": sorted(GOALS),
                "sales_algorithms": [stories.method()],
                "audiences": sorted(AUDIENCES), "outbound": False,
            }
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/constructor-drafts", dependencies=[Depends(auth)])
    def create_constructor_draft(item: ConstructorDraftV3):
        title = item.title.strip()
        if len(title) < 3 or item.channel not in {"all", "telegram", "instagram"}:
            raise HTTPException(422, "invalid_constructor_draft")
        cid = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        graph = {"start": "end_1", "nodes": [{"id": "end_1", "kind": "end",
                 "x": 400, "y": 180, "text": ""}], "edges": [],
                 "execution_enabled": False, "channel": item.channel}
        db = connect()
        try:
            schema(db)
            with db:
                db.execute("""INSERT INTO crm_marketing_campaign_drafts_v3
                    (id,title,product_id,scenario,audience,goal,channel,status,
                     blocks_json,report_json,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (cid,title,"","constructor","all","constructor",item.channel,
                     "draft","[]","{}",now,now))
                db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_technical_graph_v3 (
                    campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)""")
                db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES(?,?,?)",
                           (cid,json.dumps(graph,ensure_ascii=False),now))
            return load(db,cid)
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/preview", dependencies=[Depends(auth)])
    def preview(item: GenerateV3):
        if item.scenario not in SCENARIOS or item.goal not in GOALS or item.audience not in AUDIENCES:
            raise HTTPException(422, "invalid_campaign_configuration")
        stories.validate_selection(item.scenario,item.sales_algorithm,item.channel)
        if item.channel not in {"all", "instagram", "telegram"}:
            raise HTTPException(422, "invalid_channel")
        db = connect()
        try:
            if not any(p["id"] == item.product_id for p in catalog(db)):
                raise HTTPException(422, "select_existing_active_product")
            if item.interest_product_id and not db.execute(
                "SELECT 1 FROM crm_products WHERE id=?", (item.interest_product_id,)).fetchone():
                raise HTTPException(422, "unknown_interest_product")
            return {"audience_count": eligible(db, item.audience, item.interest_product_id),
                    "channel": item.channel, "channel_filter_applied": False,
                    "note": "Канал є стратегічним параметром; кількість не фільтрується за каналом.",
                    "outbound": False}
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/generate", dependencies=[Depends(auth)])
    def generate(item: GenerateV3):
        if item.scenario not in SCENARIOS or item.goal not in GOALS or item.audience not in AUDIENCES:
            raise HTTPException(422, "invalid_campaign_configuration")
        stories.validate_selection(item.scenario,item.sales_algorithm,item.channel)
        if item.channel not in {"all", "instagram", "telegram"}:
            raise HTTPException(422, "invalid_channel")
        db = connect()
        try:
            products = {p["id"]: p for p in catalog(db)}
            product = products.get(item.product_id)
            if not product:
                raise HTTPException(422, "select_existing_active_product")
            if item.interest_product_id and item.interest_product_id not in products:
                raise HTTPException(422, "unknown_interest_product")
            count = eligible(db, item.audience, item.interest_product_id)
            if count == 0 and not item.sales_algorithm:
                raise HTTPException(422, "no_matching_contacts")
            key = os.getenv("DEEPSEEK_API_KEY", "").strip()
            if not key:
                raise HTTPException(503, "DEEPSEEK_API_KEY_not_configured")
            context = {
                "product": {k: product.get(k) for k in
                            ("id", "name", "description")},
                "scenario": item.scenario, "audience": item.audience, "goal": item.goal,
                "interest_product_id": item.interest_product_id, "channel": item.channel,
                "audience_count": count,
            }
            # Campaign strategy is the planning layer for the same adaptive graph
            # used by the visual editor, sandbox, and authorized runtime.
            from crm_campaign_funnel_integration_v1 import load_product_knowledge
            context["product_context"] = load_product_knowledge(db, item.product_id)
            context["conversation_model"] = {
                "mode": "adaptive_v1",
                "node_goals": "clear_stage_objectives_not_fixed_responses",
                "branches": "based_on_verified_client_intent",
                "knowledge": "product_catalog_plus_approved_knowledge",
                "conversion": "consultation_for_cold_warm_or_verified_direct_purchase_if_hot",
                "memory": "answer_latest_question_and_do_not_repeat_explained_points",
                "no_send": True,
            }
            system = system_instructions(item.scenario) + (
                "\nAdditional adaptive conversation strategy requirements: The eight campaign blocks "
                "are operator-facing strategic planning, not a literal sequence of outbound DMs. "
                "Describe distinct goals, meaningful customer intents, and relevant next actions "
                "in each block. Opening copy must be natural for an existing CRM contact, not an "
                "unfamiliar introduction. Build a discovery-to-consultation progression for cold "
                "and warm intent; preserve direct purchase for explicit ready-to-buy customers. "
                "Use product_context as authoritative for product terms and claims; do not invent "
                "prices, calendar slots or guarantees. The graph editor will turn these strategic "
                "blocks into an adaptive goal-based dialogue. Return the required original JSON schema."
            )
            if item.sales_algorithm:
                context["sales_method"]=stories.method()
                context["sales_offer"]=item.sales_offer
                system += "\n" + json.dumps(stories.method(),ensure_ascii=False) + "\nFor this algorithm, use the four editorial days 0–3 and the lecture Direct sequence after actual reactions. Do not prescribe counts for days 1–3, a cold CRM outreach, consultation-first, trial, discounts or invented terms. Use sales_offer only for operator-entered campaign terms. Preserve the required eight-block schema and additionally return direct_copy object with exactly opening, offer, question, payment: four short actual customer-facing draft messages. Opening refers to the reaction to the offer and asks about the current request; offer asks if the proposed format suits the request; question acknowledges a specific question without guessing facts; payment after explicit consent arranges verified payment terms, without inventing them. Do not prescribe unsolicited messages or times. IMPORTANT: the generic seven-day plan, consultation-first and cold outreach instructions are superseded for this method only. Return a top-level editorial_plan array with exactly four objects, each having day (integer 0,1,2,3 in order), stage (intrigue, offer, objections, close respectively) and text (nonempty campaign-specific editorial guidance). No invented reactions, evidence, prices or story counts. Do not generate a seven-day plan."
            try:
                from openai import OpenAI
                response = OpenAI(api_key=key, base_url=(os.getenv("DEEPSEEK_API_BASE") or os.getenv("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"), timeout=90, max_retries=1).chat.completions.create(
                    model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
                    temperature=0.4, response_format={"type": "json_object"},
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": json.dumps(context, ensure_ascii=False)}])
                payload = json.loads(response.choices[0].message.content or "{}")
            except Exception as exc:
                raise HTTPException(502, "AI_generation_failed:" + type(exc).__name__) from exc
            graph = None
            if item.sales_algorithm:
                graph=stories.direct_graph(payload.pop("direct_copy",None) if isinstance(payload,dict) else None)
            issues = stories.campaign_quality_issues(payload, product, validate_campaign, item.sales_algorithm)
            if issues:
                # Never persist a nonconforming AI draft.
                raise HTTPException(422, {"code": "AI_SOFT_SALES_POLICY_FAILED",
                                          "issues": issues})
            blocks = payload.get("blocks")
            report = payload.get("report")
            if not isinstance(blocks, list) or len(blocks) != len(BLOCK_NAMES) or not isinstance(report, dict):
                raise HTTPException(502, "AI_invalid_campaign_structure")
            clean = []
            for b in blocks:
                if not isinstance(b, dict) or not isinstance(b.get("title"), str) or not isinstance(b.get("text"), str):
                    raise HTTPException(502, "AI_invalid_block")
                clean.append({"title": b["title"][:150], "text": b["text"][:8000]})
            clean_report = {k: str(report.get(k, ""))[:3000] for k in ("strategy", "risks", "next_steps")}
            clean_report.update({"audience_count_at_creation": count, "product_name": product["name"],
                                 "requires_operator_review": True, "ai_generated": True,
                                 "outbound_messages": 0, "channel_filter_applied": False,
                                 "methodology": METHODOLOGY_VERSION, **audit_metadata()})
            if item.sales_algorithm:
                clean_report.update(sales_algorithm=item.sales_algorithm,sales_offer=item.sales_offer,sales_method=stories.method(),
                                     editorial_plan=[{"day": d["day"], "stage": d["stage"], "text": d["text"][:8000]} for d in payload["editorial_plan"]])
            schema(db)
            cid = uuid.uuid4().hex
            now = datetime.now(timezone.utc).isoformat()
            with db:
                db.execute("""INSERT INTO crm_marketing_campaign_drafts_v3
                    (id,title,product_id,scenario,audience,goal,interest_product_id,channel,status,
                     blocks_json,report_json,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (cid,item.title,item.product_id,item.scenario,item.audience,item.goal,
                     item.interest_product_id,item.channel,"draft",
                     json.dumps(clean,ensure_ascii=False),json.dumps(clean_report,ensure_ascii=False),
                     now,now))
                if graph is not None:
                    db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_technical_graph_v3 (
                        campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)""")
                    db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES(?,?,?)",(cid,json.dumps(graph,ensure_ascii=False),now))
            return load(db, cid)
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/prepare-delivery",
                 dependencies=[Depends(auth)])
    def prepare_delivery(cid: str, item: CampaignDeliveryV3):
        """Bind a reviewed campaign to a real CRM identity and Telegram outbox.

        This endpoint never sends or approves. It refuses Instagram until the
        Render tunnel transport is verified and authenticated end-to-end.
        """
        from crm_telegram_bindings_v1 import ensure_bound
        from crm_telegram_outbox_v1 import create_draft
        db = connect()
        try:
            draft = load(db, cid)
            if item.channel not in {"telegram", "instagram"}:
                raise HTTPException(422, "unsupported_channel")
            if draft["channel"] not in {"all", item.channel}:
                raise HTTPException(422, "campaign_channel_mismatch")
            contact = db.execute("SELECT id,lifecycle FROM crm_contacts WHERE id=?",
                                 (item.contact_id,)).fetchone()
            if contact is None:
                raise HTTPException(404, "crm_contact_not_found")
            if draft["audience"] != "all" and contact["lifecycle"] != draft["audience"]:
                raise HTTPException(422, "contact_outside_campaign_audience")
            if not item.confirm:
                raise HTTPException(422, "explicit_confirmation_required")
            message = compile_campaign_steps(draft)[0]["content"]
            if not message or message != item.expected_text:
                raise HTTPException(409, "campaign_message_changed_review_again")
            identity = db.execute(
                "SELECT platform,external_id FROM crm_identities WHERE contact_id=? "
                "AND lower(platform) LIKE ? ORDER BY platform",
                (item.contact_id, item.channel + "%")).fetchall()
            if len(identity) != 1:
                raise HTTPException(409, "channel_identity_missing_or_ambiguous")
            if item.channel == "instagram":
                # One explicitly confirmed, allowlisted test recipient only.
                # Never expose the Render bearer token to the browser.
                import hashlib
                import urllib.error
                import urllib.request
                import ssl
                import certifi
                recipient_id = str(identity[0]["external_id"])
                allowed_recipient = os.getenv("CRM_INSTAGRAM_TEST_RECIPIENT_ID", "3100596540128323").strip()
                if not recipient_id.isdecimal() or recipient_id != allowed_recipient:
                    raise HTTPException(403, "instagram_test_recipient_not_allowlisted")
                if len(message) > 1000:
                    raise HTTPException(422, "instagram_message_exceeds_1000_chars")
                token = os.getenv("META_OUTBOUND_TOKEN", "").strip()
                if not token:
                    raise HTTPException(503, "META_OUTBOUND_TOKEN_not_configured_locally")
                # Same campaign/contact/content always uses the same Render request ID.
                # Render deduplicates this ID, including uncertain network outcomes.
                fingerprint = hashlib.sha256(
                    json.dumps([cid, item.contact_id, message], ensure_ascii=False).encode("utf-8")
                ).hexdigest()
                request_id = "crm_" + fingerprint[:48]
                payload = json.dumps({
                    "recipient_id": recipient_id, "text": message,
                    "request_id": request_id, "confirmed": True,
                }, ensure_ascii=False).encode("utf-8")
                req = urllib.request.Request(
                    "https://content-ai-ps1k.onrender.com/api/meta-outbound/send-once",
                    data=payload, method="POST",
                    headers={"Authorization": "Bearer " + token,
                             "Content-Type": "application/json"},
                )
                try:
                    with urllib.request.urlopen(
                        req, timeout=35,
                        context=ssl.create_default_context(
                            cafile=certifi.where()
                        )
                    ) as response:
                        delivery = json.loads(response.read().decode("utf-8"))
                except urllib.error.HTTPError as exc:
                    raise HTTPException(502, {
                        "code": "instagram_render_rejected",
                        "render_http_status": exc.code, "request_id": request_id,
                    }) from exc
                except (OSError, ValueError) as exc:
                    raise HTTPException(502, {
                        "code": "instagram_delivery_outcome_uncertain_do_not_retry",
                        "request_id": request_id,
                    }) from exc
                return {
                    "campaign_id": cid, "channel": "instagram",
                    "request_id": request_id, "status": delivery.get("status", "unknown"),
                    "duplicate": bool(delivery.get("duplicate", False)),
                    "sent": delivery.get("status") == "accepted",
                    "meta_result": delivery.get("result"),
                    "next": "Check Instagram inbox and Render outbound status",
                }
            chat_id = str(identity[0]["external_id"])
            try:
                ensure_bound(db, contact_id=item.contact_id,
                             destination_kind="bot", chat_id=chat_id)
            except (ValueError, PermissionError) as exc:
                raise HTTPException(422, "telegram_binding_not_verified") from exc
            draft_id = create_draft(
                db, contact_id=item.contact_id, destination_kind="bot",
                chat_id=chat_id, message_text=message, created_by=item.operator_id)
            return {"outbox_id": draft_id, "campaign_id": cid,
                    "channel": "telegram", "status": "draft",
                    "requires_approval": True, "sent": False,
                    "next": "/api/crm/telegram/outbox"}
        finally:
            db.close()

    @router.put("/marketing-wizard/v3/drafts/{cid}/channel", dependencies=[Depends(auth)])
    def save_campaign_channel(cid: str, payload: dict):
        channel = payload.get("channel")
        if channel not in {"all", "instagram", "telegram"}:
            raise HTTPException(422, "invalid_channel")
        db = connect()
        try:
            load(db, cid)
            with db:
                db.execute("UPDATE crm_marketing_campaign_drafts_v3 SET channel=?,updated_at=? WHERE id=? AND channel<>?", (channel,datetime.now(timezone.utc).isoformat(),cid,channel))
            return {"channel":load(db,cid)["channel"]}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/technical-graph",
                dependencies=[Depends(auth)])
    def get_technical_graph(cid: str):
        db = connect()
        try:
            draft = load(db, cid)
            db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_technical_graph_v3 (
                campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")
            row = db.execute("SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id=?", (cid,)).fetchone()
            return {"campaign_id": cid, "graph": json.loads(row["graph_json"]) if row else None,
                    "channel": draft["channel"], "source": "saved" if row else "generated_from_campaign"}
        finally:
            db.close()

    @router.put("/marketing-wizard/v3/drafts/{cid}/technical-graph",
                dependencies=[Depends(auth)])
    def save_technical_graph(cid: str, payload: CampaignTechnicalGraphV3):
        if payload.channel is not None and payload.channel not in {"all","instagram","telegram"}:
            raise HTTPException(422, "invalid_channel")
        if len(payload.nodes)>100 or len(payload.edges)>300:
            raise HTTPException(422, "graph_too_large")
        ids=[str(n.get("id","")) for n in payload.nodes]
        if any(not i for i in ids) or len(set(ids))!=len(ids):
            raise HTTPException(422, "invalid_node_ids")
        if any(str(e.get("from","")) not in ids or str(e.get("to","")) not in ids for e in payload.edges):
            raise HTTPException(422, "invalid_edge_reference")
        # Persist only graphs that satisfy the SAME adaptive interpreter
        # contract used by Sandbox and live draft generation.
        from crm_campaign_graph_engine_v1 import compile_graph, compile_channel_routes, GraphContractError
        graph={"nodes":payload.nodes,"edges":payload.edges,
               "execution_enabled":False,"media_files_embedded":False,
               "conversation_mode":"adaptive_v1"}
        if payload.start is not None:
            graph["start"] = payload.start
        try:
            if payload.entries is not None:
                if payload.channel != 'all':
                    raise GraphContractError('multi_channel_requires_all')
                graph['entries'] = payload.entries
                graph['conversation_mode'] = 'multi_channel_draft_v1'
                compile_channel_routes(graph)
            else:
                compile_graph(graph)
        except (GraphContractError, ValueError, TypeError) as exc:
            raise HTTPException(422, "adaptive_graph_invalid:"+str(exc)) from exc
        db=connect()
        try:
            load(db,cid)
            db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_technical_graph_v3 (
                campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")
            with db:
                if payload.channel is not None:
                    db.execute("UPDATE crm_marketing_campaign_drafts_v3 SET channel=?,updated_at=? WHERE id=? AND channel<>?", (payload.channel,datetime.now(timezone.utc).isoformat(),cid,payload.channel))
                db.execute("""INSERT INTO crm_campaign_technical_graph_v3
                    (campaign_id,graph_json,updated_at) VALUES (?,?,?)
                    ON CONFLICT(campaign_id) DO UPDATE SET
                    graph_json=excluded.graph_json,updated_at=excluded.updated_at""",
                    (cid,json.dumps(graph,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
            return {"campaign_id":cid,"saved":True,"execution_enabled":False,
                    "media_files_embedded":False,"conversation_mode":"adaptive_v1",
                    "node_count":len(payload.nodes),
                    "edge_count":len(payload.edges)}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/launch-readiness", dependencies=[Depends(auth)])
    def launch_readiness(cid: str):
        """Read-only diagnostic for existing campaigns; never stages or dispatches."""
        db = connect()
        try:
            draft = load(db, cid)
            issues = []
            if draft["channel"] != "instagram":
                issues.append("campaign_run_api_requires_instagram_only")
            if not draft.get("blocks") or not str(draft["blocks"][3].get("text", "")).strip():
                issues.append("initial_message_missing")
            if draft["audience"] not in AUDIENCES:
                issues.append("invalid_audience")
            if draft["channel"] == "all":
                issues.append("mixed_channel_requires_explicit_selection")
            # The draft UUID is not a numeric funnel ID. Never guess or create a
            # funnel based on names or matching text.
            issues.append("explicit_draft_to_funnel_mapping_required")
            issues.append("verified_platform_recipient_ids_and_consent_required")
            issues.append("executable_steps_and_worker_not_verified")
            return {
                "campaign_id": cid,
                "title": draft["title"],
                "channel": draft["channel"],
                "audience": draft["audience"],
                "ready": False,
                "issues": list(dict.fromkeys(issues)),
                "outbound": False,
                "operator_approval_submitted": False,
            }
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/funnel-binding",
                 dependencies=[Depends(auth)])
    def bind_funnel(cid: str, item: CampaignFunnelBindingV3):
        """Persist an explicit, review-only mapping. Never stages a run."""
        import funnel_core
        if not item.confirm:
            raise HTTPException(422, "explicit_confirmation_required")
        db = connect()
        try:
            draft = load(db, cid)
            if draft["updated_at"] != item.expected_updated_at:
                raise HTTPException(409, "campaign_changed_review_again")
            funnel = funnel_core.get_funnel(item.funnel_id)
            if funnel is None:
                raise HTTPException(404, "funnel_not_found")
            if draft["channel"] != "instagram" or funnel.get("source_platform") != "instagram":
                raise HTTPException(422, "campaign_funnel_channel_mismatch")
            if not funnel.get("steps"):
                raise HTTPException(422, "funnel_steps_missing")
            # The mapping is an operator selection, NOT proof of text equivalence
            # or delivery authorization. Store separately from the campaign draft.
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_funnel_bindings_v1(
                    campaign_id TEXT PRIMARY KEY,
                    funnel_id INTEGER NOT NULL,
                    campaign_updated_at TEXT NOT NULL,
                    bound_at TEXT NOT NULL)""")
                existing = db.execute(
                    "SELECT funnel_id FROM crm_campaign_funnel_bindings_v1 WHERE campaign_id=?",
                    (cid,)).fetchone()
                if existing and int(existing["funnel_id"]) != item.funnel_id:
                    raise HTTPException(409, "campaign_already_bound_to_another_funnel")
                db.execute("""INSERT OR IGNORE INTO crm_campaign_funnel_bindings_v1
                    (campaign_id,funnel_id,campaign_updated_at,bound_at)
                    VALUES (?,?,?,?)""",
                    (cid,item.funnel_id,draft["updated_at"],datetime.now(timezone.utc).isoformat()))
            return {"campaign_id":cid,"funnel_id":item.funnel_id,
                    "status":"bound_for_review_only","outbound":False,
                    "approval_submitted":False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/funnel-compatibility/{funnel_id}",
                dependencies=[Depends(auth)])
    def funnel_compatibility(cid: str, funnel_id: int):
        """Explicit, read-only mapping inspection. Never infer a mapping by title."""
        import funnel_core
        db = connect()
        try:
            draft = load(db, cid)
            funnel = funnel_core.get_funnel(funnel_id) if funnel_id > 0 else None
            if funnel is None:
                raise HTTPException(404, "funnel_not_found")
            issues = []
            if draft["channel"] != "instagram":
                issues.append("campaign_channel_not_supported_by_run_api")
            if funnel.get("source_platform") != "instagram":
                issues.append("funnel_platform_mismatch")
            if not funnel.get("steps"):
                issues.append("funnel_steps_missing")
            if draft["channel"] == "instagram":
                for step in funnel.get("steps", []):
                    if step.get("step_type") not in {
                        "send_message", "send_dm", "send_telegram_invite",
                        "send_free_gift", "send_cta", "wait_delay", "send_ai_message"
                    }:
                        issues.append("unsupported_funnel_step")
                        break
            # Conservative deterministic comparison: a draft is editorial copy,
            # not an executable workflow. Compare known copy blocks only.
            # Never infer equivalence for dynamic messages or interpolated URLs.
            from crm_campaign_autorun_v1 import SEND_TYPES
            editorial = {
                str(draft["blocks"][index].get("text") or "").strip()
                for index in (3, 2, 5, 6)
                if len(draft["blocks"]) > index
                and str(draft["blocks"][index].get("text") or "").strip()
            }
            matched = []
            unmatched = []
            for step in funnel.get("steps", []):
                if step["step_type"] not in SEND_TYPES:
                    continue
                cfg = step.get("config") or {}
                static_text = str(cfg.get("text") or "").strip()
                # URL, template and Telegram invite may change rendered text.
                if (static_text and static_text in editorial
                        and not cfg.get("url") and not cfg.get("template")
                        and step["step_type"] not in {"send_telegram_invite", "send_free_gift"}):
                    matched.append(step["step_order"])
                else:
                    unmatched.append(step["step_order"])
            if unmatched:
                issues.append("funnel_message_copy_mismatch")
            if not matched:
                issues.append("no_matching_static_message_steps")
            # This is only a comparison. It cannot approve a campaign or
            # establish the recipient-level delivery contract.
            issues.extend([
                "recipient_identity_and_consent_not_verified",
                "telegram_campaign_approval_not_staged",
                "worker_not_verified",
            ])
            return {
                "campaign_id": cid,
                "funnel_id": funnel_id,
                "funnel_name": funnel["name"],
                "draft_channel": draft["channel"],
                "funnel_platform": funnel.get("source_platform"),
                "step_count": len(funnel.get("steps", [])),
                "matching_static_step_orders": matched,
                "unmatched_send_step_orders": unmatched,
                "compatible_for_dispatch": False,
                "issues": list(dict.fromkeys(issues)),
                "outbound": False,
            }
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}/funnel", dependencies=[Depends(auth)])
    def compiled_funnel(cid: str):
        db = connect()
        try:
            draft = load(db, cid)
            return {"campaign_id": cid, "steps": compile_campaign_steps(draft),
                    "execution_mode": "operator_review_only", "outbound": False,
                    "note": "Кроки автоматично сформовані з AI-кампанії; відправлення вимкнено."}
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/test-run", dependencies=[Depends(auth)])
    def test_run(cid: str, item: CampaignRunPreviewV3):
        """Persist a local simulation for a real CRM contact. No outbound or legacy runtime."""
        db = connect()
        try:
            draft = load(db, cid)
            contact = db.execute(
                "SELECT id,display_name,lifecycle FROM crm_contacts WHERE id=?",
                (item.contact_id,)).fetchone()
            if contact is None:
                raise HTTPException(404, "crm_contact_not_found")
            if draft["audience"] != "all" and contact["lifecycle"] != draft["audience"]:
                raise HTTPException(422, "contact_outside_campaign_audience")
            if draft["interest_product_id"]:
                match = db.execute("""SELECT 1 FROM crm_v2_product_interests
                    WHERE contact_id=? AND product_id=? LIMIT 1""",
                    (item.contact_id,draft["interest_product_id"])).fetchone()
                memory = db.execute("""SELECT 1 FROM crm_memory_facts
                    WHERE contact_id=? AND kind='interest' AND value=? LIMIT 1""",
                    (item.contact_id,"product:"+draft["interest_product_id"])).fetchone()
                if not match and not memory:
                    raise HTTPException(422, "contact_outside_interest_filter")
            steps = compile_campaign_steps(draft)
            db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_simulations_v3 (
                id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL,
                contact_id TEXT NOT NULL, steps_json TEXT NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL)""")
            sid=uuid.uuid4().hex
            with db:
                db.execute("""INSERT INTO crm_campaign_simulations_v3
                    (id,campaign_id,contact_id,steps_json,status,created_at)
                    VALUES (?,?,?,?,?,?)""",
                    (sid,cid,item.contact_id,json.dumps(steps,ensure_ascii=False),
                     "simulation_only",datetime.now(timezone.utc).isoformat()))
            return {"simulation_id":sid,"campaign_id":cid,"contact_id":item.contact_id,
                    "contact_name":contact["display_name"],"steps":steps,
                    "status":"simulation_only","outbound":False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts", dependencies=[Depends(auth)])
    def drafts():
        db = connect()
        try:
            schema(db)
            rows = db.execute("""SELECT id,title,product_id,scenario,audience,goal,channel,status,updated_at
                FROM crm_marketing_campaign_drafts_v3 ORDER BY created_at DESC LIMIT 100""").fetchall()
            return {"items": [dict(r) for r in rows], "outbound": False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/drafts/{cid}", dependencies=[Depends(auth)])
    def detail(cid: str):
        db = connect()
        try:
            return load(db, cid)
        finally:
            db.close()

    @router.delete("/marketing-wizard/v3/drafts/{cid}", dependencies=[Depends(auth)])
    def delete_draft(cid: str):
        """Delete one operator-confirmed draft; never touch funnels, contacts or messages."""
        db = connect()
        try:
            old = load(db, cid)
            if old["status"] != "draft":
                raise HTTPException(409, "only_draft_campaigns_can_be_deleted")
            with db:
                deleted = db.execute(
                    "DELETE FROM crm_marketing_campaign_drafts_v3 WHERE id=? AND status='draft'",
                    (cid,),
                ).rowcount
                if deleted != 1:
                    raise HTTPException(409, "draft_changed_reload")
            return {"deleted": True, "id": cid, "outbound": False}
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/drafts/{cid}/blocks", dependencies=[Depends(auth)])
    def update(cid: str, item: UpdateV3):
        clean = []
        for b in item.blocks:
            if not isinstance(b, dict) or not isinstance(b.get("title"), str) or not isinstance(b.get("text"), str):
                raise HTTPException(422, "invalid_block")
            if not b["title"].strip() or len(b["title"]) > 150 or len(b["text"]) > 8000:
                raise HTTPException(422, "invalid_block")
            clean.append({"title": b["title"], "text": b["text"]})
        db = connect()
        try:
            old = load(db, cid)
            if old["status"] != "draft" or old["updated_at"] != item.expected_updated_at:
                raise HTTPException(409, "draft_changed_reload")
            new_channel = old["channel"] if item.channel is None else item.channel
            if new_channel not in {"all","instagram","telegram"}:
                raise HTTPException(422, "invalid_channel")
            new_audience = old["audience"] if item.audience is None else item.audience
            if new_audience not in AUDIENCES:
                raise HTTPException(422, "invalid_campaign_audience")
            now = datetime.now(timezone.utc).isoformat()
            with db:
                changed = db.execute("""UPDATE crm_marketing_campaign_drafts_v3
                    SET blocks_json=?,audience=?,channel=?,updated_at=?
                    WHERE id=? AND updated_at=? AND status='draft'""",
                    (json.dumps(clean,ensure_ascii=False),new_audience,new_channel,now,cid,item.expected_updated_at)).rowcount
                if changed != 1:
                    raise HTTPException(409, "draft_changed_reload")
            return load(db, cid)
        finally:
            db.close()
