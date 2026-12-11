"""Independent comparison switches and ten-planet geometry evidence.

No new rulership, orb, or terminal doctrine is invented by this bridge.
"""
from collections.abc import Mapping
from .explanation import GroundedFact

PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Uranus","Neptune","Pluto")
VERSION="HORAR_COMPARISON_PROFILES_V25"

def report(chart,requested,contexts):
    planets=chart.get("planets") or {}
    present=[p for p in PLANETS if p in planets]
    result={"version":VERSION,"requested":bool(requested),"primary_house_system":"REGIOMONTANUS",
        "standard_profile":{"requested_planets":list(PLANETS),"geometry_planets":present,
        "geometry_complete":len(present)==10,"terminal_policy":"EXISTING_TRADITIONAL_ENGINE",
        "ten_planet_terminal_certified":False}}
    if requested:
        result["authors"]={}
        for key in ("lilly","frawley"):
            ctx=(contexts or {}).get(key) or {}
            result["authors"][key]={"house_system":"REGIOMONTANUS",
                "status":ctx.get("status","UNAVAILABLE"),
                "event_interpretation_allowed":ctx.get("event_interpretation_allowed") is True,
                "prediction_certified":ctx.get("prediction_certified") is True,
                "terminal_judgment":None,
                "reason":ctx.get("reason"),
                "context":ctx}
    return result

def enrich(completed,payload):
    a=completed.analysis
    comparison=(a.doctrine_comparison or {}).get("profiles_v25")
    facts=[]
    def add(id,label,value,meaning):
        facts.append(GroundedFact(fact_id="PARAM:PROFILE_V25:"+id,category="CHART_PARAMETER",
            value={"label":label,"value":value,"meaning":meaning,"group":"profile_comparison","priority":"support","authority":"diagnostic"},
            source="analysis.saved_profile_evidence_v25"))
    if comparison:
        add("MODE","Режим розрахунку",comparison,"Independent author contexts are not terminal judgments unless actually certified.")
    if a.house_system_comparison:
        c=a.house_system_comparison
        add("HOUSES","Порівняння систем домів",{"verdicts":c.get("verdicts"),"differences":c.get("differences"),
            "judgment_comparison":c.get("judgment_comparison"),"status":c.get("status"),
            "reason":c.get("reason")},"Same deterministic doctrine in different house systems; not Lilly versus Frawley.")
    for p in PLANETS[7:]:
        row=(a.chart.get("planets") or {}).get(p)
        if isinstance(row,Mapping):
            add(p.upper(),p+" — геометрія",dict(row),"Saved astronomical geometry only; no certified modern rulership, dignity or terminal mechanism.")
    extra=tuple(f for f in facts if f.fact_id not in payload.fact_ids)
    return payload.model_copy(update={"decisive_evidence":payload.decisive_evidence+extra}) if extra else payload

GUIDANCE="""
V25: comparison modes are independent. If PROFILE_V25:MODE requests author
comparison, briefly compare the actual independently supplied author contexts
in the same prose. Explicitly say when a terminal judgment is unavailable;
mathematical contact is not an author verdict. If no author comparison was
requested, do not add an author comparison. If PROFILE_V25:HOUSES exists,
mention a material change only when relevant, without equating house systems
to authors. If its status is NOT_EVALUATED, report the legacy comparison
limitation; do not invent verdicts or confuse it with V78 contextual results. Outer planet geometry alone does not certify modern rulership,
reception, perfection or a terminal conclusion. No majority vote.
"""
