"""Expert synthesis guidance and conservative terminology guard."""
import re
from .explanation import GroundedFact

VERSION="HORAR_EXPERT_SYNTHESIS_V20_V21"
GUIDANCE="""
EXPERT SYNTHESIS V20 — use the seven verified table rows, not just judgment statuses.
Write concise Ukrainian, with distinct sections and no repeated verdict.
Summary: answer status only, then the main chart-based reason.
Significators: roles, actual houses, own dignities and debilities; distinguish ownership of a degree from own dignity. Do not use the term peregrine or its translations: name the actual listed dignities instead.
Reception: distinguish canonical evaluated reception from diagnostic degree-ruler relations. Use each direction separately. A planet located in another planet's dignity is the located planet, not the ruler; do not reverse the relationship. No self-reception as interpersonal evidence.
For the principal planets explain their domicile dispositors and any relevant mutual dependency from the supplied EXPERT_LINK rows. Cite the exact supplied fact IDs/tokens. Interpret these as traditional symbolic relationships, not actual feelings, business performance, or independently certified mechanisms.
Moon: give the last and next distinct contacts once, their role if established, and the traditional symbolic significance within the question. Do not invent timing or infer a verified event from a square or a dignity.
Mechanisms: combine direct, translation and collection evidence in one section, distinguish route blockers from the final judgment. Leave duplicate perfection_explanation and blockers_explanation empty if already covered.
Practical_interpretation: synthesize the principal condition, dispositor relationship and Moon evidence, without repeating a verdict or inventing an outcome. No trading/investment recommendation derived from astrology.
Leave timing_explanation to the existing mandatory timing contract. Preserve all prior schema and validation requirements. If an input field is absent, do not invent it.
"""

def links(payload):
    rows={}
    for f in payload.decisive_evidence:
        if not f.fact_id.startswith("PARAM:EXPERT_V19:") or not isinstance(f.value,dict):continue
        row=f.value.get("value")
        if isinstance(row,dict) and row.get("planet") and isinstance(row.get("display"),dict):
            rows[row["planet"]]=row
    result=[]
    for p,row in rows.items():
        rulers=row["display"].get("rulers") or {}
        target=rulers.get("domicile")
        if target not in rows:continue
        chain=[p]
        while True:
            nxt=(rows[chain[-1]]["display"].get("rulers") or {}).get("domicile")
            if nxt not in rows:break
            repeated=nxt in chain
            chain.append(nxt)
            if repeated:break
        result.append(GroundedFact(fact_id="PARAM:EXPERT_LINK_V20:"+p.upper(),category="CHART_PARAMETER",
            value={"label":p+" — диспозитор","value":{"planet":p,"domicile_dispositor":target,
            "domicile_chain":chain,"degree_rulers":rulers,"mutual_domicile":target!=p and rows[target]["display"]["rulers"].get("domicile")==p,
            "roles":row.get("roles",[])},"meaning":"Traditional degree-ruler geometry; diagnostic, not canonical reception or event judgment.",
            "group":"expert_table","priority":"support" if row.get("roles") else "background","authority":"diagnostic"},
            source="verified_saved_chart.expert_v19.domicile_rulers"))
    return tuple(result)

def enrich(payload):
    extra=tuple(f for f in links(payload) if f.fact_id not in payload.fact_ids)
    return payload.model_copy(update={"decisive_evidence":payload.decisive_evidence+extra}) if extra else payload

# Conservative vocabulary ban scoped to this expert contract. Do not silently
# rewrite an assertion, or attempt to infer which planet a plural noun means.
def check(response,payload):
    if not any(x.startswith("PARAM:EXPERT_V19:") for x in payload.fact_ids):return
    from .explanation import ExplanationError
    fields=("summary","judgment_explanation","significators_explanation","reception_explanation",
        "moon_explanation","mechanism_explanation","perfection_explanation","blockers_explanation",
        "practical_interpretation","supporting_factors","qualifying_factors","blocking_factors","limitations","confidence_note","timing_explanation")
    for field in fields:
        value=getattr(response,field,None)
        texts=value if isinstance(value,list) else [value]
        if any(isinstance(v,str) and re.search(r"перегр[іи]н|peregrin",v,re.I) for v in texts):
            raise ExplanationError("AI_EXPLANATION_GROUNDING_REJECTED","V21: ambiguous peregrine terminology; state the actual own dignities instead.")
