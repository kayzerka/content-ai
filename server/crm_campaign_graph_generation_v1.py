"""Normalize AI draft graphs without any delivery side effects."""
from crm_campaign_graph_engine_v1 import compile_graph
import re

def normalize_generated_graph(data, channel):
    nodes, edges = data["nodes"], data["edges"]
    if not isinstance(nodes,list) or not 3 <= len(nodes) <= 30 or not isinstance(edges,list) or len(edges)>90:
        raise ValueError("generated_graph_size")
    result = {"nodes":[], "edges":[]}
    for i,n in enumerate(nodes):
        if not re.fullmatch(r"campaign_[0-9]{1,3}", n["id"]):
            raise ValueError("invalid_id")
        clean = {k:n[k] for k in ("id","kind","title","text","goal")}
        for k,limit in (("title",200),("text",4000 if channel=="telegram" else 1000),("goal",1000)):
            if not isinstance(clean[k],str) or not clean[k].strip() or len(clean[k])>limit:
                raise ValueError("invalid_"+k)
        for k in ("delay_seconds","response_timeout_seconds"):
            v=n[k]
            if type(v) is not int or not 0<=v<=604800:
                raise ValueError("invalid_timing")
            clean[k]=v if (k=="delay_seconds" and n["kind"] in ("message","question")) or (k=="response_timeout_seconds" and n["kind"]=="wait") else 0
        clean.update(x=40+(i%3)*310,y=55+(i//3)*175,attachment="",branchA="",branchB="")
        result["nodes"].append(clean)
    for e in edges:
        if any(not isinstance(e[k],str) or not e[k].strip() or len(e[k])>200 for k in ("from","to","label")) or e["from"]==e["to"]:
            raise ValueError("invalid_edge")
        result["edges"].append({k:e[k] for k in ("from","to","label")})
    compiled=compile_graph(result)
    reachable_end={n["id"] for n in result["nodes"] if n["kind"]=="end"}
    for _ in nodes:
        reachable_end.update(e["from"] for e in result["edges"] if e["to"] in reachable_end)
    if reachable_end != set(compiled["nodes"]):
        raise ValueError("no_terminal_path")
    for n in result["nodes"]:
        if n["kind"]=="wait" and compiled["nodes"][compiled["outgoing"][n["id"]][0]["to"]]["kind"]!="branch":
            raise ValueError("wait_requires_branch")
    return result
