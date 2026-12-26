"""CRM V1 admin API (opt-in router; not mounted in the running app).

Security: server-side bearer token, no user-controlled 'verified' flags, no
untrusted webhook endpoint exposed. Payment reconciliation remains manual until
WayForPay merchant sandbox signature and status verification is complete.
"""
from __future__ import annotations

import hmac
import hashlib
import time
import os
import json
import urllib.request
import urllib.error
import sqlite3
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from crm_core_v1 import connect, create_order, ingest_lead, list_contacts, set_warm_birthday
from crm_context_memory_v1 import (init as init_context_memory, add_fact as memory_add_fact,
    upsert_product as memory_upsert_product, context as memory_context,
    recommend as memory_recommend, log_recommendation)
from crm_monitoring_v1 import init_monitoring_schema, due_followups, schedule_followup
from monobank_adapter_v1 import ensure_mono_schema
from crm_telegram_bindings_v1 import (init_bindings, bind_chat, ensure_bound, read_existing_chats)
from crm_telegram_outbox_v1 import (init_outbox, create_draft, approve, cancel,
                                     claim_send, finish_send, build_telegram_payload, list_outbox)
from crm_payment_matching_v1 import (
    init_matching_schema, register_link, queue_verified_payment,
)

router = APIRouter(prefix="/api/crm", tags=["crm"])

# The CRM database is separate from Content AI's existing databases.
# Resolve environment at call time so .env loading and staging overrides work.
def _crm_db_path() -> Path:
    configured = os.getenv("CRM_DB_PATH", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parent.parent / "data" / "crm_v1.sqlite"



def _local_browser(request: Request) -> bool:
    # Both TCP peer and Host must be loopback; never authorize remote/ngrok.
    host = request.headers.get("host", "").lower()
    peer = request.client.host if request.client else ""
    valid_host = host in (
        "localhost:8000", "127.0.0.1:8000", "[::1]:8000",
        "localhost:8001", "127.0.0.1:8001", "[::1]:8001",
    )
    if not valid_host or peer not in ("127.0.0.1", "::1"):
        return False
    origin = request.headers.get("origin")
    if origin and origin.lower() != "http://" + host:
        return False
    return True


def _cookie_value(secret: str, timestamp: str) -> str:
    digest = hmac.new(secret.encode(), ("crm-local-v1:" + timestamp).encode(), hashlib.sha256).hexdigest()
    return timestamp + "." + digest


@router.post("/local-session")
def local_session(request: Request, response: Response):
    if not _local_browser(request):
        raise HTTPException(403, "Local browser only")
    if request.headers.get("x-crm-local-session") != "1":
        raise HTTPException(403, "Explicit same-origin request required")
    secret = os.getenv("CRM_ADMIN_TOKEN", "")
    if len(secret) < 32:
        raise HTTPException(503, "CRM admin access not configured")
    timestamp = str(int(time.time()))
    response.set_cookie("crm_local_session", _cookie_value(secret, timestamp),
                        httponly=True, secure=False, samesite="strict",
                        max_age=28800, path="/api/crm")
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}


def admin_auth(request: Request, authorization: Optional[str] = Header(default=None)):
    expected = os.getenv("CRM_ADMIN_TOKEN", "")
    if not expected or len(expected) < 32:
        raise HTTPException(503, "CRM admin access not configured")
    if authorization and authorization.startswith("Bearer ") and hmac.compare_digest(authorization[7:], expected):
        return
    if not _local_browser(request):
        raise HTTPException(401, "Bearer token required")
    cookie = request.cookies.get("crm_local_session", "")
    parts = cookie.split(".")
    if len(parts) != 2 or not parts[0].isdigit():
        raise HTTPException(401, "CRM local session required")
    age = time.time() - int(parts[0])
    if age < 0 or age > 28800 or not hmac.compare_digest(cookie, _cookie_value(expected, parts[0])):
        raise HTTPException(401, "CRM local session expired")
    if request.method not in ("GET", "HEAD") and request.headers.get("x-crm-local-session") != "1":
        raise HTTPException(403, "CRM write requires same-origin header")


def db_connect():
    db = connect(_crm_db_path())
    init_matching_schema(db)
    init_monitoring_schema(db)
    ensure_mono_schema(db)
    init_outbox(db)
    init_bindings(db)
    init_context_memory(db)
    return db


class LeadIn(BaseModel):
    platform: str = Field(min_length=1, max_length=64)
    external_id: str = Field(min_length=1, max_length=256)
    event_id: str = Field(min_length=1, max_length=256)
    display_name: str = Field(default="", max_length=200)
    event_type: str = Field(default="inquiry", max_length=64)


class OrderIn(BaseModel):
    product_id: Optional[str] = None
    mode: Optional[str] = None
    cohort_id: Optional[str] = None
    contact_id: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1, max_length=500)
    amount_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)


class LinkIn(BaseModel):
    provider_link_ref: str = Field(min_length=1, max_length=256)
    service_name: str = Field(min_length=1, max_length=200)
    kind: str
    contact_id: Optional[str] = None
    order_id: Optional[str] = None


class BirthdayIn(BaseModel):
    birthday: str


@router.get("/health")
def health(_: None = Depends(admin_auth)):
    return {"status": "configured", "live_payment_ingestion": False,
            "outbound_messages": os.getenv("CRM_CLIENT_SEND_ENABLED") == "1"}



@router.post("/sync/telegram-registry")
def sync_telegram_registry(_: None = Depends(admin_auth)):
    from crm_registry_sync_v1 import sync_registry
    path = os.getenv("TELEGRAM_DB_PATH", "").strip()
    if not path:
        raise HTTPException(503, "TELEGRAM_DB_PATH is not configured")
    db = db_connect()
    try:
        return sync_registry(db, path)
    except (OSError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.get("/sync/telegram-registry/status")
def telegram_registry_status(_: None = Depends(admin_auth)):
    from crm_registry_sync_v1 import registry_status
    db = db_connect()
    try:
        return registry_status(db)
    finally:
        db.close()



# crm-contact-delete-v1: manual, authenticated, fail-closed deletion.
class ContactDeleteConfirm(BaseModel):
    confirm: str
    expected_name: str


@router.post("/contacts/{contact_id}/delete-permanently")
def delete_contact_permanently(contact_id: str, item: ContactDeleteConfirm,
                               _: None = Depends(admin_auth)):
    if item.confirm != "DELETE":
        raise HTTPException(422, "confirmation_required")
    db = db_connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        contact = db.execute("SELECT display_name FROM crm_contacts WHERE id=?", (contact_id,)).fetchone()
        if contact is None:
            raise HTTPException(404, "contact_not_found")
        if contact["display_name"] != item.expected_name:
            raise HTTPException(409, "contact_name_changed_reload")
        identities = [tuple(r) for r in db.execute(
            "SELECT platform,external_id FROM crm_identities WHERE contact_id=?", (contact_id,))]
        orders = [r[0] for r in db.execute("SELECT id FROM crm_orders WHERE contact_id=?", (contact_id,))]
        # Financial settlement records require separate reconciliation, never silently erase.
        if orders:
            placeholders = ','.join('?' for _ in orders)
            if db.execute(f"SELECT 1 FROM crm_payments WHERE order_id IN ({placeholders}) LIMIT 1", orders).fetchone():
                raise HTTPException(409, "verified_payment_present_manual_review_required")
        # Preserve a minimal exclusion identity; no contact data is kept.
        db.execute("""CREATE TABLE IF NOT EXISTS crm_deleted_identity_blocks (
            platform TEXT NOT NULL, external_id TEXT NOT NULL,
            PRIMARY KEY(platform,external_id))""")
        for platform, external_id in identities:
            db.execute("INSERT OR IGNORE INTO crm_deleted_identity_blocks(platform,external_id) VALUES (?,?)",
                       (platform, external_id))
        # Discover actual schema, not guessed table names. Delete contact-owned rows.
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        owned = {}
        for table in tables:
            if table in ('crm_contacts', 'crm_deleted_identity_blocks'):
                continue
            cols = {r[1] for r in db.execute('PRAGMA table_info("' + table.replace('"','""') + '")')}
            if 'contact_id' in cols:
                owned[table] = ('contact_id', contact_id)
        # Handle order-owned rows, but refuse unknown foreign-key chains.
        if orders:
            for table in tables:
                if table in owned or table in ('crm_contacts', 'crm_orders', 'crm_deleted_identity_blocks'):
                    continue
                cols = {r[1] for r in db.execute('PRAGMA table_info("' + table.replace('"','""') + '")')}
                if 'order_id' in cols:
                    # Other data may share an order; require explicit audit for those schemas.
                    raise HTTPException(409, 'order_dependent_table_requires_review:' + table)
        # Delete child tables in dependency order using FK graph; abort if cycles or unknown links.
        remaining = set(owned)
        deleted = {}
        while remaining:
            ready = []
            for table in sorted(remaining):
                children = []
                for other in remaining:
                    if other == table: continue
                    fks = db.execute('PRAGMA foreign_key_list("' + other.replace('"','""') + '")').fetchall()
                    if any(f[2] == table for f in fks): children.append(other)
                if not children: ready.append(table)
            if not ready:
                raise HTTPException(409, 'contact_fk_cycle_requires_review')
            for table in ready:
                column, value = owned[table]
                count = db.execute('DELETE FROM "' + table.replace('"','""') + '" WHERE "' + column + '"=?', (value,)).rowcount
                deleted[table] = count
                remaining.remove(table)
        count = db.execute("DELETE FROM crm_contacts WHERE id=?", (contact_id,)).rowcount
        if count != 1:
            raise HTTPException(409, 'contact_changed')
        # If any unrecognized relation remains, foreign-key enforcement rolls back.
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise HTTPException(409, 'foreign_key_check_failed')
        db.commit()
        return {'ok': True, 'deleted_contact_id': contact_id, 'deleted_rows': deleted,
                'identity_blocks': len(identities), 'outbound_messages_sent': 0}
    except sqlite3.IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'related_records_require_review') from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

# crm-contact-edit-profiles-v1: contact-only metadata; identity keys are never editable here.
class CRMContactEditV1(BaseModel):
    display_name: str = Field(max_length=200)
    lifecycle: str
    birthday: Optional[str] = None
    notes: str = Field(default='', max_length=5000)
    tags: str = Field(default='', max_length=1000)
    expected_updated_at: str


def _crm_contact_details_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_contact_details_v1 (
      contact_id TEXT PRIMARY KEY REFERENCES crm_contacts(id),
      notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '')""")


@router.get('/contacts/{contact_id}/edit-data')
def crm_contact_edit_data_v1(contact_id: str, _: None = Depends(admin_auth)):
    db=db_connect()
    try:
        row=db.execute('SELECT id,display_name,lifecycle,birthday,updated_at FROM crm_contacts WHERE id=?',(contact_id,)).fetchone()
        if not row: raise HTTPException(404,'contact_not_found')
        # Avoid creating a table on read; older databases may lack the details table.
        has_details=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_contact_details_v1'").fetchone()
        details=db.execute('SELECT notes,tags FROM crm_contact_details_v1 WHERE contact_id=?',(contact_id,)).fetchone() if has_details else None
        identities=db.execute('SELECT platform,external_id FROM crm_identities WHERE contact_id=? ORDER BY platform',(contact_id,)).fetchall()
        links=[]
        import re
        for identity in identities:
            platform=str(identity['platform']).lower()
            external=str(identity['external_id']).strip()
            # Numeric IDs cannot be reliably opened as public profiles.
            if platform.startswith('instagram') and re.fullmatch(r'@?[A-Za-z][A-Za-z0-9._]{0,29}',external):
                links.append({'platform':'instagram','url':'https://www.instagram.com/'+external.lstrip('@')+'/'})
            elif platform.startswith('telegram') and re.fullmatch(r'@?[A-Za-z][A-Za-z0-9_]{4,31}',external):
                links.append({'platform':'telegram','url':'https://t.me/'+external.lstrip('@')})
        return {'contact':dict(row),'notes':details['notes'] if details else '',
                'tags':details['tags'] if details else '', 'links':links,
                'identity_count':len(identities)}
    finally: db.close()


@router.post('/contacts/{contact_id}/edit-data')
def crm_contact_update_v1(contact_id: str, item: CRMContactEditV1, _: None = Depends(admin_auth)):
    from datetime import datetime, timezone
    if item.lifecycle not in ('cold','warm'): raise HTTPException(422,'invalid_lifecycle')
    birthday=(item.birthday or '').strip() or None
    if birthday:
        try:
            parsed=datetime.strptime(birthday,'%Y-%m-%d')
            if parsed.strftime('%Y-%m-%d')!=birthday: raise ValueError()
        except ValueError: raise HTTPException(422,'invalid_birthday')
    if item.lifecycle=='cold' and birthday: raise HTTPException(422,'birthday_requires_warm_contact')
    db=db_connect()
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT lifecycle,updated_at FROM crm_contacts WHERE id=?',(contact_id,)).fetchone()
            if old is None: raise HTTPException(404,'contact_not_found')
            if old['updated_at']!=item.expected_updated_at: raise HTTPException(409,'contact_changed_reload')
            _crm_contact_details_schema(db)
            now=datetime.now(timezone.utc).isoformat()
            db.execute('UPDATE crm_contacts SET display_name=?,lifecycle=?,birthday=?,updated_at=? WHERE id=?',
                       (item.display_name.strip(),item.lifecycle,birthday,now,contact_id))
            db.execute('INSERT INTO crm_contact_details_v1(contact_id,notes,tags) VALUES(?,?,?) '
                       'ON CONFLICT(contact_id) DO UPDATE SET notes=excluded.notes,tags=excluded.tags',
                       (contact_id,item.notes.strip(),item.tags.strip()))
            if old['lifecycle']!=item.lifecycle:
                from uuid import uuid4
                db.execute('INSERT INTO crm_status_history(id,contact_id,old_status,new_status,reason,changed_at) VALUES(?,?,?,?,?,?)',
                           (uuid4().hex,contact_id,old['lifecycle'],item.lifecycle,'manual_operator: contact edit',now))
        return {'ok':True,'contact_id':contact_id,'updated_at':now}
    finally: db.close()


@router.get("/contacts")
def contacts(lifecycle: str = "cold", _: None = Depends(admin_auth)):
    if lifecycle not in ("cold", "warm"):
        raise HTTPException(422, "lifecycle must be cold or warm")
    db = db_connect()
    try:
        return {"items": list_contacts(db, lifecycle)}
    finally:
        db.close()


class ContactLifecycleChange(BaseModel):
    lifecycle: str
    reason: str = Field(min_length=3, max_length=500)
    expected_lifecycle: str


@router.post("/contacts/{contact_id}/lifecycle")
def change_contact_lifecycle(contact_id: str, item: ContactLifecycleChange,
                             _: None = Depends(admin_auth)):
    """Explicit operator-only status change, audited; no messages or automation."""
    if item.lifecycle not in ("cold", "warm") or item.expected_lifecycle not in ("cold", "warm"):
        raise HTTPException(422, "lifecycle must be cold or warm")
    db = db_connect()
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT lifecycle,birthday FROM crm_contacts WHERE id=?", (contact_id,)
            ).fetchone()
            if row is None:
                raise HTTPException(404, "contact_not_found")
            current = row["lifecycle"]
            if current != item.expected_lifecycle:
                raise HTTPException(409, "contact_lifecycle_changed_reload")
            if current == item.lifecycle:
                raise HTTPException(409, "contact_already_in_requested_lifecycle")
            # The existing DB constraint prohibits birthdays on cold contacts.
            # Never silently delete a birthday to satisfy that constraint.
            if item.lifecycle == "cold" and row["birthday"]:
                raise HTTPException(409, "birthday_present_cannot_move_to_cold_without_data_loss")
            from datetime import datetime, timezone
            from uuid import uuid4
            now = datetime.now(timezone.utc).isoformat()
            db.execute(
                "UPDATE crm_contacts SET lifecycle=?,updated_at=? WHERE id=?",
                (item.lifecycle, now, contact_id)
            )
            db.execute(
                "INSERT INTO crm_status_history(id,contact_id,old_status,new_status,reason,changed_at) "
                "VALUES(?,?,?,?,?,?)",
                (uuid4().hex, contact_id, current, item.lifecycle,
                 "manual_operator: " + item.reason.strip(), now)
            )
        return {"contact_id":contact_id, "old_lifecycle":current,
                "lifecycle":item.lifecycle, "manual":True,
                "outbound_messages_sent":0}
    finally:
        db.close()


@router.post("/leads")
def add_lead(item: LeadIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        return {"contact_id": ingest_lead(db, **item.model_dump())}
    finally:
        db.close()


@router.post("/orders")
def add_order(item: OrderIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        from crm_course_enrollment_v1 import create_course_order
        return {"order_id": create_course_order(db, **item.model_dump())}
    except Exception as exc:
        if isinstance(exc, (ValueError,)):
            raise HTTPException(422, str(exc)) from exc
        raise
    finally:
        db.close()


@router.post("/payment-links")
def add_payment_link(item: LinkIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        return {"link_id": register_link(
            db, provider="wayforpay", link_ref=item.provider_link_ref,
            service_name=item.service_name, kind=item.kind,
            contact_id=item.contact_id, order_id=item.order_id)}
    except (ValueError,) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.get("/payments/unmatched")
def unmatched_payments(_: None = Depends(admin_auth)):
    db = db_connect()
    try:
        rows = db.execute(
            "SELECT id,provider,provider_payment_id,provider_link_ref,"
            "amount_minor,currency,created_at FROM crm_payment_match_queue "
            "WHERE status='unmatched' ORDER BY created_at DESC LIMIT 200"
        ).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        db.close()


@router.post("/contacts/{contact_id}/birthday")
def update_birthday(contact_id: str, item: BirthdayIn,
                    _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        set_warm_birthday(db, contact_id, item.birthday)
        return {"ok": True}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


class FollowupIn(BaseModel):
    contact_id: str = Field(min_length=1, max_length=64)
    due_at: str
    reason: str = Field(min_length=1, max_length=500)


@router.get("/followups/due")
def followups_due(_: None = Depends(admin_auth)):
    db = db_connect()
    try:
        return {"items": due_followups(db)}
    finally:
        db.close()


@router.post("/followups")
def add_followup(item: FollowupIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        return {"followup_id": schedule_followup(db, **item.model_dump())}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.get("/monobank/credits")
def monobank_credits(_: None = Depends(admin_auth)):
    db = db_connect()
    try:
        rows = db.execute(
            "SELECT id,amount_minor,currency_code,description,transaction_time,"
            "classification FROM crm_mono_credits "
            "ORDER BY transaction_time DESC LIMIT 200").fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        db.close()


@router.get("/dashboard")
def dashboard():
    # HTML has no embedded secrets; API requests require bearer authentication.
    return FileResponse(
        Path(__file__).resolve().parent.parent / "static" / "crm_v1.html",
        media_type="text/html",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                 "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"},
    )



class CRMFactIn(BaseModel):
    kind: str
    value: str = Field(min_length=1,max_length=1000)
    source: str = Field(min_length=1,max_length=120)
    evidence_ref: str = Field(min_length=1,max_length=500)


@router.post("/contacts/{contact_id}/memory")
def crm_memory_add(contact_id: str, item: CRMFactIn, _: None = Depends(admin_auth)):
    db=db_connect()
    try:
        memory_add_fact(db,contact_id=contact_id,**item.model_dump())
        return {"ok":True}
    except (ValueError,sqlite3.IntegrityError) as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        db.close()


@router.get("/contacts/{contact_id}/context")
def crm_memory_get(contact_id: str, _: None = Depends(admin_auth)):
    db=db_connect()
    try:
        return memory_context(db,contact_id)
    except ValueError as exc:
        raise HTTPException(404,str(exc)) from exc
    finally:
        db.close()


class CRMProductIn(BaseModel):
    id: str = Field(min_length=1,max_length=80)
    name: str = Field(min_length=1,max_length=200)
    description: str = Field(min_length=1,max_length=1500)
    audience: str
    tags: list[str] = Field(default_factory=list)
    url: Optional[str] = None
    price_minor: Optional[int] = None
    currency: Optional[str] = None
    active: bool = True


@router.post("/products")
def crm_product_save(item: CRMProductIn, _: None = Depends(admin_auth)):
    from urllib.parse import urlparse
    if item.url:
        parsed=urlparse(item.url)
        if parsed.scheme!="https" or not parsed.netloc or parsed.username or parsed.password:
            raise HTTPException(422,"Product URL must use HTTPS")
    db=db_connect()
    try:
        memory_upsert_product(db,product_id=item.id,name=item.name,
            description=item.description,audience=item.audience,tags=item.tags,
            url=item.url,price_minor=item.price_minor,currency=item.currency,active=item.active)
        return {"ok":True}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        db.close()


@router.get("/products")
def crm_products(_: None = Depends(admin_auth)):
    db=db_connect()
    try:
        from crm_course_catalog_v1 import sync_catalog
        sync_catalog(db, Path(__file__).resolve().parent.parent / "data" / "content.db")
        rows=[dict(r) for r in db.execute("SELECT * FROM crm_products ORDER BY name")]
        for row in rows:
            row["tags"]=json.loads(row.pop("tags_json"))
        return {"items":rows}
    finally:
        db.close()


@router.get("/contacts/{contact_id}/recommendations")
def crm_recommendations(contact_id: str, _: None = Depends(admin_auth)):
    db=db_connect()
    try:
        return memory_recommend(db,contact_id)
    except ValueError as exc:
        raise HTTPException(404,str(exc)) from exc
    finally:
        db.close()


class CRMRecommendationAction(BaseModel):
    product_id: str
    status: str
    reason: str = Field(min_length=1,max_length=500)


@router.post("/contacts/{contact_id}/recommendations")
def crm_record_recommendation(contact_id: str,item:CRMRecommendationAction,
                              _: None=Depends(admin_auth)):
    db=db_connect()
    try:
        if not db.execute("SELECT 1 FROM crm_contacts WHERE id=?",(contact_id,)).fetchone():
            raise HTTPException(404,"Contact not found")
        if not db.execute("SELECT 1 FROM crm_products WHERE id=?",(item.product_id,)).fetchone():
            raise HTTPException(404,"Product not found")
        log_recommendation(db,contact_id,item.product_id,item.reason,item.status)
        return {"ok":True}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        db.close()


class TelegramDraftIn(BaseModel):
    contact_id: str = Field(min_length=1, max_length=64)
    destination_kind: str
    chat_id: str = Field(min_length=1, max_length=64)
    business_connection_id: Optional[str] = None
    message_text: str = Field(min_length=1, max_length=4096)
    operator_id: str = Field(min_length=1, max_length=128)



class CRMAIDraftIn(BaseModel):
    contact_id: str
    chat_id: str
    offer: Optional[str] = Field(default=None, max_length=1500)
    url: Optional[str] = None
    operator_id: str


@router.post("/telegram/ai-draft")
def crm_ai_draft(item: CRMAIDraftIn, _: None = Depends(admin_auth)):
    from urllib.parse import urlparse
    if item.url:
        u = urlparse(item.url)
        if u.scheme != "https" or not u.netloc or u.username or u.password:
            raise HTTPException(422, "HTTPS offer link required")
    db = db_connect()
    try:
        contact = db.execute("SELECT display_name,lifecycle FROM crm_contacts WHERE id=?", (item.contact_id,)).fetchone()
        if not contact:
            raise HTTPException(404, "Contact not found")
        ensure_bound(db, contact_id=item.contact_id, destination_kind="bot", chat_id=item.chat_id)
        customer_context=memory_context(db,item.contact_id)
        if customer_context["marketing_opt_out"]:
            raise HTTPException(403,"Contact opted out")
        recommendations=memory_recommend(db,item.contact_id)["recommendations"]
        selected=recommendations[0] if recommendations else None
        if not item.offer and not selected:
            raise HTTPException(422,"No matching catalog product; enter an offer")
        offer=item.offer or (selected["name"]+" — "+selected["description"])
        offer_url=item.url or (selected["url"] if selected and not item.offer else None)
        if offer_url:
            from urllib.parse import urlparse
            parsed=urlparse(offer_url)
            if parsed.scheme!="https" or not parsed.netloc:
                raise HTTPException(422,"Invalid offer URL")
        orders = [r["description"] for r in db.execute(
            "SELECT description FROM crm_orders WHERE contact_id=? ORDER BY created_at DESC LIMIT 5",
            (item.contact_id,)).fetchall()]
        key = os.getenv("OPENAI_API_KEY", "")
        if not key:
            raise HTTPException(503, "AI key not configured")
        try:
            from openai import OpenAI
            response = OpenAI(api_key=key, timeout=25, max_retries=0).chat.completions.create(
                model=os.getenv("CRM_AI_MODEL", "gpt-4o-mini"),
                max_tokens=500,
                messages=[
                    {"role":"system","content":(
                        "Ти CRM-редактор експертки, формуєш українські Telegram-повідомлення за "
                        "алгоритмом екологічних продажів із консультації Наталі Гладкової. "
                        "Мета: не примусити купити, а допомогти людині зрозуміти цінність і "
                        "самостійно прийняти рішення. Працюй за послідовністю: "
                        "1) проаналізуй відомі дані CRM: ім'я, сегмент, зафіксовані звернення "
                        "і продукти; не роби висновків про інтереси з відсутніх даних; "
                        "2) визнач конкретний запит лише якщо його справді зафіксовано; "
                        "3) обери один доречний наступний крок у продуктовій воронці: "
                        "корисний матеріал або мініпродукт для знайомства, вебінар чи коротка "
                        "20-хвилинна розмова, а вже потім основне навчання; "
                        "4) побудуй повідомлення: персональне привітання, короткий зв'язок із "
                        "реально відомим контекстом, користь мовою клієнта без професійного "
                        "жаргону, одна конкретна пропозиція, одне відкрите запитання наприкінці. "
                        "Приклад завершення: «Як тобі ідея ...?» замість «Якщо цікаво, напиши». "
                        "5) якщо клієнт прямо просить ціну, назви надану ціну; не приховуй її "
                        "за обов'язковим дзвінком. Дзвінок пропонуй як необов'язковий варіант, "
                        "а за потреби пропонуй переписку або голосове. "
                        "6) для холодного ліда: спочатку корисний вступ і довіра, без негайного "
                        "дорогого офера; для теплого: доречна турбота, продовження навчання, "
                        "додатковий продукт чи бонус, якщо це реально існує. "
                        "7) для колишнього клієнта можна делікатно відновити контакт і запитати "
                        "про справи, не починаючи з продажу. "
                        "8) не повторюй однакову пропозицію без нового приводу; один меседж — "
                        "одна мета і один заклик до діалогу. "
                        "Не вигадуй попередні покупки, інтереси, запити, розмови, відгуки, "
                        "ціни, знижки, результати, дедлайни чи дефіцит. "
                        "Замовлення в CRM не дорівнюють підтвердженій оплаті. "
                        "Не стверджуй медичної ефективності чи гарантованого результату. "
                        "Не включай чутливі особисті запити у повідомлення без необхідності. "
                        "Не стверджуй, що є згода на маркетинг: її перевіряє CRM окремо. "
                        "Використовуй тільки надане HTTPS-посилання. "
                        "Пиши природно, тепло, без тиску, до 800 символів. "
                        "Відповідь — тільки готовий текст повідомлення."
                    )},
                    {"role":"user","content":json.dumps({
                        "name":contact["display_name"],"segment":contact["lifecycle"],
                        "recorded_orders_not_confirmed_purchases":orders,
                        "verified_purchases":customer_context["verified_purchases"],
                        "documented_facts":customer_context["facts"][:20],
                        "previous_recommendations":customer_context["previous_recommendations"][:15],
                        "offer":offer,"url":offer_url
                    },ensure_ascii=False)}
                ])
            message = (response.choices[0].message.content or "").strip()
        except Exception as exc:
            raise HTTPException(502, "AI generation failed: " + type(exc).__name__) from exc
        if not message or len(message)>4096:
            raise HTTPException(502, "AI output invalid")
        draft_id = create_draft(db, contact_id=item.contact_id, destination_kind="bot",
                                chat_id=item.chat_id, message_text=message, created_by=item.operator_id)
        if selected and not item.offer:
            log_recommendation(db,item.contact_id,selected["product_id"],
                               "evidence tags: "+", ".join(selected["matched_evidence"]),"proposed")
        return {"id":draft_id,"message_text":message,"status":"draft","auto_send":False,"selected_product":selected["product_id"] if selected and not item.offer else None}
    finally:
        db.close()



class CRMCampaignIn(BaseModel):
    contact_id: str
    chat_id: str
    offer: str = Field(min_length=1, max_length=1500)
    url: Optional[str] = None
    interval_days: int = Field(ge=7, le=365)
    operator_id: str
    consent_evidence: str = Field(min_length=10, max_length=500)


def _campaign_schema(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS crm_ai_campaigns (
            id TEXT PRIMARY KEY, contact_id TEXT NOT NULL, chat_id TEXT NOT NULL,
            offer TEXT NOT NULL, url TEXT, interval_days INTEGER NOT NULL,
            operator_id TEXT NOT NULL, consent_evidence TEXT NOT NULL,
            next_due TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            last_draft_id TEXT, created_at TEXT NOT NULL
        )
    """)


@router.post("/campaigns")
def crm_campaign_create(item: CRMCampaignIn, _: None = Depends(admin_auth)):
    from datetime import datetime, timezone
    from uuid import uuid4
    db = db_connect()
    try:
        ensure_bound(db, contact_id=item.contact_id, destination_kind="bot", chat_id=item.chat_id)
        _campaign_schema(db)
        now = datetime.now(timezone.utc).isoformat()
        campaign_id = uuid4().hex
        with db:
            db.execute("""
                INSERT INTO crm_ai_campaigns
                (id,contact_id,chat_id,offer,url,interval_days,operator_id,
                 consent_evidence,next_due,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
            """, (campaign_id,item.contact_id,item.chat_id,item.offer,item.url,
                  item.interval_days,item.operator_id,item.consent_evidence,now,now))
        return {"id":campaign_id,"next_due":now,"auto_send":False}
    finally:
        db.close()


@router.get("/campaigns")
def crm_campaign_list(_: None = Depends(admin_auth)):
    db = db_connect()
    try:
        _campaign_schema(db)
        return {"items":[dict(r) for r in db.execute(
            "SELECT id,contact_id,chat_id,offer,url,interval_days,operator_id,"
            "next_due,enabled,last_draft_id,created_at FROM crm_ai_campaigns "
            "ORDER BY created_at DESC LIMIT 200").fetchall()]}
    finally:
        db.close()


@router.post("/campaigns/{campaign_id}/pause")
def crm_campaign_pause(campaign_id: str, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        _campaign_schema(db)
        with db:
            changed = db.execute("UPDATE crm_ai_campaigns SET enabled=0 WHERE id=?",
                                 (campaign_id,)).rowcount
        if not changed:
            raise HTTPException(404, "Campaign not found")
        return {"enabled":False}
    finally:
        db.close()


@router.post("/campaigns/run-due")
def crm_campaign_run_due(_: None = Depends(admin_auth)):
    # Manual/scheduler-triggered draft generation only. Never sends Telegram.
    from datetime import datetime, timezone, timedelta
    db = db_connect()
    try:
        _campaign_schema(db)
        now = datetime.now(timezone.utc)
        due = [dict(r) for r in db.execute(
            "SELECT * FROM crm_ai_campaigns WHERE enabled=1 AND next_due<=? "
            "ORDER BY next_due LIMIT 10", (now.isoformat(),)).fetchall()]
    finally:
        db.close()
    results = []
    for row in due:
        # Claim the due slot before AI network call; failures require explicit review.
        db = db_connect()
        try:
            _campaign_schema(db)
            next_due = (now + timedelta(days=row["interval_days"])).isoformat()
            with db:
                changed = db.execute(
                    "UPDATE crm_ai_campaigns SET next_due=? "
                    "WHERE id=? AND enabled=1 AND next_due=?",
                    (next_due,row["id"],row["next_due"])).rowcount
            if not changed:
                continue
        finally:
            db.close()
        try:
            result = crm_ai_draft(CRMAIDraftIn(
                contact_id=row["contact_id"],chat_id=row["chat_id"],
                offer=row["offer"],url=row["url"],operator_id=row["operator_id"]))
            db = db_connect()
            try:
                with db:
                    db.execute("UPDATE crm_ai_campaigns SET last_draft_id=? WHERE id=?",
                               (result["id"],row["id"]))
            finally:
                db.close()
            results.append({"campaign_id":row["id"],"draft_id":result["id"],"status":"draft"})
        except Exception as exc:
            results.append({"campaign_id":row["id"],"status":"generation_failed",
                            "error":type(exc).__name__})
    return {"items":results,"sent":0,"requires_approval":True}


class TelegramApproveIn(BaseModel):
    operator_id: str = Field(min_length=1, max_length=128)
    expected_hash: str = Field(min_length=64, max_length=64)


class TelegramOperatorIn(BaseModel):
    operator_id: str = Field(min_length=1, max_length=128)


@router.get("/telegram/outbox")
def telegram_outbox(status: Optional[str] = None, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        return {"items": list_outbox(db, status=status)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.post("/telegram/outbox")
def telegram_create_draft(item: TelegramDraftIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        # Verify contact exists. Delivery eligibility must be checked again
        # before sending, using channel-specific permission/consent evidence.
        if not db.execute("SELECT 1 FROM crm_contacts WHERE id=?",
                          (item.contact_id,)).fetchone():
            raise HTTPException(404, "Contact not found")
        ensure_bound(db, contact_id=item.contact_id, destination_kind=item.destination_kind,
                     chat_id=item.chat_id, business_connection_id=item.business_connection_id)
        return {"id": create_draft(
            db, contact_id=item.contact_id, destination_kind=item.destination_kind,
            chat_id=item.chat_id, business_connection_id=item.business_connection_id,
            message_text=item.message_text, created_by=item.operator_id)}
    except (ValueError, PermissionError) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.post("/telegram/outbox/{draft_id}/approve")
def telegram_approve(draft_id: str, item: TelegramApproveIn,
                     _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        approve(db, draft_id=draft_id, operator_id=item.operator_id,
                expected_hash=item.expected_hash)
        return {"status": "approved", "sent": False}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


@router.post("/telegram/outbox/{draft_id}/cancel")
def telegram_cancel(draft_id: str, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        cancel(db, draft_id=draft_id)
        return {"status": "cancelled"}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


@router.post("/telegram/outbox/{draft_id}/send")
def telegram_send_explicit(draft_id: str, item: TelegramOperatorIn,
                           _: None = Depends(admin_auth)):
    return _telegram_send_explicit(draft_id,item)


def _telegram_send_explicit(draft_id, item, *, before_claim=None, campaign_authorization=None):
    import http.client
    if os.getenv("CRM_CLIENT_SEND_ENABLED") != "1":
        raise HTTPException(503, "CRM client delivery disabled")
    token = os.getenv("CLIENT_TELEGRAM_BOT_TOKEN", "").strip()
    allowed = set(filter(None, (x.strip() for x in os.getenv("CRM_CLIENT_ALLOWED_CHAT_IDS", "").split(","))))
    if not token or (not allowed and campaign_authorization is None):
        raise HTTPException(503, "Client bot or allowed chat IDs not configured")
    db = db_connect()
    try:
        # Keep eligibility, binding and the outbox CAS in one write transaction.
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM crm_telegram_outbox WHERE id=?", (draft_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Draft not found")
        row = dict(row)
        if row["status"] != "approved":
            raise HTTPException(409, "Draft is not approved")
        if row["destination_kind"] != "bot":
            raise HTTPException(403, "Destination not allowed for client bot")
        if row["chat_id"] not in allowed and not (
                before_claim is not None and campaign_authorization is not None
                and campaign_authorization(db, row) is True):
            raise HTTPException(403, "Destination not allowed for client bot")
        if row["approved_by"] == item.operator_id:
            raise HTTPException(403, "Sender must differ from approver")
        ensure_bound(db, contact_id=row["contact_id"], destination_kind="bot", chat_id=row["chat_id"])
        if before_claim is not None:
            before_claim(db)
        elif row["created_by"] == "graph-operator":
            # The generic manual outbox route must also respect graph controls.
            from crm_graph_delivery_scheduler_v1 import validate_claim
            linked = db.execute("""SELECT l.campaign_id,l.contact_id,s.revision
                FROM crm_graph_telegram_drafts_v1 l JOIN crm_campaign_graph_sessions_v1 s
                ON l.campaign_id=s.campaign_id AND l.contact_id=s.contact_id
                AND l.channel=s.channel WHERE l.draft_id=? AND l.channel='telegram'""",
                (draft_id,)).fetchone()
            if not linked:
                raise HTTPException(409,"graph_delivery_draft_not_current")
            validate_claim(db,campaign_id=linked[0],contact_id=linked[1],
                revision=linked[2],draft_id=draft_id,automatic=False)
        from crm_presentation_pdf_v1 import draft_document, build_document_request
        try:
            document = draft_document(db,draft_id)
            if document:
                if row["created_by"] != "graph-operator":
                    raise ValueError("graph_document_delivery_required")
                req = build_document_request(db,token,row,document)
            else:
                req = urllib.request.Request(
                    "https://api.telegram.org/bot" + token + "/sendMessage",
                    data=json.dumps(build_telegram_payload(row)).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        claim_send(db, draft_id=draft_id, operator_id=item.operator_id)
        try:
            with urllib.request.urlopen(req, timeout=90 if document else 12) as response:
                result = json.load(response)
            sent = result.get("result") if isinstance(result, dict) and result.get("ok") is True else None
            mid = sent.get("message_id") if isinstance(sent, dict) else None
            receipt_doc = sent.get("document") if isinstance(sent, dict) else None
            if not mid or (document and (not isinstance(receipt_doc, dict)
                    or not isinstance(receipt_doc.get("file_id"), str) or not receipt_doc["file_id"])):
                finish_send(db, draft_id=draft_id, uncertain=True, error="Missing Telegram document receipt" if document else "Missing Telegram message ID")
                raise HTTPException(502, "Uncertain Telegram response; do not retry")
            finish_send(db, draft_id=draft_id, telegram_message_id=mid)
        except urllib.error.HTTPError as exc:
            finish_send(db, draft_id=draft_id, error="Telegram HTTP " + str(exc.code))
            raise HTTPException(502, "Telegram rejected request") from exc
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
            finish_send(db, draft_id=draft_id, uncertain=True, error=type(exc).__name__)
            raise HTTPException(502, "Uncertain delivery; do not retry") from exc
        internal = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        notify_chat = os.getenv("CRM_INTERNAL_NOTIFY_CHAT_ID", "").strip()
        notified = False
        if internal and notify_chat:
            notice = {"chat_id": notify_chat, "text": "CRM sent to " + row["chat_id"] + " | draft " + draft_id + " | message " + str(mid)}
            try:
                req = urllib.request.Request(
                    "https://api.telegram.org/bot" + internal + "/sendMessage",
                    data=json.dumps(notice).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=5) as response:
                    notified = bool(json.load(response).get("ok"))
            except (urllib.error.URLError, TimeoutError, ValueError):
                pass
        return {"status": "sent", "telegram_message_id": str(mid),
                "internal_notification_sent": notified}
    finally:
        db.close()

class TelegramBindingIn(BaseModel):
    contact_id: str = Field(min_length=1, max_length=64)
    destination_kind: str
    chat_id: str = Field(min_length=1, max_length=64)
    business_connection_id: str = ""
    evidence: str = Field(min_length=3, max_length=500)
    operator_id: str = Field(min_length=1, max_length=128)


@router.post("/telegram/bindings")
def telegram_bind(item: TelegramBindingIn, _: None = Depends(admin_auth)):
    db = db_connect()
    try:
        bind_chat(db, contact_id=item.contact_id,
                  destination_kind=item.destination_kind, chat_id=item.chat_id,
                  business_connection_id=item.business_connection_id,
                  evidence=item.evidence, confirmed_by=item.operator_id)
        return {"ok": True, "auto_send": False}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        db.close()


@router.get("/telegram/chats")
def telegram_existing_chats(_: None = Depends(admin_auth)):
    registry_path = os.getenv("TELEGRAM_DB_PATH", "").strip()
    if not registry_path:
        raise HTTPException(503, "Existing Telegram registry path is not configured")
    try:
        return {"items": read_existing_chats(registry_path)}
    except (OSError, ValueError, __import__("sqlite3").DatabaseError) as exc:
        raise HTTPException(503, "Existing Telegram registry is unavailable") from exc

# CRM_CAMPAIGN_WIZARD_V2
from crm_campaign_wizard_v2 import register as _register_marketing_wizard_v2
_register_marketing_wizard_v2(router, admin_auth, db_connect)

# CRM_UNIVERSAL_CAMPAIGN_WIZARD_V3
from crm_campaign_wizard_v3 import register as _register_marketing_wizard_v3
_register_marketing_wizard_v3(router, admin_auth, db_connect)

from marketing_campaign_core_v1 import register as _register_marketing_campaign_core_v1
_register_marketing_campaign_core_v1(router, admin_auth, db_connect)
from marketing_campaign_planner_v1 import register as _register_marketing_campaign_planner_v1
_register_marketing_campaign_planner_v1(router, admin_auth, db_connect)
from marketing_campaign_content_v1 import register as _register_marketing_campaign_content_v1
_register_marketing_campaign_content_v1(router, admin_auth, db_connect)
from marketing_campaign_schedule_v1 import register as _register_marketing_campaign_schedule_v1
_register_marketing_campaign_schedule_v1(router, admin_auth, db_connect)
from marketing_campaign_lifecycle_v1 import register as _register_marketing_campaign_lifecycle_v1
_register_marketing_campaign_lifecycle_v1(router, admin_auth, db_connect)
from marketing_campaign_analytics_v1 import register as _register_marketing_campaign_analytics_v1
_register_marketing_campaign_analytics_v1(router, admin_auth, db_connect)
from marketing_campaign_events_v1 import register as _register_marketing_campaign_events_v1
_register_marketing_campaign_events_v1(router, admin_auth, db_connect)
from marketing_funnel_bridge_v1 import register as _register_marketing_funnel_bridge_v1
_register_marketing_funnel_bridge_v1(router, admin_auth, db_connect)
from marketing_content_generation_v1 import register as _register_marketing_content_generation_v1
_register_marketing_content_generation_v1(router, admin_auth, db_connect)
from marketing_story_import_v1 import register as _register_marketing_story_import_v1
from marketing_media_links_v1 import register as _register_marketing_media_links_v1
_register_marketing_media_links_v1(router, admin_auth, db_connect)
_register_marketing_story_import_v1(router, admin_auth, db_connect)
from marketing_optimization_v1 import register as _register_marketing_optimization_v1
_register_marketing_optimization_v1(router, admin_auth, db_connect)
from marketing_experiments_v1 import register as _register_marketing_experiments_v1
_register_marketing_experiments_v1(router, admin_auth, db_connect)
from marketing_integration_status_v1 import register as _register_marketing_integrations_v1
_register_marketing_integrations_v1(router, admin_auth, db_connect)
from marketing_studio_cards_v1 import register as _register_marketing_studio_cards_v1
_register_marketing_studio_cards_v1(router, admin_auth, db_connect)
from marketing_ai_director_v1 import register as _register_ai_director_v1
_register_ai_director_v1(router, admin_auth, db_connect)
from marketing_campaign_preflight_v1 import register as _register_marketing_preflight_v1
_register_marketing_preflight_v1(router, admin_auth, db_connect)

# CRM_CAMPAIGN_FUNNEL_INTEGRATION_V1
from crm_campaign_funnel_integration_v1 import register as _register_campaign_funnel_v1
graph_delivery_worker_tick = _register_campaign_funnel_v1(router, admin_auth, db_connect)


@router.post("/courses/orders/{order_id}/publish-first-lesson")
def crm_publish_first_lesson(order_id: str, _: None = Depends(admin_auth)):
    from crm_course_publisher_v1 import publish_due_lesson
    db = db_connect()
    try:
        return publish_due_lesson(db, order_id)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


@router.get("/courses/overview")
def crm_courses_overview(_: None = Depends(admin_auth)):
    from crm_course_overview_v1 import overview
    db = db_connect()
    try:
        return overview(db)
    finally:
        db.close()


class CourseFormatsIn(BaseModel):
    individual_enabled: bool
    cohort_enabled: bool

@router.put("/courses/{course_key}/formats")
def crm_course_formats(course_key: str, item: CourseFormatsIn, _: None = Depends(admin_auth)):
    from crm_course_configuration_v1 import configure_formats
    db = db_connect()
    try:
        return configure_formats(db, course_key, **item.model_dump())
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


class CourseCohortIn(BaseModel):
    channel_id: str
    group_id: str | None = None
    starts_at: str
    active: bool = False

@router.post("/courses/{course_key}/cohorts")
def crm_create_course_cohort(course_key: str, item: CourseCohortIn, _: None = Depends(admin_auth)):
    from crm_course_configuration_v1 import create_cohort
    db = db_connect()
    try:
        return create_cohort(db, course_key, **item.model_dump())
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


@router.post("/courses/{course_key}/cohorts/{cohort_id}/activate")
def crm_activate_course_cohort(course_key: str, cohort_id: str, _: None = Depends(admin_auth)):
    from crm_course_configuration_v1 import activate_cohort
    db = db_connect()
    try:
        return activate_cohort(db, course_key, cohort_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


class CourseGiftIn(BaseModel):
    message_text: str

@router.put("/courses/{course_key}/gift")
def crm_course_gift(course_key: str, item: CourseGiftIn, _: None = Depends(admin_auth)):
    from crm_course_materials_v1 import configure_material
    db = db_connect()
    try:
        configure_material(db, course_key, "WELCOME_GIFT", item.message_text)
        return {"ok": True}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()


class CoursePostcourseRouteIn(BaseModel):
    segment: str
    product_id: str | None = None
    campaign_id: str

@router.put("/courses/{course_key}/postcourse-route")
def crm_course_postcourse_route(course_key: str, item: CoursePostcourseRouteIn, _: None = Depends(admin_auth)):
    from crm_course_postcourse_routes_v1 import configure_route
    db = db_connect()
    try:
        if not db.execute("SELECT 1 FROM crm_course_catalog_v1 WHERE course_key=?", (course_key,)).fetchone():
            raise ValueError("unknown course")
        configure_route(db, course_key=course_key, **item.model_dump())
        return {"ok": True}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()

class CoursePostcourseStageIn(BaseModel):
    confirm: bool = False

@router.post("/courses/orders/{order_id}/stage-postcourse")
def crm_course_stage_postcourse(order_id: str, item: CoursePostcourseStageIn, _: None = Depends(admin_auth)):
    from crm_course_postcourse_routes_v1 import stage_routed
    db = db_connect()
    try:
        return stage_routed(db, order_id, connect=db_connect, confirm=item.confirm)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        db.close()

from crm_launch_builder_v1 import register as _register_launch_builder
_register_launch_builder(router, admin_auth, db_connect)
