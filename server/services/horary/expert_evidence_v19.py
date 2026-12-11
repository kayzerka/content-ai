"""Provider-independent evidence bridge for the immutable saved chart.

No judgment or timing authority is granted by display-only calculations.
"""
import logging
from datetime import datetime
from math import isclose
from .explanation import GroundedFact

log=logging.getLogger(__name__)
PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")
VERSION="HORAR_EXPERT_EVIDENCE_V19"

def build_table(completed):
    from horary_engine.event import HoraryEvent
    from horary_engine.chart import build_chart_from_event
    from .serialization import serialize_structure
    from .preview_conditions import collect_conditions
    from .antiscia_preview import antiscia_evidence, five_degree_preview
    a=completed.analysis
    event=a.event
    dt=datetime.fromisoformat(event["utc_datetime"].replace("Z","+00:00"))
    if dt.tzinfo is None:raise ValueError("Missing UTC offset")
    ev=HoraryEvent.from_utc(utc_datetime=dt,timezone_name=event["timezone"],
        latitude=event["latitude"],longitude=event["longitude"],location_name=event.get("location_name") or "")
    chart=build_chart_from_event(ev)
    fresh=serialize_structure(chart)
    saved=a.chart
    same=lambda x,y:isclose(float(x),float(y),rel_tol=0,abs_tol=1e-8)
    if len(saved["cusps"])!=12 or len(fresh["cusps"])!=12 or not all(same(x,y) for x,y in zip(saved["cusps"],fresh["cusps"])):
        raise ValueError("Saved cusps mismatch")
    for p in PLANETS:
        for field in ("longitude","speed_longitude"):
            if not same(saved["planets"][p][field],fresh["planets"][p][field]):
                raise ValueError("Saved planetary geometry mismatch")
    rows=collect_conditions(chart)
    if set(rows)!=set(p.lower() for p in PLANETS):raise ValueError("Incomplete native planet set")
    if any(not isinstance(r.get("affetics_display"),dict) for r in rows.values()):
        raise ValueError("Incomplete afetics display contract")
    anti=antiscia_evidence(saved)
    houses=five_degree_preview(saved)
    return rows,anti,houses

def facts(completed):
    try:
        rows,anti,houses=build_table(completed)
    except Exception as exc:
        log.warning("HORAR_EXPERT_TABLE_UNAVAILABLE type=%s",type(exc).__name__)
        return ()
    a=completed.analysis
    sig=a.significators or {}
    out=[]
    def add(fid,label,value,meaning,source,group,priority="background",authority="diagnostic"):
        out.append(GroundedFact(fact_id="PARAM:EXPERT_V19:"+fid,category="CHART_PARAMETER",
            value={"label":label,"value":value,"meaning":meaning,"group":group,"priority":priority,"authority":authority},source=source))
    for p in PLANETS:
        row=rows[p.lower()]
        d=row["essential"]["dignity"]
        roles=[{"role":k,"house":v.get("radical_house")} for k in ("querent","quesited","moon") if isinstance((v:=sig.get(k)),dict) and v.get("planet")==p]
        add(p.upper(),p+" — таблиця афетики",
            {"planet":p,"roles":roles,"longitude":a.chart["planets"][p]["longitude"],
             "dignity":d,"motion":row.get("motion"),"display":row["affetics_display"],
             "house_reference":houses["rows"].get(p)},
            "Native dignity and motion; ruler matrix and weighted almuten are display-only; five-degree house is reference only.",
            "saved_chart_verified.native_conditions."+p,"expert_table","support" if roles else "background")
    for i,c in enumerate(anti["contacts"]):
        add("ANTISCIA:"+str(i),"Контакт антиса",c,
            "Geometric contact only; the display orb is not a certified event mechanism.",
            "saved_chart_verified.antiscia_preview","expert_table")
    return tuple(out)

def enrich(completed,payload):
    extra=tuple(f for f in facts(completed) if f.fact_id not in payload.fact_ids)
    return payload.model_copy(update={"decisive_evidence":payload.decisive_evidence+extra}) if extra else payload

GUIDANCE="""
HORAR_EXPERT_EVIDENCE_V19 — interpretation procedure.
Read all available PARAM:EXPERT_V19 planet rows as the same verified saved chart.
Use the explicitly bound querent/quesited and Moon roles. A planet with several roles is one planet; never assert self-aspect or interpersonal self-reception.
Explain own dignities and debilities separately from rulers of the occupied degree. Display points and almuten are not certified judgment and not accidental strength.
Describe dispositor and directional dignity links only from supplied rulers; the canonical reception evidence remains limited to its evaluated families.
Separate the Moon's completed contact, current applying contact, next astronomical contact, void-of-course, and certified perfection. An astronomical contact is not a predicted event date.
Antiscia and the five-degree reference are diagnostic, not new certified mechanisms.
Apply existing source-scoped knowledge only when the evidence matches. Do not mix Lilly and Frawley contexts.
Return the existing JSON explanation schema, in Ukrainian. Cite existing fact IDs or their provided citation tokens. Never invent outcomes, timings, or psychological facts. If final judgment is absent, give useful chart-state interpretation without declaring yes/no. Preserve every existing validation requirement.
"""
