"""V75 semantic contract and calculation dispatch.

Recompute a single-target graph binding before granting precedence over a
neutral legacy probe. The recommendation digest is an integrity check, not
an authentication signature. Never grant a new historical terminal rule.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from collections.abc import Mapping

VERSION="HORAR_SEMANTIC_CONTRACT_V75"
NON_EVENT={"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER"}
GENERIC={"EVENT_OCCURRENCE","ACQUISITION","PROFIT_OR_GAIN","SUCCESS_OF_ACTION","RELATIONSHIP_UNION","LOSS_OR_DAMAGE","RECOVERY"}
CURRENT=ContextVar("horar_semantic_contract_v75",default=None)

def d(x):return x if isinstance(x,Mapping) else {}
def enum(x):return getattr(x,"value",x)
def valid_house(h):return type(h) is int and 1<=h<=12

def select_legacy(entity,request):
    """Only override a neutral generic legacy probe, not specialized facts."""
    c=CURRENT.get()
    if not c or c["intent"]!="EVENT" or c["proposition"] not in GENERIC:return entity
    if getattr(request,"proposition_type",None)!=c["proposition"]:return entity
    if entity is not None and getattr(entity,"proposition_type",None)=="EVENT_OCCURRENCE" and c["proposition"]!="EVENT_OCCURRENCE":
        return None
    return entity

@contextmanager
def context(c):
    token=CURRENT.set(c)
    try:yield
    finally:CURRENT.reset(token)

def _house_matches(rec,request,house):
    if rec.resulting_radical_house!=house.radical_house:return False
    if rec.house_source=="RADICAL":
        return request.house.mode=="RADICAL" and rec.radical_house==request.house.radical_house
    if rec.house_source=="DERIVED":
        return request.house.mode=="TURNED" and (rec.base_house,rec.turned_house)==(request.house.reference_house,request.house.turned_house_number)
    return False

def contract(request,metadata,house):
    from .house_assistant import QuestionTargetRecommendation,HouseAssistantRequest,recommendation_hash,HouseAssistantError
    from .semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
    from .models import SubjectPerspective
    from .complex_role_graph_v78 import contract as complex_contract
    complex_result=complex_contract(request,metadata,house)
    if complex_result is not None:return complex_result
    raw=d(metadata.get("house_assistant"))
    env=d(raw.get("semantic_graph"))
    if not env:return None
    # Invalid graph envelopes cannot be silently reinterpreted as an event.
    invalid={"version":VERSION,"status":"SEMANTIC_CONTRACT_UNRESOLVED","intent":d(env.get("graph")).get("question_intent"),
             "proposition":None,"reason":"GRAPH_INTEGRITY_OR_ROLE_BINDING_UNRESOLVED"}
    try:
        rec=QuestionTargetRecommendation.model_validate(raw)
        g=SemanticQuestionGraph.model_validate_json(__import__("json").dumps(env["graph"],ensure_ascii=False))
        if (env.get("source_question")!=request.question or not rec.recommendation_hash
            or request.house_recommendation_hash!=rec.recommendation_hash
            or recommendation_hash(rec.model_copy(update={"recommendation_hash":None}))!=rec.recommendation_hash):
            return invalid
        # The existing open-house diagnostic validates operator proposals
        # separately. Do not change their authority or forge a direct binding.
        if rec.house_source not in ("RADICAL","DERIVED"):return None
        if request.house_selection_source!="AI_RECOMMENDED_ACCEPTED" or not _house_matches(rec,request,house):return invalid
        if rec.role_bindings or rec.evidence_role_bindings or rec.supporting_role_bindings or rec.structure_type!="SINGLE_TARGET":return None
        if g.ambiguity or g.question_intent not in NON_EVENT|{"EVENT"}:return invalid
        mode=metadata.get("subject_mode",request.subject_mode)
        perspective=enum(metadata.get("questioner_perspective",request.questioner_perspective))
        if perspective not in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"):return invalid
        form=metadata.get("subject_perspective") or request.subject_perspective
        if form is not None:form=SubjectPerspective.model_validate(form)
        # HORAR_MODERN_HOUSE_PRIMARY_V1
        if rec.primary_doctrine=="MODERN_10":
            from .modern_house_primary_v1 import modern_binding
            from types import SimpleNamespace
            ctx=HouseAssistantRequest(question=request.question,subject_mode=mode,
                subject_perspective=form,questioner_perspective=perspective)
            binding=modern_binding(g,ctx)
            if binding is None:return invalid
            modern=rec.modern_house_recommendation
            # MODERN_TYPED_HOUSE_PATH_V1: recompute signed semantic trace.
            from .modern_house_primary_v1 import PATH_REVISION,path_audit
            if modern.get("policy_revision")==PATH_REVISION:
                if modern.get("typed_house_path")!=path_audit(g,ctx,binding):return invalid
            if modern.get("apply_allowed") is not True or rec.selected_frontend_doctrine!="MODERN_10":return invalid
            if any(getattr(rec,k)!=binding[k] for k in ("house_source","radical_house","base_house","turned_house","resulting_radical_house","proposition_type")):return invalid
            if (modern.get("radical_house"),modern.get("base_house"),modern.get("turned_house"))!=(binding["resulting_radical_house"],binding["base_house"],binding["turned_house"]):return invalid
            base=binding["base_house"] or 1
            if not valid_house(base):return invalid
            if metadata.get("proposition_type") not in (None,binding["proposition_type"]):return invalid
            status=("NON_EVENT_SYMBOLIC_ONLY" if g.question_intent in NON_EVENT else
                    "DERIVED_OWNER_SYMBOLIC_ONLY" if base!=1 else "BOUND_SINGLE_TARGET")
            return {"version":VERSION,"status":status,"intent":g.question_intent,
                "matter_code":binding["topic"],"event_kind":g.event_kind,"subject_house":base,
                "matter_house":house.radical_house,"proposition":binding["proposition_type"] if g.question_intent=="EVENT" else None,
                "source":"INTEGRITY_CHECKED_HOUSE_HYPOTHESIS" if status=="NON_EVENT_SYMBOLIC_ONLY" else "RECOMPUTED_MODERN_TYPED_GRAPH"}
        base=1
        if mode=="OTHER_PERSON":
            if (not form or not form.accepted or not form.explicit or
                form.subject_name.casefold().strip()!=g.subject_label.casefold().strip()
                or g.subject_scope not in ("RELATED_PERSON","UNRELATED_PERSON")
                or (g.subject_relationship is not None and form.relationship!=g.subject_relationship)
                or rec.house_source!="DERIVED" or form.subject_base_house!=rec.base_house):
                return invalid
            base=form.subject_base_house
        elif mode!="SELF" or g.subject_scope!="SELF" or rec.house_source!="RADICAL":return invalid
        if not valid_house(base):return invalid
        c={"version":VERSION,"status":"BOUND_SINGLE_TARGET","intent":g.question_intent,
           "matter_code":g.matter_code,"event_kind":g.event_kind,"subject_house":base,
           "matter_house":house.radical_house,"proposition":None,"source":"RECOMPUTED_TYPED_GRAPH"}
        if g.question_intent in NON_EVENT:
            # Backward compatibility: old STATE recommendations could contain
            # a generic event proposition. Retain the house as a hypothesis,
            # not a certified event. No terminal outcome or timing is emitted.
            c.update(status="NON_EVENT_SYMBOLIC_ONLY",source="INTEGRITY_CHECKED_HOUSE_HYPOTHESIS")
            return c
        fresh=resolve_semantic_graph(g,HouseAssistantRequest(question=request.question,
            subject_mode=mode,subject_perspective=form,questioner_perspective=perspective))
        if not _house_matches(fresh,request,house) or fresh.proposition_type!=rec.proposition_type:return invalid
        if fresh.proposition_type not in GENERIC:return None
        if metadata.get("proposition_type") not in (None,fresh.proposition_type):return invalid
        c["proposition"]=fresh.proposition_type
        # A confirmed historical house binding is not a medical prognosis.
        # Prevent the old generic event evaluator from publishing YES/NO
        # for the typed medical event before the V78 report is attached.
        from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS
        if g.matter_code in SENSITIVE_MATTERS:
            c["status"]="MEDICAL_SYMBOLIC_ONLY"
            return c
        # The H1/target canonical evaluator is not a named owner's pair.
        # Keep the original questioner distinct; compute named-owner geometry
        # separately rather than transferring H1's event judgment to them.
        if base!=1:c["status"]="DERIVED_OWNER_SYMBOLIC_ONLY"
        return c
    except (ValueError,TypeError,KeyError,AttributeError,HouseAssistantError):
        return invalid

def symbolic_payload(request,metadata,event,chart,house,c):
    from .models import HoraryAnalysisPayloadV1,CompletedAnalysis,QuestionerPerspective,SubjectPerspective
    from .config import engine_identity
    from .serialization import serialize_structure,analysis_sha256
    from horary_engine.integration import chart_cusp_signs
    from horary_engine.rulership import domicile_ruler
    from horary_engine.significators import resolve_significators
    from .adapter import _c154_f57_doctrine_engine_context
    reason=c["status"]
    signs=chart_cusp_signs(chart)
    sig=serialize_structure(resolve_significators(signs,house))
    base=c.get("subject_house")
    if valid_house(base) and base!=1:
        sig["matter_owner"]={"planet":domicile_ruler(signs[base-1]),"radical_house":base,
             "cusp_sign":signs[base-1],"role":"MATTER_OWNER","basis":"V75 bound owner; not radical querent"}
    contexts={}
    if valid_house(base) and reason=="DERIVED_OWNER_SYMBOLIC_ONLY":
        # HORAR_OWNER_ROUTE_V76: execute native route judgment for the actual
        # owner/matter pair. Do not transfer a generic result to medical,
        # mortality, specialized legal or other uncertified propositions.
        if c.get("matter_code") in {"MONEY","BUSINESS_NET_PROFIT","CAREER","PROPERTY",
                "SHORT_TRAVEL_OR_MESSAGE","LONG_TRAVEL_OR_FOREIGN_LEARNING","FRIEND_OR_ALLY"}:
            from horary_engine.owner_route_v76 import evaluate_owner_route
            contexts["owner_event_geometry"]=serialize_structure(
                evaluate_owner_route(chart,base,house.radical_house))
        else:
            contexts["owner_event_geometry"]=_c154_f57_doctrine_engine_context(chart,
                doctrine="V75_OWNER",subject_house=base,event_house=house.radical_house,
                reason="OWNER_PAIR_TERMINAL_POLICY_UNCERTIFIED")
    from .shared_ruler_bridge_v77 import build_shared
    shared_v77=build_shared(chart,c,request.include_doctrine_comparison,sig)
    # Non-event alternatives are not event verdict comparisons. Report
    # explicit withholding; never label uncomputed house systems as calculated.
    comparisons=({"primary_system":"REGIOMONTANUS","systems":{},
                  "judgment_comparison":"NOT_APPLICABLE_TO_SYMBOLIC_ONLY",
                  "status":"NOT_EVALUATED","reason":reason}
                 if request.include_house_system_comparison else None)
    if base is not None:
        metadata["v75_owner_context"]={"subject_house":base,"matter_house":house.radical_house,
            "source":c["source"],"status":reason}
    raw_timing=d(d(d(metadata.get("house_assistant")).get("semantic_graph")).get("graph")).get("timing_intent")
    if c.get("source")=="OPERATOR_SELECTED_HOUSE_HYPOTHESIS":
        raw_timing=c.get("timing_intent") or "NONE"
    from .models import TimingIntent
    try:timing=TimingIntent(raw_timing or "NONE")
    except ValueError:timing=TimingIntent("NONE")
    # V75.2: metadata is JSON, while the strict snapshot expects enum/model
    # instances in Python mode. Reconstruct only these typed boundary fields.
    perspective=QuestionerPerspective(metadata.get("questioner_perspective",request.questioner_perspective))
    form=metadata.get("subject_perspective") or request.subject_perspective
    if form is not None:form=SubjectPerspective.model_validate(form)
    # HORAR_MODERN_V75_PROFILE_R3
    # V75 bypasses the standard adapter; preserve independent MODERN_10 facts.
    from .profile_evidence_v31 import build as build_profile_v31_r3
    from horary_engine.significators import resolve_significators as resolve_profile_roles_r3
    from horary_engine.integration import chart_cusp_signs as profile_cusps_r3
    try:
        profile_v31_r3=build_profile_v31_r3(event,chart,house,
            resolve_profile_roles_r3(profile_cusps_r3(chart),house),
            request.include_house_system_comparison)
    except Exception as exc:
        __import__('logging').getLogger(__name__).exception('V75 modern profile unavailable')
        profile_v31_r3={'status':'UNAVAILABLE','reason':type(exc).__name__}
    payload=HoraryAnalysisPayloadV1(engine=engine_identity(),question=request.question,
        chart_calculation="SUCCESS",doctrine_status="UNRESOLVED",
        semantic_metadata=metadata,event=event.to_dict(),chart=serialize_structure(chart),
        house_resolution=serialize_structure(house),significators=sig,
        subject_mode=metadata.get("subject_mode",request.subject_mode),
        questioner_perspective=perspective,
        subject_perspective=form,
        proposition_type=c.get("proposition"), timing_intent=timing, timing_requested=timing.value!="NONE",
        timing_answer={"status":"TIMING_NOT_REQUESTED" if timing.value=="NONE" else "TIMING_NOT_ELIGIBLE", "intent":timing.value,"reason":reason},
        perfection={},perfection_summary={"status":"NOT_EVALUABLE","verified_mechanisms":[],"reason":reason},
        doctrine_comparison={**({"status":"SYMBOLIC_ONLY_V75","v75_contexts":contexts,
            **({"shared_ruler_v77":shared_v77} if shared_v77 is not None else {})}), "profile_evidence_v31":profile_v31_r3},
        house_system_comparison=comparisons,
        capabilities={"significators":True,"perfection_analysis":False,"final_judgment":False,"outcome_timing":False},
        limitations=(reason,))
    return CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))

def recover_topic(graph,base):
    """Strict direct-topic fallback from already existing V44 catalogue.

    No comparison, death, complex legal/financial, medical prognosis or
    ambiguous owner inference. No raw text classifier. Only empty paths,
    no repair of a nonempty invalid graph. Existing topic data is advisory.
    """
    from .house_topic_catalog_v44 import TOPICS
    from .house_doctrine import target_catalog
    from .house_composer import compose_house_path
    # Old saved parsers occasionally use OTHER for a clear symbolic topic.
    # Preserve the original intent; recover only an advisory house, never an event.
    symbolic_other=(graph.question_intent=="OTHER" and graph.matter_code in TOPICS
                    and graph.event_kind in ("STATE","UNKNOWN"))
    if graph.knowledge_path!=[] or graph.ambiguity or (not symbolic_other and graph.question_intent not in {"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","EVENT"}):
        raise ValueError("KNOWLEDGE_PATH_EMPTY")
    if graph.subject_scope not in {"SELF","RELATED_PERSON","UNRELATED_PERSON"}:
        raise ValueError("KNOWLEDGE_PATH_SUBJECT_SCOPE")
    if graph.event_kind in {"TRANSFER","SEND"} or graph.matter_code in {"DEATH","NO_CERTIFIED_RULE","UNRESOLVED","INHERITANCE_TOPIC","JUDGE_OFFICE","LEGAL_OPPONENT","PARTNER_RESOURCES"}:
        raise ValueError("KNOWLEDGE_PATH_COMPLEX_MATTER")
    # Direct empty graph, or explicit unambiguous single HAS_MATTER edge.
    if graph.entities or graph.relations:
        subs=[e for e in graph.entities if e.kind=="PERSON" and e.role.upper()=="SUBJECT" and e.label.casefold().strip()==graph.subject_label.casefold().strip()]
        matters=[e for e in graph.entities if e.role.upper()=="MATTER"]
        if len(graph.entities)!=2 or len(subs)!=1 or len(matters)!=1 or len(graph.relations)!=1:
            raise ValueError("KNOWLEDGE_PATH_MULTIPLE_ROLES")
        e=graph.relations[0]
        if (e.source_id,e.target_id,e.relation.upper())!=(subs[0].entity_id,matters[0].entity_id,"HAS_MATTER"):
            raise ValueError("KNOWLEDGE_PATH_RELATION_MISMATCH")
    topic=TOPICS.get(graph.matter_code)
    if topic:
        h=topic.house;source=topic.source
    else:
        matches=[t for t in target_catalog() if t.code==graph.matter_code]
        if len(matches)!=1:raise ValueError("KNOWLEDGE_PATH_EMPTY")
        h=matches[0].radical_house;source="EXISTING_FROZEN_TARGET_CATALOG"
    return {"version":VERSION,"authority":"ADVISORY_NOT_CERTIFIED",
            "topics":[graph.matter_code],"resolution_mode":"V75_DIRECT_TYPED_TOPIC",
            "provider_path_empty":True,"sources":[{"source":source,"authority":"ADVISORY_NOT_CERTIFIED"}],
            "rule_ids":[VERSION+":"+graph.matter_code],"resolved_matter_code":graph.matter_code,
            "composition":compose_house_path(base,[h])}

# HORAR_MANUAL_INTENT_ROLE_BINDING_V1
_manual_intent_previous_contract=contract
def contract(request,metadata,house):
    previous=_manual_intent_previous_contract(request,metadata,house)
    if request.house_selection_source not in ("MANUAL","AI_RECOMMENDED_MODIFIED"):return previous
    if previous and previous.get("status") in ("COMPLEX_ROLE_GRAPH_SYMBOLIC","COMPLEX_BINDING_UNRESOLVED","MEDICAL_SYMBOLIC_ONLY","BOUND_SINGLE_TARGET"):
        return previous
    from .modern_primary_bridge import _manual_house_context,_sensitive_manual_matter_v1
    from horary_engine import manual_intent_role_binding_v1 as manual
    from horary_engine.modern_universal_role_graph_v1 import registry
    probe={"question":request.question,"house_resolution":{"radical_house":house.radical_house},
           "semantic_metadata":{**metadata,"semantic_contract_v75":previous or {}}}
    ctx=_manual_house_context(probe,request)
    if ctx is None or _sensitive_manual_matter_v1(probe,request):return previous
    # Preserve the server's deterministic semantic classification separately
    # from the operator's house override.  The engine receives only this
    # structured hint, never a server import or raw-text classifier.
    try:
        from .subject_entity_v2 import classify_subject_entity
        form=metadata.get("subject_perspective") or request.subject_perspective
        if hasattr(form,"model_dump"): form=form.model_dump(mode="json")
        entity=classify_subject_entity(request.question,
            questioner_role=ctx["questioner_perspective"],
            subject_mode="QUESTIONER" if ctx["subject_mode"]=="SELF" else "OTHER_PERSON",
            subject_name=form.get("subject_name") if isinstance(form,dict) else None,
            relationship=form.get("relationship") if isinstance(form,dict) else None)
        from .semantic_intent_hint_v2 import build_hint
        metadata={**metadata,"semantic_intent_hint":build_hint(request.question,ctx,entity)}
    except (ValueError,TypeError,AttributeError):
        metadata={k:v for k,v in metadata.items() if k!="semantic_intent_hint"}
    policy=registry()
    result=manual.resolve(request.question,metadata,ctx,policy)
    if result is not None:return result
    # The native binder may refuse protected topics as well as comparison.
    # Preserve the protected route and never mislabel a rejected matter.
    current_hint,_origin=manual._hint(request.question,metadata,ctx)
    intent=current_hint.get("question_intent")
    if intent not in manual.INTENTS and intent!="COMPARISON":
        intent=d(metadata.get("semantic_intent_hint")).get("question_intent")
    if intent!="COMPARISON":return previous
    # A comparison can only use the confirmed multi-role contract.
    return {"version":VERSION,"status":"COMPLEX_BINDING_UNRESOLVED",
            "source":"MANUAL_COMPARISON_REQUIRES_INDEPENDENT_ROLES",
            "intent":"COMPARISON","proposition":None,"subject_house":None,
            "matter_house":house.radical_house,
            "reason":"CONFIRM_DISTINCT_OPTIONS_AND_COMPARISON_AXIS"}
