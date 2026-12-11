
"""Independent numerical aspect chronology; historical geometry only.

Frawley, The Horary Textbook (2005), ch.9 pp.92–99:
past/future translation, future/future translation, chain reaction,
collection (including the author's theoretical past-leg variant),
context-dependent prevention. No Lilly moiety or fixed reception score.
Finite sampling cannot prove every root or the outcome of an actual event.
"""
from functools import lru_cache
from itertools import combinations
from math import floor,ceil,isfinite
from .context_evidence import PLANETS,DOM
from .frawley_diagnostic_v24 import reception

VERSION="HORAR_CHRONOLOGY_V30_V32"
SOURCE="https://pdfcoffee.com/john-frawley-the-horary-textbook-3-pdf-free.html"
SPAN=7.
STEP=.125
EPS=1e-6
ROOT_TOL=2e-5
ANGLES={0:"CONJUNCTION",60:"SEXTILE",90:"SQUARE",120:"TRINE",180:"OPPOSITION",
        240:"TRINE",270:"SQUARE",300:"SEXTILE"}

def num(x):return type(x) in (float,int) and isfinite(x)
def delta(x):return (x+180)%360-180
def sgn(x):return 1 if x>0 else -1 if x<0 else 0
def other(row,p):return next(x for x in row["pair"] if x!=p)

def root(fn,l,r):
    a,b=fn(l),fn(r)
    if abs(a)<1e-10:return l
    if abs(b)<1e-10:return r
    if a*b>0:return None
    for _ in range(45):
        m=(l+r)/2
        v=fn(m)
        if abs(v)<1e-10 or r-l<1e-9:return m
        if a*v<=0:r=m
        else:l=m;a=v
    return (l+r)/2

def swisseph_provider(chart):
    """Match the saved epoch before doing any new geometry.
    No global path or sidereal/topocentric settings are changed here.
    """
    import swisseph as swe
    jd=chart.get("jd_ut")
    if not num(jd):raise ValueError("CHART_JD_UNAVAILABLE")
    ids=dict(zip(PLANETS,(swe.SUN,swe.MOON,swe.MERCURY,swe.VENUS,swe.MARS,swe.JUPITER,swe.SATURN)))
    modes=set()
    @lru_cache(maxsize=24000)
    def sample(p,t):
        vals,flags=swe.calc_ut(jd+t,ids[p],swe.FLG_SWIEPH|swe.FLG_SPEED)
        modes.add(flags & (swe.FLG_JPLEPH|swe.FLG_SWIEPH|swe.FLG_MOSEPH))
        if not(flags&swe.FLG_SPEED) or not all(num(x) for x in (vals[0],vals[3])):
            raise ValueError("EPHEMERIS_POSITION_OR_SPEED_UNAVAILABLE")
        return (vals[0]%360,vals[3])
    for p in PLANETS:
        actual=chart["planets"][p]
        lon,speed=sample(p,0.)
        x=actual.get("longitude");v=actual.get("speed_longitude")
        if not num(x) or abs(delta(lon-x))>ROOT_TOL:
            raise ValueError("CHART_EPOCH_LONGITUDE_MISMATCH")
        if num(v) and abs(speed-v)>ROOT_TOL:
            raise ValueError("CHART_EPOCH_SPEED_MISMATCH")
    return sample,modes

def bounded_scan(sample,span=SPAN,step=STEP):
    """Bracket exact roots on locally unwrapped relative longitude.
    Split sampled intervals at detected relative-speed reversals, so repeated
    roots around an extremum are not collapsed into the first future root.
    Grid and reversal bracketing are explicit finite numerical limitations.
    """
    if not num(span) or not num(step) or not 0<step<=span<=30:
        raise ValueError("INVALID_SCAN_BOUND")
    n=ceil(span/step)
    times=[i*span/n for i in range(-n,n+1)]
    samples={p:{t:sample(p,t) for t in times} for p in PLANETS}
    rows=[];stations=[];ingresses=[]
    def unique_add(items,item,identity):
        if not any(identity(x)==identity(item) and abs(x["t"]-item["t"])<EPS for x in items[-12:]):
            items.append(item)
    for p in PLANETS:
        for i,(l,r) in enumerate(zip(times,times[1:])):
            x,v=samples[p][l];y,w=samples[p][r]
            cuts=[l,r]
            # Exact grid-aligned station: do not confuse a stationary
            # synthetic series or flat interval with a reversal.
            if i>0 and abs(v)<1e-10 and samples[p][times[i-1]][1]*w<0:
                unique_add(stations,{"planet":p,"t":l},lambda a:a["planet"])
            if v*w<0:
                t=root(lambda t:sample(p,t)[1],l,r)
                if t is not None:
                    cuts=[l,t,r]
                    unique_add(stations,{"planet":p,"t":t},lambda a:a["planet"])
            for left,right in zip(cuts,cuts[1:]):
                x=sample(p,left)[0]
                y=x+delta(sample(p,right)[0]-x)
                if abs(y-x)>40:raise ValueError("INGRESS_INTERVAL_UNSAFE")
                if abs(y-x)<1e-12:continue
                for k in range(ceil((min(x,y)-1e-10)/30),floor((max(x,y)+1e-10)/30)+1):
                    target=30*k
                    t=root(lambda t:x+delta(sample(p,t)[0]-x)-target,left,right)
                    if t is not None and abs(delta(sample(p,t)[0]-target))<=ROOT_TOL:
                        unique_add(ingresses,{"planet":p,"t":t,"boundary":target%360},lambda a:(a["planet"],a["boundary"]))
    for a,b in combinations(PLANETS,2):
        def rv(t):return sample(a,t)[1]-sample(b,t)[1]
        def rel(t):return (sample(a,t)[0]-sample(b,t)[0])%360
        for l,r in zip(times,times[1:]):
            cuts=[l,r]
            if rv(l)*rv(r)<0:
                t=root(rv,l,r)
                if t is not None:cuts=[l,t,r]
            for left,right in zip(cuts,cuts[1:]):
                x=rel(left);y=x+delta(rel(right)-x)
                if abs(y-x)>40:raise ValueError("RELATIVE_INTERVAL_UNSAFE")
                if abs(y-x)<1e-12:continue
                for cycle in range(floor(min(x,y)/360)-1,floor(max(x,y)/360)+2):
                    for angle,aspect in ANGLES.items():
                        target=angle+360*cycle
                        if not min(x,y)-1e-10<=target<=max(x,y)+1e-10:continue
                        t=root(lambda t:x+delta(rel(t)-x)-target,left,right)
                        if t is None:continue
                        error=abs(delta(rel(t)-target))
                        if error>ROOT_TOL:raise ValueError("ROOT_RESIDUAL_TOO_LARGE")
                        item={"pair":[a,b],"aspect":aspect,"t":t,
                              "longitudes":{p:sample(p,t)[0] for p in (a,b)},
                              "speeds":{p:sample(p,t)[1] for p in (a,b)},
                              "residual_deg":error}
                        unique_add(rows,item,lambda z:(tuple(z["pair"]),z["aspect"]))
    key=lambda z:(z["t"],z.get("aspect",""),z.get("pair",[]))
    return {"roots":sorted(rows,key=key),"stations":sorted(stations,key=key),
            "ingresses":sorted(ingresses,key=key),"span":span,"step":span/n}

def between(rows,p,l,r):
    return [x for x in rows if p in x["pair"] and l+EPS<x["t"]<r-EPS]

def edge_view(row):
    return {"pair":row["pair"],"aspect":row["aspect"],
            "astronomical_offset_days":round(row["t"],9),"residual_deg":row["residual_deg"]}

def topology(scan,a,b):
    roots=scan["roots"]
    past=[x for x in roots if x["t"]<-EPS]
    future=[x for x in roots if x["t"]>EPS]
    epoch=[x for x in roots if abs(x["t"])<=EPS and set(x["pair"])=={a,b}]
    def pair_rows(p,q,source):return [x for x in source if set(x["pair"])=={p,q}]
    direct=pair_rows(a,b,future);previous=pair_rows(a,b,past)
    blockers=[]
    if direct:
        first=direct[0]
        for x in future:
            if x["t"]>=first["t"]-EPS:break
            if len(set(x["pair"])&{a,b})==1:
                blockers.append({"principal":next(p for p in x["pair"] if p in {a,b}),"contact":edge_view(x)})
    candidates=[]
    def add(kind,p,first,second):
        if first["t"]>=second["t"]-EPS or second["t"]<=EPS:return
        pa,pb=other(first,p),other(second,p)
        if {pa,pb}!={a,b}:return
        sa,sb=abs(first["speeds"][p]),abs(second["speeds"][p])
        if kind in {"PAST_TO_FUTURE_TRANSLATION","TWO_FUTURE_CONTACT_TRANSLATION"}:
            if not(sa>abs(first["speeds"][pa])+EPS and sb>abs(second["speeds"][pb])+EPS):return
        elif kind in {"PAST_LEG_COLLECTION","TWO_FUTURE_CONTACT_COLLECTION"}:
            if not(sa+EPS<abs(first["speeds"][pa]) and sb+EPS<abs(second["speeds"][pb])):return
        else:
            # Frawley's chain: first A reaches B, then B reaches C.
            if not(sa+EPS<abs(first["speeds"][pa]) and sb>abs(second["speeds"][pb])+EPS):return
        inter=between(roots,p,first["t"],second["t"])
        # Preserve competing principal contacts separately; no automatic prohibition.
        side=[x for principal,leg in ((pa,first),(pb,second)) for x in
              between(roots,principal,0.,leg["t"]) if p not in x["pair"]]
        transitions=[{"kind":k,"planet":x["planet"],"astronomical_offset_days":round(x["t"],9)}
            for k,events in (("STATION",scan["stations"]),("INGRESS",scan["ingresses"]))
            for x in events if x["planet"] in {a,b,p} and min(first["t"],0.)<x["t"]<=second["t"]]
        candidates.append({"kind":kind,"mediator":p,"legs":[edge_view(first),edge_view(second)],
            "mediator_intervening_contacts":[edge_view(x) for x in inter],
            "principal_competing_contacts":[edge_view(x) for x in side],
            "transitions":transitions,"status":"CONTEXT_REVIEW_REQUIRED",
            "theoretical_source_variant":kind=="PAST_LEG_COLLECTION",
            "route_admitted":False})
    for p in PLANETS:
        if p in {a,b}:continue
        history=[x for x in past if p in x["pair"]]
        upcoming=[x for x in future if p in x["pair"]]
        # Nearest past + next future, and next two future mediator contacts.
        # Do not push an arbitrarily long chain through unrelated aspects.
        for first,second,when in (
            (history[-1] if history else None,upcoming[0] if upcoming else None,"PAST"),
            (upcoming[0] if upcoming else None,upcoming[1] if len(upcoming)>1 else None,"FUTURE")):
            if not first or not second:continue
            add("PAST_TO_FUTURE_TRANSLATION" if when=="PAST" else "TWO_FUTURE_CONTACT_TRANSLATION",p,first,second)
            add("PAST_LEG_COLLECTION" if when=="PAST" else "TWO_FUTURE_CONTACT_COLLECTION",p,first,second)
            if when=="FUTURE":add("CHAIN_REACTION_TRANSLATION",p,first,second)
    transitions=[{"kind":k,"planet":x["planet"],"astronomical_offset_days":round(x["t"],9)}
        for k,events in (("STATION",scan["stations"]),("INGRESS",scan["ingresses"]))
        for x in events if x["planet"] in {a,b} and 0<x["t"] and (not direct or x["t"]<=direct[0]["t"])]
    return {"pair":[a,b],"principal_transitions_before_first_future_or_scan_end":transitions,
        "past_exact_contacts":[edge_view(x) for x in previous],
        "epoch_exact_contacts":[edge_view(x) for x in epoch],
        "future_exact_contacts":[edge_view(x) for x in direct],
        "competing_contacts_before_first_future":blockers,"indirect_candidates":candidates,
        "repeated_aspect_types":sorted({x["aspect"] for x in previous+direct
            if sum(y["aspect"]==x["aspect"] for y in previous+direct)>1}),
        "moiety_gate_used":False,"contextual_prohibition_decided":False,
        "route_admitted":False,"event_timing_available":False}

def valid_context(chart,c):
    a,b=c.get("subject_planet"),c.get("event_planet")
    h,k=c.get("subject_house"),c.get("event_house")
    cusps=chart.get("cusps") or []
    return (a in PLANETS and b in PLANETS and a!=b and len(cusps)==12
        and all(type(i) is int and 1<=i<=12 for i in (h,k))
        and all(num(x) for x in cusps)
        and [DOM[int(cusps[i-1]%360//30)] for i in (h,k)]==[a,b])

def report(chart,comparison,significators,*,kind):
    base={"schema_version":"HORAR_FRAWLEY_CHRONOLOGY_V30","source":SOURCE,"source_section":"2005 ch.9 pp.92–99",
          "authority":"HISTORICAL_GEOMETRY_ONLY","contexts":[],"event_judgment_changed":False,
          "event_timing_changed":False,"full_author_engine_complete":False,"finite_search_complete":False}
    rows=[dict(x) for x in (comparison.get("context_evidence") or {}).get("contexts",[])
          if x.get("context_id") in {"FRAWLEY","FRAWLEY_H8"}]
    conflict=(comparison.get("event_specific_doctrine") or {}).get("conflict_doctrine_v26") or {}
    if kind=="WAR_END" and conflict.get("party_calculation_verified") and len(conflict.get("party_pair") or [])==2:
        a,b=conflict["party_pair"]
        rows.append({"context_id":"FRAWLEY_CONFLICT_H1_H7","subject_house":a["house"],"event_house":b["house"],
                     "subject_planet":a["planet"],"event_planet":b["planet"]})
    if not kind:
        a,b=(significators.get(k) or {} for k in ("querent","quesited"))
        rows.append({"context_id":"SHARED_CANONICAL_ROLE_GEOMETRY","subject_house":a.get("radical_house"),
            "event_house":b.get("radical_house"),"subject_planet":a.get("planet"),"event_planet":b.get("planet")})
    valid=[r for r in rows if valid_context(chart,r)]
    if not valid:return {**base,"status":"NO_VERIFIED_DISTINCT_ROLE_PAIR"}
    sect=((comparison.get("context_evidence") or {}).get("sect") or {}).get("sect","UNRESOLVED")
    if sect=="UNRESOLVED":
        from .context_evidence import solar_sect
        sect=solar_sect(chart)["sect"]
    if sect not in {"DAY","NIGHT","UNRESOLVED"}:sect="UNRESOLVED"
    try:
        sample,modes=swisseph_provider(chart)
        scan=bounded_scan(sample)
        if len(modes)!=1:raise ValueError("EPHEMERIS_MODE_CHANGED_DURING_SCAN")
        for r in valid:
            a,b=r["subject_planet"],r["event_planet"]
            t=topology(scan,a,b)
            for c in t["indirect_candidates"]:
                c["receptions_at_chart_epoch"]=[reception(chart,c["mediator"],q,sect) for q in (a,b)]
            base["contexts"].append({"context_id":r["context_id"],"houses":[r["subject_house"],r["event_house"]],
                "independent_author_house_binding":r["context_id"]!="SHARED_CANONICAL_ROLE_GEOMETRY",
                "topology":t})
        # HORAR_ROUTE_AUTHORITY_V37
        from .route_authority_v37 import contact_motion
        base["contact_motion_v35"]=contact_motion(scan["roots"])
        return {**base,"status":"BOUNDED_CHRONOLOGY_EVALUATED","span_astronomical_days_each_side":scan["span"],
            "sample_step_days":scan["step"],"root_count_all_pairs":len(scan["roots"]),
            "ephemeris_calls":sample.cache_info().misses,"ephemeris_mode":next(iter(modes)),
            "epoch_positions_verified":True,"limitations":["FINITE_GRID_MAY_MISS_UNBRACKETED_TANGENCIES_OR_MULTIPLE_REVERSALS",
                "NEAREST_MEDIATOR_LEGS_ONLY","SIGN_STATION_AND_CONTEXT_REQUIRE_JUDGMENT"]}
    except Exception as exc:
        return {**base,"contexts":[],"status":"CHRONOLOGY_UNAVAILABLE","reason":type(exc).__name__+":"+str(exc)[:160]}

def timing_gate(event,answer,reason):
    """Exact reason from the existing admission function, no new authority."""
    return {"schema_version":"HORAR_TIMING_GATE_V31","status":answer.get("status"),
        "admission_reason":reason,"timing_allowed":event.get("timing_allowed"),
        "timing_eligible":event.get("timing_eligible"),"event_status":event.get("judgment_status"),
        "perfection_status":event.get("perfection_status"),"selected_route":event.get("selected_perfection_route"),
        "distance_source":event.get("timing_distance_source"),"candidate_route_ids":answer.get("candidate_route_ids") or [],
        "blockers":event.get("blockers") or [],"intent":answer.get("intent"),"authority_changed":False}

def compact(report):
    """No astronomical time values in the AI-facing summary."""
    return {"status":report.get("status"),"authority":report.get("authority"),
        "contexts":[{"context_id":r["context_id"],"houses":r["houses"],
            "pair":r["topology"]["pair"],"past_count":len(r["topology"]["past_exact_contacts"]),
            "future_count":len(r["topology"]["future_exact_contacts"]),
            "repeated_aspects":r["topology"]["repeated_aspect_types"],
            "competing_count":len(r["topology"]["competing_contacts_before_first_future"]),
            "candidates":[{"kind":c["kind"],"mediator":c["mediator"],"status":c["status"],
                "theoretical_source_variant":c["theoretical_source_variant"]} for c in r["topology"]["indirect_candidates"]]}
            for r in report.get("contexts",[])],"event_judgment_changed":False,"event_timing_changed":False}

def coverage(view,status):
    rejected=set(view.get("rejected_sections") or [])
    retained=set(view.get("retained_sections") or [])
    return {"schema_version":"HORAR_AI_COVERAGE_V32","validation_status":status,
        "mode":view.get("mode"),"fully_retained_fields":sorted(retained-rejected),
        "partially_retained_fields":sorted(retained&rejected),"fully_rejected_fields":sorted(rejected-retained),
        "full_prose_validated":status=="VALIDATED" and view.get("mode")=="AI_VALIDATED_TEXT",
        "diagnostic_references_only":status=="DIAGNOSTIC_REFERENCES_VALIDATED",
        "engine_generated_text_is_not_ai_prose":True}
