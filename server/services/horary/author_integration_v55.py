"""Opt-in historical profiles on the exact canonical chart, without verdict authority."""
from horary_engine.chart import PLANETS
from horary_engine.lilly_affetics_v52 import evaluate as lilly
from horary_engine.frawley_perfection_v53 import evaluate as frawley
from horary_engine.frawley_rules_v54 import select_house
from horary_engine.author_chronology_v57 import evaluate_pair_and_paths

def build(chart, pair, frawley_context, v50, doctrine_input, request_context=None, resolved_proposition=None):
    subject=v50["frawley_house_context"]
    matter=doctrine_input.get("frawley_matter_code")
    confirmed=doctrine_input.get("frawley_matter_confirmed") is True
    # HORAR_AUTHOR_TERMINAL_V63
    from .author_terminal_bridge_v63 import scope_context
    typed=scope_context(request_context,v50,resolved_proposition)
    if typed is not None:
        matter=typed.matter
        confirmed=True
    h=subject["subject_house"]
    selected=select_house(subject_house=h,matter=matter,semantic_confirmed=confirmed and subject["subject_confirmed"]) if h is not None else {
        "status":"HOUSE_DOCTRINE_UNRESOLVED","radical_house":None,"reason":"CONFIRMED_SUBJECT_REQUIRED"}
    # A mapped house is not an independent event role until its binding is verified.
    sig=frawley_context.get("significators") or {}
    a=(sig.get("querent") or {}).get("planet")
    b=(sig.get("quesited") or {}).get("planet")
    basis="EXISTING_FRAWLEY_MATHEMATICAL_CONTEXT"
    if frawley_context.get("status")!="MATHEMATICAL_EVALUATED" or a not in PLANETS or b not in PLANETS:
        a,b=pair.querent.planet,pair.quesited.planet
        basis="CANONICAL_PAIR_RESEARCH_ONLY"
    # HORAR_AUTHOR_BUNDLE_V60
    mapped_roles=None
    if selected.get("status")=="SOURCE_MAPPED_HOUSE":
        from horary_engine.integration import resolve_canonical_event_significators
        mapped=resolve_canonical_event_significators(chart,selected["subject_house"],selected["radical_house"],
            principal_a_role="FRAWLEY_SUBJECT_RESEARCH",principal_b_role="FRAWLEY_MATTER_RESEARCH")
        a,b=mapped.querent.planet,mapped.quesited.planet
        basis="SOURCE_MAPPED_FRAWLEY_PAIR_RESEARCH_ONLY"
        mapped_roles={"subject_house":mapped.querent.radical_house,
            "matter_house":mapped.quesited.radical_house,
            "subject_planet":a,"matter_planet":b,
            "collision":a==b,"event_interpretation_allowed":False}
    report={"contract":"AUTHOR_INTEGRATION_V55","authority":"DIAGNOSTIC_ONLY",
            "mapped_roles_v60":mapped_roles,
            "epoch_jd":chart.jd_ut,"lilly":lilly(chart),"frawley_house_selection":selected,
            "pair_basis":basis,"principals":[a,b],"frawley_contacts":None,
            "frawley_paths":None,"moon_contacts":None,
            "independent_terminal_judgment":False,"judgment_changed":False,"timing_changed":False}
    if a in PLANETS and b in PLANETS and a!=b:
        # HORAR_SHARED_CHRONOLOGY_V57
        report["frawley_contacts"],report["frawley_paths"]=evaluate_pair_and_paths(chart,a,b)
    # Explicit separate lunar diagnostic, not assumption of co-significator admission.
    if b in PLANETS and b!="Moon" and a!="Moon":
        report["moon_contacts"]=frawley(chart,"Moon",b,horizon_days=7.)
    # HORAR_AUTHOR_ADMISSION_V61
    from horary_engine.author_admission_v61 import assess_direct
    # HORAR_AUTHOR_CONTEXT_V62
    from horary_engine.author_context_v62 import build as _context_build
    role_confirmed=basis=="SOURCE_MAPPED_FRAWLEY_PAIR_RESEARCH_ONLY"
    context=None
    if a in PLANETS and b in PLANETS:
        context=_context_build(chart,a,b,subject_house=h,roles_confirmed=role_confirmed,
            direct=report["frawley_contacts"],paths=report["frawley_paths"],moon=report["moon_contacts"])
    report["frawley_context_v62"]=context
    admissions={}
    research=report["frawley_contacts"]
    if research:
        admissions["frawley"]=assess_direct(chart,research,author="FRAWLEY",
            roles_confirmed=basis=="SOURCE_MAPPED_FRAWLEY_PAIR_RESEARCH_ONLY")
        if [a,b]==[pair.querent.planet,pair.quesited.planet]:
            admissions["lilly"]=assess_direct(chart,research,author="LILLY",roles_confirmed=False)
        else:
            admissions["lilly"]={"status":"INDETERMINATE","reason":"DIFFERENT_AUTHOR_PAIR",
                "authority":"DIAGNOSTIC_ONLY","judgment":"INDETERMINATE","event_prediction_certified":False}
    if report["moon_contacts"]:
        admissions["frawley_moon"]=assess_direct(chart,report["moon_contacts"],
            author="FRAWLEY",roles_confirmed=bool(context and context["moon_role"]=="QUERENT_CO_SIGNIFICATOR"))
    report["author_admission_v61"]=admissions
    from .author_terminal_bridge_v63 import build as _terminal_v63
    report["author_terminal_v63"]=_terminal_v63(chart,report,pair,request_context,v50,resolved_proposition)
    return report

def fact_values(report):
    """Bound prompt volume; full chronological evidence remains in the snapshot."""
    out={"PARAM:V55:HOUSE":{"selection":report["frawley_house_selection"],
                           "pair_basis":report["pair_basis"],"principals":report["principals"]}}
    for author,v in report.get("author_admission_v61",{}).items():
        compact={k:x for k,x in v.items() if k!="rows"}
        compact["rows"]=v.get("rows",[])[:5]
        compact["candidate_count"]=len(v.get("rows",[]))
        out["PARAM:V61:ADMISSION:"+author.upper()]=compact
    terminal=report.get("author_terminal_v63")
    if terminal:
        for author,v in terminal["results"].items():
            # Never present another model's YES as the canonical Engine verdict.
            out["PARAM:V63:HISTORICAL:"+author.upper()]={
                "separate_historical_model_result":v["historical_judgment"],
                "scope_satisfied":v["scope_satisfied"],
                "admitted_routes":v["admitted_routes"],
                "negative_testimonies":v.get("negative_testimonies",[]), # HORAR_FINAL_V64
                "historical_source":v["source"],"historical_scope":v["scope"],
                "historical_limitations":v.get("limitations",[]),
                "canonical_judgment_changed":False,"symbolic_timing":None,
                "event_prediction_certified":False,"unresolved":v["unresolved"]}
    context=report.get("frawley_context_v62")
    if context is not None:
        out["PARAM:V62:MOON_ROLE_VOC"]={"role":context["moon_role"],"voc":context["moon_voc"],
            "authority":"DIAGNOSTIC_ONLY"}
        out["PARAM:V62:PLANET_CONTEXT"]=context["planet_context"]
        for p in PLANETS:
            out["PARAM:V62:RECEPTION:"+p.upper()]=[
                {k:x[k] for k in ("actor","toward","positive_families","negative_families",
                    "ambivalent","unevaluated_families","direction_basis")}
                for x in context["reception_matrix"] if x["actor"]==p]
        out["PARAM:V62:ROUTE_CONTEXT"]={"indirect_routes":context["indirect_routes"][:3],
            "indirect_count":len(context["indirect_routes"]),
            "interference":context["interference"][:3],
            "interference_count":len(context["interference"]),
            "event_judgment":None}
    if report.get("mapped_roles_v60") is not None:
        out["PARAM:V60:FRAWLEY_ROLE_BINDINGS"]=report["mapped_roles_v60"]
    for p,row in (report["lilly"].get("rows") or {}).items():
        out["PARAM:V55:LILLY:"+p.upper()]=row
    for key,label in (("frawley_contacts","DIRECT"),("moon_contacts","MOON")):
        r=report.get(key)
        if r is None:continue
        rows=[]
        for c in r["direct_candidates"][:5]:
            rows.append({k:c[k] for k in ("contact","ingress_depths","reception_at_epoch",
                "reception_at_contact","reception_table","mechanism_admission")} | {
                "intervening_count":len(c["intervening_contacts"]),"station_count":len(c["stations"]),
                "interference_context":c.get("interference_context",[])[:5]})
        out["PARAM:V55:FRAWLEY:"+label]={"principals":r["principals"],"rows":rows,
            "candidate_count":len(r["direct_candidates"]),"horizon_days":r["horizon_days"],
            "completeness":r["search_completeness"],"perfection_certified":False}
    r=report.get("frawley_paths")
    if r is not None:
        out["PARAM:V55:FRAWLEY:PATHS"]={"candidates":r["candidates"][:8],
            "candidate_count":len(r["candidates"]),"perfection_certified":False,
            "unresolved":r["unresolved"]}
    return out
