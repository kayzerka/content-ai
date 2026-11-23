"""Universal, operator-controlled CRM campaign drafts. Never delivers messages."""
import json
import os
import uuid
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from crm_soft_sales_methodology_v1 import METHODOLOGY_VERSION, system_instructions
from crm_campaign_quality_gate_v1 import validate_campaign, audit_metadata

SCENARIOS = {"first_sale", "nurture", "cross_sell", "upsell", "downsell", "reactivation"}
GOALS = {"purchase", "booking", "nurture", "repeat_purchase"}
AUDIENCES = {"all", "cold", "warm"}
BLOCK_NAMES = ["Сегмент і гіпотеза", "Стратегія", "Офер", "Перший контакт",
               "Прогрів", "Заперечення", "CTA", "План каналів"]
MAX_BLOCKS = 12


class GenerateV3(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    product_id: str = Field(min_length=1, max_length=100)
    scenario: str
    audience: str
    goal: str
    interest_product_id: str | None = Field(default=None, max_length=100)
    channel: str = "all"


class UpdateV3(BaseModel):
    blocks: list[dict] = Field(min_length=1, max_length=MAX_BLOCKS)
    expected_updated_at: str
    # Optional for older clients; when provided, persist with the same optimistic lock.
    audience: str | None = None


class CampaignTechnicalGraphV3(BaseModel):
    nodes: list[dict]
    edges: list[dict]


class CampaignDeliveryV3(BaseModel):
    contact_id: str = Field(min_length=1, max_length=120)
    operator_id: str = Field(min_length=1, max_length=128)
    expected_text: str = Field(min_length=1, max_length=4096)
    channel: str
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

    @router.get("/marketing-wizard/v3/options", dependencies=[Depends(auth)])
    def options():
        db = connect()
        try:
            products = catalog(db)
            return {
                "products": [{"id": p["id"], "name": p["name"]} for p in products],
                "interest_groups": [{"id": p["id"], "name": p["name"]} for p in products],
                "scenarios": sorted(SCENARIOS), "goals": sorted(GOALS),
                "audiences": sorted(AUDIENCES), "outbound": False,
            }
        finally:
            db.close()

    @router.post("/marketing-wizard/v3/preview", dependencies=[Depends(auth)])
    def preview(item: GenerateV3):
        if item.scenario not in SCENARIOS or item.goal not in GOALS or item.audience not in AUDIENCES:
            raise HTTPException(422, "invalid_campaign_configuration")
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
            if count == 0:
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
            system = system_instructions(item.scenario)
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
            issues = validate_campaign(payload, product)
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
                raise HTTPException(503, "instagram_render_tunnel_delivery_not_yet_wired")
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
                    "source": "saved" if row else "generated_from_campaign"}
        finally:
            db.close()

    @router.put("/marketing-wizard/v3/drafts/{cid}/technical-graph",
                dependencies=[Depends(auth)])
    def save_technical_graph(cid: str, payload: CampaignTechnicalGraphV3):
        if len(payload.nodes)>100 or len(payload.edges)>300:
            raise HTTPException(422, "graph_too_large")
        ids=[str(n.get("id","")) for n in payload.nodes]
        if any(not i for i in ids) or len(set(ids))!=len(ids):
            raise HTTPException(422, "invalid_node_ids")
        if any(str(e.get("from","")) not in ids or str(e.get("to","")) not in ids for e in payload.edges):
            raise HTTPException(422, "invalid_edge_reference")
        graph={"nodes":payload.nodes,"edges":payload.edges,
               "execution_enabled":False,"media_files_embedded":False}
        db=connect()
        try:
            load(db,cid)
            db.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_technical_graph_v3 (
                campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")
            with db:
                db.execute("""INSERT INTO crm_campaign_technical_graph_v3
                    (campaign_id,graph_json,updated_at) VALUES (?,?,?)
                    ON CONFLICT(campaign_id) DO UPDATE SET
                    graph_json=excluded.graph_json,updated_at=excluded.updated_at""",
                    (cid,json.dumps(graph,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
            return {"campaign_id":cid,"saved":True,"execution_enabled":False,
                    "media_files_embedded":False}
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
            rows = db.execute("""SELECT id,title,product_id,scenario,audience,goal,status,updated_at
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
            new_audience = old["audience"] if item.audience is None else item.audience
            if new_audience not in AUDIENCES:
                raise HTTPException(422, "invalid_campaign_audience")
            now = datetime.now(timezone.utc).isoformat()
            with db:
                changed = db.execute("""UPDATE crm_marketing_campaign_drafts_v3
                    SET blocks_json=?,audience=?,updated_at=?
                    WHERE id=? AND updated_at=? AND status='draft'""",
                    (json.dumps(clean,ensure_ascii=False),new_audience,now,cid,item.expected_updated_at)).rowcount
                if changed != 1:
                    raise HTTPException(409, "draft_changed_reload")
            return load(db, cid)
        finally:
            db.close()
