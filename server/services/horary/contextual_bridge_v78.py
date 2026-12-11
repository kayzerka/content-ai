"""V78 production completion boundary and deterministic presentation.

Every new completed calculation receives one contextual judgment report.
Old archive hashes and existing canonical/author contracts are preserved.
"""
from collections.abc import Mapping
from datetime import timezone
import logging
from horary_engine.contextual_judgment_v78 import VERSION,REVISION,evaluate,horizon,rulers,source_scope,lunar_pair
from horary_engine.universal_symbolic_v73 import restore_chart
from horary_engine.shared_ruler_v77 import select as alternative
from horary_engine.chronology_audit import inventory
from horary_engine.owner_route_v76 import evaluate_owner_route
from horary_engine.chart import build_chart_from_event
from horary_engine.event import HoraryEvent
from .serialization import serialize_structure,analysis_sha256
from .models import CompletedAnalysis,HoraryAnalysisPayloadV1,TimingIntent
from .judgment_readiness_v72 import _semantic_graph
log=logging.getLogger(__name__)

def d(x):return x if isinstance(x,Mapping) else {}
def h(x):return type(x) is int and 1<=x<=12

def select_binding(a):
    md=d(a.get("semantic_metadata"));c=d(md.get("semantic_contract_v75"))
    target=d(a.get("house_resolution")).get("radical_house")
    if not h(target):raise ValueError("NO_RESOLVED_TARGET")
    if c.get("status") in ("SEMANTIC_CONTRACT_UNRESOLVED","LEGACY_PROPOSITION_CONFLICT"):
        raise ValueError(c["status"])
    if c.get("status") in ("BOUND_SINGLE_TARGET","DERIVED_OWNER_SYMBOLIC_ONLY","NON_EVENT_SYMBOLIC_ONLY","MEDICAL_SYMBOLIC_ONLY","MANUAL_EVENT_CONTACT_ONLY"):
        owner=c.get("subject_house")
        if not h(owner) or c.get("matter_house")!=target:raise ValueError("V75_CONTRACT_ROLE_MISMATCH")
        # HORAR_MODERN_ACCEPTED_BINDING_V1
        # The V75 contract is server-recomputed. MODERN_10 has its own
        # provenance, distinct from the original traditional graph contract.
        # Admit only the accepted modern role/house/proposition, not merely
        # a source string attached to a manual or mismatched recommendation.
        source=c.get("source")
        # Manual EVENT contracts authorize native contact inventory only; the
        # terminal event judgment remains explicitly withheld downstream.
        bound=source=="RECOMPUTED_TYPED_GRAPH" or c.get("status")=="MANUAL_EVENT_CONTACT_ONLY"
        if source=="RECOMPUTED_MODERN_TYPED_GRAPH":
            rec=d(md.get("house_assistant"))
            modern=d(rec.get("modern_house_recommendation"))
            if (rec.get("primary_doctrine")!="MODERN_10"
                or rec.get("selected_frontend_doctrine")!="MODERN_10"
                or modern.get("apply_allowed") is not True
                or rec.get("manual_override") is True
                or not rec.get("recommendation_hash")
                or rec.get("resulting_radical_house")!=target
                or modern.get("radical_house")!=target
                or (rec.get("base_house") or 1)!=owner
                or c.get("proposition")!=rec.get("proposition_type")
                or c.get("status") not in ("BOUND_SINGLE_TARGET","DERIVED_OWNER_SYMBOLIC_ONLY")):
                raise ValueError("MODERN_VERIFIED_BINDING_PROVENANCE_MISMATCH")
            bound=True
        return owner,target,bound
    advisory=d(md.get("open_house_diagnostic"))
    if advisory and h(advisory.get("matter_owner_house")):
        return advisory["matter_owner_house"],target,False
    # Old or complex specialist contracts remain unchanged; do not convert
    # them to a new generic event by guessing H1.
    raise ValueError("NO_SINGLE_TARGET_V75_CONTRACT")

def _canonical_full_inputs(a,owner,target):
    if owner==1:
        return d(a.get("final_judgment")),d(a.get("perfection"))
    row=d(d(d(a.get("doctrine_comparison")).get("v75_contexts")).get("owner_event_geometry"))
    if row.get("subject_house")==owner and row.get("event_house")==target:
        return d(row.get("matrix_judgment")),d(row.get("perfection"))
    return {},{}


def _canonical_inputs(a,owner,target):
    j,full=_canonical_full_inputs(a,owner,target)
    return j,d(full.get("perfection_of_matter"))


def attach_contact_timing(report,full,epoch,requested):
    from .complex_synthesis_v78 import canonical_contacts,author_contacts,timing
    for model,row in report.get("models",{}).items():
        if model=="ENGINE":
            # Never elevate an archived route beyond its actual scoped admission.
            allowed=set(row.get("route_ids") or [])
            records=[r for r in canonical_contacts(full,epoch) if r["route_id"] in allowed]
        else:records=author_contacts(row,epoch)
        row["contact_timing"]={**timing(records,epoch),"requested":requested,"contacts":records,
            "symbolic_calendar_authority":False}
    return report

def _summary(r):
    return {k:r.get(k) for k in ("status","symbolic_outcome","reason","pair","source","condition_policy") if k in r}

def build_report(request,a):
    c=d(d(a.get("semantic_metadata")).get("semantic_contract_v75"))
    if c.get("status") in ("COMPLEX_ROLE_GRAPH_SYMBOLIC","COMPLEX_BINDING_UNRESOLVED"):
        from .complex_role_graph_v78 import evaluate_complex
        return evaluate_complex(request,a,c)
    g=_semantic_graph(a)
    # Manual house selection can legitimately have no provider graph.  Carry
    # the independently resolved contract intent into this report; the house
    # override supplies geometry only and must not turn an EVENT into STATE.
    if (c.get("source")=="OPERATOR_SELECTED_HOUSE_HYPOTHESIS" or not g.get("question_intent")) and c.get("intent") in ("EVENT","STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER"):
        g={**g,"question_intent":c.get("intent"),"matter_code":c.get("matter_code"),
           "event_kind":c.get("event_kind"),"timing_intent":c.get("timing_intent") or "NONE"}
    out={"version":VERSION,"revision":REVISION,"complete_doctrine":False,"event_prediction_certified":False,
         "canonical_judgment_changed":False,"intent":g.get("question_intent"),"matter":g.get("matter_code"),
         "proposition":a.get("proposition_type"),"models":{},"systems":{},
         "timing":{"status":"LEGACY_TIMING_RETAINED_NO_NEW_ADMISSION","existing":a.get("timing_answer")}}
    try:owner,target,bound=select_binding(a)
    except ValueError as exc:
        return {**out,"status":"INPUT_UNRESOLVED","reason":str(exc)}
    intent=g.get("question_intent")
    manual_event=(c.get("status")=="MANUAL_EVENT_CONTACT_ONLY"
                  and c.get("source")=="OPERATOR_SELECTED_HOUSE_HYPOTHESIS")
    if intent not in ("EVENT","STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER"):
        return {**out,"status":"INPUT_UNRESOLVED","reason":"TYPED_INTENT_REQUIRED"}
    # If a specialized old payload was evaluated, the new report does not
    # appropriate its multi-role judgment.
    if d(a.get("proposition")).get("role_bindings"):
        return {**out,"status":"IMPLEMENTATION_LIMIT","reason":"SPECIALIST_MULTI_ROLE_PIPELINE_RETAINED"}
    chart=restore_chart(a["chart"])
    charts={"REGIOMONTANUS":chart}
    if request.include_house_system_comparison:
        event=HoraryEvent.from_utc(utc_datetime=request.event.datetime.astimezone(timezone.utc),
            timezone_name=request.event.timezone,latitude=request.event.latitude,
            longitude=request.event.longitude,location_name=request.event.location_name)
        for k,system in (("PLACIDUS",b"P"),("WHOLE_SIGN",b"W")):
            ch=build_chart_from_event(event,house_system=system)
            if ch.jd_ut!=chart.jd_ut or ch.planets!=chart.planets:
                raise ValueError("HOUSE_SYSTEM_CHANGED_ASTRONOMICAL_IDENTITY")
            charts[k]=ch
    scope=source_scope(g.get("matter_code"),a.get("proposition_type"),intent,event_kind=g.get("event_kind"),owner=owner,target=target)
    data=None
    if bound and intent=="EVENT" and request.include_doctrine_comparison and not scope.startswith("MEDICAL_"):
        pairs=[]
        for ch in charts.values():
            pair=rulers(ch,owner,target);pairs.append(pair)
            lp=lunar_pair(owner,target,pair)
            if lp:pairs.append(lp)
            if pair[0]==pair[1]:
                alt=alternative(ch,owner,target)
                if alt.get("selected_pair"):pairs.append(alt["selected_pair"])
        if any(x[0]!=x[1] for x in pairs):
            data=inventory(chart,past_days=2.,future_days=horizon(chart,pairs))
    kwargs=dict(owner=owner,target=target,intent=intent,matter=g.get("matter_code"),
        proposition=a.get("proposition_type"),event_kind=g.get("event_kind"),bound=bound,
        authors=request.include_doctrine_comparison,shared_inventory=data)
    candidates=(g.get("timing_intent"),a.get("timing_intent"),c.get("timing_intent"),
                "BY_DEADLINE" if getattr(request,"horizon_mode",None)=="DEADLINE" else "NONE")
    requested=next((x for x in candidates if x not in (None,"","NONE","AMBIGUOUS")),"NONE")
    for k,ch in charts.items():
        j,full=_canonical_full_inputs(a,owner,target) if k=="REGIOMONTANUS" else ({},{})
        # Reuse an existing primary route; if no route was evaluated for a
        # confirmed distinct pair, invoke the same native kernel as the other
        # house systems. Never replace conflicting archived identities.
        pair=rulers(ch,owner,target)
        manual_route=None
        if manual_event:
            # Always derive from the explicit owner and matter, never from
            # the radical querent or an unrelated legacy matrix. Formal
            # traditional geometry is not the primary MODERN_10 verdict.
            if request.include_doctrine_comparison:
                manual_route=serialize_structure(evaluate_owner_route(ch,owner,target))
                if (manual_route["subject_house"],manual_route["event_house"])!=(owner,target) or list(manual_route["principals"])!=list(pair):
                    raise ValueError("MANUAL_OWNER_ROUTE_IDENTITY")
                j=d(manual_route.get("matrix_judgment"));full=d(manual_route.get("perfection"))
            else:j,full={},{}
        elif bound and intent=="EVENT" and scope in ("GENERIC_OCCURRENCE","OWN_RESOURCE_RECEIPT_ONLY") and pair[0]!=pair[1] and not j and not full:
            route=serialize_structure(evaluate_owner_route(ch,owner,target))
            j=d(route.get("matrix_judgment"));full=d(route.get("perfection"))
        p=d(full.get("perfection_of_matter"))
        r=evaluate(ch,canonical=j,perfection=p,**kwargs)
        if manual_event:
            r["semantic_intent_verified"]=False
            r["event_judgment_authorized"]=False
            r["binding_scope"]="EXPLICIT_OPERATOR_HOUSES_ONLY"
            r["manual_owner_route"]=manual_route if manual_route is not None else {
                "status":"NOT_REQUESTED","subject_house":owner,"event_house":target,
                "principals":list(pair),"event_interpretation_allowed":False}
            # The legacy engine row must not imply that computed geometry was
            # missing or that this contact-only hypothesis predicted an event.
            r["models"]["ENGINE"].update(status="IMPLEMENTATION_LIMIT",
                reason="MANUAL_EVENT_POLICY_NOT_AUTHORIZED",
                symbolic_outcome=None,event_prediction_certified=False)
        if intent=="EVENT" and requested not in ("NONE","AMBIGUOUS"):
            attach_contact_timing(r,full,ch.jd_ut,requested)
        out["systems"][k]=r
    primary=out["systems"]["REGIOMONTANUS"]
    out.update(status="EVALUATED_WITH_EXPLICIT_SCOPE",owner=owner,target=target,
        models=primary["models"],binding=primary["binding"],scope=scope)
    if manual_event:
        out.update(semantic_intent_verified=False,event_judgment_authorized=False,
                   binding_scope="EXPLICIT_OPERATOR_HOUSES_ONLY")
    if intent=="EVENT" and requested not in ("NONE","AMBIGUOUS"):
        out["timing"].update(requested=requested,contact_authority="ASTRONOMICAL_CONTACTS_ONLY",
            models={n:m.get("contact_timing") for n,m in primary["models"].items()},real_event_date=None)
    out["comparison"]={"primary":"REGIOMONTANUS","systems":{k:{
        "pair":v["pair"],"models":{n:_summary(m) for n,m in v["models"].items()},
        "occupied_houses":{n:{role:z["occupied_house"] for role,z in d(m.get("conditions")).items()}
            for n,m in v["models"].items()}} for k,v in out["systems"].items()},
        "legacy_primary_status":d(a.get("final_judgment")).get("status"),
        "no_vote":True}
    return serialize_structure(out)

def attach(request,result):
    if not isinstance(result,CompletedAnalysis):return result
    a=result.analysis.model_dump(mode="json")
    from .modern_primary_bridge import safe_build_from_analysis
    modern=safe_build_from_analysis(a,request)
    try:r=build_report(request,a)
    except Exception as exc:
        log.exception("V78 contextual judgment failed")
        r={"version":VERSION,"status":"CALCULATION_ERROR","reason":type(exc).__name__+": "+str(exc)[:500],
           "complete_doctrine":False,"event_prediction_certified":False,"models":{}}
        c=d(d(a.get("semantic_metadata")).get("semantic_contract_v75"))
        if c.get("status") in ("COMPLEX_ROLE_GRAPH_SYMBOLIC","COMPLEX_BINDING_UNRESOLVED"):
            r["complex"]=True
    r["modern_primary"]=modern
    # Revalidate and compute a new hash only for the current calculation.
    update={"doctrine_comparison":{**(result.analysis.doctrine_comparison or {}),"contextual_judgment_v78":r}}
    # Keep the requested horizon visible at the payload boundary even when
    # the legacy adapter had no timing intent of its own.  Contact timing
    # remains evidence-only and never becomes a calendar prediction.
    requested=(r.get("timing") or {}).get("requested")
    if requested not in (None,"","NONE","AMBIGUOUS"):
        update.update(timing_intent=TimingIntent(requested),timing_requested=True)
    new=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(update=update).model_dump_json())
    return CompletedAnalysis(analysis=new,analysis_sha256=analysis_sha256(new))

STATUS={"DETERMINATE":"сформовано традиційне судження","CONDITIONAL":"умовна символічна оцінка",
    "MIXED":"змішані свідчення","IMPLEMENTATION_LIMIT":"межа реалізованої доктрини",
    "INPUT_UNRESOLVED":"не визначено необхідні ролі або намір","CALCULATION_ERROR":"помилка обчислення"}
OUTCOME={"EXACT_ROUTE_CONDITIONALLY_AVAILABLE":"точний маршрут є, але його реалізація залежить від невирішених перешкод або мотивації",
    "LUNAR_ROUTE_SUPPORTED":"є слабше свідчення через Місяць, потрібне незалежне підтвердження",
    "RESOURCE_RECEIPT_ROUTE_SUPPORTED":"допущене свідчення надходження ресурсу, не чистого прибутку",
    "PERFECTION_SUPPORTED":"допущений маршрут перфекції","VERIFIED_ROUTES_BLOCKED":"перевірені маршрути заблоковані",
    "CONFLICTING_ROUTE_TESTIMONY":"конфлікт маршрутних свідчень","SYMBOLIC_TRADEOFFS":"символічні переваги та обмеження",
    "SYMBOLIC_DIMENSIONS_COMPARED":"порівняно окремі характеристики"}
REASONS={
    "NO_ADMISSIBLE_CURRENT_BRANCH":"знайдені контакти виходять за межі допуску поточної аплікації; це не заперечення всієї події",
    "SHARED_RULER":"один управитель двох ролей; незалежна пара не встановлена в цій моделі",
    "BOUNDED_SEARCH_CANNOT_ESTABLISH_GLOBAL_NEGATIVE":"у перевіреному вікні немає допущеного маршруту; відсутність результату не є глобальним «ні»",
    "VERIFIED_GEOMETRY_WITH_UNRESOLVED_PREVENTION_OR_MOTIVATION":"геометрія підтверджена, але роль перешкоди або мотивація не встановлені",
    "WEAKER_QUERENT_MOON_TESTIMONY_REQUIRES_CORROBORATION":"окреме місячне свідчення потребує підтвердження",
    "MEDICAL_OR_MORTALITY_NO_EVENT_PREDICTION":"для медичних подій і питань смерті прогноз не формується",
    "NO_IMMEDIATE_SAME_SIGN_LUNAR_CONTACT_TO_MATTER":"найближчий контакт Місяця в поточному знаку не утворює прямого маршруту до предмета"}
FAMILIES={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет",
    "term":"терм","face":"фас","detriment":"вигнання","fall":"падіння"}
MOTION={"DIRECT":"прямий","RETROGRADE":"ретроградний","ZERO_SPEED":"нульова швидкість"}
HOUSE_CLASS={"ANGULAR":"кутовий","SUCCEDENT":"наступний","CADENT":"падаючий"}

def condition_text(report,r,name):
    # A descriptive assessment contains actual conditions rather than just
    # a status. Medical themes remain chart geometry, not bodily diagnosis.
    if report.get("intent") not in ("STATE","QUALITY","ADVISABILITY","BENEFIT_HARM"):return ""
    result=[]
    for role,label in (("subject","Суб’єкт"),("matter","Предмет")):
        row=d(d(r.get("conditions")).get(role))
        if not row:continue
        pos=", ".join(FAMILIES.get(x,x) for x in row.get("positive_families",[])) or "не виявлено"
        neg=", ".join(FAMILIES.get(x,x) for x in row.get("negative_families",[])) or "не виявлено"
        result.append(label+": "+name(row.get("planet"))+", власні достоїнства — "+pos+
            "; дебілітації — "+neg+"; H"+str(row.get("occupied_house"))+
            " ("+HOUSE_CLASS.get(row.get("house_class"),str(row.get("house_class")))+"); рух — "+
            MOTION.get(row.get("motion"),str(row.get("motion")))+".")
    rec=r.get("reception")
    if isinstance(rec,(list,tuple)):
        for x in rec:
            fam=", ".join(FAMILIES.get(y,y) for y in x.get("families",[])) or "не виявлено"
            result.append("Рецепція: "+name(x.get("receiver"))+" приймає "+name(x.get("received"))+" — "+fam+".")
    elif isinstance(rec,Mapping):
        for x in rec.get("directions",[]):
            pos=", ".join(FAMILIES.get(y,y) for y in x.get("positive_families",[])) or "не виявлено"
            neg=", ".join(FAMILIES.get(y,y) for y in x.get("negative_families",[])) or "не виявлено"
            result.append("Спрямоване свідчення "+name(x.get("actor"))+" → "+name(x.get("toward"))+
                ": достоїнства — "+pos+"; дебілітації — "+neg+".")
    if result:result.append("Це характеристики символічних ролей карти, а не підтверджений реальний стан або рекомендація.")
    return " ".join(result)

def summary_rows(report):
    if not report:return []
    from .modern_primary_bridge import summary_rows as modern_rows
    modern=modern_rows(report)
    if report.get("complex"):
        from .complex_role_graph_v78 import summary_rows as complex_rows
        return modern+complex_rows(report,summary_rows)
    from .universal_bridge_v73 import name,BANDS
    rows=[]
    for model,r in report.get("models",{}).items():
        text=model+": "+STATUS.get(r["status"],r["status"])+"."
        if r.get("symbolic_outcome"):
            x=r["symbolic_outcome"]
            text+=" "+OUTCOME.get(x,BANDS.get(x,x))+"."
        if r.get("pair"):text+=" Пара: "+ " / ".join(name(p) for p in r["pair"])+"."
        text+=" Підстава: "+REASONS.get(r["reason"],r["reason"])+"."
        if r.get("remaining_limits"):text+=" Не визначено: "+", ".join(r["remaining_limits"])+"."
        if "admitted_routes" in r:text+=" Допущених маршрутів: "+str(len(r["admitted_routes"]))+"."
        if r.get("conditional_routes"):text+=" Умовних, не допущених до термінального судження маршрутів: "+str(len(r["conditional_routes"]))+"."
        if r.get("rejected_current_branches"):text+=" Кандидатів поза межами поточної політики: "+str(r["rejected_current_branches"])+"."
        lunar=d(r.get("lunar_channel"))
        if lunar:
            lj=d(lunar.get("judgment"))
            text+=" Місячний канал: "+"/".join(name(p) for p in lunar["pair"])+". "+REASONS.get(lj.get("reason"),str(lj.get("reason","")))+"."
            if not lunar.get("same_matter_binding"):text+=" Це окрема гіпотеза прив’язки, не спільне судження з основною парою."
        contact=d(r.get("contact_timing"))
        if contact:
            lo,hi=contact.get("earliest_days"),contact.get("latest_days")
            if lo is not None and hi is not None:
                text+=" Астрономічні контакти допущених маршрутів: "+format(lo,".4f")+"–"+format(hi,".4f")+" діб від карти; це не календарний прогноз події."
            else:text+=" Час допущених контактів не встановлено; дату події не визначено."
        details=condition_text(report,r,name)
        if details:text+=" "+details
        rows.append({"id":model,"title":"V78 — "+model,"text":text})
    if not rows:
        rows.append({"id":"SCOPE","title":"V78 — застосовність","text":STATUS.get(report.get("status"),report.get("status",""))+
            ". "+str(report.get("reason",""))+"."})
    c=d(report.get("comparison"));systems=d(c.get("systems"))
    if len(systems)>1:
        for k,v in systems.items():
            text=k+": "+"/".join(name(p) for p in v["pair"])+". "
            text+="; ".join(n+" — "+STATUS.get(m["status"],m["status"]) for n,m in v["models"].items())+"."
            rows.append({"id":k,"title":"V78 — системи домів","text":text})
    return modern+rows

def append_view(r,a):
    report=d(d(a.get("doctrine_comparison")).get("contextual_judgment_v78"))
    if not report:return r
    r["contextual_judgment_v78"]=report
    for row in summary_rows(report):
        r.setdefault("sections",[]).append({"title":row["title"],"paragraphs":[row["text"]],
            "authority":row.get("authority","SOURCE_SCOPED_TRADITIONAL_JUDGMENT")})
    return r

def append_fact(completed,payload):
    report=d(d(completed.analysis.doctrine_comparison).get("contextual_judgment_v78"))
    if not report or "PARAM:V78:CONTEXTUAL_JUDGMENT" in payload.fact_ids:return payload
    from .explanation import GroundedFact
    # Full evidence remains in the immutable archive. Narrator receives
    # concise server-owned scoped statements, not an unrestricted prediction.
    fact=GroundedFact(fact_id="PARAM:V78:CONTEXTUAL_JUDGMENT",category="PARAMETER",
        value={"authority":"diagnostic","value":{"version":VERSION,"rows":summary_rows(report),
                "scope":report.get("scope"),"complex":report.get("complex",False),
                **({"primary_model":"MODERN_10"} if "modern_primary" in report else {}),
                "transport_house_is_not_global_matter":bool(report.get("complex")),
                "event_prediction_certified":False}},
        source="analysis.doctrine_comparison.contextual_judgment_v78")
    return payload.model_copy(update={"qualifying_evidence":payload.qualifying_evidence+(fact,)})


# HORAR_MANUAL_PROFILE_FALLBACK_V1
_attach_before_manual_profile_v1 = attach

def _restore_manual_profile_v1(request, result):
    from datetime import datetime, timezone
    from .models import CompletedAnalysis, HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    from .modern_primary_bridge import chart_views
    from .profile_evidence_v31 import build as build_profile
    from horary_engine.event import HoraryEvent
    from horary_engine.houses import resolve_radical_house, resolve_turned_house
    from horary_engine.integration import chart_cusp_signs
    from horary_engine.significators import resolve_significators
    from horary_engine.universal_symbolic_v73 import restore_chart

    if not isinstance(result, CompletedAnalysis):
        return result
    # HORAR_PROFILE_PREJUDGMENT_V2_R2: astronomical evidence is independent of selection source.
    a = result.analysis.model_dump(mode="json")
    if a.get("chart_calculation") != "SUCCESS" or a.get("question") != request.question:
        return result
    comparison = dict(a.get("doctrine_comparison") or {})
    old = comparison.get("profile_evidence_v31") or {}
    expected = {"REGIOMONTANUS"}
    if request.include_house_system_comparison:
        expected.update(("PLACIDUS", "WHOLE_SIGN"))
    if set(old.get("systems") or {}) == expected:
        # Do not silently overwrite an existing profile, even if inconsistent.
        return result
    if old.get("systems"):
        return result

    # Reuse the archived epoch and validated current input, not server-now.
    e = request.event
    event = HoraryEvent.from_utc(
        utc_datetime=e.datetime.astimezone(timezone.utc),
        timezone_name=e.timezone, latitude=e.latitude,
        longitude=e.longitude, location_name=e.location_name,
    )
    archived = a["event"]
    utc = datetime.fromisoformat(archived["utc_datetime"].replace("Z", "+00:00"))
    if utc != event.utc_datetime or archived["latitude"] != e.latitude or archived["longitude"] != e.longitude:
        raise ValueError("Manual profile event identity mismatch")
    if archived["timezone"] != e.timezone:
        raise ValueError("Manual profile timezone mismatch")
    chart = restore_chart(a["chart"])
    if (chart.latitude, chart.longitude) != (e.latitude, e.longitude):
        raise ValueError("Manual profile chart coordinates mismatch")
    house = (resolve_radical_house(request.house.radical_house)
             if request.house.mode == "RADICAL" else
             resolve_turned_house(request.house.reference_house, request.house.turned_house_number))
    if house.radical_house != a["house_resolution"]["radical_house"]:
        raise ValueError("Manual profile house mismatch")
    sig = resolve_significators(chart_cusp_signs(chart), house)
    profile = build_profile(event, chart, house, sig, request.include_house_system_comparison)
    if set(profile.get("systems") or {}) != expected:
        raise ValueError("Manual profile system coverage mismatch")
    # V6 archive contract: only REGIOMONTANUS has native weighted rows.
    # Alternative systems retain their independently computed geometry.
    primary = profile["systems"]["REGIOMONTANUS"]
    views = chart_views({**a, "doctrine_comparison": {**comparison, "profile_evidence_v31": profile}})
    native = primary.get("native_affetics_v6")
    if native is None:
        # A geometry-only V31 producer may lack the V6 transport wrapper.
        # Calculate the missing primary packet with the installed engine,
        # not with invented values or a different instant/house system.
        from horary_engine.modern_affetics_v6 import evaluate, point_affetics
        from .modern_affetics_v1 import collect_point_variants
        ch = views["REGIOMONTANUS"]
        native = evaluate(ch)
        variants = collect_point_variants(ch)
        native["point_variants"] = variants
        native["points"] = point_affetics(ch.cusps, {**variants, "sect": native["sect"]})
        primary["native_affetics_v6"] = native
    if (native.get("version") != "MODERN_10_AFFETICS_V6"
            or native.get("epoch_jd") != chart.jd_ut
            or set(native.get("rows") or {}) != set(primary["planet_facts"])
            or not native.get("points")):
        raise ValueError("Incomplete REGIOMONTANUS native V6 affetics")
    for p, fact in primary["planet_facts"].items():
        row = native["rows"][p]
        if (row.get("planet") != p
                or abs((row["longitude"]-fact["longitude"]+180)%360-180)>1e-6
                or abs(row["speed_longitude"]-fact["speed_longitude"])>1e-7):
            raise ValueError("REGIOMONTANUS native V6 geometry mismatch "+p)
    comparison["profile_evidence_v31"] = profile
    # Native chart_views verifies epoch, all ten planets, common astronomy,
    # primary cusps and cross-system position identity before adoption.
    chart_views({**a, "doctrine_comparison": comparison})
    new = HoraryAnalysisPayloadV1.model_validate_json(
        result.analysis.model_copy(update={"doctrine_comparison": comparison}).model_dump_json()
    )
    return CompletedAnalysis(analysis=new, analysis_sha256=analysis_sha256(new))

def attach(request, result):
    import logging
    try:
        result = _restore_manual_profile_v1(request, result)
    except Exception:
        logging.getLogger(__name__).exception("Manual V31 profile repair failed")
        # Fail closed: original unresolved analysis remains unresolved.
    return _attach_before_manual_profile_v1(request, result)

# HORAR_MANUAL_ALTERNATIVES_V1
_attach_before_manual_alternatives_v1 = attach

def _manual_alternatives_v1(request, result):
    from dataclasses import replace
    from .modern_primary_bridge import _manual_house_context, _sensitive_manual_matter_v1, chart_views
    from horary_engine.universal_symbolic_v73 import restore_chart
    from horary_engine.contextual_judgment_v78 import evaluate, rulers, horizon, lunar_pair
    from horary_engine.shared_ruler_v77 import select as alternative
    from horary_engine.chronology_audit import inventory
    if not isinstance(result, CompletedAnalysis) or not request.include_doctrine_comparison:
        return result
    if request.house_selection_source not in ("MANUAL","AI_RECOMMENDED_MODIFIED"):
        return result
    a = result.analysis.model_dump(mode="json")
    comparison = dict(a.get("doctrine_comparison") or {})
    report = dict(comparison.get("contextual_judgment_v78") or {})
    if report.get("complex"):
        return result
    ctx = _manual_house_context(a, request)
    if ctx is None:
        return result
    owner,target = ctx["subject_house"],ctx["matter_house"]
    modern = report.get("modern_primary") or {}
    # Use only the exact current calculation and its validated manual roles.
    if not modern.get("systems"):
        return result
    expected = {"REGIOMONTANUS"}
    if request.include_house_system_comparison:
        expected.update(("PLACIDUS","WHOLE_SIGN"))
    views = chart_views(a)
    if set(views)!=expected:
        raise ValueError("MANUAL_ALTERNATIVE_SYSTEM_SCOPE_MISMATCH")
    previous = report.get("systems") or {}
    reuse = (set(previous)==expected and all(
        r.get("owner")==owner and r.get("target")==target and r.get("binding")=="VERIFIED"
        and {"LILLY","FRAWLEY"}<=set(r.get("models") or {})
        for r in previous.values()))
    sensitive = _sensitive_manual_matter_v1(a,request)
    if reuse:
        systems = previous
    else:
        traditional = restore_chart(a["chart"])
        # Explicit seven-planet chart per house system; never pass ten planets
        # to an author's traditional dignity or contact rules.
        charts = {k:replace(ch,planets=traditional.planets) for k,ch in views.items()}
        pairs=[]
        if not sensitive:
            for ch in charts.values():
                pair=rulers(ch,owner,target);pairs.append(pair)
                lp=lunar_pair(owner,target,pair)
                if lp:pairs.append(lp)
                if pair[0]==pair[1]:
                    alt=alternative(ch,owner,target).get("selected_pair")
                    if alt:pairs.append(alt)
        shared = (inventory(charts["REGIOMONTANUS"],past_days=2.,
                    future_days=horizon(charts["REGIOMONTANUS"],pairs))
                  if any(x[0]!=x[1] for x in pairs) else None)
        systems={}
        for key,ch in charts.items():
            # A selected house confirms the role, not the semantic proposition.
            # Unclassified manual events receive only a contact/condition audit.
            r=evaluate(ch,owner=owner,target=target,
                       intent="STATE" if sensitive else "EVENT",
                       matter=sensitive[0] if sensitive else None,
                       proposition=None,bound=True,authors=True,shared_inventory=shared)
            r["manual_role_binding"]={"subject_house":owner,"matter_house":target,
                "source":"OPERATOR_SELECTED_HOUSES","semantic_intent_verified":False,
                "event_prediction_certified":False}
            for author in ("LILLY","FRAWLEY"):
                m=r["models"][author]
                m["manual_role_binding"]=dict(r["manual_role_binding"])
                m["native_status"]=m["status"]
                m["native_reason"]=m["reason"]
                if not sensitive:
                    # Do not silently turn an unclassified proposition into
                    # a typed YES/NO. Expose actual route testimony instead.
                    routes=(m.get("direct") or [])+(m.get("indirect") or [])
                    admitted=[x for x in routes if x.get("status")=="ADMITTED_HISTORICAL_ROUTE" and x.get("contact_ids")]
                    conditional=[x for x in routes if x.get("status")=="CONDITIONAL_HISTORICAL_ROUTE" and x.get("contact_ids")]
                    m["manual_symbolic_status"]="CONDITIONAL" if admitted or conditional else "INDETERMINATE"
                    m["manual_symbolic_reason"]=("MANUAL_ADMITTED_ROUTE_TESTIMONY" if admitted else
                        "MANUAL_CONDITIONAL_ROUTE_TESTIMONY" if conditional else "MANUAL_NO_ADMITTED_DIRECTION")
                    m["manual_route_counts"]={"admitted":len(admitted),"conditional":len(conditional)}
                else:
                    m["manual_symbolic_status"]="DESCRIPTIVE"
                    m["manual_symbolic_reason"]="MEDICAL_SYMBOLIC_DESCRIPTION_ONLY"
            systems[key]=r
    primary=systems["REGIOMONTANUS"]
    # Preserve the old canonical output and modern primary object verbatim.
    report["manual_alternative_context"]={"version":"HORAR_MANUAL_ALTERNATIVES_V1",
        "subject_house":owner,"matter_house":target,"selection_source":ctx["selection_source"],
        "semantic_intent_verified":bool(reuse) and report.get("semantic_intent_verified") is not False,"event_prediction_certified":False,
        "mode":"EXISTING_VERIFIED_SCOPE" if reuse else "MANUAL_ROLE_SYMBOLIC_ONLY",
        "systems":{k:{n:v["models"][n] for n in ("LILLY","FRAWLEY")} for k,v in systems.items()}}
    if not reuse and not report.get("models"):
        report["models"]={n:primary["models"][n] for n in ("LILLY","FRAWLEY")}
        report["systems"]=systems
        report["comparison"]={"primary":"REGIOMONTANUS","systems":{k:{
            "pair":v["pair"],"models":{n:{x:m.get(x) for x in ("status","symbolic_outcome","reason","pair","source")}
                for n,m in v["models"].items() if n in ("LILLY","FRAWLEY")},
            "occupied_houses":{n:{role:z["occupied_house"] for role,z in (m.get("conditions") or {}).items()}
                for n,m in v["models"].items() if n in ("LILLY","FRAWLEY")}}
            for k,v in systems.items()},"no_vote":True}
    comparison["contextual_judgment_v78"]=report
    new=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(
        update={"doctrine_comparison":comparison}).model_dump_json())
    return CompletedAnalysis(analysis=new,analysis_sha256=analysis_sha256(new))

def attach(request,result):
    result=_attach_before_manual_alternatives_v1(request,result)
    try:
        return _manual_alternatives_v1(request,result)
    except Exception as exc:
        # Keep a successful MODERN_10 result; expose the actual alternative
        # calculation failure rather than falsely reporting no testimony.
        log.exception("Manual author alternative calculation failed")
        if not isinstance(result,CompletedAnalysis):raise
        a=result.analysis.model_dump(mode="json")
        comparison=dict(a.get("doctrine_comparison") or {})
        r=dict(comparison.get("contextual_judgment_v78") or {})
        r["manual_alternative_context"]={"version":"HORAR_MANUAL_ALTERNATIVES_V1",
             "status":"CALCULATION_ERROR","reason":type(exc).__name__,"systems":{}}
        comparison["contextual_judgment_v78"]=r
        new=HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_copy(
            update={"doctrine_comparison":comparison}).model_dump_json())
        return CompletedAnalysis(analysis=new,analysis_sha256=analysis_sha256(new))


# HORAR_PRIMARY_PROFILE_BOOTSTRAP_V23
_v23_previous_attach=attach

def _v23_check_profile_tables(profile,epoch):
    """Match the native V6 archive producer and V3 essential-factor contract.

    V6 writes a complete table for REGIOMONTANUS. Alternative system
    rows may omit that table. They inherit degree-based factors only
    through V3's existing verified same-position path; never copy
    Regiomontanus house/angle/accidental fields into another system.
    """
    from horary_engine.modern_benefit_harm_v1 import checked_table
    systems=profile["systems"]
    primary=systems["REGIOMONTANUS"]
    reference=primary.get("native_affetics_v6")
    if not isinstance(reference,dict) or not reference:
        raise ValueError("V23 missing mandatory Regiomontanus native V6 table")
    for system,g in systems.items():
        tab=g.get("native_affetics_v6")
        if tab is None and system!="REGIOMONTANUS":
            continue
        if not isinstance(tab,dict) or tab.get("version")!="MODERN_10_AFFETICS_V6":
            raise ValueError("V23 invalid native affetics version in "+system)
        checked_table(g,epoch,tab["sect"])

def _v23_native_profile(request,result):
    """Supply the mandatory MODERN_10 astronomical profile before V78.
    The optional historical author comparison is not the source of primary
    astronomy. The accepted chart is the sole time/coordinate authority.
    Never change semantic binding or the existing house comparison option.
    """
    from datetime import datetime,timezone
    from .models import CompletedAnalysis,HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    from .profile_evidence_v31 import build as build_profile
    from .modern_primary_bridge import chart_views
    from horary_engine.event import HoraryEvent
    from horary_engine.houses import resolve_radical_house,resolve_turned_house
    from horary_engine.integration import chart_cusp_signs
    from horary_engine.significators import resolve_significators
    from horary_engine.universal_symbolic_v73 import restore_chart
    from horary_engine.modern_benefit_harm_v1 import checked_table
    if not isinstance(result,CompletedAnalysis):return result
    a=result.analysis.model_dump(mode="json")
    if a.get("chart_calculation")!="SUCCESS":return result
    if a.get("question")!=request.question:raise ValueError("V23 question identity")
    dc=dict(a.get("doctrine_comparison") or {})
    old=dc.get("profile_evidence_v31") or {}
    expected={"REGIOMONTANUS"}
    if request.include_house_system_comparison:expected.update(("PLACIDUS","WHOLE_SIGN"))
    if old.get("systems"):
        # Existing complete data are not replaced. Existing partial or
        # corrupted data must not be silently relabelled as verified.
        if set(old["systems"])!=expected:raise ValueError("V23 existing profile system scope")
        chart_views(a)
        _v23_check_profile_tables(old,a["chart"]["jd_ut"])
        return result
    # Rebuild only missing/unavailable profile evidence for the CURRENT
    # calculation. Do not recover data from browser previews or old charts.
    archived=a["event"];e=request.event
    utc=datetime.fromisoformat(archived["utc_datetime"].replace("Z","+00:00"))
    if utc.tzinfo is None:raise ValueError("V23 archived event timezone")
    if (archived["latitude"],archived["longitude"],archived["timezone"])!=(e.latitude,e.longitude,e.timezone):
        raise ValueError("V23 event location identity")
    if getattr(request,"chart_time_source",None)=="MANUAL" and utc!=e.datetime.astimezone(timezone.utc):
        raise ValueError("V23 manual event epoch identity")
    event=HoraryEvent.from_utc(utc_datetime=utc,timezone_name=archived["timezone"],
        latitude=archived["latitude"],longitude=archived["longitude"],location_name=archived["location_name"])
    chart=restore_chart(a["chart"])
    if (chart.latitude,chart.longitude)!=(event.latitude,event.longitude):raise ValueError("V23 chart coordinates")
    from horary_engine.chart import datetime_to_jd_ut
    if abs(datetime_to_jd_ut(event.utc_datetime)-chart.jd_ut)>1e-8:raise ValueError("V23 chart epoch")
    h=request.house
    house=resolve_radical_house(h.radical_house) if h.mode=="RADICAL" else resolve_turned_house(h.reference_house,h.turned_house_number)
    if house.radical_house!=a["house_resolution"]["radical_house"]:raise ValueError("V23 resolved house mismatch")
    sig=resolve_significators(chart_cusp_signs(chart),house)
    profile=build_profile(event,chart,house,sig,request.include_house_system_comparison)
    if set(profile.get("systems") or {})!=expected:raise ValueError("V23 new profile system scope")
    dc["profile_evidence_v31"]=profile
    view={**a,"doctrine_comparison":dc}
    views=chart_views(view)
    if set(views)!=expected:raise ValueError("V23 native chart view scope")
    _v23_check_profile_tables(profile,chart.jd_ut)
    # The V78 pipeline receives this immutable native profile before
    # choosing any doctrine verdict. No final judgment is assigned here.
    payload=HoraryAnalysisPayloadV1.model_validate_json(
        result.analysis.model_copy(update={"doctrine_comparison":dc}).model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    after=out.analysis.model_dump(mode="json")
    if after.get("doctrine_comparison")!=dc or {k:v for k,v in after.items() if k!="doctrine_comparison"}!={k:v for k,v in a.items() if k!="doctrine_comparison"}:
        raise ValueError("V23 profile bootstrap changed unrelated analysis data")
    return out

def attach(request,result):
    import logging
    try:
        prepared=_v23_native_profile(request,result)
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,IndexError):
        logging.getLogger(__name__).exception("V23 PRIMARY V31 PROFILE BOOTSTRAP FAILED")
        # Do not generate a fabricated profile or override a doctrine result.
        # The existing route reports its explicit calculation failure.
        prepared=result
    return _v23_previous_attach(request,prepared)
