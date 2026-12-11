"""V34: grounded relationship graph, including legacy saved analyses."""
import logging
from collections.abc import Mapping
from datetime import datetime
from itertools import combinations
from math import isclose
from .explanation import GroundedFact
from .expert_evidence_v19 import build_table,PLANETS
from .profile_evidence_v31 import full_reception
log=logging.getLogger(__name__)
def graph(completed):
    from horary_engine.event import HoraryEvent
    from horary_engine.chart import build_chart_from_event
    from horary_engine.planet_house_condition import resolve_planet_house_condition
    a=completed.analysis
    rows,_,houses=build_table(completed) # immutable chart geometry validation
    e=a.event
    event=HoraryEvent.from_utc(utc_datetime=datetime.fromisoformat(e["utc_datetime"].replace("Z","+00:00")),
        timezone_name=e["timezone"],latitude=e["latitude"],longitude=e["longitude"],location_name=e.get("location_name") or "")
    chart=build_chart_from_event(event)
    sig=a.significators or {}
    nodes={}
    for p in PLANETS:
        row=rows[p.lower()]
        d=row["essential"]["dignity"]
        nodes[p]={"roles":[k for k in ("querent","quesited","moon") if (sig.get(k) or {}).get("planet")==p],
            "physical_house":resolve_planet_house_condition(chart,p).radical_house,
            "house_reference":houses["rows"].get(p),"sign":d.get("occupied_sign"),
            "longitude":chart.planets[p].longitude,"own_dignities":d.get("essential_dignities"),
            "own_debilities":d.get("essential_debilities"),"degree_rulers":row["affetics_display"]["rulers"]}
    for p in nodes:
        nodes[p]["accidental_v35"]=rows[p.lower()].get("accidental_v35")
    roots=[p for p,n in nodes.items() if n["roles"]]
    if not roots:raise ValueError("No verified principal roles")
    edges=[]
    for p,n in nodes.items():
        host=n["degree_rulers"].get("domicile")
        if host in nodes:
            edges.append({"kind":"DISPOSITOR","from":p,"to":host,"source":"native_degree_ruler",
                          "self_domicile":p==host})
    chains={}
    for p in roots:
        chain=[p]
        while True:
            host=nodes[chain[-1]]["degree_rulers"].get("domicile")
            if host not in nodes:break
            repeat=host in chain
            chain.append(host)
            if repeat:break
        chains[p]=chain
    moon=a.moon_chronology or {}
    contacts={}
    for k in ("last_completed_aspect","current_applying_aspect","next_astronomical_contact"):
        v=moon.get(k)
        if isinstance(v,Mapping) and v.get("planet") in nodes and v.get("aspect"):
            contacts[k]={x:v.get(x) for x in ("planet","aspect","status","exact_datetime")}
    next_p=(contacts.get("next_astronomical_contact") or {}).get("planet")
    qhouse=(a.house_resolution or {}).get("radical_house")
    relevant=list(dict.fromkeys(roots+[p for p in (next_p,) if p in nodes]+
             [n["degree_rulers"]["domicile"] for p,n in nodes.items() if p in roots and n["degree_rulers"].get("domicile") in nodes]+
             [p for p,n in nodes.items() if n["physical_house"]==qhouse]))
    # Include only pairs involving a role or the next lunar contact/dispositors.
    recs=[]
    for p,q in combinations(relevant,2):
        rec=full_reception(chart,p,q)
        if rec.get("reception_completeness")!="COMPLETE":continue
        if not rec.get("any_reception") and not (p in roots and q in roots):continue
        recs.append({"pair":[p,q],"mutual":rec["mutual"],
            "a_receives_b":rec["a_receives_b"],"b_receives_a":rec["b_receives_a"],
            "scope":"FIVE_FAMILY_TRADITIONAL_DIAGNOSTIC"})
    principal=[(sig.get(k) or {}).get("planet") for k in ("querent","quesited")]
    primary=full_reception(chart,*principal) if all(p in nodes for p in principal) else None
    return {"version":"HORAR_RELATIONSHIP_GRAPH_V34","status":"DIAGNOSTIC_ONLY",
        "roots":roots,"question_house":qhouse,"nodes":{p:nodes[p] for p in relevant},
        "dispositor_chains":chains,"dispositor_edges":[x for x in edges if x["from"] in relevant],
        "receptions":recs,"principal_full_reception":primary,"canonical_reception":a.reception,
        "moon_contacts":contacts,"next_contact_role_evidence":a.next_moon_contact_evidence,
        "accidental_strength_certified":False,"event_authority":"NONE"}
def enrich(completed,payload):
    try:g=graph(completed)
    except Exception as exc:
        log.warning("HORAR_V34_GRAPH_UNAVAILABLE %s",str(exc));return payload
    fact=GroundedFact(fact_id="PARAM:V34:RELATIONSHIP_GRAPH",category="CHART_PARAMETER",
        value={"label":"Граф взаємозв'язків карти","value":g,"group":"expert_table","priority":"support",
               "authority":"diagnostic","meaning":"Native five-family reception, directional dispositors and lunar links on verified saved geometry. Separate canonical judgment scope from diagnostic scope."},
        source="verified_saved_chart.native_relationship_graph_v34")
    if fact.fact_id in payload.fact_ids:return payload
    return payload.model_copy(update={"decisive_evidence":payload.decisive_evidence+(fact,)})
