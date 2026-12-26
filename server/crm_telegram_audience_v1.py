"""Read-only Telegram audience for launching a saved CRM graph.

This view mirrors the current client Bot API transport's eligibility checks.
It neither creates bindings nor grants permissions or sends messages.
"""
from __future__ import annotations

import json
import os
import re


# Manual triggers are started by a separate event; these other initial nodes
# can hold a session until the existing graph worker or operator advances it.
LAUNCHABLE_INITIAL_STATES = {
    "awaiting_manual_start", "awaiting_operator_approval",
    "waiting_for_verified_inbound", "awaiting_manual_approval",
    "awaiting_operator_classification", "awaiting_continuation",
}


def _exists(db, name):
    return bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def read_telegram_audience(db, campaign_id, *, blocked_contact, saved_graph,
                           initial_status, env=None):
    """List CRM Telegram contacts with accurate, conservative launch status.

    A contact identity alone is not consent or a confirmed binding. Graph
    delivery currently supports only the client bot, not Business transport.
    Recheck eligibility at claim time using the existing delivery guards.
    """
    env = os.environ if env is None else env
    allowed = {x.strip() for x in env.get("CRM_CLIENT_ALLOWED_CHAT_IDS", "").split(",") if x.strip()}
    send = env.get("CRM_CLIENT_SEND_ENABLED") == "1"
    automatic = env.get("CRM_GRAPH_AUTO_DELIVERY_ENABLED") == "1"
    inbound = env.get("CRM_GRAPH_INBOUND_ENABLED") == "1"
    token_configured = bool(env.get("CLIENT_TELEGRAM_BOT_TOKEN", "").strip())
    runtime = {"client_send": send, "auto_delivery": automatic,
               "inbound": inbound, "client_bot_configured": token_configured,
               "allowlist_configured": bool(allowed)}
    bot_username = env.get("CRM_CLIENT_BOT_USERNAME", "DashaKarmologRegresologBV_bot").strip().lstrip("@")
    activation_url = ("https://t.me/" + bot_username
                      if re.fullmatch(r"[A-Za-z0-9_]{5,32}", bot_username) else None)

    identities = {}
    if _exists(db, "crm_identities"):
        columns = {r[1] for r in db.execute("PRAGMA table_info(crm_identities)")}
        # A username is optional in newer imports; display_name is always
        # returned and may contain a historical Telegram handle.
        username = "username" if "username" in columns else "''"
        for cid, platform, handle, external in db.execute(
            "SELECT contact_id, platform, " + username + ", external_id FROM crm_identities "
            "WHERE lower(platform) LIKE 'telegram%'"
        ):
            # Imported @handles may be displayed/opened, never used as evidence of identity.
            handle = handle or (external if re.fullmatch(r"@[A-Za-z0-9_]{5,32}", str(external)) else "")
            identities.setdefault(str(cid), []).append((str(platform), str(handle or "")))

    bindings = {}
    bot_owners = {}
    if _exists(db, "crm_telegram_bindings"):
        for cid, kind, chat, connection in db.execute(
            "SELECT contact_id,destination_kind,chat_id,business_connection_id FROM crm_telegram_bindings"
        ):
            cid, kind, chat = str(cid), str(kind), str(chat)
            if kind == "bot" and connection == "":
                bot_owners.setdefault(chat, set()).add(cid)
                bindings.setdefault(cid, set()).add((kind, chat))
            elif kind == "business":
                bindings.setdefault(cid, set()).add((kind, chat))

    sessions = {}
    if campaign_id is not None and _exists(db, "crm_campaign_graph_sessions_v1"):
        for cid, node, status, rev, graph_json in db.execute(
            "SELECT contact_id,node_id,status,revision,graph_json FROM crm_campaign_graph_sessions_v1 "
            "WHERE campaign_id=? AND channel='telegram'", (campaign_id,)
        ):
            try:
                current_graph = json.loads(graph_json) == saved_graph
            except (TypeError, ValueError):
                current_graph = False
            sessions[str(cid)] = ({"node_id": node, "status": status, "revision": rev}, current_graph)

    opted_out = set()
    if _exists(db, "crm_memory_facts"):
        opted_out = {str(r[0]) for r in db.execute(
            "SELECT DISTINCT contact_id FROM crm_memory_facts WHERE kind='opt_out'"
        )}

    ids = set(identities) | set(bindings)
    items = []
    for cid, name in db.execute("SELECT id,display_name FROM crm_contacts ORDER BY display_name,id"):
        cid = str(cid)
        if cid not in ids:
            continue
        ident = identities.get(cid, [])
        bound = bindings.get(cid, set())
        bot = {chat for kind, chat in bound if kind == "bot"}
        business = {chat for kind, chat in bound if kind == "business"}
        session, current_graph = sessions.get(cid, (None, True))
        platforms = sorted({platform for platform, _ in ident})
        handles = sorted({handle for _, handle in ident if handle})
        if bot:
            state = "bot_bound"
        elif business:
            state = "business_bound"
        elif any(x == "telegram_bot" or x.startswith("telegram_bot:") for x in platforms):
            state = "needs_binding"
        elif any(x.startswith("telegram_business") for x in platforms):
            state = "business_unbound"
        else:
            state = "needs_activation"

        reason = state
        if cid in opted_out:
            reason = "contact_opted_out"
        elif state == "business_bound":
            reason = "business_transport_unsupported"
        elif state == "bot_bound":
            chat = next(iter(bot)) if len(bot) == 1 else None
            if chat is None or bot_owners.get(chat) != {cid}:
                reason = "multiple_bindings"
            elif session and session["status"] != "awaiting_manual_start":
                reason = "existing_session"
            elif session and not current_graph:
                reason = "stale_session_graph"
            elif blocked_contact(cid):
                reason = "specialist_takeover"
            elif initial_status not in LAUNCHABLE_INITIAL_STATES:
                reason = "graph_entry_not_launchable"
            elif chat not in allowed:
                reason = "outside_allowlist"
            elif not token_configured:
                reason = "client_bot_not_configured"
            elif not (send and automatic):
                reason = "delivery_disabled"
            else:
                reason = "ready"
        # Separate historical activation evidence from campaign eligibility.
        # A bot identity is recorded by inbound intake or invitation activation.
        # A confirmed binding is stronger but is not a live reachability check.
        activation_state = ("bound" if bot else "unbound" if any(
            x == "telegram_bot" or x.startswith("telegram_bot:") for x in platforms
        ) else "not_recorded")
        items.append({"id": cid, "display_name": name or cid,
                      "platforms": platforms, "usernames": handles,
                      "binding_state": state, "bot_activation_state": activation_state,
                      "reason": reason,
                      "selectable": reason == "ready", "session": session})
    return {"items": items, "runtime": runtime, "activation_url": activation_url,
            "initial_status": initial_status, "total": len(items),
            "eligible": sum(x["selectable"] for x in items)}


def read_telegram_contact_inventory(db):
    """Read the entire Telegram contact inventory without a campaign or graph.

    Reuse the identity/binding classification; never return a campaign launch
    permission, invite token, bot token or numeric destination here.
    """
    data = read_telegram_audience(db, None, blocked_contact=lambda _: False,
                                  saved_graph=None, initial_status=None, env={})
    keys = ("id", "display_name", "platforms", "usernames",
            "binding_state", "bot_activation_state")
    items = [{**{key: item[key] for key in keys},
              "reason": ("contact_opted_out" if item["reason"] == "contact_opted_out"
                         else "inventory_only"),
              "can_prepare": False, "selectable": False, "prepare_mode": None}
             for item in data["items"]]
    return {"items": items, "total": len(items), "read_only": True, "outbound": False}
