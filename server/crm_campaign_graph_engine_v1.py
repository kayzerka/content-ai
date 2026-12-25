"""Deterministic, side-effect-free campaign canvas compiler and transition planner.

No network calls, job creation, delivery, or automatic classification.
A caller must separately authenticate an inbound event and approve outbound copy.
"""
from collections import deque


class GraphContractError(ValueError):
    pass


def compile_graph(graph):
    if not isinstance(graph, dict):
        raise GraphContractError("graph_must_be_object")
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise GraphContractError("nodes_and_edges_required")
    if not 1 <= len(nodes) <= 100 or len(edges) > 300:
        raise GraphContractError("graph_size_invalid")
    allowed = {"message", "question", "wait", "branch", "end"}
    by_id = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise GraphContractError("node_must_be_object")
        ident = node.get("id")
        if not isinstance(ident, str) or not ident or ident in by_id:
            raise GraphContractError("invalid_or_duplicate_node_id")
        if node.get("kind") not in allowed:
            raise GraphContractError("unsupported_node_kind")
        if node["kind"] in ("message", "question") and not str(node.get("text") or "").strip():
            raise GraphContractError("message_text_required")
        by_id[ident] = dict(node)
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
        if src not in by_id or dst not in by_id:
            raise GraphContractError("dangling_edge")
        label = str(edge.get("label") or "").strip().lower()
        if any(e["label"] == label for e in outgoing[src]):
            raise GraphContractError("ambiguous_duplicate_edge_label")
        outgoing[src].append({"to": dst, "label": label})
    for ident, node in by_id.items():
        kind, links = node["kind"], outgoing[ident]
        if kind == "end" and links:
            raise GraphContractError("terminal_has_outgoing_edges")
        if kind in ("message", "question", "wait") and len(links) != 1:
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
    return {"start": start, "nodes": by_id, "outgoing": outgoing,
            "requires_operator_approval": True, "execution_enabled": False}


def transition(compiled, node_id, event, *, approved=False, branch_label=None):
    """Plan the next action; never perform it.

    Only a verified inbound event may advance a wait. Branch classification
    must be explicitly supplied by an operator; ambiguous replies stay held.
    """
    node = compiled["nodes"].get(node_id)
    if node is None:
        raise GraphContractError("unknown_node")
    kind = node["kind"]
    links = compiled["outgoing"][node_id]
    if kind == "end":
        return {"status": "completed", "node_id": node_id, "next_node": None}
    if kind in ("message", "question"):
        if event != "approved_delivery" or not approved:
            return {"status": "awaiting_operator_approval", "node_id": node_id,
                    "text": node["text"], "next_node": None}
        return {"status": "advance", "node_id": node_id,
                "next_node": links[0]["to"]}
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
