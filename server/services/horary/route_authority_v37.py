
"""Source-scoped historical analysis, not validated real-world predictions."""
from math import isfinite
from .event_contract import CERTIFIED_EVENT_STATUSES,TERMINAL_BLOCKERS
from .integrated_doctrine_v26_v29 import relative_scale,planet_position,unit_range,accepted

VERSION="HORAR_ROUTE_AUTHORITY_V37"
SOURCE="https://direct.skyscript.co.uk/timing.html"
SPECIAL={"DEATH_TIMING","DEATH_OCCURRENCE","WAR_START","WAR_END"}
ORDINARY={"PROFIT_OR_GAIN","SUCCESS_OF_ACTION","RELATIONSHIP_UNION","ACQUISITION"}
CERTIFIED_PERFECTION={"CERTIFIED","DIRECT_PERFECTION_VERIFIED","EVENT_PERFECTS"}
SYSTEM_CERTIFIED={"LILLY":"LILLY_TIMING_CERTIFIED","FRAWLEY":"FRAWLEY_TIMING_CERTIFIED"}
ROUTES={"DIRECT_PERFECTION":"DIRECT","TRANSLATION_OF_LIGHT":"TRANSLATION","COLLECTION_OF_LIGHT":"COLLECTION"}

def num(x):return type(x) in (float,int) and isfinite(x)

def route_identity(event):
    eid=event.get("event_id")
    route=event.get("selected_perfection_route")
    raw=(event.get("timing_context") or {}).get("raw_timing_evidence") or {}
    rid=raw.get("route_id")
    if not all(isinstance(x,str) and x for x in (eid,route,rid)) or route not in ROUTES:
        return None
    return {"source_event_id":eid,"timing_event_id":"TIMING:"+eid+":"+route,
        "route_id":rid,"mechanism":ROUTES[route]}

def owned(event,row,*,require_mechanism=False):
    """Match exact canonical event and exact concrete route, not mechanism alone."""
    identity=route_identity(event)
    if not identity or not event.get("timing_eligible") or not event.get("timing_allowed"):
        return False
    if event.get("judgment_status") not in CERTIFIED_EVENT_STATUSES or event.get("perfection_status") not in CERTIFIED_PERFECTION:
        return False
    if not event.get("perfection_candidate") or event.get("timing_distance_source")!=event.get("selected_perfection_route"):
        return False
    if set(event.get("blockers") or []) & TERMINAL_BLOCKERS:return False
    if not all(row.get(k)==identity[k] for k in ("source_event_id","timing_event_id","route_id")):
        return False
    return not require_mechanism or row.get("mechanism")==identity["mechanism"]

def gate(event,answer,kind,reason):
    """Report each real gate instead of incorrectly attributing all failures
    to a proposition-level prohibition. Do not change the legacy gate result."""
    raw=(event.get("timing_context") or {}).get("raw_timing_evidence") or {}
    route=event.get("selected_perfection_route")
    scope=kind or event.get("event_type")
    checks={
        "war_end_explicit_exclusion_absent":scope!="WAR_END",
        "selected_route_present":bool(route),
        "direct_timing_route_supported":route=="DIRECT_PERFECTION",
        "raw_timing_evidence_ready":raw.get("status")=="TIMING_INPUT_READY",
        "event_judgment_certified":event.get("judgment_status") in CERTIFIED_EVENT_STATUSES,
        "perfection_certified":event.get("perfection_status") in CERTIFIED_PERFECTION,
        "route_identity_present":route_identity(event) is not None,
        "terminal_blockers_absent":not bool(set(event.get("blockers") or []) & TERMINAL_BLOCKERS)}
    failures=[]
    if not checks["war_end_explicit_exclusion_absent"]:failures.append("TERMINAL_EVENT_RULE_UNRESOLVED")
    if not route:failures.append("NO_SELECTED_PERFECTION_ROUTE")
    elif not checks["direct_timing_route_supported"]:failures.append("INDIRECT_TIMING_DOCTRINE_UNRESOLVED")
    if route and not checks["raw_timing_evidence_ready"]:failures.append("RAW_TIMING_EVIDENCE_NOT_READY")
    if not checks["event_judgment_certified"]:failures.append("EVENT_JUDGMENT_NOT_CERTIFIED")
    if not checks["perfection_certified"]:failures.append("PERFECTION_NOT_CERTIFIED")
    if route and not checks["route_identity_present"]:failures.append("EXACT_ROUTE_IDENTITY_MISSING")
    if not checks["terminal_blockers_absent"]:failures.append("TERMINAL_BLOCKER_PRESENT")
    if event.get("timing_eligible") and answer.get("status")!="TIMING_CERTIFIED":
        failures.append("CANONICAL_SYMBOLIC_UNIT_OR_INTENT_NOT_CERTIFIED")
    return {"schema_version":"HORAR_TIMING_ADMISSION_V33","legacy_reason":reason,
        "event_type":event.get("event_type"),"scope":scope,
        "checks":checks,"blocking_reasons":failures,"raw_status":raw.get("status"),
        "raw_reason_codes":raw.get("reason_codes") or [],
        "event_eligible":event.get("timing_eligible") is True,"answer_status":answer.get("status"),
        "identity":route_identity(event),"authority_changed":False,
        "category_prohibition_inferred":False}

def author_review(chart,event,answer,system_results,*,kind,proposition,intent,frawley_inputs=(),lilly_inputs=()):
    """V34: evaluate input readiness separately from the generic UNIT_CERTIFIED
    gate. The source-specific resolvers already run in the adapter; this
    projection exposes only results owned by the admitted concrete route.
    Never choose a unit from the question automatically."""
    base={"schema_version":"HORAR_AUTHOR_TIMING_V34","source":SOURCE,
        "proposition_type":proposition,"intent":intent,"route_identity":route_identity(event),
        "canonical_answer_status":answer.get("status"),"authors":{},
        "calendar_window_created":False,"event_authority_changed":False}
    if kind in SPECIAL:
        return {**base,"status":"SPECIAL_EVENT_RULE_NOT_EXTENDED"}
    if intent not in {"WHEN","TIME_UNTIL"}:
        return {**base,"status":"INTENT_OUTSIDE_DIRECT_SCOPE"}
    identity=base["route_identity"]
    if not identity or not owned(event,identity,require_mechanism=True):
        return {**base,"status":"EVENT_ROUTE_NOT_ADMITTED"}
    if identity["mechanism"]!="DIRECT":
        return {**base,"status":"INDIRECT_AUTHOR_TIMING_UNRESOLVED"}
    rid=identity["route_id"]
    raw=(event.get("timing_context") or {}).get("raw_timing_evidence") or {}
    if raw.get("status")!="TIMING_INPUT_READY":
        return {**base,"status":"RAW_TIMING_EVIDENCE_NOT_READY"}
    for system in ("LILLY","FRAWLEY"):
        records=[r for r in (system_results or {}).get(system.lower()) or []
                 if owned(event,r,require_mechanism=True)]
        cert=[r for r in records if r.get("status")==SYSTEM_CERTIFIED[system]]
        base["authors"][system]={"owned_statuses":[r.get("status") for r in records],
             "certified_author_result_present":len(cert)==1,
             "duplicate_certified_results":len(cert)>1,
             "status":"OWNED_AUTHOR_RESULT_AVAILABLE" if len(cert)==1 else
                "MULTIPLE_AUTHOR_RESULTS_REQUIRE_REVIEW" if len(cert)>1 else "AUTHOR_INPUT_OR_RULE_REQUIRED"}
    li=[x for x in lilly_inputs if x.get("route_id")==rid and accepted(x)]
    base["authors"]["LILLY"]["accepted_route_judgment_count"]=len(li)
    base["authors"]["LILLY"]["chapter_context"]=proposition if proposition in ORDINARY else "UNRESOLVED"
    fi=[x for x in frawley_inputs if x.get("route_id")==rid]
    f=fi[0] if len(fi)==1 else {}
    p=raw.get("applying_planet") or (raw.get("application_ownership") or {}).get("applicant")
    pair=[raw.get("querent"),raw.get("quesited")]
    explicit=f.get("applying_planet") if accepted(f,"applying_planet_source","applying_planet_accepted") else None
    if p is None:p=explicit
    pos=planet_position(chart,p) if p in pair and p is not None else None
    b=base["authors"]["FRAWLEY"]
    b["accepted_applicant_matches"]=bool(explicit and explicit==p and pos)
    b["accepted_unit_range"]=unit_range(f.get("candidate_unit_range"))
    vol=f.get("volition") or {}
    b["accepted_volition"]=vol.get("state") if accepted(vol) else None
    if pos:
        b["applicant_position"]=pos
        b["relative_scales"]={x:relative_scale(pos["sign"],pos["house"],x)
                              for x in ("NATURAL_UNFOLDING","WILLING_AND_ABLE")}
    b["absolute_unit_inferred"]=False
    return {**base,"status":"ADMITTED_DIRECT_ROUTE_AUTHOR_REVIEW"}

def contact_motion(rows):
    """V35: explain local ownership at exact contacts. Signed angular rates
    separate relative approach/escape from the absolute speed ordering.
    No reception threshold or automatic prohibition is introduced."""
    out=[]
    for r in rows:
        a,b=r["pair"]
        s=r.get("speeds") or {}
        v,w=s.get(a),s.get(b)
        if not num(v) or not num(w):continue
        rel=v-w
        out.append({"pair":[a,b],"aspect":r["aspect"],"astronomical_offset_days":round(r["t"],9),
            "signed_speeds_deg_per_day":{a:v,b:w},
            # HORAR_WAR_SETTLEMENT_V38: preserve verified contact longitudes for reception at exactness.
            "exact_longitudes_deg":dict(r.get("longitudes") or {}),
            "relative_speed_deg_per_day":rel,
            "root_geometry":"RELATIVE_MOTION_DEGENERATE" if abs(rel)<1e-7 else "TRANSVERSE_EXACT_CONTACT",
            "faster_absolute_planet":a if abs(v)>abs(w)+1e-7 else b if abs(w)>abs(v)+1e-7 else None,
            "both_retrograde":v<0 and w<0,"opposite_motion":v*w<0,
            "applicant_authority":"CONTEXT_REQUIRED_NOT_INFERRED_FROM_SPEED_ALONE"})
    return out

def safe_author_records(event,results,intent):
    """Remove unadmitted value/window fields from the AI projection, not
    the immutable raw snapshot. Retain the diagnostic status explicitly."""
    if not isinstance(results,dict):return results
    result=dict(results)
    for system in ("lilly","frawley"):
        branch=[]
        source=results.get(system) or []
        certified=[r for r in source if owned(event,r,require_mechanism=True)
                   and r.get("status")==SYSTEM_CERTIFIED[system.upper()]]
        for r in source:
            item=dict(r)
            if (not owned(event,item,require_mechanism=True) or intent not in {"WHEN","TIME_UNTIL"}
                    or item.get("status")!=SYSTEM_CERTIFIED[system.upper()] or len(certified)!=1):
                for k in ("symbolic_value","symbolic_unit","symbolic_duration_value","symbolic_duration_unit",
                          "calendar_projection","calendar_window_start","calendar_window_end","central_estimate"):
                    item.pop(k,None)
                if item.get("status") in {"CERTIFIED",*SYSTEM_CERTIFIED.values()}:
                    item["diagnostic_original_status"]=item["status"]
                    item["status"]="TIMING_EVIDENCE_NOT_ADMITTED"
            branch.append(item)
        result[system]=branch
    return result

def safe_comparison(event,comparison,intent):
    if not isinstance(comparison,dict):return comparison
    result=dict(comparison)
    def clean(row):
        item=dict(row)
        allowed=owned(event,item,require_mechanism=True) and intent in {"WHEN","TIME_UNTIL"}
        for k in ("lilly","frawley"):
            if not isinstance(item.get(k),dict):continue
            val=dict(item[k])
            if not allowed or not owned(event,val,require_mechanism=True):
                for f in ("symbolic_duration_value","symbolic_duration_unit","calendar_window_start",
                          "calendar_window_end","central_estimate","calendar_projection"):
                    val.pop(f,None)
                if val.get("status")=="CERTIFIED":val["status"]="TIMING_EVIDENCE_NOT_ADMITTED"
            item[k]=val
        return item
    if "candidates" in result:result["candidates"]=[clean(r) for r in result["candidates"] or []]
    return clean(result)

def engine_evidence(analysis):
    """V36: deterministic context statements, separately labeled, not repaired
    AI prose. Derived only from the same immutable snapshot."""
    c=analysis.doctrine_comparison or {}
    g=c.get("timing_admission_v33")
    if not g:return []
    names={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера",
        "Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
    rows=[]
    for k,label in (("querent","Кверент"),("quesited","Предмет питання"),("moon","Місяць")):
        s=(analysis.significators or {}).get(k) or {}
        p=s.get("planet");h=s.get("radical_house")
        if p in names:
            text=label+": "+names[p]+(" (H"+str(h)+")." if type(h) is int else ".")
            rows.append({"section":"significators_explanation" if k!="moon" else "moon_explanation",
                 "text":text,"source":"analysis.significators."+k,"origin":"ENGINE_FACT"})
    if g["blocking_reasons"]:
        rows.append({"section":"timing_explanation","text":"Причини недопуску строку: "+
            ", ".join(g["blocking_reasons"])+".","source":"analysis.doctrine_comparison.timing_admission_v33","origin":"ENGINE_FACT"})
    return rows
