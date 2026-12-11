"""Projection of native manual symbolic judgment into existing expert transport.

This module supplies data only. It never grants event authority, calls a
provider, changes prompts/review, or mutates an immutable chart archive.
"""
from copy import deepcopy

PREFIX="PARAM:MODERN_EXPERT:"
J=PREFIX+"PRIMARY_JUDGMENT"
C=PREFIX+"COMPLETION"
F=PREFIX+"CANONICAL_EVIDENCE_V3"
G=PREFIX+"UNIVERSAL_ROLE_GRAPH_V1"
KEY="manual_contact_result_v1"
KIND="MANUAL_SYMBOLIC_CONTACT"
LABELS={
    "YES":"Символічні свідчення підтримують здійснення",
    "NO":"Символічні свідчення несприятливі",
    "SUPPORTING":"Є сприятливі символічні свідчення",
    "CONDITIONAL":"Є сприятливі свідчення, але вони залежать від умов",
    "CONFLICTING":"Символічні свідчення суперечливі",
    "OBSTRUCTIVE":"Є символічні свідчення перешкод",
    "INDETERMINATE":"Однозначний символічний напрямок не встановлено",
}
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера",
       "Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн","Uranus":"Уран",
       "Neptune":"Нептун","Pluto":"Плутон"}
ASPECTS={"TRINE":"трин","SEXTILE":"секстиль","SQUARE":"квадрат",
         "OPPOSITION":"опозиція","CONJUNCTION":"з’єднання"}

def answer(j):
    text=LABELS[j["status"]]
    parts=[]
    for bucket,label in (("support","підтримка"),("obstacles","перешкоди")):
        rows=[]
        for item in j.get(bucket,[]):
            pair=item.get("bodies") or []
            aspect=ASPECTS.get(item.get("aspect"))
            if len(pair)==2 and all(x in NAMES for x in pair) and aspect:
                v=" — ".join(NAMES[x] for x in pair)+", "+aspect
                if v not in rows:rows.append(v)
        if rows:parts.append(label+": "+"; ".join(rows[:3]))
    return text+(". "+("; ".join(parts))[0].upper()+("; ".join(parts))[1:] if parts else "")+". Це оцінка вибраних домів, а не підтвердження фактичної події."

def projection_rows(analysis,projection):
    if projection.get("judgment_kind")!=KIND:return {}
    if (projection.get("model")!="MODERN_10" or projection.get("status")!="MODERN_SOURCE_BOUNDED_JUDGMENT"
        or projection.get("terminal_authority") is not False
        or projection.get("event_judgment_authorized") is not False
        or projection.get("event_judgment") is not None
        or projection.get("event_prediction_certified") is not False):
        raise ValueError("Invalid manual symbolic projection authority")
    m=analysis["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]
    if (m.get("consultation_gate") or {}).get("blocked") is True:return {}
    packet=m["canonical_evidence_v3"]; graph=m["universal_role_graph_v1"]
    out={}
    for system,row in packet["systems"].items():
        local=row["synthesis"].get(KEY)
        if not local:continue
        n=m["systems"][system]["PRIMARY"]
        if (local!=row["branches"]["PRIMARY"].get(KEY)
            or local!=graph["systems"][system]["synthesis"].get(KEY)
            or local.get("pair")!=n["binding"]["pair"]
            or local.get("assessment")!=n.get("manual_pair_contact_assessment")
            or local.get("event_judgment") is not None
            or local.get("event_status")!="NOT_AUTHORIZED"
            or local.get("terminal_authority") is not False):
            raise ValueError("Manual symbolic evidence identity: "+system)
        if local.get("contact_evaluation_status")!="EVALUATED":continue
        j=local["assessment"]
        if (not isinstance(j,dict) or j.get("status") not in LABELS
            or local.get("contact_status")!=j.get("status")
            or j.get("terminal_authority") is not False or j.get("real_event_date") is not None):
            raise ValueError("Invalid manual symbolic assessment: "+system)
        out[system]={"assessment":deepcopy(j),"local":deepcopy(local),
                     "direct_count":len(n.get("direct") or [])}
    j=out.get("REGIOMONTANUS",{}).get("assessment")
    if (j is None or j!=projection.get("judgment") or j!=projection.get("symbolic_judgment")
        or j["status"]!=projection.get("symbolic_status")):
        raise ValueError("Manual primary judgment projection mismatch")
    return out

def apply_coverage(coverage,rows):
    """Keep the original event-only coverage gate, but expose local testimony."""
    if not rows:return coverage
    if not coverage or coverage.get("scope")!="SINGLE_EVENT":raise ValueError("Invalid manual symbolic coverage")
    c=deepcopy(coverage)
    for system,item in rows.items():
        b=c["systems"][system]["PRIMARY"];j=item["assessment"]
        if b["pair"]!=item["local"]["pair"]:raise ValueError("Manual completion pair mismatch")
        b.update(judgment_status=j["status"],judgment_reason=j["reason"],
                 support=deepcopy(j["support"]),obstacles=deepcopy(j["obstacles"]),
                 manual_contact_result_v1=deepcopy(item["local"]))
    # primary_status here stays the historical *event* channel, so the
    # established scoped writer route is selected rather than event writer.
    c["symbolic_status"]=rows["REGIOMONTANUS"]["assessment"]["status"]
    return c

def compact_witnesses(witnesses):
    """Retain exact native IDs, aspect, polarity and chronology.

    Long intervening-contact inventories stay in the full primary assessment
    and original archive; repeated transport views carry counts, not copies.
    """
    out=[]
    for x in witnesses:
        r={k:deepcopy(v) for k,v in x.items() if k not in ("intervening_contacts","ingress_station")}
        for key in ("intervening_contacts","ingress_station"):
            if key in x:r[key+"_count"]=len(x[key])
        out.append(r)
    return out

def compact_assessment(j):
    keys=("scope","source","authority","policy_authority","status","reason","unresolved","conditions",
          "evidence_ids","symbolic_outcome","real_event_date","terminal_authority","limitations")
    return {**{k:deepcopy(j[k]) for k in keys if k in j},
            "support":compact_witnesses(j["support"]),
            "obstacles":compact_witnesses(j["obstacles"]),
            "projection":"COMPACT_NATIVE_WITNESSES"}

def compact_local(item):
    return {**{k:deepcopy(v) for k,v in item["local"].items() if k!="assessment"},
            "assessment":compact_assessment(item["assessment"])}

def _direction(row,item,*,synthesis=False):
    """A provider-facing symbolic projection, not a rewrite of raw evidence."""
    j=item["assessment"];status=j["status"]
    row["event_policy_status"]=row.get("status")
    row["event_policy_reason"]=row.get("reason")
    row.update(status=status,reason=j["reason"],symbolic_status=status,
        judgment_kind=KIND,event_judgment=None,event_judgment_authorized=False,
        symbolic_judgment=compact_assessment(j),symbolic_support=compact_witnesses(j["support"]),
        symbolic_cautions=compact_witnesses(j["obstacles"]),manual_contact_result_v1=compact_local(item))
    if "manual_pair_contact_assessment" in row:
        row["manual_pair_contact_assessment"]=compact_assessment(j)
    if synthesis:
        row["event_policy_branch_statuses"]=deepcopy(row.get("branch_statuses"))
        row["event_policy_unresolved_branches"]=deepcopy(row.get("unresolved_branches"))
        row["branch_statuses"]={"PRIMARY":status}
        row["unresolved_branches"]=["PRIMARY"] if status=="INDETERMINATE" else []
    return row

def apply_packet(packet,rows):
    if not rows:return packet
    if not packet or packet.get("scope")!="SINGLE_EVENT":raise ValueError("Missing scoped manual packet")
    p=deepcopy(packet);facts=p["facts"];item=rows["REGIOMONTANUS"];j=item["assessment"]
    if not all(k in facts for k in (J,C,F,G)):raise ValueError("Incomplete native manual grounding")
    p["primary_status"]=j["status"];p["answer"]=answer(j)
    facts[J].update(status=j["status"],canonical_status=j["status"],
        event_policy_status="NOT_AUTHORIZED",judgment_kind=KIND,
        meaning="evaluated symbolic contact judgment for explicit houses; not an event prediction",
        symbolic_judgment=deepcopy(j),event_judgment=None,event_judgment_authorized=False,
        event_prediction_certified=False,terminal_authority=False)
    for system,it in rows.items():
        v=facts[F]["systems"][system]
        _direction(v["synthesis"],it,synthesis=True)
        _direction(v["branches"]["PRIMARY"],it)
    graph=facts[G]
    _direction(graph["synthesis"],item,synthesis=True)
    _direction(graph["branches"]["PRIMARY"],item)
    # Native witness records carry their actual IDs and polarity. Keep them
    # distinct from the event-policy registry support_ids/caution_ids.
    def witnesses(bucket):
        return [{**deepcopy(x),"code":x["rule"],"component":"PRIMARY",
                 "component_ids":["PRIMARY"],"planets":deepcopy(x.get("bodies") or [])}
                for x in compact_witnesses(j[bucket])]
    for target in (graph["synthesis"],graph["branches"]["PRIMARY"]):
        target["event_policy_support"]=deepcopy(target.get("support",[]))
        target["event_policy_cautions"]=deepcopy(target.get("cautions",[]))
        target["support"]=witnesses("support")
        target["cautions"]=witnesses("obstacles")
    for system,it in rows.items():
        if system!="REGIOMONTANUS":graph["alternative_statuses"][system]={"PRIMARY":it["assessment"]["status"]}
    completion=facts[C]
    completion["symbolic_status"]=j["status"]
    completion["symbolic_judgment"]=compact_assessment(j)
    for system,it in rows.items():
        completion["geometry_statuses"][system]["PRIMARY"]=it["assessment"]["status"]
    for row in (completion["primary_branches"]["PRIMARY"],facts[PREFIX+"SCOPED_BRANCH_0"]):
        if row.get("pair")!=item["local"]["pair"]:raise ValueError("Manual provider role mismatch")
        row.update(judgment_status=j["status"],canonical_status=j["status"],
                   symbolic_judgment=compact_assessment(j),support=compact_witnesses(j["support"]),
                   obstacles=compact_witnesses(j["obstacles"]),manual_contact_result_v1=compact_local(item))
    for section,ids in p["sections"].items():
        if section.startswith("BRANCH_") or section in ("ANSWER","ARGUMENTS","PRIORITY","SYNTHESIS","CLIENT_EXPLANATION"):
            for fid in (J,F,G):
                if fid not in ids:ids.append(fid)
    return p
