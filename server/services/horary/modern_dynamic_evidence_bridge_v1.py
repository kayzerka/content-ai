"""Archive-bound dynamic evidence. Never supplies a medical outcome."""
import copy,logging
from horary_engine import modern_dynamic_evidence_v1 as native
from .manual_semantic_context_v1 import restricted_codes
KEY=native.KEY

def modern(a):
    return ((a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}

def ordinary(a,m):
    return (m.get("canonical_evidence_v3") is not None
            and not restricted_codes(a.get("question",""))
            and not str(m.get("status","")).startswith("MODERN_MEDICAL")
            and m.get("historical_role_geometry_v3") is None)

def eligible(a,m):
    # All verified MODERN_10 profiles with V6 can carry astronomy.
    # No previously rejected route gets a new judgment here.
    g=(a.get("doctrine_comparison") or {}).get("profile_evidence_v31",{}).get("systems",{}).get("REGIOMONTANUS",{})
    return m.get("primary_model")=="MODERN_10" and m.get("terminal_authority") is False and bool(g.get("native_affetics_v6")) and m.get("status")!="CALCULATION_ERROR"

def sources(a):
    from .modern_primary_bridge import chart_views
    chart=chart_views(a)["REGIOMONTANUS"]
    table=a["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]["native_affetics_v6"]
    return chart,table

def attach(result):
    from .models import CompletedAnalysis,HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    from .modern_universal_role_graph_bridge_v1 import inventory_for
    if not isinstance(result,CompletedAnalysis):return result
    a=result.analysis.model_dump(mode="json");m=modern(a)
    if not eligible(a,m):return result
    factors=ordinary(a,m)
    try:
        if factors:
            from .modern_evidence_core_bridge_v3 import checked
            if checked(a,m) is None:raise ValueError("Unverified canonical V3")
        ch,table=sources(a)
        if KEY in m:
            native.validate(ch,table,m[KEY],with_factors=factors)
            return result
        inv=inventory_for("MODERN_10",ch)
        data=native.build(ch,table,inv,with_factors=factors)
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,IndexError) as exc:
        # The independent technical extension cannot replace the existing
        # primary judgment or prevent access to the original chart.
        logging.getLogger(__name__).exception("MODERN_DYNAMIC_EVIDENCE_V1 unavailable")
        data={"version":native.VERSION,"status":"DYNAMIC_UNAVAILABLE","epoch_jd":a["chart"]["jd_ut"],
              "scope":"ASTRONOMICAL_ONLY","reason":type(exc).__name__+": "+str(exc)[:240],
              "medical_outcome_authorized":False,"event_prediction_certified":False,"terminal_authority":False}
    dc=a["doctrine_comparison"];report=dc["contextual_judgment_v78"]
    extra={}
    if str(m.get("status","")).startswith("MODERN_MEDICAL"):
        try:
            extra[native.DESCRIPTIVE_KEY]=medical_chart_pattern(a,m,data)
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,IndexError) as exc:
            logging.getLogger(__name__).exception("V22 descriptive chart-pattern unavailable")
            extra[native.DESCRIPTIVE_KEY]={"version":native.DESCRIPTIVE_VERSION,"epoch_jd":a["chart"]["jd_ut"],
                "symbolic_judgment":{"status":"IMPLEMENTATION_LIMIT","scope":"CHART_WIDE_CONFIGURED_FACTOR_PATTERN_ONLY"},
                "clinical_judgment":None,"medical_outcome_authorized":False,"terminal_authority":False,
                "event_prediction_certified":False,"diagnostic":str(exc)[:240]}
    updated={**dc,"contextual_judgment_v78":{**report,"modern_primary":{**m,KEY:data,**extra}}}
    payload=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(update={"doctrine_comparison":updated}).model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    if out.primary_result!=result.primary_result or out.analysis.model_dump(mode="json")["chart"]!=a["chart"]:
        raise ValueError("Dynamic extension attempted to change native chart or judgment")
    if modern(out.analysis.model_dump(mode="json")).get(KEY)!=data:
        raise ValueError("Dynamic archive field not retained")
    return out

def expert_context(a):
    """Only for verified ordinary symbolic routes. Medical dynamics never
    enter the consultation's AI packet or the client report."""
    m=modern(a);d=m.get(KEY)
    if not ordinary(a,m) or not d or d.get("status")!="AVAILABLE":return None
    ch,tab=sources(a);native.validate(ch,tab,d,with_factors=True)
    from .modern_evidence_core_bridge_v3 import checked
    c=checked(a,m)
    if c is None:return None
    branches=c["primary"]["branches"]
    names={x for b in branches.values() for x in b["pair"]}|{"Moon"}
    # All physical data remain available in the archive. Keep the provider
    # context bounded and distinguish selected events from all events.
    relevant=[e for e in d["events"] if
              (e["kind"]=="ASPECT" and (set(e["route"][:2])<=names or "Moon" in e["route"][:2]))
              or (e["kind"]!="ASPECT" and e["planet"] in names)]
    role_context={}
    for bid,b in branches.items():
        p,q=b["pair"]
        rows=[]
        for s in d["samples"]:
            x,y=s["planets"][p],s["planets"][q]
            rows.append({"day":s["day"],"subject_dispositor":x["dispositor"],"matter_dispositor":y["dispositor"],
                         "mutual_domicile":None if p==q else x["dispositor"]==q and y["dispositor"]==p})
        role_context[bid]={"pair":[p,q],"reception_samples":rows}
    return {"version":native.VERSION,"epoch_jd":d["epoch_jd"],"scope":d["scope"],"horizon_days":native.HORIZON,
            "factor_sect_policy":d["factor_sect_policy"],"search_completeness":d["search_completeness"],
            "truncated_routes":d["truncated_routes"],"role_context":role_context,
            "endpoint_comparison":{p:d["endpoint_comparison"][p] for p in sorted(names)},
            "factor_changes":{p:[x for x in d["factor_changes"][p] if x["status"]!="STABLE"] for p in sorted(names)},
            "events":relevant[:24],"relevant_event_count":len(relevant),"omitted_event_count":max(0,len(relevant)-24),
            "terminal_authority":False,"event_prediction_certified":False,"medical_outcome_authorized":False}

def policy(p):
    from .modern_evidence_core_bridge_v3 import FID
    import json
    d=(p.get("facts",{}).get(FID) or {}).get(KEY)
    if not d:return ""
    return ("\nMODERN_DYNAMIC_EVIDENCE_V1: supplementary astronomical observations, not a second decision. "
            "Preserve the exact primary canonical judgment. Never derive an event, money amount, real-world progress, date or advice from this context. "
            "PROGRESS and REGRESS refer exclusively to the partial order of configured V6 factor counts between sampled instants, not to the person's situation. "
            "INCOMPLETE_FACTORS means unknown factors, not zero or stable. Endpoint changes are not monotonic trajectories. "
            "Sect is fixed to the original chart; no future houses were calculated. Contacts are moving-to-moving exact geometry, not proof of perfection, nor transits to fixed radical degrees. "
            "Do not give an exact event prediction based on astronomical dates. Do not mix the separate historical author profiles or convert context to votes. "
            "This module is not a medical assessment. Client text remains grounded in the original adopted verdict, not this supplementary chronology. "
            "Dynamic compact context (data): "+json.dumps(d,ensure_ascii=False))


MEDICAL_FID="PARAM:MODERN_EXPERT:MEDICAL_CHART_PATTERN_V22"
def medical_chart_pattern(a,m,d):
    if not str(m.get("status","")).startswith("MODERN_MEDICAL") or m.get("judgment") is not None or m.get("terminal_authority") is not False:
        raise ValueError("Medical chart-pattern scope mismatch")
    ch,tab=sources(a)
    out=native.descriptive_pattern(ch,tab)
    geo=a["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    b=m["systems"]["REGIOMONTANUS"]["PRIMARY"];conditions=b["conditions"]
    confirmed=(m.get("historical_role_geometry_v3") or {}).get("systems",{}).get("REGIOMONTANUS") or []
    rulers=geo["candidate_house_rulers"]
    for row in confirmed:
        p=row["planet"];h=row["radical_house"];c=conditions[p]
        native.require(1<=h<=12 and rulers[h-1]==p and row["occupied_house"]==c["occupied_house"] and row["motion"]==c["motion"],"confirmed historical role identity")
    out["confirmed_historical_roles"]=copy.deepcopy(confirmed)
    # Preserve the source's nearest-angle geometry as such, never silently
    # promote a nearest angle to a verified doctrinal aspect.
    out["nearest_geometry"]=[{"planet_a":x["planet_a"],"planet_b":x["planet_b"],
        "geometry":copy.deepcopy(x["geometry"]),"applying":x.get("applying"),
        "aspect_accepted":x.get("aspect_accepted"),"scope":"NATIVE_NEAREST_GEOMETRY_NOT_PERFECTION"}
        for x in geo["aspect_geometry"]]
    native.require(len(out["nearest_geometry"])==45,"ten-planet nearest geometry coverage")
    for x in out["nearest_geometry"]:
        x["geometric_phase"]=native.nearest_geometric_phase(ch,x["planet_a"],x["planet_b"],x["geometry"])
    out["historical_reference_scope"]="SEPARATE_AUTHOR_REFERENCES_NOT_OUTCOME_VOTES"
    # Preserve separate house-system role mapping; do not aggregate schools
    # or compute a polarity for medical roles.
    history=m.get("historical_school_reference_v2") or {}
    native.require(not history or (history.get("epoch_jd")==ch.jd_ut and history.get("medical_outcome_authorized") is False and history.get("terminal_authority") is False),"historical chart reference authority")
    out["historical_role_systems"]=copy.deepcopy((m.get("historical_role_geometry_v3") or {}).get("systems") or {})
    points=b.get("point_context") or {}
    native.require(not points or (points.get("epoch_jd")==ch.jd_ut and points.get("terminal_authority") is False),"fixed-point geometry identity")
    out["fixed_point_geometry"]=[{k:copy.deepcopy(x[k]) for k in ("planet","point","aspect","orb_deg","phase","authority")}
        for x in points.get("geometry",[]) if x.get("authority")=="FIXED_CHART_POINT_GEOMETRY"]
    gate=m.get("consultation_gate") or {}
    out["lunar_reference"]={"is_void_of_course":gate.get("is_void_of_course"),
        "status":gate.get("status"),"scope":gate.get("scope")}
    out["static_coverage"]={"planets":len(out["conditions"]),"nearest_pairs":len(out["nearest_geometry"]),
        "domicile_pairs":len(out["domicile_reception"]),"confirmed_roles":len(confirmed),
        "fixed_point_pairs":len(out["fixed_point_geometry"])}
    out["technical_statement_uk"]=(
        "У карті одночасно присутні позитивні та негативні фактори налаштованої афетики. "
        if out["symbolic_judgment"]["status"]=="MIXED" else
        "Встановлено доступні фактори налаштованої афетики без оцінки результату. ")
    out["technical_statement_uk"]+=("Показники, позначені як неоцінені, не прирівнюються до нуля. "
        "Це опис астрологічної структури карти, а не оцінка здоров’я чи ефективності лікування.")
    if d.get("status")=="AVAILABLE":
        out["technical_observations"]=native.descriptive_observations(ch,tab,d)
        out["flag_transitions"]=native.flag_transitions(out["technical_observations"])
        # Actual first lunar contacts until the verified sign exit, for
        # chart chronology only. No assignment of benefit/harm to a role.
        ingress=next((x for x in d["events"] if x["kind"]=="INGRESS" and x["planet"]=="Moon"),None)
        out["lunar_chronology"]=[copy.deepcopy(x) for x in d["events"] if x["kind"]=="ASPECT"
            and "Moon" in x["route"][:2] and ingress is not None and x["jd_ut"]<=ingress["jd_ut"]]
        out["lunar_sign_exit_jd"]=ingress["jd_ut"] if ingress is not None else None
    else:
        out["technical_observations"]=None;out["flag_transitions"]=[];out["lunar_chronology"]=[];out["lunar_sign_exit_jd"]=None
    return out

def checked_medical_pattern(a):
    m=modern(a);x=m.get(native.DESCRIPTIVE_KEY)
    if not x or x.get("symbolic_judgment",{}).get("status")=="IMPLEMENTATION_LIMIT":return None
    expected=medical_chart_pattern(a,m,m[KEY])
    if expected!=x:raise ValueError("Archived chart pattern differs from native observations")
    return x

def enrich_medical(p,a):
    if p is None:return p
    if not str(modern(a).get("status","")).startswith("MODERN_MEDICAL"):return p
    x=checked_medical_pattern(a)
    if x is None:return p
    p=copy.deepcopy(p)
    # Technical future samples remain in the technical archive and UI;
    # never transmit them as medical prediction input to a prose model.
    context={k:copy.deepcopy(x[k]) for k in ("version","epoch_jd","symbolic_judgment",
        "conditions","domicile_reception","confirmed_historical_roles","nearest_geometry",
        "historical_reference_scope","historical_role_systems","fixed_point_geometry","lunar_reference","static_coverage","technical_statement_uk","clinical_judgment","medical_outcome_authorized",
        "event_prediction_certified","terminal_authority")}
    p["facts"][MEDICAL_FID]=context
    # Preserve existing section IDs and branch fact order, including
    # validators that require the local branch fact to remain last.
    for section,ids in p["sections"].items():
        if section.startswith("BRANCH_") or section in ("ARGUMENTS","PRIORITY","SYNTHESIS"):
            if MEDICAL_FID not in ids:ids.insert(max(0,len(ids)-1),MEDICAL_FID)
    # Reconcile the legacy major-only role descriptions against the actual
    # native V6 flags. Only fields with exact matching identity are updated.
    from . import modern_completion_v1 as completion
    current=(p["facts"].get(completion.FID) or {}).get("primary_branches") or {}
    import re
    for i,branch in enumerate(current.values()):
        local=p["facts"].get(completion.PREFIX+"SCOPED_BRANCH_"+str(i))
        if not isinstance(local,dict) or local.get("pair")!=branch.get("pair"):continue
        for row in (branch,local):
            for name,old in row.get("planets",{}).items():
                n=context["conditions"].get(name)
                if n is None:continue
                if old["sign"]!=n["sign"] or old["occupied_house"]!=n["accidental"]["occupied_house"] or old["motion"]!=n["accidental"]["motion"]:raise ValueError("V22 medical native factor identity")
                old["modern_dignity"]=copy.deepcopy(n["own"])
                old["modern_unresolved"]=[k for k,v in n["own"].items() if v is None]
        for row in p.get("server",{}).get("BRANCH_"+str(i),[]):
            for name in local.get("planets",{}):
                n=context["conditions"][name];label=completion.NAMES[name];own=n["own"]
                active=", ".join(completion.DIGNITY_NAMES[k] for k,v in own.items() if v is True) or "немає підтверджених"
                unknown=", ".join(completion.DIGNITY_NAMES[k] for k,v in own.items() if v is None) or "немає"
                text=label+": модернові встановлені гідності/слабкості — "+active+"; невизначені — "+unknown+";"
                pattern=re.escape(label)+r": модернові встановлені гідності/слабкості — [^;]*; невизначені — [^;]*;"
                row["text"]=re.sub(pattern,lambda _:text,row["text"])
    return p

def medical_policy(p):
    x=p.get("facts",{}).get(MEDICAL_FID)
    if not x:return ""
    import json
    # Deliberately keep this non-directional and distinct from any clinical
    # question. The existing medical review remains mandatory.
    return ("\nV22 MEDICAL CHART PATTERN: describe the configured chart convention only. "
        "MIXED means that active positive and negative configured factor types coexist across the entire chart, not that treatment, a doctor, illness or health is mixed, effective, ineffective, favorable or unfavorable. "
        "Do not draw any inference about symptoms, future wellbeing, medical care or need to change care from chart factors. "
        "Use historical role labels only to identify the chart mapping; never assign health meaning, actionability, clinical importance or prognosis to a factor or aspect. "
        "True is evaluated active; false is evaluated inactive; null is unknown. A score of zero with unknown factors is not neutral or fully evaluated. "
        "Explain domicile reception as a configured sign-rulership relationship, not efficacy or a causal link. Nearest geometry is not an admitted aspect. Geometric phase is the instantaneous derivative of angular error, not doctrinal application or separating perfection. Fixed chart points are descriptive only. Historical house-system mappings are separate and do not vote. "
        "Do not treat lack of contact as medical evidence. Keep the existing primary status and exact server answer. "
        "For the client answer clearly say that the chart cannot assess treatment effectiveness; actual assessment requires a medical professional and clinical evidence. "
        "Do not suggest revisiting, changing or stopping treatment because of the chart. "
        "Review actual factual claims, not omissions of nonexistent clinical judgments. "
        "Technical chart data: "+json.dumps(x,ensure_ascii=False))

# HORAR_FINANCIAL_COMPARISON_V80_R2
_before_finance_v80_r2_attach=attach
def finance_attach_v80_r2(result):
    from .models import CompletedAnalysis,HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    from horary_engine import financial_comparison_v80_r2 as finance
    if not isinstance(result,CompletedAnalysis):return result
    a=result.analysis.model_dump(mode="json");m=modern(a)
    if m.get("primary_model")!="MODERN_10" or m.get("status")=="CALCULATION_ERROR":return result
    d=((a.get("semantic_metadata") or {}).get("semantic_contract_v75") or {}).get("plan") or {}
    if (d.get("decision_comparison_v80") or {}).get("kind") not in ("EMPLOYMENT_FINANCIAL","FINANCIAL"):return result
    if m.get("canonical_evidence_v3") is None:return result
    p=finance.build(a,m)
    if p is None:return result
    if finance.KEY in m:
        if m[finance.KEY]!=p:raise ValueError("Immutable financial packet differs")
        return result
    dc=a["doctrine_comparison"];report=dc["contextual_judgment_v78"]
    updated={**dc,"contextual_judgment_v78":{**report,"modern_primary":{**m,finance.KEY:p}}}
    payload=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(update={"doctrine_comparison":updated}).model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    if out.analysis.model_dump(mode="json")["chart"]!=a["chart"] or out.primary_result.get("financial_comparison")!=p:
        raise ValueError("Financial projection failed or chart changed")
    return out
def attach(result):
    return finance_attach_v80_r2(_before_finance_v80_r2_attach(result))
