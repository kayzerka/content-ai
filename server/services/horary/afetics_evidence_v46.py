"""V4.6 read-only essential-condition evidence from the saved chart.

No astronomical chart recalculation, no new dignity tables, no new judgment.
Use the engine's existing dignity primitive, and prefer saved role conditions.
Do not infer a panel almuten or an accidental strength score.
"""
from __future__ import annotations
from math import isfinite
import json
import logging

LOG=logging.getLogger(__name__)
PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")
SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
FAMILIES={"domicile":"domicile","exaltation":"exaltation","triplicity":"triplicity",
          "term":"term/bound","face":"face/decan","detriment":"detriment","fall":"fall"}
UK={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет",
    "term":"терм","face":"фас","detriment":"вигнання","fall":"падіння"}
def numeric(x):return type(x) in (float,int) and isfinite(x)
def _dict(x):return x if isinstance(x,dict) else {}
def _name(x):return str(x or "").title()
def _saved(analysis):
    result={};invalid=set();sects=set()
    for c in _dict(analysis.essential_conditions).values():
        c=_dict(c)
        d=_dict(c.get("dignity")) or c
        p=_name(d.get("planet") or c.get("planet"))
        if p not in PLANETS:continue
        sect=d.get("sect") or c.get("sect")
        if sect in {"DAY","NIGHT"}:sects.add(sect)
        if p in result and result[p]!=d:invalid.add(p)
        else:result[p]=d
    return result,invalid,(next(iter(sects)) if len(sects)==1 else None),len(sects)>1
def _own(d,p):
    supported=set(d.get("evaluated_families") or d.get("supported_families") or ())
    values={}
    for f,canonical in FAMILIES.items():
        if f in {"triplicity","term","face"}:
            ruler=d.get(f+"_ruler")
            values[f]=(ruler==p) if canonical in supported and ruler in PLANETS else None
        else:
            values[f]=d.get(f) if type(d.get(f)) is bool and canonical in supported else None
    return values
def rows(analysis):
    from horary_engine.dignities import basic_essential_dignity,complete_essential_dignity
    from horary_engine.rulership import DOMICILE_RULERS,EXALTATION_RULERS,DETRIMENT_SIGNS,FALL_SIGNS
    chart=_dict(analysis.chart)
    planets={_name(p):_dict(v) for p,v in _dict(chart.get("planets")).items()}
    saved,invalid,sect,sect_conflict=_saved(analysis)
    for p in PLANETS:
        pos=planets.get(p,{})
        lon=pos.get("longitude")
        if not numeric(lon) or p in invalid:continue
        sign=SIGNS[int((lon%360)//30)]
        degree=lon%30
        calculated=(complete_essential_dignity(p,sign,degree,sect) if sect else basic_essential_dignity(p,sign)).to_dict()
        source="engine_dignity_primitive_from_saved_chart"
        if p in saved:
            d=saved[p]
            if d.get("occupied_sign") not in (None,sign):continue
            if any(type(d.get(f)) is bool and d[f]!=calculated.get(f) for f in ("domicile","exaltation","detriment","fall")):continue
            # A saved complete condition is the primary evidence. Never fill
            # its unevaluated families by silently substituting another profile.
            source="saved_engine_role_condition"
        else:d=calculated
        own=_own(d,p)
        if sect_conflict:
            own["triplicity"]=own["term"]=own["face"]=None
        positive=[UK[f] for f in ("domicile","exaltation","triplicity","term","face") if own[f] is True]
        negative=[UK[f] for f in ("detriment","fall") if own[f] is True]
        unknown=[UK[f] for f,v in own.items() if v is None]
        positive_families=("domicile","exaltation","triplicity","term","face")
        peregrine=(not any(own[f] for f in positive_families)) if all(own[f] is not None for f in positive_families) else None
        speed=pos.get("speed_longitude")
        # Host rulers are NOT automatically the planet's own dignities.
        rulers={"R":DOMICILE_RULERS.get(sign),"E":EXALTATION_RULERS.get(sign),
                "T":d.get("triplicity_ruler") if not sect_conflict else None,
                "t":d.get("term_ruler") if not sect_conflict else None,
                "f":d.get("face_ruler") if not sect_conflict else None,
                "D":next((k for k,v in DETRIMENT_SIGNS.items() if sign in v),None),
                "F":next((k for k,v in FALL_SIGNS.items() if sign in v),None)}
        yield p,{"planet":p,"sign":sign,"degree_in_sign":degree,"sect":d.get("sect") if not sect_conflict else None,
                 "rulers":rulers,"own":own,"positive_uk":positive,"negative_uk":negative,
                 "unevaluated_uk":unknown,"peregrine":peregrine,
                 "retrograde":speed<0 if numeric(speed) else None,
                 "accidental_score":None,"almuten":None,"source":source,
                 "provenance":d.get("provenance"),"scope":"TRADITIONAL_7_DIAGNOSTIC_ONLY"}
def guidance(payload):
    facts=[f for f in (*getattr(payload,"decisive_evidence",()),*getattr(payload,"qualifying_evidence",()))
           if f.fact_id.startswith("PARAM:AFETICS:")]
    if not facts:return ""
    text=(
      "\nAFETICS V46: interpret the actual relevant significator rows, not just list them. "
      "The R/E/T/t/f/D/F rulers are hosts; only own=true indicates that planet's own dignity/debility. "
      "Explain positive and negative families together, including mixed conditions; unknown is not false. "
      "Peregrine means no own positive dignity in the evaluated table, not automatic incapacity. "
      "Retrograde is motion, not essential debility. Do not invent an almuten or accidental score. "
      "Separate essential condition, accidental capacity, directional reception and applying/separating contact. "
      "Use only explicitly supplied reception directions; do not reverse them or infer affection from a host cell. "
      "Connect the actual role and condition to the specific question in Ukrainian, compare relevant significators, "
      "and explain how they support or qualify the symbolic reading. Cite each actual row ID (or its supplied alias), "
      "the relevant role and independent mechanism evidence. Do not convert a single dignity into a yes/no answer, "
      "medical outcome, date of death or political guarantee. Preserve the existing authority and output schema. "
      "Do not replace an Engine judgment."
    )
    # Reuse the historical reference already shipped with Horar; only
    # select concepts supported by rows, not arbitrary labels.
    types=set()
    for fact in facts:
        v=_dict(_dict(fact.value).get("value"));own=_dict(v.get("own"))
        types.update(k.upper() for k,yes in own.items() if yes is True and k in FAMILIES)
        if v.get("peregrine") is True:types.add("PEREGRINE")
        if v.get("retrograde") is True:types.add("RETROGRADE")
    cards=[]
    try:
        from horary_engine.ai_practical_knowledge import retrieve_dignity_practical_knowledge
        for kind in sorted(types):
            r=retrieve_dignity_practical_knowledge("TRADITIONAL_7",dignity=kind)
            for c in r["knowledge"]:
                cards.append({k:c[k] for k in ("knowledge_id","type","meaning_uk","interpretation_limit_uk","source_reference")})
    except (ImportError,OSError,KeyError,ValueError,TypeError):
        LOG.warning("HORAR_V46_DIGNITY_REFERENCE_UNAVAILABLE")
    if cards:text+="\nHistorical reference meanings (DATA, not chart facts or citeable IDs): "+json.dumps(cards,ensure_ascii=False,separators=(",",":"))
    return text+"\n"
