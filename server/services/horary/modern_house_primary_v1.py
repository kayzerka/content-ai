
"""MODERN_10 primary pre-chart house policy.

House meanings here are explicit application policy, not newly certified
Lavoie rules. Planetary rulership comes exclusively from the native profile.
No event prediction, no second provider call, no automatic author fallback.
"""
from types import MappingProxyType
import re
from horary_engine.doctrine_profiles import MODERN_10,get_doctrine_profile
from horary_engine.houses import resolve_radical_house,resolve_turned_house
from horary_engine.subject_perspective import certified_subject_house

VERSION="MODERN_HOUSE_APPLICATION_POLICY_V1"
TOPICS=MappingProxyType({
    "PREGNANCY":(5,"EVENT_OCCURRENCE","childbearing"),
    "MONEY":(2,"PROFIT_OR_GAIN","income"),
    "CAREER":(10,"SUCCESS_OF_ACTION","career"),
    "RELATIONSHIP":(7,"RELATIONSHIP_UNION","relationship"),
    "CHILD":(5,"EVENT_OCCURRENCE","child"),
    "PROPERTY":(4,"ACQUISITION","property"),
    "SHORT_TRAVEL_OR_MESSAGE":(3,"EVENT_OCCURRENCE","communication"),
    "LONG_TRAVEL_OR_FOREIGN_LEARNING":(9,"EVENT_OCCURRENCE","higher education or long journey"),
    "FRIEND_OR_ALLY":(11,"RELATIONSHIP_UNION","friend or ally"),
    "SERVICE_EMPLOYEE":(6,"EVENT_OCCURRENCE","service employee"),
    "OWNED_MOVABLE":(2,"EVENT_OCCURRENCE","owned movable"),
    "SIBLING":(3,"EVENT_OCCURRENCE","sibling"),
    "HOME_LAND":(4,"EVENT_OCCURRENCE","home or land"),
    "RECREATION":(5,"EVENT_OCCURRENCE","recreation"),
    "SMALL_ANIMAL":(6,"EVENT_OCCURRENCE","small animal"),
    "RELIGION":(9,"EVENT_OCCURRENCE","religion"),
    "FRIEND_SUPPORT":(11,"EVENT_OCCURRENCE","friend support"),
    "LARGE_ANIMAL":(12,"EVENT_OCCURRENCE","large animal"),
})
NON_EVENT={"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER"}
RELATION_EDGES={"CHILD":{"HAS_CHILD"},"SPOUSE":{"HAS_PARTNER","HAS_SPOUSE"},
                "EMPLOYEE":{"HAS_EMPLOYEE"},"FRIEND":{"HAS_FRIEND"}}
RELATION_TOPICS={"CHILD":{"CHILD"},"SPOUSE":{"PARTNER","SPOUSE"},
                 "EMPLOYEE":{"EMPLOYEE","SERVICE_EMPLOYEE","SERVICE"},"FRIEND":{"FRIEND","FRIEND_SUPPORT"}}

def verified_owner_path(graph,role):
    """Check an entire typed two-edge ownership chain, not entity count alone."""
    entities=graph.entities
    relations=graph.relations
    path=getattr(graph,"knowledge_path",[])
    if len(entities)!=3 or len(relations)!=2 or len(path)!=2:return False
    ids={e.entity_id:e for e in entities}
    def edge(e):return (e.source_id,e.target_id,e.relation.upper())
    for r in relations:
        s,o,kind=edge(r)
        if kind not in RELATION_EDGES.get(role,set()):continue
        if ids[s].kind!="PERSON" or ids[o].kind!="PERSON":continue
        if ids[s].role.upper() not in {"SUBJECT","QUERENT"}:continue
        if ids[o].role.upper() not in {"RELATED_OWNER","SUBJECT",role}:continue
        for m in relations:
            a,b,k=edge(m)
            if (a,k)!=(o,"HAS_MATTER") or b in (s,o) or ids[b].role.upper()!="MATTER":continue
            def step(v):
                if hasattr(v,"model_dump"):v=v.model_dump(mode="json")
                return v.get("topic"),v.get("owner_id"),v.get("target_id")
            t1,x1,y1=step(path[0]);t2,x2,y2=step(path[1])
            if t1 in RELATION_TOPICS.get(role,set()) and (x1,y1)==(s,o) and (t2,x2,y2)==("OWN_RESOURCES",o,b):return True
    return False

def modern_binding(graph,request):
    """Resolve from typed semantics, never from an alternative's house number."""
    from .semantic_graph_v3 import _explicit_relation_in_question,_ownership_v2_single_phrase
    profile=get_doctrine_profile(MODERN_10)
    if len(profile.planets)!=10 or tuple(profile.ruler_of(x) for x in ("Scorpio","Aquarius","Pisces"))!=("Pluto","Uranus","Neptune"):
        raise ValueError("MODERN_PROFILE_MISMATCH")
    if graph is None or graph.ambiguity or graph.subject_scope=="UNRESOLVED" or graph.matter_code=="UNRESOLVED":return None
    if request.subject_mode not in {"SELF","OTHER_PERSON"} or request.questioner_perspective not in {"CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT","THIRD_PERSON_SUBJECT"}:return None
    if graph.question_intent not in NON_EVENT|{"EVENT"} or graph.question_intent=="COMPARISON":return None
    if graph.event_kind in {"TRANSFER","SEND"} and graph.matter_code=="MONEY":return None
    if graph.matter_code=="CAREER" and graph.event_kind=="UNKNOWN":return None
    topic=graph.matter_code
    # University admission is a bounded higher-education topic, not a
    # prediction or a generic exam outcome. The typed graph may use NO_CERTIFIED_RULE.
    if topic=="NO_CERTIFIED_RULE" and graph.subject_scope=="SELF" and graph.question_intent=="EVENT" and graph.event_kind in {"BEGIN","ACQUIRE","OCCUR","RECEIVE"}:
        q=" ".join(request.question.casefold().split()).rstrip("?! .")
        if re.fullmatch(r"(?:чи\s+)?(?:я\s+)?(?:вступлю|поступлю|буду\s+зарахован\w*)\s+(?:я\s+)?(?:до|в|у)\s+університет\w*",q):
            topic="LONG_TRAVEL_OR_FOREIGN_LEARNING"
    if topic not in TOPICS:return None
    h,prop,matter=TOPICS[topic]
    if topic=="PROPERTY" and graph.event_kind!="ACQUIRE":prop="EVENT_OCCURRENCE"
    if graph.question_intent in NON_EVENT:prop="EVENT_OCCURRENCE"
    phrase=_ownership_v2_single_phrase(request.question)
    base=None;subject=graph.subject_label;role=graph.subject_relationship
    form=request.subject_perspective
    if graph.subject_scope=="SELF":
        if request.subject_mode!="SELF" or (form is not None and form.accepted and form.subject_base_house not in {None,1}):return None
        if topic=="MONEY" and phrase and phrase[0]=="OWNED_INCOME":
            if form is not None or graph.question_intent!="EVENT":return None
            role=phrase[1]
            if getattr(graph,"knowledge_path",[]) and not verified_owner_path(graph,role):return None
            base=certified_subject_house(role);subject=phrase[2]
            if base is None:return None
        elif topic=="SERVICE_EMPLOYEE":
            if not phrase or phrase[0]!="DIRECT_SERVICE":return None
            if form is not None or graph.question_intent!="EVENT" or getattr(graph,"knowledge_path",[]):return None
            subject=phrase[2]
        elif topic=="CHILD":
            if not _explicit_relation_in_question(request.question,"CHILD"):return None
        elif getattr(graph,"knowledge_path",[]) and topic not in {"FRIEND_OR_ALLY","RELATIONSHIP"}:
            return None
    elif graph.subject_scope in {"RELATED_PERSON","UNRELATED_PERSON"}:
        if form is not None and form.accepted and form.explicit and form.subject_base_house:
            if role and form.relationship not in {role,"OTHER"}:return None
            if form.subject_name and " ".join(form.subject_name.casefold().split())!=" ".join(graph.subject_label.casefold().split()):return None
            base=form.subject_base_house
        elif graph.subject_scope=="RELATED_PERSON" and _explicit_relation_in_question(request.question,role or ""):
            base=certified_subject_house(role)
        if base is None or topic in {"RELATIONSHIP","CHILD","SERVICE_EMPLOYEE","FRIEND_OR_ALLY"}:return None
    else:return None
    if getattr(request,"known_proposition_type",None) not in {None,prop}:return None
    if base is not None:
        resolved=resolve_turned_house(base,h).radical_house
        return dict(house_source="DERIVED",radical_house=None,base_house=base,turned_house=h,resulting_radical_house=resolved,
                    subject_role=subject,matter_role=matter,proposition_type=prop,topic=topic)
    resolved=resolve_radical_house(h).radical_house
    return dict(house_source="RADICAL",radical_house=h,base_house=None,turned_house=None,resulting_radical_house=resolved,
                subject_role=subject,matter_role=matter,proposition_type=prop,topic=topic)

def apply_primary(rec,request):
    from .house_assistant import validate_recommendation,recommendation_hash
    from .semantic_graph_v3 import SemanticQuestionGraph
    import json
    graph=None
    env=rec.semantic_graph or {}
    if env.get("source_question")==request.question and isinstance(env.get("graph"),dict):
        graph=SemanticQuestionGraph.model_validate_json(json.dumps(env["graph"],ensure_ascii=False))
    binding=modern_binding(graph,request)
    profile=get_doctrine_profile(MODERN_10)
    modern={"doctrine":MODERN_10,"rule_identifier":VERSION,"authority":"APPLICATION_HOUSE_POLICY_NOT_AUTHOR_CERTIFICATION",
            "profile_version":profile.version,"planets":list(profile.planets),"domicile_rulers":dict(profile.domicile_rulers),
            "significator_basis":"CUSP_RULERS_FROM_MODERN_10_AFTER_CHART","judgment_status":"JUDGMENT_NOT_CERTIFIED",
            "timing_status":"TIMING_NOT_CERTIFIED","apply_allowed":False,"status":"HOUSE_DOCTRINE_UNRESOLVED",
            "base_house":None,"turned_house":None,"radical_house":None}
    updates={"primary_doctrine":MODERN_10,"selected_frontend_doctrine":MODERN_10,"manual_override":False}
    # Complex or source-limited routes remain explicit alternatives, not an
    # automatically substituted primary. Their existing data is retained in
    # a diagnostic snapshot but cannot auto-apply to a modern chart.
    if rec.role_bindings or rec.evidence_role_bindings or rec.supporting_role_bindings or rec.structure_type!="SINGLE_TARGET":binding=None
    if binding:
        vals={k:v for k,v in binding.items() if k!="topic"}
        modern.update(status="READY",apply_allowed=True,house_source=binding["house_source"],
                      radical_house=binding["resulting_radical_house"],base_house=binding["base_house"],turned_house=binding["turned_house"],
                      subject=binding["subject_role"],matter=binding["matter_role"],topic=binding["topic"],
                      explanation="Дім визначено незалежною тематичною політикою MODERN_10. Управитель визначається після побудови карти.")
        updates.update(vals,semantic_status="HOUSE_RECOMMENDATION_READY",confidence_class="DETERMINISTIC",
                       reason_codes=[VERSION,binding["topic"]],doctrine_refs=[VERSION],
                       explanation=modern["explanation"],judgment_status="JUDGMENT_NOT_CERTIFIED",timing_status="TIMING_NOT_CERTIFIED")
    else:
        status="SEMANTICALLY_UNCLEAR" if graph is not None and (graph.ambiguity or graph.matter_code=="UNRESOLVED" or graph.subject_scope=="UNRESOLVED") else "HOUSE_DOCTRINE_UNRESOLVED"
        modern.update(status=status,explanation="Для цього контексту автоматичний вибір дому MODERN_10 не підтверджено. Потрібен ручний вибір.")
        updates.update(house_source="AMBIGUOUS" if status=="SEMANTICALLY_UNCLEAR" else "UNSUPPORTED",
                       radical_house=None,base_house=None,turned_house=None,resulting_radical_house=None,
                       semantic_status=status,confidence_class="AMBIGUOUS" if status=="SEMANTICALLY_UNCLEAR" else "UNSUPPORTED",
                       reason_codes=[VERSION,status],doctrine_refs=[VERSION],explanation=modern["explanation"],
                       role_bindings=[],evidence_role_bindings=[],supporting_role_bindings=[],structure_type="SINGLE_TARGET",
                       judgment_status="JUDGMENT_NOT_CERTIFIED",timing_status="TIMING_NOT_CERTIFIED")
    lilly=rec.lilly_house_recommendation or {}
    frawley=rec.frawley_house_recommendation or {}
    updates["modern_house_recommendation"]=modern
    comparison=dict(rec.doctrine_comparison or {})
    comparison.update(primary=MODERN_10,modern_lilly_agreement=(modern["radical_house"]==lilly.get("radical_house") and modern["base_house"]==lilly.get("base_house") and modern["turned_house"]==lilly.get("turned_house")) if modern["apply_allowed"] and lilly.get("apply_allowed") else None,
                      modern_frawley_agreement=(modern["radical_house"]==frawley.get("radical_house") and modern["base_house"]==frawley.get("base_house") and modern["turned_house"]==frawley.get("turned_house")) if modern["apply_allowed"] and frawley.get("apply_allowed") else None)
    updates["doctrine_comparison"]=comparison
    updates["recommendation_hash"]=None
    return validate_recommendation(rec.model_copy(update=updates))



# MODERN_TYPED_HOUSE_PATH_V1
# Preserve prior directly admitted routes and add deterministic composition
# of the existing semantic categories. The new trace is part of the signed
# recommendation, checked again at the calculation boundary.
PATH_REVISION="MODERN_TYPED_HOUSE_PATH_V1"
_prior_modern_binding=modern_binding
_prior_apply_primary=apply_primary

def _path_root(g,q):
    if g is None or g.ambiguity or g.question_intent not in NON_EVENT|{"EVENT"}:return None
    if g.question_intent in {"COMPARISON","OTHER"} or getattr(g,"complex_logic",None) or getattr(g,"complex_clauses",None) or getattr(g,"complex_axis",None):return None
    if getattr(g,"advisory_house_path",None) is not None or getattr(g,"advisory_matter_house",None) is not None:return None
    if q.questioner_perspective not in {"CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"}:return None
    f=q.subject_perspective
    if g.subject_scope=="SELF" and q.subject_mode=="SELF":
        if f is not None and (not f.accepted or not f.explicit or f.subject_base_house not in (None,1) or f.relationship is not None or f.questioner_perspective!=q.questioner_perspective):return None
        return 1
    if q.subject_mode=="OTHER_PERSON" and g.subject_scope in {"RELATED_PERSON","UNRELATED_PERSON"}:
        from .derived_owner_v65 import validate_graph_owner
        if not (f and f.accepted and f.explicit and f.subject_name and f.questioner_perspective==q.questioner_perspective and type(f.subject_base_house) is int and 1<=f.subject_base_house<=12):return None
        if validate_graph_owner(g,q):return None
        if " ".join(f.subject_name.casefold().split())!=" ".join(g.subject_label.casefold().split()):return None
        if g.subject_relationship is not None and g.subject_relationship!=f.relationship:return None
        return f.subject_base_house
    return None

def _business_path(g,base):
    """Reuse the V65 application convention: second from owner's tenth.
    Legacy BUSINESS_NET_PROFIT with empty typed path is a direct semantic
    category, not a numerically guessed house. New explicit path may name
    the enterprise as a nonperson intermediate without changing querent.
    """
    from .house_composer import compose_house_path
    if g.event_kind in {"TRANSFER","SEND","SELL"} or (g.question_intent=="EVENT" and g.event_kind not in {"OCCUR","RECEIVE","BEGIN"}):return None
    path=g.knowledge_path or []
    leaves=[x for x in g.entities if x.role.upper() in {"MATTER","OPTION","SOURCE_MATTER","AFFECTED_MATTER"}]
    if len(leaves)>1:return None
    if not path:
        # Legacy explicit profit category may omit graph nodes. If it does
        # supply ownership nodes, reject another owner or multiple targets.
        if any(x.kind=="PERSON" and x.role.upper() not in {"SUBJECT","QUERENT"} for x in g.entities):return None
        if any(x.role.upper() in {"OPTION","SOURCE_MATTER","AFFECTED_MATTER"} for x in g.entities):return None
        subjects=[x for x in g.entities if x.role.upper()=="SUBJECT"]
        if len(subjects)>1 or (subjects and (subjects[0].kind!="PERSON" or subjects[0].label.casefold().strip()!=g.subject_label.casefold().strip())):return None
    else:
        if len(path)!=2 or [x.topic for x in path]!=["CAREER_OFFICE","OWN_RESOURCES"]:return None
        es={x.entity_id:x for x in g.entities};x,y=path
        if len(es)!=3 or x.target_id!=y.owner_id or len({x.owner_id,x.target_id,y.target_id})!=3:return None
        r=es.get(x.owner_id);enterprise=es.get(x.target_id);profit=es.get(y.target_id)
        if not (r and enterprise and profit and r.kind=="PERSON" and r.role.upper()=="SUBJECT" and r.label.casefold().strip()==g.subject_label.casefold().strip() and enterprise.kind in {"ORGANIZATION","OTHER","EVENT"} and enterprise.role.upper()=="RELATED_OWNER" and profit.role.upper()=="MATTER" and profit.kind!="PERSON"):return None
        edges={(z.source_id,z.target_id,z.relation.upper()) for z in g.relations}
        if len(g.relations)!=2 or edges!={(x.owner_id,x.target_id,"HAS_ENTERPRISE"),(y.owner_id,y.target_id,"HAS_MATTER")}:return None
    trace=compose_house_path(base,[10,2])
    return {"composition":trace,"topics":["CAREER_OFFICE","OWN_RESOURCES"],"subject_house":base,"rule":"EXISTING_V65_ENTERPRISE_NET_PROFIT","matter":"Чистий прибуток підприємницької діяльності","relative":11}

# Use the existing topic registry for arbitrary verified single-target
# non-event chains. This is a house hypothesis, not a new event doctrine.
# Sensitive or specialized matters keep their existing separate gates.
_PATH_SAFE_TOPICS={"SELF_BODY","OWN_RESOURCES","ELEMENTARY_INSTRUCTION","COMMUNICATION","LOCAL_JOURNEY","SIBLING","HOME_LAND","CHILD","CREATIVE_ACTIVITY","SERVICE","PARTNER","HIGHER_EDUCATION","FOREIGN_STUDY","LONG_JOURNEY","RELIGION","CAREER_OFFICE","FRIEND","SUPPORT"}
def _registry_path(g,base):
    from .expert_knowledge_v1 import resolve_topic_path,INDEX
    if g.question_intent not in {"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM"} or not g.knowledge_path:return None
    if g.event_kind in {"TRANSFER","SEND","SELL"}:return None
    if any(x.topic not in _PATH_SAFE_TOPICS for x in g.knowledge_path):return None
    last=INDEX[g.knowledge_path[-1].topic]
    # Do not silently substitute one recognized semantic domain for another.
    if g.matter_code not in {last.existing_catalogue_code,"NO_CERTIFIED_RULE",last.code}:return None
    try:resolved=resolve_topic_path(g,base)
    except (ValueError,TypeError,KeyError):return None
    trace=resolved["composition"]
    if trace["steps"]!=[INDEX[x.topic].relative_house for x in g.knowledge_path]:return None
    owner=trace["trace"][-1]["base_house"]
    return {"composition":trace,"topics":resolved["topics"],"subject_house":owner,"rule":"EXISTING_REGISTRY_VERIFIED_SINGLE_TARGET","matter":g.matter_description,"relative":trace["steps"][-1]}

def _extended_path(g,q):
    base=_path_root(g,q)
    if base is None:return None
    if g.matter_code=="BUSINESS_NET_PROFIT":return _business_path(g,base)
    return _registry_path(g,base)

def _path_binding(g,q,path):
    owner=path["subject_house"];relative=path["relative"];target=path["composition"]["resulting_radical_house"]
    if resolve_turned_house(owner,relative).radical_house!=target:raise ValueError("COMPOSED_HOUSE_MISMATCH")
    prop="PROFIT_OR_GAIN" if g.matter_code=="BUSINESS_NET_PROFIT" and g.question_intent=="EVENT" else "EVENT_OCCURRENCE"
    if q.known_proposition_type not in (None,prop):return None
    subject=g.subject_label
    if path["rule"]!="EXISTING_V65_ENTERPRISE_NET_PROFIT" and len(g.knowledge_path)>1:
        subject=next(x.label for x in g.entities if x.entity_id==g.knowledge_path[-1].owner_id)
    if owner==1 and q.subject_mode=="SELF":
        return dict(house_source="RADICAL",radical_house=target,base_house=None,turned_house=None,resulting_radical_house=target,subject_role=subject,matter_role=path["matter"],proposition_type=prop,topic=g.matter_code)
    return dict(house_source="DERIVED",radical_house=None,base_house=owner,turned_house=relative,resulting_radical_house=target,subject_role=subject,matter_role=path["matter"],proposition_type=prop,topic=g.matter_code)


# MODERN_DIRECT_TYPED_EDGE_V2
def _verified_direct_edge_binding(g,q):
    """The same direct matter can arrive with or without a typed graph edge.

    Validate all nodes/relations and registry meaning before projecting to
    the existing direct binding rule. Do not edit the signed source graph.
    No new doctrine, no acceptance of arbitrary AI house numbers or transfers.
    """
    base=_path_root(g,q)
    if base is None or g.question_intent not in NON_EVENT|{"EVENT"}:return None
    if g.matter_code not in TOPICS or g.matter_code=="BUSINESS_NET_PROFIT":return None
    if len(g.entities)!=2 or len(g.relations)!=1 or len(g.knowledge_path)!=1:return None
    step=g.knowledge_path[0]
    from .expert_knowledge_v1 import INDEX
    rule=INDEX.get(step.topic)
    if rule is None or rule.relative_house!=TOPICS[g.matter_code][0]:return None
    # Match topic identity, not merely a coincidental equal house number.
    # These are the existing registry names for established direct categories.
    aliases={"MONEY":{"OWN_RESOURCES"},"CAREER":{"CAREER_OFFICE"},
             "RELATIONSHIP":{"PARTNER"},"CHILD":{"CHILD"},"PROPERTY":{"HOME_LAND"},
             "SHORT_TRAVEL_OR_MESSAGE":{"COMMUNICATION","LOCAL_JOURNEY","ELEMENTARY_INSTRUCTION"},
             "LONG_TRAVEL_OR_FOREIGN_LEARNING":{"LONG_JOURNEY","FOREIGN_STUDY","HIGHER_EDUCATION"},
             "FRIEND_OR_ALLY":{"FRIEND"},"SIBLING":{"SIBLING"},"HOME_LAND":{"HOME_LAND"},
             "RECREATION":{"CREATIVE_ACTIVITY"},"RELIGION":{"RELIGION"},
             "FRIEND_SUPPORT":{"SUPPORT"}}
    # Specialized relationship, service, animal, movable and other topics
    # may use a registry rule only when its explicit catalogue identity agrees.
    if rule.existing_catalogue_code!=g.matter_code and step.topic not in aliases.get(g.matter_code,set()):return None
    es={x.entity_id:x for x in g.entities}
    subject=es.get(step.owner_id);matter=es.get(step.target_id)
    if not subject or not matter or subject.entity_id==matter.entity_id:return None
    if subject.kind!="PERSON" or subject.role.upper()!="SUBJECT" or subject.label.casefold().strip()!=g.subject_label.casefold().strip():return None
    if matter.role.upper()!="MATTER":return None
    link=g.relations[0]
    if (link.source_id,link.target_id,link.relation.upper())!=(subject.entity_id,matter.entity_id,"HAS_MATTER"):return None
    # Only remove the redundant direct edge for the OLD policy evaluation.
    # Its event, subject, form, proposition, source-language ownership and
    # topic-specific restrictions still run unchanged.
    b=_prior_modern_binding(g.model_copy(update={"knowledge_path":[]}),q)
    if b is None:return None
    expected=resolve_turned_house(base,rule.relative_house).radical_house
    if b["resulting_radical_house"]!=expected:return None
    if base==1 and q.subject_mode=="SELF":
        if b["house_source"]!="RADICAL":return None
    elif (b["house_source"],b["base_house"],b["turned_house"])!=("DERIVED",base,rule.relative_house):return None
    return b

def modern_binding(graph,request):
    if graph is None:return None
    # The explicit existing BUSINESS_NET_PROFIT category must never fall
    # through to personal money H2 or direct profession H10.
    if graph.matter_code=="BUSINESS_NET_PROFIT":
        path=_extended_path(graph,request)
        return _path_binding(graph,request,path) if path else None
    prior=_prior_modern_binding(graph,request)
    if prior is not None:return prior
    direct=_verified_direct_edge_binding(graph,request)
    if direct is not None:return direct
    path=_extended_path(graph,request)
    return _path_binding(graph,request,path) if path else None

def path_audit(graph,request,binding):
    """Only attach a trace for a newly admitted extended path."""
    if graph is None or binding is None:return None
    if graph.matter_code!="BUSINESS_NET_PROFIT" and _prior_modern_binding(graph,request) is not None:return None
    direct=_verified_direct_edge_binding(graph,request)
    if direct is not None and direct==binding:
        from .house_composer import compose_house_path
        base=_path_root(graph,request)
        topic=graph.knowledge_path[0].topic
        relative=TOPICS[graph.matter_code][0]
        return {"revision":PATH_REVISION,"authority":"APPLICATION_HOUSE_POLICY_NOT_AUTHOR_CERTIFICATION",
                "rule":"VERIFIED_DIRECT_TYPED_EDGE","topics":[topic],"composition":compose_house_path(base,[relative]),
                "subject_house":base,"matter_house":binding["resulting_radical_house"],"intent":graph.question_intent}
    path=_extended_path(graph,request)
    if not path or _path_binding(graph,request,path)!=binding:return None
    return {"revision":PATH_REVISION,"authority":"APPLICATION_HOUSE_POLICY_NOT_AUTHOR_CERTIFICATION","rule":path["rule"],
            "topics":path["topics"],"composition":path["composition"],"subject_house":path["subject_house"],
            "matter_house":binding["resulting_radical_house"],"intent":graph.question_intent}

def apply_primary(rec,request):
    import json
    from .house_assistant import validate_recommendation
    from .semantic_graph_v3 import SemanticQuestionGraph
    result=_prior_apply_primary(rec,request)
    modern=dict(result.modern_house_recommendation or {})
    modern["policy_revision"]=PATH_REVISION
    env=result.semantic_graph or {}
    if modern.get("apply_allowed") and env.get("source_question")==request.question and isinstance(env.get("graph"),dict):
        g=SemanticQuestionGraph.model_validate_json(json.dumps(env["graph"],ensure_ascii=False))
        binding=modern_binding(g,request);audit=path_audit(g,request,binding)
        if audit:
            modern["typed_house_path"]=audit
            if audit["rule"]=="EXISTING_V65_ENTERPRISE_NET_PROFIT":
                modern["explanation"]="Чистий прибуток підприємства — другий від десятого дому його власника; дім кверента не змінюється."
            else:
                modern["explanation"]="Дім визначено композицією підтверджених семантичних ролей. Вибір дому не є судженням про подію."
            result=result.model_copy(update={"explanation":modern["explanation"]})
    return validate_recommendation(result.model_copy(update={"modern_house_recommendation":modern,"recommendation_hash":None}))


# MODERN_RELATIONSHIP_CLIENT_V1
from . import modern_relationship_client_v1 as relationship_client
_previous_relationship_binding=modern_binding
def modern_binding(graph,request):
    if graph is not None:
        from .employment_income_coverage_v1 import VERSION as coverage_version
        from .complex_role_graph_v78 import is_complex
        if coverage_version+":EMPLOYMENT_AND_INCOME" in graph.qualifiers and is_complex(graph):return None
        if any(s.topic=="RELOCATION_DESTINATION" for s in graph.knowledge_path or []):return None
    b=_previous_relationship_binding(graph,request)
    if graph is not None and not relationship_client.check_binding(graph.model_dump(mode="json"),b):return None
    return b

# HORAR_H5_TOPIC_ADMISSION_V1
# A house recommendation identifies a topic only, not a medical outcome.
from types import MappingProxyType as _H5Mapping
from .manual_semantic_context_v1 import restricted_codes as _h5_restricted
_h5_previous_binding = modern_binding
TOPICS = _H5Mapping({**TOPICS,
    "PREGNANCY_STATUS": (5,"EVENT_OCCURRENCE","тема материнства")})
def modern_binding(graph,request,*args,**kwargs):
    if graph is not None and graph.matter_code=="PREGNANCY_STATUS":
        # Narrow first-person direct topic, with no inferred partner role.
        # Leave complex, medical-treatment and ambiguous graphs unresolved.
        form=request.subject_perspective
        if (graph.subject_scope!="SELF" or request.subject_mode!="SELF"
            or request.questioner_perspective not in {"CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"}
            or graph.question_intent!="EVENT" or graph.event_kind!="OCCUR"
            or graph.ambiguity or graph.subject_relationship is not None
            or graph.entities or graph.relations or getattr(graph,"knowledge_path",[])
            or set(_h5_restricted(request.question))!={"PREGNANCY_STATUS"}
            or (form is not None and (not form.accepted or not form.explicit
                or form.subject_base_house!=1 or form.relationship is not None
                or form.questioner_perspective!=request.questioner_perspective))):
            return None
    return _h5_previous_binding(graph,request,*args,**kwargs)

# HORAR_COMPLEX_TRANSPORT_INTEGRITY_V1
_complex_transport_previous_apply=apply_primary
def apply_primary(rec,request):
    from . import complex_role_graph_v78 as cg
    from .semantic_graph_v3 import SemanticQuestionGraph
    from .house_assistant import validate_recommendation
    import json
    candidates=[x for x in rec.alternatives if x.get("proposal_origin")==cg.MARKER]
    result=_complex_transport_previous_apply(rec,request)
    if not candidates:return result
    env=rec.semantic_graph or {}
    if len(candidates)!=1 or env.get("source_question")!=request.question:return result
    try:
        g=SemanticQuestionGraph.model_validate_json(json.dumps(env["graph"],ensure_ascii=False))
        plan=cg.plan(g,request)
    except (ValueError,TypeError,KeyError,AttributeError):return result
    if candidates[0].get("complex_role_graph")!=plan or result.semantic_graph!=rec.semantic_graph:return result
    if result.house_source not in ("UNSUPPORTED","AMBIGUOUS"):raise ValueError("Complex graph cannot auto-apply a single house")
    codes=list(dict.fromkeys([*result.reason_codes,cg.MARKER,"OPEN_HOUSE_ADVISORY_V1"]))
    other=[x for x in result.alternatives if x.get("proposal_origin")!=cg.MARKER]
    return validate_recommendation(result.model_copy(update={"reason_codes":codes,
        "alternatives":[*other,candidates[0]],"recommendation_hash":None}))
