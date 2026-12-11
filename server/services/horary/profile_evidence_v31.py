"""V31: ten-planet astronomical evidence and explicit full reception scope.
The existing terminal judgment is never relabelled as a modern judgment.
"""
from collections.abc import Mapping
from math import isclose
from .explanation import GroundedFact

SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
SYSTEMS={"REGIOMONTANUS":b"R","PLACIDUS":b"P","WHOLE_SIGN":b"W"}
def full_reception(chart,planet_a,planet_b):
    from horary_engine.reception import evaluate_mutual_reception
    from horary_engine.significator_condition import chart_sect
    a,b=(chart.planets[p].longitude%360 for p in (planet_a,planet_b))
    sect=chart_sect(chart)
    if sect not in ("DAY","NIGHT"):
        return {"status":"SECT_UNAVAILABLE","mutual":None}
    if planet_a==planet_b:
        return {"status":"SAME_PLANET_ROLE_COLLISION","mutual":None,"sect":sect}
    result=evaluate_mutual_reception(planet_a,SIGNS[int(a//30)],planet_b,SIGNS[int(b//30)],
        planet_a_degree=a%30,planet_b_degree=b%30,sect=sect).to_dict()
    return {"status":"FULL_TRADITIONAL_RECEPTION_DIAGNOSTIC",**result}

def build(event,chart,house,significators,compare_houses=False):
    from horary_engine.dual_chart import build_dual_chart,chart_planet_facts
    from horary_engine.doctrine_profiles import MODERN_10,TRADITIONAL_7,get_doctrine_profile
    from horary_engine.dual_significators import resolve_doctrine_significators
    from horary_engine.dual_aspect_evidence import doctrine_aspect_geometry
    from itertools import combinations
    profile=get_doctrine_profile(MODERN_10)
    systems={}
    for name,code in SYSTEMS.items():
        if name!="REGIOMONTANUS" and not compare_houses:continue
        views=build_dual_chart(event.utc_datetime,event.latitude,event.longitude,code)
        trad,modern=views[TRADITIONAL_7],views[MODERN_10]
        if trad.jd_ut!=chart.jd_ut or any(trad.planets[p]!=chart.planets[p] for p in chart.planets):
            raise ValueError("V31 astronomical identity mismatch")
        if name=="REGIOMONTANUS" and tuple(trad.cusps)!=tuple(chart.cusps):
            raise ValueError("V31 primary cusp mismatch")
        if set(modern.planets)!=set(profile.planets):raise ValueError("V31 ten planet set mismatch")
        signs=tuple(SIGNS[int(c%360//30)] for c in modern.cusps)
        selection=resolve_doctrine_significators(MODERN_10,signs,house)
        positions={}
        for p in profile.planets:
            row=chart_planet_facts(modern,MODERN_10,p)
            row["distance"]=modern.planets[p].distance
            matches=[i+1 for i,c in enumerate(modern.cusps) if (row["longitude"]-c)%360<(modern.cusps[(i+1)%12]-c)%360]
            row["house_longitude_only"]=matches[0] if len(matches)==1 else None
            positions[p]=row
        systems[name]={"cusps":list(modern.cusps),"asc":modern.asc,"mc":modern.mc,
            "planet_facts":positions,"candidate_house_rulers":[profile.ruler_of(s) for s in signs],
            "candidate_significators":selection.get("candidate_significators"),
            "judgment":None,"status":"MODERN_DOCTRINE_UNRESOLVED"}
        if name=="REGIOMONTANUS":
            systems[name]["aspect_geometry"]=[doctrine_aspect_geometry(MODERN_10,modern,a,b)
                for a,b in combinations(profile.planets,2)]
    return {"version":"HORAR_PROFILE_EVIDENCE_V31","status":"DIAGNOSTIC_ONLY",
        "standard_terminal_policy":"EXISTING_TRADITIONAL_ENGINE",
        "modern_terminal_certified":False,"modern_profile":profile.describe(),"systems":systems,
        "full_traditional_reception":full_reception(chart,significators.querent.planet,significators.quesited.planet)}

def enrich(completed,payload):
    report=(completed.analysis.doctrine_comparison or {}).get("profile_evidence_v31")
    if not report:return payload
    facts=[]
    def add(id,label,value,meaning):
        facts.append(GroundedFact(fact_id="PARAM:V31:"+id,category="CHART_PARAMETER",
            value={"label":label,"value":value,"meaning":meaning,"group":"profile_evidence","priority":"support","authority":"diagnostic"},
            source="analysis.doctrine_comparison.profile_evidence_v31"))
    if report.get("status")!="DIAGNOSTIC_ONLY":
        add("UNAVAILABLE","Додатковий профіль",report,"Unavailable; do not infer missing data.")
    else:
        add("RECEPTION","Повна традиційна рецепція",report["full_traditional_reception"],
            "Five-family degree-based traditional diagnostic, separate from the canonical judgment reception scope. Do not mix the two scopes.")
        for name,system in report["systems"].items():
            add(name,"Сучасний профіль "+name,system,
                "Ten-planet geometry and configured candidate rulers; no modern terminal verdict or admitted mechanism.")
    return payload.model_copy(update={"decisive_evidence":payload.decisive_evidence+tuple(f for f in facts if f.fact_id not in payload.fact_ids)})


# HORAR_AFFETICS_V6_ARCHIVE
_build_before_affetics_v6=build
def build(event,chart,house,significators,compare_houses=False):
    result=_build_before_affetics_v6(event,chart,house,significators,compare_houses)
    from horary_engine.dual_chart import build_dual_chart
    from horary_engine.doctrine_profiles import MODERN_10
    from horary_engine.modern_affetics_v6 import evaluate,point_affetics
    from .modern_affetics_v1 import collect_point_variants
    from math import isclose
    for name,view in result.get("systems",{}).items():
        if name!="REGIOMONTANUS":continue
        native=build_dual_chart(event.utc_datetime,event.latitude,event.longitude)[MODERN_10]
        facts=view["planet_facts"]
        if native.jd_ut!=chart.jd_ut or list(native.cusps)!=view["cusps"] or set(native.planets)!=set(facts):
            raise ValueError("V6 archive geometry mismatch")
        for p,row in facts.items():
            n=native.planets[p]
            if not (abs((n.longitude-row["longitude"]+180)%360-180)<1e-6 and isclose(n.speed_longitude,row["speed_longitude"],abs_tol=1e-7)):
                raise ValueError("V6 archive planet mismatch "+p)
        packet=evaluate(native)
        variants=collect_point_variants(native)
        packet["point_variants"]=variants
        packet["points"]=point_affetics(native.cusps,{**variants,"sect":packet["sect"]})
        view["native_affetics_v6"]=packet
    return result
