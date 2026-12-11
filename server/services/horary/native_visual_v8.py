"""Independent, immutable visual evidence; no house/role/judgment inference."""
import logging
from datetime import datetime
from math import isclose

KEY = "native_visual_v8"
NAMES = ("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Uranus","Neptune","Pluto")

def near(a,b,tol=1e-7):
    return isclose(float(a),float(b),rel_tol=0,abs_tol=tol)

def lon(a,b):
    return abs((float(a)-float(b)+180)%360-180)<1e-6

def build_visual(a):
    from horary_engine.dual_chart import build_dual_chart, chart_planet_facts
    from horary_engine.doctrine_profiles import MODERN_10
    from horary_engine.modern_affetics_v6 import evaluate, point_affetics
    from .modern_affetics_v1 import collect_point_variants
    e=a["event"]; old=a["chart"]
    dt=datetime.fromisoformat(e["utc_datetime"].replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing UTC offset")
    native=build_dual_chart(dt,e["latitude"],e["longitude"],b"R")[MODERN_10]
    if set(native.planets)!=set(NAMES) or not near(native.jd_ut,old["jd_ut"]):
        raise ValueError("Visual epoch/body mismatch")
    if len(old["cusps"])!=12 or not all(lon(x,y) for x,y in zip(native.cusps,old["cusps"])):
        raise ValueError("Visual cusp mismatch")
    if not set(NAMES[:7]).issubset(old["planets"]):
        raise ValueError("Incomplete original chart")
    for p,v in old["planets"].items():
        if p in NAMES:
            n=native.planets[p]
            if not (lon(n.longitude,v["longitude"]) and near(n.speed_longitude,v["speed_longitude"])):
                raise ValueError("Visual planet mismatch: "+p)
    packet=evaluate(native)
    variants=collect_point_variants(native)
    packet["point_variants"]=variants
    packet["points"]=point_affetics(native.cusps,{**variants,"sect":packet["sect"]})
    facts={p:chart_planet_facts(native,MODERN_10,p) for p in NAMES}
    for p,row in facts.items():
        matches=[i+1 for i,c in enumerate(native.cusps) if (row["longitude"]-c)%360<(native.cusps[(i+1)%12]-c)%360]
        row["house_longitude_only"]=matches[0] if len(matches)==1 else None
        if not lon(packet["rows"][p]["longitude"],row["longitude"]):
            raise ValueError("Native affetics mismatch: "+p)
    return {"version":"HORAR_NATIVE_VISUAL_V8","status":"READY","scope":"ASTRONOMICAL_VISUAL_ONLY",
            "terminal_authority":False,"jd_ut":native.jd_ut,"cusps":list(native.cusps),
            "asc":native.asc,"mc":native.mc,"planet_facts":facts,"native_affetics_v6":packet}

def complete(g):
    if not isinstance(g,dict):
        return False
    packet=g.get("native_affetics_v6") or {}
    return (set(g.get("planet_facts") or {})==set(NAMES) and
            set(packet.get("rows") or {})==set(NAMES) and bool(packet.get("points")))

def attach(result):
    from .models import CompletedAnalysis, HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    if not isinstance(result,CompletedAnalysis):
        return result
    a=result.analysis.model_dump(mode="json")
    dc=a.get("doctrine_comparison") or {}
    geo=((dc.get("profile_evidence_v31") or {}).get("systems") or {}).get("REGIOMONTANUS")
    if complete(geo):
        return result
    if complete(dc.get(KEY)):
        return result
    try:
        g=build_visual(a)
    except Exception as exc:
        logging.getLogger(__name__).exception("Native visual recovery failed")
        g={"version":"HORAR_NATIVE_VISUAL_V8","status":"UNAVAILABLE","scope":"ASTRONOMICAL_VISUAL_ONLY",
           "terminal_authority":False,"reason":type(exc).__name__+": "+str(exc)[:240]}
    payload=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(update={"doctrine_comparison":{**dc,KEY:g}}).model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    # Do not let an independent visual calculation acquire decision authority.
    original=a.copy(); updated=out.analysis.model_dump(mode="json")
    original.pop("doctrine_comparison",None); updated.pop("doctrine_comparison",None)
    if original!=updated or getattr(out,"primary_result",None)!=getattr(result,"primary_result",None):
        logging.getLogger(__name__).error("Visual attachment would change native result; keeping original")
        return result
    return out
