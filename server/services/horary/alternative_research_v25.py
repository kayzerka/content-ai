
"""Historical replacement-candidate research, independent of event admission."""
from math import isfinite
from .context_evidence import DOM,PLANETS

VERSION="HORAR_ALTERNATIVE_RESEARCH_V25"
SOURCE="https://www.scribd.com/document/994667970/John-Frawley-The-Horary-Textbook-text-3"
AUTHOR_CONTEXTS={"FRAWLEY","FRAWLEY_H8"}

def number(v):return type(v) in (float,int) and isfinite(v)
def house(h):return type(h) is int and 1<=h<=12
def turned_eighth(h):return (h+6)%12+1

def lot_dispositors(chart,subject_house):
    """First-edition historical arithmetic, no night reversal.
    Turn from subject's cusp, not from an unrelated radical Asc.
    Both formulae are kept; neither is evidence of an actual event.
    """
    if not house(subject_house):return []
    try:
        cusps=chart["cusps"]
        if len(cusps)!=12 or not all(number(x) for x in cusps):return []
        moon=chart["planets"]["Moon"]["longitude"]
        saturn=chart["planets"]["Saturn"]["longitude"]
        if not number(moon) or not number(saturn):return []
        h8=turned_eighth(subject_house)
        asc,c8=cusps[subject_house-1],cusps[h8-1]
    except (KeyError,IndexError,TypeError):return []
    result=[]
    for rule,x in (("SUBJECT_CUSP_PLUS_TURNED_H8_MINUS_MOON",asc+c8-moon),
                   ("TURNED_H8_PLUS_SATURN_MINUS_MOON",c8+saturn-moon)):
        longitude=x%360
        result.append({"rule_id":rule,"subject_house":subject_house,"reference_eighth_house":h8,
            "longitude":longitude,"dispositor":DOM[int(longitude//30)],
            "night_reversal":False,"authority":"HISTORICAL_FORMULA_ONLY"})
    return result

def bound_pair(chart,row):
    a,b=row.get("subject_planet"),row.get("event_planet")
    h,k=row.get("subject_house"),row.get("event_house")
    if a not in PLANETS or b not in PLANETS or a==b or not house(h) or not house(k):return False
    try:
        c=chart["cusps"]
        return len(c)==12 and all(number(x) for x in c) and [DOM[int(c[i-1]%360//30)] for i in (h,k)]==[a,b]
    except (KeyError,TypeError,IndexError):return False

def blocked_role(pair,check):
    """No root in finite horizon does not establish a blocked planet."""
    if check.get("status")!="BARRIER_BEFORE_OR_AT_CONTACT":return None
    if check.get("planets")!=pair:return None
    times=[x.get("astronomical_elapsed_days") for x in check.get("contacts") or []
           if isinstance(x,dict) and number(x.get("astronomical_elapsed_days")) and x["astronomical_elapsed_days"]>0]
    if not times:return None
    earliest=min(times)
    barriers=check.get("barriers") or []
    if not barriers:return None
    # Malformed or unattributed barriers prevent choosing a role.
    if any(not isinstance(x,dict) or x.get("planet") not in pair
       or x.get("kind") not in {"STATION","SOLAR_CONJUNCTION"}
       or not number(x.get("astronomical_elapsed_days"))
       or not 0<x["astronomical_elapsed_days"]<=earliest+1e-7 for x in barriers):return None
    blocked={x["planet"] for x in barriers}
    return next(iter(blocked)) if len(blocked)==1 else None

def summarize_contact(e):
    if not isinstance(e,dict):return {"status":"RESEARCH_FAILED"}
    return {"status":e.get("status","UNAVAILABLE"),
            "verified_contact_count":len(e.get("contacts") or []),
            "barrier_kinds":sorted({x.get("kind") for x in e.get("barriers") or [] if x.get("kind") in {"STATION","SOLAR_CONJUNCTION"}})}

def review(chart,report,contexts,*,contact_evaluator=None):
    base={"schema_version":VERSION,"authority":"HISTORICAL_DIAGNOSTIC_ONLY","source":SOURCE,
          "source_sections":["2005 pp.183–184","2005 pp.119–120,125"],
          "source_limitation":"Special replacement passage and general restrictions on Parts must not be conflated.",
          "rows":[],"event_judgment_changed":False,"event_timing_changed":False,"selected_candidate":None}
    if report.get("event_kind")!="DEATH_TIMING":
        return {**base,"status":"SPECIAL_SOURCE_SCOPE_NOT_APPLICABLE","new_contact_evaluations":0}
    rows={r["context_id"]:r for r in contexts.get("contexts") or [] if r.get("context_id") in AUTHOR_CONTEXTS}
    checks={r["context_id"]:r for r in report.get("frawley_contact_research") or [] if r.get("context_id") in AUTHOR_CONTEXTS}
    # Reuse V20 roots and already evaluated V23 candidates; never duplicate a scan for a pair.
    cache={}
    for c in checks.values():
        p=c.get("planets") or []
        if len(p)==2 and all(x in PLANETS for x in p):cache[tuple(sorted(p))]=summarize_contact(c)
    for old in (report.get("source_research_v23") or {}).get("alternative_review") or []:
        for c in (old.get("candidate_contexts") or [])+(old.get("historical_candidates") or []):
            p=c.get("pair") or []
            data=c.get("contact_research")
            if len(p)==2 and all(x in PLANETS for x in p) and isinstance(data,dict):
                cache[tuple(sorted(p))]=data
    count=0
    for cid,row in rows.items():
        check=checks.get(cid) or {}
        pair=[row.get("subject_planet"),row.get("event_planet")]
        item={"context_id":cid,"original_pair":pair,"blocked_planet":None,
              "retained_planet":None,"candidates":[],"lots":[],"selected_candidate":None,
              "event_admission":False,"event_timing_available":False}
        base["rows"].append(item)
        if not bound_pair(chart,row):
            item["status"]="HOUSE_OWNERSHIP_NOT_VERIFIED";continue
        if not check.get("alternative_significator_review_required"):
            item["status"]="REPLACEMENT_NOT_TRIGGERED" if check else "CONTACT_EVIDENCE_UNAVAILABLE";continue
        blocked=blocked_role(pair,check)
        if blocked is None:
            item["status"]="OBSTRUCTED_ROLE_NOT_ESTABLISHED";continue
        i=pair.index(blocked);retained=pair[1-i]
        item.update(blocked_planet=blocked,retained_planet=retained,
                    blocked_role="SUBJECT" if i==0 else "EVENT",
                    status="HISTORICAL_CANDIDATES_REVIEWED")
        candidates={}
        def add(p,rule,detail=None,*,evaluate=True):
            if p not in PLANETS or p in pair:return
            op=list(pair);op[i]=p
            entry=candidates.setdefault(p,{"pair":op,"basis":[],"status":"HISTORICAL_CANDIDATE_ONLY",
                   "event_admission":False,"eligible_for_contact_review":False})
            entry["basis"].append({"rule_id":rule,**(detail or {})})
            entry["eligible_for_contact_review"]|=evaluate
        # The alternate radical/turned house is an independent author context,
        # not a general license to use another planet with a convenient aspect.
        for oid,other in rows.items():
            if oid==cid or not bound_pair(chart,other):continue
            op=[other["subject_planet"],other["event_planet"]]
            if op[1-i]==retained and other["subject_house"]==row["subject_house"]:
                add(op[i],"INDEPENDENT_DUAL_EIGHTH_CONTEXT",{"context_id":oid})
        if i==0:
            # Moon ownership cannot be inferred merely from its presence in a chart.
            # The existing third-person contexts do not certify a subject-owned co-ruler.
            item["moon_status"]="SUBJECT_OWNED_COSIGNIFICATOR_NOT_CERTIFIED"
            add("Sun","P184_NATURAL_SUBJECT_ALTERNATIVE",{"moon_role_requires_verification":True})
        else:
            add("Saturn","P184_NATURAL_EVENT_ALTERNATIVE")
            item["lots"]=lot_dispositors(chart,row["subject_house"])
            for lot in item["lots"]:
                # p125 restriction: formula available for historical review only.
                # Do not introduce a lot-only contact as event evidence.
                add(lot["dispositor"],"P184_LOT_DISPOSITOR_FORMULA",{"formula_id":lot["rule_id"]},evaluate=False)
        for c in candidates.values():
            if not c["eligible_for_contact_review"]:
                c["contact_research"]={"status":"LOT_ONLY_SOURCE_SCOPE_RESTRICTED"}
            else:
                key=tuple(sorted(c["pair"]))
                if key not in cache and contact_evaluator is not None:
                    count+=1
                    try:cache[key]=summarize_contact(contact_evaluator(*c["pair"]))
                    except Exception as exc:cache[key]={"status":"RESEARCH_FAILED","error_type":type(exc).__name__}
                c["contact_research"]=cache.get(key,{"status":"CONTACT_REVIEW_UNAVAILABLE"})
            item["candidates"].append(c)
    return {**base,"status":"REVIEW_COMPLETE_WITH_SOURCE_LIMITS" if rows else "NO_AUTHOR_CONTEXTS",
            "new_contact_evaluations":count}

def explain(report):
    if not report or report.get("status")=="SPECIAL_SOURCE_SCOPE_NOT_APPLICABLE":return ""
    lines=["V25: альтернативи розглядаються лише за підтвердженої належності ролей та однозначно встановленої перешкоди."]
    for row in report.get("rows") or []:
        cid=row["context_id"]
        if row["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED":
            lines.append(cid+": скінченний пошук або неповні докази не дозволяють визначити планету для заміни.")
        elif row["status"]=="HISTORICAL_CANDIDATES_REVIEWED":
            lines.append(cid+": збережено "+str(row["retained_planet"])+
                         "; історичних кандидатів "+str(len(row["candidates"]))+".")
            if row.get("lots"):lines.append("Обидві історичні формули обчислено від дому суб’єкта; лот сам по собі не допускає подію.")
        else:lines.append(cid+": "+row["status"]+".")
    lines.append("Автоматичний вибір заміни, судження та строк не виконуються.")
    return " ".join(lines)
