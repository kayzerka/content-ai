"""Deterministic, side-effect-free campaign canvas compiler and transition planner.

No network calls, job creation, delivery, or automatic classification.
A caller must separately authenticate an inbound event and approve outbound copy.
"""
from collections import deque
from copy import deepcopy


class GraphContractError(ValueError):
    pass


# Single registry for compiler and future editor catalog. Only implemented
# transition kinds are exposed; unconnected adapters must not be advertised.
BLOCK_TYPES = {
    "message": {"category": "communication", "title": "Повідомлення", "min_edges": 1, "max_edges": 1, "status": "awaiting_operator_approval", "event": "approved_delivery", "approval": True, "fields": ["text"]},
    "question": {"category": "communication", "title": "Запитання", "min_edges": 1, "max_edges": 1, "status": "awaiting_operator_approval", "event": "approved_delivery", "approval": True, "fields": ["text"]},
    "wait": {"category": "logic", "title": "Очікування відповіді", "min_edges": 1, "max_edges": 1, "status": "waiting_for_verified_inbound", "event": "verified_inbound", "approval": False, "fields": []},
    "branch": {"category": "logic", "title": "Розгалуження", "min_edges": 2, "max_edges": 300, "status": "awaiting_operator_classification", "event": "operator_classification", "approval": True, "fields": []},
    "approval": {"category": "logic", "title": "Ручне погодження", "min_edges": 1, "max_edges": 1, "status": "awaiting_manual_approval", "event": "operator_approval", "approval": True, "fields": []},
    "end": {"category": "logic", "title": "Завершення", "min_edges": 0, "max_edges": 0, "status": "completed", "event": None, "approval": False, "fields": []},
}


# Business blocks are simulation-only until their trusted adapters are wired.
for kind, category, title, required in (
    ("offer", "sales", "Пропозиція продукту", "product_id"),
    ("payment", "sales", "Очікування оплати", "product_id"),
    ("enroll", "learning", "Зарахування на курс", "course_key"),
    ("course_access", "learning", "Надання доступу до курсу", "course_key"),
):
    BLOCK_TYPES[kind] = {
        "category": category, "title": title, "min_edges": 1, "max_edges": 1,
        "status": "awaiting_business_adapter", "event": "mock_business_success",
        "approval": True, "fields": [], "required_config": [required],
        "simulation_only": True,
    }


# Planning blocks use the same graph contract and simulation engine.
# No live adapter is implied by their presence in the palette.
for kind, category, title, required in (
    ("manual_trigger", "trigger", "Ручний запуск", []),
    ("telegram_trigger", "trigger", "Вхідне повідомлення Telegram", []),
    ("instagram_trigger", "trigger", "Вхідне повідомлення Instagram", []),
    ("keyword_trigger", "trigger", "Ключове слово", ["keyword"]),
    ("crm_tag", "crm", "Додати тег контакту", ["tag"]),
    ("crm_status", "crm", "Змінити статус контакту", ["status"]),
    ("crm_task", "crm", "Створити завдання", ["title"]),
    ("gift", "communication", "Надіслати подарунок", ["url"]),
    ("wayforpay_link", "sales", "Посилання на оплату WayForPay", ["product_id"]),
    ("campaign", "marketing", "Маркетингова кампанія", ["campaign_id"]),
    ("homework", "learning", "Домашнє завдання", ["title"]),
    ("google_form", "google", "Google Forms", ["url"]),
    ("google_sheet", "google", "Google Sheets", ["url"]),
    ("ai_qualify", "ai", "AI кваліфікація клієнта", ["instruction"]),
    ("delay", "logic", "Затримка", ["duration"]),
    ("audience_segment", "crm", "Вибір аудиторії", ["instruction"]),
    ("presentation", "communication", "Презентація", ["url"]),
    ("human_handoff", "specialist", "Передача діалогу спеціалісту", ["instruction"]),
    ("manual_sale", "specialist", "Особистий продаж", ["instruction"]),
    ("consultation", "specialist", "Консультація", ["instruction"]),
    ("booking", "specialist", "Бронювання зустрічі", ["url"]),
    ("ai_analysis", "ai", "AI аналіз без відповіді", ["instruction"]),
    ("ai_draft", "ai", "AI чернетка для спеціаліста", ["instruction"]),
    ("ai_dialogue", "ai", "AI діалог", ["instruction"]),
    ("instagram_story", "marketing", "Instagram Stories", ["instruction"]),
    ("campaign_link", "marketing", "Посилання кампанії", ["product_id"]),
    ("webinar", "marketing", "Вебінар", ["url"]),
    ("order", "sales", "Створення замовлення", ["product_id"]),
    ("lesson", "learning", "Відкриття уроку", ["course_key", "title"]),
    ("lesson_ready", "learning", "Перевірка готовності уроку", ["course_key", "title"]),
    ("homework_wait", "learning", "Очікування домашнього завдання", ["title"]),
    ("reminder", "communication", "Умовне нагадування", ["instruction", "duration"]),
    ("subscenario", "logic", "Вкладений сценарій", ["campaign_id"]),
):
    BLOCK_TYPES[kind] = {
        "category": category, "title": title, "min_edges": 1, "max_edges": 1,
        "status": "awaiting_business_adapter", "event": "mock_business_success",
        "approval": True, "fields": [], "required_config": required,
        "simulation_only": True,
    }


BLOCK_TYPES["manual_trigger"].update(status="awaiting_manual_start", event="manual_start",
                                     simulation_only=False)


for kind in ("human_handoff", "manual_sale"):
    BLOCK_TYPES[kind].update(status="awaiting_specialist", event="specialist_completed",
                             simulation_only=False)


BLOCK_TYPES["continuation"] = {"category":"logic","title":"Очікування продовження сценарію",
    "min_edges":1,"max_edges":1,"status":"awaiting_continuation",
    "event":"publish_continuation","approval":True,"fields":[]}


def continuation_target(old_graph, new_graph, checkpoint):
    """Only insert new nodes after a held checkpoint; preserve the old graph."""
    old, new = compile_graph(old_graph), compile_graph(new_graph)
    if old["nodes"].get(checkpoint,{}).get("kind") != "continuation":
        raise GraphContractError("continuation_checkpoint_required")
    if old["start"] != new["start"]:
        raise GraphContractError("continuation_entry_changed")
    for ident,node in old["nodes"].items():
        if new["nodes"].get(ident) != node:
            raise GraphContractError("existing_node_changed")
        if ident != checkpoint and new["outgoing"][ident] != old["outgoing"][ident]:
            raise GraphContractError("existing_edges_changed")
    target = new["outgoing"][checkpoint][0]["to"]
    if target in old["nodes"]:
        raise GraphContractError("new_continuation_required")
    # New paths must return only to the original successor, never replay old steps.
    successor = old["outgoing"][checkpoint][0]["to"]
    if old["nodes"][successor]["kind"] != "end":
        raise GraphContractError("continuation_placeholder_end_required")
    for ident in set(new["nodes"])-set(old["nodes"]):
        if any(edge["to"] in old["nodes"] and edge["to"] != successor for edge in new["outgoing"][ident]):
            raise GraphContractError("continuation_replays_existing_node")
    return target


BLOCK_TYPES["presentation"].update(status="awaiting_operator_approval",event="approved_delivery",simulation_only=False)

def delivery_document(node):
    from crm_presentation_pdf_v1 import pdf_spec
    try:
        return pdf_spec(node)
    except ValueError as exc:
        raise GraphContractError(str(exc)) from exc


def delivery_text(node):
    if node["kind"] == "presentation":
        if delivery_document(node):
            return node.get("text") or "Презентація"
        from urllib.parse import urlsplit
        url = node.get("config",{}).get("url","")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in url):
            raise GraphContractError("presentation_https_url_required")
        return (node.get("text") or "Презентація") + "\n" + url
    return node.get("text","")


def graph_readiness(graph):
    compiled = compile_graph(graph)
    blockers = [{"node_id": ident, "kind": node["kind"], "reason": "adapter_not_connected"}
                for ident, node in compiled["nodes"].items()
                if BLOCK_TYPES[node["kind"]].get("simulation_only")]
    return {"structurally_valid": True, "manual_execution_ready": not blockers,
            "automatic_execution_ready": False, "blockers": blockers}


def block_catalog():
    return deepcopy([{"kind": kind, **spec} for kind, spec in BLOCK_TYPES.items()])


def node_status(compiled, node_id):
    return BLOCK_TYPES[compiled["nodes"][node_id]["kind"]]["status"]


def compile_graph(graph):
    if not isinstance(graph, dict):
        raise GraphContractError("graph_must_be_object")
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise GraphContractError("nodes_and_edges_required")
    if not 1 <= len(nodes) <= 100 or len(edges) > 300:
        raise GraphContractError("graph_size_invalid")
    allowed = BLOCK_TYPES
    by_id = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise GraphContractError("node_must_be_object")
        ident = node.get("id")
        if not isinstance(ident, str) or not ident or ident in by_id:
            raise GraphContractError("invalid_or_duplicate_node_id")
        if not isinstance(node.get("kind"), str) or node["kind"] not in allowed:
            raise GraphContractError("unsupported_node_kind")
        if "text" in allowed[node["kind"]]["fields"] and not str(node.get("text") or "").strip():
            raise GraphContractError("message_text_required")
        config = node.get("config", {})
        if not isinstance(config, dict):
            raise GraphContractError("invalid_node_config")
        provider = config.get("ai_provider", "system")
        if provider not in ("system", "local", "deepseek", "openai", "hybrid"):
            raise GraphContractError("invalid_ai_provider")
        mode = config.get("ai_mode", "off")
        if mode not in ("off", "analysis", "draft", "hybrid", "auto"):
            raise GraphContractError("invalid_ai_mode")
        if node["kind"] in ("human_handoff", "manual_sale") and mode not in ("off", "analysis", "draft"):
            raise GraphContractError("specialist_auto_reply_forbidden")
        document = delivery_document(node) if node["kind"] == "presentation" else None
        for field in ([] if document else allowed[node["kind"]].get("required_config", [])):
            if not isinstance(config.get(field), str) or not config[field].strip():
                raise GraphContractError("required_config:" + field)
        by_id[ident] = deepcopy(node)
    # Explicit entry is opt-in; legacy campaign graphs retain their contract.
    start = graph.get("start", "campaign_0")
    if not isinstance(start, str) or start not in by_id:
        raise GraphContractError("initial_message_required")
    if "start" not in graph and by_id[start]["kind"] != "message":
        raise GraphContractError("initial_message_required")
    outgoing = {ident: [] for ident in by_id}
    for edge in edges:
        if not isinstance(edge, dict):
            raise GraphContractError("edge_must_be_object")
        src, dst = edge.get("from"), edge.get("to")
        if not isinstance(src, str) or not isinstance(dst, str) or src not in by_id or dst not in by_id:
            raise GraphContractError("dangling_edge")
        label = str(edge.get("label") or "").strip().lower()
        if any(e["label"] == label for e in outgoing[src]):
            raise GraphContractError("ambiguous_duplicate_edge_label")
        outgoing[src].append({"to": dst, "label": label})
    for ident, node in by_id.items():
        kind, links = node["kind"], outgoing[ident]
        if kind == "end" and links:
            raise GraphContractError("terminal_has_outgoing_edges")
        if BLOCK_TYPES[kind]["min_edges"] == BLOCK_TYPES[kind]["max_edges"] == 1 and len(links) != 1:
            raise GraphContractError("message_or_wait_requires_one_successor")
        if kind == "branch":
            if len(links) < 2:
                raise GraphContractError("branch_requires_alternatives")
            if any(not e["label"] for e in links):
                raise GraphContractError("branch_labels_required")
    seen, queue = set(), deque([start])
    while queue:
        ident = queue.popleft()
        if ident in seen:
            continue
        seen.add(ident)
        queue.extend(e["to"] for e in outgoing[ident])
    if seen != set(by_id):
        raise GraphContractError("unreachable_nodes")
    if not any(by_id[ident]["kind"] == "end" for ident in seen):
        raise GraphContractError("terminal_required")
    # Every reachable node must have a possible path to completion.
    terminating = {ident for ident in seen if by_id[ident]["kind"] == "end"}
    while True:
        expanded = terminating | {ident for ident, links in outgoing.items()
                                  if any(e["to"] in terminating for e in links)}
        if expanded == terminating:
            break
        terminating = expanded
    if terminating != seen:
        raise GraphContractError("node_without_terminal_path")
    return {"start": start, "nodes": by_id, "outgoing": outgoing,
            "requires_operator_approval": True, "execution_enabled": False}


def transition(compiled, node_id, event, *, approved=False, branch_label=None, simulation=False):
    """Plan the next action; never perform it.

    Only a verified inbound event may advance a wait. Branch classification
    must be explicitly supplied by an operator; ambiguous replies stay held.
    """
    node = compiled["nodes"].get(node_id)
    if node is None:
        raise GraphContractError("unknown_node")
    kind = node["kind"]
    links = compiled["outgoing"][node_id]
    if BLOCK_TYPES[kind].get("simulation_only"):
        if simulation is True and event == "mock_business_success" and approved is True:
            return {"status": "advance", "node_id": node_id, "next_node": links[0]["to"],
                    "would_execute": {"kind": kind, "config": deepcopy(node.get("config", {}))}}
        return {"status": "awaiting_business_adapter", "node_id": node_id, "next_node": None}
    if kind in ("human_handoff", "manual_sale"):
        if event == "specialist_completed" and approved is True:
            return {"status": "advance", "node_id": node_id, "next_node": links[0]["to"]}
        return {"status": "awaiting_specialist", "node_id": node_id, "next_node": None}
    if kind == "manual_trigger":
        if event == "manual_start" and approved is True:
            return {"status": "advance", "node_id": node_id, "next_node": links[0]["to"]}
        return {"status": node_status(compiled, node_id), "node_id": node_id, "next_node": None}
    if kind == "continuation":
        if simulation and approved and event == "publish_continuation":
            return {"status":"advance","node_id":node_id,"next_node":links[0]["to"]}
        return {"status":"awaiting_continuation","node_id":node_id,"next_node":None}
    if kind == "end":
        return {"status": "completed", "node_id": node_id, "next_node": None}
    if kind in ("message", "question", "presentation"):
        if event != "approved_delivery" or not approved:
            result = {"status": "awaiting_operator_approval", "node_id": node_id,
                      "text": delivery_text(node), "next_node": None}
            document = delivery_document(node)
            if document:
                result["document"] = document
            return result
        return {"status": "advance", "node_id": node_id,
                "next_node": links[0]["to"]}
    if kind == "approval":
        if event != "operator_approval" or not approved:
            return {"status": node_status(compiled, node_id), "node_id": node_id, "next_node": None}
        return {"status": "advance", "node_id": node_id, "next_node": links[0]["to"]}
    if kind == "wait":
        if event != "verified_inbound":
            return {"status": "waiting_for_verified_inbound", "node_id": node_id,
                    "next_node": None}
        return {"status": "advance", "node_id": node_id,
                "next_node": links[0]["to"]}
    if event != "operator_classification" or not approved:
        return {"status": "awaiting_operator_classification", "node_id": node_id,
                "next_node": None}
    label = str(branch_label or "").strip().lower()
    matches = [e for e in links if e["label"] == label]
    if len(matches) != 1:
        return {"status": "awaiting_operator_classification", "node_id": node_id,
                "next_node": None}
    return {"status": "advance", "node_id": node_id,
            "next_node": matches[0]["to"]}


def simulate_graph(graph, events, *, max_steps=100):
    """Replay mock events through the same transition planner, without I/O."""
    if type(max_steps) is not int or not 1 <= max_steps <= 1000:
        raise GraphContractError("invalid_step_limit")
    if not isinstance(events, list) or len(events) > 1000:
        raise GraphContractError("invalid_simulation_events")
    compiled = compile_graph(graph)
    current = compiled["start"]
    trace = []
    for item in events[:max_steps]:
        if node_status(compiled, current) == "completed":
            break
        if not isinstance(item, dict) or not isinstance(item.get("event"), str):
            raise GraphContractError("invalid_simulation_event")
        outcome = transition(compiled, current, item["event"],
                             approved=item.get("approved") is True,
                             branch_label=item.get("branch_label"), simulation=True)
        trace.append({"node_id": current, "kind": compiled["nodes"][current]["kind"],
                      "input": deepcopy(item), "outcome": outcome,
                      "external_effects": False})
        if outcome["status"] == "advance":
            current = outcome["next_node"]
    status = node_status(compiled, current)
    return {"node_id": current, "status": status, "trace": trace,
            "step_limit_reached": status != "completed" and len(trace) == max_steps,
            "simulation": True, "external_effects": False}


def compile_channel_routes(graph):
    """Compile independent channel entries without changing legacy live sessions.

    Each entry owns a reachable projection. Shared downstream nodes are allowed.
    Cross-channel dispatch is not implied by a graph edge.
    """
    if not isinstance(graph, dict):
        raise GraphContractError("graph_must_be_object")
    entries = graph.get("entries")
    if not isinstance(entries, dict) or not entries or set(entries) - {"telegram", "instagram"}:
        raise GraphContractError("invalid_channel_entries")
    nodes, edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list) or not 1 <= len(nodes) <= 100 or len(edges) > 300:
        raise GraphContractError("graph_size_invalid")
    ids = set()
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"] or node["id"] in ids:
            raise GraphContractError("invalid_or_duplicate_node_id")
        ids.add(node["id"])
    outgoing = {ident: [] for ident in ids}
    for edge in edges:
        if not isinstance(edge, dict) or not isinstance(edge.get("from"), str) or not isinstance(edge.get("to"), str) or edge["from"] not in ids or edge["to"] not in ids:
            raise GraphContractError("dangling_edge")
        outgoing[edge["from"]].append(edge["to"])
    if any(not isinstance(entry, str) or entry not in ids for entry in entries.values()):
        raise GraphContractError("invalid_channel_entry")
    if len(set(entries.values())) != len(entries):
        raise GraphContractError("duplicate_channel_entry")
    routes, covered = {}, set()
    for channel, entry in entries.items():
        entry_node = next(n for n in nodes if n["id"] == entry)
        if entry_node.get("kind") not in ("manual_trigger", channel + "_trigger"):
            raise GraphContractError("channel_entry_kind_mismatch")
        seen, queue = set(), deque([entry])
        while queue:
            ident = queue.popleft()
            if ident in seen:
                continue
            seen.add(ident)
            queue.extend(outgoing[ident])
        if (set(entries.values()) - {entry}) & seen:
            raise GraphContractError("independent_entry_reachable_from_other_channel")
        projection = {"start": entry, "nodes": [deepcopy(n) for n in nodes if n["id"] in seen],
                      "edges": [deepcopy(e) for e in edges if e["from"] in seen]}
        compile_graph(projection)
        routes[channel] = projection
        covered.update(seen)
    if covered != ids:
        raise GraphContractError("unreachable_nodes")
    return routes


def simulate_channel_routes(graph, events_by_channel):
    """Independent mock contact runs; no campaign activation or external I/O."""
    routes = compile_channel_routes(graph)
    if not isinstance(events_by_channel, dict) or set(events_by_channel) - set(routes):
        raise GraphContractError("invalid_channel_events")
    return {"routes": {channel: simulate_graph(route, events_by_channel.get(channel, []))
                       for channel, route in routes.items()},
            "simulation": True, "external_effects": False}


def test_all_routes(graph):
    """Exercise every reachable transition once per channel, including cycle edges."""
    routes = compile_channel_routes(graph) if isinstance(graph, dict) and "entries" in graph else {"default": graph}
    reports = {}
    for channel, route in routes.items():
        compiled = compile_graph(route)
        visited, covered, failures = set(), [], []
        queue = deque([compiled["start"]])
        while queue:
            ident = queue.popleft()
            if ident in visited:
                continue
            visited.add(ident)
            node = compiled["nodes"][ident]
            spec = BLOCK_TYPES[node["kind"]]
            for edge in compiled["outgoing"][ident]:
                result = transition(compiled, ident, spec["event"], approved=True,
                                    branch_label=edge["label"], simulation=True)
                item = {"from": ident, "to": edge["to"], "label": edge["label"]}
                if result["status"] == "advance" and result["next_node"] == edge["to"]:
                    covered.append(item)
                    queue.append(edge["to"])
                else:
                    failures.append(item)
        total = sum(len(edges) for edges in compiled["outgoing"].values())
        reports[channel] = {"nodes_tested": len(visited), "nodes_total": len(compiled["nodes"]),
                            "edges_tested": len(covered), "edges_total": total,
                            "covered": covered, "failures": failures,
                            "passed": len(visited) == len(compiled["nodes"]) and len(covered) == total and not failures}
    return {"routes": reports, "passed": all(r["passed"] for r in reports.values()),
            "simulation": True, "external_effects": False}
