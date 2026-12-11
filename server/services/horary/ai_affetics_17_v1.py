"""Seventeen-row MODERN_10 evidence for the Expert writer and reviewer.

Only the archived chart epoch may be used. Optional point coordinates that
were not archived are explicitly recomputed from matching native geometry.
Never change the immutable archive, the VOC gate, or the adopted judgment.
"""
from datetime import datetime
from math import isfinite

FID = "PARAM:MODERN_EXPERT:AFFETICS_17"
SECTION = "POINT_CONTEXT"
PLANETS = ("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Uranus","Neptune","Pluto")
SIGNS = ("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
POINT_IDS = ("NORTH_NODE","SOUTH_NODE","LILITH","ASC","IC","DSC","MC")
RULES = """
AFFETICS_17 is descriptive chart evidence, not an outcome mechanism.
Use all supplied ten-planet rows as available context; discuss only roles
relevant to this question, not a catalogue of every planet.
In POINT_CONTEXT write one or two concise Ukrainian sentences explaining
the relevance or limits of the lunar nodes, Lilith and chart angles.
Use their names (вузли, Ліліт, кути); do not repeat numerical coordinates.
A mean node and true node are alternative descriptions of ONE axis; its
south end is not another independent vote. Mean and osculating Lilith
are alternatives, not two testimonies. Both variants are transmitted;
the default display convention is mean, not a certified interpretation
convention. Never select a convention to obtain a preferred outcome.
A point in a question house is descriptive, not a new verdict or veto.
No own planetary dignity, almuten, strength score or motion for angles.
Sign-ruler references are not dignities of points. Missing is unknown,
not zero or negative. Do not invent contacts or an effect from coordinates.
Only the existing adopted judgment/priority evidence can authorize a
directional statement; the new table does NOT grant new outcome evidence.
Preserve the status, all existing safety restrictions, and date uncertainty.
Do not infer fertility, health, factual motives, or actual future events.
"""

def number(x):
    return type(x) in (int,float) and isfinite(x)

def close(x,y):
    return number(x) and number(y) and abs(x-y)<1e-7

def angle_close(x,y):
    return number(x) and number(y) and abs((x-y+180)%360-180)<1e-6

def valid_lon(x):
    return number(x) and 0<=x<360

def occupied(lon,cusps):
    if not valid_lon(lon):return None
    h=[i+1 for i,c in enumerate(cusps)
       if (lon-c)%360 < (cusps[(i+1)%12]-c)%360]
    return h[0] if len(h)==1 else None

def matching_native_chart(analysis, facts, cusps, epoch):
    """Match the exact ten archive planets, not a new current-time chart."""
    from horary_engine.dual_chart import build_dual_chart
    from horary_engine.doctrine_profiles import MODERN_10
    e=analysis["event"]
    utc=datetime.fromisoformat(e["utc_datetime"].replace("Z","+00:00"))
    if utc.tzinfo is None:raise ValueError("Archive UTC time missing offset")
    ch=build_dual_chart(utc,e["latitude"],e["longitude"])[MODERN_10]
    if not close(ch.jd_ut,epoch) or not all(angle_close(a,b) for a,b in zip(ch.cusps,cusps)):
        raise ValueError("Archive/native epoch or cusps mismatch")
    if set(ch.planets)!=set(PLANETS):raise ValueError("Native planet scope mismatch")
    for p in PLANETS:
        f=facts[p];v=ch.planets[p]
        if not (angle_close(v.longitude,f["longitude"]) and close(v.speed_longitude,f["speed_longitude"])
                and close(v.latitude,f["latitude"]) and close(v.distance,f["distance"])):
            raise ValueError("Archive/native position mismatch: "+p)
    return ch

def build(analysis):
    from horary_engine.doctrine_profiles import get_doctrine_profile, MODERN_10
    from horary_engine.modern_doctrine_rules import EXALT
    profile=get_doctrine_profile(MODERN_10)
    dc=analysis.get("doctrine_comparison") or {}
    m=(dc.get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    if m.get("primary_model")!=MODERN_10:return None
    chart=analysis.get("chart") or {}
    view=((dc.get("profile_evidence_v31") or {}).get("systems") or {}).get("REGIOMONTANUS") or {}
    facts=view.get("planet_facts") or {}
    cusps=view.get("cusps") or []
    epoch=chart.get("jd_ut")
    if (set(facts)!=set(PLANETS) or not number(epoch) or len(cusps)!=12
        or not all(valid_lon(x) for x in cusps)
        or len(chart.get("cusps") or [])!=12
        or not all(angle_close(x,y) for x,y in zip(cusps,chart["cusps"]))):
        return {"status":"UNAVAILABLE","reason":"ARCHIVED_MODERN_10_GEOMETRY_INCOMPLETE",
                "authority":"DISPLAY_CONTEXT_ONLY","rows":[]}
    for p in PLANETS:
        f=facts[p]
        if (f.get("planet")!=p or f.get("doctrine_id")!=MODERN_10
            or not close(f.get("jd_ut"),epoch) or not valid_lon(f.get("longitude"))
            or not number(f.get("speed_longitude"))):
            return {"status":"UNAVAILABLE","reason":"ARCHIVE_PLANET_IDENTITY_MISMATCH",
                    "authority":"DISPLAY_CONTEXT_ONLY","rows":[]}
    for p,v in (chart.get("planets") or {}).items():
        if p in PLANETS and (not angle_close(v.get("longitude"),facts[p]["longitude"])
                or not close(v.get("speed_longitude"),facts[p]["speed_longitude"])):
            return {"status":"UNAVAILABLE","reason":"ARCHIVE_COMMON_GEOMETRY_MISMATCH",
                    "authority":"DISPLAY_CONTEXT_ONLY","rows":[]}
    branches=(m.get("systems") or {}).get("REGIOMONTANUS") or {}
    primary=branches.get("PRIMARY") or {}
    conditions=primary.get("conditions") or {}
    dom=dict(profile.domicile_rulers);ex={s:p for p,s in EXALT.items()}
    def row(id,kind,lon,speed,source,variant=None,house=None,dignity=None):
        sign=SIGNS[int(lon//30)] if valid_lon(lon) else None
        opposite=SIGNS[(SIGNS.index(sign)+6)%12] if sign else None
        d=dignity or {}
        return {"id":id,"kind":kind,"longitude":lon,"sign":sign,
            "degree_in_sign":lon%30 if sign else None,
            "occupied_house":house if house is not None else occupied(lon,cusps),
            "speed_longitude":speed,"motion":("RETROGRADE" if speed<0 else "DIRECT" if speed>0 else "ZERO_SPEED") if number(speed) else None,
            "sign_rulers":{"domicile":dom.get(sign),"exaltation":ex.get(sign),
                "detriment":dom.get(opposite),"fall":ex.get(opposite),
                "triplicity":None,"term":None,"face":None},
            "own_dignity":{"domicile":d.get("domicile"),"detriment":d.get("detriment"),
                "exaltation":d.get("exaltation"),"fall":d.get("fall"),
                "triplicity":None,"term":None,"face":None} if kind=="PLANET" else None,
            "numerical_strength":None,"almuten":None,"variant":variant,"source":source}
    rows=[]
    for p in PLANETS:
        f=facts[p];c=conditions.get(p) or {}
        lon=f["longitude"];sign=SIGNS[int(lon//30)];house=occupied(lon,cusps)
        dg=c.get("dignity_context") or {}
        # The configured exclusive domicile model is the same as the
        # table. Unknown dignity families must remain unknown.
        if c.get("sign")!=sign or c.get("occupied_house")!=house:dg={}
        dg={**dg,"domicile":dom[sign]==p,
            "detriment":dom[SIGNS[(SIGNS.index(sign)+6)%12]]==p}
        rows.append(row(p,"PLANET",lon,f["speed_longitude"],"ARCHIVED_MODERN_10",house=house,dignity=dg))
    variants={"nodes":{},"lilith":{}}
    error=None
    try:
        from .modern_affetics_v1 import collect_point_variants
        native=matching_native_chart(analysis,facts,cusps,epoch)
        calculated=collect_point_variants(native)
        if not close(calculated.get("epoch_jd"),epoch):raise ValueError("Point epoch mismatch")
        for family in variants:
            for v,r in (calculated.get(family) or {}).items():
                if r.get("status")=="READY" and valid_lon(r.get("longitude")):
                    variants[family][v]={"longitude":r["longitude"],
                        "speed_longitude":r.get("speed_longitude") if number(r.get("speed_longitude")) else None,
                        "source":"SWISS_EPHEMERIS_RECOMPUTED_MATCHED_ARCHIVE_EPOCH"}
                else:variants[family][v]={"longitude":None,"speed_longitude":None,
                    "source":"UNAVAILABLE","reason":r.get("reason")}
        if calculated.get("error"):error=calculated["error"]
    except Exception as exc:
        error=type(exc).__name__+": "+str(exc)[:240]
    # Archived nodes, when present, take precedence. Speed from recomputation
    # is usable only if the same variant agrees at the same epoch.
    pc=primary.get("point_context") or {}
    if close(pc.get("epoch_jd"),epoch):
        points=pc.get("points") or {}
        for v in ("MEAN","TRUE"):
            north=points.get("NORTH_NODE_"+v);south=points.get("SOUTH_NODE_"+v)
            if not valid_lon(north):continue
            if valid_lon(south) and not angle_close(south,(north+180)%360):continue
            prev=variants["nodes"].get(v) or {}
            variants["nodes"][v]={"longitude":north,
                "speed_longitude":prev.get("speed_longitude") if angle_close(prev.get("longitude"),north) else None,
                "source":"ARCHIVED_POINT_CONTEXT"}
    def point(id,variant,raw):
        return row(id,"POINT",raw.get("longitude"),raw.get("speed_longitude"),
                   raw.get("source","UNAVAILABLE"),variant=variant)
    node_rows={}
    for v in ("MEAN","TRUE"):
        raw=variants["nodes"].get(v) or {}
        n=point("NORTH_NODE",v,raw)
        south={**raw,"longitude":(raw["longitude"]+180)%360 if valid_lon(raw.get("longitude")) else None}
        node_rows[v]=[n,point("SOUTH_NODE",v,south)]
    lilith_rows={v:point("LILITH",v,variants["lilith"].get(v) or {})
                  for v in ("MEAN","OSCULATING")}
    angles=[row(id,"ANGLE",cusps[h-1],None,"ARCHIVED_CUSP",house=h)
            for id,h in (("ASC",1),("IC",4),("DSC",7),("MC",10))]
    rows+=node_rows["MEAN"]+[lilith_rows["MEAN"]]+angles
    assert tuple(r["id"] for r in rows)==PLANETS+POINT_IDS
    role_houses={}
    for bid,b in branches.items():
        roles=(b.get("binding") or {}).get("roles") or {}
        role_houses[bid]={k:{"house":v.get("radical_house"),"planet":v.get("planet")}
                           for k,v in roles.items()}
    return {"status":"READY" if all(valid_lon(r["longitude"]) for r in rows) else "PARTIAL",
        "model":MODERN_10,"epoch_jd":epoch,"house_system":"REGIOMONTANUS",
        "rows":rows,"node_variants":node_rows,"lilith_variants":lilith_rows,
        "display_defaults":{"nodes":"MEAN","lilith":"MEAN"},
        "display_selection_is_not_doctrine":True,
        "role_houses":role_houses,"recomputation_error":error,
        "authority":"DISPLAY_CONTEXT_ONLY_NO_NEW_OUTCOME_EVIDENCE",
        "terminal_authority":False}

def add(packet,analysis):
    if packet is None:return None
    evidence=build(analysis)
    if evidence is None:return packet
    packet["facts"][FID]=evidence
    ids=[FID]
    for k in ("PARAM:MODERN_EXPERT:QUESTION","PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT"):
        if k in packet["facts"]:ids.append(k)
    packet["sections"][SECTION]=ids
    return packet

def validate_point_section(packet,draft):
    if SECTION not in packet.get("sections",{}):return draft
    row=next((x for x in draft["paragraphs"] if x.get("section")==SECTION),None)
    if row is None or FID not in row["fact_ids"]:raise ValueError("AFFETICS_17 citation missing")
    text=row["text"].casefold()
    if not all(x in text for x in ("вузл","ліліт","кут")):
        raise ValueError("POINT_CONTEXT must address nodes, Lilith and angles")
    return draft


# HORAR_AFFETICS_V6_AI
_build_before_affetics_v6=build
RULES += """
MODERN_10_AFFETICS_V6 is the configured weighted display profile, not a
certified Lavoie doctrine. Use its actual own_dignity, numerical_strength
and degree almuten as contextual facts only. A partial score is not a full
strength assessment. Point degree_almuten describes the ruler of a degree,
not planetary dignity or a point's own strength. Preserve primary judgment.
"""
def build(analysis):
    result=_build_before_affetics_v6(analysis)
    if not result or result.get("status") not in ("READY","PARTIAL"):return result
    from horary_engine.modern_affetics_v6 import evaluate,degree_affetics
    view=analysis["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    try:
        native=matching_native_chart(analysis,view["planet_facts"],view["cusps"],result["epoch_jd"])
        packet=evaluate(native)
    except Exception as exc:
        result["affetics_v6_error"]=type(exc).__name__+": "+str(exc)[:240]
        return result
    seen=set()
    all_rows=result["rows"]+[r for v in result["node_variants"].values() for r in v]+list(result["lilith_variants"].values())
    for r in all_rows:
        if id(r) in seen:continue
        seen.add(id(r))
        if not valid_lon(r["longitude"]):continue
        if r["kind"]=="PLANET":
            data=packet["rows"][r["id"]]
            if not angle_close(data["longitude"],r["longitude"]):raise ValueError("V6 AI geometry mismatch")
            r["own_dignity"]=data["own"]
            r["numerical_strength"]=data["strength"]
            r["almuten"]=data["almuten"]
            r["accidental"]=data["accidental"]
        else:
            data=degree_affetics(r["longitude"],packet["sect"])
            r["degree_almuten"]=data["almuten"]
        r["sign_rulers"]=data["rulers"]
        r["affetics_version"]=data["version"]
    result["affetics_profile"]=packet["version"]
    return result
