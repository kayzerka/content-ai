"""Conservative composition of traditional route testimony, not event forecasts."""
from math import isfinite
from itertools import combinations

VERSION="HORAR_COMPLEX_SYNTHESIS_V78_R3"
EVENT_LOGIC={"ALL","ANY","SEQUENCE","DEPENDENCY","INDEPENDENT"}
AXES={"ESSENTIAL_CONDITION","GEOMETRIC_POSITION","MOTION","OWNER_RECEPTION","GENERAL_CONDITION"}
EPS=1e-5

def finite(x):return type(x) in (float,int) and isfinite(x)
def d(x):return x if isinstance(x,dict) else {}

def branch_state(m):
    s=m.get("status");o=m.get("symbolic_outcome")
    if s=="MIXED" and o=="CONFLICTING_ROUTE_TESTIMONY":return "CONFLICT"
    if s=="DETERMINATE" and o=="PERFECTION_SUPPORTED" and (m.get("route_ids") or m.get("admitted_routes")):return "SUPPORT"
    if s=="DETERMINATE" and o=="VERIFIED_ROUTES_BLOCKED" and m.get("reason")=="CANONICAL_MATRIX_CLOSED_ROUTE_AGREEMENT":return "BLOCK"
    if s=="CONDITIONAL" and o in ("PERFECTION_SUPPORTED","RESOURCE_RECEIPT_ROUTE_SUPPORTED","LUNAR_ROUTE_SUPPORTED","EXACT_ROUTE_CONDITIONALLY_AVAILABLE"):
        return "CONDITIONAL"
    return "UNRESOLVED"

def certified_collection_contacts(perfection, row, epoch):
    from types import SimpleNamespace
    from horary_engine.interference_ownership import exact_event_reference
    rid=row.get("route_id") or row.get("mechanism_id")
    matches=[c for c in perfection.get("collections",[]) if c.get("route_id")==rid]
    if len(matches)!=1:return [],None
    c=matches[0]
    gates=("collection_verified","dynamic_contacts_verified","motion_gate_passed",
           "refranation_clear","reception_gate_passed","strength_gate_passed")
    if c.get("status")!="COLLECTION_VERIFIED" or any(c.get(k) is not True for k in gates):return [],None
    a,b,p=(c.get(k) for k in ("querent_planet","quesited_planet","collector"))
    if not all(isinstance(x,str) and x for x in (a,b,p)) or len({a,b,p})!=3:return [],None
    if (a,b)!=(perfection.get("querent_planet"),perfection.get("quesited_planet")):return [],None
    g=d(c.get("gate_provenance"));ids=[];times=[]
    for role,planet in (("querent",a),("quesited",b)):
        e=d(g.get(role+"_exactness"));jd=e.get("jd_ut");dt=e.get("time_from_chart_days")
        aspect=e.get("aspect")
        if (not finite(jd) or not finite(dt) or dt<0 or jd<epoch or abs((jd-epoch)-dt)>EPS
                or not isinstance(aspect,str) or aspect.upper() not in ("CONJUNCTION","SEXTILE","SQUARE","TRINE","OPPOSITION")
                or aspect!=g.get(role+"_aspect")):return [],None
        ref=exact_event_reference(SimpleNamespace(planet_a=planet,planet_b=p,aspect_name=aspect,jd_ut=jd))
        ids.append(ref.event_id);times.append(jd)
    if len(set(ids))!=2 or abs(times[0]-times[1])<=1e-8:return [],None
    return ids,max(times)

def canonical_contacts(perfection,epoch):
    """Project matching certified route identities and astronomical completion only."""
    p=d(perfection);pom=d(p.get("perfection_of_matter"));ids=set(pom.get("certified_route_ids") or [])
    records=[]
    for row in [d(pom.get("direct")),*(pom.get("translations") or []),*(pom.get("collections") or [])]:
        rid=row.get("route_id") or row.get("mechanism_id")
        if rid not in ids or row.get("status")!="CERTIFIED":continue
        contacts=list(row.get("required_event_ids") or []);jd=None
        if row.get("mechanism_type")=="DIRECT":
            v=d(p.get("direct"));e=d(v.get("primary_dynamic_event"))
            if v.get("direct_perfection_verified") is True and e.get("dynamically_verified") is True and finite(e.get("jd_ut")):
                jd=e["jd_ut"]
        elif row.get("mechanism_type")=="TRANSLATION":
            matches=[t for t in p.get("translations",[]) if t.get("route_id")==rid and t.get("target_event_id") in contacts
                and t.get("translation_verified") is True and t.get("chronology_verified") is True and t.get("dynamic_ephemeris_verified") is True
                and finite(t.get("target_time_days"))]
            if len(matches)==1:jd=epoch+matches[0]["target_time_days"]
        elif row.get("mechanism_type")=="COLLECTION":
            contacts,jd=certified_collection_contacts(p,row,epoch)
        records.append({"route_id":rid,"contact_ids":contacts,"completion_jd":jd if finite(jd) and jd>=epoch else None})
    return records

def author_contacts(m,epoch):
    rows=[]
    for r in m.get("admitted_routes") or []:
        ids=r.get("contact_ids") or [];times=[]
        if r.get("status")!="ADMITTED_HISTORICAL_ROUTE" or not ids:continue
        for i in ids:
            try:
                a,b,aspect,t=i.split("|");t=float(t)
                if a==b or not finite(t):raise ValueError()
                times.append(t)
            except (ValueError,TypeError,AttributeError):times=[];break
        jd=max(times) if times and max(times)>=epoch else None
        rows.append({"route_id":r.get("kind"),"contact_ids":list(dict.fromkeys([*ids,*r.get("corroborating_contact_ids",[])])),"completion_jd":jd})
    return rows

def timing(records,epoch):
    ts=[r["completion_jd"] for r in records if finite(r.get("completion_jd")) and r["completion_jd"]>=epoch]
    return {"status":"CONTACTS_PROJECTED" if records and len(ts)==len(records) else "CONTACT_TIME_INCOMPLETE",
        "earliest_days":min(ts)-epoch if ts else None,"latest_days":max(ts)-epoch if ts else None,
        "all_route_times_known":bool(records) and len(ts)==len(records),"route_count":len(records),
        "authority":"ASTRONOMICAL_CONTACTS_ONLY","real_event_date":None}

def valid_contact_record(r):
    ids=r.get("contact_ids")
    return isinstance(ids,(tuple,list)) and bool(ids) and all(isinstance(i,str) and i for i in ids) and len(ids)==len(set(ids))


def independent_assignments(rows,epoch,*,chronological=False,limit=4096):
    """Exhaustive up to an explicit budget; do not choose a favourable path.
    A distinct route assignment is a logical composition of certified
    testimony, not a new astronomical or causal claim.
    """
    count=0;visits=0;orders=set();truncated=False;incomplete=False
    def walk(i,used,times):
        nonlocal count,visits,truncated,incomplete
        if truncated:return
        visits+=1
        if visits>limit:truncated=True;return
        if i==len(rows):
            count+=1
            if not chronological:return
            if any(not finite(t) or t<epoch for t in times):orders.add("UNKNOWN")
            elif all(x+EPS<y for x,y in zip(times,times[1:])):orders.add("ORDERED")
            elif any(x>y+EPS for x,y in zip(times,times[1:])):orders.add("REVERSED")
            else:orders.add("TIED")
            return
        for r in rows[i]["contacts"]:
            if not valid_contact_record(r):incomplete=True;continue
            ids=set(r["contact_ids"])
            if not ids&used:walk(i+1,used|ids,times+[r.get("completion_jd")])
    walk(0,set(),[])
    if chronological and incomplete:orders.add("UNKNOWN")
    return {"count":count,"orders":sorted(orders),"truncated":truncated,"incomplete_route_identity":incomplete,"visited":visits}

def aggregate_event(branches,logic,order,epoch,*,state_resolver=branch_state):
    """Do not vote, reuse a route, or infer a global negative from a failed search."""
    rows=[]
    for b in branches:
        m=b["model"];records=b.get("contacts") or []
        rows.append({"id":b["id"],"pair":m.get("pair") or [],"state":state_resolver(m),"reason":m.get("reason"),
            "contacts":records,"timing":timing(records,epoch),"collisions":[],"shared_pair_collisions":[]})
    for x,y in combinations(rows,2):
        px,py=x["pair"],y["pair"]
        cx={i for r in x["contacts"] for i in r.get("contact_ids",[])};cy={i for r in y["contacts"] for i in r.get("contact_ids",[])}
        shared_pair=len(px)==len(py)==2 and set(px)==set(py)
        if shared_pair:
            x["shared_pair_collisions"].append(y["id"]);y["shared_pair_collisions"].append(x["id"])
        if shared_pair or cx&cy:
            x["collisions"].append(y["id"]);y["collisions"].append(x["id"])
    for x in rows:
        if x["shared_pair_collisions"]:x["state"]="UNRESOLVED";x["reason"]="SHARED_ROLE_OR_CONTACT"
        elif x["state"]=="SUPPORT" and not any(valid_contact_record(r) for r in x["contacts"]):
            x["state"]="UNRESOLVED";x["reason"]="ROUTE_CONTACT_IDENTITY_INCOMPLETE"
    out={"version":VERSION,"logic":logic,"branches":rows,"status":"INDEPENDENT_TESTIMONIES","symbolic_outcome":None,
        "event_prediction_certified":False,"timing":{"status":"NO_COMBINED_CONTACT_ORDER","real_event_date":None}}
    if logic=="INDEPENDENT":return out
    if logic=="DEPENDENCY":
        if len(rows)!=2 or len(order)!=2 or len(set(order))!=2 or set(order)!={x["id"] for x in rows}:
            raise ValueError("invalid dependency")
        first,second=[next(x for x in rows if x["id"]==i) for i in order]
        out.update(status="DEPENDENCY_TESTIMONY_ONLY",dependency_order=order,
            dependency={"antecedent_id":first["id"],"consequent_id":second["id"],
                "antecedent_state":first["state"],"consequent_state":second["state"],
                "status":"DEPENDENCY_UNRESOLVED","causal_direction_certified":False})
        dep=out["dependency"]
        if first["state"]=="BLOCK":dep["status"]="ANTECEDENT_BLOCKING_TESTIMONY"
        elif second["state"]=="BLOCK":dep["status"]="CONSEQUENT_BLOCKING_TESTIMONY"
        elif "CONFLICT" in (first["state"],second["state"]):dep["status"]="DEPENDENCY_CONFLICTING_TESTIMONY"
        elif first["state"]==second["state"]=="SUPPORT":
            assignment=independent_assignments([first,second],epoch,chronological=True)
            out["route_assignment"]=assignment
            if assignment["count"] and not assignment["truncated"] and assignment["orders"]==["ORDERED"]:
                dep["status"]="DEPENDENCY_ORDER_COMPATIBLE_TESTIMONY"
                out["timing"]["status"]="CONTACT_ORDER_CONSISTENT"
            elif assignment["count"] and not assignment["truncated"] and assignment["orders"]==["REVERSED"]:
                dep["status"]="DEPENDENCY_ORDER_CONTRADICTORY_TESTIMONY"
                out["timing"]["status"]="CONTACT_ORDER_REVERSED"
        return out
    if logic not in ("ALL","ANY","SEQUENCE"):raise ValueError("unsupported complex operator")
    states=[x["state"] for x in rows]
    if logic in ("ALL","SEQUENCE"):
        state="BLOCKING_TESTIMONY" if "BLOCK" in states else "CONFLICTING_TESTIMONY" if "CONFLICT" in states else "SUPPORTING_TESTIMONY" if all(s=="SUPPORT" for s in states) else "CONDITIONAL_TESTIMONY" if all(s in ("SUPPORT","CONDITIONAL") for s in states) else "UNRESOLVED_TESTIMONY"
    else:
        state="SUPPORTING_TESTIMONY" if "SUPPORT" in states else "BLOCKING_TESTIMONY" if all(s=="BLOCK" for s in states) else "CONFLICTING_TESTIMONY" if "CONFLICT" in states else "CONDITIONAL_TESTIMONY" if "CONDITIONAL" in states else "UNRESOLVED_TESTIMONY"
    if logic=="SEQUENCE" and (len(order)!=len(rows) or set(order)!={x["id"] for x in rows}):raise ValueError("invalid sequence")
    if logic in ("ALL","SEQUENCE") and state=="SUPPORTING_TESTIMONY":
        ordered=[next(x for x in rows if x["id"]==i) for i in order] if logic=="SEQUENCE" else rows
        assignment=independent_assignments(ordered,epoch,chronological=logic=="SEQUENCE")
        out["route_assignment"]=assignment
        if not assignment["count"] or assignment["truncated"] or (logic=="ALL" and assignment["incomplete_route_identity"]):
            state="UNRESOLVED_TESTIMONY"
            if logic=="SEQUENCE":out["timing"]["status"]="INDEPENDENT_ROUTE_ASSIGNMENT_UNRESOLVED"
        elif logic=="SEQUENCE":
            outcomes=set(assignment["orders"])
            if outcomes=={"ORDERED"}:out["timing"]["status"]="CONTACT_ORDER_CONSISTENT"
            elif outcomes=={"REVERSED"}:state="ORDER_CONTRADICTORY_TESTIMONY";out["timing"]["status"]="CONTACT_ORDER_REVERSED"
            else:state="UNRESOLVED_TESTIMONY";out["timing"]["status"]="CONTACT_ORDER_OVERLAPS_OR_TIES" if "UNKNOWN" not in outcomes else "INCOMPLETE_CONTACT_TIME"
    # A conditional all/sequence cannot count overlapping contacts as
    # independent proof, even if an individual branch reports support.
    elif logic in ("ALL","SEQUENCE") and state=="CONDITIONAL_TESTIMONY" and any(r["collisions"] for r in rows):
        state="UNRESOLVED_TESTIMONY"
    out.update(status=state,symbolic_outcome=state if state!="UNRESOLVED_TESTIMONY" else None)
    return out

def relation(a,b):
    if a==b:return 0
    if a>b:return 1
    if a<b:return -1
    return None

def essential(x,y):
    if x.get("essential_band")=="UNAVAILABLE" or y.get("essential_band")=="UNAVAILABLE" or set(x.get("unevaluated_families",[]))!=set(y.get("unevaluated_families",[])):return None
    a=relation(set(x["positive_families"]),set(y["positive_families"]));b=relation(set(y["negative_families"]),set(x["negative_families"]))
    return combine([a,b])

def combine(xs):
    if None in xs or (1 in xs and -1 in xs):return None
    return 1 if 1 in xs else -1 if -1 in xs else 0

def ordered_axis(a,b,rank):
    if a not in rank or b not in rank:return None
    return (rank[a]>rank[b])-(rank[a]<rank[b])

def reception_axis(x,author):
    rec=x.get("owner_reception");p=x["planet"]
    if author=="FRAWLEY":
        rows=[r for r in d(rec).get("directions",[]) if r.get("actor")==p and r.get("toward")!=p]
        if len(rows)!=1:return None
        r=rows[0];return {"positive_families":r["positive_families"],"negative_families":r["negative_families"],"unevaluated_families":r["unevaluated_families"]}
    # Lilly reception is not the Frawley attitude model. No negative family
    # or attitude is inferred from a missing reception.
    rows=[r for r in rec or [] if r.get("receiver")==p and r.get("received")!=p] if isinstance(rec,list) else []
    if len(rows)!=1:return None
    return {"positive_families":rows[0]["families"],"negative_families":[],"unevaluated_families":rows[0]["unevaluated_families"]}

def compare_options(values,axis,author):
    if axis not in AXES:raise ValueError("unsupported symbolic criterion")
    comparisons=[];dominates={v["id"]:set() for v in values};equal=True
    for x,y in combinations(values,2):
        shared=x["planet"]==y["planet"]
        a=essential(x,y);h=ordered_axis(x.get("house_class"),y.get("house_class"),{"CADENT":0,"SUCCEDENT":1,"ANGULAR":2});m=ordered_axis(x.get("motion"),y.get("motion"),{"RETROGRADE":0,"DIRECT":1})
        rx,ry=reception_axis(x,author),reception_axis(y,author);r=essential(rx,ry) if rx is not None and ry is not None else None
        decision={"ESSENTIAL_CONDITION":a,"GEOMETRIC_POSITION":h,"MOTION":m,"OWNER_RECEPTION":r,"GENERAL_CONDITION":combine([a,h,m]) if author!="FRAWLEY" else None}[axis]
        if shared:decision=None
        comparisons.append({"from_id":x["id"],"to_id":y["id"],"shared_significator":shared,"essential":a,"geometry":h,"motion":m,"owner_reception":r,"criterion_relation":decision})
        if decision==1:dominates[x["id"]].add(y["id"])
        elif decision==-1:dominates[y["id"]].add(x["id"])
        if decision!=0:equal=False
    winners=[i for i,others in dominates.items() if len(others)==len(values)-1 and len(values)>1]
    return {"criterion":axis,"status":"SYMBOLIC_PREFERENCE" if len(winners)==1 else "EQUAL_EVALUATED_AXIS" if equal else "NO_UNIQUE_SYMBOLIC_PREFERENCE",
        "preferred_id":winners[0] if len(winners)==1 else None,"comparisons":comparisons,
        "scope":"SELECTED_SYMBOLIC_AXIS_ONLY","real_world_recommendation":None,
        "unevaluated_families":{x["id"]:x.get("unevaluated_families",[]) for x in values}}

def influence(direction,values,cross,author):
    out={"status":"DIRECTION_NOT_BOUND","direction":direction,"causal_direction_certified":False,"real_world_effect":None}
    if not direction:return out
    byid={x["id"]:x for x in values};a=byid[direction["source_id"]];b=byid[direction["affected_id"]]
    out.update(source_condition=a["essential_band"],affected_condition=b["essential_band"])
    if a["planet"]==b["planet"]:return {**out,"status":"SHARED_SIGNIFICATOR"}
    pair=next((x for x in cross if {x["from_id"],x["to_id"]}=={a["id"],b["id"]}),None)
    if not pair:return {**out,"status":"RECEPTION_UNAVAILABLE"}
    rec=pair.get("reception");direct=[]
    if author=="FRAWLEY":
        for r in d(rec).get("directions",[]):
            if r.get("actor")==a["planet"] and r.get("toward")==b["planet"]:direct.append(r)
        if len(direct)!=1:return {**out,"status":"RECEPTION_UNAVAILABLE"}
        p,n=direct[0]["positive_families"],direct[0]["negative_families"]
        status="MIXED_RECEPTION" if p and n else "POSITIVE_RECEPTION" if p else "NEGATIVE_RECEPTION" if n else "NO_RECEPTION_OBSERVED"
    else:
        direct=[r for r in rec or [] if r.get("receiver")==b["planet"] and r.get("received")==a["planet"]] if isinstance(rec,list) else []
        if len(direct)!=1:return {**out,"status":"RECEPTION_UNAVAILABLE"}
        status="AFFECTED_RECEIVES_SOURCE" if direct[0]["families"] else "NO_RECEPTION_OBSERVED"
    return {**out,"status":status,"directional_evidence":direct,"two_way_reception":rec}
