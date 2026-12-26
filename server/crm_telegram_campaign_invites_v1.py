"""Campaign-scoped, operator-approved Telegram invitations.

A personalized link is only an invitation, not a binding or permission to send.
Only a verified private /start from the intended identity can grant delivery.
No personal-account automation and no Telegram API calls in this module.
"""
import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from crm_campaign_graph_engine_v1 import compile_graph, compile_channel_routes, node_status
from crm_graph_takeover_v1 import blocked

TABLE = "crm_telegram_campaign_invites_v1"
DEFAULT_TEMPLATE = (
    "Вітаю! Це Даша Побережна. Я створила Telegram-помічника, через який можна "
    "зручно отримувати інформацію про мої послуги, навчання, корисні матеріали "
    "та актуальні пропозиції. Якщо вам цікаво залишатися зі мною на зв’язку, "
    "перейдіть за посиланням і натисніть «Старт». 💛\n\n{link}"
)
CONSENT_TEXT = (
    "Натискаючи «Старт», ви погоджуєтеся отримати повідомлення за цією "
    "пропозицією. Якщо не бажаєте — просто не активуйте запрошення. "
    "Відмовитися від маркетингових повідомлень можна командою /stop у боті."
)
INVITABLE = {"needs_activation", "needs_binding", "business_unbound",
             "business_transport_unsupported", "outside_allowlist"}


def exists(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                           (table,)).fetchone())


def now():
    return datetime.now(timezone.utc)


def graph_bytes(raw):
    return json.dumps(raw, ensure_ascii=False)


def graph_hash(raw):
    return hashlib.sha256(graph_bytes(raw).encode()).hexdigest()


def schema(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE}(
        campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE, graph_json TEXT NOT NULL,
        template TEXT NOT NULL, activation_url TEXT NOT NULL,
        status TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
        sent_at TEXT, activated_at TEXT, chat_id TEXT, consent_event TEXT,
        reason TEXT, review_name TEXT,
        PRIMARY KEY(campaign_id,contact_id))""")


def archived(db, campaign_id):
    return exists(db, "crm_constructor_archive_v1") and bool(db.execute(
        "SELECT 1 FROM crm_constructor_archive_v1 WHERE campaign_id=?", (campaign_id,)).fetchone())


def opted_out(db, contact):
    return exists(db, "crm_memory_facts") and bool(db.execute(
        "SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",
        (contact,)).fetchone())


def contact_hold(db, campaign, contact, raw):
    if not db.execute("SELECT 1 FROM crm_contacts WHERE id=?", (contact,)).fetchone():
        return "contact_not_found"
    if archived(db, campaign):
        return "campaign_archived"
    if opted_out(db, contact):
        return "contact_opted_out"
    if blocked(db, contact, "telegram"):
        return "specialist_takeover"
    if exists(db, "crm_campaign_graph_sessions_v1"):
        rows = db.execute("""SELECT campaign_id,status,revision,graph_json FROM
            crm_campaign_graph_sessions_v1 WHERE contact_id=? AND channel='telegram'""",
            (contact,)).fetchall()
        for row in rows:
            if row[0] == campaign:
                if row[1] != "awaiting_manual_start" or row[2] != 0:
                    return "existing_session"
                try:
                    if json.loads(row[3]) != raw:
                        return "stale_session_graph"
                except (TypeError, ValueError):
                    return "stale_session_graph"
            elif row[1] != "completed":
                return "another_active_scenario"
    return None


def first_delivery(compiled):
    start = compiled["start"]
    if compiled["nodes"][start]["kind"] == "manual_trigger":
        start = compiled["outgoing"][start][0]["to"]
    node = compiled["nodes"][start]
    from crm_campaign_graph_engine_v1 import delivery_text
    return (node["kind"] in ("message", "question", "presentation")
            and not node.get("attachment") and 0 < len(delivery_text(node).strip()) <= 4096)


def template_valid(template):
    return isinstance(template, str) and 20 <= len(template) <= 3000 and template.count("{link}") == 1


def invitation_view(row):
    state = row["status"]
    if state in ("prepared", "invited", "review") and row["expires_at"] <= now().isoformat():
        state = "expired"
    result = {"status": state, "created_at": row["created_at"],
              "expires_at": row["expires_at"], "sent_at": row["sent_at"],
              "activated_at": row["activated_at"], "reason": row["reason"]}
    if state in ("prepared", "invited", "review"):
        link = row["activation_url"] + "?start=crm_" + row["token"]
        result["text"] = row["template"].replace("{link}", link) + "\n\n" + CONSENT_TEXT
    if state == "review" and row["consent_event"]:
        result["review_sender"] = row["chat_id"]
        result["review_name"] = row["review_name"]
    return result


def enrich_audience(db, cid, data, raw, compiled):
    rows = {}
    if exists(db, TABLE):
        rows = {r["contact_id"]: invitation_view(r) for r in db.execute(
            f"SELECT * FROM {TABLE} WHERE campaign_id=?", (cid,))}
    data.update(graph_hash=graph_hash(raw), invitation_template=DEFAULT_TEMPLATE,
                consent_text=CONSENT_TEXT)
    launchable = first_delivery(compiled)
    for item in data["items"]:
        contact = item["id"]
        invite = rows.get(contact)
        hold = contact_hold(db, cid, contact, raw)
        if not launchable:
            hold = hold or "invitation_entry_message_required"
        if hold:
            item["reason"] = hold
            item["selectable"] = False
        item["invitation"] = invite
        item["can_prepare"] = not hold and (
            item["selectable"] or (item["reason"] in INVITABLE
            and bool(data["activation_url"]) and data["runtime"]["inbound"]
            and data["runtime"]["client_bot_configured"]))
        # An existing invitation is durable; show its actions, not a second selection.
        if invite and invite["status"] in ("prepared", "invited", "review", "activated", "opted_out"):
            item["can_prepare"] = False
        item["prepare_mode"] = ("launch" if item["selectable"] else "invite") if item["can_prepare"] else None
    data["prepare_count"] = sum(x["can_prepare"] for x in data["items"])
    data["eligible"] = sum(x["prepare_mode"] == "launch" for x in data["items"])
    return data


def prepare(db, cid, data, raw, compiled, ids, template):
    schema(db)
    selected = {i["id"]: i for i in data["items"]}
    result = []
    for contact in ids:
        item = selected.get(contact)
        if not item or not item["can_prepare"]:
            result.append({"contact_id": contact, "status": "blocked",
                           "reason": item["reason"] if item else "contact_not_found"})
            continue
        if item["prepare_mode"] == "launch":
            start_session(db, cid, contact, raw, compiled, "campaign-launch:" + secrets.token_hex(12))
            result.append({"contact_id": contact, "status": "started"})
            continue
        stamp = now()
        db.execute(f"""INSERT INTO {TABLE}(campaign_id,contact_id,token,graph_json,template,
            activation_url,status,created_at,expires_at) VALUES(?,?,?,?,?,?,'prepared',?,?)
            ON CONFLICT(campaign_id,contact_id) DO UPDATE SET
            token=excluded.token,graph_json=excluded.graph_json,template=excluded.template,
            activation_url=excluded.activation_url,status='prepared',created_at=excluded.created_at,
            expires_at=excluded.expires_at,sent_at=NULL,activated_at=NULL,chat_id=NULL,
            consent_event=NULL,reason=NULL,review_name=NULL""",
            (cid, contact, secrets.token_urlsafe(24), graph_bytes(raw), template,
             data["activation_url"], stamp.isoformat(), (stamp+timedelta(days=30)).isoformat()))
        result.append({"contact_id": contact, "status": "prepared"})
    return {"items": result, "started": sum(x["status"] == "started" for x in result),
            "prepared": sum(x["status"] == "prepared" for x in result), "outbound": False}


def start_session(db, cid, contact, raw, compiled, event_id):
    from crm_campaign_graph_sessions_v1 import _schema
    _schema(db)
    hold = contact_hold(db, cid, contact, raw)
    if hold or not first_delivery(compiled):
        raise HTTPException(409, hold or "invitation_entry_message_required")
    stamp = now().isoformat()
    raw_json = graph_bytes(raw)
    start = compiled["start"]
    existing = db.execute("""SELECT graph_json FROM crm_campaign_graph_sessions_v1
        WHERE campaign_id=? AND contact_id=? AND channel='telegram'""", (cid, contact)).fetchone()
    if existing is None:
        db.execute("INSERT INTO crm_campaign_graph_sessions_v1 VALUES(?,?,?,?,?,?,?,?)",
                   (cid, contact, "telegram", raw_json, start, node_status(compiled, start), 0, stamp))
    else:
        raw_json = existing[0]
    db.execute("""CREATE TABLE IF NOT EXISTS crm_graph_delivery_permissions_v1(
        campaign_id TEXT,contact_id TEXT,graph_hash TEXT NOT NULL,PRIMARY KEY(campaign_id,contact_id))""")
    db.execute("INSERT OR REPLACE INTO crm_graph_delivery_permissions_v1 VALUES(?,?,?)",
               (cid, contact, hashlib.sha256(raw_json.encode()).hexdigest()))
    if compiled["nodes"][start]["kind"] == "manual_trigger":
        target = compiled["outgoing"][start][0]["to"]
        db.execute("""UPDATE crm_campaign_graph_sessions_v1 SET node_id=?,status=?,revision=1,updated_at=?
            WHERE campaign_id=? AND contact_id=? AND channel='telegram'""",
            (target, node_status(compiled, target), stamp, cid, contact))
        db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES(?,?,?,?,?,?,?,?)",
                   (cid, contact, "telegram", event_id, "manual_start", start, target, stamp))


def identity_claims(db, contact, sender):
    """Match only exact Telegram numeric identities or confirmed bindings."""
    owners, expected = set(), set()
    if exists(db, "crm_identities"):
        for owner, external in db.execute("""SELECT contact_id,external_id FROM crm_identities
            WHERE (platform IN ('telegram','telegram_user','telegram_bot')
            OR platform LIKE 'telegram_business:%') AND (contact_id=? OR external_id=?)""",
            (contact, sender)):
            if not re.fullmatch(r"[1-9][0-9]{0,19}", str(external)):
                continue
            if str(external) == sender:
                owners.add(owner)
            if owner == contact:
                expected.add(str(external))
    if exists(db, "crm_telegram_bindings"):
        for owner, chat in db.execute("""SELECT contact_id,chat_id FROM crm_telegram_bindings
            WHERE (contact_id=? OR chat_id=?)""", (contact, sender)):
            if not re.fullmatch(r"[1-9][0-9]{0,19}", str(chat)):
                continue
            if str(chat) == sender:
                owners.add(owner)
            if owner == contact:
                expected.add(str(chat))
    return owners, expected


def current_graph(db, row):
    campaign = db.execute("SELECT channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",
                          (row["campaign_id"],)).fetchone()
    saved = db.execute("SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id=?",
                       (row["campaign_id"],)).fetchone()
    if not campaign or campaign[0] not in ("all", "telegram") or not saved:
        return None, None
    try:
        raw = json.loads(saved[0])
        if "entries" in raw:
            raw = compile_channel_routes(raw)["telegram"]
        if raw != json.loads(row["graph_json"]):
            return None, None
        compiled = compile_graph(raw)
        from crm_presentation_pdf_v1 import validate_graph_assets
        validate_graph_assets(db,raw)
        return raw, compiled
    except (ValueError, KeyError, TypeError):
        return None, None


def activate(db, row, sender, event_id, *, reviewed=False):
    cid, contact = row["campaign_id"], row["contact_id"]
    raw, compiled = current_graph(db, row)
    hold = contact_hold(db, cid, contact, raw) if raw is not None else "saved_graph_changed"
    if hold or not first_delivery(compiled):
        db.execute(f"UPDATE {TABLE} SET reason=? WHERE campaign_id=? AND contact_id=?",
                   (hold or "invitation_entry_message_required", cid, contact))
        return "blocked"
    owners, expected = identity_claims(db, contact, sender)
    if owners == {contact} and expected == {sender}:
        pass
    elif reviewed and not owners and not expected:
        # Explicit operator verification of the private, token-bearing start.
        pass
    else:
        return "identity_review_required"
    # No course side effects: this is an audited binding for a CRM campaign,
    # not enrollment, order provisioning or global delivery permission.
    db.execute("""CREATE TABLE IF NOT EXISTS crm_telegram_bindings(
        contact_id TEXT NOT NULL REFERENCES crm_contacts(id),destination_kind TEXT NOT NULL,
        chat_id TEXT NOT NULL,business_connection_id TEXT NOT NULL DEFAULT '',
        confirmed_by TEXT NOT NULL,evidence TEXT NOT NULL,confirmed_at TEXT NOT NULL,
        PRIMARY KEY(destination_kind,chat_id,business_connection_id),
        UNIQUE(contact_id,destination_kind,business_connection_id))""")
    existing = db.execute("""SELECT contact_id,chat_id FROM crm_telegram_bindings
        WHERE destination_kind='bot' AND business_connection_id='' AND (contact_id=? OR chat_id=?)""",
        (contact, sender)).fetchall()
    if existing and (len(existing) != 1 or tuple(existing[0]) != (contact, sender)):
        return "identity_review_required"
    if not existing:
        db.execute("""INSERT INTO crm_telegram_bindings
            (contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence,confirmed_at)
            VALUES(?,'bot',?,'',?,?,?)""",
            (contact, sender, "telegram-campaign-review" if reviewed else "telegram-campaign-start",
             event_id, now().isoformat()))
    # Intake must resolve a Business-only contact to the same contact later.
    # A verified binding plus exact sender ID is stronger than a name/username.
    if exists(db, "crm_identities"):
        bot_identity = db.execute("SELECT contact_id FROM crm_identities WHERE platform='telegram_bot' AND external_id=?",
                                  (sender,)).fetchone()
        if not bot_identity:
            db.execute("INSERT INTO crm_identities(platform,external_id,contact_id) VALUES('telegram_bot',?,?)",
                       (sender, contact))
    start_session(db, cid, contact, raw, compiled, "invitation:" + event_id)
    db.execute(f"""UPDATE {TABLE} SET status='activated',activated_at=?,chat_id=?,consent_event=?,
        reason=NULL WHERE campaign_id=? AND contact_id=?""", (now().isoformat(), sender, event_id, cid, contact))
    return "activated"


def invitation_command(text):
    return isinstance(text, str) and bool(re.match(
        r"^(?:/start(?:@[A-Za-z0-9_]+)?\s+crm_|/stop(?:@[A-Za-z0-9_]+)?\s*$)", text))


def stop_campaigns(db, sender, event_id):
    pending = 0
    if exists(db, TABLE):
        pending = db.execute(f"""UPDATE {TABLE} SET status='opted_out',reason='contact_opted_out'
            WHERE status='review' AND chat_id=? AND consent_event IS NOT NULL""", (sender,)).rowcount
    if not exists(db, "crm_telegram_bindings") or not exists(db, "crm_campaign_graph_sessions_v1"):
        return bool(pending)
    matches = db.execute("""SELECT DISTINCT b.contact_id FROM crm_telegram_bindings b
        JOIN crm_campaign_graph_sessions_v1 s ON s.contact_id=b.contact_id AND s.channel='telegram'
        WHERE b.destination_kind='bot' AND b.business_connection_id='' AND b.chat_id=?""", (sender,)).fetchall()
    if len(matches) != 1:
        return bool(pending)
    contact = matches[0][0]
    owners, expected = identity_claims(db, contact, sender)
    if owners != {contact} or expected != {sender}:
        return bool(pending)
    stamp = now().isoformat()
    db.execute("""CREATE TABLE IF NOT EXISTS crm_memory_facts(
        id TEXT PRIMARY KEY,contact_id TEXT NOT NULL,kind TEXT NOT NULL,
        value TEXT NOT NULL,source TEXT NOT NULL,evidence_ref TEXT NOT NULL,created_at TEXT NOT NULL,
        UNIQUE(contact_id,kind,value,source,evidence_ref))""")
    db.execute("""INSERT OR IGNORE INTO crm_memory_facts
        (id,contact_id,kind,value,source,evidence_ref,created_at)
        VALUES(?,?,'opt_out','telegram_marketing','telegram_bot',?,?)""",
        (secrets.token_hex(16), contact, event_id, stamp))
    if exists(db, "crm_graph_delivery_permissions_v1"):
        db.execute("DELETE FROM crm_graph_delivery_permissions_v1 WHERE contact_id=?", (contact,))
    if exists(db, TABLE):
        db.execute(f"""UPDATE {TABLE} SET status='opted_out',reason='contact_opted_out'
            WHERE contact_id=? AND status IN ('prepared','invited','review','activated')""", (contact,))
    # Hold even the manually approved graph path. A send already claimed before
    # the opt-out may finish; no subsequent visit can be claimed.
    sessions = db.execute("""SELECT campaign_id,node_id,status FROM crm_campaign_graph_sessions_v1
        WHERE contact_id=? AND channel='telegram' AND status<>'completed' AND status NOT LIKE 'paused:%'""",
        (contact,)).fetchall()
    for cid, node, state in sessions:
        db.execute("""UPDATE crm_campaign_graph_sessions_v1 SET status=?,revision=revision+1,updated_at=?
            WHERE campaign_id=? AND contact_id=? AND channel='telegram'""", ("paused:"+state, stamp, cid, contact))
        db.execute("INSERT OR IGNORE INTO crm_campaign_graph_events_v1 VALUES(?,?,?,?,?,?,?,?)",
                   (cid, contact, "telegram", "opt-out:"+event_id, "pause", node, node, stamp))
    return True


def handle_verified_start(connect, update, *, verified_by_adapter=False):
    """Recognize campaign deep links and marketing opt-out, only on verified inbound."""
    message = update.get("message") or {}
    text = message.get("text")
    if not invitation_command(text):
        return None
    stop = bool(re.fullmatch(r"/stop(?:@[A-Za-z0-9_]+)?\s*", text))
    result = {"graph_owned": True, "advanced": 0, "status": "ignored_campaign_invitation"}
    chat, user = message.get("chat") or {}, message.get("from") or {}
    sender = str(user.get("id") or "")
    match = re.fullmatch(r"/start(?:@[A-Za-z0-9_]+)?\s+crm_([A-Za-z0-9_-]{32})\s*", text)
    if (verified_by_adapter is not True or (not stop and os.getenv("CRM_GRAPH_INBOUND_ENABLED") != "1")
            or (not match and not stop) or chat.get("type") != "private" or user.get("is_bot")
            or str(chat.get("id") or "") != sender or not re.fullmatch(r"[1-9][0-9]{0,19}", sender)
            or type(update.get("update_id")) is not int or type(message.get("message_id")) is not int
            or type(message.get("date")) is not int
            or not 0 <= now().timestamp()-message["date"] < 86400):
        return result if not stop else None
    from crm_telegram_intake_v1 import excluded_ids
    if sender in excluded_ids():
        return result if not stop else None
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        event_id = "telegram:" + str(update["update_id"])
        if stop:
            handled = stop_campaigns(db, sender, event_id)
            db.commit()
            return {**result, "status": "opted_out"} if handled else None
        if not exists(db, TABLE):
            return result
        row = db.execute(f"SELECT * FROM {TABLE} WHERE token=?", (match.group(1),)).fetchone()
        if not row or row["status"] not in ("prepared", "invited", "review") or row["expires_at"] <= now().isoformat():
            return result
        if row["status"] == "review" and row["consent_event"] and row["chat_id"] != sender:
            return result
        owners, expected = identity_claims(db, row["contact_id"], sender)
        if (expected and sender not in expected) or (owners and row["contact_id"] not in owners):
            return result  # forwarded link: never reassign
        status = activate(db, row, sender, event_id)
        if status == "identity_review_required":
            # Never grant from a name, username, or token alone. The administrator
            # can compare the verified sender before authorizing a previously
            # unowned identity; conflicting known identities remain blocked.
            label = " ".join(str(user.get(k) or "") for k in ("first_name", "last_name")).strip()
            if user.get("username"):
                label += " @" + str(user["username"])
            db.execute(f"""UPDATE {TABLE} SET status='review',chat_id=?,consent_event=?,review_name=?,reason=?
                WHERE campaign_id=? AND contact_id=?""",
                (sender, event_id, label[:200], status, row["campaign_id"], row["contact_id"]))
        db.commit()
        return {**result, "status": status, "advanced": int(status == "activated")}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def invitation_action(db, cid, contact, action, body):
    if not exists(db, TABLE):
        raise HTTPException(404, "invitation_not_found")
    row = db.execute(f"SELECT * FROM {TABLE} WHERE campaign_id=? AND contact_id=?", (cid, contact)).fetchone()
    if not row:
        raise HTTPException(404, "invitation_not_found")
    state = row["status"]
    if action == "cancel" and state in ("prepared", "invited", "review"):
        db.execute(f"UPDATE {TABLE} SET status='cancelled' WHERE campaign_id=? AND contact_id=?", (cid, contact))
    elif action == "mark_sent" and state in ("prepared", "invited") and row["expires_at"] > now().isoformat():
        db.execute(f"""UPDATE {TABLE} SET status='invited',sent_at=COALESCE(sent_at,?)
            WHERE campaign_id=? AND contact_id=?""", (now().isoformat(), cid, contact))
    elif (action == "approve_identity" and state == "review" and row["expires_at"] > now().isoformat()
          and body.get("sender") == row["chat_id"] and row["consent_event"]):
        status = activate(db, row, row["chat_id"], row["consent_event"], reviewed=True)
        if status != "activated":
            raise HTTPException(409, status)
    else:
        raise HTTPException(409, "invitation_changed_or_expired")
    return invitation_view(db.execute(f"SELECT * FROM {TABLE} WHERE campaign_id=? AND contact_id=?",
                                      (cid, contact)).fetchone())


def campaign_chat_authorized(db, row, *, campaign_id, contact_id):
    """Narrow allowlist exception for this pinned graph and verified opt-in only."""
    if (not db.in_transaction or row["contact_id"] != contact_id
            or row["destination_kind"] != "bot" or not exists(db, TABLE)):
        return False
    invite = db.execute(f"""SELECT * FROM {TABLE} WHERE campaign_id=? AND contact_id=?
        AND status='activated' AND chat_id=? AND consent_event IS NOT NULL""",
        (campaign_id, contact_id, row["chat_id"])).fetchone()
    if not invite or archived(db, campaign_id) or opted_out(db, contact_id):
        return False
    session = db.execute("""SELECT graph_json FROM crm_campaign_graph_sessions_v1
        WHERE campaign_id=? AND contact_id=? AND channel='telegram'""", (campaign_id, contact_id)).fetchone()
    if not session or json.loads(session[0]) != json.loads(invite["graph_json"]):
        return False
    from crm_graph_delivery_scheduler_v1 import require_permission
    require_permission(db, campaign_id, contact_id, {"graph_json": session[0]})
    owners, expected = identity_claims(db, contact_id, row["chat_id"])
    return owners == {contact_id} and expected == {row["chat_id"]}
