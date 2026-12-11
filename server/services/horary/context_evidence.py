"""Read-only, source-labelled traditional dignity diagnostics.

Uses the Ptolemaic table as reproduced in Lilly/Zadkiel (1852), not a new
event judgment policy. No real-world event prediction or timing is computed.
"""
from math import isfinite

POLICY="LILLY_PTOLEMAIC_1852_RECEPTION_DIAGNOSTIC_V1"
SOURCE={
    "work":"William Lilly, Christian Astrology, essential dignities and reception",
    "table_edition":"1852 Zadkiel edition, pp. 72–73, online transcription",
    "table_url":"https://umbrielastrology.com/library/lilly-table-of-dignities.html",
    "definition_url":"https://zodiac.stream/library/lilly/21-of-severall-termes-aspects-words-of-art-accidents-and-other-materiall/",
    "editorial_choice":"Taurus Saturn term ends at 26°, correcting the printed 20° as noted by the transcription; half-open degree intervals.",
}
PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")
SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
DOM=("Mars","Venus","Mercury","Moon","Sun","Mercury","Venus","Mars","Jupiter","Saturn","Saturn","Jupiter")
EXALT=("Sun","Moon",None,"Jupiter",None,"Mercury","Saturn",None,None,"Mars",None,"Venus")
TRIP_DAY=("Sun","Venus","Saturn","Mars")
TRIP_NIGHT=("Jupiter","Moon","Mercury","Mars")
TERMS=(
    (("Jupiter",6),("Venus",14),("Mercury",21),("Mars",26),("Saturn",30)),
    (("Venus",8),("Mercury",15),("Jupiter",22),("Saturn",26),("Mars",30)),
    (("Mercury",7),("Jupiter",14),("Venus",21),("Saturn",25),("Mars",30)),
    (("Mars",6),("Jupiter",13),("Mercury",20),("Venus",27),("Saturn",30)),
    (("Saturn",6),("Mercury",13),("Venus",19),("Jupiter",25),("Mars",30)),
    (("Mercury",7),("Venus",13),("Jupiter",18),("Saturn",24),("Mars",30)),
    (("Saturn",6),("Venus",11),("Jupiter",19),("Mercury",24),("Mars",30)),
    (("Mars",6),("Jupiter",14),("Venus",21),("Mercury",27),("Saturn",30)),
    (("Jupiter",8),("Venus",14),("Mercury",19),("Saturn",25),("Mars",30)),
    (("Venus",6),("Mercury",12),("Jupiter",19),("Mars",25),("Saturn",30)),
    (("Saturn",6),("Mercury",12),("Venus",20),("Jupiter",25),("Mars",30)),
    (("Venus",8),("Jupiter",14),("Mercury",20),("Mars",26),("Saturn",30)),
)
FACE_ORDER=("Mars","Sun","Venus","Mercury","Moon","Saturn","Jupiter")

def position_dignities(longitude,sect):
    if type(longitude) not in (int,float) or not isfinite(longitude):
        raise ValueError("Invalid longitude")
    if sect not in ("DAY","NIGHT","UNRESOLVED"):
        raise ValueError("Invalid sect")
    longitude=longitude%360
    sign=int(longitude//30)
    degree=longitude-sign*30
    return {
        "sign":SIGNS[sign],"degree":degree,
        "domicile":DOM[sign],"exaltation":EXALT[sign],
        "triplicity":None if sect=="UNRESOLVED" else
            (TRIP_DAY if sect=="DAY" else TRIP_NIGHT)[sign%4],
        "term":next(p for p,end in TERMS[sign] if degree<end),
        "face":FACE_ORDER[int(longitude//10)%7],
        "detriment":DOM[(sign+6)%12],"fall":EXALT[(sign+6)%12],
    }

def solar_sect(chart):
    """Use geometric solar altitude, not civil sunrise or the cusp sign."""
    try:
        import swisseph as swe
        sun=chart["planets"]["Sun"]
        _,alt,_=swe.azalt(chart["jd_ut"],swe.ECL2HOR,
             (chart["longitude"],chart["latitude"],0.0),0.0,0.0,
             (sun["longitude"],sun["latitude"],sun["distance"]))
        if not isfinite(alt):
            raise ValueError("nonfinite altitude")
        # A near-horizon chart is intentionally not given a false precision.
        sect="UNRESOLVED" if abs(alt)<1e-7 else "DAY" if alt>0 else "NIGHT"
        return {"sect":sect,"solar_true_altitude_deg":alt,"method":"SWISSEPH_GEOMETRIC_ALTITUDE"}
    except (ImportError,KeyError,ValueError,TypeError,RuntimeError) as exc:
        return {"sect":"UNRESOLVED","solar_true_altitude_deg":None,
                "method":"SOLAR_ALTITUDE_UNAVAILABLE","reason":type(exc).__name__}

def pair_reception(chart,a,b,sect):
    if a not in PLANETS or b not in PLANETS or a==b:
        return {"status":"NOT_EVALUABLE","reason":"DISTINCT_CLASSICAL_PLANETS_REQUIRED","policy":POLICY}
    positions={p:position_dignities(chart["planets"][p]["longitude"],sect) for p in (a,b)}
    fields=("domicile","exaltation","triplicity","term","face")
    evaluated=[f for f in fields if f!="triplicity" or sect!="UNRESOLVED"]
    def direction(receiver,received):
        pos=positions[received]
        return {"receiver":receiver,"received":received,"received_sign":pos["sign"],
            "received_degree":pos["degree"],
            "reception_types":[f for f in evaluated if pos[f]==receiver],
            "by_family":{f:(pos[f]==receiver if f in evaluated else None) for f in fields},
            "negative_dignities":[f for f in ("detriment","fall") if pos[f]==receiver]}
    ab,ba=direction(a,b),direction(b,a)
    # "Mutual by evaluated families" is not a verdict or a strength score.
    return {"status":"COMPLETE" if len(evaluated)==5 else "PARTIAL",
        "policy":POLICY,"sect":sect,"evaluated_families":evaluated,
        "unevaluated_families":[f for f in fields if f not in evaluated],
        "directions":[ab,ba],"mutual_in_evaluated_families":bool(ab["reception_types"] and ba["reception_types"]),
        "authority":"HISTORICAL_DIAGNOSTIC_ONLY"}

def context_report(chart,contexts,generic):
    """Summarize existing independent pairs without promoting diagnostic data."""
    sect=solar_sect(chart)
    rows=[]
    def add(key,ctx,sig):
        if not isinstance(sig,dict):return
        a,b=sig.get("querent") or {},sig.get("quesited") or {}
        p,q=a.get("planet"),b.get("planet")
        if not p or not q:return
        perf=ctx.get("perfection") or {}
        pom=perf.get("perfection_of_matter") or {}
        rows.append({
            "context_id":key,"subject_house":a.get("radical_house"),"event_house":b.get("radical_house"),
            "subject_planet":p,"event_planet":q,
            "calculation_status":ctx.get("status"),
            "aspect_geometry":ctx.get("aspect_geometry") or {},
            "aspect_motion":ctx.get("aspect_motion") or {},
            "perfection_status":pom.get("status"),
            "direct_status":(perf.get("direct") or {}).get("status"),
            "translations":[{"planet":x.get("translator"),"status":x.get("status")} for x in perf.get("translations",[])],
            "collections":[{"planet":x.get("collector"),"status":x.get("status")} for x in perf.get("collections",[])],
            "reception":pair_reception(chart,p,q,sect["sect"]),
            "authority":"DIAGNOSTIC_ONLY","event_interpretation_allowed":False,
        })
    add("GENERIC_QUERY",generic,generic.get("significators"))
    for system in ("lilly","frawley","operator_advisory","operator_subject"):
        ctx=contexts.get(system) or {}
        if ctx.get("status")!="MATHEMATICAL_EVALUATED":continue
        add(system.upper(),ctx,ctx.get("significators"))
        for extra in ctx.get("additional_event_results",[]):
            if extra.get("status")=="MATHEMATICAL_EVALUATED":
                add(system.upper()+"_H"+str(extra.get("event_house")),extra,extra.get("significators"))
    return {"schema_version":"HORAR_CONTEXT_EVIDENCE_V14","source":SOURCE,
        "reception_policy":POLICY,"sect":sect,"contexts":rows,
        "method_scope":"SHARED_LILLY_DIGNITY_DIAGNOSTIC_NOT_INDEPENDENT_FRAWLEY_RECEPTION_DOCTRINE",
        "event_interpretation_allowed":False,"event_timing_available":False}
