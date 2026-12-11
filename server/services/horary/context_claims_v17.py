
"""Validate structured AI diagnostic claims against immutable per-context facts."""
import json

FAMILIES = ("domicile", "exaltation", "triplicity", "term", "face")
FOCUSES = {"RECEPTION", "GEOMETRY", "MECHANISMS"}

def claim_values(row):
    rec = row.get("reception") or {}
    return {
        "roles": [row.get(k) for k in ("subject_house","subject_planet","event_house","event_planet")],
        "directions": [[d.get("receiver"),d.get("received"),
                        *[(d.get("by_family") or {}).get(f) for f in FAMILIES]]
                       for d in rec.get("directions",[])],
        "reception_status": rec.get("status"),
        "mutual": rec.get("mutual_in_evaluated_families"),
        "direct_status": row.get("direct_status"),
        "perfection_status": row.get("perfection_status"),
        "translations": [[x.get("planet"),x.get("status")] for x in row.get("translations",[])],
        "collections": [[x.get("planet"),x.get("status")] for x in row.get("collections",[])],
    }

def canonical(value):
    # JSON comparison distinguishes booleans from integers.
    return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)

def validate_context_claims(raw, payload, cited_ids):
    if not isinstance(raw,dict): return {}
    accepted={}
    for fact in (*payload.qualifying_evidence,*payload.decisive_evidence):
        if not fact.fact_id.startswith("PARAM:CONTEXT:") or fact.fact_id not in cited_ids:
            continue
        envelope=fact.value
        row=envelope.get("value") if isinstance(envelope,dict) else None
        if not isinstance(row,dict) or envelope.get("authority")!="diagnostic":
            continue
        cid=row.get("context_id")
        if fact.fact_id!="PARAM:CONTEXT:"+str(cid):
            continue
        item=raw.get(cid)
        if not isinstance(item,dict) or type(item.get("focus")) is not str or item["focus"] not in FOCUSES:
            continue
        expected=claim_values(row)
        try:
            if canonical({k:v for k,v in item.items() if k!="focus"})!=canonical(expected):
                continue
        except (TypeError,ValueError):
            continue
        accepted[cid]={**expected,"focus":item["focus"]}
    return accepted

def coverage(rows, claims):
    expected=[r["context_id"] for r in rows]
    valid=[cid for cid in expected if cid in (claims or {})]
    return {"expected_context_ids":expected,"validated_context_ids":valid,
            "missing_or_rejected_context_ids":[cid for cid in expected if cid not in valid],
            "status":"NOT_APPLICABLE" if not expected else
                "VALIDATED" if len(valid)==len(expected) else "PARTIAL" if valid else "DETERMINISTIC_ONLY"}


# HORAR_CONTEXT_RECOVERY_V18
def context_reference_catalogue(payload):
    rows={}
    for fact in (*payload.qualifying_evidence,*payload.decisive_evidence):
        envelope=fact.value
        if not fact.fact_id.startswith("PARAM:CONTEXT:") or not isinstance(envelope,dict):
            continue
        row=envelope.get("value")
        if envelope.get("authority")!="diagnostic" or not isinstance(row,dict):
            continue
        cid=row.get("context_id")
        if fact.fact_id=="PARAM:CONTEXT:"+str(cid):
            rows[cid]={"fact_id":fact.fact_id,"values":claim_values(row)}
    return rows

def resolve_context_references(raw,payload):
    """AI selects references and focus. Engine materializes facts, never AI numbers."""
    if not isinstance(raw,dict):return {},[]
    catalogue=context_reference_catalogue(payload)
    accepted={}
    ids=[]
    for cid,item in raw.items():
        row=catalogue.get(cid)
        if not row or not isinstance(item,dict) or set(item)!={"fact_id","focus"}:
            continue
        # HORAR_CONTEXT_TRACE_V19: decode only an exact request-local alias.
        from .chart_explanation import chart_citation_tokens
        token=item["fact_id"]
        resolved=chart_citation_tokens(payload).get(token,token) if isinstance(token,str) else None
        if resolved!=row["fact_id"] or type(item["focus"]) is not str or item["focus"] not in FOCUSES:
            continue
        accepted[cid]={**row["values"],"focus":item["focus"]}
        ids.append(row["fact_id"])
    return accepted,ids


def trace_context(stage,payload,raw):
    """Metadata only: never log API secrets, question text or raw provider prose."""
    import logging
    expected=set(context_reference_catalogue(payload))
    keys=set(raw) if isinstance(raw,dict) else set()
    logging.getLogger(__name__).warning(
        "HORAR_V19_CONTEXT stage=%s expected=%s present=%s missing=%s",
        stage,sorted(expected),sorted(expected & keys),sorted(expected-keys))

def context_repair_prompt(missing):
    # Explicit JSON shape reduces ambiguity. Each example focus is allowed;
    # all factual values are still materialized by Engine.
    template={cid:{"fact_id":fid,"focus":"RECEPTION"} for cid,fid in missing.items()}
    return json.dumps({"context_references":template},ensure_ascii=False)
