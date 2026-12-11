# HORAR_RUNTIME_EXPERT_SEMANTICS_V1
from horar_runtime_pin_v1 import pin_engine as _horar_pin_engine_v1
_horar_pin_engine_v1()
from fastapi import Request
from routes.astranova_reports_api import router as astranova_reports_router
from routes.astranova_backup_api import router as astranova_backup_router
from routes.astranova_bot_webhook import router as astranova_bot_router
from telegram_safe_router import router as telegram_safe_router
import traceback
from urllib.parse import parse_qs
import tempfile
from fastapi import Request,  FastAPI, Request, UploadFile, File, Form
from routes.safety_calendar_api import router as safety_calendar_router
from routes.funnels_api import router as funnels_router
from routes.courses_api import router as courses_router
from routes.crm_api_v1 import router as crm_router
from crm_multichannel_api_v1 import router as crm_multichannel_router
from routes.methodology_api import router as methodology_router
from routes.methodology_export_api import router as methodology_export_router
from routes.methodology_library_api import router as methodology_library_v2_router
from routes.tarot_expert_api import router as tarot_expert_router
from routes.horary_api import router as horary_router, start_horary, stop_horary
from routes.horary_workspace import router as horary_workspace_router
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, PlainTextResponse
import sqlite3
import subprocess
import shutil
import os
import ssl
import urllib.request
import requests
import hashlib
from datetime import datetime
from dotenv import load_dotenv

from pathlib import Path
from telegram_birthday_module import (
    init_telegram_birthday_tables,
    get_settings as tg_birthday_get_settings,
    save_settings as tg_birthday_save_settings,
    list_templates as tg_birthday_list_templates,
    upsert_birthday_contact as tg_birthday_upsert_contact,
    list_contacts as tg_birthday_list_contacts,
    list_logs as tg_birthday_list_logs,
    run_birthday_sender as tg_birthday_run_sender,
    maybe_auto_run_birthday_sender,
    export_birthday_contacts_backup,
    restore_birthday_contacts_backup,
    restore_birthday_contacts_from_payload,
)
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(
    BASE_DIR / "data" / "crm_google_calendar.env",
    override=False,
)

from crm_instagram_direct_ui_v1 import router as crm_instagram_direct_router
app = FastAPI()
app.include_router(crm_instagram_direct_router)
app.include_router(astranova_reports_router)
app.include_router(astranova_backup_router)
app.include_router(astranova_bot_router)
app.include_router(safety_calendar_router)


app.include_router(funnels_router)
app.include_router(telegram_safe_router)
app.include_router(courses_router)
from routes.personal_tasks_api_v1 import router as personal_tasks_router
app.include_router(personal_tasks_router)
# CRM GOOGLE CALENDAR CONFIRMATION V1
from routes.crm_api_v1 import admin_auth, db_connect
from crm_consultation_confirmation_registration_v1 import register_confirmation_routes

register_confirmation_routes(
    crm_router,
    admin_auth=admin_auth,
    db_connect=db_connect,
)


# CRM CONSULTATION RESERVATION V1
from fastapi.routing import APIRoute
from crm_consultation_reservation_api_v1 import create_reservation_router
from crm_consultation_confirmation_api_v1 import local_google_calendar_service

_reservation_router = create_reservation_router(
    admin_auth=admin_auth,
    db_connect=db_connect,
    google_service_factory=local_google_calendar_service,
)

for _route in _reservation_router.routes:
    if not isinstance(_route, APIRoute):
        raise RuntimeError("unexpected_reservation_route_type")
    if _route.path != "/consultations/reserve" or _route.methods != {"POST"}:
        raise RuntimeError("unexpected_reservation_route")
    _expected_path = f"{crm_router.prefix}{_route.path}"
    if any(getattr(r, "path", None) == _expected_path for r in crm_router.routes):
        raise RuntimeError("reservation_route_already_registered")
    crm_router.add_api_route(
        _route.path,
        _route.endpoint,
        methods=["POST"],
        name=_route.name,
        tags=_route.tags,
        include_in_schema=_route.include_in_schema,
    )
# /CRM CONSULTATION RESERVATION V1

# CRM BOOKING MANAGEMENT V11
from crm_consultation_management_api_v11 import create_management_router
_management_v11 = create_management_router(
    admin_auth=admin_auth,
    db_connect=db_connect,
    google_service_factory=local_google_calendar_service,
)
for _management_route in _management_v11.routes:
    if not isinstance(_management_route, APIRoute):
        raise RuntimeError("unexpected_management_route_type")
    if _management_route.path not in (
        "/consultations/{booking_id}/cancel",
        "/consultations/{booking_id}/reschedule",
    ) or _management_route.methods != {"POST"}:
        raise RuntimeError("unexpected_management_route")
    if any(getattr(_existing, "path", None) == crm_router.prefix + _management_route.path
           for _existing in crm_router.routes):
        raise RuntimeError("management_route_already_registered")
    crm_router.add_api_route(
        _management_route.path, _management_route.endpoint,
        methods=["POST"], name=_management_route.name,
        tags=_management_route.tags, include_in_schema=_management_route.include_in_schema,
    )
# /CRM BOOKING MANAGEMENT V11

# CRM CONFIRMED CANCELLATION V12
from crm_consultation_confirmed_cancel_v12 import create_confirmed_cancel_router
_confirmed_cancel_v12 = create_confirmed_cancel_router(
    admin_auth=admin_auth, db_connect=db_connect,
    google_service_factory=local_google_calendar_service,
)
for _confirmed_cancel_route in _confirmed_cancel_v12.routes:
    if not isinstance(_confirmed_cancel_route, APIRoute) or _confirmed_cancel_route.path != "/consultations/{booking_id}/cancel-confirmed" or _confirmed_cancel_route.methods != {"POST"}:
        raise RuntimeError("unexpected_confirmed_cancel_route")
    if any(getattr(r, "path", None) == crm_router.prefix + _confirmed_cancel_route.path for r in crm_router.routes):
        raise RuntimeError("confirmed_cancel_route_already_registered")
    crm_router.add_api_route(_confirmed_cancel_route.path, _confirmed_cancel_route.endpoint,
        methods=["POST"], name=_confirmed_cancel_route.name,
        tags=_confirmed_cancel_route.tags, include_in_schema=_confirmed_cancel_route.include_in_schema)
# /CRM CONFIRMED CANCELLATION V12

# CRM_GROWTH_V1_REGISTRATION
from crm_growth_v1 import make_router as _make_growth_router_v1
_growth_router_v1 = _make_growth_router_v1(admin_auth, db_connect)
for _growth_route in _growth_router_v1.routes:
    crm_router.add_api_route(
        _growth_route.path, _growth_route.endpoint,
        methods=list(_growth_route.methods),
        dependencies=list(_growth_route.dependencies),
        name=_growth_route.name,
    )
# END_CRM_GROWTH_V1_REGISTRATION

# CRM_GROWTH_V2_REGISTRATION
from crm_growth_v2 import make_router as _make_growth_router_v2
_growth_router_v2 = _make_growth_router_v2(admin_auth, db_connect)
for _growth_route_v2 in _growth_router_v2.routes:
    crm_router.add_api_route(
        _growth_route_v2.path, _growth_route_v2.endpoint,
        methods=list(_growth_route_v2.methods),
        dependencies=list(_growth_route_v2.dependencies),
        name=_growth_route_v2.name,
    )
# END_CRM_GROWTH_V2_REGISTRATION

# CRM_GROWTH_V3_REGISTRATION
from crm_growth_v3 import make_router as _make_growth_router_v3
_growth_router_v3 = _make_growth_router_v3(admin_auth, db_connect)
for _growth_route_v3 in _growth_router_v3.routes:
    crm_router.add_api_route(
        _growth_route_v3.path, _growth_route_v3.endpoint,
        methods=list(_growth_route_v3.methods),
        dependencies=list(_growth_route_v3.dependencies),
        name=_growth_route_v3.name,
    )
# END_CRM_GROWTH_V3_REGISTRATION

# CRM_UNIFIED_WORKLIST_V49_REGISTRATION
from crm_unified_worklist_v49 import make_router as _make_unified_worklist_v49
_unified_router_v49 = _make_unified_worklist_v49(admin_auth, db_connect)
for _unified_route_v49 in _unified_router_v49.routes:
    crm_router.add_api_route(
        _unified_route_v49.path, _unified_route_v49.endpoint,
        methods=list(_unified_route_v49.methods),
        dependencies=list(_unified_route_v49.dependencies),
        name=_unified_route_v49.name,
    )
# END_CRM_UNIFIED_WORKLIST_V49_REGISTRATION

# CRM_UNIFIED_PIPELINE_V50_REGISTRATION
from crm_unified_pipeline_v50 import make_router as _make_unified_pipeline_v50
_unified_pipeline_v50 = _make_unified_pipeline_v50(admin_auth, db_connect)
for _route_v50 in _unified_pipeline_v50.routes:
    crm_router.add_api_route(_route_v50.path, _route_v50.endpoint,
        methods=list(_route_v50.methods), dependencies=list(_route_v50.dependencies),
        name=_route_v50.name)
# END_CRM_UNIFIED_PIPELINE_V50_REGISTRATION

# CRM_UNIFIED_EXECUTION_V51_REGISTRATION
from crm_unified_execution_v51 import make_router as _make_unified_execution_v51
_unified_execution_v51 = _make_unified_execution_v51(admin_auth, db_connect)
for _route_v51 in _unified_execution_v51.routes:
    crm_router.add_api_route(_route_v51.path, _route_v51.endpoint,
        methods=list(_route_v51.methods), dependencies=list(_route_v51.dependencies),
        name=_route_v51.name)
# END_CRM_UNIFIED_EXECUTION_V51_REGISTRATION

# CRM_UNIFIED_REPORTING_V52_REGISTRATION
from crm_unified_reporting_v52 import make_router as _make_unified_reporting_v52
_unified_reporting_v52 = _make_unified_reporting_v52(admin_auth, db_connect)
for _route_v52 in _unified_reporting_v52.routes:
    crm_router.add_api_route(_route_v52.path, _route_v52.endpoint,
        methods=list(_route_v52.methods), dependencies=list(_route_v52.dependencies),
        name=_route_v52.name)
# END_CRM_UNIFIED_REPORTING_V52_REGISTRATION

# CRM_UNIFIED_SEGMENTATION_V54_REGISTRATION
from crm_unified_segmentation_v54 import make_router as _make_unified_segmentation_v54
_unified_segmentation_v54 = _make_unified_segmentation_v54(admin_auth, db_connect)
for _route_v54 in _unified_segmentation_v54.routes:
    crm_router.add_api_route(_route_v54.path, _route_v54.endpoint,
        methods=list(_route_v54.methods), dependencies=list(_route_v54.dependencies),
        name=_route_v54.name)
# END_CRM_UNIFIED_SEGMENTATION_V54_REGISTRATION

# CRM_UNIFIED_GUIDANCE_V55_REGISTRATION
from crm_unified_guidance_v55 import make_router as _make_unified_guidance_v55
_unified_guidance_v55 = _make_unified_guidance_v55(admin_auth, db_connect)
for _route_v55 in _unified_guidance_v55.routes:
    crm_router.add_api_route(_route_v55.path, _route_v55.endpoint,
        methods=list(_route_v55.methods), dependencies=list(_route_v55.dependencies),
        name=_route_v55.name)
# END_CRM_UNIFIED_GUIDANCE_V55_REGISTRATION

# CRM_UNIFIED_CONSULTATIONS_V56
from crm_unified_consultations_v56 import make_router as _make_consultation_overview_v56
_v56_router = _make_consultation_overview_v56(admin_auth, db_connect)
for _v56_route in _v56_router.routes:
    crm_router.add_api_route(_v56_route.path,_v56_route.endpoint,methods=list(_v56_route.methods),name=_v56_route.name)
# END_CRM_UNIFIED_CONSULTATIONS_V56
# CRM_UNIFIED_OUTCOMES_V57_REGISTRATION
from crm_unified_outcomes_v57 import make_router as _make_unified_outcomes_v57
_unified_outcomes_v57 = _make_unified_outcomes_v57(admin_auth, db_connect)
for _route_v57 in _unified_outcomes_v57.routes:
    crm_router.add_api_route(_route_v57.path,_route_v57.endpoint,methods=list(_route_v57.methods),dependencies=list(_route_v57.dependencies),name=_route_v57.name)
# END_CRM_UNIFIED_OUTCOMES_V57_REGISTRATION

# CRM_CONTACT_AI_V1_REGISTRATION
from crm_contact_ai_v1 import make_router as _make_contact_ai_v1
_contact_ai_router_v1 = _make_contact_ai_v1(admin_auth, db_connect)
for _ai_route in _contact_ai_router_v1.routes:
    crm_router.add_api_route(
        _ai_route.path,
        _ai_route.endpoint,
        methods=list(_ai_route.methods),
        dependencies=list(_ai_route.dependencies),
        name=_ai_route.name,
    )
# END_CRM_CONTACT_AI_V1_REGISTRATION

app.include_router(crm_router)
app.include_router(crm_multichannel_router)

# Native marketing creative studio: public access requires explicit HTTPS host configuration.
from marketing_studio_cards_v1 import register_public as _marketing_studio_register_public_v1
_marketing_studio_register_public_v1(app, db_connect)

# META_QUEUE_ROUTERS_V1
# Enabled only after durable queue integration tests pass.
if os.getenv("META_QUEUE_ENABLED", "0").strip() == "1":
    from meta_webhook_receiver_v1 import router as meta_receiver_router
    from meta_queue_sync_api_v1 import router as meta_queue_sync_router

    app.include_router(meta_receiver_router)
    app.include_router(meta_queue_sync_router)
    from instagram_private_reply_v1 import router as private_reply_router
    app.include_router(private_reply_router)
# /META_QUEUE_ROUTERS_V1


app.include_router(methodology_router)
app.include_router(methodology_export_router)
app.include_router(methodology_library_v2_router)
app.include_router(tarot_expert_router)
app.include_router(horary_router)
app.include_router(horary_workspace_router)


@app.on_event("startup")
async def _horary_startup():
    await start_horary(app)


@app.on_event("shutdown")
async def _horary_shutdown():
    await stop_horary(app)

@app.on_event("startup")
def _marketing_runtime_startup_v1():
    from marketing_runtime_v1 import start
    start(app, db_connect)


@app.on_event("shutdown")
def _marketing_runtime_shutdown_v1():
    from marketing_runtime_v1 import shutdown
    shutdown(app)


MODEL_PATH = "/Volumes/B/Regresolog/content_ai/models/model.gguf"
DB_PATH = os.getenv("CONTENT_AI_DB_PATH", os.path.join(os.getcwd(), "data", "content.db"))

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
DEEPSEEK_API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com").strip()

VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", "change_me")


@app.get("/webhook")
async def verify(request: Request):
    params = request.query_params

    mode = params.get("hub.mode")
    token = (params.get("hub.verify_token") or "").strip()
    challenge = params.get("hub.challenge")

    expected = (
        os.getenv("META_VERIFY_TOKEN")
        or os.getenv("IG_WEBHOOK_VERIFY_TOKEN")
        or VERIFY_TOKEN
        or ""
    ).strip()

    print("[META VERIFY]", {
        "mode": mode,
        "token_len": len(token),
        "expected_len": len(expected),
        "challenge": challenge,
    }, flush=True)

    if mode == "subscribe" and token == expected:
        return PlainTextResponse(str(challenge))

    return {"error": "invalid token", "token_len": len(token), "expected_len": len(expected)}


# META_WEBHOOK_V2_VERIFY_ROUTE
@app.get("/meta/webhook/v2", include_in_schema=False)
async def verify_meta_webhook_v2(request: Request):
    if os.getenv("META_QUEUE_ENABLED", "0").strip() != "1":
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Not found")
    from fastapi import HTTPException

    expected = (
        os.getenv("META_VERIFY_TOKEN")
        or os.getenv("IG_WEBHOOK_VERIFY_TOKEN")
        or VERIFY_TOKEN
        or ""
    ).strip()

    if not expected:
        raise HTTPException(status_code=503, detail="Verification not configured")

    import hmac
    from fastapi.responses import PlainTextResponse

    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token") or ""
    challenge = params.get("hub.challenge")

    if (
        mode != "subscribe"
        or challenge is None
        or not hmac.compare_digest(token, expected)
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid verification request"
        )

    return PlainTextResponse(challenge)
# /META_WEBHOOK_V2_VERIFY_ROUTE




# === IG WEBHOOK SAVE V1 ===
IG_WEBHOOK_DB = Path("db/instagram.sqlite")

def ig_webhook_init_db():
    IG_WEBHOOK_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(IG_WEBHOOK_DB))
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS instagram_webhook_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            object TEXT,
            entry_id TEXT,
            event_time INTEGER,
            sender_id TEXT,
            recipient_id TEXT,
            timestamp INTEGER,
            mid TEXT UNIQUE,
            text TEXT,
            raw_json TEXT
        )
    """)
    con.commit()
    con.close()

from contextvars import ContextVar
_ig_new_webhook_mids = ContextVar('ig_new_webhook_mids', default=frozenset())

def ig_webhook_save_payload(payload: dict) -> int:
    ig_webhook_init_db()
    saved = 0
    new_mids = set()
    con = sqlite3.connect(str(IG_WEBHOOK_DB))
    cur = con.cursor()

    obj = payload.get("object")
    for entry in payload.get("entry") or []:
        entry_id = str(entry.get("id") or "")
        event_time = entry.get("time")

        for m in entry.get("messaging") or []:
            sender_id = str((m.get("sender") or {}).get("id") or "")
            recipient_id = str((m.get("recipient") or {}).get("id") or "")
            ts = m.get("timestamp")
            msg = m.get("message") or {}
            mid = str(msg.get("mid") or "")
            text = msg.get("text")

            if not mid and not text:
                continue

            cur.execute("""
                INSERT OR IGNORE INTO instagram_webhook_messages
                (object, entry_id, event_time, sender_id, recipient_id, timestamp, mid, text, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                obj, entry_id, event_time, sender_id, recipient_id,
                ts, mid, text, json.dumps(m, ensure_ascii=False)
            ))

            if cur.rowcount:
                saved += 1
                if mid:
                    new_mids.add(mid)

    con.commit()
    con.close()
    _ig_new_webhook_mids.set(frozenset(new_mids))
    return saved
# === /IG WEBHOOK SAVE V1 ===

@app.post("/webhook")
async def webhook(req: Request):
    raw = await req.body()

    # Verify Meta webhook signature before any side effects.
    import hmac
    import hashlib
    from fastapi import HTTPException

    app_secret = os.getenv("META_APP_SECRET", "").strip()

    if not app_secret:
        raise HTTPException(
            status_code=503,
            detail="Meta webhook verification unavailable"
        )

    received_signature = req.headers.get(
        "X-Hub-Signature-256", ""
    )

    expected_signature = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        raw,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        received_signature,
        expected_signature
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid Meta webhook signature"
        )


    if os.getenv("META_QUEUE_ENABLED", "0").strip() == "1":
        from meta_webhook_receiver_v1 import receive_meta_webhook
        return await receive_meta_webhook(req)

    print("\n==== WEBHOOK HIT ====")

    try:
        payload = json.loads(raw.decode("utf-8"))
        print(json.dumps(payload, ensure_ascii=False, indent=2))

        saved = ig_webhook_save_payload(payload)
        print(f"IG_WEBHOOK_SAVE_V1 saved={saved}")
        try:
            auto_res = ig_auto_funnel_dispatch_payload(payload, saved)
            print("[IG_AUTO_FUNNEL_DISPATCH]", json.dumps(auto_res, ensure_ascii=False)[:3000], flush=True)
        except Exception as auto_err:
            print("[IG_AUTO_FUNNEL_DISPATCH_ERROR]", repr(auto_err), flush=True)


        # CRM_GRAPH_VERIFIED_INSTAGRAM_INBOUND_V1
        # This hook runs only after HMAC verification and successful webhook
        # persistence. A provider message ID must be newly persisted; echoes,
        # replayed messages and untracked events are never graph transitions.
        try:
            from crm_campaign_graph_inbound_v1 import accept_verified_inbound
            from routes.crm_api_v1 import db_connect as _crm_graph_connect
            _new_mids = _ig_new_webhook_mids.get()
            for _entry in payload.get("entry") or []:
                for _event in _entry.get("messaging") or []:
                    _message = _event.get("message") or {}
                    _mid = str(_message.get("mid") or "")
                    _sender = str((_event.get("sender") or {}).get("id") or "")
                    if (not _mid or _mid not in _new_mids or
                            not _sender or _message.get("is_echo") or
                            not isinstance(_message.get("text"), str) or
                            not _message["text"].strip()):
                        continue
                    _result = accept_verified_inbound(
                        _crm_graph_connect, channel="instagram",
                        provider_sender_id=_sender,
                        provider_event_id="meta:" + _mid,
                        verified_by_adapter=True,
                    )
                    print("[CRM_GRAPH_INSTAGRAM_INBOUND]", _result, flush=True)
        except Exception as _graph_inbound_error:
            # Preserve the verified webhook's existing behavior. Never trigger
            # outbound or silently mark an unprocessed graph event as handled.
            print("[CRM_GRAPH_INSTAGRAM_INBOUND_ERROR]",
                  repr(_graph_inbound_error), flush=True)

        # WEBHOOK_HUMAN_NOTIFY_V2
        try:
            from telegram_safe_router import send_safe

            entry = (payload.get("entry") or [{}])[0]
            messaging = (entry.get("messaging") or [{}])[0]
            msg = messaging.get("message") or {}

            sender_id = ((messaging.get("sender") or {}).get("id") or "unknown")
            recipient_id = ((messaging.get("recipient") or {}).get("id") or "unknown")
            text_msg = msg.get("text") or ""
            mid = msg.get("mid") or ""

            pretty_text = (
                "📩 Instagram Direct webhook\n\n"
                f"💬 Повідомлення: {text_msg or '-'}\n"
                f"👤 Sender ID: {sender_id}\n"
                f"📥 Recipient ID: {recipient_id}\n"
                f"🆔 Message ID: {mid[:80]}{'…' if len(mid) > 80 else ''}\n"
                f"💾 Saved: {saved}"
            )

            send_safe({
                "purpose": "planner_internal",
                "text": pretty_text
            })
        except Exception as notify_err:
            print("[WEBHOOK_HUMAN_NOTIFY_ERROR]", repr(notify_err))

        try:
            if "instagram_reaction_webhook_ingest" in globals():
                instagram_reaction_webhook_ingest(payload)
        except Exception as e:
            print("instagram_reaction_webhook_ingest error:", repr(e))

    except Exception as e:
        print("WEBHOOK ERROR:", repr(e))
        try:
            print(raw.decode("utf-8", errors="replace"))
        except Exception:
            print(raw)

    return {"ok": True}


    print("WEBHOOK EVENT:", data)

    try:
        if "instagram_reaction_webhook_ingest" in globals():
            return instagram_reaction_webhook_ingest(data)
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "raw": data,
        }

    return {"status": "ok", "raw": data}
def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        platform TEXT,
        url TEXT DEFAULT '',
        text TEXT,
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0,
        comments INTEGER DEFAULT 0,
        saves INTEGER DEFAULT 0,
        shares INTEGER DEFAULT 0,
        analysis TEXT DEFAULT '',
        score REAL DEFAULT 0
    )
    """)

    # safe migrations
    cols = [r[1] for r in cur.execute("PRAGMA table_info(posts)").fetchall()]
    if "url" not in cols:
        cur.execute("ALTER TABLE posts ADD COLUMN url TEXT DEFAULT ''")
    if "analysis" not in cols:
        cur.execute("ALTER TABLE posts ADD COLUMN analysis TEXT DEFAULT ''")

    con.commit()
    con.close()


init_db()


def calc_score(views, likes, comments, saves, shares):
    if views <= 0:
        return 0
    return round(((likes + comments * 3 + saves * 4 + shares * 5) / views) * 1000, 2)


def find_llama_cli():
    candidates = [
        shutil.which("llama-cli"),
        shutil.which("main"),
        "/Volumes/B/Regresolog/content_ai/llama.cpp/build/bin/llama-cli",
        "/Volumes/B/Regresolog/llama.cpp/build/bin/llama-cli",
        "/usr/local/bin/llama-cli",
        "/opt/homebrew/bin/llama-cli",
    ]

    for c in candidates:
        if c and os.path.exists(c):
            return c

    return None


def run_deepseek(prompt: str) -> str:
    if not DEEPSEEK_API_KEY:
        return "DEEPSEEK_ERROR: DEEPSEEK_API_KEY не встановлений у .env"

    url = DEEPSEEK_API_BASE.rstrip("/") + "/chat/completions"

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Ти AI-контент директор для Instagram/Facebook/YouTube "
                    "експерта-регресолога/кармолога. Відповідай українською, "
                    "структуровано, практично, з фокусом на продажі, прогрів, "
                    "бренд і контент-стратегію."
                )
            },
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.75,
        "max_tokens": 1400,
        "stream": False
    }

    try:
        r = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=90,
        )

        if r.status_code != 200:
            return f"DEEPSEEK_ERROR {r.status_code}:\n{r.text}"

        data = r.json()
        return data["choices"][0]["message"]["content"].strip()

    except Exception as e:
        return f"DEEPSEEK_EXCEPTION: {e}"


def run_local_llm(prompt: str) -> str:
    url = os.getenv("LOCAL_LLM_URL", "http://127.0.0.1:8081/completion")

    payload = {
        "prompt": prompt,
        "n_predict": 700,
        "temperature": 0.7,
        "top_p": 0.9,
        "stream": False
    }

    try:
        r = requests.post(url, json=payload, timeout=600)
        if r.status_code != 200:
            return f"LOCAL_LLM_ERROR {r.status_code}:\n{r.text}"

        data = r.json()
        return data.get("content", "").strip()

    except Exception as e:
        return f"LOCAL_LLM_EXCEPTION: {e}"

def run_llm(prompt: str) -> str:
    cloud = run_deepseek(prompt)

    if not (
        cloud.startswith("DEEPSEEK_ERROR")
        or cloud.startswith("DEEPSEEK_EXCEPTION")
    ):
        return cloud

    local = run_local_llm(prompt)

    return (
        "⚠️ DeepSeek API не спрацював, увімкнувся fallback.\n\n"
        f"{cloud}\n\n"
        "=== LOCAL FALLBACK RESULT ===\n"
        f"{local}"
    )


@app.get("/")
def root():
    return FileResponse("static/index.html")


@app.get("/llm/status")
def llm_status():
    return {
        "deepseek_key_exists": bool(DEEPSEEK_API_KEY),
        "deepseek_model": DEEPSEEK_MODEL,
        "deepseek_api_base": DEEPSEEK_API_BASE,
        "local_llama_cli": find_llama_cli(),
        "local_model_path": MODEL_PATH,
        "local_model_exists": os.path.exists(MODEL_PATH),
    }


@app.get("/api/crm/ai/owner-smoke-test")
def crm_ai_owner_smoke_test(request: Request):
    """Loopback-only synthetic classifier test using THIS server's DeepSeek config.

    No user input, no CRM reads/writes, no Telegram sends, no AI draft approval.
    The response contains no token, provider body, or private message content.
    """
    from fastapi import HTTPException
    from crm_telegram_conversation_ai_v1 import (
        SYSTEM_POLICY, deepseek_call, validate_model_proposal,
    )

    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="loopback_only")
    if not DEEPSEEK_API_KEY:
        return {"status": "blocked", "reason": "server_deepseek_key_missing",
                "send_allowed": False, "crm_writes": 0, "telegram_sent": 0}
    synthetic = "Хочу навчатися БВ"
    try:
        raw = deepseek_call(
            SYSTEM_POLICY, synthetic, api_key=DEEPSEEK_API_KEY,
            api_base=DEEPSEEK_API_BASE, model_name=DEEPSEEK_MODEL,
        )
        decision = validate_model_proposal(synthetic, raw)
        return {"status": "model_responded", "decision": decision,
                "send_allowed": False, "crm_writes": 0, "telegram_sent": 0}
    except RuntimeError as exc:
        return {"status": "blocked", "reason": str(exc),
                "send_allowed": False, "crm_writes": 0, "telegram_sent": 0}


AI_ANALYSIS_PROMPT_VERSION = "master_reels_v2_2026_05_01"

# --- VIDEO TRANSCRIPT + FRONT ANALYZE PATCH START ---
def extract_audio_from_video(video_path: str) -> str:
    out_path = tempfile.mktemp(suffix=".wav")
    cmd = [
        os.getenv("FFMPEG_BIN", "ffmpeg"), "-y", "-i", video_path,
        "-vn", "-acodec", "pcm_s16le",
        "-ar", "16000", "-ac", "1", out_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out_path


def download_video_to_tmp(video_url: str) -> str:
    tmp_path = tempfile.mktemp(suffix=".mp4")

    headers = {}
    api_token = os.getenv("VIDEO_API_TOKEN", "").strip()
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    with requests.get(video_url, headers=headers, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    return tmp_path


def resolve_video_source(video_path: str = "", video_url: str = "") -> tuple[str, bool]:
    """
    Returns: (local_video_path, should_cleanup)
    """
    video_path = (video_path or "").strip()
    video_url = (video_url or "").strip()

    if video_path:
        src = Path(video_path)

        if not src.exists():
            raise FileNotFoundError(f"video file not found: {video_path}")

        # If path is already ASCII-safe, pass it directly to ffmpeg.
        try:
            video_path.encode("ascii")
            return video_path, False
        except UnicodeEncodeError:
            pass

        # Old macOS / subprocess can fail on Cyrillic paths.
        # Copy to ASCII temp path instead of symlink to avoid symlink loops.
        safe_dir = Path(__file__).resolve().parent / "_tmp_video_sources"
        safe_dir.mkdir(exist_ok=True)

        suffix = src.suffix if src.suffix else ".mp4"
        safe_path = safe_dir / f"input_video_copy{suffix}"

        import shutil
        if safe_path.exists() or safe_path.is_symlink():
            safe_path.unlink()

        shutil.copy2(str(src), str(safe_path))
        return str(safe_path), True

    if video_url:
        local_tmp = download_video_to_tmp(video_url)
        return local_tmp, True

    raise ValueError("empty video_path and empty video_url")


def transcribe_audio_openai(audio_path: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY missing")

    from openai import OpenAI
    client = OpenAI(api_key=api_key)

    with open(audio_path, "rb") as audio_file:
        resp = client.audio.transcriptions.create(
            model=os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe"),
            file=audio_file,
        )

    return getattr(resp, "text", "").strip()


def transcribe_audio_local(audio_path: str) -> str:
    """
    Local fallback via openai-whisper.
    Does NOT require PyAV/av. Requires ffmpeg binary.
    """
    try:
        import whisper
    except Exception as e:
        raise RuntimeError(
            "Local transcription unavailable: openai-whisper not installed. "
            "Run: pip install -U openai-whisper"
        ) from e

    model_name = os.getenv("WHISPER_MODEL", "base").strip() or "base"
    language = os.getenv("WHISPER_LANGUAGE", "uk").strip() or None

    model = whisper.load_model(model_name)
    result = model.transcribe(
        audio_path,
        language=language,
        fp16=False,
    )
    return (result.get("text") or "").strip()


def transcribe_video(video_path: str = "", video_url: str = "") -> str:
    local_video_path, cleanup_video = resolve_video_source(video_path, video_url)
    audio_path = extract_audio_from_video(local_video_path)

    try:
        if os.getenv("OPENAI_API_KEY", "").strip():
            try:
                print("🎙️ transcribe_video: using OpenAI transcription")
                return transcribe_audio_openai(audio_path)
            except Exception as e:
                print(f"⚠️ OpenAI transcription failed, fallback to local: {e}")

        print("🎙️ transcribe_video: using local faster-whisper fallback")
        return transcribe_audio_local(audio_path)

    finally:
        try:
            os.remove(audio_path)
        except Exception:
            pass

        if cleanup_video:
            try:
                os.remove(local_video_path)
            except Exception:
                pass


def build_content_analysis_prompt(text: str = "", video_path: str = "", transcript: str = "") -> str:
    merged = (text or "").strip()

    if transcript.strip():
        merged += "\n\n=== ТРАНСКРИПТ З ВІДЕО ===\n" + transcript.strip()

    clean_text = (
        merged
        .encode("utf-8", errors="ignore")
        .decode("utf-8", errors="ignore")
    ).strip()

    return f"""
Ти — AI контент-стратег, який спеціалізується на вірусних Instagram Reels / TikTok у ніші психології, регресології, кармології, трансформаційних практик і роботи з підсвідомістю.

Твоя задача — бути чесним, прямим, конкретним і практичним контент-директором. Критикуй ідею та структуру, але не принижуй автора і не використовуй образливі формулювання.

Ти аналізуєш відео не як глядач, а як спеціаліст, який відповідає за:
- утримання уваги
- силу першої фрази
- біль аудиторії
- віральність
- коментарі
- підписки
- продаж експертності

ДЖЕРЕЛО:
{video_path or "не передано"}

ТЕКСТ / ТРАНСКРИПТ / ДАНІ З ФРОНТА:
{clean_text}

---

ДАЙ ВІДПОВІДЬ СТРОГО ПО СТРУКТУРІ:

## 1. ОЦІНКА ВІДЕО: 0–100
Дай чесну оцінку відео з точки зору віральності.
Поясни оцінку коротко і жорстко.

## 2. ГОЛОВНА ТЕМА РОЛИКА
Сформулюй тему одним реченням.
Не абстрактно. Максимально конкретно.

## 3. ГОЛОВНИЙ БІЛЬ АУДИТОРІЇ
Напиши:
- який біль тут можна зачепити
- чого людина боїться
- що її мучить
- чому їй треба додивитися це відео

## 4. ЧОМУ ВІДЕО НЕ ЗАЙДЕ / АБО ЧОМУ ЗАЙДЕ
Без загальних фраз.
Напиши конкретно:
- де втрачається увага
- які фрази слабкі
- де немає болю
- де немає тригера
- де занадто багато туману
- що звучить як “вода”

## 5. СИЛА ХУКУ
Оціни перші 3 секунди:
- слабкий / середній / сильний

Поясни:
- чи є інтрига
- чи є біль
- чи є конфлікт
- чи є причина дивитися далі

## 6. 10 СИЛЬНИХ ХУКІВ
Дай 10 варіантів хуків.

Правила:
- до 10 слів
- болючі
- конкретні
- без води
- без езотеричного туману
- такі, які можна сказати в перші 2 секунди

Формат:
1.
2.
3.
4.
5.
6.
7.
8.
9.
10.

## 7. НОВИЙ СЦЕНАРІЙ REELS НА 15–30 СЕКУНД
Дай готовий сценарій по блоках:

Формат:
[0–3 сек] Хук:
текст

[3–8 сек] Підсилення болю:
текст

[8–18 сек] Пояснення:
текст

[18–25 сек] Перелом / інсайт:
текст

[25–30 сек] CTA:
текст

## 8. ЩО ПОКАЗУВАТИ В КАДРІ
Дай конкретні візуальні дії:
- міміка
- рух
- кадр
- зміна плану
- текст на екрані
- де зробити паузу
- де зробити наближення

## 9. ГОТОВІ СУБТИТРИ НА ЕКРАН
Напиши короткі рядки для субтитрів.
Кожен рядок до 7 слів.
Без довгих речень.

## 10. CTA — 5 ВАРІАНТІВ
Дай:
1. CTA на коментар
2. CTA на підписку
3. CTA на збереження
4. CTA на повідомлення в direct
5. CTA на запис / консультацію

## 11. ЯК ЗРОБИТИ ВІДЕО СИЛЬНІШИМ
Дай конкретні правки:
- що прибрати
- що скоротити
- що додати
- яку першу фразу замінити
- де зробити монтажний удар
- який текст винести на екран

## 12. ФІНАЛЬНА ВЕРСІЯ ТЕКСТУ ДЛЯ ЗАПИСУ
Напиши повністю готовий текст, який можна одразу читати на камеру.

Правила відповіді:
- не пиши абстрактно
- не пиши “можливо”
- не згладжуй критику
- не використовуй канцелярит
- давай готові фрази
- говори українською
- якщо відео слабке — скажи прямо, але професійно, без образ і токсичних формулювань
"""


@app.post("/video/transcribe-path")
def video_transcribe_path(video_path: str = "", video_url: str = ""):
    try:
        transcript = transcribe_video(video_path=video_path, video_url=video_url)
        return {
            "status": "ok",
            "video_path": video_path,
            "video_url": video_url,
            "transcript": transcript,
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "transcript": "",
        }


@app.post("/video/analyze-path")
def video_analyze_path(video_path: str = "", video_url: str = ""):
    try:
        transcript = transcribe_video(video_path=video_path, video_url=video_url)
        prompt = build_content_analysis_prompt(
            text="",
            video_path=video_path or video_url,
            transcript=transcript,
        )
        analysis = run_llm(prompt)  # cache disabled

        return {
            "status": "ok",
            "video_path": video_path,
            "transcript": transcript,
            "result": analysis,
            "analysis": analysis,
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "result": "",
        }


@app.post("/analyze")
async def analyze(request: Request):
    text = ""
    video_path = ""
    video_url = ""

    text = request.query_params.get("text", "") or ""
    video_path = request.query_params.get("video_path", "") or ""
    video_url = request.query_params.get("video_url", "") or ""

    try:
        content_type = request.headers.get("content-type", "")

        if "application/json" in content_type:
            data = await request.json()
            text = data.get("text", text) or text
            video_path = data.get("video_path", video_path) or video_path
            video_url = data.get("video_url", video_url) or video_url
        else:
            raw = await request.body()
            parsed = parse_qs(raw.decode("utf-8", errors="ignore"))
            text = (parsed.get("text", [text])[0] or text)
            video_path = (parsed.get("video_path", [video_path])[0] or video_path)
            video_url = (parsed.get("video_url", [video_url])[0] or video_url)
    except Exception as e:
        return {
            "status": "error",
            "error": f"request parse failed: {str(e)}",
            "result": "",
        }

    transcript = ""

    if video_path or video_url:
        try:
            transcript = transcribe_video(video_path=video_path, video_url=video_url)
        except Exception as e:
            return {
                "status": "error",
                "error": f"transcription failed: {str(e)}",
                "traceback": traceback.format_exc(),
                "result": "",
            }

    if not text.strip() and not transcript.strip():
        return {
            "status": "error",
            "error": "empty text and empty transcript",
            "result": "",
        }

    prompt = build_content_analysis_prompt(
        text=text,
        video_path=video_path or video_url,
        transcript=transcript,
    )

    return {
        "status": "ok",
        "result": run_llm(prompt),
        "transcript": transcript,
        "video_path": video_path,
        "video_url": video_url,
    }
# --- VIDEO TRANSCRIPT + FRONT ANALYZE PATCH END ---



@app.post("/posts/add")
def add_post(
    platform: str,
    url: str = "",
    text: str = "",
    views: int = 0,
    likes: int = 0,
    comments: int = 0,
    saves: int = 0,
    shares: int = 0,
    analyze_ai: bool = True,
):
    score = calc_score(views, likes, comments, saves, shares)

    if analyze_ai and text.strip():
        prompt = f"""
Ти AI-контент директор для експерта-регресолога/кармолога.

Проаналізуй конкретний ролик.

Платформа: {platform}
URL: {url}

Опис / текст ролика:
{text}

Метрики:
views={views}
likes={likes}
comments={comments}
saves={saves}
shares={shares}
score={score}

Дай відповідь українською:

1. Тип контенту
2. Головний біль аудиторії
3. Хук: сильний чи слабкий
4. Чому ролик міг спрацювати або не спрацювати
5. Що покращити
6. Який CTA додати
7. Як цей ролик використати у воронці
8. 3 нові ідеї роликів на основі цього
"""
        analysis = run_llm(prompt)  # cache disabled
    else:
        analysis = "AI analysis не запускався: немає тексту/опису або analyze_ai=false."

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        INSERT INTO posts (
            created_at, platform, url, text,
            views, likes, comments, saves, shares,
            analysis, score
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        platform, url, text,
        views, likes, comments, saves, shares,
        analysis, score,
    ))
    post_id = cur.lastrowid
    con.commit()
    con.close()

    return {
        "status": "ok",
        "post_id": post_id,
        "score": score,
        "analysis": analysis,
    }


@app.get("/posts/list")
def list_posts():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM posts ORDER BY id DESC LIMIT 200").fetchall()
    con.close()
    return {"posts": [dict(r) for r in rows]}


@app.get("/posts/stats")
def posts_stats():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    total_posts = cur.execute("SELECT COUNT(*) AS n FROM posts").fetchone()["n"]
    total_views = cur.execute("SELECT COALESCE(SUM(views),0) AS n FROM posts").fetchone()["n"]
    avg_score = cur.execute("SELECT COALESCE(AVG(score),0) AS n FROM posts").fetchone()["n"]

    top_posts = cur.execute("""
        SELECT id, platform, url, text, views, likes, comments, saves, shares, score
        FROM posts
        ORDER BY score DESC, views DESC
        LIMIT 5
    """).fetchall()

    con.close()

    return {
        "total_posts": total_posts,
        "total_views": total_views,
        "avg_score": round(avg_score, 2),
        "top_posts": [dict(r) for r in top_posts],
    }


@app.post("/generate")
def generate(insight: str):
    prompt = f"""
Ти AI-креативний директор для експерта-регресолога.

На основі інсайту:
{insight}

Згенеруй 10 ідей Reels українською.

Для кожної:
1. Назва
2. Хук першої секунди
3. Біль глядача
4. Сценарій 20-40 секунд
5. CTA
6. Ціль: охоплення / довіра / прогрів / продаж
"""
    return {"result": run_llm(prompt)}




@app.get("/login/instagram")
def login_instagram():
    app_id = os.getenv("META_APP_ID", "").strip()
    redirect_uri = os.getenv("META_REDIRECT_URI", "http://127.0.0.1:8000/callback/instagram").strip()

    if not app_id:
        return {"status": "error", "message": "META_APP_ID не встановлений у .env"}

    scope = "pages_show_list"

    url = (
        "https://www.facebook.com/v19.0/dialog/oauth"
        f"?client_id={app_id}"
        f"&redirect_uri={redirect_uri}"
        f"&scope={scope}"
        f"&response_type=code"
    )

    return RedirectResponse(url)


@app.get("/callback/instagram")
def callback_instagram(code: str = "", error: str = "", error_description: str = ""):
    if error:
        return {
            "status": "error",
            "error": error,
            "error_description": error_description,
        }

    app_id = os.getenv("META_APP_ID", "").strip()
    app_secret = os.getenv("META_APP_SECRET", "").strip()
    redirect_uri = os.getenv("META_REDIRECT_URI", "http://127.0.0.1:8000/callback/instagram").strip()

    if not app_id or not app_secret:
        return {"status": "error", "message": "META_APP_ID або META_APP_SECRET не встановлені у .env"}

    token_url = "https://graph.facebook.com/v19.0/oauth/access_token"

    r = requests.get(token_url, params={
        "client_id": app_id,
        "client_secret": app_secret,
        "redirect_uri": redirect_uri,
        "code": code,
    }, timeout=30)

    data = r.json()

    if "access_token" not in data:
        return {
            "status": "error",
            "step": "exchange_code_for_token",
            "response": data,
        }

    access_token = data["access_token"]

    # save token locally
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS integrations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT,
        access_token TEXT,
        raw_json TEXT,
        created_at TEXT
    )
    """)
    cur.execute(
        "INSERT INTO integrations (platform, access_token, raw_json, created_at) VALUES (?, ?, ?, ?)",
        ("instagram", access_token, str(data), datetime.now().isoformat(timespec="seconds"))
    )
    con.commit()
    con.close()

    return {
        "status": "connected",
        "platform": "instagram",
        "message": "Instagram/Facebook токен отримано і збережено локально.",
        "next": "Відкрий /instagram/status для перевірки.",
    }


@app.get("/instagram/status")
def instagram_status():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS integrations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT,
        access_token TEXT,
        raw_json TEXT,
        created_at TEXT
    )
    """)

    row = cur.execute("""
        SELECT id, platform, created_at
        FROM integrations
        WHERE platform='instagram'
        ORDER BY id DESC
        LIMIT 1
    """).fetchone()

    con.close()

    return {
        "connected": bool(row),
        "latest": dict(row) if row else None,
    }




@app.post("/ai/content-score/strategy")
async def ai_content_score_strategy(request: Request):
    payload = await request.json()

    score_id = int(payload.get("score_id") or 0)
    platform = str(payload.get("platform") or "")
    external_id = str(payload.get("external_id") or "")
    url = str(payload.get("url") or "")
    force = bool(payload.get("force") or False)

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)
    ensure_ai_strategy_cache(cur)

    row = None

    if score_id:
        row = cur.execute(
            "SELECT * FROM content_quality_scores WHERE id=?",
            (score_id,)
        ).fetchone()

    if not row and external_id:
        row = cur.execute("""
            SELECT *
            FROM content_quality_scores
            WHERE platform=? AND external_id=?
            ORDER BY id DESC
            LIMIT 1
        """, (platform, external_id)).fetchone()

    if not row and url:
        row = cur.execute("""
            SELECT *
            FROM content_quality_scores
            WHERE platform=? AND url=?
            ORDER BY id DESC
            LIMIT 1
        """, (platform, url)).fetchone()

    if not row:
        con.close()
        return {"status": "error", "error": "score not found"}

    d = dict(row)
    score_id = int(d.get("id") or 0)

    input_blob = json.dumps({
        "score_id": score_id,
        "platform": d.get("platform"),
        "overall_score": d.get("overall_score"),
        "hook_score": d.get("hook_score"),
        "caption_score": d.get("caption_score"),
        "retention_risk": d.get("retention_risk"),
        "verdict": d.get("verdict"),
        "transcript": d.get("transcript") or "",
        "frame_analysis_json": d.get("frame_analysis_json") or "",
        "platform_strategy_json": d.get("platform_strategy_json") or "",
        "analysis": d.get("analysis") or "",
    }, ensure_ascii=False, sort_keys=True)

    input_hash = hashlib.sha256(input_blob.encode("utf-8")).hexdigest()

    cached = cur.execute("""
        SELECT *
        FROM ai_strategy_cache
        WHERE score_id=?
          AND input_hash=?
        ORDER BY id DESC
        LIMIT 1
    """, (score_id, input_hash)).fetchone()

    if cached and not force:
        con.close()
        return {
            "status": "ok",
            "cached": True,
            "score_id": score_id,
            "strategy_id": cached["id"],
            "strategy": cached["strategy"],
            "result": cached["strategy"],
        }

    prompt = f"""
Ти — AI Content Director + Growth Strategist.

У тебе є TECH SCORE ролика. Не дублюй технічний аналіз, а дай рішення: що змінити, як переписати, як використати ролик у воронці.

Платформа:
{d.get("platform")}

SCORES:
overall={d.get("overall_score")}
hook={d.get("hook_score")}
caption={d.get("caption_score")}
retention_risk={d.get("retention_risk")}
verdict={d.get("verdict")}

TRANSCRIPT:
{d.get("transcript") or ""}

FRAME_ANALYSIS_JSON:
{d.get("frame_analysis_json") or ""}

PLATFORM_STRATEGY_JSON:
{d.get("platform_strategy_json") or ""}

TECH_ANALYSIS:
{d.get("analysis") or ""}

Дай українською:

## 1. ГОЛОВНИЙ ВИСНОВОК
## 2. ЩО РОБИТИ З РОЛИКОМ
## 3. НОВИЙ ХУК 0–3 СЕК — 10 варіантів
## 4. НОВИЙ СЦЕНАРІЙ 0–30 СЕК
## 5. CAPTION ДЛЯ ПЛАТФОРМИ — 3 варіанти
## 6. CTA — 5 варіантів
## 7. ВОРОНКА
## 8. ЩО ТЕСТУВАТИ НАСТУПНИМ
"""

    result = run_llm(prompt)

    now = datetime.now().isoformat(timespec="seconds")
    cur.execute("""
        INSERT INTO ai_strategy_cache (
            created_at, updated_at, score_id, platform, external_id, url,
            input_hash, strategy
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        now,
        now,
        score_id,
        d.get("platform") or "",
        d.get("external_id") or "",
        d.get("url") or "",
        input_hash,
        result,
    ))

    strategy_id = cur.lastrowid
    con.commit()
    con.close()

    return {
        "status": "ok",
        "cached": False,
        "score_id": score_id,
        "strategy_id": strategy_id,
        "strategy": result,
        "result": result,
    }




@app.post("/ai/content-theme/batch-detect")
async def ai_content_theme_batch_detect(request: Request):
    payload = await request.json()
    items = payload.get("items") or []

    out = []
    for item in items[:50]:
        platform = str(item.get("platform") or "")
        external_id = str(item.get("id") or item.get("external_id") or "")
        title = str(item.get("title") or "")
        text = str(item.get("text") or item.get("caption") or "")
        transcript = str(item.get("transcript") or "")

        merged = "\n\n".join([x for x in [title, text, transcript] if x.strip()])
        detected = ai_detect_content_theme(platform, merged)

        out.append({
            "id": external_id,
            "platform": platform,
            "theme": detected.get("theme") or "informational",
            "confidence": detected.get("confidence") or 0,
            "reason": detected.get("reason") or "",
            "cached": detected.get("cached", False),
        })

    return {
        "status": "ok",
        "items": out,
    }



# HORAR_FRONTEND_DELIVERY_V1
class _HorarFrontendStaticV1(StaticFiles):
    async def get_response(self, path, scope):
        name = path.replace("\\", "/")
        targeted = (
            name.startswith(("js/horary", "css/horary"))
            and name.endswith((".js", ".css"))
        )
        if targeted:
            scope = dict(scope)
            scope["headers"] = [
                (k, v) for k, v in scope.get("headers", [])
                if k.lower() not in (b"if-none-match", b"if-modified-since")
            ]
        response = await super().get_response(path, scope)
        if targeted:
            response.headers["Cache-Control"] = "no-store, max-age=0, must-revalidate"
            response.headers["Pragma"] = "no-cache"
        return response

app.mount("/static", _HorarFrontendStaticV1(
    directory=str(Path(__file__).resolve().parent / "static")
), name="static")


@app.get("/ui")
def ui():
    return FileResponse("static/index.html")


@app.get("/editor", include_in_schema=False)
def video_editor_page():
    return FileResponse("static/editor.html", headers={"Cache-Control": "no-store"})

def init_drafts_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        title TEXT DEFAULT '',
        caption TEXT DEFAULT '',
        video_path TEXT DEFAULT '',
        platforms TEXT DEFAULT '',
        status TEXT DEFAULT 'draft',
        ai_adapted TEXT DEFAULT ''
    )
    """)
    con.commit()
    con.close()

init_drafts_db()


@app.post("/drafts/add")
def add_draft(
    title: str = "",
    caption: str = "",
    video_path: str = "",
    platforms: str = "Instagram,Facebook,YouTube",
    adapt_ai: bool = True,
):
    ai_adapted = ""

    if adapt_ai and caption.strip():
        prompt = f"""
Ти AI-контент директор для експерта-регресолога/кармолога.

Є базовий caption:
{caption}

Платформи: {platforms}

Адаптуй цей текст окремо під:
1. Instagram Reels
2. Facebook
3. YouTube Shorts

Для кожної платформи дай:
- caption
- перший рядок-хук
- hashtags
- CTA
- що краще сказати в описі
"""
        ai_adapted = run_llm(prompt)

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        INSERT INTO drafts (
            created_at, title, caption, video_path, platforms, status, ai_adapted
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        title, caption, video_path, platforms, "draft", ai_adapted
    ))
    draft_id = cur.lastrowid
    con.commit()
    con.close()

    return {
        "status": "ok",
        "draft_id": draft_id,
        "ai_adapted": ai_adapted
    }


@app.get("/drafts/list")
def list_drafts():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM drafts ORDER BY id DESC LIMIT 100").fetchall()
    con.close()
    return {"drafts": [dict(r) for r in rows]}

def youtube_get_access_token():
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    token_uri = os.getenv("YOUTUBE_TOKEN_URI", "https://oauth2.googleapis.com/token").strip()

    if not client_id or not client_secret or not refresh_token:
        return None, "YOUTUBE env vars missing"

    r = requests.post(token_uri, data={
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }, timeout=30)

    if r.status_code != 200:
        return None, r.text

    return r.json().get("access_token"), None


@app.get("/youtube/status")
def youtube_status():
    token, err = youtube_get_access_token()
    return {
        "connected": bool(token),
        "error": err,
    }


@app.get("/youtube/channel")
def youtube_channel():
    token, err = youtube_get_access_token()
    if err:
        return {"status": "error", "error": err}

    r = requests.get(
        "https://www.googleapis.com/youtube/v3/channels",
        headers={"Authorization": f"Bearer {token}"},
        params={
            "part": "snippet,statistics,contentDetails",
            "mine": "true",
        },
        timeout=30,
    )

    return r.json()


@app.get("/youtube/videos")
def youtube_videos(max_results: int = 10):
    token, err = youtube_get_access_token()
    if err:
        return {"status": "error", "error": err}

    # 1) get uploads playlist
    ch = requests.get(
        "https://www.googleapis.com/youtube/v3/channels",
        headers={"Authorization": f"Bearer {token}"},
        params={
            "part": "contentDetails",
            "mine": "true",
        },
        timeout=30,
    ).json()

    items = ch.get("items", [])
    if not items:
        return {"status": "error", "error": "No channel found", "raw": ch}

    uploads_playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

    # 2) get videos from uploads playlist
    pl = requests.get(
        "https://www.googleapis.com/youtube/v3/playlistItems",
        headers={"Authorization": f"Bearer {token}"},
        params={
            "part": "snippet,contentDetails",
            "playlistId": uploads_playlist,
            "maxResults": max_results,
        },
        timeout=30,
    ).json()

    video_ids = [
        x["contentDetails"]["videoId"]
        for x in pl.get("items", [])
        if "contentDetails" in x and "videoId" in x["contentDetails"]
    ]

    if not video_ids:
        return {"status": "ok", "videos": []}

    stats = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        headers={"Authorization": f"Bearer {token}"},
        params={
            "part": "snippet,statistics",
            "id": ",".join(video_ids),
        },
        timeout=30,
    ).json()

    return {"status": "ok", "videos": stats.get("items", [])}

@app.get("/youtube/public/videos")
def youtube_public_videos(max_results: int = 10):
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    channel_id = os.getenv("YOUTUBE_CHANNEL_ID", "").strip()

    if not api_key or not channel_id:
        return {"status": "error", "error": "YOUTUBE_API_KEY або YOUTUBE_CHANNEL_ID не встановлені у .env"}

    search = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params={
            "key": api_key,
            "channelId": channel_id,
            "part": "snippet,id",
            "order": "date",
            "maxResults": max_results,
            "type": "video",
        },
        timeout=30,
    ).json()

    video_ids = [
        item["id"]["videoId"]
        for item in search.get("items", [])
        if item.get("id", {}).get("videoId")
    ]

    if not video_ids:
        return {"status": "ok", "videos": []}

    stats = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={
            "key": api_key,
            "id": ",".join(video_ids),
            "part": "snippet,statistics",
        },
        timeout=30,
    ).json()

    return {"status": "ok", "videos": stats.get("items", [])}


@app.post("/youtube/public/sync")
def youtube_public_sync(max_results: int = 10):
    data = youtube_public_videos(max_results=max_results)

    if data.get("status") != "ok":
        return data

    videos = data.get("videos", [])
    saved = 0

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    for v in videos:
        video_id = v["id"]
        snippet = v.get("snippet", {})
        statistics = v.get("statistics", {})

        title = snippet.get("title", "")
        description = snippet.get("description", "")
        published_at = snippet.get("publishedAt") or datetime.now().isoformat(timespec="seconds")
        url = f"https://www.youtube.com/watch?v={video_id}"

        views = int(statistics.get("viewCount", 0))
        likes = int(statistics.get("likeCount", 0)) if "likeCount" in statistics else 0
        comments = int(statistics.get("commentCount", 0)) if "commentCount" in statistics else 0

        text = f"{title}\n\n{description}".strip()
        score = calc_score(views, likes, comments, 0, 0)

        analysis = run_llm(f"""
Проаналізуй YouTube відео для експерта-регресолога/кармолога.

Назва:
{title}

Опис:
{description}

Метрики:
views={views}
likes={likes}
comments={comments}
score={score}

Дай:
1. Тема
2. Біль аудиторії
3. Сила заголовка
4. Що покращити
5. 3 ідеї наступних Shorts/Reels
""")

        cur.execute("""
            INSERT INTO posts (
                created_at, platform, url, text,
                views, likes, comments, saves, shares,
                analysis, score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            published_at,
            "YouTube",
            url,
            text,
            views,
            likes,
            comments,
            0,
            0,
            analysis,
            score,
        ))

        saved += 1

    con.commit()
    con.close()

    return {"status": "ok", "saved": saved}

# =============================================================================
# PLATFORM HUB PATCH V1
# YouTube public stats + content versions + scheduler/calendar foundation
# =============================================================================

def init_platform_hub_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS platform_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL,
        account_id TEXT DEFAULT '',
        account_name TEXT DEFAULT '',
        access_token TEXT DEFAULT '',
        refresh_token TEXT DEFAULT '',
        expires_at TEXT DEFAULT '',
        raw_json TEXT DEFAULT '',
        created_at TEXT,
        updated_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        title TEXT DEFAULT '',
        base_caption TEXT DEFAULT '',
        video_path TEXT DEFAULT '',
        image_path TEXT DEFAULT '',
        source_platform TEXT DEFAULT '',
        source_url TEXT DEFAULT '',
        status TEXT DEFAULT 'draft'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS platform_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        content_id INTEGER,
        platform TEXT,
        caption TEXT DEFAULT '',
        hashtags TEXT DEFAULT '',
        location TEXT DEFAULT '',
        privacy_status TEXT DEFAULT 'private',
        scheduled_at TEXT DEFAULT '',
        publish_status TEXT DEFAULT 'draft',
        external_post_id TEXT DEFAULT '',
        external_url TEXT DEFAULT '',
        error TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS post_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        collected_at TEXT,
        platform TEXT,
        external_post_id TEXT,
        external_url TEXT DEFAULT '',
        title TEXT DEFAULT '',
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0,
        comments INTEGER DEFAULT 0,
        shares INTEGER DEFAULT 0,
        saves INTEGER DEFAULT 0,
        watch_time REAL DEFAULT 0,
        avg_view_duration REAL DEFAULT 0,
        raw_json TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS scheduled_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        content_id INTEGER,
        platform_version_id INTEGER,
        platform TEXT,
        scheduled_at TEXT,
        status TEXT DEFAULT 'scheduled',
        error TEXT DEFAULT ''
    )
    """)

    con.commit()
    con.close()


init_platform_hub_db()


def youtube_api_key():
    return os.getenv("YOUTUBE_API_KEY", "").strip()


def get_youtube_public_videos(channel_id: str, max_results: int = 10):
    key = youtube_api_key()
    if not key:
        return {"status": "error", "error": "YOUTUBE_API_KEY не встановлений у .env"}

    search = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params={
            "key": key,
            "channelId": channel_id,
            "part": "snippet,id",
            "order": "date",
            "maxResults": max_results,
            "type": "video",
        },
        timeout=30,
    ).json()

    if "error" in search:
        return {"status": "error", "step": "search", "response": search}

    video_ids = [
        item["id"]["videoId"]
        for item in search.get("items", [])
        if item.get("id", {}).get("kind") == "youtube#video"
    ]

    if not video_ids:
        return {"status": "ok", "videos": []}

    stats = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={
            "key": key,
            "id": ",".join(video_ids),
            "part": "snippet,statistics,contentDetails",
        },
        timeout=30,
    ).json()

    if "error" in stats:
        return {"status": "error", "step": "videos", "response": stats}

    return {"status": "ok", "videos": stats.get("items", [])}


@app.get("/hub/status")
def hub_status():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    tables = {}
    for table in [
        "platform_accounts",
        "content_items",
        "platform_versions",
        "post_metrics",
        "scheduled_posts",
    ]:
        tables[table] = cur.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]

    con.close()

    return {
        "status": "ok",
        "db_path": DB_PATH,
        "youtube_api_key_exists": bool(youtube_api_key()),
        "tables": tables,
    }


@app.get("/youtube/public/videos")
def youtube_public_videos(channel_id: str, max_results: int = 10):
    return get_youtube_public_videos(channel_id, max_results)


@app.post("/youtube/sync_public")
def youtube_sync_public(channel_id: str, max_results: int = 10):
    data = get_youtube_public_videos(channel_id, max_results)

    if data.get("status") != "ok":
        return data

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    saved = 0

    for v in data.get("videos", []):
        video_id = v.get("id", "")
        snippet = v.get("snippet", {})
        statistics = v.get("statistics", {})

        title = snippet.get("title", "")
        description = snippet.get("description", "")
        published_at = snippet.get("publishedAt") or datetime.now().isoformat(timespec="seconds")
        url = f"https://www.youtube.com/watch?v={video_id}"

        views = int(statistics.get("viewCount", 0) or 0)
        likes = int(statistics.get("likeCount", 0) or 0)
        comments = int(statistics.get("commentCount", 0) or 0)

        cur.execute("""
            INSERT INTO post_metrics (
                collected_at, platform, external_post_id, external_url,
                title, views, likes, comments, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "youtube",
            video_id,
            url,
            title,
            views,
            likes,
            comments,
            str(v),
        ))

        cur.execute("""
            INSERT INTO posts (
                created_at, platform, url, text,
                views, likes, comments, saves, shares,
                analysis, score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            published_at,
            "YouTube",
            url,
            f"{title}\n\n{description}".strip(),
            views,
            likes,
            comments,
            0,
            0,
            "Imported from YouTube API. AI analysis not generated yet.",
            calc_score(views, likes, comments, 0, 0),
        ))

        saved += 1

    con.commit()
    con.close()

    return {
        "status": "ok",
        "saved": saved,
        "message": "YouTube відео + метрики збережено в posts і post_metrics.",
    }


@app.post("/content/items/add")
def content_item_add(
    title: str = "",
    base_caption: str = "",
    video_path: str = "",
    image_path: str = "",
    source_platform: str = "",
    source_url: str = "",
):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        INSERT INTO content_items (
            created_at, title, base_caption, video_path,
            image_path, source_platform, source_url, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        title,
        base_caption,
        video_path,
        image_path,
        source_platform,
        source_url,
        "draft",
    ))

    content_id = cur.lastrowid
    con.commit()
    con.close()

    return {"status": "ok", "content_id": content_id}


@app.get("/content/items/list")
def content_items_list():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT *
        FROM content_items
        ORDER BY id DESC
        LIMIT 200
    """).fetchall()
    con.close()

    return {"items": [dict(r) for r in rows]}


@app.post("/content/adapt")
def content_adapt(content_id: int, platforms: str = "Instagram,Facebook,YouTube"):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    item = cur.execute("""
        SELECT *
        FROM content_items
        WHERE id=?
    """, (content_id,)).fetchone()

    if not item:
        con.close()
        return {"status": "error", "error": "content_id not found"}

    prompt = f"""
Ти AI-контент директор.

Є один базовий контент:

Назва:
{item["title"]}

Базовий caption:
{item["base_caption"]}

Платформи:
{platforms}

Зроби адаптацію окремо під кожну платформу:
- Instagram Reels
- Facebook
- YouTube Shorts
- Facebook Reels

Для кожної платформи дай:
1. caption
2. хук першого рядка
3. hashtags
4. CTA
5. місцеположення/гео, якщо доречно
6. privacy/status рекомендацію
7. що НЕ писати на цій платформі

Відповідь зроби структуровано українською.
"""

    ai_result = run_llm(prompt)

    for platform in [p.strip() for p in platforms.split(",") if p.strip()]:
        cur.execute("""
            INSERT INTO platform_versions (
                created_at, content_id, platform, caption,
                hashtags, location, privacy_status, publish_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            content_id,
            platform,
            ai_result,
            "",
            "",
            "private" if platform.lower() in ("youtube", "facebook") else "",
            "draft",
        ))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "content_id": content_id,
        "platforms": platforms,
        "ai_adaptation": ai_result,
    }


@app.get("/platform_versions/list")
def platform_versions_list(content_id: int = 0):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    base_select = """
        SELECT
            pv.*,
            c.title AS content_title,
            c.base_caption AS content_base_caption,
            c.video_path AS content_video_path,
            c.image_path AS content_image_path,
            c.source_platform AS content_source_platform,
            c.source_url AS content_source_url,
            c.created_at AS content_created_at
        FROM platform_versions pv
        LEFT JOIN content_items c ON c.id = pv.content_id
    """

    if content_id:
        rows = con.execute(base_select + """
            WHERE pv.content_id=?
            ORDER BY pv.id DESC
        """, (content_id,)).fetchall()
    else:
        rows = con.execute(base_select + """
            ORDER BY pv.id DESC
            LIMIT 300
        """).fetchall()

    con.close()
    return {"versions": [dict(r) for r in rows]}


@app.post("/schedule/add")
def schedule_add(
    platform_version_id: int,
    scheduled_at: str,
):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    pv = cur.execute("""
        SELECT *
        FROM platform_versions
        WHERE id=?
    """, (platform_version_id,)).fetchone()

    if not pv:
        con.close()
        return {"status": "error", "error": "platform_version_id not found"}

    cur.execute("""
        INSERT INTO scheduled_posts (
            created_at, content_id, platform_version_id,
            platform, scheduled_at, status
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        pv["content_id"],
        platform_version_id,
        pv["platform"],
        scheduled_at,
        "scheduled",
    ))

    cur.execute("""
        UPDATE platform_versions
        SET scheduled_at=?, publish_status='scheduled'
        WHERE id=?
    """, (scheduled_at, platform_version_id))

    schedule_id = cur.lastrowid
    con.commit()
    con.close()

    return {"status": "ok", "schedule_id": schedule_id}


@app.get("/calendar/events")
def calendar_events():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    rows = con.execute("""
        SELECT
            s.id,
            s.platform,
            s.scheduled_at,
            s.status,
            c.title,
            pv.caption
        FROM scheduled_posts s
        LEFT JOIN content_items c ON c.id = s.content_id
        LEFT JOIN platform_versions pv ON pv.id = s.platform_version_id
        ORDER BY s.scheduled_at ASC
        LIMIT 500
    """).fetchall()

    con.close()

    events = []
    for r in rows:
        events.append({
            "id": r["id"],
            "title": f'{r["platform"]}: {r["title"] or "content"}',
            "start": r["scheduled_at"],
            "status": r["status"],
            "platform": r["platform"],
            "caption": r["caption"],
        })

    return {"events": events}


@app.post("/scheduler/run_once")
def scheduler_run_once():
    """
    Поки що це безпечний dry-run.
    Він знаходить усе, що вже треба публікувати, але НЕ пушить у соцмережі.
    Реальний publish підключимо окремими OAuth-патчами.
    """
    now = datetime.now().isoformat(timespec="seconds")

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    due = cur.execute("""
        SELECT *
        FROM scheduled_posts
        WHERE status='scheduled'
          AND scheduled_at <= ?
        ORDER BY scheduled_at ASC
        LIMIT 50
    """, (now,)).fetchall()

    con.close()

    return {
        "status": "ok",
        "mode": "dry_run",
        "due_count": len(due),
        "due": [dict(r) for r in due],
        "next": "Наступний патч: реальний publisher для YouTube/Meta/Facebook.",
    }

# =============================================================================
# END PLATFORM HUB PATCH V1
# =============================================================================

# =============================================================================
# PLATFORM HUB PATCH V2
# Safe YouTube sync without duplicates + calendar helper endpoints
# =============================================================================

def init_platform_hub_v2_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ux_post_metrics_platform_external_collected
        ON post_metrics(platform, external_post_id, collected_at)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS ix_post_metrics_platform_external
        ON post_metrics(platform, external_post_id)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS ix_scheduled_posts_status_time
        ON scheduled_posts(status, scheduled_at)
    """)

    con.commit()
    con.close()


init_platform_hub_v2_db()


@app.post("/youtube/sync_public_safe")
def youtube_sync_public_safe(channel_id: str, max_results: int = 10):
    data = get_youtube_public_videos(channel_id, max_results)

    if data.get("status") != "ok":
        return data

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    saved_metrics = 0
    saved_posts = 0
    skipped_posts = 0

    for v in data.get("videos", []):
        video_id = v.get("id", "")
        if not video_id:
            continue

        snippet = v.get("snippet", {})
        statistics = v.get("statistics", {})

        title = snippet.get("title", "")
        description = snippet.get("description", "")
        published_at = snippet.get("publishedAt") or datetime.now().isoformat(timespec="seconds")
        url = f"https://www.youtube.com/watch?v={video_id}"

        views = int(statistics.get("viewCount", 0) or 0)
        likes = int(statistics.get("likeCount", 0) or 0)
        comments = int(statistics.get("commentCount", 0) or 0)

        existing_post = cur.execute("""
            SELECT id
            FROM posts
            WHERE platform='YouTube'
              AND url=?
            LIMIT 1
        """, (url,)).fetchone()

        cur.execute("""
            INSERT INTO post_metrics (
                collected_at, platform, external_post_id, external_url,
                title, views, likes, comments, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "youtube",
            video_id,
            url,
            title,
            views,
            likes,
            comments,
            str(v),
        ))
        saved_metrics += 1

        if existing_post:
            cur.execute("""
                UPDATE posts
                SET created_at=?,
                    views=?,
                    likes=?,
                    comments=?,
                    score=?,
                    analysis=CASE
                        WHEN analysis IS NULL OR analysis='' OR analysis LIKE 'Imported from YouTube API%'
                        THEN ?
                        ELSE analysis
                    END
                WHERE id=?
            """, (
                published_at,
                views,
                likes,
                comments,
                calc_score(views, likes, comments, 0, 0),
                "Imported from YouTube API. Updated by safe sync.",
                existing_post["id"],
            ))
            skipped_posts += 1
        else:
            cur.execute("""
                INSERT INTO posts (
                    created_at, platform, url, text,
                    views, likes, comments, saves, shares,
                    analysis, score
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(timespec="seconds"),
                "YouTube",
                url,
                f"{title}\n\n{description}".strip(),
                views,
                likes,
                comments,
                0,
                0,
                "Imported from YouTube API. AI analysis not generated yet.",
                calc_score(views, likes, comments, 0, 0),
            ))
            saved_posts += 1

    con.commit()
    con.close()

    return {
        "status": "ok",
        "saved_posts": saved_posts,
        "updated_existing_posts": skipped_posts,
        "saved_metrics_snapshots": saved_metrics,
    }


@app.get("/analytics/platform_summary")
def analytics_platform_summary():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    rows = con.execute("""
        SELECT
            platform,
            COUNT(*) AS posts,
            SUM(views) AS views,
            SUM(likes) AS likes,
            SUM(comments) AS comments,
            SUM(saves) AS saves,
            SUM(shares) AS shares,
            ROUND(AVG(score), 2) AS avg_score
        FROM posts
        GROUP BY platform
        ORDER BY views DESC
    """).fetchall()

    con.close()
    return {"summary": [dict(r) for r in rows]}


@app.get("/calendar/feed")
def calendar_feed():
    data = calendar_events()
    return data.get("events", [])

# =============================================================================
# END PLATFORM HUB PATCH V2
# =============================================================================

# =============================================================================
# PLATFORM HUB PATCH V3
# Structured per-platform AI adaptation JSON
# =============================================================================

import json
import re


def _extract_json_object(text: str):
    if not text:
        return None

    text = text.strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return None

    try:
        return json.loads(m.group(0))
    except Exception:
        return None


@app.post("/content/adapt_v2")
def content_adapt_v2(content_id: int, platforms: str = "Instagram,Facebook,YouTube"):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    item = cur.execute("""
        SELECT *
        FROM content_items
        WHERE id=?
    """, (content_id,)).fetchone()

    if not item:
        con.close()
        return {"status": "error", "error": "content_id not found"}

    platform_list = [p.strip() for p in platforms.split(",") if p.strip()]

    prompt = f"""
Ти AI-контент директор.

Є базовий контент:

TITLE:
{item["title"]}

BASE_CAPTION:
{item["base_caption"]}

VIDEO_PATH:
{item["video_path"]}

Потрібно адаптувати контент окремо під ці платформи:
{platform_list}

Поверни ТІЛЬКИ валідний JSON без markdown, без пояснень.

Формат строго такий:

{{
  "Instagram": {{
    "caption": "...",
    "hook": "...",
    "hashtags": "...",
    "cta": "...",
    "location": "...",
    "privacy_status": "public",
    "dont_write": "..."
  }},
    "YouTube": {{
    "caption": "...",
    "hook": "...",
    "hashtags": "...",
    "cta": "...",
    "location": "",
    "privacy_status": "private",
    "dont_write": "..."
  }},
  "Facebook": {{
    "caption": "...",
    "hook": "...",
    "hashtags": "...",
    "cta": "...",
    "location": "...",
    "privacy_status": "public",
    "dont_write": "..."
  }}
}}

Правила:
- Instagram: сильний перший рядок, емоція, збереження, коментар.
- Facebook: коротше, провокативніше, перші 3 секунди, мінімум довгого тексту.
- YouTube Shorts: SEO-заголовок у caption, #shorts, підписка.
- Facebook: тепліше, більше контексту, можна довше.
- Якщо контент тестовий, все одно зроби коротку робочу адаптацію без довгих пояснень.
"""

    ai_text = run_llm(prompt)
    parsed = _extract_json_object(ai_text)

    if not parsed:
        con.close()
        return {
            "status": "error",
            "error": "AI did not return valid JSON",
            "raw": ai_text,
        }

    created = []

    for platform in platform_list:
        data = parsed.get(platform) or parsed.get(platform.lower()) or {}

        caption_parts = [
            data.get("hook", "").strip(),
            data.get("caption", "").strip(),
            data.get("cta", "").strip(),
            data.get("dont_write", "").strip(),
        ]

        caption = "\n\n".join([x for x in caption_parts if x])

        cur.execute("""
            INSERT INTO platform_versions (
                created_at,
                content_id,
                platform,
                caption,
                hashtags,
                location,
                privacy_status,
                publish_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            content_id,
            platform,
            caption,
            data.get("hashtags", ""),
            data.get("location", ""),
            data.get("privacy_status", "private" if platform.lower() == "youtube" else "public"),
            "draft",
        ))

        created.append({
            "platform_version_id": cur.lastrowid,
            "platform": platform,
        })

    con.commit()
    con.close()

    return {
        "status": "ok",
        "content_id": content_id,
        "created": created,
        "parsed": parsed,
    }


@app.get("/platform_versions/short")
def platform_versions_short(content_id: int = 0):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    if content_id:
        rows = con.execute("""
            SELECT
                id,
                content_id,
                platform,
                substr(caption, 1, 240) AS caption_preview,
                hashtags,
                location,
                privacy_status,
                scheduled_at,
                publish_status
            FROM platform_versions
            WHERE content_id=?
            ORDER BY id DESC
        """, (content_id,)).fetchall()
    else:
        rows = con.execute("""
            SELECT
                id,
                content_id,
                platform,
                substr(caption, 1, 240) AS caption_preview,
                hashtags,
                location,
                privacy_status,
                scheduled_at,
                publish_status
            FROM platform_versions
            ORDER BY id DESC
            LIMIT 100
        """).fetchall()

    con.close()
    return {"versions": [dict(r) for r in rows]}

# =============================================================================
# END PLATFORM HUB PATCH V3
# =============================================================================

# =============================================================================
# PLATFORM HUB PATCH V4
# YouTube OAuth + real video upload
# =============================================================================

from pathlib import Path

try:
    from googleapiclient.discovery import build as google_build
    from googleapiclient.http import MediaFileUpload
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request as GoogleAuthRequest
except Exception:
    google_build = None
    MediaFileUpload = None
    Credentials = None
    InstalledAppFlow = None
    GoogleAuthRequest = None


YOUTUBE_UPLOAD_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def _youtube_oauth_paths():
    client_file = os.getenv("YOUTUBE_CLIENT_SECRETS_FILE", "./client_secret.json").strip()
    token_file = os.getenv("YOUTUBE_TOKEN_FILE", "./youtube_token.json").strip()
    return client_file, token_file


def _youtube_oauth_ready():
    client_file, token_file = _youtube_oauth_paths()
    return {
        "google_libs_ok": bool(google_build and MediaFileUpload and Credentials and InstalledAppFlow and GoogleAuthRequest),
        "client_secret_file": client_file,
        "client_secret_exists": Path(client_file).exists(),
        "token_file": token_file,
        "token_exists": Path(token_file).exists(),
        "scopes": YOUTUBE_UPLOAD_SCOPES,
    }


def get_youtube_oauth_credentials(force_reauth: bool = False):
    if not all([google_build, MediaFileUpload, Credentials, InstalledAppFlow, GoogleAuthRequest]):
        raise RuntimeError("Google OAuth libraries are not installed. Run: pip install google-api-python-client google-auth google-auth-oauthlib google-auth-httplib2")

    client_file, token_file = _youtube_oauth_paths()

    if not Path(client_file).exists():
        raise RuntimeError(f"OAuth client secret file not found: {client_file}")

    creds = None

    if Path(token_file).exists() and not force_reauth:
        try:
            creds = Credentials.from_authorized_user_file(token_file, YOUTUBE_UPLOAD_SCOPES)
        except Exception:
            creds = None

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())

    if not creds or not creds.valid or force_reauth:
        flow = InstalledAppFlow.from_client_secrets_file(client_file, YOUTUBE_UPLOAD_SCOPES)
        creds = flow.run_local_server(
            port=8080,
            prompt="consent",
            access_type="offline",
        )

        with open(token_file, "w") as f:
            f.write(creds.to_json())

    return creds


def get_youtube_oauth_client(force_reauth: bool = False):
    creds = get_youtube_oauth_credentials(force_reauth=force_reauth)
    return google_build("youtube", "v3", credentials=creds)


@app.get("/youtube/oauth/status")
def youtube_oauth_status():
    return {
        "status": "ok",
        "oauth": _youtube_oauth_ready(),
    }


@app.post("/youtube/oauth/connect")
def youtube_oauth_connect(force_reauth: bool = False):
    try:
        creds = get_youtube_oauth_credentials(force_reauth=force_reauth)
        return {
            "status": "ok",
            "token_file": _youtube_oauth_paths()[1],
            "valid": bool(creds and creds.valid),
            "expired": bool(getattr(creds, "expired", False)),
            "has_refresh_token": bool(getattr(creds, "refresh_token", None)),
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "oauth": _youtube_oauth_ready(),
        }


@app.get("/youtube/oauth/mine")
def youtube_oauth_mine():
    try:
        youtube = get_youtube_oauth_client()
        res = youtube.channels().list(
            part="snippet,statistics,contentDetails",
            mine=True,
        ).execute()
        return {
            "status": "ok",
            "channels": res.get("items", []),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _guess_youtube_category_id(platform_version_row):
    return "22"


@app.post("/youtube/upload_platform_version")
def youtube_upload_platform_version(platform_version_id: int):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    pv = cur.execute("""
        SELECT *
        FROM platform_versions
        WHERE id=?
    """, (platform_version_id,)).fetchone()

    if not pv:
        con.close()
        return {"status": "error", "error": "platform_version_id not found"}

    if str(pv["platform"]).lower() != "youtube":
        con.close()
        return {
            "status": "error",
            "error": f"platform_version_id={platform_version_id} is platform={pv['platform']}, not YouTube",
        }

    item = cur.execute("""
        SELECT *
        FROM content_items
        WHERE id=?
    """, (pv["content_id"],)).fetchone()

    if not item:
        con.close()
        return {"status": "error", "error": "content item not found"}

    video_path = (item["video_path"] or "").strip()

    if not video_path:
        con.close()
        return {
            "status": "error",
            "error": "content_items.video_path is empty",
        }

    if not Path(video_path).exists():
        con.close()
        return {
            "status": "error",
            "error": f"video file not found: {video_path}",
        }

    title = (item["title"] or "").strip() or "Uploaded video"
    description = (pv["caption"] or "").strip()

    hashtags = (pv["hashtags"] or "").strip()
    if hashtags and hashtags not in description:
        description = (description + "\n\n" + hashtags).strip()

    privacy_status = (pv["privacy_status"] or "private").strip().lower()
    if privacy_status not in ("private", "unlisted", "public"):
        privacy_status = "private"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": [x.strip().lstrip("#") for x in hashtags.split() if x.strip()],
            "categoryId": _guess_youtube_category_id(pv),
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    try:
        youtube = get_youtube_oauth_client()

        media = MediaFileUpload(
            video_path,
            chunksize=-1,
            resumable=True,
        )

        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        response = None
        last_progress = 0

        while response is None:
            status, response = request.next_chunk()
            if status:
                last_progress = int(status.progress() * 100)

        video_id = response.get("id", "")
        external_url = f"https://www.youtube.com/watch?v={video_id}" if video_id else ""

        cur.execute("""
            UPDATE platform_versions
            SET publish_status=?,
                external_post_id=?,
                external_url=?,
                error=?
            WHERE id=?
        """, (
            "published" if video_id else "uploaded_unknown",
            video_id,
            external_url,
            "",
            platform_version_id,
        ))

        cur.execute("""
            INSERT INTO posts (
                created_at, platform, url, text,
                views, likes, comments, saves, shares,
                analysis, score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "YouTube",
            external_url,
            title + "\n\n" + description,
            0,
            0,
            0,
            0,
            0,
            "Uploaded via Platform Hub YouTube OAuth.",
            0,
        ))

        con.commit()
        con.close()

        return {
            "status": "ok",
            "platform_version_id": platform_version_id,
            "youtube_video_id": video_id,
            "url": external_url,
            "privacy_status": privacy_status,
            "progress": last_progress,
            "raw": response,
        }

    except Exception as e:
        cur.execute("""
            UPDATE platform_versions
            SET publish_status='failed',
                error=?
            WHERE id=?
        """, (str(e), platform_version_id))

        con.commit()
        con.close()

        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "platform_version_id": platform_version_id,
        }


    # =========================
    # Instagram API endpoints
    # =========================

    @app.get("/api/ig/media")
    def ig_media():
        url = f"https://graph.facebook.com/v25.0/{IG_USER_ID}/media"
        params = {
            "fields": "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count,video_views",
            "access_token": IG_ACCESS_TOKEN,
        }
        r = requests.get(url, params=params, timeout=30)
        return r.json()


    @app.get("/api/ig/media/{media_id}/insights")
    def ig_media_insights(media_id: str):
        url = f"https://graph.facebook.com/v25.0/{media_id}/insights"
        params = {
            "metric": "reach,likes,comments,saved,shares,total_interactions,views,video_views,total_views",
            "access_token": IG_ACCESS_TOKEN,
        }
        r = requests.get(url, params=params, timeout=30)
        return r.json()


    @app.post("/api/ig/publish-image")
    def ig_publish_image(payload: dict):
        image_url = payload.get("image_url")
        caption = payload.get("caption", "")

        create_url = f"https://graph.facebook.com/v25.0/{IG_USER_ID}/media"
        create_resp = requests.post(create_url, data={
            "image_url": image_url,
            "caption": caption,
            "access_token": IG_ACCESS_TOKEN,
        }, timeout=60).json()

        creation_id = create_resp.get("id")
        if not creation_id:
            return {"ok": False, "error": create_resp}

        publish_url = f"https://graph.facebook.com/v25.0/{IG_USER_ID}/media_publish"
        publish_resp = requests.post(publish_url, data={
            "creation_id": creation_id,
            "access_token": IG_ACCESS_TOKEN,
        }, timeout=60).json()

        return {"ok": True, "publish": publish_resp}# =============================================================================
# END PLATFORM HUB PATCH V4
# =============================================================================


# =============================================================================
# INSTAGRAM GRAPH API PATCH V1
# Frontend-safe endpoints: media stats + image publishing
# =============================================================================

def _ig_env():
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    if not token or not ig_user_id:
        return None, None, {
            "status": "error",
            "error": "IG_ACCESS_TOKEN або IG_USER_ID не встановлені у .env",
        }
    return token, ig_user_id, None


@app.get("/api/ig/status")
def api_ig_status():
    token, ig_user_id, err = _ig_env()
    if err:
        return err

    r = requests.get(
        f"https://graph.facebook.com/v25.0/{ig_user_id}",
        params={
            "fields": "id,username",
            "access_token": token,
        },
        timeout=30,
    )

    return {
        "status": "ok" if r.status_code == 200 else "error",
        "http_status": r.status_code,
        "response": r.json(),
    }


def _ig_insights_to_map(raw):
    out = {}
    for item in (raw or {}).get("data", []):
        name = item.get("name")
        values = item.get("values") or []
        val = values[0].get("value") if values and isinstance(values[0], dict) else 0
        try:
            out[name] = int(val or 0)
        except Exception:
            out[name] = val or 0
    return out


@app.get("/api/ig/media")
def api_ig_media(limit: int = 25, enrich: int = 1):
    token, ig_user_id, err = _ig_env()
    if err:
        return err

    r = requests.get(
        f"https://graph.facebook.com/v25.0/{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count",
            "limit": limit,
            "access_token": token,
        },
        timeout=30,
    )

    data = r.json()
    if "error" in data or not enrich:
        return data

    enriched = []
    for item in data.get("data", []):
        media_id = item.get("id")
        insights_raw = {}
        insights = {}

        if media_id:
            # Meta часто міняє назви метрик. Пробуємо набір, якщо частина не підтримується — fallback.
            metric_sets = [
                "views,reach,likes,comments,saved,shares,total_interactions",
                "plays,reach,likes,comments,saved,shares,total_interactions",
                "video_views,reach,likes,comments,saved,shares,total_interactions",
                "reach,likes,comments,saved,shares,total_interactions",
            ]

            for metric in metric_sets:
                rr = requests.get(
                    f"https://graph.facebook.com/v25.0/{media_id}/insights",
                    params={
                        "metric": metric,
                        "access_token": token,
                    },
                    timeout=30,
                )
                insights_raw = rr.json()
                if "error" not in insights_raw:
                    insights = _ig_insights_to_map(insights_raw)
                    break

        views = (
            insights.get("views")
            or insights.get("plays")
            or insights.get("video_views")
            or insights.get("total_views")
            or 0
        )

        item["insights"] = insights
        item["insights_raw"] = insights_raw
        item["views"] = int(views or 0)
        item["reach"] = int(insights.get("reach") or 0)
        item["saves"] = int(insights.get("saved") or insights.get("saves") or 0)
        item["shares"] = int(insights.get("shares") or 0)
        item["total_interactions"] = int(insights.get("total_interactions") or 0)

        enriched.append(item)

    data["data"] = enriched
    data["enriched"] = True
    return data


@app.get("/api/ig/media/{media_id}/insights")
def api_ig_media_insights(media_id: str):
    token, ig_user_id, err = _ig_env()
    if err:
        return err

    r = requests.get(
        f"https://graph.facebook.com/v25.0/{media_id}/insights",
        params={
            "metric": "reach,likes,comments,saved,shares,total_interactions,views,video_views,total_views",
            "access_token": token,
        },
        timeout=30,
    )

    return r.json()


@app.post("/api/ig/publish-image")
def api_ig_publish_image(payload: dict):
    token, ig_user_id, err = _ig_env()
    if err:
        return err

    image_url = (payload.get("image_url") or "").strip()
    caption = payload.get("caption") or ""

    if not image_url:
        return {"status": "error", "error": "image_url required"}

    create_resp = requests.post(
        f"https://graph.facebook.com/v25.0/{ig_user_id}/media",
        data={
            "image_url": image_url,
            "caption": caption,
            "access_token": token,
        },
        timeout=60,
    ).json()

    creation_id = create_resp.get("id")
    if not creation_id:
        return {
            "status": "error",
            "stage": "create_container",
            "response": create_resp,
        }

    publish_resp = requests.post(
        f"https://graph.facebook.com/v25.0/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": token,
        },
        timeout=60,
    ).json()

    return {
        "status": "ok" if publish_resp.get("id") else "error",
        "container": create_resp,
        "publish": publish_resp,
    }

# =============================================================================
# END INSTAGRAM GRAPH API PATCH V1
# =============================================================================




# =============================================================================
# PLATFORM STATUS PATCH V2
# Frontend platform connection checks
# =============================================================================

@app.get("/platform/status")
def platform_status():
    youtube_api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    youtube_channel_id = os.getenv("YOUTUBE_CHANNEL_ID", "").strip()
    youtube_refresh = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()

    return {
        "instagram": {
            "connected": bool(os.getenv("IG_ACCESS_TOKEN", "").strip() and os.getenv("IG_USER_ID", "").strip()),
            "mode": "graph_api",
        },
        "youtube": {
            "connected": bool(youtube_api_key and youtube_channel_id),
            "oauth_upload_connected": bool(youtube_refresh),
            "public_stats_connected": bool(youtube_api_key and youtube_channel_id),
            "mode": "public_stats" if youtube_api_key and youtube_channel_id else "not_connected",
        },
        "facebook": {
            "connected": bool(os.getenv("FB_PAGE_ID", "").strip() and (os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())),
            "mode": "graph_api" if os.getenv("FB_PAGE_ID", "").strip() and (os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()) else "not_connected",
            "page_id_exists": bool(os.getenv("FB_PAGE_ID", "").strip()),
            "page_token_exists": bool((os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())),
        },
    }
    
# =============================================================================
# FACEBOOK PAGE API PATCH V1
# Separate Facebook Page connection from Instagram
# =============================================================================

META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v19.0").strip()


def meta_graph_get(path: str, token: str, params: dict | None = None):
    params = dict(params or {})
    params["access_token"] = token

    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{path.lstrip('/')}"
    r = requests.get(url, params=params, timeout=30)

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    if r.status_code >= 400 or "error" in data:
        return {
            "status": "error",
            "http_status": r.status_code,
            "response": data,
        }

    return {
        "status": "ok",
        "response": data,
    }


def get_fb_page_env():
    return {
        "page_id": os.getenv("FB_PAGE_ID", "").strip(),
        "page_token": (os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()),
        "user_token": (
            os.getenv("META_USER_ACCESS_TOKEN", "").strip()
            or os.getenv("IG_ACCESS_TOKEN", "").strip()
        ),
    }


@app.get("/facebook/status")
def facebook_status():
    env = get_fb_page_env()
    page_id = env["page_id"]
    page_token = env["page_token"]

    if not page_id or not page_token:
        return {
            "connected": False,
            "mode": "not_connected",
            "message": "FB_PAGE_ID або FB_PAGE_ACCESS_TOKEN не встановлені у .env",
            "fb_page_id_exists": bool(page_id),
            "fb_page_access_token_exists": bool(page_token),
        }

    data = meta_graph_get(
        f"/{page_id}",
        page_token,
        {
            "fields": "id,name,username,link,fan_count,followers_count"
        }
    )

    if data.get("status") != "ok":
        return {
            "connected": False,
            "mode": "graph_api",
            "message": "Facebook Page token не пройшов перевірку",
            "error": data,
        }

    return {
        "connected": True,
        "mode": "graph_api",
        "page": data["response"],
    }


@app.get("/facebook/pages")
def facebook_pages():
    """
    Показує сторінки, доступні user token.
    Використай це, щоб взяти правильний FB_PAGE_ID і FB_PAGE_ACCESS_TOKEN.
    """
    env = get_fb_page_env()
    user_token = env["user_token"]

    if not user_token:
        return {
            "status": "error",
            "message": "Немає META_USER_ACCESS_TOKEN або IG_ACCESS_TOKEN у .env",
        }

    return meta_graph_get(
        "/me/accounts",
        user_token,
        {
            "fields": "id,name,access_token,tasks,instagram_business_account"
        }
    )


@app.get("/facebook/page/posts")
def facebook_page_posts(limit: int = 10):
    env = get_fb_page_env()
    page_id = env["page_id"]
    page_token = env["page_token"]

    if not page_id or not page_token:
        return {
            "status": "error",
            "message": "FB_PAGE_ID або FB_PAGE_ACCESS_TOKEN не встановлені у .env",
        }

    return meta_graph_get(
        f"/{page_id}/posts",
        page_token,
        {
            "limit": limit,
            "fields": "id,message,created_time,permalink_url,shares,comments.summary(true),reactions.summary(true)"
        }
    )


@app.post("/facebook/page/post_text")
def facebook_page_post_text(message: str):
    """
    Реальна публікація текстового поста на Facebook Page.
    Потребує Page token з pages_manage_posts.
    """
    env = get_fb_page_env()
    page_id = env["page_id"]
    page_token = env["page_token"]

    if not page_id or not page_token:
        return {
            "status": "error",
            "message": "FB_PAGE_ID або FB_PAGE_ACCESS_TOKEN не встановлені у .env",
        }

    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{page_id}/feed"
    r = requests.post(
        url,
        data={
            "message": message,
            "access_token": page_token,
        },
        timeout=30,
    )

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    if r.status_code >= 400 or "error" in data:
        return {
            "status": "error",
            "http_status": r.status_code,
            "response": data,
        }

    return {
        "status": "ok",
        "platform": "facebook",
        "response": data,
    }

# =============================================================================
# END FACEBOOK PAGE API PATCH V1
# =============================================================================



# =============================================================================
# A/B TESTING ENDPOINTS
# =============================================================================

def get_post_metrics(post_id: int):
    """Отримати актуальні метрики поста з БД"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    post = con.execute("SELECT * FROM posts WHERE id=?", (post_id,)).fetchone()
    con.close()
    
    if not post:
        return None
    
    views = post["views"] or 0
    likes = post["likes"] or 0
    comments = post["comments"] or 0
    score = post["score"] or 0
    engagement_rate = round(((likes + comments) / views) * 100, 2) if views > 0 else 0
    
    return {
        "views": views,
        "likes": likes,
        "comments": comments,
        "score": score,
        "engagement_rate": engagement_rate
    }


@app.post("/ab_test/create")
def create_ab_test(
    original_content_id: int,
    original_platform_version_id: int,
    changes_made: str = "",
    platform: str = "Instagram"
):
    """Створює A/B тест на основі існуючого контенту"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    
    # Отримуємо оригінальний контент
    original_content = cur.execute(
        "SELECT * FROM content_items WHERE id=?",
        (original_content_id,)
    ).fetchone()
    
    if not original_content:
        con.close()
        return {"status": "error", "error": "Original content not found"}
    
    # Отримуємо platform_version
    original_pv = cur.execute(
        "SELECT * FROM platform_versions WHERE id=?",
        (original_platform_version_id,)
    ).fetchone()
    
    if not original_pv:
        con.close()
        return {"status": "error", "error": "Platform version not found"}
    
    # Отримуємо пост, пов'язаний з цією версією
    original_post = con.execute(
        "SELECT * FROM posts WHERE url LIKE ? ORDER BY id DESC LIMIT 1",
        (f"%{original_pv['external_url']}%",)
    ).fetchone()
    
    # Отримуємо метрики оригіналу
    original_metrics = get_post_metrics(original_post["id"]) if original_post else {"views": 0, "likes": 0, "comments": 0, "score": 0, "engagement_rate": 0}
    
    # Створюємо новий контент для варіанту B
    cur.execute("""
        INSERT INTO content_items (
            created_at, title, base_caption, video_path, image_path,
            source_platform, source_url, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        f"[TEST B] {original_content['title']}",
        original_content['base_caption'],
        original_content['video_path'],
        original_content['image_path'],
        original_content['source_platform'],
        original_content['source_url'],
        "draft"
    ))
    test_content_id = cur.lastrowid
    
    # Копіюємо platform_version для варіанту B з позначкою
    cur.execute("""
        INSERT INTO platform_versions (
            created_at, content_id, platform, caption, hashtags,
            location, privacy_status, scheduled_at, publish_status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        test_content_id,
        platform,
        f"[TEST B]\nChanges: {changes_made}\n\n{original_pv['caption']}",
        original_pv['hashtags'],
        original_pv['location'],
        original_pv['privacy_status'],
        None,
        "draft"
    ))
    test_pv_id = cur.lastrowid
    
    # Створюємо запис A/B тесту
    cur.execute("""
        INSERT INTO ab_test_pairs (
            created_at, original_content_id, original_platform_version_id,
            original_post_id, test_content_id, test_platform_version_id,
            changes_made, platform,
            original_views, original_likes, original_comments,
            original_score, original_engagement_rate,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        original_content_id,
        original_platform_version_id,
        original_post["id"] if original_post else None,
        test_content_id,
        test_pv_id,
        changes_made,
        platform,
        original_metrics["views"],
        original_metrics["likes"],
        original_metrics["comments"],
        original_metrics["score"],
        original_metrics["engagement_rate"],
        "active"
    ))
    
    test_id = cur.lastrowid
    con.commit()
    con.close()
    
    return {
        "status": "ok",
        "test_id": test_id,
        "test_content_id": test_content_id,
        "test_platform_version_id": test_pv_id,
        "message": "A/B test created. Now publish the new version!"
    }


@app.post("/ab_test/complete")
def complete_ab_test(test_id: int, test_post_id: int = None):
    """Завершує A/B тест, порівнює метрики та генерує AI висновок"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    
    test = cur.execute("SELECT * FROM ab_test_pairs WHERE id=?", (test_id,)).fetchone()
    
    if not test:
        con.close()
        return {"status": "error", "error": "Test not found"}
    
    # Отримуємо метрики тестової версії
    if test_post_id:
        test_metrics = get_post_metrics(test_post_id)
        # Оновлюємо test_post_id в таблиці
        cur.execute("UPDATE ab_test_pairs SET test_post_id=? WHERE id=?", (test_post_id, test_id))
    else:
        test_metrics = {"views": 0, "likes": 0, "comments": 0, "score": 0, "engagement_rate": 0}
    
    # Оновлюємо метрики в таблиці
    cur.execute("""
        UPDATE ab_test_pairs
        SET test_views=?, test_likes=?, test_comments=?,
            test_score=?, test_engagement_rate=?, posted_at=?, status='analyzing'
        WHERE id=?
    """, (
        test_metrics["views"],
        test_metrics["likes"],
        test_metrics["comments"],
        test_metrics["score"],
        test_metrics["engagement_rate"],
        datetime.now().isoformat(timespec="seconds"),
        test_id
    ))
    
    # Розраховуємо покращення
    original_score = test["original_score"] or 1
    test_score = test_metrics["score"] or 0
    improvement = round(((test_score - original_score) / original_score) * 100, 2) if original_score > 0 else 0
    
    winner = "B" if test_score > original_score else "A" if original_score > test_score else "draw"
    
    # Генеруємо AI висновок
    insights_prompt = f"""
Проаналізуй результати A/B тесту для експерта-регресолога.

Оригінальний варіант (A):
- Score: {test["original_score"]}
- Перегляди: {test["original_views"]}
- Лайки: {test["original_likes"]}
- Коментарі: {test["original_comments"]}
- Engagement rate: {test["original_engagement_rate"]}%

Нова версія (B):
- Score: {test_metrics["score"]}
- Перегляди: {test_metrics["views"]}
- Лайки: {test_metrics["likes"]}
- Коментарі: {test_metrics["comments"]}
- Engagement rate: {test_metrics["engagement_rate"]}%

Що було змінено у версії B:
{test["changes_made"]}

Платформа: {test["platform"]}

Дай відповідь українською у форматі JSON:
{{
    "verdict": "A/B/draw",
    "improvement_percent": число,
    "why_it_worked": "пояснення, чому спрацювали/не спрацювали зміни",
    "key_insights": ["інсайт 1", "інсайт 2", "інсайт 3"],
    "recommendations": "що робити далі з цим форматом",
    "next_test_suggestion": "що варто протестувати наступного разу"
}}
"""
    
    insights_result = run_llm(insights_prompt)
    
    # Парсимо JSON з відповіді AI
    import json
    import re
    try:
        json_match = re.search(r'\{.*\}', insights_result, re.DOTALL)
        if json_match:
            insights_data = json.loads(json_match.group())
        else:
            insights_data = {"verdict": winner, "improvement_percent": improvement, "why_it_worked": insights_result[:500]}
    except:
        insights_data = {"verdict": winner, "improvement_percent": improvement, "why_it_worked": insights_result[:500]}
    
    # Фінальне оновлення
    cur.execute("""
        UPDATE ab_test_pairs
        SET winner=?, improvement_percent=?, insights=?, recommendations=?,
            status='completed', analyzed_at=?, updated_at=?
        WHERE id=?
    """, (
        insights_data.get("verdict", winner),
        insights_data.get("improvement_percent", improvement),
        insights_data.get("why_it_worked", ""),
        insights_data.get("recommendations", ""),
        datetime.now().isoformat(timespec="seconds"),
        datetime.now().isoformat(timespec="seconds"),
        test_id
    ))
    
    con.commit()
    con.close()
    
    return {
        "status": "ok",
        "test_id": test_id,
        "winner": insights_data.get("verdict", winner),
        "improvement_percent": insights_data.get("improvement_percent", improvement),
        "insights": insights_data.get("why_it_worked", ""),
        "recommendations": insights_data.get("recommendations", ""),
        "next_suggestion": insights_data.get("next_test_suggestion", "")
    }


@app.get("/ab_test/list")
def list_ab_tests(status: str = None, platform: str = None):
    """Отримати список A/B тестів"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    
    query = "SELECT * FROM ab_test_pairs"
    params = []
    conditions = []
    
    if status:
        conditions.append("status=?")
        params.append(status)
    if platform:
        conditions.append("platform=?")
        params.append(platform)
    
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    
    query += " ORDER BY created_at DESC LIMIT 100"
    
    tests = con.execute(query, params).fetchall()
    con.close()
    
    return {"tests": [dict(t) for t in tests]}


@app.get("/ab_test/{test_id}")
def get_ab_test(test_id: int):
    """Отримати деталі конкретного A/B тесту"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    test = con.execute("SELECT * FROM ab_test_pairs WHERE id=?", (test_id,)).fetchone()
    
    if not test:
        con.close()
        return {"status": "error", "error": "Test not found"}
    
    # Отримуємо додаткову інформацію про контент
    original_content = con.execute(
        "SELECT title, base_caption FROM content_items WHERE id=?",
        (test["original_content_id"],)
    ).fetchone()
    
    test_content = con.execute(
        "SELECT title, base_caption FROM content_items WHERE id=?",
        (test["test_content_id"],)
    ).fetchone() if test["test_content_id"] else None
    
    con.close()
    
    return {
        "status": "ok",
        "test": dict(test),
        "original_content": dict(original_content) if original_content else None,
        "test_content": dict(test_content) if test_content else None
    }


@app.post("/ab_test/compare_metrics")
def compare_ab_test_metrics(test_id: int):
    """Примусово порівняти метрики для тесту (оновлює з БД)"""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    
    test = cur.execute("SELECT * FROM ab_test_pairs WHERE id=?", (test_id,)).fetchone()
    
    if not test:
        con.close()
        return {"status": "error", "error": "Test not found"}
    
    # Оновлюємо метрики оригіналу
    if test["original_post_id"]:
        orig_metrics = get_post_metrics(test["original_post_id"])
        if orig_metrics:
            cur.execute("""
                UPDATE ab_test_pairs
                SET original_views=?, original_likes=?, original_comments=?,
                    original_score=?, original_engagement_rate=?
                WHERE id=?
            """, (
                orig_metrics["views"], orig_metrics["likes"], orig_metrics["comments"],
                orig_metrics["score"], orig_metrics["engagement_rate"], test_id
            ))
    
    # Оновлюємо метрики тесту
    if test["test_post_id"]:
        test_metrics = get_post_metrics(test["test_post_id"])
        if test_metrics:
            cur.execute("""
                UPDATE ab_test_pairs
                SET test_views=?, test_likes=?, test_comments=?,
                    test_score=?, test_engagement_rate=?
                WHERE id=?
            """, (
                test_metrics["views"], test_metrics["likes"], test_metrics["comments"],
                test_metrics["score"], test_metrics["engagement_rate"], test_id
            ))
    
    con.commit()
    con.close()
    
    return {"status": "ok", "message": "Metrics updated"}

# =============================================================================
# END A/B TESTING ENDPOINTS
# =============================================================================
# =============================================================================
# END PLATFORM STATUS PATCH V2
# =============================================================================



# =============================================================================
# AI ANALYSIS CACHE PATCH V1
# Stores AI analysis so the same post is not analyzed repeatedly
# =============================================================================

def init_ai_analysis_cache_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ai_analysis_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        updated_at TEXT,
        platform TEXT DEFAULT '',
        external_id TEXT DEFAULT '',
        url TEXT DEFAULT '',
        text_hash TEXT NOT NULL,
        input_text TEXT DEFAULT '',
        analysis TEXT DEFAULT '',
        UNIQUE(platform, external_id, text_hash)
    )
    """)
    con.commit()
    con.close()


init_ai_analysis_cache_db()


@app.post("/analyze_cached")
async def analyze_cached(request: Request):
    payload = await request.json()

    platform = str(payload.get("platform") or "").strip()
    external_id = str(payload.get("external_id") or payload.get("post_id") or "").strip()
    url = str(payload.get("url") or "").strip()

    force_refresh = False
    text = (
        payload.get("text")
        or payload.get("content")
        or payload.get("caption")
        or payload.get("title")
        or ""
    )
    text = str(text).strip()

    if not text:
        return {
            "status": "error",
            "error": "empty_text",
            "message": "Немає тексту для AI аналізу"
        }

    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    cached = cur.execute("""
        SELECT analysis
        FROM ai_analysis_cache
        WHERE platform=?
          AND external_id=?
          AND text_hash=?
        LIMIT 1
    """, (platform, external_id, text_hash)).fetchone()

    if cached and cached["analysis"]:
        con.close()
        return {
            "status": "ok",
            "cached": True,
            "result": cached["analysis"],
            "analysis": cached["analysis"]
        }

    
    try:
        force_refresh_raw = ""
        if "data" in locals() and isinstance(data, dict):
            force_refresh_raw = str(data.get("force_refresh", ""))
        elif "form" in locals():
            force_refresh_raw = str(form.get("force_refresh", ""))
        force_refresh = force_refresh_raw.lower() in {"1", "true", "yes", "y", "force"}
    except Exception:
        force_refresh = False

    versioned_text = f"[PROMPT_VERSION={AI_ANALYSIS_PROMPT_VERSION}]\n{text}"
    prompt = build_content_analysis_prompt(text=versioned_text, video_path="", transcript="")
    analysis = run_llm(prompt)  # cache disabled

    if not analysis or not analysis.strip():
        con.close()
        return {
            "status": "error",
            "error": "empty_ai_response",
            "message": "AI не повернув відповідь"
        }

    now = datetime.now().isoformat(timespec="seconds")

    cur.execute("""
        INSERT OR REPLACE INTO ai_analysis_cache (
            created_at,
            updated_at,
            platform,
            external_id,
            url,
            text_hash,
            input_text,
            analysis
        )
        VALUES (
            COALESCE(
                (SELECT created_at FROM ai_analysis_cache WHERE platform=? AND external_id=? AND text_hash=?),
                ?
            ),
            ?, ?, ?, ?, ?, ?, ?
        )
    """, (
        platform, external_id, text_hash,
        now,
        now,
        platform,
        external_id,
        url,
        text_hash,
        text,
        analysis
    ))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "cached": False,
        "result": analysis,
        "prompt_version": AI_ANALYSIS_PROMPT_VERSION,
        "analysis": analysis
    }



# =============================================================================
# CONTENT QUALITY SCORE PATCH V1
# Hook / retention / caption scoring by measurable criteria
# =============================================================================

def _norm_pct(x):
    try:
        return max(0, min(100, int(round(float(x)))))
    except Exception:
        return 0


def _content_quality_rule_score(text: str, platform: str = "", metrics: dict | None = None):
    metrics = metrics or {}
    raw = (text or "").strip()
    low = raw.lower()
    words = [w for w in re.split(r"\s+", raw) if w.strip()]
    first_12 = " ".join(words[:12]).lower()

    pain_markers = [
        "бол", "страх", "проблем", "чому", "не мож", "важко", "втом", "застряг",
        "схуд", "результат", "криза", "тривог", "гроші", "стосунк", "дитин",
        "безплід", "винош", "здоров", "карм", "регрес"
    ]
    curiosity_markers = [
        "уяви", "секрет", "поки", "ніколи", "правда", "ось", "це", "тому",
        "помилка", "причина", "знак", "неочевид", "після цього"
    ]
    cta_markers = [
        "напиши", "коментар", "збереж", "підпиш", "direct", "дірект",
        "запис", "консультац", "поділись"
    ]

    has_question = "?" in raw or first_12.startswith(("чому", "як", "що", "коли"))
    has_number = bool(re.search(r"\d", raw))
    has_pain = any(x in low for x in pain_markers)
    has_curiosity = any(x in low for x in curiosity_markers)
    has_cta = any(x in low for x in cta_markers)

    first_sentence = re.split(r"[.!?\n]", raw)[0].strip()
    first_len = len(first_sentence.split())

    hook_score = 35
    if first_len and first_len <= 10:
        hook_score += 18
    elif first_len <= 16:
        hook_score += 10
    else:
        hook_score -= 8
    if has_question: hook_score += 12
    if has_number: hook_score += 8
    if has_pain: hook_score += 15
    if has_curiosity: hook_score += 12

    caption_score = 35
    if 40 <= len(words) <= 180: caption_score += 15
    if has_cta: caption_score += 18
    if has_pain: caption_score += 12
    if has_curiosity: caption_score += 10
    if has_number: caption_score += 8

    retention_risk = 65
    if first_len > 16: retention_risk += 15
    if not has_pain: retention_risk += 10
    if not has_curiosity: retention_risk += 8
    if has_question or has_number: retention_risk -= 10
    if has_cta: retention_risk -= 5

    views = int(metrics.get("views") or 0)
    likes = int(metrics.get("likes") or 0)
    comments = int(metrics.get("comments") or 0)
    saves = int(metrics.get("saves") or 0)
    shares = int(metrics.get("shares") or 0)

    er = 0.0
    if views > 0:
        er = round(((likes + comments * 2 + saves * 3 + shares * 3) / views) * 100, 3)

    overall = (
        _norm_pct(hook_score) * 0.38 +
        (100 - _norm_pct(retention_risk)) * 0.22 +
        _norm_pct(caption_score) * 0.25 +
        min(100, er * 8) * 0.15
    )

    verdict = "strong" if overall >= 75 else "medium" if overall >= 55 else "weak"

    return {
        "overall_score": _norm_pct(overall),
        "hook_score": _norm_pct(hook_score),
        "caption_score": _norm_pct(caption_score),
        "retention_risk": _norm_pct(retention_risk),
        "engagement_rate_pct": er,
        "verdict": verdict,
        "features": {
            "words": len(words),
            "first_sentence_words": first_len,
            "has_question": has_question,
            "has_number": has_number,
            "has_pain_trigger": has_pain,
            "has_curiosity_gap": has_curiosity,
            "has_cta": has_cta,
            "first_12_words": first_12,
        }
    }


def _build_content_score_prompt(platform: str, title: str, text: str, url: str, metrics: dict, rule: dict):
    platform_rules = platform_prompt_rules(platform)

    return f"""
Ти — Platform-Aware Content Quality Analyst для Instagram Reels / YouTube Shorts / Facebook Reels у ніші регресології, кармології, психології, трансформаційних практик.

ВАЖЛИВО:
Не давай типові AI-поради. Оцінюй по конкретних критеріях:
- перші 2–3 секунди / перша фраза
- retention 0–10 секунд
- caption/title
- біль аудиторії
- curiosity gap
- CTA
- конкретність
- чи схоже це на контент, який може залітати саме на цій платформі

АНТИ-ВИГАДУВАННЯ:
- Не стверджуй, що на екрані є або немає текст/субтитри, якщо OCR не передано.
- Не стверджуй про обличчя, емоції, лого, кадр або монтаж семантично, якщо є тільки frame metrics.
- Якщо є FRAME_ANALYSIS_JSON, використовуй лише його числові поля: first_frame_strength, visual_retention_risk, avg_motion, avg_contrast.
- Якщо немає platform metrics, чесно напиши, що engagement signal обмежений.

Платформа: {platform}
URL: {url}

PLATFORM_STRATEGY_JSON:
{platform_rules}

TITLE:
{title}

TEXT / CAPTION / TRANSCRIPT:
{text}

METRICS:
{json.dumps(metrics, ensure_ascii=False)}

RULE_BASED_SCORE:
{json.dumps(rule, ensure_ascii=False)}

Дай відповідь українською строго у форматі:

## 1. VERDICT
Сильний / середній / слабкий. Одним реченням чому.

## 2. SCOREBOARD
- Overall:
- Hook 0–3 sec:
- Retention risk 0–10 sec:
- Caption/title:
- Engagement signal:

## 3. ЩО САМЕ ПРАЦЮЄ
Тільки конкретні пункти.

## 4. ДЕ САМЕ ВПАДЕ УВАГА
Напиши, де ризик відвалу: перша фраза, довгий вступ, відсутність болю, відсутність інтриги тощо.

## 5. ЧОМУ ЦЕ МОЖЕ / НЕ МОЖЕ ЗАЛЕТІТИ
Не загально. Привʼяжи до конкретних слів/структури.

## 6. ЯК ПЕРЕПИСАТИ ПЕРШІ 3 СЕКУНДИ
Дай 7 варіантів хуку до 10 слів.

## 7. RETENTION SCRIPT 0–10 SEC
[0–2 сек]
[2–5 сек]
[5–10 сек]

## 8. CAPTION/TITLE FIX
Дай 3 сильніші варіанти.

## 9. FINAL ACTION LIST
5 конкретних правок перед публікацією.
"""


@app.post("/ai/content-score")
async def ai_content_score(request: Request):
    payload = await request.json()

    platform = str(payload.get("platform") or "").strip()
    external_id = str(payload.get("external_id") or payload.get("post_id") or "").strip()
    title = str(payload.get("title") or "").strip()
    text = str(payload.get("text") or payload.get("content") or "").strip()
    url = str(payload.get("url") or "").strip()
    metrics = payload.get("metrics") or {}

    merged_text = "\n\n".join([x for x in [title, text] if x.strip()]).strip()
    if not merged_text:
        return {"status": "error", "error": "empty_text"}

    rule = _content_quality_rule_score(merged_text, platform=platform, metrics=metrics)
    prompt = _build_content_score_prompt(platform, title, text, url, metrics, rule)
    ai_text = run_llm(prompt)

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_quality_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        platform TEXT DEFAULT '',
        external_id TEXT DEFAULT '',
        url TEXT DEFAULT '',
        input_hash TEXT DEFAULT '',
        overall_score REAL DEFAULT 0,
        hook_score REAL DEFAULT 0,
        caption_score REAL DEFAULT 0,
        retention_risk REAL DEFAULT 0,
        engagement_rate_pct REAL DEFAULT 0,
        verdict TEXT DEFAULT '',
        features_json TEXT DEFAULT '',
        analysis TEXT DEFAULT ''
    )
    """)
    cur.execute("""
        INSERT INTO content_quality_scores (
            created_at, platform, external_id, url, input_hash,
            overall_score, hook_score, caption_score, retention_risk,
            engagement_rate_pct, verdict, features_json, analysis
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        platform,
        external_id,
        url,
        hashlib.sha256(merged_text.encode("utf-8")).hexdigest(),
        rule["overall_score"],
        rule["hook_score"],
        rule["caption_score"],
        rule["retention_risk"],
        rule["engagement_rate_pct"],
        rule["verdict"],
        json.dumps(rule["features"], ensure_ascii=False),
        ai_text,
    ))
    score_id = cur.lastrowid
    con.commit()
    con.close()

    return {
        "status": "ok",
        "score_id": score_id,
        "scores": rule,
        "analysis": ai_text,
        "result": ai_text,
    }




@app.get("/ai/content-score/latest")
def ai_content_score_latest(platform: str = "", external_id: str = "", url: str = ""):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)

    platform = (platform or "").strip()
    external_id = (external_id or "").strip()
    url = (url or "").strip()

    row = None

    if external_id:
        row = cur.execute("""
            SELECT *
            FROM content_quality_scores
            WHERE platform=?
              AND external_id=?
            ORDER BY id DESC
            LIMIT 1
        """, (platform, external_id)).fetchone()

    if not row and url:
        row = cur.execute("""
            SELECT *
            FROM content_quality_scores
            WHERE platform=?
              AND url=?
            ORDER BY id DESC
            LIMIT 1
        """, (platform, url)).fetchone()

    con.close()

    if not row:
        return {"status": "empty"}

    d = dict(row)
    return {
        "status": "ok",
        "item": d,
        "scores": {
            "overall_score": d.get("overall_score"),
            "hook_score": d.get("hook_score"),
            "caption_score": d.get("caption_score"),
            "retention_risk": d.get("retention_risk"),
            "engagement_rate_pct": d.get("engagement_rate_pct"),
            "verdict": d.get("verdict"),
        },
        "analysis": d.get("analysis") or "",
        "transcript": d.get("transcript") or "",
        "frame_analysis": json.loads(d.get("frame_analysis_json") or "{}"),
    }


@app.get("/ai/content-score/history")
def ai_content_score_history(limit: int = 100):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_quality_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        platform TEXT DEFAULT '',
        external_id TEXT DEFAULT '',
        url TEXT DEFAULT '',
        input_hash TEXT DEFAULT '',
        overall_score REAL DEFAULT 0,
        hook_score REAL DEFAULT 0,
        caption_score REAL DEFAULT 0,
        retention_risk REAL DEFAULT 0,
        engagement_rate_pct REAL DEFAULT 0,
        verdict TEXT DEFAULT '',
        features_json TEXT DEFAULT '',
        analysis TEXT DEFAULT ''
    )
    """)
    rows = cur.execute("""
        SELECT *
        FROM content_quality_scores
        ORDER BY id DESC
        LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    return {"items": [dict(r) for r in rows]}





# =============================================================================
# VIDEO FRAME ANALYSIS PATCH V1
# deterministic visual features: frames, brightness, motion, scene-change proxy
# =============================================================================

def extract_video_frames(video_path: str, max_seconds: int = 10, fps: float = 1.0, max_frames: int = 10):
    """
    Extract low-rate frames for visual hook/retention analysis.
    Uses ffmpeg only. No heavy CV deps.
    """
    out_dir = Path(tempfile.mkdtemp(prefix="content_frames_"))
    pattern = str(out_dir / "frame_%03d.jpg")

    cmd = [
        os.getenv("FFMPEG_BIN", "ffmpeg"),
        "-y",
        "-i", video_path,
        "-t", str(max_seconds),
        "-vf", f"fps={fps},scale=360:-1",
        "-q:v", "4",
        pattern,
    ]

    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    frames = sorted(out_dir.glob("frame_*.jpg"))[:max_frames]
    return [str(x) for x in frames], str(out_dir)


def _image_gray_stats(path: str):
    """
    Lightweight image analysis via Pillow if available.
    Returns brightness/contrast and tiny grayscale vector for frame diff.
    """
    try:
        from PIL import Image, ImageStat
    except Exception:
        return {
            "available": False,
            "error": "Pillow not installed. Run: pip install pillow",
            "brightness": 0,
            "contrast": 0,
            "vector": [],
        }

    img = Image.open(path).convert("L").resize((32, 32))
    stat = ImageStat.Stat(img)

    px = list(img.getdata())
    brightness = round(stat.mean[0], 2)
    contrast = round(stat.stddev[0], 2)

    return {
        "available": True,
        "brightness": brightness,
        "contrast": contrast,
        "vector": px,
    }


def analyze_video_frames(video_path: str):
    """
    Gives visual diagnostics without pretending semantic vision:
    - brightness/contrast
    - motion proxy between frames
    - first-frame strength proxy
    - visual retention risk
    """
    frames_dir = ""
    try:
        frames, frames_dir = extract_video_frames(video_path, max_seconds=10, fps=1.0, max_frames=10)

        if not frames:
            return {
                "status": "error",
                "error": "no_frames_extracted",
                "frames": [],
            }

        frame_rows = []
        prev_vec = None
        diffs = []

        for idx, fp in enumerate(frames):
            st = _image_gray_stats(fp)

            diff = 0
            if st.get("available") and prev_vec:
                vec = st.get("vector") or []
                if vec and len(vec) == len(prev_vec):
                    diff = round(sum(abs(a - b) for a, b in zip(vec, prev_vec)) / len(vec), 2)
                    diffs.append(diff)

            if st.get("available"):
                prev_vec = st.get("vector") or prev_vec

            frame_rows.append({
                "sec": idx,
                "file": Path(fp).name,
                "brightness": st.get("brightness", 0),
                "contrast": st.get("contrast", 0),
                "motion_diff_from_prev": diff,
                "analysis_available": bool(st.get("available")),
                "error": st.get("error", ""),
            })

        avg_brightness = round(sum(x["brightness"] for x in frame_rows) / max(1, len(frame_rows)), 2)
        avg_contrast = round(sum(x["contrast"] for x in frame_rows) / max(1, len(frame_rows)), 2)
        avg_motion = round(sum(diffs) / max(1, len(diffs)), 2) if diffs else 0
        max_motion = max(diffs) if diffs else 0

        first = frame_rows[0]
        first_frame_strength = 50
        if first["brightness"] < 35 or first["brightness"] > 230:
            first_frame_strength -= 15
        if first["contrast"] >= 45:
            first_frame_strength += 20
        elif first["contrast"] < 25:
            first_frame_strength -= 10
        if avg_motion >= 18:
            first_frame_strength += 15
        elif avg_motion < 7:
            first_frame_strength -= 10

        visual_retention_risk = 50
        if avg_motion < 7:
            visual_retention_risk += 20
        if avg_contrast < 25:
            visual_retention_risk += 15
        if max_motion < 12:
            visual_retention_risk += 10
        if avg_motion > 22:
            visual_retention_risk -= 10

        first_frame_strength = max(0, min(100, int(first_frame_strength)))
        visual_retention_risk = max(0, min(100, int(visual_retention_risk)))

        verdict = (
            "strong_visual_hook" if first_frame_strength >= 70 and visual_retention_risk <= 45
            else "medium_visual_hook" if first_frame_strength >= 50
            else "weak_visual_hook"
        )

        return {
            "status": "ok",
            "frames_count": len(frame_rows),
            "avg_brightness": avg_brightness,
            "avg_contrast": avg_contrast,
            "avg_motion": avg_motion,
            "max_motion": max_motion,
            "first_frame_strength": first_frame_strength,
            "visual_retention_risk": visual_retention_risk,
            "verdict": verdict,
            "frames": frame_rows,
            "note": "Це deterministic frame analysis: яскравість, контраст, рух/зміна кадру. Це ще не semantic vision/OCR.",
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
        }

    finally:
        if frames_dir:
            try:
                shutil.rmtree(frames_dir)
            except Exception:
                pass


def build_visual_frame_prompt_block(frame_analysis: dict) -> str:
    if not frame_analysis:
        return "FRAME_ANALYSIS: not available"

    return "FRAME_ANALYSIS_JSON:\\n" + json.dumps(frame_analysis, ensure_ascii=False, indent=2)



# =============================================================================
# PLATFORM-AWARE LEARNING SCORE PATCH V1
# blends transcript score + visual score + platform-specific strategy
# =============================================================================



# =============================================================================
# CONTENT THEME + AI CLASSIFIER PATCH V2
# =============================================================================

def build_content_theme_strategy(theme: str) -> dict:
    t = (theme or "").strip().lower()

    if t in ("expert", "expertise", "експертний"):
        return {
            "theme": "expert",
            "label": "Експертний контент",
            "primary_goal": "довіра, авторитет, запис/конверсія",
            "score_focus": ["експертність", "доказовість", "структура", "довіра", "CTA на консультацію"],
        }

    if t in ("entertainment", "fun", "розважальний"):
        return {
            "theme": "entertainment",
            "label": "Розважальний контент",
            "primary_goal": "охоплення, реакції, коментарі, репости",
            "score_focus": ["емоція", "темп", "простота", "relatable", "коментарність"],
        }

    return {
        "theme": "informational",
        "label": "Інформаційний контент",
        "primary_goal": "користь, збереження, зрозуміле пояснення",
        "score_focus": ["користь", "ясність", "структура", "збереження", "простий висновок"],
    }


def ensure_content_theme_cache(cur):
    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_theme_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        input_hash TEXT UNIQUE,
        platform TEXT DEFAULT '',
        theme TEXT DEFAULT 'informational',
        confidence REAL DEFAULT 0,
        reason TEXT DEFAULT ''
    )
    """)


def rule_detect_content_theme(text: str) -> dict:
    txt = (text or "").lower()

    expert = sum(2 for k in ["сеанс", "регрес", "клієнт", "зціл", "травма", "карм", "я вирішу", "практик", "спеціаліст"] if k in txt)
    informational = sum(2 for k in ["як", "чому", "що робити", "причини", "ознаки", "пояснюю", "крок", "спосіб"] if k in txt)
    entertainment = sum(2 for k in ["уявляєш", "уявляєте", "думки в голос", "чоловік", "історія", "вау", "реально", "жиза"] if k in txt)

    scores = {"expert": expert, "informational": informational, "entertainment": entertainment}
    theme = max(scores, key=scores.get)
    if scores[theme] <= 0:
        theme = "informational"

    return {"theme": theme, "confidence": 0.45, "reason": "rule_fallback", "scores": scores}




# =============================================================================
# LOCAL THEME CLASSIFIER VIA LLAMA.CPP PATCH V1
# =============================================================================

def detect_theme_local_llama(platform: str, text: str) -> dict | None:
    cli = os.getenv("LOCAL_LLM_CLI", "").strip()
    model = os.getenv("LOCAL_LLM_MODEL", "").strip()

    if not cli or not model:
        return None

    if not Path(cli).exists() or not Path(model).exists():
        print(f"[THEME][LOCAL] missing cli/model cli={cli} model={model}")
        return None

    raw = (text or "").strip()
    if not raw:
        return None

    prompt = f"""
You classify short-form social media content.

Return ONLY valid JSON:
{{"theme":"expert|informational|entertainment","confidence":0.0,"reason":"short reason"}}

Definitions:
- expert: builds authority/trust, sells expertise, session, consultation, client case, diagnosis, result.
- informational: teaches, explains, gives steps, reasons, signs, practical value.
- entertainment: story, emotion, relatable situation, reaction, light viral context.

Classify by intent, not by one keyword.

Platform: {platform}

Text:
{raw[:1800]}
"""

    try:
        cmd = [
            cli,
            "-m", model,
            "-p", prompt,
            "-n", os.getenv("LOCAL_THEME_MAX_TOKENS", "160"),
            "--temp", os.getenv("LOCAL_THEME_TEMP", "0.1"),
        ]

        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=int(os.getenv("LOCAL_THEME_TIMEOUT", "35")),
        )

        out = (r.stdout or "").strip()
        start = out.find("{")
        end = out.rfind("}") + 1

        if start < 0 or end <= start:
            print("[THEME][LOCAL] no json output:", out[:300])
            return None

        data = json.loads(out[start:end])
        theme = str(data.get("theme") or "").strip().lower()

        if theme not in ("expert", "informational", "entertainment"):
            print("[THEME][LOCAL] bad theme:", theme)
            return None

        confidence = float(data.get("confidence") or 0.6)
        reason = str(data.get("reason") or "local_llama").strip()

        return {
            "theme": theme,
            "confidence": confidence,
            "reason": reason,
            "source": "local_llama",
        }

    except Exception as e:
        print("[THEME][LOCAL] error:", e)
        return None

# =============================================================================
# END LOCAL THEME CLASSIFIER VIA LLAMA.CPP PATCH V1
# =============================================================================


def ai_detect_content_theme(platform: str, text: str) -> dict:
    raw = (text or "").strip()
    if not raw:
        return {"theme": "informational", "confidence": 0, "reason": "empty_text", "cached": False}

    input_hash = hashlib.sha256((platform + "::" + raw[:5000]).encode("utf-8")).hexdigest()

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_theme_cache(cur)

    cached = cur.execute("""
        SELECT * FROM content_theme_cache
        WHERE input_hash=?
        LIMIT 1
    """, (input_hash,)).fetchone()

    if cached:
        con.close()
        return {
            "theme": cached["theme"],
            "confidence": cached["confidence"],
            "reason": cached["reason"],
            "cached": True,
            "source": "cache",
        }

    # 2) Local LLM first: cheap/offline classifier
    local = detect_theme_local_llama(platform, raw)
    min_conf = float(os.getenv("LOCAL_THEME_MIN_CONFIDENCE", "0.62"))

    if local and float(local.get("confidence") or 0) >= min_conf:
        cur.execute("""
            INSERT OR REPLACE INTO content_theme_cache (
                created_at, input_hash, platform, theme, confidence, reason
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            input_hash,
            platform,
            local["theme"],
            local["confidence"],
            f'{local.get("reason","")} | source=local_llama',
        ))

        con.commit()
        con.close()

        print(f"[THEME] {local['theme']} via local_llama conf={local['confidence']}")
        return {
            "theme": local["theme"],
            "confidence": local["confidence"],
            "reason": local.get("reason", "local_llama"),
            "cached": False,
            "source": "local_llama",
        }

    prompt = f"""
Визнач тип контенту для короткого відео.

Типи:
1. expert — експертний: продає довіру, показує експертність, діагностику, кейс, сеанс, консультацію, результат.
2. informational — інформаційний: пояснює, навчає, дає користь, структуру, причини, кроки.
3. entertainment — розважальний: історія, емоція, relatable, реакція, життєва ситуація, легкість, коментарність.

Визначай по наміру контенту, не по одному слову.

Платформа: {platform}

Текст:
{raw[:5000]}

Відповідай строго JSON:
{{"theme":"expert|informational|entertainment","confidence":0.0,"reason":"коротко чому"}}
"""

    try:
        out = run_llm(prompt)
        m = re.search(r"\{[\s\S]*\}", out or "")
        data = json.loads(m.group(0)) if m else {}

        theme = str(data.get("theme") or "").strip().lower()
        if theme not in ("expert", "informational", "entertainment"):
            raise ValueError("bad_theme")

        confidence = float(data.get("confidence") or 0.7)
        reason = str(data.get("reason") or "ai_classified").strip()

    except Exception as e:
        fb = rule_detect_content_theme(raw)
        theme = fb["theme"]
        confidence = fb["confidence"]
        reason = f"fallback_after_ai_error: {e}"

    cur.execute("""
        INSERT OR REPLACE INTO content_theme_cache (
            created_at, input_hash, platform, theme, confidence, reason
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().isoformat(timespec="seconds"),
        input_hash,
        platform,
        theme,
        confidence,
        reason,
    ))

    con.commit()
    con.close()

    print(f"[THEME] {theme} via remote_or_fallback conf={confidence}")
    return {"theme": theme, "confidence": confidence, "reason": reason, "cached": False, "source": "remote_or_fallback"}


@app.post("/ai/content-theme/detect")
async def ai_content_theme_detect(request: Request):
    payload = await request.json()
    platform = str(payload.get("platform") or "")
    title = str(payload.get("title") or "")
    text = str(payload.get("text") or "")
    transcript = str(payload.get("transcript") or "")

    merged = "\n\n".join([x for x in [title, text, transcript] if x.strip()])
    result = ai_detect_content_theme(platform, merged)

    return {"status": "ok", **result}


def platform_and_theme_prompt_rules(platform: str, theme: str) -> str:
    return json.dumps({
        "platform_strategy": build_platform_strategy(platform) if "build_platform_strategy" in globals() else {},
        "content_theme_strategy": build_content_theme_strategy(theme),
    }, ensure_ascii=False, indent=2)

# =============================================================================
# END CONTENT THEME + AI CLASSIFIER PATCH V2
# =============================================================================



def build_platform_strategy(platform: str) -> dict:
    p = (platform or "").strip().lower()

    if "insta" in p or "reel" in p:
        return {
            "platform": "Instagram Reels",
            "primary_algorithm_signals": [
                "0-3 sec stop rate",
                "rewatches",
                "shares",
                "saves",
                "comments",
                "profile taps",
                "completion rate"
            ],
            "content_rules": [
                "Перший кадр має зупиняти скрол.",
                "Перші 1-2 секунди: біль, інтрига або сильна заява.",
                "Caption має стимулювати коментар/збереження.",
                "Сильні сигнали: shares/saves/comments, не тільки likes.",
                "Текст на екрані і субтитри критичні, але не стверджуй про них без OCR."
            ],
            "score_weights": {
                "hook": 0.35,
                "retention": 0.30,
                "caption": 0.18,
                "engagement": 0.17
            }
        }

    if "youtube" in p or "short" in p:
        return {
            "platform": "YouTube Shorts",
            "primary_algorithm_signals": [
                "viewed vs swiped away",
                "average percentage viewed",
                "rewatches",
                "retention curve",
                "likes/comments",
                "subscriber conversion"
            ],
            "content_rules": [
                "Перші 1-2 секунди мають одразу пояснити, чому не свайпати.",
                "Title/caption має бути SEO-зрозумілий.",
                "Для Shorts важливі loopability і утримання до кінця.",
                "CTA краще короткий: підписка/коментар, без довгої продажної промови.",
                "Не оцінюй thumbnails як головний фактор для Shorts."
            ],
            "score_weights": {
                "hook": 0.32,
                "retention": 0.38,
                "caption": 0.15,
                "engagement": 0.15
            }
        }

    if "facebook" in p or "fb" in p:
        return {
            "platform": "Facebook Reels/Page",
            "primary_algorithm_signals": [
                "watch time",
                "comments",
                "shares",
                "meaningful interactions",
                "native engagement",
                "completion rate"
            ],
            "content_rules": [
                "Працює більш контекстна подача, але перший кадр все одно критичний.",
                "Провокативне питання часто краще за абстрактний хук.",
                "Shares/comments важать більше, ніж просто likes.",
                "Текст має бути зрозумілий без звуку."
            ],
            "score_weights": {
                "hook": 0.28,
                "retention": 0.30,
                "caption": 0.20,
                "engagement": 0.22
            }
        }

    return {
        "platform": platform or "Unknown",
        "primary_algorithm_signals": [
            "hook",
            "retention",
            "engagement",
            "caption clarity"
        ],
        "content_rules": [
            "Оцінюй тільки те, що передано: transcript, caption, frame metrics, platform metrics.",
            "Не вигадуй OCR/текст на екрані, якщо OCR не передано."
        ],
        "score_weights": {
            "hook": 0.34,
            "retention": 0.30,
            "caption": 0.18,
            "engagement": 0.18
        }
    }


def blend_text_visual_scores(rule: dict, frame_analysis: dict, platform: str = "") -> dict:
    """
    Final score = text/transcript score + visual frame score.
    This is deterministic calibration layer before LLM explanation.
    """
    rule = dict(rule or {})
    frame_analysis = frame_analysis or {}
    strategy = build_platform_strategy(platform)
    w = strategy.get("score_weights") or {}

    text_hook = float(rule.get("hook_score") or 0)
    text_risk = float(rule.get("retention_risk") or 0)
    caption = float(rule.get("caption_score") or 0)
    er = float(rule.get("engagement_rate_pct") or 0)

    visual_hook = float(frame_analysis.get("first_frame_strength") or text_hook)
    visual_risk = float(frame_analysis.get("visual_retention_risk") or text_risk)

    final_hook = round(text_hook * 0.70 + visual_hook * 0.30, 2)
    final_risk = round(text_risk * 0.65 + visual_risk * 0.35, 2)

    engagement_component = min(100, er * 8)

    hook_w = float(w.get("hook", 0.34))
    retention_w = float(w.get("retention", 0.30))
    caption_w = float(w.get("caption", 0.18))
    engagement_w = float(w.get("engagement", 0.18))

    final_overall = round(
        final_hook * hook_w +
        (100 - final_risk) * retention_w +
        caption * caption_w +
        engagement_component * engagement_w,
        2
    )

    verdict = "strong" if final_overall >= 75 else "medium" if final_overall >= 50 else "weak"

    rule["text_only_scores"] = {
        "overall_score": rule.get("overall_score"),
        "hook_score": rule.get("hook_score"),
        "retention_risk": rule.get("retention_risk"),
        "caption_score": rule.get("caption_score"),
    }
    rule["visual_scores"] = {
        "first_frame_strength": frame_analysis.get("first_frame_strength"),
        "visual_retention_risk": frame_analysis.get("visual_retention_risk"),
        "avg_motion": frame_analysis.get("avg_motion"),
        "avg_contrast": frame_analysis.get("avg_contrast"),
        "visual_verdict": frame_analysis.get("verdict"),
    }
    rule["platform_strategy"] = strategy

    rule["overall_score"] = _norm_pct(final_overall)
    rule["hook_score"] = _norm_pct(final_hook)
    rule["retention_risk"] = _norm_pct(final_risk)
    rule["verdict"] = verdict

    return rule




def ensure_ai_strategy_cache(cur):
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ai_strategy_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        updated_at TEXT,
        score_id INTEGER,
        platform TEXT DEFAULT '',
        external_id TEXT DEFAULT '',
        url TEXT DEFAULT '',
        input_hash TEXT DEFAULT '',
        strategy TEXT DEFAULT ''
    )
    """)
    cur.execute("""
    CREATE INDEX IF NOT EXISTS ix_ai_strategy_cache_score_id
    ON ai_strategy_cache(score_id)
    """)
    cur.execute("""
    CREATE INDEX IF NOT EXISTS ix_ai_strategy_cache_platform_external
    ON ai_strategy_cache(platform, external_id)
    """)


def ensure_content_quality_score_columns(cur):
    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_quality_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        platform TEXT DEFAULT '',
        external_id TEXT DEFAULT '',
        url TEXT DEFAULT '',
        input_hash TEXT DEFAULT '',
        overall_score REAL DEFAULT 0,
        hook_score REAL DEFAULT 0,
        caption_score REAL DEFAULT 0,
        retention_risk REAL DEFAULT 0,
        engagement_rate_pct REAL DEFAULT 0,
        verdict TEXT DEFAULT '',
        features_json TEXT DEFAULT '',
        analysis TEXT DEFAULT ''
    )
    """)

    cols = [r[1] for r in cur.execute("PRAGMA table_info(content_quality_scores)").fetchall()]

    migrations = {
        "transcript": "ALTER TABLE content_quality_scores ADD COLUMN transcript TEXT DEFAULT ''",
        "frame_analysis_json": "ALTER TABLE content_quality_scores ADD COLUMN frame_analysis_json TEXT DEFAULT ''",
        "platform_strategy_json": "ALTER TABLE content_quality_scores ADD COLUMN platform_strategy_json TEXT DEFAULT ''",
        "text_only_scores_json": "ALTER TABLE content_quality_scores ADD COLUMN text_only_scores_json TEXT DEFAULT ''",
        "visual_scores_json": "ALTER TABLE content_quality_scores ADD COLUMN visual_scores_json TEXT DEFAULT ''",
        "learning_label": "ALTER TABLE content_quality_scores ADD COLUMN learning_label TEXT DEFAULT ''",
        "actual_metrics_json": "ALTER TABLE content_quality_scores ADD COLUMN actual_metrics_json TEXT DEFAULT ''",
        "prediction_error_json": "ALTER TABLE content_quality_scores ADD COLUMN prediction_error_json TEXT DEFAULT ''",
        "content_theme": "ALTER TABLE content_quality_scores ADD COLUMN content_theme TEXT DEFAULT 'informational'",
        "theme_detection_json": "ALTER TABLE content_quality_scores ADD COLUMN theme_detection_json TEXT DEFAULT ''"
    }

    for col, sql in migrations.items():
        if col not in cols:
            cur.execute(sql)


def platform_prompt_rules(platform: str) -> str:
    strategy = build_platform_strategy(platform)
    return json.dumps(strategy, ensure_ascii=False, indent=2)

# =============================================================================
# END PLATFORM-AWARE LEARNING SCORE PATCH V1
# =============================================================================


# =============================================================================
# END VIDEO FRAME ANALYSIS PATCH V1
# =============================================================================


@app.post("/ai/content-score-video")
async def ai_content_score_video(
    platform: str = Form(""),
    external_id: str = Form(""),
    source_url: str = Form(""),
    title: str = Form(""),
    text: str = Form(""),
    video_path: str = Form(""),
    video_url: str = Form(""),
    views: int = Form(0),
    likes: int = Form(0),
    comments: int = Form(0),
    saves: int = Form(0),
    shares: int = Form(0),
    file: UploadFile | None = File(None),
):
    """
    Джерела:
    1) multipart file upload
    2) server-side video_path
    3) video_url
    """
    tmp_path = ""

    try:
        source_label = source_url or video_path or video_url or ""

        frame_analysis = {}

        if file is not None and file.filename:
            suffix = Path(file.filename).suffix or ".mp4"
            tmp_path = tempfile.mktemp(suffix=suffix)

            with open(tmp_path, "wb") as f:
                f.write(await file.read())

            source_label = file.filename
            transcript = transcribe_video(video_path=tmp_path)
            frame_analysis = analyze_video_frames(tmp_path)
        elif video_path or video_url:
            local_video_for_frames, cleanup_frames_video = resolve_video_source(video_path, video_url)
            try:
                transcript = transcribe_video(video_path=local_video_for_frames)
                frame_analysis = analyze_video_frames(local_video_for_frames)
            finally:
                if cleanup_frames_video:
                    try:
                        os.remove(local_video_for_frames)
                    except Exception:
                        pass
        else:
            transcript = ""
            frame_analysis = {}

        merged_text = "\n\n".join([
            x for x in [
                title.strip(),
                text.strip(),
                transcript.strip()
            ] if x
        ]).strip()

        if not merged_text:
            return {
                "status": "error",
                "error": "empty_text_and_transcript",
                "message": "Немає тексту, caption або транскрипту для аналізу."
            }

        rule = _content_quality_rule_score(
            merged_text,
            platform=platform,
            metrics={
                "views": views,
                "likes": likes,
                "comments": comments,
                "saves": saves,
                "shares": shares,
            }
        )

        # Blend transcript/text score with visual frame metrics + platform weights
        rule = blend_text_visual_scores(
            rule=rule,
            frame_analysis=frame_analysis,
            platform=platform,
        )

        visual_block = build_visual_frame_prompt_block(frame_analysis)

        prompt = _build_content_score_prompt(
            platform=platform,
            title=title,
            text=merged_text + "\n\n=== VIDEO FRAME ANALYSIS ===\n" + visual_block,
            url=source_label,
            metrics={},
            rule=rule,
        )

        ai_text = run_llm(prompt)

        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        ensure_content_quality_score_columns(cur)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS content_quality_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            platform TEXT DEFAULT '',
            external_id TEXT DEFAULT '',
            url TEXT DEFAULT '',
            input_hash TEXT DEFAULT '',
            overall_score REAL DEFAULT 0,
            hook_score REAL DEFAULT 0,
            caption_score REAL DEFAULT 0,
            retention_risk REAL DEFAULT 0,
            engagement_rate_pct REAL DEFAULT 0,
            verdict TEXT DEFAULT '',
            features_json TEXT DEFAULT '',
            analysis TEXT DEFAULT ''
        )
        """)

        cur.execute("""
            INSERT INTO content_quality_scores (
                created_at, platform, external_id, url, input_hash,
                overall_score, hook_score, caption_score, retention_risk,
                engagement_rate_pct, verdict, features_json, analysis
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            platform,
            "",
            source_label,
            hashlib.sha256(merged_text.encode("utf-8")).hexdigest(),
            rule["overall_score"],
            rule["hook_score"],
            rule["caption_score"],
            rule["retention_risk"],
            rule["engagement_rate_pct"],
            rule["verdict"],
            json.dumps(rule["features"], ensure_ascii=False),
            ai_text,
        ))

        score_id = cur.lastrowid

        try:
            cur.execute("""
                UPDATE content_quality_scores
                SET transcript=?,
                    frame_analysis_json=?,
                    platform_strategy_json=?,
                    text_only_scores_json=?,
                    visual_scores_json=?
                WHERE id=?
            """, (
                transcript if "transcript" in locals() else "",
                json.dumps(frame_analysis if "frame_analysis" in locals() else {}, ensure_ascii=False),
                json.dumps(rule.get("platform_strategy", {}), ensure_ascii=False),
                json.dumps(rule.get("text_only_scores", {}), ensure_ascii=False),
                json.dumps(rule.get("visual_scores", {}), ensure_ascii=False),
                score_id,
            ))

            actual_metrics = {
                "views": views,
                "likes": likes,
                "comments": comments,
                "saves": saves,
                "shares": shares,
            }

            actual_er = 0
            if views > 0:
                actual_er = round(((likes + comments * 2 + saves * 3 + shares * 3) / views) * 100, 3)

            learning_label = (
                "strong_actual" if actual_er >= 8 or views >= 5000
                else "medium_actual" if actual_er >= 3 or views >= 1000
                else "weak_actual"
            )

            prediction_error = {
                "predicted_overall": rule.get("overall_score"),
                "actual_engagement_rate_pct": actual_er,
                "learning_label": learning_label,
            }

            cur.execute("""
                UPDATE content_quality_scores
                SET actual_metrics_json=?,
                    learning_label=?,
                    prediction_error_json=?
                WHERE id=?
            """, (
                json.dumps(actual_metrics, ensure_ascii=False),
                learning_label,
                json.dumps(prediction_error, ensure_ascii=False),
                score_id,
            ))
        except Exception as _e:
            print("⚠️ content_quality_scores extra update failed:", _e)

        con.commit()
        con.close()

        return {
            "status": "ok",
            "score_id": score_id,
            "source": source_label,
            "transcript": transcript,
            "frame_analysis": frame_analysis,
            "scores": rule,
            "analysis": ai_text,
            "result": ai_text,
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
        }

    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass



@app.post("/ai/content-score/attach-actuals")
async def ai_content_score_attach_actuals(request: Request):
    """
    Learning layer:
    після того як платформа дала реальні метрики, прикріплюємо їх до score_id.
    Це не fine-tune LLM. Це калібрує наш scoring algorithm через історію.
    """
    payload = await request.json()
    score_id = int(payload.get("score_id") or 0)
    actual = payload.get("actual_metrics") or {}

    if not score_id:
        return {"status": "error", "error": "score_id required"}

    views = float(actual.get("views") or 0)
    likes = float(actual.get("likes") or 0)
    comments = float(actual.get("comments") or 0)
    saves = float(actual.get("saves") or 0)
    shares = float(actual.get("shares") or 0)

    actual_er = 0
    if views > 0:
        actual_er = round(((likes + comments * 2 + saves * 3 + shares * 3) / views) * 100, 3)

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)

    row = cur.execute("SELECT * FROM content_quality_scores WHERE id=?", (score_id,)).fetchone()
    if not row:
        con.close()
        return {"status": "error", "error": "score_id not found"}

    predicted = float(row["overall_score"] or 0)

    # простий label для навчання/калібровки
    if actual_er >= 8 or views >= 5000:
        label = "strong_actual"
    elif actual_er >= 3 or views >= 1000:
        label = "medium_actual"
    else:
        label = "weak_actual"

    pred_bucket = "strong_pred" if predicted >= 75 else "medium_pred" if predicted >= 55 else "weak_pred"

    error = {
        "predicted_overall": predicted,
        "actual_engagement_rate_pct": actual_er,
        "prediction_bucket": pred_bucket,
        "actual_label": label,
        "miss": pred_bucket.split("_")[0] != label.split("_")[0],
    }

    cur.execute("""
        UPDATE content_quality_scores
        SET actual_metrics_json=?,
            learning_label=?,
            prediction_error_json=?
        WHERE id=?
    """, (
        json.dumps(actual, ensure_ascii=False),
        label,
        json.dumps(error, ensure_ascii=False),
        score_id,
    ))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "score_id": score_id,
        "learning_label": label,
        "prediction_error": error,
    }


@app.get("/ai/content-score/learning-summary")
def ai_content_score_learning_summary():
    """
    Показує, на чому алгоритм вчиться:
    які score/patterns збігаються або не збігаються з реальними результатами.
    """
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    ensure_content_quality_score_columns(cur)

    rows = cur.execute("""
        SELECT
            platform,
            learning_label,
            COUNT(*) AS n,
            ROUND(AVG(overall_score), 2) AS avg_overall,
            ROUND(AVG(hook_score), 2) AS avg_hook,
            ROUND(AVG(caption_score), 2) AS avg_caption,
            ROUND(AVG(retention_risk), 2) AS avg_risk
        FROM content_quality_scores
        WHERE learning_label IS NOT NULL
          AND learning_label != ''
        GROUP BY platform, learning_label
        ORDER BY platform, learning_label
    """).fetchall()

    misses = cur.execute("""
        SELECT id, created_at, platform, overall_score, hook_score, retention_risk,
               learning_label, prediction_error_json
        FROM content_quality_scores
        WHERE prediction_error_json LIKE '%"miss": true%'
        ORDER BY id DESC
        LIMIT 30
    """).fetchall()

    con.close()

    return {
        "status": "ok",
        "summary": [dict(r) for r in rows],
        "recent_misses": [dict(r) for r in misses],
        "how_it_learns": [
            "LLM не fine-tuneиться автоматично.",
            "Ми накопичуємо predicted score + actual metrics.",
            "Потім калібруємо ваги hook/retention/caption/platform для точнішого прогнозу.",
            "Промпт отримує platform-specific правила, а scoring formula отримує platform-specific weights."
        ]
    }


# =============================================================================
# END CONTENT QUALITY SCORE PATCH V1
# =============================================================================


# =============================================================================
# END AI ANALYSIS CACHE PATCH V1
# =============================================================================



@app.get("/analyze_cache/list")
def analyze_cache_list():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT platform, external_id, url, analysis, updated_at
        FROM ai_analysis_cache
        ORDER BY updated_at DESC
        LIMIT 1000
    """).fetchall()
    con.close()

    return {"items": [dict(r) for r in rows]}



# --- AI CACHE CLEAR ENDPOINT START ---
@app.post("/ai/cache/clear")
def ai_cache_clear():
    import sqlite3
    from pathlib import Path

    candidates = [
        Path("db.sqlite"),
        Path("content_ai.sqlite"),
        Path("data.sqlite"),
        Path("server.sqlite"),
        Path("app.sqlite"),
    ]

    cleared = []

    for db_path in candidates:
        if not db_path.exists():
            continue

        try:
            conn = sqlite3.connect(str(db_path))
            cur = conn.cursor()

            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cur.fetchall()]

            for t in tables:
                if any(x in t.lower() for x in ["cache", "analysis", "ai"]):
                    try:
                        cur.execute(f'DELETE FROM "{t}"')
                        cleared.append(f"{db_path}:{t}")
                    except Exception:
                        pass

            conn.commit()
            conn.close()
        except Exception:
            pass

    return {
        "status": "ok",
        "cleared": cleared,
    }
# --- AI CACHE CLEAR ENDPOINT END ---



@app.post("/ai/content-score/delete")
def delete_content_score(platform: str = Form(""), external_id: str = Form(""), url: str = Form("")):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    if external_id:
        cur.execute("""
            DELETE FROM content_quality_scores
            WHERE platform=? AND external_id=?
        """, (platform, external_id))
    elif url:
        cur.execute("""
            DELETE FROM content_quality_scores
            WHERE platform=? AND url=?
        """, (platform, url))

    con.commit()
    con.close()

    return {"status": "ok"}

# === TELEGRAM API PATCH V1 ===
import os
import requests
from fastapi import Body

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


def _telegram_cfg():
    token = (
        os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("BOT_TOKEN")
        or os.getenv("TG_BOT_TOKEN")
        or ""
    ).strip()

    # Legacy value is kept only for status/debug. Sending is role/purpose based now.
    chat_id = (
        os.getenv("TELEGRAM_INTERNAL_CHAT_ID")
        or os.getenv("TELEGRAM_PLANNER_CHAT_ID")
        or os.getenv("TELEGRAM_CHAT_ID")
        or os.getenv("CHAT_ID")
        or os.getenv("TG_CHAT_ID")
        or ""
    ).strip()

    return token, chat_id


def _telegram_send_message(text: str, purpose: str = "planner_internal"):
    """Legacy app.py sender now delegates to telegram_module safe routing."""
    try:
        from telegram_module import send_by_purpose, init_telegram_db
        init_telegram_db()
        return send_by_purpose(purpose=purpose, text=text)
    except Exception as e:
        return {
            "ok": False,
            "configured": False,
            "error": "telegram_safe_sender_failed",
            "details": str(e),
            "purpose": purpose,
        }


@app.get("/api/telegram/status")
def telegram_status():
    try:
        from telegram_module import telegram_status as module_telegram_status, init_telegram_db
        init_telegram_db()
        return module_telegram_status()
    except Exception:
        token, chat_id = _telegram_cfg()
        return {
            "ok": True,
            "configured": bool(token),
            "telegram_configured": bool(token),
            "demo_mode": not bool(token),
            "bot_token_exists": bool(token),
            "legacy_chat_id_exists": bool(chat_id),
            "safe_routing": False,
        }


@app.get("/api/telegram/test")
def telegram_test():
    return _telegram_send_message("✅ Telegram test from Regresolog Content AI", purpose="planner_internal")


@app.post("/api/telegram/send-today")
def telegram_send_today(payload: dict = Body(default={})):
    text = payload.get("text") or payload.get("message") or "📅 Задачі на сьогодні з Content AI Planner"
    return _telegram_send_message(text, purpose="planner_internal")


@app.post("/api/telegram/send-today-tasks")
def telegram_send_today_tasks(payload: dict = Body(default={})):
    text = payload.get("text") or payload.get("message") or "📅 Задачі на сьогодні з Content AI Planner"
    return _telegram_send_message(text, purpose="planner_internal")

# === /TELEGRAM API PATCH V1 ===

# === TELEGRAM FRONTEND ALIAS PATCH V1 ===

@app.post("/api/telegram/send_message")
def telegram_send_message_alias(payload: dict = Body(default={})):
    text = (
        payload.get("text")
        or payload.get("message")
        or payload.get("body")
        or "📅 Задачі на сьогодні з Content AI Planner"
    )
    return _telegram_send_message(text, purpose="planner_internal")

@app.post("/api/telegram/send-message")
def telegram_send_message_alias_dash(payload: dict = Body(default={})):
    text = (
        payload.get("text")
        or payload.get("message")
        or payload.get("body")
        or "📅 Задачі на сьогодні з Content AI Planner"
    )
    return _telegram_send_message(text, purpose="planner_internal")

# === /TELEGRAM FRONTEND ALIAS PATCH V1 ===

from funnel_core import handle_telegram_start_update

# === TELEGRAM SIMPLE LISTENER V1 ===
import threading
import time

def telegram_listener():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("[telegram] no token")
        return

    offset = 0

    while True:
        try:
            url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/getUpdates"
            r = requests.get(url, params={"offset": offset, "timeout": 30, "allowed_updates": ["message", "callback_query"]}, timeout=35)
            data = r.json()
            if r.status_code != 200 or not data.get("ok", False):
                print(
                    "[telegram listener API]",
                    "HTTP:", r.status_code,
                    "ERROR_CODE:", data.get("error_code"),
                    flush=True,
                )
                time.sleep(3)
                continue

            updates = data.get("result", [])
            if updates:
                print(
                    "[telegram listener received]",
                    "COUNT:", len(updates),
                    "TYPES:", [
                        "callback_query" if u.get("callback_query")
                        else "message" if u.get("message")
                        else "other"
                        for u in updates
                    ],
                    flush=True,
                )

            for upd in updates:
                offset = upd["update_id"] + 1

                cb = upd.get("callback_query")
                if cb:
                    callback_id = cb.get("id")
                    callback_data = str(cb.get("data") or "")
                    if callback_data.startswith(("crmout:", "crmrun:")):
                        try:
                            from crm_outbox_telegram_bridge_v1 import handle_crm_outbox_callback
                            from telegram_module import answer_callback_query
                            result = handle_crm_outbox_callback(cb)
                            answer_callback_query(
                                callback_id,
                                str(result.get("message") or "Оброблено")[:180],
                            )
                        except Exception as exc:
                            print(
                                "[crmout listener error]",
                                type(exc).__name__,
                                flush=True,
                            )
                        continue

                msg = upd.get("message")
                if not msg:
                    continue

                chat_id = msg["chat"]["id"]
                text = msg.get("text", "")

                # FUNNEL_START_BIND_V1:
                # Only intercept special Telegram deep-links like:
                # /start funnel_1__external_user_id
                # All regular bot behavior stays unchanged.
                if text.startswith("/start course_"):
                    start_payload = text.split(maxsplit=1)[1].strip()
                    username = (msg.get("from") or {}).get("username") or ""
                    res = tg_course_handle_start_payload(start_payload, str(chat_id), str(username or ""))
                    print("[telegram course start]", res)

                elif text.startswith("/start funnel_"):
                    res = handle_telegram_start_update(upd)
                    print("[telegram funnel start]", res)

                elif text == "/start":
                    _telegram_send_message("👋 Вітаю! Бот підключено до Content AI Planner",)

                elif text.lower() == "test":
                    response = requests.post(
                        url.rsplit("/getUpdates", 1)[0] + "/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": "✅ Бот працює",
                        },
                        timeout=15,
                    )
                    print(
                        "[telegram test reply]",
                        "HTTP:", response.status_code,
                        "OK:", response.json().get("ok"),
                        flush=True,
                    )

        except Exception as e:
            # Exception text may contain a Telegram API URL with the bot
            # token. Keep startup/runtime logs secret-free.
            print("[telegram listener error]", type(e).__name__)

        time.sleep(2)


def start_telegram_listener():
    if os.getenv("TELEGRAM_LEGACY_LISTENER_ENABLED", "0").strip() != "1":
        return
    t = threading.Thread(target=telegram_listener, daemon=True)
    t.start()


start_telegram_listener()

# === /TELEGRAM SIMPLE LISTENER V1 ===

# === FORCE TELEGRAM MULTI SEND V3 ===

def _telegram_send_multi_message_v3(text: str, purpose: str = "planner_internal"):
    try:
        from telegram_module import send_by_purpose, init_telegram_db
        init_telegram_db()
        return send_by_purpose(purpose=purpose, text=text)
    except Exception as e:
        return {
            "ok": False,
            "configured": False,
            "error": "telegram_safe_multi_sender_failed",
            "details": str(e),
            "purpose": purpose,
        }



@app.post("/api/telegram/send_message_multi_v3")
def telegram_send_message_multi_v3(payload: dict = Body(default={})):
    text = (
        payload.get("text")
        or payload.get("message")
        or payload.get("body")
        or "📅 Задачі з Content AI Planner"
    )
    purpose = str(payload.get("purpose") or payload.get("send_purpose") or "planner_internal")
    return _telegram_send_multi_message_v3(text, purpose=purpose)

# === /FORCE TELEGRAM MULTI SEND V3 ===

# === TELEGRAM MODULE V1 ===
try:
    from telegram_module import router as telegram_router, init_telegram_db
    init_telegram_db()
    app.include_router(telegram_router)
    print("✅ Telegram module loaded")
except Exception as e:
    print("❌ Telegram module load failed:", e)
# === /TELEGRAM MODULE V1 ===

# === SAFE TELEGRAM AI DEBUG ROUTE V1 ===
from fastapi import Body
import traceback


@app.post("/api/telegram/ai/generate-plan")
def telegram_ai_generate_plan_alias(payload: dict = Body(default={})):
    import traceback
    try:
        return telegram_ai_generate_plan_debug(payload)
    except Exception as e:
        return {
            "ok": False,
            "error": repr(e),
            "trace": traceback.format_exc()[-3000:],
        }

@app.post("/api/telegram/ai/generate-plan-debug")
def telegram_ai_generate_plan_debug(payload: dict = Body(default={})):
    try:
        from telegram_module import telegram_ai_generate_plan
        return telegram_ai_generate_plan(payload)
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }
# === /SAFE TELEGRAM AI DEBUG ROUTE V1 ===




# =============================================================================
# INSTAGRAM REACTION ENGINE V1
# reaction -> user analysis -> auto prompt mode -> AI reply draft
# =============================================================================

from fastapi import Body
import json as _json

IG_STYLE_MODES = {
    "STATE": "Стан / емоція: теплий текст через відчуття, згадування, дозвіл і мʼяке проживання.",
    "MEANING": "Сенс / інфо-глибина: пояснити складну тему просто, через глибший сенс.",
    "DIALOG": "Діалог: коротко, живо, як у чаті, без офіційності й ботського тону.",
    "FLOW": "Потік / інсайт: короткі фрази, думки як сигнал, не все пояснювати до кінця.",
    "FRAME": "Рамка / позиція: чітко зупинити хаос або токсичність без агресії.",
    "PRACTICAL": "Практична порада: конкретно, через досвід, користь одразу.",
    "DEPTH": "Глибина для своїх: про чесність, трансформацію, внутрішню роботу.",
    "SELL": "Продаж: мʼяке закриття без тиску, через готовність людини й ясний CTA.",
    "OBJECTION": "Заперечення: зняти сумнів, не сперечатися, показати реальний страх."
}


def ig_trim_text(text: str, min_len: int, max_len: int):
    if not text:
        return ""
    text = text.strip()

    if len(text) <= max_len:
        return text

    # обрізаємо по останній крапці/комі/пробілу
    cut = text[:max_len]
    m = re.search(r"(.+[\.\!\?\n])", cut)
    if m:
        return m.group(1).strip()

    # fallback — по пробілу
    cut = cut.rsplit(" ", 1)[0]
    return cut.strip() + "…"


IG_AUTHOR_STYLE_RULES = """
Пиши від імені автора.
Мова: українська.
Тон: живий, людяний, теплий, але точний.
Не звучати як бот.
Не ставити діагнози.
Не обіцяти лікування.
Не маніпулювати страхом.
Не тиснути продажем.
Писати короткими абзацами.
Якщо людина готова — вести в direct або консультацію мʼяко.
"""


def init_instagram_reaction_engine_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ig_reactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        source TEXT DEFAULT 'webhook',
        platform TEXT DEFAULT 'instagram',
        event_type TEXT DEFAULT '',
        external_event_id TEXT DEFAULT '',
        external_user_id TEXT DEFAULT '',
        username TEXT DEFAULT '',
        media_id TEXT DEFAULT '',
        media_url TEXT DEFAULT '',
        reaction_text TEXT DEFAULT '',
        raw_json TEXT DEFAULT '',
        status TEXT DEFAULT 'new',
        processed_at TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ig_user_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        updated_at TEXT,
        external_user_id TEXT DEFAULT '',
        username TEXT DEFAULT '',
        user_state TEXT DEFAULT '',
        temperature TEXT DEFAULT '',
        intent_level TEXT DEFAULT '',
        pain_points TEXT DEFAULT '',
        objections TEXT DEFAULT '',
        recommended_angle TEXT DEFAULT '',
        selected_prompt_mode TEXT DEFAULT '',
        raw_ai_json TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ig_ai_reply_drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        reaction_id INTEGER,
        external_user_id TEXT DEFAULT '',
        username TEXT DEFAULT '',
        channel TEXT DEFAULT 'comment',
        selected_prompt_mode TEXT DEFAULT '',
        reply_strategy TEXT DEFAULT '',
        public_reply TEXT DEFAULT '',
        direct_reply TEXT DEFAULT '',
        followup_question TEXT DEFAULT '',
        internal_note TEXT DEFAULT '',
        status TEXT DEFAULT 'draft',
        raw_ai TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS ux_ig_reactions_external_event
    ON ig_reactions(external_event_id)
    """)

    cur.execute("""
    CREATE INDEX IF NOT EXISTS ix_ig_reactions_status_created
    ON ig_reactions(status, created_at)
    """)

    con.commit()
    con.close()


init_instagram_reaction_engine_db()


def ig_json_dumps(obj):
    try:
        return _json.dumps(obj, ensure_ascii=False)
    except Exception:
        return str(obj)


def ig_extract_json_object(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return _json.loads(text)
    except Exception:
        pass

    import re
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return None

    try:
        return _json.loads(m.group(0))
    except Exception:
        return None


def ig_extract_events_from_meta_webhook(payload: dict):
    events = []

    for entry in payload.get("entry", []) or []:
        entry_id = str(entry.get("id") or "")

        for change in entry.get("changes", []) or []:
            field = str(change.get("field") or "")
            value = change.get("value") or {}

            raw_hash = hashlib.sha256(ig_json_dumps({"entry": entry, "change": change}).encode("utf-8")).hexdigest()

            events.append({
                "event_type": field or "change",
                "external_event_id": str(
                    value.get("comment_id")
                    or value.get("id")
                    or value.get("mid")
                    or raw_hash
                ),
                "external_user_id": str(
                    (value.get("from") or {}).get("id")
                    or value.get("sender_id")
                    or value.get("user_id")
                    or ""
                ),
                "username": str(
                    (value.get("from") or {}).get("username")
                    or (value.get("from") or {}).get("name")
                    or value.get("username")
                    or ""
                ),
                "media_id": str((value.get("media") or {}).get("id") or value.get("media_id") or entry_id),
                "media_url": str((value.get("media") or {}).get("permalink") or value.get("permalink") or ""),
                "reaction_text": str(
                    value.get("text")
                    or value.get("message")
                    or value.get("comment")
                    or value.get("caption")
                    or ""
                ),
                "raw": {"entry": entry, "change": change},
            })

        for msg_event in entry.get("messaging", []) or []:
            sender = msg_event.get("sender") or {}
            message = msg_event.get("message") or {}
            postback = msg_event.get("postback") or {}
            text = str(message.get("text") or postback.get("title") or postback.get("payload") or "")
            mid = str(message.get("mid") or "")

            events.append({
                "event_type": "message",
                "external_event_id": mid or hashlib.sha256(ig_json_dumps(msg_event).encode("utf-8")).hexdigest(),
                "external_user_id": str(sender.get("id") or ""),
                "username": "",
                "media_id": "",
                "media_url": "",
                "reaction_text": text,
                "raw": {"entry": entry, "messaging": msg_event},
            })

    return [e for e in events if e.get("external_event_id")]


def ig_build_classifier_prompt(reaction: dict, history: list):
    history_text = "\n".join([
        f"- {h.get('created_at')}: {h.get('reaction_text')}"
        for h in history[-10:]
        if (h.get("reaction_text") or "").strip()
    ]) or "Історії ще немає."

    modes = "\n".join([f"- {k}: {v}" for k, v in IG_STYLE_MODES.items()])

    return f"""
Ти AI-аналітик реакцій Instagram для автора в ніші регресії, БВ, підсвідомості, трансформаційних практик.

Спочатку класифікуй людину, потім автоматично вибери prompt_mode.

Доступні prompt_mode:
{modes}

{IG_AUTHOR_STYLE_RULES}

ПОТОЧНА РЕАКЦІЯ:
event_type={reaction.get("event_type")}
username={reaction.get("username")}
text={reaction.get("reaction_text")}

ІСТОРІЯ КОРИСТУВАЧА:
{history_text}

{ig_settings_prompt_block()}

{ig_funnel_plan_prompt_block(reaction)}

AI самостійно вибирає prompt_mode і CTA відповідно до температури користувача, теми контенту та конкретного funnel plan.

Поверни ТІЛЬКИ валідний JSON без markdown:

{{
  "user_state": "pain|curious|doubt|ready|resistant|aggressive|neutral",
  "temperature": "cold|warm|hot",
  "intent_level": "low|medium|high",
  "pain_points": "...",
  "objections": "...",
  "recommended_angle": "...",
  "selected_prompt_mode": "STATE|MEANING|DIALOG|FLOW|FRAME|PRACTICAL|DEPTH|SELL|OBJECTION",
  "selected_funnel_plan_key": "plan_key з FUNNEL PLAN LOGIC",
  "selected_funnel_plan_name": "назва плану",
  "reply_strategy": "support|educate|clarify|warmup|sell|ignore",
  "channel": "comment|direct|both|none",
  "why_this_mode": "коротке пояснення"
}}
"""


def ig_build_reply_prompt(reaction: dict, profile: dict, history: list):
    mode = (profile.get("selected_prompt_mode") or "DIALOG").strip().upper()
    mode_desc = IG_STYLE_MODES.get(mode, IG_STYLE_MODES["DIALOG"])

    history_text = "\n".join([
        f"- {h.get('created_at')}: {h.get('reaction_text')}"
        for h in history[-10:]
        if (h.get("reaction_text") or "").strip()
    ]) or "Історії ще немає."

    return f"""
Ти пишеш відповідь від імені автора Instagram.

СТИЛЬ:
{mode}: {mode_desc}

{IG_AUTHOR_STYLE_RULES}

ПРОФІЛЬ КОРИСТУВАЧА:
user_state={profile.get("user_state")}
temperature={profile.get("temperature")}
intent_level={profile.get("intent_level")}
pain_points={profile.get("pain_points")}
objections={profile.get("objections")}
recommended_angle={profile.get("recommended_angle")}
reply_strategy={profile.get("reply_strategy")}
channel={profile.get("channel")}

ПОТОЧНА РЕАКЦІЯ:
event_type={reaction.get("event_type")}
username={reaction.get("username")}
text={reaction.get("reaction_text")}

ІСТОРІЯ:
{history_text}

{ig_settings_prompt_block()}

{ig_funnel_plan_prompt_block(reaction)}

Згенеруй відповідь так, щоб вона звучала як жива авторка, а не шаблон.
Пиши коротко.
Public reply: 1-2 короткі речення.
Direct reply: максимум 3 короткі речення.
Emoji використовуй тільки якщо дозволено в налаштуваннях, без перебору.
Не більше allowed emoji limits.
Не показуй користувачу внутрішню класифікацію.
CTA бери з налаштувань воронки.
Якщо користувач cold — не продавати, тільки мʼяко запросити в діалог.
Якщо warm — дати місток у direct.
Якщо hot — вести до консультації/сесії.
Якщо aggressive — не продавати.

Поверни ТІЛЬКИ валідний JSON:

{{
  "public_reply": "120–240 символів, коротко, як жива людина",
  "direct_reply": "200–600 символів, якщо потрібен глибший контакт",
  "followup_question": "40–120 символів, одне просте питання",
  "direct_reply": "повідомлення в direct або пусто",
  "followup_question": "одне питання для продовження діалогу або пусто",
  "internal_note": "що автору важливо знати перед відповіддю"
}}
"""


def ig_save_reaction(event: dict, source: str = "webhook"):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    now = datetime.now().isoformat(timespec="seconds")

    try:
        cur.execute("""
            INSERT INTO ig_reactions (
                created_at, source, platform, event_type,
                external_event_id, external_user_id, username,
                media_id, media_url, reaction_text, raw_json, status
            )
            VALUES (?, ?, 'instagram', ?, ?, ?, ?, ?, ?, ?, ?, 'new')
        """, (
            now,
            source,
            event.get("event_type") or "",
            event.get("external_event_id") or "",
            event.get("external_user_id") or "",
            event.get("username") or "",
            event.get("media_id") or "",
            event.get("media_url") or "",
            event.get("reaction_text") or "",
            ig_json_dumps(event.get("raw") or event),
        ))
        reaction_id = cur.lastrowid
        inserted = True
    except sqlite3.IntegrityError:
        row = cur.execute("""
            SELECT id FROM ig_reactions
            WHERE external_event_id=?
            LIMIT 1
        """, (event.get("external_event_id") or "",)).fetchone()
        reaction_id = row[0] if row else 0
        inserted = False

    con.commit()
    con.close()

    return {"reaction_id": reaction_id, "inserted": inserted}


def ig_process_reaction(reaction_id: int, force: bool = False):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    reaction = cur.execute("SELECT * FROM ig_reactions WHERE id=?", (reaction_id,)).fetchone()
    if not reaction:
        con.close()
        return {"status": "error", "error": "reaction not found"}

    reaction_d = dict(reaction)

    existing = cur.execute("""
        SELECT id FROM ig_ai_reply_drafts
        WHERE reaction_id=?
        ORDER BY id DESC
        LIMIT 1
    """, (reaction_id,)).fetchone()

    if existing and not force:
        con.close()
        return {"status": "ok", "cached": True, "draft_id": existing["id"]}

    history = cur.execute("""
        SELECT created_at, reaction_text
        FROM ig_reactions
        WHERE external_user_id=?
        ORDER BY id ASC
        LIMIT 50
    """, (reaction_d.get("external_user_id") or "",)).fetchall()

    history_d = [dict(x) for x in history]

    classifier_text = run_llm(ig_build_classifier_prompt(reaction_d, history_d))
    profile = ig_extract_json_object(classifier_text) or {
        "user_state": "neutral",
        "temperature": "warm",
        "intent_level": "medium",
        "pain_points": "",
        "objections": "",
        "recommended_angle": "",
        "selected_prompt_mode": "DIALOG",
        "reply_strategy": "clarify",
        "channel": "comment",
        "why_this_mode": "fallback"
    }

    mode = str(profile.get("selected_prompt_mode") or "DIALOG").upper()
    if mode not in IG_STYLE_MODES:
        mode = "DIALOG"
    profile["selected_prompt_mode"] = mode

    # FORCE_DM_CHANNEL_DIRECT_V1:
    # Instagram webhook DM/messaging events must be treated as direct, not comment.
    ev_type = str(reaction_d.get("event_type") or "").lower().strip()
    if ev_type in ("message", "dm_message", "messaging"):
        profile["channel"] = "direct"

    matched_plan = ig_match_funnel_plan(reaction_d)
    selected_plan = matched_plan.get("plan") or {}
    content_context = matched_plan.get("content_context") or {}

    if not profile.get("selected_funnel_plan_key"):
        profile["selected_funnel_plan_key"] = selected_plan.get("plan_key", "")
    if not profile.get("selected_funnel_plan_name"):
        profile["selected_funnel_plan_name"] = selected_plan.get("plan_name", "")

    reply_text = run_llm(ig_build_reply_prompt(reaction_d, profile, history_d))
    reply = ig_extract_json_object(reply_text) or {
        "public_reply": reply_text[:900],
        "direct_reply": "",
        "followup_question": "",
        "internal_note": "fallback: AI reply was not valid JSON"
    }

    reply = ig_apply_reply_limits(reply)

    now = datetime.now().isoformat(timespec="seconds")

    prev_profile = cur.execute("""
        SELECT id FROM ig_user_profiles
        WHERE external_user_id=?
        ORDER BY id DESC
        LIMIT 1
    """, (reaction_d.get("external_user_id") or "",)).fetchone()

    profile_values = (
        now,
        reaction_d.get("external_user_id") or "",
        reaction_d.get("username") or "",
        profile.get("user_state") or "",
        profile.get("temperature") or "",
        profile.get("intent_level") or "",
        profile.get("pain_points") or "",
        profile.get("objections") or "",
        profile.get("recommended_angle") or "",
        mode,
        ig_json_dumps(profile),
    )

    if prev_profile:
        cur.execute("""
            UPDATE ig_user_profiles
            SET updated_at=?,
                username=?,
                user_state=?,
                temperature=?,
                intent_level=?,
                pain_points=?,
                objections=?,
                recommended_angle=?,
                selected_prompt_mode=?,
                raw_ai_json=?
            WHERE id=?
        """, (
            now,
            reaction_d.get("username") or "",
            profile.get("user_state") or "",
            profile.get("temperature") or "",
            profile.get("intent_level") or "",
            profile.get("pain_points") or "",
            profile.get("objections") or "",
            profile.get("recommended_angle") or "",
            mode,
            ig_json_dumps(profile),
            prev_profile["id"],
        ))
    else:
        cur.execute("""
            INSERT INTO ig_user_profiles (
                created_at, updated_at, external_user_id, username,
                user_state, temperature, intent_level, pain_points,
                objections, recommended_angle, selected_prompt_mode, raw_ai_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (now,) + profile_values)

    cur.execute("""
        INSERT INTO ig_ai_reply_drafts (
            created_at, reaction_id, external_user_id, username,
            channel, selected_prompt_mode, reply_strategy,
            public_reply, direct_reply, followup_question,
            internal_note, status, raw_ai
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)
    """, (
        now,
        reaction_id,
        reaction_d.get("external_user_id") or "",
        reaction_d.get("username") or "",
        profile.get("channel") or "comment",
        mode,
        profile.get("reply_strategy") or "",
        reply.get("public_reply") or "",
        reply.get("direct_reply") or "",
        reply.get("followup_question") or "",
        reply.get("internal_note") or "",
        ig_json_dumps({"classifier": profile, "reply": reply}),
    ))

    draft_id = cur.lastrowid

    cur.execute("""
        UPDATE ig_ai_reply_drafts
        SET selected_funnel_plan_key=?,
            selected_funnel_plan_name=?,
            content_context_json=?
        WHERE id=?
    """, (
        profile.get("selected_funnel_plan_key") or "",
        profile.get("selected_funnel_plan_name") or "",
        ig_json_dumps(content_context),
        draft_id
    ))

    cur.execute("""
        UPDATE ig_reactions
        SET status='processed',
            processed_at=?,
            matched_plan_key=?,
            matched_plan_name=?,
            content_context_json=?
        WHERE id=?
    """, (
        now,
        profile.get("selected_funnel_plan_key") or "",
        profile.get("selected_funnel_plan_name") or "",
        ig_json_dumps(content_context),
        reaction_id
    ))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "reaction_id": reaction_id,
        "draft_id": draft_id,
        "selected_prompt_mode": mode,
        "profile": profile,
        "reply": reply,
    }


def instagram_reaction_webhook_ingest(payload: dict):
    events = ig_extract_events_from_meta_webhook(payload)
    saved = []
    processed = []

    for ev in events:
        s = ig_save_reaction(ev, source="webhook")

        # WEBHOOK_TO_FUNNEL_AUTOSTART_V1
        # Funnel dispatch is handled by the main webhook.
        # Do not launch a second funnel during reaction ingestion.
        saved.append(s)

        # CRM_INSTAGRAM_WEBHOOK_V1
        # Only incoming, identifiable events enter CRM.
        raw = ev.get("raw") or {}
        messaging = raw.get("messaging") or {}
        message = messaging.get("message") or {}

        is_echo = bool(
            messaging.get("is_echo")
            or message.get("is_echo")
        )

        external_user_id = str(
            ev.get("external_user_id") or ""
        ).strip()

        external_event_id = str(
            ev.get("external_event_id") or ""
        ).strip()

        if (
            not is_echo
            and external_user_id
            and external_event_id
        ):
            try:
                from crm_instagram_ingest import ingest_instagram_event

                crm_result = ingest_instagram_event(
                    external_user_id=external_user_id,
                    external_event_id=external_event_id,
                    event_type=str(ev.get("event_type") or ""),
                    text=str(ev.get("reaction_text") or ""),
                    username=str(ev.get("username") or ""),
                )

                processed.append({
                    "crm": crm_result,
                    "event_id": external_event_id,
                })

            except Exception as crm_error:
                processed.append({
                    "crm": "error",
                    "event_id": external_event_id,
                    "error": str(crm_error),
                })

        if s.get("reaction_id") and (s.get("inserted") is True):
            try:
                processed.append(ig_process_reaction(int(s["reaction_id"])))
            except Exception as e:
                processed.append({
                    "status": "error",
                    "reaction_id": s.get("reaction_id"),
                    "error": str(e),
                })

    return {
        "status": "ok",
        "events_found": len(events),
        "saved": saved,
        "processed": processed,
    }





@app.get("/api/debug/fb-conversations")
def debug_fb_conversations():
    token = (
        os.getenv("FB_PAGE_TOKEN_V2", "").strip()
        or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    )
    page_id = os.getenv("FB_PAGE_ID", "").strip()
    url = f"https://graph.facebook.com/v19.0/{page_id}/conversations"
    params = {
        "platform": "instagram",
        "fields": "id,updated_time",
        "limit": 1,
        "access_token": token,
    }
    r = requests.get(url, params=params, timeout=40)
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    return {
        "page_id": page_id,
        "token_len": len(token),
        "token_prefix": token[:18],
        "token_suffix": token[-12:],
        "token_sha16": hashlib.sha256(token.encode()).hexdigest()[:16],
        "http_status": r.status_code,
        "response": data,
    }


@app.get("/api/debug/env")
def debug_env():
    return {
        "FB_PAGE_ID_exists": bool(os.getenv("FB_PAGE_ID", "").strip()),
        "FB_PAGE_ID_len": len(os.getenv("FB_PAGE_ID", "").strip()),
        "FB_PAGE_ACCESS_TOKEN_exists": bool((os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())),
        "FB_PAGE_ACCESS_TOKEN_len": len((os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())),
        "IG_ACCESS_TOKEN_exists": bool(os.getenv("IG_ACCESS_TOKEN", "").strip()),
        "IG_USER_ID_exists": bool(os.getenv("IG_USER_ID", "").strip()),
        "CONTENT_AI_DB_PATH": os.getenv("CONTENT_AI_DB_PATH", ""),
    }


@app.get("/api/instagram/reactions/status")
def instagram_reactions_status():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    tables = {}
    for t in ["ig_reactions", "ig_user_profiles", "ig_ai_reply_drafts"]:
        tables[t] = cur.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]

    pending = cur.execute("""
        SELECT COUNT(*) AS n FROM ig_ai_reply_drafts
        WHERE status='draft'
    """).fetchone()["n"]

    con.close()

    return {
        "status": "ok",
        "tables": tables,
        "drafts_pending": pending,
    }


@app.get("/api/instagram/reactions/list")
def instagram_reactions_list(limit: int = 100):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT *
        FROM ig_reactions
        ORDER BY id DESC
        LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    return {"status": "ok", "items": [dict(r) for r in rows]}


@app.get("/api/instagram/replies/drafts")
def instagram_reply_drafts(limit: int = 100):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT
            d.*,
            r.event_type,
            r.reaction_text,
            r.media_id,
            r.media_url
        FROM ig_ai_reply_drafts d
        LEFT JOIN ig_reactions r ON r.id=d.reaction_id
        ORDER BY d.id DESC
        LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    return {"status": "ok", "drafts": [dict(r) for r in rows]}


@app.post("/api/instagram/reactions/manual-add")
def instagram_reaction_manual_add(payload: dict = Body(default={})):
    text = str(payload.get("text") or payload.get("reaction_text") or "").strip()
    username = str(payload.get("username") or "").strip()
    user_id = str(payload.get("external_user_id") or username or "manual_user").strip()
    event_type = str(payload.get("event_type") or "manual").strip()

    if not text:
        return {"status": "error", "error": "empty reaction text"}

    ev = {
        "event_type": event_type,
        "external_event_id": hashlib.sha256(f"{datetime.now().isoformat()}|{user_id}|{text}".encode("utf-8")).hexdigest(),
        "external_user_id": user_id,
        "username": username,
        "media_id": str(payload.get("media_id") or ""),
        "media_url": str(payload.get("media_url") or ""),
        "reaction_text": text,
        "raw": payload,
    }

    saved = ig_save_reaction(ev, source="manual")
    result = ig_process_reaction(int(saved["reaction_id"]), force=True)

    return {
        "status": "ok",
        "saved": saved,
        "result": result,
    }


@app.post("/api/instagram/reactions/process")
def instagram_reaction_process(payload: dict = Body(default={})):
    reaction_id = int(payload.get("reaction_id") or 0)
    force = bool(payload.get("force") or False)

    if not reaction_id:
        return {"status": "error", "error": "reaction_id required"}

    return ig_process_reaction(reaction_id, force=force)


@app.post("/api/instagram/replies/approve")
def instagram_reply_approve(payload: dict = Body(default={})):
    draft_id = int(payload.get("draft_id") or 0)
    if not draft_id:
        return {"status": "error", "error": "draft_id required"}

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        UPDATE ig_ai_reply_drafts
        SET status='approved'
        WHERE id=?
    """, (draft_id,))
    con.commit()
    con.close()

    return {
        "status": "ok",
        "draft_id": draft_id,
        "message": "Draft approved. Реальну відправку в Instagram API підключимо окремим безпечним publish-патчем.",
    }

# =============================================================================
# END INSTAGRAM REACTION ENGINE V1
# =============================================================================





# =============================================================================
# INSTAGRAM REACTION ENGINE SETTINGS V1
# autonomous AI + frontend funnel/CTA settings
# =============================================================================

def init_instagram_reaction_settings_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ig_reaction_settings (
        key TEXT PRIMARY KEY,
        value TEXT DEFAULT '',
        updated_at TEXT
    )
    """)

    defaults = {
        "auto_process": "1",
        "auto_send": "0",
        "approval_required": "1",

        "public_reply_min_chars": "80",
        "public_reply_max_chars": "180",
        "direct_reply_min_chars": "160",
        "direct_reply_max_chars": "420",
        "followup_min_chars": "30",
        "followup_max_chars": "90",

        "main_funnel_goal": "мʼяко перевести людину в direct і зрозуміти її запит",
        "soft_redirect_cta": "Напиши мені в direct слово ПРИЧИНА — і я підкажу, з чого почати.",
        "cold_user_cta": "Можеш просто написати в direct слово ПРИЧИНА — без зобовʼязань.",
        "warm_user_cta": "Якщо відгукується — напиши мені в direct, розберемо твій запит.",
        "hot_user_cta": "Напиши мені в direct слово СЕСІЯ — і я підкажу найближчий крок.",

        "default_offer": "діагностика запиту / консультація / сесія регресії",
        "redirect_channel": "direct",
        "lead_keywords": "ПРИЧИНА, СЕСІЯ, РЕГРЕСІЯ, ХОЧУ, КОНСУЛЬТАЦІЯ",

        "brand_voice": "тепло, чесно, без тиску, як жива авторка, короткими фразами",
        "forbidden_topics": "не ставити діагнози; не обіцяти вилікувати; не тиснути страхом; не сперечатися; не писати як бот",
        "toxic_policy": "якщо коментар агресивний — не продавати, відповідати коротко або ігнорувати",
        "allowed_prompt_modes": "STATE,MEANING,DIALOG,FLOW,FRAME,PRACTICAL,DEPTH,SELL,OBJECTION",
        "emoji_enabled": "1",
        "emoji_style": "soft",
        "emoji_max_public": "1",
        "emoji_max_direct": "2",
        "emoji_allowed": "🙏,🤍,✨,🌿,💬",
        "public_reply_min_chars": "40",
        "public_reply_max_chars": "120",
        "direct_reply_min_chars": "120",
        "direct_reply_max_chars": "260",
        "followup_min_chars": "20",
        "followup_max_chars": "60"
    }

    now = datetime.now().isoformat(timespec="seconds")

    for k, v in defaults.items():
        cur.execute("""
            INSERT OR IGNORE INTO ig_reaction_settings(key, value, updated_at)
            VALUES (?, ?, ?)
        """, (k, v, now))

    con.commit()
    con.close()


init_instagram_reaction_settings_db()


def ig_get_settings():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT key, value FROM ig_reaction_settings").fetchall()
    con.close()
    return {r["key"]: r["value"] for r in rows}


def ig_int_setting(settings, key, fallback):
    try:
        return int(settings.get(key) or fallback)
    except Exception:
        return fallback


def ig_settings_prompt_block():
    st = ig_get_settings()
    return f"""
НАЛАШТУВАННЯ АВТОНОМНОГО МОДУЛЯ:
- головна ціль воронки: {st.get("main_funnel_goal","")}
- куди переводити: {st.get("redirect_channel","direct")}
- основний CTA: {st.get("soft_redirect_cta","")}
- CTA для холодного користувача: {st.get("cold_user_cta","")}
- CTA для теплого користувача: {st.get("warm_user_cta","")}
- CTA для гарячого користувача: {st.get("hot_user_cta","")}
- офер: {st.get("default_offer","")}
- ключові слова ліда: {st.get("lead_keywords","")}
- голос бренду: {st.get("brand_voice","")}
- заборони: {st.get("forbidden_topics","")}
- токсичні реакції: {st.get("toxic_policy","")}
- дозволені режими: {st.get("allowed_prompt_modes","")}
- emoji enabled: {st.get("emoji_enabled","1")}
- emoji style: {st.get("emoji_style","soft")}
- emoji allowed: {st.get("emoji_allowed","")}
- max emoji public: {st.get("emoji_max_public","1")}
- max emoji direct: {st.get("emoji_max_direct","2")}
"""


def ig_apply_reply_limits(reply: dict):
    st = ig_get_settings()

    public_min = ig_int_setting(st, "public_reply_min_chars", 80)
    public_max = ig_int_setting(st, "public_reply_max_chars", 180)
    direct_min = ig_int_setting(st, "direct_reply_min_chars", 160)
    direct_max = ig_int_setting(st, "direct_reply_max_chars", 420)
    follow_min = ig_int_setting(st, "followup_min_chars", 30)
    follow_max = ig_int_setting(st, "followup_max_chars", 90)

    if "ig_trim_text" in globals():
        reply["public_reply"] = ig_trim_text(reply.get("public_reply", ""), public_min, public_max)
        reply["direct_reply"] = ig_trim_text(reply.get("direct_reply", ""), direct_min, direct_max)
        reply["followup_question"] = ig_trim_text(reply.get("followup_question", ""), follow_min, follow_max)

    return reply


@app.get("/api/instagram/reactions/settings")
def instagram_reaction_settings_get():
    return {
        "status": "ok",
        "settings": ig_get_settings()
    }


@app.post("/api/instagram/reactions/settings")
def instagram_reaction_settings_update(payload: dict = Body(default={})):
    settings = payload.get("settings") or payload
    if not isinstance(settings, dict):
        return {"status": "error", "error": "settings must be object"}

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    now = datetime.now().isoformat(timespec="seconds")

    for k, v in settings.items():
        cur.execute("""
            INSERT INTO ig_reaction_settings(key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value=excluded.value,
                updated_at=excluded.updated_at
        """, (str(k), str(v), now))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "settings": ig_get_settings()
    }

# =============================================================================
# END INSTAGRAM REACTION ENGINE SETTINGS V1
# =============================================================================





# =============================================================================
# INSTAGRAM REACTION FUNNEL PLANS V1
# keyword/content based plans for autonomous reaction engine
# =============================================================================

def init_instagram_funnel_plans_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ig_reaction_funnel_plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT,
        updated_at TEXT,
        plan_key TEXT UNIQUE,
        plan_name TEXT DEFAULT '',
        active INTEGER DEFAULT 1,
        priority INTEGER DEFAULT 100,
        trigger_keywords TEXT DEFAULT '',
        content_keywords TEXT DEFAULT '',
        plan_goal TEXT DEFAULT '',
        public_cta TEXT DEFAULT '',
        direct_cta TEXT DEFAULT '',
        followup_sequence TEXT DEFAULT '',
        notes TEXT DEFAULT ''
    )
    """)

    # safe columns
    for table, cols in {
        "ig_reactions": [
            ("matched_plan_key", "TEXT DEFAULT ''"),
            ("matched_plan_name", "TEXT DEFAULT ''"),
            ("content_context_json", "TEXT DEFAULT ''")
        ],
        "ig_ai_reply_drafts": [
            ("selected_funnel_plan_key", "TEXT DEFAULT ''"),
            ("selected_funnel_plan_name", "TEXT DEFAULT ''"),
            ("content_context_json", "TEXT DEFAULT ''")
        ]
    }.items():
        existing = [r[1] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()]
        for col, ddl in cols:
            if col not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    now = datetime.now().isoformat(timespec="seconds")

    defaults = [
        {
            "plan_key": "reason",
            "plan_name": "ПРИЧИНА / пошук кореня",
            "priority": 10,
            "trigger_keywords": "причина,чому,корінь,звідки,повторюється,не розумію",
            "content_keywords": "причина,корінь,регресія,повторюваний сценарій,підсвідомість",
            "plan_goal": "мʼяко перевести людину в direct на діагностику запиту через слово ПРИЧИНА",
            "public_cta": "Напиши мені в direct слово ПРИЧИНА — і я підкажу, з чого почати.",
            "direct_cta": "Опиши коротко, що саме повторюється у твоєму житті — і я підкажу, чи це схоже на запит для регресії.",
            "followup_sequence": "1) що повторюється? 2) як давно? 3) що вже пробувала? 4) запропонувати діагностику/сесію",
            "notes": "Не продавати одразу. Спочатку знайти запит."
        },
        {
            "plan_key": "session",
            "plan_name": "СЕСІЯ / запис",
            "priority": 5,
            "trigger_keywords": "сесія,запис,хочу,консультація,вартість,ціна,прайс,як потрапити",
            "content_keywords": "сесія,регресія,консультація,запис,робота зі мною",
            "plan_goal": "вести до запису або консультації",
            "public_cta": "Напиши мені в direct слово СЕСІЯ — і я підкажу найближчий крок.",
            "direct_cta": "Можу зорієнтувати по формату. Напиши, з якою темою хочеш прийти.",
            "followup_sequence": "1) тема запиту 2) актуальність/терміновість 3) протипоказання/очікування 4) запис",
            "notes": "Якщо людина гаряча — коротко і конкретно вести до запису."
        },
        {
            "plan_key": "fear",
            "plan_name": "СТРАХ / зняття заперечення",
            "priority": 15,
            "trigger_keywords": "страшно,боюсь,страх,небезпечно,раптом,побачу,травма,контроль",
            "content_keywords": "страх,безпека,регресія,підсвідомість,контроль",
            "plan_goal": "зняти страх і пояснити безпечність без обіцянок",
            "public_cta": "Розумію цей страх. Якщо хочеш — напиши в direct слово СТРАХ, поясню мʼяко, як це проходить.",
            "direct_cta": "Скажи, що саме лякає найбільше: невідомість, втрата контролю чи можливість щось побачити?",
            "followup_sequence": "1) назвати страх 2) пояснити рамку безпеки 3) дати право не йти 4) запросити на мʼяке уточнення",
            "notes": "Не тиснути і не переконувати. Тільки безпека."
        },
        {
            "plan_key": "bv",
            "plan_name": "БВ / пояснення методу",
            "priority": 20,
            "trigger_keywords": "бв,базові вірування,вірування,перепрошивка,система",
            "content_keywords": "бв,базові вірування,вірування,підсвідомість,програма",
            "plan_goal": "пояснити БВ простими словами і перевести до запиту",
            "public_cta": "Якщо відгукується тема БВ — напиши в direct слово БВ, поясню на твоєму прикладі.",
            "direct_cta": "Напиши, яка тема зараз болить найбільше — і я покажу, як це може бути повʼязано з базовими віруваннями.",
            "followup_sequence": "1) тема болю 2) повторюваний сценарій 3) базове вірування 4) варіант роботи",
            "notes": "Не грузити термінами. Пояснювати через приклад."
        },
        {
            "plan_key": "money",
            "plan_name": "ГРОШІ / блоки доходу",
            "priority": 30,
            "trigger_keywords": "гроші,дохід,заробіток,борги,ціна,нема грошей,фінанси",
            "content_keywords": "гроші,дохід,фінанси,блок,цінність,заробіток",
            "plan_goal": "вивести людину на повторюваний фінансовий сценарій",
            "public_cta": "Якщо тема грошей відгукнулась — напиши в direct слово ГРОШІ.",
            "direct_cta": "Напиши, що саме повторюється з грошима: не приходять, швидко йдуть чи страшно брати більше?",
            "followup_sequence": "1) сценарій грошей 2) емоція 3) сімейний/особистий патерн 4) пропозиція розбору",
            "notes": "Не обіцяти збільшення доходу. Аналізувати сценарій."
        }
    ]

    for d in defaults:
        cur.execute("""
            INSERT INTO ig_reaction_funnel_plans (
                created_at, updated_at, plan_key, plan_name, active, priority,
                trigger_keywords, content_keywords, plan_goal,
                public_cta, direct_cta, followup_sequence, notes
            )
            VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(plan_key) DO NOTHING
        """, (
            now, now,
            d["plan_key"], d["plan_name"], d["priority"],
            d["trigger_keywords"], d["content_keywords"], d["plan_goal"],
            d["public_cta"], d["direct_cta"], d["followup_sequence"], d["notes"]
        ))

    con.commit()
    con.close()


init_instagram_funnel_plans_db()


def ig_split_keywords(s: str):
    return [x.strip().lower() for x in (s or "").replace(";", ",").split(",") if x.strip()]

def ig_keyword_match(text: str, keywords: list):
    text = (text or "").lower()
    for k in keywords:
        k = (k or "").strip().lower()
        if not k:
            continue

        # exact phrase
        if k in text:
            return True

        # for multi-word keyword: require all words present
        parts = [p for p in k.split() if len(p) >= 3]
        if len(parts) >= 2 and all(p in text for p in parts):
            return True

        # for single stem-like words: allow primitive Ukrainian inflection match
        if len(k) >= 5:
            stem = k[:5]
            if stem in text:
                return True

    return False


def ig_get_active_funnel_plans():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT *
        FROM ig_reaction_funnel_plans
        WHERE active=1
        ORDER BY priority ASC, id ASC
    """).fetchall()
    con.close()
    return [dict(r) for r in rows]


def ig_resolve_content_context(reaction: dict):
    """
    Якщо в реакції нема ключового слова — шукаємо тему контенту:
    media_url/media_id -> posts/post_metrics/content_items/platform_versions.
    """
    media_id = str(reaction.get("media_id") or "").strip()
    media_url = str(reaction.get("media_url") or "").strip()

    context = {
        "media_id": media_id,
        "media_url": media_url,
        "found": False,
        "title": "",
        "text": "",
        "source": "",
        "url": ""
    }

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    row = None

    if media_url:
        row = cur.execute("""
            SELECT url, text, platform, created_at
            FROM posts
            WHERE url=?
               OR url LIKE ?
            ORDER BY id DESC
            LIMIT 1
        """, (media_url, f"%{media_url}%")).fetchone()

        if row:
            context.update({
                "found": True,
                "source": "posts.url",
                "url": row["url"] or media_url,
                "text": row["text"] or "",
                "title": ""
            })

    if not context["found"] and media_id:
        row = cur.execute("""
            SELECT external_url, title, raw_json
            FROM post_metrics
            WHERE external_post_id=?
            ORDER BY id DESC
            LIMIT 1
        """, (media_id,)).fetchone()

        if row:
            context.update({
                "found": True,
                "source": "post_metrics.external_post_id",
                "url": row["external_url"] or "",
                "title": row["title"] or "",
                "text": row["raw_json"] or ""
            })

    if not context["found"] and media_url:
        row = cur.execute("""
            SELECT title, base_caption, source_url
            FROM content_items
            WHERE source_url=?
               OR source_url LIKE ?
            ORDER BY id DESC
            LIMIT 1
        """, (media_url, f"%{media_url}%")).fetchone()

        if row:
            context.update({
                "found": True,
                "source": "content_items.source_url",
                "url": row["source_url"] or media_url,
                "title": row["title"] or "",
                "text": row["base_caption"] or ""
            })

    if not context["found"] and media_url:
        row = cur.execute("""
            SELECT caption, hashtags, external_url, platform
            FROM platform_versions
            WHERE external_url=?
               OR external_url LIKE ?
            ORDER BY id DESC
            LIMIT 1
        """, (media_url, f"%{media_url}%")).fetchone()

        if row:
            context.update({
                "found": True,
                "source": "platform_versions.external_url",
                "url": row["external_url"] or media_url,
                "title": "",
                "text": ((row["caption"] or "") + "\\n" + (row["hashtags"] or "")).strip()
            })

    con.close()

    # Якщо webhook/manual передав контекст прямо в raw — теж використовуємо
    raw = reaction.get("raw") or {}
    if isinstance(raw, dict):
        direct_title = str(raw.get("content_title") or raw.get("title") or "").strip()
        direct_caption = str(raw.get("content_caption") or raw.get("caption") or "").strip()
        if direct_title or direct_caption:
            context.update({
                "found": True,
                "source": "reaction.raw",
                "title": direct_title,
                "text": direct_caption or context.get("text", "")
            })

    return context


def ig_match_funnel_plan(reaction: dict):
    plans = ig_get_active_funnel_plans()
    reaction_text = str(reaction.get("reaction_text") or "").lower()

    content_context = ig_resolve_content_context(reaction)
    content_text = " ".join([
        str(content_context.get("title") or ""),
        str(content_context.get("text") or ""),
        str(content_context.get("url") or "")
    ]).lower()

    generic_match = None

    # 1) прямий match по реакції користувача.
    # Але generic/general не повертаємо одразу — спершу дамо шанс темі контенту.
    for plan in plans:
        kws = ig_split_keywords(plan.get("trigger_keywords") or "")
        if ig_keyword_match(reaction_text, kws):
            if plan.get("plan_key") == "general_engagement":
                generic_match = {
                    "match_source": "reaction_keyword_generic",
                    "plan": plan,
                    "content_context": content_context
                }
                continue

            return {
                "match_source": "reaction_keyword",
                "plan": plan,
                "content_context": content_context
            }

    # 2) fallback: match по контенту, з якого прийшла реакція
    for plan in plans:
        if plan.get("plan_key") == "general_engagement":
            continue

        kws = ig_split_keywords(plan.get("content_keywords") or "")
        if content_text and ig_keyword_match(content_text, kws):
            return {
                "match_source": "content_keyword",
                "plan": plan,
                "content_context": content_context
            }

    # 2.5) якщо був generic reaction, і контент нічого не дав — тоді generic
    if generic_match:
        return generic_match

    # 3) fallback default: never use sales/session as generic default
    default_plan = None
    for p in plans:
        if p.get("plan_key") in ("general_engagement", "reason"):
            default_plan = p
            break

    if not default_plan:
        default_plan = plans[0] if plans else None

    return {
        "match_source": "default",
        "plan": default_plan,
        "content_context": content_context
    }


def ig_funnel_plan_prompt_block(reaction: dict):
    matched = ig_match_funnel_plan(reaction)
    plan = matched.get("plan") or {}
    ctx = matched.get("content_context") or {}

    all_plans = ig_get_active_funnel_plans()
    plans_short = "\\n".join([
        f"- {p.get('plan_key')}: {p.get('plan_name')} | triggers={p.get('trigger_keywords')} | content={p.get('content_keywords')} | goal={p.get('plan_goal')}"
        for p in all_plans
    ])

    return f"""
FUNNEL PLAN LOGIC:
Кожне ключове слово або тема контенту має власний план.
Не використовуй один загальний CTA для всіх.

MATCH:
- match_source: {matched.get("match_source")}
- selected_plan_key: {plan.get("plan_key","")}
- selected_plan_name: {plan.get("plan_name","")}
- plan_goal: {plan.get("plan_goal","")}
- public_cta: {plan.get("public_cta","")}
- direct_cta: {plan.get("direct_cta","")}
- followup_sequence: {plan.get("followup_sequence","")}
- plan_notes: {plan.get("notes","")}

CONTENT CONTEXT:
- found: {ctx.get("found")}
- source: {ctx.get("source")}
- media_id: {ctx.get("media_id")}
- media_url: {ctx.get("media_url")}
- content_title: {ctx.get("title")}
- content_text: {(ctx.get("text") or "")[:1500]}

ALL ACTIVE PLANS:
{plans_short}

Правило:
1. Якщо реакція містить ключове слово — використовуй план цього ключового слова.
2. Якщо ключового слова нема — аналізуй тему контенту, з якого прийшла реакція.
3. Якщо контекст контенту є, відповідь має бути привʼязана до цієї теми.
4. Якщо match_source=content_keyword — не роби вигляд, що користувач сам назвав ключове слово.
5. CTA має відповідати selected_plan_key.
"""


@app.get("/api/instagram/reactions/funnel-plans")
def instagram_funnel_plans_list():
    return {
        "status": "ok",
        "plans": ig_get_active_funnel_plans()
    }


@app.post("/api/instagram/reactions/funnel-plans")
def instagram_funnel_plan_upsert(payload: dict = Body(default={})):
    now = datetime.now().isoformat(timespec="seconds")

    plan_key = str(payload.get("plan_key") or "").strip().lower()
    if not plan_key:
        return {"status": "error", "error": "plan_key required"}

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        INSERT INTO ig_reaction_funnel_plans (
            created_at, updated_at, plan_key, plan_name, active, priority,
            trigger_keywords, content_keywords, plan_goal,
            public_cta, direct_cta, followup_sequence, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(plan_key) DO UPDATE SET
            updated_at=excluded.updated_at,
            plan_name=excluded.plan_name,
            active=excluded.active,
            priority=excluded.priority,
            trigger_keywords=excluded.trigger_keywords,
            content_keywords=excluded.content_keywords,
            plan_goal=excluded.plan_goal,
            public_cta=excluded.public_cta,
            direct_cta=excluded.direct_cta,
            followup_sequence=excluded.followup_sequence,
            notes=excluded.notes
    """, (
        now, now,
        plan_key,
        str(payload.get("plan_name") or plan_key),
        int(payload.get("active", 1)),
        int(payload.get("priority", 100)),
        str(payload.get("trigger_keywords") or ""),
        str(payload.get("content_keywords") or ""),
        str(payload.get("plan_goal") or ""),
        str(payload.get("public_cta") or ""),
        str(payload.get("direct_cta") or ""),
        str(payload.get("followup_sequence") or ""),
        str(payload.get("notes") or ""),
    ))

    con.commit()
    con.close()

    return {
        "status": "ok",
        "plans": ig_get_active_funnel_plans()
    }


@app.post("/api/instagram/reactions/match-plan")
def instagram_reaction_match_plan(payload: dict = Body(default={})):
    reaction = {
        "reaction_text": str(payload.get("reaction_text") or payload.get("text") or ""),
        "media_id": str(payload.get("media_id") or ""),
        "media_url": str(payload.get("media_url") or ""),
        "raw": payload,
    }
    return {
        "status": "ok",
        "match": ig_match_funnel_plan(reaction)
    }

# =============================================================================
# END INSTAGRAM REACTION FUNNEL PLANS V1
# =============================================================================





# =============================================================================
# INSTAGRAM META LIVE CONNECTOR V1
# Real Instagram Graph API: sync comments + send approved reply
# =============================================================================

def ig_meta_access_token():
    return (
        os.getenv("IG_ACCESS_TOKEN", "").strip()
        or (os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())
        or os.getenv("META_ACCESS_TOKEN", "").strip()
    )


def ig_meta_user_id():
    return os.getenv("IG_USER_ID", "").strip()


def ig_meta_api_get(path: str, params: dict | None = None):
    # /{FB_PAGE_ID}/conversations?platform=instagram requires PAGE token.
    if "conversations" in str(path):
        token = (os.getenv("FB_PAGE_TOKEN_V2", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip())
    else:
        token = ig_meta_access_token()

    if not token:
        return {"status": "error", "error": "IG_ACCESS_TOKEN / FB_PAGE_ACCESS_TOKEN missing"}

    params = dict(params or {})
    params["access_token"] = token

    url = "https://graph.facebook.com/v19.0/" + path.lstrip("/")
    r = requests.get(url, params=params, timeout=40)

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    if r.status_code >= 400 or "error" in data:
        return {
            "status": "error",
            "http_status": r.status_code,
            "response": data,
            "url": url,
        }

    return {"status": "ok", "data": data}


def ig_meta_api_post(path: str, params: dict | None = None):
    token = ig_meta_access_token()
    if not token:
        return {"status": "error", "error": "IG_ACCESS_TOKEN / FB_PAGE_ACCESS_TOKEN missing"}

    params = dict(params or {})
    params["access_token"] = token

    url = "https://graph.facebook.com/v19.0/" + path.lstrip("/")
    r = requests.post(url, data=params, timeout=40)

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    if r.status_code >= 400 or "error" in data:
        return {
            "status": "error",
            "http_status": r.status_code,
            "response": data,
            "url": url,
        }

    return {"status": "ok", "data": data}


def ig_comment_to_reaction_event(comment: dict, media: dict | None = None):
    media = media or {}

    return {
        "event_type": "comment",
        "external_event_id": str(comment.get("id") or ""),
        "external_user_id": str(comment.get("from", {}).get("id") or comment.get("username") or ""),
        "username": str(comment.get("username") or comment.get("from", {}).get("username") or comment.get("from", {}).get("name") or ""),
        "media_id": str(media.get("id") or comment.get("media_id") or ""),
        "media_url": str(media.get("permalink") or ""),
        "reaction_text": str(comment.get("text") or ""),
        "raw": {
            "source": "graph_api_sync",
            "comment": comment,
            "media": media,
            "content_title": media.get("caption", "")[:120],
            "content_caption": media.get("caption", ""),
        },
    }


@app.get("/api/instagram/meta/status")
def instagram_meta_status():
    token_exists = bool(ig_meta_access_token())
    user_id = ig_meta_user_id()

    out = {
        "status": "ok",
        "ig_user_id_exists": bool(user_id),
        "access_token_exists": token_exists,
    }

    if token_exists and user_id:
        me = ig_meta_api_get(user_id, {
            "fields": "id,username,name,profile_picture_url,followers_count,follows_count,media_count"
        })
        out["account"] = me

    return out


@app.post("/api/instagram/meta/sync-comments")
def instagram_meta_sync_comments(limit_media: int = 10, limit_comments: int = 50, process_ai: bool = True):
    igid = ig_meta_user_id()
    if not igid:
        return {"status": "error", "error": "IG_USER_ID missing in .env"}

    media_res = ig_meta_api_get(f"{igid}/media", {
        "fields": "id,caption,permalink,timestamp,media_type,media_product_type",
        "limit": int(limit_media),
    })

    if media_res.get("status") != "ok":
        return media_res

    media_items = media_res.get("data", {}).get("data", []) or []

    saved = []
    processed = []

    for media in media_items:
        media_id = str(media.get("id") or "")
        if not media_id:
            continue

        comments_res = ig_meta_api_get(f"{media_id}/comments", {
            "fields": "id,text,username,timestamp,like_count,replies{id,text,username,timestamp}",
            "limit": int(limit_comments),
        })

        if comments_res.get("status") != "ok":
            saved.append({
                "media_id": media_id,
                "status": "comments_error",
                "error": comments_res,
            })
            continue

        comments = comments_res.get("data", {}).get("data", []) or []

        for c in comments:
            ev = ig_comment_to_reaction_event(c, media)
            if not ev.get("external_event_id"):
                continue

            one = ig_save_reaction(ev, source="graph_api_sync")
            saved.append(one)

            if process_ai and one.get("reaction_id") and one.get("inserted"):
                try:
                    processed.append(ig_process_reaction(int(one["reaction_id"])))
                except Exception as e:
                    processed.append({
                        "status": "error",
                        "reaction_id": one.get("reaction_id"),
                        "error": str(e),
                    })

    return {
        "status": "ok",
        "media_checked": len(media_items),
        "saved": saved,
        "processed": processed,
    }


@app.post("/api/instagram/replies/send-comment")
def instagram_send_comment_reply(payload: dict = Body(default={})):
    draft_id = int(payload.get("draft_id") or 0)
    message_override = str(payload.get("message") or "").strip()

    if not draft_id:
        return {"status": "error", "error": "draft_id required"}

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    draft = cur.execute("""
        SELECT
            d.*,
            r.external_event_id,
            r.event_type,
            r.reaction_text
        FROM ig_ai_reply_drafts d
        LEFT JOIN ig_reactions r ON r.id=d.reaction_id
        WHERE d.id=?
        LIMIT 1
    """, (draft_id,)).fetchone()

    if not draft:
        con.close()
        return {"status": "error", "error": "draft not found"}

    comment_id = str(draft["external_event_id"] or "").strip()
    message = message_override or str(draft["public_reply"] or "").strip()

    if not comment_id:
        con.close()
        return {"status": "error", "error": "comment_id missing on reaction"}

    if not message:
        con.close()
        return {"status": "error", "error": "empty reply message"}

    # Instagram comment reply:
    # POST /{ig-comment-id}/replies?message=...
    res = ig_meta_api_post(f"{comment_id}/replies", {"message": message})

    if res.get("status") == "ok":
        cur.execute("""
            UPDATE ig_ai_reply_drafts
            SET status='sent'
            WHERE id=?
        """, (draft_id,))
        con.commit()

    con.close()

    return {
        "status": res.get("status"),
        "draft_id": draft_id,
        "comment_id": comment_id,
        "message": message,
        "meta_response": res,
    }

# =============================================================================
# END INSTAGRAM META LIVE CONNECTOR V1
# =============================================================================





# =============================================================================
# INSTAGRAM AUTO MODE V1
# sync comments -> skip answered -> generate -> optional auto-send
# =============================================================================

def ig_comment_has_replies(comment: dict):
    replies = comment.get("replies") or {}
    data = replies.get("data") if isinstance(replies, dict) else []
    return bool(data)


def ig_setting_bool(key: str, default: bool = False):
    st = ig_get_settings() if "ig_get_settings" in globals() else {}
    v = str(st.get(key, "1" if default else "0")).strip().lower()
    return v in ("1", "true", "yes", "on")


@app.post("/api/instagram/auto/run-once")
def instagram_auto_run_once(
    limit_media: int = 10,
    limit_comments: int = 50,
    dry_run: bool = True,
):
    """
    Авто-режим:
    - бере реальні IG comments;
    - пропускає ті, де вже є replies;
    - пропускає вже оброблені;
    - генерує AI draft;
    - якщо dry_run=false і auto_send=1 — відправляє comment reply.
    """
    igid = ig_meta_user_id()
    if not igid:
        return {"status": "error", "error": "IG_USER_ID missing in .env"}

    auto_send = ig_setting_bool("auto_send", False)
    approval_required = ig_setting_bool("approval_required", True)

    media_res = ig_meta_api_get(f"{igid}/media", {
        "fields": "id,caption,permalink,timestamp,media_type,media_product_type",
        "limit": int(limit_media),
    })

    if media_res.get("status") != "ok":
        return media_res

    media_items = media_res.get("data", {}).get("data", []) or []

    report = {
        "status": "ok",
        "dry_run": dry_run,
        "auto_send": auto_send,
        "approval_required": approval_required,
        "media_checked": len(media_items),
        "comments_seen": 0,
        "skipped_already_replied": 0,
        "skipped_existing": 0,
        "drafts_created": 0,
        "sent": 0,
        "errors": [],
        "items": [],
    }

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    for media in media_items:
        media_id = str(media.get("id") or "")
        if not media_id:
            continue

        comments_res = ig_meta_api_get(f"{media_id}/comments", {
            "fields": "id,text,username,timestamp,like_count,replies{id,text,username,timestamp}",
            "limit": int(limit_comments),
        })

        if comments_res.get("status") != "ok":
            report["errors"].append({"media_id": media_id, "error": comments_res})
            continue

        comments = comments_res.get("data", {}).get("data", []) or []

        for c in comments:
            report["comments_seen"] += 1

            comment_id = str(c.get("id") or "")
            text = str(c.get("text") or "")
            username = str(c.get("username") or "")

            if not comment_id:
                continue

            if ig_comment_has_replies(c):
                report["skipped_already_replied"] += 1
                report["items"].append({
                    "comment_id": comment_id,
                    "username": username,
                    "action": "skip_already_has_reply",
                    "text": text,
                })
                continue

            existing = cur.execute("""
                SELECT
                    r.id AS reaction_id,
                    d.id AS draft_id,
                    d.status AS draft_status
                FROM ig_reactions r
                LEFT JOIN ig_ai_reply_drafts d ON d.reaction_id=r.id
                WHERE r.external_event_id=?
                ORDER BY d.id DESC
                LIMIT 1
            """, (comment_id,)).fetchone()

            if existing and existing["draft_status"] in ("sent", "approved", "draft"):
                report["skipped_existing"] += 1
                report["items"].append({
                    "comment_id": comment_id,
                    "username": username,
                    "action": "skip_existing",
                    "draft_id": existing["draft_id"],
                    "draft_status": existing["draft_status"],
                    "text": text,
                })
                continue

            ev = ig_comment_to_reaction_event(c, media)

            if dry_run:
                report["items"].append({
                    "comment_id": comment_id,
                    "username": username,
                    "action": "would_generate",
                    "text": text,
                    "media_id": media_id,
                    "media_url": media.get("permalink", ""),
                })
                continue

            saved = ig_save_reaction(ev, source="graph_api_sync")
            if not saved.get("reaction_id"):
                report["errors"].append({
                    "comment_id": comment_id,
                    "error": "reaction save failed",
                    "saved": saved,
                })
                continue

            result = ig_process_reaction(int(saved["reaction_id"]), force=False)

            if result.get("status") != "ok":
                report["errors"].append({
                    "comment_id": comment_id,
                    "error": result,
                })
                continue

            draft_id = int(result.get("draft_id") or 0)
            report["drafts_created"] += 1

            item = {
                "comment_id": comment_id,
                "username": username,
                "action": "draft_created",
                "draft_id": draft_id,
                "selected_prompt_mode": result.get("selected_prompt_mode"),
                "selected_funnel_plan_key": (result.get("profile") or {}).get("selected_funnel_plan_key"),
                "reply": (result.get("reply") or {}).get("public_reply"),
                "text": text,
            }

            if auto_send and not approval_required and draft_id:
                send_res = instagram_send_comment_reply({
                    "draft_id": draft_id
                })

                item["send_result"] = send_res

                if send_res.get("status") == "ok":
                    report["sent"] += 1
                    item["action"] = "sent"
                else:
                    report["errors"].append({
                        "comment_id": comment_id,
                        "draft_id": draft_id,
                        "error": send_res,
                    })

            report["items"].append(item)

    con.close()
    return report


@app.get("/api/instagram/auto/settings")
def instagram_auto_settings_get():
    st = ig_get_settings()
    return {
        "status": "ok",
        "settings": {
            "auto_process": st.get("auto_process", "1"),
            "auto_send": st.get("auto_send", "0"),
            "approval_required": st.get("approval_required", "1"),
        }
    }


@app.post("/api/instagram/auto/settings")
def instagram_auto_settings_update(payload: dict = Body(default={})):
    settings = {
        "auto_process": str(payload.get("auto_process", "1")),
        "auto_send": str(payload.get("auto_send", "0")),
        "approval_required": str(payload.get("approval_required", "1")),
    }
    return instagram_reaction_settings_update({"settings": settings})

# =============================================================================
# END INSTAGRAM AUTO MODE V1
# =============================================================================





# =============================================================================
# INSTAGRAM DM / MESSAGING CONNECTOR V1
# inbox messages -> AI draft -> send DM reply
# =============================================================================

def ig_dm_message_to_reaction_event(message: dict, conversation: dict | None = None):
    conversation = conversation or {}

    mid = str(message.get("id") or "").strip()
    text = str(message.get("message") or "").strip()

    sender = message.get("from") or {}
    sender_id = str(sender.get("id") or "").strip()
    username = str(sender.get("username") or sender.get("name") or sender_id).strip()

    return {
        "event_type": "dm_message",
        "external_event_id": mid,
        "external_user_id": sender_id,
        "username": username,
        "media_id": "",
        "media_url": "",
        "reaction_text": text,
        "raw": {
            "source": "graph_api_dm_sync",
            "message": message,
            "conversation": conversation,
            "content_title": "Instagram Direct",
            "content_caption": text,
        },
    }


def ig_is_own_message(message: dict):
    igid = ig_meta_user_id()
    sender = message.get("from") or {}
    sender_id = str(sender.get("id") or "")
    return bool(igid and sender_id == igid)


@app.post("/api/instagram/meta/sync-dms")
def instagram_meta_sync_dms(
    limit_conversations: int = 10,
    limit_messages: int = 10,
    process_ai: bool = True,
):
    # DM conversations work via the connected Facebook Page endpoint:
    # /{FB_PAGE_ID}/conversations?platform=instagram
    # /{IG_USER_ID}/conversations returns (#3) capability error for this app/token.
    page_id = os.getenv("FB_PAGE_ID", "").strip()
    if not page_id:
        return {"status": "error", "error": "FB_PAGE_ID missing in .env"}

    # Meta times out when asking for many Instagram conversations without advanced access.
    # Force safe mode: request only 1 conversation from Graph API.
    safe_limit_conversations = 1

    conv_res = ig_meta_api_get(f"{page_id}/conversations", {
        "platform": "instagram",
        "fields": "id,updated_time",
        "limit": safe_limit_conversations,
    })

    if conv_res.get("status") != "ok":
        return conv_res

    conversations = conv_res.get("data", {}).get("data", []) or []

    # META HOTFIX:
    # Meta may return old conversations first in dev mode.
    # Force newest updated_time first and keep only latest conversation.
    try:
        conversations = sorted(
            conversations,
            key=lambda x: str(x.get("updated_time") or ""),
            reverse=True,
        )
    except Exception:
        pass

    conversations = conversations[:1]

    saved = []
    processed = []
    skipped = []

    for conv in conversations:
        conv_id = str(conv.get("id") or "")
        if not conv_id:
            continue

        msg_res = ig_meta_api_get(f"{conv_id}/messages", {
            "fields": "id,message,from,to,created_time",
            "limit": int(limit_messages),
        })

        if msg_res.get("status") != "ok":
            skipped.append({
                "conversation_id": conv_id,
                "reason": "messages_fetch_error",
                "error": msg_res,
            })
            continue

        messages = msg_res.get("data", {}).get("data", []) or []

        for m in messages:
            if ig_is_own_message(m):
                skipped.append({
                    "message_id": m.get("id"),
                    "reason": "own_message",
                })
                continue

            if not str(m.get("message") or "").strip():
                skipped.append({
                    "message_id": m.get("id"),
                    "reason": "empty_message",
                })
                continue

            ev = ig_dm_message_to_reaction_event(m, conv)
            if not ev.get("external_event_id"):
                continue

            one = ig_save_reaction(ev, source="graph_api_dm_sync")
            saved.append(one)

            if process_ai and one.get("reaction_id") and one.get("inserted"):
                try:
                    processed.append(ig_process_reaction(int(one["reaction_id"])))
                except Exception as e:
                    processed.append({
                        "status": "error",
                        "reaction_id": one.get("reaction_id"),
                        "error": str(e),
                    })

    return {
        "status": "ok",
        "conversations_checked": len(conversations),
        "saved": saved,
        "processed": processed,
        "skipped": skipped,
    }


@app.post("/api/instagram/replies/send-dm")
def instagram_send_dm_reply(payload: dict = Body(default={})):
    draft_id = int(payload.get("draft_id") or 0)
    message_override = str(payload.get("message") or "").strip()

    if not draft_id:
        return {"status": "error", "error": "draft_id required"}

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    draft = cur.execute("""
        SELECT
            d.*,
            r.external_user_id,
            r.event_type,
            r.reaction_text,
            r.source
        FROM ig_ai_reply_drafts d
        LEFT JOIN ig_reactions r ON r.id=d.reaction_id
        WHERE d.id=?
        LIMIT 1
    """, (draft_id,)).fetchone()

    if not draft:
        con.close()
        return {"status": "error", "error": "draft not found"}

    recipient_id = str(draft["external_user_id"] or "").strip()
    message = message_override or str(draft["direct_reply"] or draft["public_reply"] or "").strip()

    if not recipient_id:
        con.close()
        return {"status": "error", "error": "recipient external_user_id missing"}

    if not message:
        con.close()
        return {"status": "error", "error": "empty DM message"}

    igid = ig_meta_user_id()
    if not igid:
        con.close()
        return {"status": "error", "error": "IG_USER_ID missing"}

    res = ig_meta_api_post(f"{igid}/messages", {
        "recipient": json.dumps({"id": recipient_id}, ensure_ascii=False),
        "message": json.dumps({"text": message}, ensure_ascii=False),
    })

    if res.get("status") == "ok":
        cur.execute("""
            UPDATE ig_ai_reply_drafts
            SET status='sent'
            WHERE id=?
        """, (draft_id,))
        con.commit()

    con.close()

    return {
        "status": res.get("status"),
        "draft_id": draft_id,
        "recipient_id": recipient_id,
        "message": message,
        "meta_response": res,
    }


@app.post("/api/instagram/auto/run-dms-once")
def instagram_auto_run_dms_once(
    limit_conversations: int = 10,
    limit_messages: int = 10,
    dry_run: bool = True,
):
    auto_send = ig_setting_bool("auto_send", False)
    approval_required = ig_setting_bool("approval_required", True)

    sync_res = instagram_meta_sync_dms(
        limit_conversations=limit_conversations,
        limit_messages=limit_messages,
        process_ai=not dry_run,
    )

    report = {
        "status": sync_res.get("status"),
        "dry_run": dry_run,
        "auto_send": auto_send,
        "approval_required": approval_required,
        "sync": sync_res,
        "sent": [],
        "errors": [],
    }

    if dry_run or sync_res.get("status") != "ok":
        return report

    if not auto_send or approval_required:
        return report

    processed = sync_res.get("processed") or []

    for item in processed:
        draft_id = int(item.get("draft_id") or 0)
        if not draft_id:
            continue

        send_res = instagram_send_dm_reply({"draft_id": draft_id})
        if send_res.get("status") == "ok":
            report["sent"].append(send_res)
        else:
            report["errors"].append(send_res)

    return report

# =============================================================================
# END INSTAGRAM DM / MESSAGING CONNECTOR V1
# =============================================================================


@app.get("/data-deletion")
async def data_deletion():
    return {
        "status": "ok",
        "message": "To request deletion of your data, contact the application owner."
    }




from fastapi.responses import HTMLResponse

@app.get("/privacy", response_class=HTMLResponse)
async def privacy():
    return """
    <html>
      <body>
        <h1>Privacy Policy</h1>
        <p>
          This application processes Instagram and Telegram messages
          for automation, analytics, and AI assistant functionality.
        </p>
      </body>
    </html>
    """
@app.get("/terms")
async def terms():
    return {
        "app": "RegresologAPI2",
        "terms": "Using this application means accepting automated processing features."
    }



from fastapi.responses import HTMLResponse

@app.get("/delete-my-data", response_class=HTMLResponse)
async def delete_my_data():
    return """
    <html>
      <body>
        <h1>Data Deletion Instructions</h1>
        <p>
          Users can request deletion of their Instagram and Telegram data
          by contacting:
        </p>
        <p>
          dariapoberezhna88@gmail.com
        </p>
      </body>
    </html>
    """



@app.get("/deletedata", response_class=HTMLResponse)
async def deletedata():
    return """
    <html><body>
    <h1>Data Deletion Instructions</h1>
    <p>Users can request deletion of their data by contacting dariapoberezhna88@gmail.com.</p>
    </body></html>
    """





# === TELEGRAM FUNNEL START RUNTIME V1 ===
from fastapi import Body as _TgFunnelBody
import json as _tg_funnel_json

def tg_funnel_db_path():
    return os.getenv(
        "CONTENT_AI_DB_PATH",
        os.getenv("CONTENT_AI_DB", os.path.join(os.getcwd(), "data", "content.db"))
    )

def tg_funnel_now():
    return datetime.now().isoformat(timespec="seconds")

def tg_funnel_send_message(chat_id, text, button_text="", button_url=""):
    token = os.getenv("CLIENT_TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False, "error": "CLIENT_TELEGRAM_BOT_TOKEN missing"}

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    if button_text and button_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[
                {"text": button_text, "url": button_url}
            ]]
        }

    r = requests.post(
        f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/sendMessage",
        json=payload,
        timeout=20,
    )

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    return {
        "ok": bool(data.get("ok")),
        "status_code": r.status_code,
        "telegram": data,
    }


# =========================
# COURSE BOT FLOW V1
# /start course_<course_key>
# lesson 1 intro -> choose mode:
#   step: from lesson 2 with next lesson button
#   full: open channel/full content link
# =========================

def _course_content_db_path():
    return Path(__file__).resolve().parent / "data" / "content.db"


def _course_db():
    path = _course_content_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(path))


def _course_rows(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _course_row(cur):
    row = cur.fetchone()
    if not row:
        return None
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


def _course_tg_token():
    return (
        os.getenv("CLIENT_TELEGRAM_BOT_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("BOT_TOKEN")
        or ""
    ).strip()


def _course_tg_send(chat_id, text, buttons=None):
    token = _course_tg_token()
    if not token:
        return {"ok": False, "error": "telegram_bot_token_missing"}

    payload = {
        "chat_id": str(chat_id),
        "text": str(text or ""),
        "disable_web_page_preview": False,
    }

    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}

    url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/sendMessage"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=30, context=ssl._create_unverified_context()) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _course_tg_answer_callback(callback_query_id: str, text: str = ""):
    token = _course_tg_token()
    if not token or not callback_query_id:
        return {"ok": False}

    payload = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text

    url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/answerCallbackQuery"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=15, context=ssl._create_unverified_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": repr(e)}


def _course_get_project_by_key(course_key: str):
    with _course_db() as con:
        return _course_row(con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (course_key,)
        ))


def _course_get_project_by_id(course_id: int):
    with _course_db() as con:
        return _course_row(con.execute(
            "SELECT * FROM course_projects WHERE id=?",
            (course_id,)
        ))


def _course_get_lesson(course_key: str, lesson_no: int):
    with _course_db() as con:
        return _course_row(con.execute(
            "SELECT * FROM course_lessons WHERE course_key=? AND lesson_no=?",
            (course_key, int(lesson_no))
        ))


def _course_has_lesson(course_key: str, lesson_no: int):
    return bool(_course_get_lesson(course_key, lesson_no))


def _course_get_lesson_part(course_key: str, lesson_no: int, part_no: int):
    """
    Canonical course content lookup.

    part_no == 1:
        course_lessons

    part_no >= 2:
        course_lesson_parts
    """
    lesson_no = int(lesson_no)
    part_no = int(part_no)

    if part_no <= 1:
        return _course_get_lesson(course_key, lesson_no)

    with _course_db() as con:
        return _course_row(con.execute(
            """
            SELECT *
            FROM course_lesson_parts
            WHERE course_key=? AND lesson_no=? AND part_no=?
            """,
            (course_key, lesson_no, part_no)
        ))


def _course_send_lecture_part(
    chat_id: str,
    course: dict,
    lesson_no: int,
    part_no: int,
):
    """
    Send ONLY the long-form lecture material for one exact lesson/post.

    Telegram channel announcement text is intentionally not sent here.
    """
    course_key = str(course.get("course_key") or "").strip()

    part = _course_get_lesson_part(
        course_key,
        int(lesson_no),
        int(part_no),
    )

    if not part:
        _course_tg_send(
            chat_id,
            "Матеріал цього поста поки не знайдено."
        )
        return {
            "ok": False,
            "error": "course_part_not_found",
            "lesson_no": int(lesson_no),
            "part_no": int(part_no),
        }

    lecture_text = str(
        (part or {}).get("lecture_text") or ""
    ).strip()

    title = str(
        (part or {}).get("title")
        or f"Урок {int(lesson_no)} · Пост {int(part_no)}"
    ).strip()

    if not lecture_text:
        _course_tg_send(
            chat_id,
            "Для цього поста текст лекції поки порожній."
        )
        return {
            "ok": False,
            "error": "lecture_text_empty",
            "lesson_no": int(lesson_no),
            "part_no": int(part_no),
        }

    _course_tg_send(chat_id, f"📘 {title}")

    # Telegram sendMessage has a message-size limit.
    # Keep chunks safely below it.
    chunk_size = 3900

    for pos in range(0, len(lecture_text), chunk_size):
        _course_tg_send(
            chat_id,
            lecture_text[pos:pos + chunk_size]
        )

    return {
        "ok": True,
        "course_key": course_key,
        "lesson_no": int(lesson_no),
        "part_no": int(part_no),
    }


def _course_upsert_progress(course_key: str, chat_id: str, mode: str, current_lesson_no: int):
    with _course_db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS course_user_progress (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              course_key TEXT NOT NULL,
              telegram_chat_id TEXT NOT NULL,
              mode TEXT DEFAULT 'step',
              current_lesson_no INTEGER DEFAULT 1,
              status TEXT DEFAULT 'active',
              created_at TEXT DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
              UNIQUE(course_key, telegram_chat_id)
            )
        """)
        con.execute("""
            INSERT INTO course_user_progress
            (course_key, telegram_chat_id, mode, current_lesson_no, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT(course_key, telegram_chat_id) DO UPDATE SET
              mode=excluded.mode,
              current_lesson_no=excluded.current_lesson_no,
              status='active',
              updated_at=CURRENT_TIMESTAMP
        """, (course_key, str(chat_id), mode, int(current_lesson_no)))
        con.commit()


def _course_lesson_messages(lesson: dict):
    post_text = str((lesson or {}).get("telegram_post_text") or "").strip()
    lecture_text = str((lesson or {}).get("lecture_text") or "").strip()
    title = str((lesson or {}).get("title") or "").strip()

    parts = []
    raw_parts = str((lesson or {}).get("telegram_parts_json") or "").strip()
    if raw_parts:
        try:
            loaded = json.loads(raw_parts)
            if isinstance(loaded, list):
                parts = [str(x).strip() for x in loaded if str(x or "").strip()]
        except Exception:
            parts = []

    messages = []
    if post_text:
        messages.append(post_text)

    if parts:
        messages.extend(parts)
    elif lecture_text:
        messages.append(lecture_text)

    if not messages:
        messages = [title or "Урок"]

    return messages


def _course_send_lesson(chat_id: str, course: dict, lesson_no: int, with_next_button: bool = False):
    course_key = course.get("course_key")
    lesson = _course_get_lesson(course_key, lesson_no)

    if not lesson:
        _course_tg_send(chat_id, "Цей урок поки не знайдено або ще не опублікований.")
        return {"ok": False, "error": "lesson_not_found"}

    title = lesson.get("title") or f"Урок {lesson_no}"
    _course_tg_send(chat_id, f"📘 {title}")

    for msg in _course_lesson_messages(lesson):
        _course_tg_send(chat_id, msg)

    if with_next_button:
        next_no = int(lesson_no) + 1
        if _course_has_lesson(course_key, next_no):
            _course_tg_send(
                chat_id,
                "Коли будете готові — переходьте до наступного уроку.",
                [[{
                    "text": "➡️ Наступний урок",
                    "callback_data": f"course:next:{course.get('id')}"
                }]]
            )
        else:
            _course_tg_send(chat_id, "✅ Ви дійшли до кінця доступних уроків курсу.")

    return {"ok": True}


def _course_send_intro_and_mode_choice(chat_id: str, course: dict):
    course_title = course.get("title") or course.get("course_key")

    _course_tg_send(
        chat_id,
        f"Вітаю 🌿\n\nВам відкрито доступ до курсу «{course_title}».\n\nСпочатку покажу вступний урок, а після нього ви оберете формат проходження навчання."
    )

    if not _rbl_ready(course.get('course_key'), 1):
        _course_send_lesson(chat_id, course, 1, with_next_button=False)

    _course_tg_send(
        chat_id,
        "Оберіть формат проходження курсу з другого уроку:",
        [[
            {
                "text": "🎓 Покрокове навчання",
                "callback_data": f"course:step:{course.get('id')}"
            }
        ], [
            {
                "text": "📚 Відкрити весь курс",
                "callback_data": f"course:full:{course.get('id')}"
            }
        ]]
    )

    if _rbl_ready(course.get('course_key'), 1):
        _rbl_menu(chat_id,course,1)
    else:
        _rbl_catalog(chat_id,course)

    _course_upsert_progress(course.get("course_key"), chat_id, "intro", 1)
    return {"ok": True, "mode": "intro"}


def tg_course_handle_start_payload(start_payload: str, chat_id: str, username: str = ""):
    payload = str(start_payload or "").strip()

    if not payload.startswith("course_"):
        return {"ok": False, "error": "not_course_payload", "payload": payload}

    raw = payload.replace("course_", "", 1).strip()

    # Announcement deep-link format:
    #
    # course_<course_key>__lesson_<lesson_no>__part_<part_no>
    #
    # Existing course_<course_key> links remain fully compatible.
    m = re.match(
        r"^(?P<course_key>.+)__lesson_(?P<lesson_no>\d+)__part_(?P<part_no>\d+)$",
        raw
    )

    if m:
        course_key = m.group("course_key").strip()
        lesson_no = int(m.group("lesson_no"))
        part_no = int(m.group("part_no"))

        course = _course_get_project_by_key(course_key)

        if not course:
            _course_tg_send(chat_id, "Курс за цим посиланням не знайдено.")
            return {
                "ok": False,
                "error": "course_not_found",
                "course_key": course_key,
            }

        return _course_send_lecture_part(
            chat_id,
            course,
            lesson_no,
            part_no,
        )

    course_key = raw
    course = _course_get_project_by_key(course_key)

    if not course:
        _course_tg_send(chat_id, "Курс за цим посиланням не знайдено.")
        return {"ok": False, "error": "course_not_found", "course_key": course_key}

    return _course_send_intro_and_mode_choice(chat_id, course)




# REGRESOLOG_BOT_LESSON_CATALOG_V1

def _rbl_ready(course_key, lesson_no):
    with _course_db() as con:
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='course_bot_lesson_packages'").fetchone()
        return bool(exists and con.execute('SELECT 1 FROM course_bot_lesson_packages WHERE course_key=? AND lesson_no=?', (course_key, int(lesson_no))).fetchone())

def _rbl_menu(chat_id, course, lesson_no):
    key = course['course_key']
    if not _rbl_ready(key, lesson_no):
        _course_tg_send(chat_id, 'Цей урок ще не підготовлений для навчального бота.')
        return {'ok':False,'error':'not_prepared'}
    cid = int(course['id'])
    rows = [
        [{'text':'📖 Лекція','callback_data':f'course:lecture:{cid}:{lesson_no}'}],
        [{'text':'🎬 Відео','callback_data':f'course:videos:{cid}:{lesson_no}'},
         {'text':'📚 Методички','callback_data':f'course:methods:{cid}:{lesson_no}'}],
        [{'text':'✍️ Практика','callback_data':f'course:practice:{cid}:{lesson_no}'},
         {'text':'🎓 Лектор','callback_data':f'course:lecturer:{cid}:{lesson_no}'}],
    ]
    if _rbl_ready(key, lesson_no+1):
        rows.append([{'text':'➡️ Наступний урок','callback_data':f'course:menu:{cid}:{lesson_no+1}'}])
    rows.append([{'text':'📚 Усі доступні уроки','callback_data':f'course:catalog:{cid}'}])
    lesson = _course_get_lesson(key, lesson_no) or {}
    _course_tg_send(chat_id, f"📘 Урок {lesson_no}. {lesson.get('title') or ''}\n\nОберіть розділ:", rows)
    _course_upsert_progress(key, chat_id, 'step', lesson_no)
    return {'ok':True,'lesson_no':lesson_no}

def _rbl_catalog(chat_id, course):
    with _course_db() as con:
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='course_bot_lesson_packages'").fetchone()
        lessons = con.execute('SELECT lesson_no FROM course_bot_lesson_packages WHERE course_key=? ORDER BY lesson_no',(course['course_key'],)).fetchall() if exists else []
    if not lessons:
        _course_tg_send(chat_id,'Уроки для бота ще не підготовлені.')
        return {'ok':False,'error':'empty_catalog'}
    cid = int(course['id'])
    buttons = [[{'text':f'📘 Урок {int(n)}','callback_data':f'course:menu:{cid}:{int(n)}'}] for (n,) in lessons]
    _course_tg_send(chat_id, '📚 Доступні уроки:', buttons)
    return {'ok':True,'count':len(lessons)}

def _rbl_send_media(chat_id, path, method, field, caption=''):
    # Reuse existing bot token; never edit bot settings or webhook.
    from routes.courses_api import _telegram_send_file
    return _telegram_send_file(_course_tg_token(),method,str(chat_id),field,path,{'caption':caption[:900]})

def _rbl_send_section(chat_id, course, lesson_no, section):
    from routes import methodology_library_api as ml
    from pathlib import Path as _Path
    key = course['course_key']
    if not _rbl_ready(key, lesson_no):
        return _rbl_menu(chat_id,course,lesson_no)
    if section == 'lecture':
        base = _course_get_lesson(key,lesson_no) or {}
        parts = [base]
        with _course_db() as con:
            cur = con.execute('SELECT title,lecture_text FROM course_lesson_parts WHERE course_key=? AND lesson_no=? ORDER BY part_no',(key,lesson_no))
            parts.extend(dict(zip([d[0] for d in cur.description], row)) for row in cur.fetchall())
        count = 0
        for p in parts:
            body = str(p.get('lecture_text') or '').strip()
            if body:
                count += 1
                _course_tg_send(chat_id,'📖 '+str(p.get('title') or f'Урок {lesson_no}'))
                for pos in range(0,len(body),3900):
                    _course_tg_send(chat_id,body[pos:pos+3900])
        if not count: _course_tg_send(chat_id,'Лекція поки порожня.')
    elif section == 'methods':
        with ml.connection() as con:
            ml.ensure(con)
            docs = [dict(r) for r in con.execute('SELECT document_id,title,revision FROM methodology_documents WHERE course_key=? AND lesson_no=? AND archived_at IS NULL ORDER BY created_at,document_id',(key,lesson_no)).fetchall()]
        count = 0
        for doc in docs:
            path = ml._ml_pdf_path(doc['document_id'],doc['revision'])
            if path.is_file():
                _rbl_send_media(chat_id,path,'sendDocument','document',doc['title'])
                count += 1
        if not count: _course_tg_send(chat_id,'Методички поки не додані.')
    elif section == 'videos':
        with _course_db() as con:
            cur=con.execute('SELECT file_path,file_name,storage_type,source_url FROM course_assets WHERE course_key=? AND lesson_no=? AND asset_type=? ORDER BY id',(key,lesson_no,'video'))
            assets=[dict(zip([d[0] for d in cur.description],row)) for row in cur.fetchall()]
        count=0
        for a in assets:
            if a.get('storage_type') not in ('file',None,''):
                if a.get('source_url'):
                    _course_tg_send(chat_id,'🎬 '+str(a['source_url']))
                    count+=1
                continue
            relative=_Path(str(a.get('file_path') or ''))
            path=relative if relative.is_absolute() else _Path(__file__).resolve().parent / relative
            if path.is_file():
                _rbl_send_media(chat_id,path,'sendVideo','video',str(a.get('file_name') or ''))
                count+=1
        if not count: _course_tg_send(chat_id,'Відео поки не додані.')
    elif section == 'practice':
        _course_tg_send(chat_id,'Практичні завдання для цього уроку поки не налаштовані.')
    elif section == 'lecturer':
        _course_tg_send(chat_id,'Інформація про лектора поки не налаштована.')
    return _rbl_menu(chat_id,course,lesson_no)


def tg_course_handle_callback(callback_query: dict):
    callback_id = callback_query.get("id") or ""
    data = callback_query.get("data") or ""
    msg = callback_query.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")

    if not chat_id or not data.startswith("course:"):
        return {"ok": False, "error": "not_course_callback"}

    _course_tg_answer_callback(callback_id)

    parts = data.split(":")
    if len(parts) < 3:
        return {"ok": False, "error": "bad_callback_data", "data": data}

    action = parts[1]
    try:
        course_id = int(parts[2])
    except Exception:
        return {"ok": False, "error": "bad_course_id", "data": data}

    course = _course_get_project_by_id(course_id)
    if not course:
        _course_tg_send(chat_id, "Курс не знайдено.")
        return {"ok": False, "error": "course_not_found"}

    course_key = course.get("course_key")
    course_title = course.get("title") or course_key

    # REGRESOLOG_BOT_LESSON_CATALOG_V1: private-bot menu callbacks.
    if action in ('menu','catalog','lecture','videos','methods','practice','lecturer'):
        if action == 'catalog':
            return _rbl_catalog(chat_id,course)
        if len(parts) < 4:
            return {'ok':False,'error':'missing_lesson_no'}
        try:
            requested_lesson = int(parts[3])
        except ValueError:
            return {'ok':False,'error':'invalid_lesson_no'}
        if action == 'menu':
            return _rbl_menu(chat_id,course,requested_lesson)
        return _rbl_send_section(chat_id,course,requested_lesson,action)

    if action == "step":
        if _rbl_ready(course_key, 2):
            return _rbl_menu(chat_id, course, 2)
        _course_upsert_progress(course_key, chat_id, "step", 2)
        _course_tg_send(chat_id, "🎓 Ви обрали покрокове навчання.\n\nПочинаємо з уроку 2.")
        return _course_send_lesson(chat_id, course, 2, with_next_button=True)

    if action == "full":
        if _rbl_ready(course_key, 1):
            return _rbl_catalog(chat_id, course)
        _course_upsert_progress(course_key, chat_id, "full", 2)

        channel_url = str(course.get("telegram_channel_url") or "").strip()
        if channel_url and not channel_url.startswith("http"):
            channel_url = "https://t.me/" + channel_url.lstrip("@")

        if channel_url:
            _course_tg_send(
                chat_id,
                f"📚 Ви обрали самостійне проходження курсу «{course_title}».\n\nОсь посилання на повний простір курсу:",
                [[{"text": "📚 Відкрити курс", "url": channel_url}]]
            )
        else:
            _course_tg_send(
                chat_id,
                "Для цього курсу ще не вказано Telegram channel URL. Додайте його в редакторі курсу."
            )

        return {"ok": True, "mode": "full"}

    if action == "next":
        with _course_db() as con:
            progress = _course_row(con.execute("""
                SELECT * FROM course_user_progress
                WHERE course_key=? AND telegram_chat_id=?
            """, (course_key, str(chat_id))))

        next_no = int((progress or {}).get("current_lesson_no") or 2)

        if not _course_has_lesson(course_key, next_no):
            _course_tg_send(chat_id, "✅ Наступних уроків поки немає.")
            return {"ok": True, "done": True}

        _course_send_lesson(chat_id, course, next_no, with_next_button=True)
        _course_upsert_progress(course_key, chat_id, "step", next_no + 1)
        return {"ok": True, "sent_lesson": next_no}

    return {"ok": False, "error": "unknown_course_action", "action": action}


def tg_funnel_handle_start_payload(start_payload: str, chat_id: str, username: str = ""):
    dbp = tg_funnel_db_path()
    con = sqlite3.connect(dbp)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    session = cur.execute("""
        SELECT *
        FROM funnel_sessions_dynamic
        WHERE telegram_start_payload=?
        ORDER BY id DESC
        LIMIT 1
    """, (start_payload,)).fetchone()

    if not session:
        con.close()
        return {"ok": False, "error": "session not found", "start_payload": start_payload}

    session = dict(session)
    funnel_key = session.get("funnel_key") or ""

    step = cur.execute("""
        SELECT *
        FROM funnel_steps_dynamic
        WHERE funnel_key=?
          AND active=1
          AND trigger_stage IN ('tg_started', 'created', '')
        ORDER BY
          CASE WHEN trigger_stage='tg_started' THEN 0 ELSE 1 END,
          step_order ASC,
          id ASC
        LIMIT 1
    """, (funnel_key,)).fetchone()

    if not step:
        cur.execute("""
            UPDATE funnel_sessions_dynamic
            SET telegram_chat_id=?,
                telegram_username=?,
                status='telegram_started',
                stage='tg_started',
                updated_at=?
            WHERE id=?
        """, (str(chat_id), username, tg_funnel_now(), session["id"]))
        con.commit()
        con.close()
        return {"ok": False, "error": "no active first step", "funnel_key": funnel_key}

    step = dict(step)

    text = step.get("message_text") or "🌿 Вітаю! Починаємо."
    button_text = step.get("button_text") or ""
    button_url = step.get("button_url") or ""
    next_stage = step.get("next_stage") or "intro_sent"

    send_res = tg_funnel_send_message(chat_id, text, button_text, button_url)

    new_status = "telegram_started" if send_res.get("ok") else "telegram_send_error"
    cur.execute("""
        UPDATE funnel_sessions_dynamic
        SET telegram_chat_id=?,
            telegram_username=?,
            status=?,
            stage=?,
            updated_at=?,
            error=CASE WHEN ? THEN error ELSE ? END
        WHERE id=?
    """, (
        str(chat_id),
        username,
        new_status,
        next_stage,
        tg_funnel_now(),
        1 if send_res.get("ok") else 0,
        _tg_funnel_json.dumps(send_res, ensure_ascii=False),
        session["id"],
    ))

    con.commit()
    con.close()

    return {
        "ok": bool(send_res.get("ok")),
        "session_id": session["id"],
        "funnel_key": funnel_key,
        "sent_step": step.get("step_key"),
        "next_stage": next_stage,
        "send_result": send_res,
    }

@app.post("/api/telegram/funnel/webhook")
async def telegram_funnel_webhook(
    update: dict = _TgFunnelBody(default={}),
    request: "Request" = None,
):
    # CRM_WEBHOOK_SECRET_GUARD_V1
    import hmac
    from fastapi import HTTPException

    expected = os.getenv(
        "CRM_TELEGRAM_WEBHOOK_SECRET", ""
    ).strip()

    supplied = (
        request.headers.get("X-CRM-Webhook-Secret", "")
        if request is not None else ""
    )

    if not expected or not hmac.compare_digest(
        supplied, expected
    ):
        raise HTTPException(
            status_code=403,
            detail="Forbidden"
        )
    # /CRM_WEBHOOK_SECRET_GUARD_V1


    # CRM_INSTAGRAM_OUTBOX_WEBHOOK_ROUTING_V1
    crm_callback = update.get("callback_query") or {}
    if (
        isinstance(crm_callback, dict)
        and str(crm_callback.get("data") or "").startswith(("crmout:", "crmrun:"))
    ):
        from crm_outbox_telegram_bridge_v1 import handle_crm_outbox_callback
        from telegram_module import answer_callback_query

        try:
            result = handle_crm_outbox_callback(crm_callback)
            message = str(result.get("message") or "Рішення оброблено")
            answer_callback_query(crm_callback.get("id"), message)
            return {"ok": True, "crm_outbox": result}
        except Exception as exc:
            print(
                "[crm outbox webhook error]",
                type(exc).__name__,
                str(exc)[:200],
                flush=True
            )
            answer_callback_query(
                crm_callback.get("id"),
                "Помилка CRM; перевірте журнал"
            )
            return {
                "ok": False,
                "error": "crm_outbox_callback_failed"
            }
    # /CRM_INSTAGRAM_OUTBOX_WEBHOOK_ROUTING_V1

    # COURSE_CALLBACK_ROUTING_V1: only course:* callbacks are dispatched here.
    course_callback = update.get("callback_query") or {}
    if isinstance(course_callback, dict) and str(course_callback.get("data") or "").startswith("course:"):
        return tg_course_handle_callback(course_callback)

    # CRM_TELEGRAM_INTAKE_V1
    # Intake only new private messages. Never sends outbound messages.
    try:
        from crm_telegram_intake_v1 import intake_update
        crm_intake_result = intake_update(update)
        if crm_intake_result.get("reason") == "identity_conflict":
            print("[CRM] Telegram identity conflict; intake skipped", flush=True)
    except Exception as crm_exc:
        print(
            "[CRM] Telegram intake error:",
            type(crm_exc).__name__,
            str(crm_exc)[:200],
            flush=True,
        )
    # /CRM_TELEGRAM_INTAKE_V1

    # CRM_TELEGRAM_BUSINESS_INTAKE_V1
    # Reuse the webhook secret guard above; opt-in and allowlist fail closed.
    # Business and bot identities remain separate; no outbound sends.
    if isinstance(update.get("business_message"), dict):
        try:
            from crm_telegram_intake_v1 import intake_business_update
            crm_business_result = intake_business_update(update)
            if crm_business_result.get("reason") in (
                "business_configuration_missing", "business_connection_not_allowed"
            ):
                print("[CRM] Telegram Business intake skipped:", crm_business_result["reason"], flush=True)
        except Exception as crm_business_exc:
            print("[CRM] Telegram Business intake error:",
                  type(crm_business_exc).__name__, flush=True)
        # Business updates must not fall through into bot funnel handlers.
        return {"ok": True, "crm_business_handled": bool(
            crm_business_result.get("handled", False)
        ) if "crm_business_result" in locals() else False}
    # /CRM_TELEGRAM_BUSINESS_INTAKE_V1

    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    text = str(msg.get("text") or "").strip()
    chat_id = chat.get("id")
    username = (
        chat.get("username")
        or msg.get("from", {}).get("username")
        or ""
    )

    if not chat_id:
        return {"ok": False, "error": "chat_id missing"}

    if text.startswith("/start course_"):
        start_payload = text.split(maxsplit=1)[1].strip()
        return tg_course_handle_start_payload(start_payload, str(chat_id), str(username or ""))

    if text.startswith("/start funnel_"):
        start_payload = text.split(maxsplit=1)[1].strip()
        return tg_funnel_handle_start_payload(start_payload, str(chat_id), str(username or ""))

    if text == "/start":
        return tg_funnel_send_message(chat_id, "👋 Вітаю! Бот підключено. Надішли спеціальне посилання з воронки.")

    return {"ok": True, "ignored": True, "text": text}

@app.post("/api/telegram/funnel/test-start")
def telegram_funnel_test_start(payload: dict = _TgFunnelBody(default={})):
    start_payload = str(payload.get("start_payload") or payload.get("telegram_start_payload") or "").strip()
    chat_id = str(payload.get("chat_id") or "").strip()
    username = str(payload.get("username") or "test").strip()

    if not start_payload or not chat_id:
        return {"ok": False, "error": "start_payload and chat_id required"}

    if start_payload.startswith("course_"):
        return tg_course_handle_start_payload(start_payload, chat_id, username)

    if str(start_payload).startswith("course_"):
        return tg_course_handle_start_payload(start_payload, chat_id, username)

    return tg_funnel_handle_start_payload(start_payload, chat_id, username)

@app.get("/api/telegram/funnel/status")
def telegram_funnel_status():
    return {
        "ok": True,
        "bot_token_exists": bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip()),
        "db_path": tg_funnel_db_path(),
        "webhook_endpoint": "/api/telegram/funnel/webhook",
    }

# === /TELEGRAM FUNNEL START RUNTIME V1 ===




# === IG AUTO FUNNEL DISPATCHER V1 ===
from urllib.parse import quote as _ig_funnel_quote
import re as _ig_funnel_re

def ig_funnel_now():
    return datetime.now().isoformat(timespec="seconds")

def ig_funnel_slug(x: str, max_len: int = 64):
    x = str(x or "").strip().lower()
    x = _ig_funnel_re.sub(r"[^a-z0-9а-яіїєґ_]+", "_", x, flags=_ig_funnel_re.IGNORECASE)
    x = x.strip("_")
    return (x[:max_len] or "")

def ig_funnel_render(tpl: str, ctx: dict):
    out = str(tpl or "")
    for k, v in (ctx or {}).items():
        out = out.replace("{{" + str(k) + "}}", str(v or ""))
    return out

def ig_funnel_bot_username(cfg_value=""):
    return (
        str(cfg_value or "").strip().lstrip("@")
        or os.getenv("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@")
        or os.getenv("TG_BOT_USERNAME", "").strip().lstrip("@")
        or os.getenv("BOT_USERNAME", "").strip().lstrip("@")
    )

def ig_funnel_init_tables():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS funnel_sessions_dynamic (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            source_platform TEXT DEFAULT 'instagram',
            source_user_id TEXT DEFAULT '',
            source_username TEXT DEFAULT '',
            source_message TEXT DEFAULT '',
            source_webhook_message_id INTEGER DEFAULT 0,
            funnel_key TEXT NOT NULL,
            funnel_name TEXT DEFAULT '',
            status TEXT DEFAULT 'created',
            stage TEXT DEFAULT 'created',
            telegram_chat_id TEXT DEFAULT '',
            telegram_username TEXT DEFAULT '',
            telegram_start_payload TEXT DEFAULT '',
            telegram_deeplink TEXT DEFAULT '',
            dm_text TEXT DEFAULT '',
            started_by TEXT DEFAULT 'auto',
            mode TEXT DEFAULT 'auto',
            sent_at TEXT DEFAULT '',
            error TEXT DEFAULT '',
            raw_json TEXT DEFAULT ''
        )
    """)

    con.commit()
    con.close()

def ig_funnel_get_configs():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT *
        FROM funnel_configs
        WHERE active=1
        ORDER BY priority ASC, id DESC
    """).fetchall()
    con.close()
    return [dict(r) for r in rows]

def ig_funnel_match_config(text: str):
    text_norm = str(text or "").lower().strip()

    configs = ig_funnel_get_configs()
    for cfg in configs:
        keywords = [
            k.strip().lower()
            for k in str(cfg.get("trigger_keywords") or "").split(",")
            if k.strip()
        ]
        for kw in keywords:
            if kw and kw in text_norm:
                return cfg, kw

    default_key = os.getenv("FUNNEL_AUTOSTART_DEFAULT_KEY", "").strip()
    if default_key:
        for cfg in configs:
            if str(cfg.get("funnel_key") or "") == default_key:
                return cfg, "__default__"

    return None, ""

def ig_funnel_start_payload(funnel_key: str, source_user_id: str):
    raw = f"funnel_{funnel_key}__ig_{source_user_id}"
    raw = _ig_funnel_re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    return raw[:64]

def ig_funnel_deeplink(cfg: dict, start_payload: str):
    bot = ig_funnel_bot_username(cfg.get("telegram_bot_username") or "")
    if not bot:
        return ""
    return f"https://t.me/{bot}?start={_ig_funnel_quote(start_payload)}"

def ig_funnel_default_dm():
    return (
        "🌿 Я підготувала для тебе безкоштовний простір «{{funnel_name}}».\\n\\n"
        "👇 Почни тут:\\n{{telegram_deeplink}}"
    )

def ig_send_dm_text(recipient_id: str, text: str):
    token = (
        os.getenv("IG_ACCESS_TOKEN", "").strip()
        or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
        or os.getenv("META_PAGE_ACCESS_TOKEN", "").strip()
        or os.getenv("PAGE_ACCESS_TOKEN", "").strip()
    )

    if not token:
        return {"ok": False, "error": "no IG/FB PAGE access token env"}

    api_ver = os.getenv("META_GRAPH_VERSION", "v20.0").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()

    if not ig_user_id:
        return {"ok": False, "error": "IG_USER_ID env missing"}

    url = f"https://graph.facebook.com/{api_ver}/{ig_user_id}/messages"

    payload = {
        "recipient": {"id": str(recipient_id)},
        "message": {"text": text},
        "messaging_type": "RESPONSE"
    }

    r = requests.post(
        url,
        params={"access_token": token},
        json=payload,
        timeout=30,
    )

    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}

    return {
        "ok": r.status_code < 300 and "error" not in data,
        "status_code": r.status_code,
        "response": data,
    }

def ig_funnel_create_session_and_maybe_send(sender_id: str, text: str, raw_item: dict, webhook_message_id: int = 0):
    ig_funnel_init_tables()

    cfg, matched_kw = ig_funnel_match_config(text)
    if not cfg:
        return {
            "ok": False,
            "skipped": True,
            "reason": "no_funnel_match",
            "text": text,
        }

    funnel_key = str(cfg.get("funnel_key") or "").strip()
    funnel_name = str(cfg.get("funnel_name") or funnel_key).strip()

    start_payload = ig_funnel_start_payload(funnel_key, sender_id)
    deeplink = ig_funnel_deeplink(cfg, start_payload)

    # Instagram Direct funnel does not require Telegram deeplink.
    # Telegram deeplink is optional and only used when telegram_bot_username is configured.
    ctx = {
        "funnel_key": funnel_key,
        "funnel_name": funnel_name,
        "source_user_id": sender_id,
        "source_message": text,
        "telegram_deeplink": deeplink,
        "telegram_channel_url": cfg.get("telegram_channel_url") or "",
        "target_url": cfg.get("target_url") or "",
    }

    dm_template = str(cfg.get("dm_template") or "").strip() or ig_funnel_default_dm()
    dm_text = ig_funnel_render(dm_template, ctx)

    now = ig_funnel_now()
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    existing = cur.execute("""
        SELECT *
        FROM funnel_sessions_dynamic
        WHERE source_platform='instagram'
          AND source_user_id=?
          AND funnel_key=?
          AND status NOT IN ('closed','cancelled','error')
        ORDER BY id DESC
        LIMIT 1
    """, (sender_id, funnel_key)).fetchone()

    if existing:
        session_id = existing["id"]
        con.close()
        return {
            "ok": True,
            "reused": True,
            "session_id": session_id,
            "funnel_key": funnel_key,
            "matched_kw": matched_kw,
            "telegram_deeplink": existing["telegram_deeplink"],
            "dm_text": existing["dm_text"],
        }

    cur.execute("""
        INSERT INTO funnel_sessions_dynamic (
            created_at, updated_at,
            source_platform, source_user_id, source_message, source_webhook_message_id,
            funnel_key, funnel_name, status, stage,
            telegram_start_payload, telegram_deeplink,
            dm_text, started_by, mode, raw_json
        )
        VALUES (?, ?, 'instagram', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'auto', 'auto', ?)
    """, (
        now, now,
        sender_id, text, int(webhook_message_id or 0),
        funnel_key, funnel_name,
        "created", "ig_webhook_matched",
        start_payload, deeplink,
        dm_text,
        json.dumps(raw_item or {}, ensure_ascii=False),
    ))

    session_id = cur.lastrowid
    con.commit()
    con.close()

    auto_send = os.getenv("FUNNEL_AUTO_SEND_DM", "0").strip() == "1"
    send_result = None

    if auto_send:
        send_result = ig_send_dm_text(sender_id, dm_text)

        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        if send_result.get("ok"):
            cur.execute("""
                UPDATE funnel_sessions_dynamic
                SET status='sent',
                    stage='ig_dm_sent',
                    sent_at=?,
                    updated_at=?
                WHERE id=?
            """, (now, now, session_id))
        else:
            cur.execute("""
                UPDATE funnel_sessions_dynamic
                SET status='send_error',
                    error=?,
                    updated_at=?
                WHERE id=?
            """, (json.dumps(send_result, ensure_ascii=False), now, session_id))
        con.commit()
        con.close()

    try:
        from telegram_safe_router import send_safe
        send_safe({
            "purpose": "planner_internal",
            "text": (
                "🧲 AUTO FUNNEL DISPATCH\\n"
                f"sender={sender_id}\\n"
                f"text={text}\\n"
                f"funnel={funnel_key}\\n"
                f"matched={matched_kw}\\n"
                f"session_id={session_id}\\n"
                f"auto_send={auto_send}\\n\\n"
                f"{dm_text}"
            )
        })
    except Exception as e:
        print("[IG_AUTO_FUNNEL_NOTIFY_ERROR]", repr(e), flush=True)

    return {
        "ok": True,
        "reused": False,
        "session_id": session_id,
        "funnel_key": funnel_key,
        "matched_kw": matched_kw,
        "telegram_deeplink": deeplink,
        "dm_text": dm_text,
        "auto_send": auto_send,
        "send_result": send_result,
    }

def ig_auto_funnel_dispatch_payload(payload: dict, saved_count: int = 0):
    if os.getenv("FUNNEL_AUTODISPATCH_ENABLED", "1").strip() != "1":
        return {"ok": True, "disabled": True}


    # FUNNEL_TEXT_ONLY_DEDUP_V1
    # No new stored messages means no funnel dispatch.
    if saved_count <= 0:
        return {
            "ok": True,
            "skipped": True,
            "reason": "no_new_messages"
        }

    # FUNNEL_PER_MID_DEDUP_V1
    new_mids = _ig_new_webhook_mids.get()
    results = []

    for entry in payload.get("entry") or []:
        for m in entry.get("messaging") or []:
            sender_id = str((m.get("sender") or {}).get("id") or "").strip()
            msg = m.get("message") or {}

            # Only incoming text messages may start funnels.
            # Reactions and echo messages are not funnel triggers.
            if m.get("is_echo") or msg.get("is_echo"):
                continue

            if not str(msg.get("mid") or "").strip():
                continue

            if str(msg.get('mid') or '').strip() not in new_mids:
                continue

            if not str(msg.get("text") or "").strip():
                continue

            text = (
                msg.get("text")
                or (msg.get("quick_reply") or {}).get("payload")
                or (msg.get("reaction") or {}).get("emoji")
                or (m.get("reaction") or {}).get("emoji")
                or ""
            )

            text = str(text or "").strip()

            if not sender_id:
                continue

            if not text and not os.getenv("FUNNEL_AUTOSTART_DEFAULT_KEY", "").strip():
                results.append({"ok": False, "skipped": True, "reason": "empty_text_no_default", "sender_id": sender_id})
                continue

            results.append(
                ig_funnel_create_session_and_maybe_send(
                    sender_id=sender_id,
                    text=text,
                    raw_item=m,
                    webhook_message_id=0,
                )
            )

    return {"ok": True, "saved_count": saved_count, "results": results}

@app.post("/api/funnels/runtime/auto-dispatch-test")
def ig_auto_dispatch_test(payload: dict = Body(default={})):
    sender_id = str(payload.get("sender_id") or "test_auto_1")
    text = str(payload.get("text") or "Вага")
    return ig_funnel_create_session_and_maybe_send(sender_id, text, payload, 0)

# === /IG AUTO FUNNEL DISPATCHER V1 ===


@app.get("/debug/meta-env")
def debug_meta_env():
    return {
        "FB_PAGE_ID": os.getenv("FB_PAGE_ID", ""),
        "IG_USER_ID": os.getenv("IG_USER_ID", ""),
        "IG_ACCESS_TOKEN_len": len(os.getenv("IG_ACCESS_TOKEN", "")),
        "META_GRAPH_VERSION": os.getenv("META_GRAPH_VERSION", ""),
        "has_platform_instagram_hint": True,
    }


# ===== TELEGRAM BACKUP / RESTORE API V1 =====
import json as _tg_json
import sqlite3 as _tg_sqlite3
from pathlib import Path as _tg_Path
from fastapi import Body as _tg_Body, UploadFile as _tg_UploadFile, File as _tg_File

def _telegram_db_path_v1():
    import os as _tg_os
    return _tg_os.getenv("TELEGRAM_DB_PATH", str(_tg_Path("data/telegram.sqlite")))

def _telegram_backup_conn_v1():
    db_path = _telegram_db_path_v1()
    _tg_Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con = _tg_sqlite3.connect(db_path)
    con.row_factory = _tg_sqlite3.Row
    return con

def _telegram_backup_ensure_schema_v1():
    con = _telegram_backup_conn_v1()
    try:
        con.execute("""
        CREATE TABLE IF NOT EXISTS telegram_chats (
          chat_id TEXT PRIMARY KEY,
          type TEXT,
          title TEXT,
          username TEXT,
          first_name TEXT,
          last_name TEXT,
          enabled INTEGER DEFAULT 1,
          role TEXT DEFAULT 'client_group',
          thread_id TEXT,
          parent_chat_id TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)
        con.commit()
    finally:
        con.close()

@app.get("/api/telegram/backup/export")
def telegram_backup_export_v1():
    _telegram_backup_ensure_schema_v1()
    con = _telegram_backup_conn_v1()
    try:
        chats = [dict(r) for r in con.execute("SELECT * FROM telegram_chats ORDER BY updated_at DESC, title ASC").fetchall()]
        return {
            "ok": True,
            "type": "telegram_backup_v1",
            "count": len(chats),
            "chats": chats,
        }
    finally:
        con.close()

@app.post("/api/telegram/backup/import")
async def telegram_backup_import_v1(payload: dict = _tg_Body(...)):
    _telegram_backup_ensure_schema_v1()
    chats = payload.get("chats") or payload.get("items") or []
    if isinstance(chats, dict) and isinstance(chats.get("chats"), list):
        chats = chats["chats"]
    if not isinstance(chats, list):
        return {"ok": False, "error": "backup must contain chats list"}

    con = _telegram_backup_conn_v1()
    imported = 0
    try:
        for c in chats:
            if not isinstance(c, dict): 
                continue
            chat_id = str(c.get("chat_id") or "").strip()
            if not chat_id:
                continue
            con.execute("""
            INSERT INTO telegram_chats
            (chat_id,type,title,username,first_name,last_name,enabled,role,thread_id,parent_chat_id,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,COALESCE(?,CURRENT_TIMESTAMP),CURRENT_TIMESTAMP)
            ON CONFLICT(chat_id) DO UPDATE SET
              type=excluded.type,
              title=excluded.title,
              username=excluded.username,
              first_name=excluded.first_name,
              last_name=excluded.last_name,
              enabled=excluded.enabled,
              role=excluded.role,
              thread_id=excluded.thread_id,
              parent_chat_id=excluded.parent_chat_id,
              updated_at=CURRENT_TIMESTAMP
            """, (
                chat_id,
                c.get("type") or "supergroup",
                c.get("title") or "",
                c.get("username") or "",
                c.get("first_name"),
                c.get("last_name"),
                int(c.get("enabled", 1)),
                c.get("role") or "client_group",
                c.get("thread_id"),
                c.get("parent_chat_id"),
                c.get("created_at"),
            ))
            imported += 1
        con.commit()
        return {"ok": True, "imported": imported}
    finally:
        con.close()

@app.post("/api/telegram/backup/seed_defaults")
def telegram_backup_seed_defaults_v1():
    import json
    import traceback
    from pathlib import Path

    try:
        backup_path = Path(__file__).resolve().parent / "backups" / "telegram-latest.json"
        if not backup_path.exists():
            return {"ok": False, "error": f"backup_not_found:{backup_path}"}

        payload = json.loads(backup_path.read_text(encoding="utf-8"))
        chats = payload.get("chats") or []

        con = sqlite3.connect(str(_telegram_db_path_v1()))
        try:
            cur = con.cursor()
            imported = 0

            for c in chats:
                cur.execute("""
                    INSERT OR REPLACE INTO telegram_chats (
                        chat_id, type, title, username, first_name, last_name,
                        enabled, role, thread_id, parent_chat_id, created_at, updated_at, is_topic
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now')), COALESCE(?, datetime('now')), ?)
                """, (
                    str(c.get("chat_id") or ""),
                    c.get("type") or "",
                    c.get("title") or "",
                    c.get("username") or "",
                    c.get("first_name"),
                    c.get("last_name"),
                    int(c.get("enabled", 1) or 0),
                    c.get("role") or "",
                    c.get("thread_id"),
                    c.get("parent_chat_id"),
                    c.get("created_at"),
                    c.get("updated_at"),
                    int(c.get("is_topic", 0) or 0),
                ))
                imported += 1

            con.commit()
            return {
                "ok": True,
                "imported": imported,
                "source": str(backup_path),
                "backup_count": payload.get("count"),
            }
        finally:
            con.close()

    except Exception as e:
        return {
            "ok": False,
            "error": repr(e),
            "trace": traceback.format_exc()[-2000:],
        }


@app.on_event("startup")
def _telegram_birthday_startup_init():
    try:
        init_telegram_birthday_tables()
    except Exception as e:
        print("[telegram_birthday] init error:", e)


@app.get("/api/telegram/birthday/settings")
def api_telegram_birthday_settings():
    return {"ok": True, "settings": tg_birthday_get_settings()}


@app.post("/api/telegram/birthday/settings/save")
def api_telegram_birthday_settings_save(payload: dict):
    return tg_birthday_save_settings(payload or {})


@app.get("/api/telegram/birthday/templates")
def api_telegram_birthday_templates():
    return tg_birthday_list_templates()


@app.post("/api/telegram/birthday/contact/upsert")
def api_telegram_birthday_contact_upsert(payload: dict):
    return tg_birthday_upsert_contact(payload or {})


@app.get("/api/telegram/birthday/contacts")
def api_telegram_birthday_contacts():
    return tg_birthday_list_contacts()


@app.get("/api/telegram/birthday/logs")
def api_telegram_birthday_logs(limit: int = 100):
    return tg_birthday_list_logs(limit)


@app.post("/api/telegram/birthday/run-due")
def api_telegram_birthday_run_due():
    return tg_birthday_run_sender()


@app.post("/api/telegram/birthday/test-send")
def api_telegram_birthday_test_send(payload: dict):
    chat_id = str((payload or {}).get("chat_id") or "").strip()
    if not chat_id:
        return {"ok": False, "error": "chat_id_required"}
    return tg_birthday_run_sender(force_chat_id=chat_id)


@app.post("/api/telegram/birthday/auto-run")
def api_telegram_birthday_auto_run():
    return maybe_auto_run_birthday_sender()



@app.post("/api/telegram/birthday/contacts/backup-save")
def api_telegram_birthday_contacts_backup_save():
    return export_birthday_contacts_backup()


@app.post("/api/telegram/birthday/contacts/restore")
def api_telegram_birthday_contacts_restore():
    return restore_birthday_contacts_backup()



@app.get("/api/telegram/birthday/debug")
def api_telegram_birthday_debug():
    import traceback
    try:
        settings = tg_birthday_get_settings()
        templates = tg_birthday_list_templates()
        contacts = tg_birthday_list_contacts()
        return {
            "ok": True,
            "settings": settings,
            "templates": templates,
            "contacts_count": contacts.get("count"),
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "traceback": traceback.format_exc(),
        }



@app.post("/api/telegram/birthday/send-to-contact")
def api_telegram_birthday_send_to_contact(payload: dict):
    chat_id = str((payload or {}).get("chat_id") or "").strip()
    if not chat_id:
        return {"ok": False, "error": "chat_id_required"}
    return tg_birthday_run_sender(force_chat_id=chat_id, purpose="contact")



@app.get("/api/telegram/birthday/contacts/backup-download")
def api_telegram_birthday_contacts_backup_download():
    return export_birthday_contacts_backup().get("backup")


@app.post("/api/telegram/birthday/contacts/restore-json")
def api_telegram_birthday_contacts_restore_json(payload: dict):
    return restore_birthday_contacts_from_payload(payload or {})

# === /TELEGRAM BIRTHDAY BOT MODULE ===

# COURSE_LESSON_TREE_PREVIEW_V1
# Read-only preview. No Telegram sends, token access or channel modifications.
@app.get("/api/course-lesson-tree/preview/{course_key}")
def course_lesson_tree_preview_v1(course_key: str):
    course = _course_get_project_by_key(course_key)
    if not course:
        return {"ok": False, "error": "course_not_found"}
    with _course_db() as con:
        con.row_factory = sqlite3.Row
        lessons = con.execute(
            "SELECT lesson_no, title, status FROM course_lessons "
            "WHERE course_key=? ORDER BY lesson_no", (course_key,)
        ).fetchall()
        assets = con.execute(
            "SELECT lesson_no, asset_type, COUNT(*) AS amount FROM course_assets "
            "WHERE course_key=? GROUP BY lesson_no, asset_type", (course_key,)
        ).fetchall()
        posts = con.execute(
            "SELECT lesson_no, post_type FROM course_lesson_special_posts "
            "WHERE course_key=?", (course_key,)
        ).fetchall()
        docs = []
        try:
            docs = con.execute(
                "SELECT lesson_no, COUNT(*) AS amount FROM methodology_documents "
                "WHERE course_key=? AND archived_at IS NULL GROUP BY lesson_no",
                (course_key,)
            ).fetchall()
        except sqlite3.OperationalError:
            pass  # Methodology may be in a separate database. Do not guess.
    asset_map = {}
    for row in assets:
        asset_map.setdefault(row["lesson_no"], {})[str(row["asset_type"] or "").lower()] = row["amount"]
    post_map = {}
    for row in posts:
        post_map.setdefault(row["lesson_no"], []).append(row["post_type"])
    doc_map = {row["lesson_no"]: row["amount"] for row in docs}
    result = []
    for row in lessons:
        no = row["lesson_no"]
        a = asset_map.get(no, {})
        result.append({
            "lesson_no": no, "title": row["title"], "status": row["status"],
            "stages": ["intro", "video", "practice", "methodology", "next"],
            "video_count": a.get("video", 0),
            "other_asset_types": {k: v for k, v in a.items() if k != "video"},
            "special_post_types": post_map.get(no, []),
            "methodology_count_in_course_db": doc_map.get(no, 0),
            "methodology_count_may_be_external": True,
        })
    return {"ok": True, "course_key": course_key, "lessons": result,
            "note": "Read-only preview; not a Telegram publication or delivery."}


# CRM_INSTAGRAM_OUTBOX_API_REGISTRATION_V1
from crm_instagram_outbox_api_v1 import router as crm_ig_outbox_router
app.include_router(crm_ig_outbox_router)
from crm_campaign_run_api_v1 import router as crm_campaign_run_router
app.include_router(crm_campaign_run_router)
