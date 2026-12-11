"""HORAR_COMPARISON_V70: grounded comparison and one bounded regeneration."""
from .explanation import GroundedFact,ExplanationError

ID="PARAM:V70:HOUSE_CONTEXT"
def house_class(h):
    if h in (1,4,7,10):return "ANGULAR"
    if h in (2,5,8,11):return "SUCCEDENT"
    if h in (3,6,9,12):return "CADENT"
    return None

def house_context(comparison):
    systems=comparison["systems"]
    # HORAR_V78_COMPARISON_CONTRACT: V75 legitimately withholds the old
    # event comparator for symbolic-only / derived-owner calculations.
    if comparison.get("status")=="NOT_EVALUATED":
        if (systems or comparison.get("primary_system")!="REGIOMONTANUS"
                or not isinstance(comparison.get("reason"),str) or not comparison["reason"]):
            raise ValueError("Invalid withheld house comparison contract")
        return {"authority":"DIAGNOSTIC_ONLY","status":"NOT_EVALUATED",
                "reason":comparison["reason"],"primary_system":comparison["primary_system"],
                "judgment_comparison":comparison.get("judgment_comparison"),
                "systems":{},"verdicts":{},"differences":[],"role_angularity_changes":[],
                "canonical_judgment_changed":False}
    expected={"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"}
    if (set(systems)!=expected or comparison.get("primary_system")!="REGIOMONTANUS"
            or set(comparison.get("verdicts") or {})!=expected):
        raise ValueError("Incomplete evaluated house comparison contract")
    primary=systems[comparison["primary_system"]]
    selected={}
    for name,row in systems.items():
        selected[name]={k:row.get(k) for k in ("subject_significator","event_significator",
            "house_rulers","cusps","planet_houses_longitude_only")}
        selected[name]["judgment_status"]=row["judgment"]["status"]
    changes=[]
    for name,row in systems.items():
        if name==comparison["primary_system"]:continue
        for role,field in (("SUBJECT","subject_significator"),("MATTER","event_significator")):
            planet=primary.get(field)
            if planet!=row.get(field) or not planet:continue
            a=primary["planet_houses_longitude_only"].get(planet)
            b=row["planet_houses_longitude_only"].get(planet)
            x,y=house_class(a),house_class(b)
            if x and y and x!=y:
                changes.append({"system":name,"role":role,"planet":planet,
                    "primary_house":a,"alternative_house":b,
                    "primary_class":x,"alternative_class":y})
    return {"authority":"DIAGNOSTIC_ONLY","primary_system":comparison["primary_system"],
            "judgment_comparison":comparison["judgment_comparison"],
            "verdicts":comparison["verdicts"],"systems":selected,
            "differences":comparison["differences"],"role_angularity_changes":changes,
            "position_basis":"LONGITUDE_ONLY_NOT_FULL_ACCIDENTAL_STRENGTH",
            "canonical_judgment_changed":False}

def enrich(completed,payload):
    c=completed.analysis.house_system_comparison
    if not c or ID in payload.fact_ids:return payload
    fact=GroundedFact(fact_id=ID,category="CHART_PARAMETER",
        value={"authority":"diagnostic","value":house_context(c)},
        source="analysis.house_system_comparison")
    return payload.model_copy(update={"qualifying_evidence":payload.qualifying_evidence+(fact,)})

def narrator_guidance(payload):
    ids=payload.fact_ids
    guide="""
HORAR_COMPARISON_V70
Return exactly {"text":"...","cited_fact_ids":["..."]}, no other fields.
Describe canonical evidence with explicit short clauses; do not use ambiguous
negation such as "Бракує ... підтвердженого механізму". If canonical direct
perfection is not verified, say "Пряма перфекція не підтверджена" with its
actual supporting facts. Do not equate missing certification with a negative
outcome. Keep canonical roles, physical houses and author roles distinct.
"""
    if "PARAM:V63:HISTORICAL:LILLY" in ids or "PARAM:V63:HISTORICAL:FRAWLEY" in ids:
        guide+="""
For each supplied PARAM:V63:HISTORICAL author fact, state its distinct
historical result and the recorded admission limitation in a short separate
sentence, and cite that exact fact ID. Do not imply full author doctrine or
a terminal result from geometry. Do not invent an author that is not supplied.
"""
    if ID in ids:
        guide+="""
For three-house comparison cite PARAM:PROFILE_V25:HOUSES and
PARAM:V70:HOUSE_CONTEXT. If HOUSE_CONTEXT.status is NOT_EVALUATED, the
legacy event comparison was explicitly withheld; do not assert that any
legacy system result was calculated. The separate V78 contextual fact
may contain calculated systems; keep its scope and authority distinct.
Otherwise state whether the formal statuses are evaluable;
three NOT_EVALUABLE statuses are not three confirmations of an outcome.
Use actual changes in role_angularity_changes to explain that geometric
house placement can differ even when formal comparison is CONSISTENT.
Separate these alternative diagnostics from the primary Regiomontanus roles.
Do not assert full accidental strength from longitude-only house sectors.
No majority vote and no switch of canonical judgment.
"""
    return guide

def generate_checked(provider,prompt,payload,validate):
    """Retry validation failure once with same immutable data and full gate.
    Never retry a network exception; never repair or sanitize rejected text.
    """
    required={i for i in ("PARAM:V63:HISTORICAL:LILLY","PARAM:V63:HISTORICAL:FRAWLEY",
                          "PARAM:PROFILE_V25:HOUSES",ID) if i in payload.fact_ids}
    for attempt in range(2):
        raw=provider.generate(system_prompt=prompt,payload=payload)
        try:
            text,ids=validate(raw,payload)
            if not required<=set(ids):
                raise ValueError("V70 comparison evidence not cited: "+",".join(sorted(required-set(ids))))
            return text,ids
        except (ValueError,ExplanationError) as exc:
            if attempt:raise
            if isinstance(exc,ExplanationError) and getattr(exc,"code",None)!="AI_EXPLANATION_GROUNDING_REJECTED":raise
            # Bounded rejection diagnostic, no raw model reply embedded.
            import logging
            logging.getLogger(__name__).warning("HORAR_V70_REGENERATE type=%s code=%s",type(exc).__name__,getattr(exc,"code",""))
            prompt+="\nPrevious response failed schema, citation or canonical authority validation. Generate a NEW concise JSON response using only the supplied facts. Use explicit negation and separate author and house-system statuses. Required comparison citations: "+",".join(sorted(required))
