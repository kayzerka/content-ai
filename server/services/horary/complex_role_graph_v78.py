"""V78 R3: compose independently bound branches and scoped testimony on one chart."""
from datetime import timezone
import json
from .house_composer import compose_house_path
from .expert_knowledge_v1 import INDEX
from .semantic_contract_v75 import d,enum
from .complex_synthesis_v78 import (EVENT_LOGIC,AXES,aggregate_event,canonical_contacts,
    author_contacts,compare_options,influence,timing)
R3="HORAR_COMPLEX_SYNTHESIS_V78_R3"
VERSION="HORAR_COMPLEX_ROLE_GRAPH_V78_R2"
MARKER="V78_COMPLEX_ROLE_GRAPH"
NON_EVENT={"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON"}
LEAF={"MATTER","OPTION","SOURCE_MATTER","AFFECTED_MATTER"}
EVENT_TOPICS={"CAREER_OFFICE":("CAREER","SUCCESS_OF_ACTION"),
    "HOME_LAND":("PROPERTY","ACQUISITION"),
    "COMMUNICATION":("SHORT_TRAVEL_OR_MESSAGE","EVENT_OCCURRENCE"),
    "LOCAL_JOURNEY":("SHORT_TRAVEL_OR_MESSAGE","EVENT_OCCURRENCE"),
    "LONG_JOURNEY":("LONG_TRAVEL_OR_FOREIGN_LEARNING","EVENT_OCCURRENCE"),
    "FOREIGN_STUDY":("LONG_TRAVEL_OR_FOREIGN_LEARNING","EVENT_OCCURRENCE"),
    "HIGHER_EDUCATION":("LONG_TRAVEL_OR_FOREIGN_LEARNING","EVENT_OCCURRENCE"),
    "OWN_RESOURCES":("MONEY","PROFIT_OR_GAIN")}
SENSITIVE={"DEATH","HEALTH_STATE","ILLNESS_TOPIC","ILLNESS_END","MEDICAL_TREATMENT",
    "MEDICAL_PRACTITIONER","SURGERY_TOPIC","HOSPITALIZATION","PREGNANCY","PREGNANCY_STATUS","CHILDBIRTH"}

def is_complex(g):
    return g.question_intent=="COMPARISON" or sum(e.role.upper() in LEAF for e in g.entities)>1

def root_house(g,q):
    if q.questioner_perspective not in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"):
        raise ValueError("COMPLEX_PERSPECTIVE_REQUIRED")
    f=q.subject_perspective
    if q.subject_mode=="SELF" and g.subject_scope=="SELF":
        if f is not None and (not f.accepted or not f.explicit or f.subject_base_house!=1 or
                f.relationship is not None or f.questioner_perspective!=q.questioner_perspective):
            raise ValueError("COMPLEX_SELF_FORM_CONFLICT")
        return 1
    if (q.subject_mode=="OTHER_PERSON" and g.subject_scope in ("RELATED_PERSON","UNRELATED_PERSON")
            and f and f.accepted and f.explicit and f.subject_name
            and f.questioner_perspective==q.questioner_perspective
            and f.subject_name.casefold().strip()==g.subject_label.casefold().strip()
            and f.relationship==g.subject_relationship and f.subject_base_house):
        return f.subject_base_house
    raise ValueError("COMPLEX_OWNER_IDENTITY_REQUIRED")

# Reuse the native explicit relationship policy for intermediate owners
# beyond the four registry-provided relationship edges. A topic/relationship
# must independently agree on the same relative house; no numeric AI input.
OWNER_RELATIONS={
    "SERVICE":{"HAS_EMPLOYEE":"EMPLOYEE"},
    "CAREER_OFFICE":{"HAS_EMPLOYER":"EMPLOYER","HAS_MOTHER":"MOTHER"},
    "HOME_LAND":{"HAS_FATHER":"FATHER"},
    "PARTNER":{"HAS_SPOUSE":"SPOUSE","HAS_BUSINESS_PARTNER":"BUSINESS_PARTNER"},
    "SIBLING":{"HAS_BROTHER":"BROTHER","HAS_SISTER":"SISTER"}}

def owner_relation(g,x,y,rule):
    from horary_engine.subject_perspective import certified_subject_house
    if rule.intermediate_relation and any(r.source_id==x and r.target_id==y
            and r.relation.upper()==rule.intermediate_relation for r in g.relations):
        return rule.intermediate_relation
    for relation,relationship in OWNER_RELATIONS.get(rule.code,{}).items():
        if certified_subject_house(relationship)==rule.relative_house and any(
                r.source_id==x and r.target_id==y and r.relation.upper()==relation for r in g.relations):
            return relation
    return None

def plan(g,q):
    intent=g.question_intent
    clauses=g.complex_clauses
    logic=g.complex_logic or "INDEPENDENT"
    order=list(g.complex_order or [])
    axis=g.complex_axis
    if g.ambiguity or intent not in NON_EVENT|{"EVENT","OTHER"} or (intent=="OTHER" and not clauses):
        raise ValueError("COMPLEX_INTENT_OR_AMBIGUITY")
    if logic not in EVENT_LOGIC or (axis is not None and (intent!="COMPARISON" or axis not in AXES)):
        raise ValueError("COMPLEX_OPERATOR_OR_CRITERION_INVALID")
    if logic!="INDEPENDENT" and (intent!="EVENT" or not clauses):
        raise ValueError("COMPLEX_OPERATOR_REQUIRES_TYPED_EVENT_CLAUSES")
    if logic not in ("SEQUENCE","DEPENDENCY") and order:
        raise ValueError("COMPLEX_UNEXPECTED_ORDER")
    if intent=="EVENT" and g.matter_code in SENSITIVE:raise ValueError("COMPLEX_EVENT_POLICY_UNAVAILABLE")
    base=root_house(g,q)
    es={e.entity_id:e for e in g.entities}
    subjects=[e for e in g.entities if e.role.upper()=="SUBJECT" and e.kind=="PERSON"]
    if len(subjects)!=1 or subjects[0].label.casefold().strip()!=g.subject_label.casefold().strip():
        raise ValueError("COMPLEX_ROOT_SUBJECT_REQUIRED")
    root=subjects[0].entity_id
    if not g.knowledge_path:raise ValueError("COMPLEX_TYPED_BRANCHES_REQUIRED")
    edges={};children={};expected=set()
    for step in g.knowledge_path:
        x,y=step.owner_id,step.target_id
        rule=INDEX.get(step.topic);target=es.get(y)
        if x not in es or target is None or rule is None or y==root or y in edges:
            raise ValueError("COMPLEX_DUPLICATE_OR_UNKNOWN_EDGE")
        role=target.role.upper()
        relation=(owner_relation(g,x,y,rule) if role=="RELATED_OWNER" and target.kind=="PERSON"
                  else "HAS_MATTER" if role in LEAF else None)
        if not relation:raise ValueError("COMPLEX_ROLE_INVALID")
        edges[y]=(x,rule);children.setdefault(x,[]).append(y);expected.add((x,y,relation))
    actual=[(r.source_id,r.target_id,r.relation.upper()) for r in g.relations]
    if len(actual)!=len(expected) or set(actual)!=expected or set(edges)|{root}!=set(es):
        raise ValueError("COMPLEX_UNBOUND_OR_EXTRA_RELATIONS")
    leaves=[e for e in g.entities if e.role.upper() in LEAF]
    if not 2<=len(leaves)<=6 or len({e.label.casefold().strip() for e in leaves})!=len(leaves):
        raise ValueError("COMPLEX_DISTINCT_TARGETS_REQUIRED")
    if intent=="BENEFIT_HARM" and len(leaves)!=2:raise ValueError("COMPLEX_BENEFIT_TWO_ROLES_REQUIRED")
    leaf_ids={e.entity_id for e in leaves}
    clause_map={x.target_id:x for x in clauses or []}
    if clauses and (len(clause_map)!=len(clauses) or set(clause_map)!=leaf_ids):
        raise ValueError("COMPLEX_CLAUSE_COVERAGE_INVALID")
    if logic in ("SEQUENCE","DEPENDENCY") and (len(order)!=len(leaves) or set(order)!=leaf_ids):
        raise ValueError("COMPLEX_ORDER_INVALID")
    if logic=="DEPENDENCY" and len(leaves)!=2:raise ValueError("COMPLEX_DEPENDENCY_REQUIRES_TWO_ROLES")
    direction=None
    explicit=[e for e in leaves if e.role.upper() in ("SOURCE_MATTER","AFFECTED_MATTER")]
    if explicit:
        source=[e.entity_id for e in leaves if e.role.upper()=="SOURCE_MATTER"]
        target=[e.entity_id for e in leaves if e.role.upper()=="AFFECTED_MATTER"]
        if intent!="BENEFIT_HARM" or len(source)!=1 or len(target)!=1:raise ValueError("COMPLEX_DIRECTION_INVALID")
        direction={"source_id":source[0],"affected_id":target[0]}
    branches=[];used={root}
    for e in leaves:
        if e.entity_id in children:raise ValueError("COMPLEX_MATTER_CANNOT_OWN")
        path=[];seen=set();cur=e.entity_id
        while cur!=root:
            if cur in seen or cur not in edges:raise ValueError("COMPLEX_CYCLE_OR_DISCONNECTED")
            seen.add(cur);used.add(cur);parent,rule=edges[cur];path.append((cur,rule));cur=parent
        path.reverse()
        if any(es[x].role.upper()!="RELATED_OWNER" for x,_ in path[:-1]):raise ValueError("COMPLEX_NONPERSON_OWNER")
        trace=compose_house_path(base,[r.relative_house for _,r in path]);last=path[-1][1];topic=last.code
        prop=None;matter=last.existing_catalogue_code or topic
        default_intent="QUALITY" if intent=="COMPARISON" else intent
        clause=clause_map.get(e.entity_id)
        branch_intent=clause.intent if clause else default_intent
        event_kind=clause.event_kind if clause else g.event_kind
        if intent=="EVENT" and branch_intent!="EVENT" or intent=="COMPARISON" and branch_intent!="QUALITY":
            raise ValueError("COMPLEX_CLAUSE_INTENT_CONFLICT")
        if intent in NON_EVENT-{"COMPARISON"} and branch_intent not in (intent,"QUALITY"):
            raise ValueError("COMPLEX_CLAUSE_INTENT_CONFLICT")
        if branch_intent=="EVENT":
            if (g.matter_code in SENSITIVE or topic not in EVENT_TOPICS or
                    event_kind not in ("OCCUR","BEGIN","COMPLETE","RESUME","ACQUIRE","RECEIVE") or
                    (topic=="OWN_RESOURCES" and event_kind!="RECEIVE") or
                    (topic=="HOME_LAND" and event_kind!="ACQUIRE")):
                raise ValueError("COMPLEX_EVENT_TOPIC_POLICY_UNAVAILABLE")
            matter,prop=EVENT_TOPICS[topic]
        elif branch_intent not in NON_EVENT-{"COMPARISON"}:raise ValueError("COMPLEX_CLAUSE_INTENT_INVALID")
        branches.append({"id":e.entity_id,"label":e.label,"owner_id":edges[e.entity_id][0],
            "subject_house":trace["trace"][-1]["base_house"],"matter_house":trace["resulting_radical_house"],
            "topic":topic,"matter_code":matter,"proposition":prop,"composition":trace,
            "intent":branch_intent,"event_kind":event_kind,
            "topics":[r.code for _,r in path]})
    if used!=set(es):raise ValueError("COMPLEX_UNUSED_OWNER")
    return {"version":VERSION,"root_id":root,"root_house":base,"intent":intent,"event_kind":g.event_kind,
        "criterion":g.decision_criterion,"direction":direction,"branches":branches,
        "logic":logic,"order":order,"axis":axis,"timing_intent":g.timing_intent or "NONE",
        "authority":"ADVISORY_NOT_CERTIFIED","combined_event_policy":logic in ("ALL","ANY","SEQUENCE"),
        "composition_policy":R3}

def recommendation(g,q):
    from .house_assistant import rejected_provider_recommendation,validate_recommendation
    try:p=plan(g,q)
    except ValueError as exc:
        rec=rejected_provider_recommendation(str(exc),subject_mode=q.subject_mode)
        return validate_recommendation(rec.model_copy(update={"house_source":"UNSUPPORTED",
            "semantic_status":"HOUSE_DOCTRINE_UNRESOLVED","reason_codes":[MARKER,str(exc)],
            "explanation":"Потрібні незалежні визначені предмети та їхні зв’язки; один дім не підставляється.",
            "clarification":None,"clarification_required":False,"recommendation_hash":None}))
    anchor=p["branches"][0]["matter_house"]
    rec=rejected_provider_recommendation(MARKER,subject_mode=q.subject_mode)
    proposal={"id":"OPEN_HOUSE_ADVISORY_V1","status":"ADVISORY_NOT_CERTIFIED","label":"Підтвердити весь граф ролей",
        "house_source":"RADICAL","radical_house":anchor,"resulting_radical_house":anchor,
        "requires_owner_approval":True,"proposal_origin":MARKER,"complex_role_graph":p}
    return validate_recommendation(rec.model_copy(update={"proposition_type":"EVENT_OCCURRENCE",
        "house_source":"UNSUPPORTED","semantic_status":"HOUSE_DOCTRINE_UNRESOLVED",
        "confidence_class":"UNSUPPORTED","ambiguity_notes":[],
        "questioner_perspective":q.questioner_perspective,"subject_perspective":q.subject_perspective,
        "radical_house":None,"resulting_radical_house":None,"base_house":None,"turned_house":None,
        "reason_codes":[MARKER,"OPEN_HOUSE_ADVISORY_V1"],"alternatives":[proposal],
        "subject_role":g.subject_label,"matter_role":"COMPLEX_ROLE_GRAPH",
        "explanation":"Кілька окремих предметів на одній карті. Підтвердьте весь граф; поле дому використовується лише для транспорту карти.",
        "clarification":None,"clarification_required":False,"recommendation_hash":None}))

def contract(request,metadata,house):
    from .house_assistant import QuestionTargetRecommendation,HouseAssistantRequest,recommendation_hash
    from .semantic_graph_v3 import SemanticQuestionGraph
    from .models import SubjectPerspective
    raw=d(metadata.get("house_assistant"));env=d(raw.get("semantic_graph"));graph=d(env.get("graph"))
    marked=MARKER in (raw.get("reason_codes") or [])
    entities=graph.get("entities") or []
    complex_intent=graph.get("question_intent")=="COMPARISON" or (isinstance(entities,(list,tuple)) and sum(str(d(e).get("role","")).upper() in LEAF for e in entities)>1)
    if not marked and (not complex_intent or raw.get("role_bindings") or raw.get("evidence_role_bindings")
            or raw.get("supporting_role_bindings") or (raw.get("semantic_result") and raw.get("proposition_type") not in
            (None,"AMBIGUOUS","EVENT_OCCURRENCE","SUCCESS_OF_ACTION","PROFIT_OR_GAIN","ACQUISITION"))):
        return None
    invalid={"version":VERSION,"status":"COMPLEX_BINDING_UNRESOLVED","intent":graph.get("question_intent"),
        "proposition":None,"subject_house":None,"matter_house":house.radical_house,"source":"COMPLEX_GRAPH_NOT_ACCEPTED"}
    try:
        if not marked or request.house_selection_source!="MANUAL" or metadata.get("open_house_operator_confirmed") is not True:
            return invalid
        rec=QuestionTargetRecommendation.model_validate(raw)
        if (not rec.recommendation_hash or request.house_recommendation_hash!=rec.recommendation_hash
            or recommendation_hash(rec.model_copy(update={"recommendation_hash":None}))!=rec.recommendation_hash
            or env.get("source_question")!=request.question):return invalid
        g=SemanticQuestionGraph.model_validate_json(json.dumps(graph,ensure_ascii=False))
        form=metadata.get("subject_perspective") or request.subject_perspective
        if form is not None:form=SubjectPerspective.model_validate(form)
        q=HouseAssistantRequest(question=request.question,subject_mode=metadata.get("subject_mode",request.subject_mode),
            questioner_perspective=enum(metadata.get("questioner_perspective",request.questioner_perspective)),subject_perspective=form)
        p=plan(g,q)
        candidates=[x for x in rec.alternatives if x.get("proposal_origin")==MARKER]
        if (len(candidates)!=1 or candidates[0].get("complex_role_graph")!=p or request.house.mode!="RADICAL"
            or house.radical_house!=p["branches"][0]["matter_house"]):return invalid
        return {**invalid,"status":"COMPLEX_ROLE_GRAPH_SYMBOLIC","source":"OPERATOR_ACCEPTED_RECOMPUTED_GRAPH",
            "subject_house":p["root_house"],"plan":p}
    except (ValueError,TypeError,KeyError,AttributeError):return invalid

def compare_axes(x,y):
    """Report observable contrasts, not a weighted or predictive winner.
    
    Comparing counts alone incorrectly treats face as equal to domicile.
    Compare only the set relations of evaluated families; keep geometric
    house class and motion as independent axes.
    """
    if x["planet"]==y["planet"]:
        return {"from_id":x["id"],"to_id":y["id"],"status":"SHARED_SIGNIFICATOR"}
    def families(key):
        a,b=set(x[key]),set(y[key])
        return {"from_only":sorted(a-b),"to_only":sorted(b-a),"both":sorted(a&b),
                "relation":"EQUAL" if a==b else "FROM_STRICT_SUPERSET" if a>b else
                    "TO_STRICT_SUPERSET" if b>a else "INCOMPARABLE"}
    return {"from_id":x["id"],"to_id":y["id"],"status":"DIMENSIONS_COMPARED",
            "dignities":families("positive_families"),"debilities":families("negative_families"),
            "unevaluated":[x["unevaluated_families"],y["unevaluated_families"]],
            "house_class":[x["house_class"],y["house_class"]],"motion":[x["motion"],y["motion"]],
            "winner":None}

def evaluate_complex(request,a,c):
    from horary_engine.contextual_judgment_v78 import evaluate,rulers,horizon,lunar_pair,source_scope,assess_conditions
    from horary_engine.shared_ruler_v77 import select
    from horary_engine.chronology_audit import inventory
    from horary_engine.universal_symbolic_v73 import restore_chart
    from horary_engine.chart import build_chart_from_event
    from horary_engine.event import HoraryEvent
    from horary_engine.owner_route_v76 import evaluate_owner_route
    from .serialization import serialize_structure
    out={"version":"HORAR_CONTEXTUAL_JUDGMENT_V78","revision":"COMPLEX_R3","complete_doctrine":False,
         "event_prediction_certified":False,"canonical_judgment_changed":False,"status":"INPUT_UNRESOLVED",
         "reason":"COMPLEX_ROLE_GRAPH_NOT_ACCEPTED","models":{},"systems":{},"complex":True,"intent":c.get("intent")}
    if c.get("status")!="COMPLEX_ROLE_GRAPH_SYMBOLIC":return out
    p=c["plan"];intent=p["intent"];chart=restore_chart(a["chart"]);charts={"REGIOMONTANUS":chart}
    if request.include_house_system_comparison:
        event=HoraryEvent.from_utc(utc_datetime=request.event.datetime.astimezone(timezone.utc),timezone_name=request.event.timezone,
            latitude=request.event.latitude,longitude=request.event.longitude,location_name=request.event.location_name)
        for k,system in (("PLACIDUS",b"P"),("WHOLE_SIGN",b"W")):
            ch=build_chart_from_event(event,house_system=system)
            if ch.jd_ut!=chart.jd_ut or ch.planets!=chart.planets:raise ValueError("COMPLEX_SYSTEM_EPOCH_MISMATCH")
            charts[k]=ch
    branch_intent="QUALITY" if intent=="COMPARISON" else intent
    data=None
    has_event=any(b["intent"]=="EVENT" for b in p["branches"])
    if has_event and request.include_doctrine_comparison:
        pairs=[]
        for ch in charts.values():
            for b in p["branches"]:
                if b["intent"]!="EVENT":continue
                owner,target=b["subject_house"],b["matter_house"];pair=rulers(ch,owner,target);pairs.append(pair)
                lp=lunar_pair(owner,target,pair)
                if lp:pairs.append(lp)
                if pair[0]==pair[1]:
                    alt=select(ch,owner,target)
                    if alt.get("selected_pair"):pairs.append(alt["selected_pair"])
        if any(x[0]!=x[1] for x in pairs):data=inventory(chart,past_days=2.,future_days=horizon(chart,pairs))
    for system,ch in charts.items():
        rows=[];native_cache={}
        for b in p["branches"]:
            owner,target=b["subject_house"],b["matter_house"];j={};perf={};contacts={}
            bi=b["intent"];kind=b["event_kind"]
            if bi=="EVENT" and source_scope(b["matter_code"],b["proposition"],bi,owner=owner,target=target,
                    event_kind=kind) in ("GENERIC_OCCURRENCE","OWN_RESOURCE_RECEIPT_ONLY"):
                key=(owner,target)
                if key not in native_cache:native_cache[key]=serialize_structure(evaluate_owner_route(ch,owner,target))
                native=native_cache[key];j=d(native.get("matrix_judgment"));full=d(native.get("perfection"))
                perf=d(full.get("perfection_of_matter"))
                contacts["ENGINE"]=canonical_contacts(full,ch.jd_ut)
            r=evaluate(ch,owner=owner,target=target,intent=bi,matter=b["matter_code"],proposition=b["proposition"],
                event_kind=kind,bound=True,canonical=j,perfection=perf,
                authors=request.include_doctrine_comparison,shared_inventory=data)
            if bi=="EVENT":
                for model,v in r["models"].items():
                    if model!="ENGINE":contacts[model]=author_contacts(v,ch.jd_ut)
                for model,v in r["models"].items():
                    # Only admitted route completion geometry, never a real date.
                    v["contact_timing"]=timing(contacts.get(model,[]),ch.jd_ut)
            rows.append({"binding":b,"assessment":r,"contact_evidence":contacts})
        axes={};synthesis={"event":{},"comparison":{},"influence":{}}
        event_rows=[r for r in rows if r["binding"]["intent"]=="EVENT"]
        non_event_rows=[r for r in rows if r["binding"]["intent"]!="EVENT"]
        if event_rows:
            for model in event_rows[0]["assessment"]["models"]:
                synthesis["event"][model]=aggregate_event([
                    {"id":row["binding"]["id"],"model":row["assessment"]["models"][model],
                     "contacts":row["contact_evidence"].get(model,[])} for row in event_rows],
                    p["logic"],p["order"],ch.jd_ut)
        if len(non_event_rows)>=2:
            for model in non_event_rows[0]["assessment"]["models"]:
                values=[]
                for row in non_event_rows:
                    m=row["assessment"]["models"][model];x=m["conditions"]["matter"]
                    values.append({"id":row["binding"]["id"],"planet":x["planet"],
                        **{k:x[k] for k in ("essential_band","positive_families","negative_families","unevaluated_families",
                                          "house_class","occupied_house","motion")},"owner_reception":m.get("reception")})
                shared=len({x["planet"] for x in values})!=len(values);cross=[];contrasts=[]
                for i,x in enumerate(values):
                    for y in values[i+1:]:
                        contrasts.append(compare_axes(x,y))
                        if x["planet"]!=y["planet"]:
                            _,rec=assess_conditions(ch,x["planet"],y["planet"],"LILLY" if model=="ENGINE" else model)
                            cross.append({"from_id":x["id"],"to_id":y["id"],"reception":rec})
                axes[model]={"status":"SHARED_SIGNIFICATOR" if shared else "INDEPENDENT_SYMBOLIC_DIMENSIONS",
                    "values":values,"cross_receptions":cross,"dimension_comparisons":contrasts,
                    "winner":None,"causal_direction_certified":False}
                if intent=="COMPARISON":
                    all_axes={axis:compare_options(values,axis,model) for axis in sorted(AXES)}
                    synthesis["comparison"][model]={"criterion":p["criterion"],"selected_axis":p["axis"],
                        "selected":all_axes.get(p["axis"]),"axes":all_axes,
                        "status":"SELECTED_SYMBOLIC_CRITERION" if p["axis"] else "REAL_WORLD_CRITERION_NOT_MAPPED",
                        "real_world_winner":None}
                if intent=="BENEFIT_HARM":
                    synthesis["influence"][model]=influence(p["direction"],values,cross,model)
        out["systems"][system]={"branches":rows,"comparison":axes,"synthesis":synthesis}
    primary=out["systems"]["REGIOMONTANUS"]["synthesis"]
    out.update(status="COMPLEX_SYMBOLIC_ASSESSED",reason="BRANCHES_AND_EXPLICIT_SYNTHESIS_EVALUATED",plan=p,
        primary_system="REGIOMONTANUS",branch_intent=branch_intent,synthesis=primary,
        combined_event_judgment=primary["event"] if p["logic"] in ("ALL","ANY","SEQUENCE") else None,
        combined_symbolic_comparison=primary["comparison"] if intent=="COMPARISON" else None,
        combined_comparison_winner=None,timing={"status":"CONTACT_CHRONOLOGY_ONLY" if has_event else "NOT_EVENT_TIMING",
            "requested":p["timing_intent"],"models":{k:v["timing"] for k,v in primary["event"].items()},
            "real_event_date":None})
    return serialize_structure(out)

LOGIC_LABELS={"ALL":"усі гілки разом","ANY":"принаймні одна гілка","SEQUENCE":"задана послідовність",
    "DEPENDENCY":"залежність, не встановлена причинність","INDEPENDENT":"окремі гілки"}
STATE_LABELS={"SUPPORT":"допущене свідчення перфекції","BLOCK":"підтверджене блокування перевірених маршрутів",
    "CONFLICT":"конфлікт свідчень","CONDITIONAL":"умовні свідчення","UNRESOLVED":"судження не встановлено",
    "SUPPORTING_TESTIMONY":"структура підтримана допущеними маршрутами",
    "BLOCKING_TESTIMONY":"структура має підтверджене блокувальне свідчення",
    "CONDITIONAL_TESTIMONY":"структура має умовні свідчення",
    "CONFLICTING_TESTIMONY":"структура містить суперечливі свідчення",
    "UNRESOLVED_TESTIMONY":"наявні свідчення не дозволяють визначити спільну структуру",
    "ORDER_CONTRADICTORY_TESTIMONY":"хронологія контактів суперечить заданому порядку",
    "DEPENDENCY_TESTIMONY_ONLY":"окремі свідчення залежних предметів, причинне правило не встановлено",
    "INDEPENDENT_TESTIMONIES":"окремі свідчення без спільного оператора"}
AXIS_LABELS={"ESSENTIAL_CONDITION":"есенціальні достоїнства та слабкості",
    "GEOMETRIC_POSITION":"геометрична категорія дому","MOTION":"прямий/ретроградний рух",
    "OWNER_RECEPTION":"рецепція щодо власника в цій моделі","GENERAL_CONDITION":"сукупність непереважених символічних ознак"}
INFLUENCE_LABELS={"POSITIVE_RECEPTION":"наявна позитивна спрямована рецепція",
    "NEGATIVE_RECEPTION":"наявна негативна спрямована рецепція","MIXED_RECEPTION":"змішана спрямована рецепція",
    "NO_RECEPTION_OBSERVED":"у перевірених сімействах рецепції не виявлено",
    "AFFECTED_RECEIVES_SOURCE":"сигніфікатор предмета впливу приймає сигніфікатор джерела",
    "DIRECTION_NOT_BOUND":"напрямок не прив'язаний до явних ролей",
    "SHARED_SIGNIFICATOR":"спільний сигніфікатор не дозволяє незалежне зіставлення",
    "RECEPTION_UNAVAILABLE":"рецепція недоступна"}
TIMING_LABELS={"CONTACT_ORDER_CONSISTENT":"перевірені контакти відповідають заданому порядку",
    "CONTACT_ORDER_REVERSED":"перевірені контакти мають зворотний порядок",
    "CONTACT_ORDER_OVERLAPS_OR_TIES":"контакти перетинаються або збігаються; порядок не встановлено",
    "INCOMPLETE_CONTACT_TIME":"час частини допущених контактів не збережено",
    "NO_COMBINED_CONTACT_ORDER":"спільний порядок контактів не встановлено"}

def synthesis_rows(system,synthesis,labels):
    rows=[]
    def add(id,title,text):rows.append({"id":system+"_SYNTH_"+id,"title":system+" — "+title,"text":text})
    for model,r in synthesis.get("event",{}).items():
        parts=[LOGIC_LABELS.get(r["logic"],r["logic"])+": "+STATE_LABELS.get(r["status"],r["status"])+"."]
        for b in r["branches"]:
            text=labels[b["id"]]+": "+STATE_LABELS[b["state"]]+"."
            if b["collisions"]:text+=" Спільні сигніфікатори або контакти з "+", ".join(labels[x] for x in b["collisions"])+"."
            tm=b["timing"]
            if tm["earliest_days"] is not None:
                text+=" Знайдені допущені астрономічні контакти через "+format(tm["earliest_days"],".3f")+"–"+format(tm["latest_days"],".3f")+" доби від карти."
                if not tm["all_route_times_known"]:text+=" Частина часу контактів відсутня."
            parts.append(text)
        dep=r.get("dependency")
        if dep:
            dep_labels={"ANTECEDENT_BLOCKING_TESTIMONY":"перша умова має блокувальне свідчення",
                "CONSEQUENT_BLOCKING_TESTIMONY":"залежна гілка має блокувальне свідчення",
                "DEPENDENCY_CONFLICTING_TESTIMONY":"свідчення умовної структури суперечливі",
                "DEPENDENCY_ORDER_COMPATIBLE_TESTIMONY":"незалежні контакти узгоджені з порядком умови",
                "DEPENDENCY_ORDER_CONTRADICTORY_TESTIMONY":"незалежні контакти суперечать порядку умови",
                "DEPENDENCY_UNRESOLVED":"незалежність або порядок умовних свідчень не встановлено"}
            parts.append(labels[dep["antecedent_id"]]+" → "+labels[dep["consequent_id"]]+": "+dep_labels[dep["status"]]+". Причинність не встановлено.")
        parts.append(TIMING_LABELS.get(r["timing"]["status"],r["timing"]["status"])+". Це хронологія небесних контактів, не дата здійснення події.")
        add("EVENT_"+model,model+" — складна подія"," ".join(parts))
    for model,r in synthesis.get("comparison",{}).items():
        parts=[]
        if r["selected_axis"] is None:parts.append("Критерій клієнта не є визначеною астрологічною шкалою; зіставлення наведено окремими осями.")
        else:parts.append("Вибрана символічна вісь: "+AXIS_LABELS[r["selected_axis"]]+".")
        for axis,v in r["axes"].items():
            if v["preferred_id"]:value="переважає "+labels[v["preferred_id"]]
            elif v["status"]=="EQUAL_EVALUATED_AXIS":value="рівні за оціненими ознаками"
            else:value="однозначної символічної переваги немає"
            parts.append(AXIS_LABELS[axis]+": "+value+".")
        parts.append("Це не оцінка реальних умов, доходу чи рекомендація обрати варіант.")
        add("COMPARE_"+model,model+" — порівняння критеріїв"," ".join(parts))
    for model,r in synthesis.get("influence",{}).items():
        text=INFLUENCE_LABELS.get(r["status"],r["status"])+"."
        if r.get("direction"):
            d0=r["direction"];text=labels[d0["source_id"]]+" → "+labels[d0["affected_id"]]+": "+text
        text+=" Спрямована рецепція характеризує символічний зв’язок; причинний ефект у реальному світі не встановлено."
        add("INFLUENCE_"+model,model+" — напрямок впливу",text)
    return rows

def summary_rows(report,single_rows):
    if report.get("status")!="COMPLEX_SYMBOLIC_ASSESSED":
        text=("Сталася технічна помилка обчислення складного графа. Символічне судження не сформовано."
              if report.get("status")=="CALCULATION_ERROR" else
              "Граф ролей не підтверджено. Одиночне подієве судження не формується.")
        return [{"id":"COMPLEX_SCOPE","title":"V78 — складне питання","text":text}]
    from .universal_bridge_v73 import name,BANDS
    from .contextual_bridge_v78 import condition_text
    p=report["plan"];labels_by_id={b["id"]:b["label"] for b in p["branches"]}
    rows=[{"id":"COMPLEX_SCOPE","title":"V78 — складне питання","text":"Одна карта, "+str(len(p["branches"]))+
        " незалежні предмети. Оцінка кожної гілки окрема; спільний прогноз або переможець не встановлюється."}]
    if p.get("direction"):
        direction=p["direction"]
        rows[0]["text"]+=" Запитаний напрямок впливу: "+labels_by_id[direction["source_id"]]+" → "+labels_by_id[direction["affected_id"]]+". Це напрямок питання, не встановлена причинність."
    elif p["intent"]=="BENEFIT_HARM":
        rows[0]["text"]+=" Окремі ролі джерела та предмета впливу не позначено; наведено двосторонні символічні свідчення."
    for system,sys in report["systems"].items():
        for i,row in enumerate(sys["branches"]):
            b=row["binding"]
            for item in single_rows(row["assessment"]):
                rows.append({"id":system+"_"+str(i)+"_"+item["id"],"title":system+" · "+b["label"]+" · "+item["title"],
                    "text":"Власник H"+str(b["subject_house"])+" → предмет H"+str(b["matter_house"])+". "+item["text"]})
        for model,x in sys["comparison"].items():
            labels="; ".join(labels_by_id[v["id"]]+" — "+name(v["planet"])+" ("+BANDS.get(v["essential_band"],v["essential_band"])+")" for v in x["values"])
            msg=("Одна планета представляє різні предмети; незалежного ранжування немає." if x["status"]=="SHARED_SIGNIFICATOR"
                else "Порівняно окремі достоїнства, положення, рух та рецепції між ролями; універсальної шкали переможця немає.")
            relations=[]
            for cross in x["cross_receptions"]:
                detail=condition_text({"intent":"QUALITY"},{"reception":cross["reception"]},name)
                if detail:
                    relations.append(labels_by_id[cross["from_id"]]+" / "+labels_by_id[cross["to_id"]]+": "+detail)
            rows.append({"id":system+"_AXES_"+model,"title":system+" — "+model+" — зіставлення предметів",
                "text":labels+". "+msg+" "+" ".join(relations)+" Причинний вплив на реальну подію не встановлено."})
        rows.extend(synthesis_rows(system,sys.get("synthesis",{}),labels_by_id))
    return rows


# HORAR_MANUAL_MULTI_ROLE_V1
_contract_before_manual_multi_role_v1=contract
def contract(request,metadata,house):
    from .manual_multi_role_v1 import contract as manual
    selected=manual(request,metadata,house)
    if selected is not None:return selected
    return _contract_before_manual_multi_role_v1(request,metadata,house)

# HORAR_DECISION_COMPARISON_V80
from . import decision_comparison_v80 as _decision_v80
_v80_previous_plan=plan
def plan(g,q):
    from .relocation_comparison_v1 import validate_plan
    return validate_plan(_decision_v80.annotate(_v80_previous_plan(g,q),q.question),q.question)

_v80_previous_contract=contract
def contract(request,metadata,house):
    result=_v80_previous_contract(request,metadata,house)
    if not isinstance(result,dict) or result.get("status")!="COMPLEX_ROLE_GRAPH_SYMBOLIC":return result
    p=result.get("plan") or {}
    if (p.get(_decision_v80.KEY) or {}).get("kind")!="EMPLOYMENT_FINANCIAL":return result
    try:
        # The previous contract independently authenticated the recommendation,
        # exact graph, original question and transport anchor. Context choice
        # binds to that exact recommendation, not to client-supplied houses.
        fixed=_decision_v80.confirm_context(p,metadata.get(_decision_v80.KEY),
            question=request.question,recommendation_hash=request.house_recommendation_hash,compose=compose_house_path)
    except ValueError:
        return {**result,"status":"COMPLEX_BINDING_UNRESOLVED","source":"COMPARISON_OFFER_CONTEXT_NOT_CONFIRMED"}
    return {**result,"plan":fixed}

_v80_previous_complex_evaluate=evaluate_complex
def evaluate_complex(request,a,c):
    return _decision_v80.suppress_unmapped_comparison(_v80_previous_complex_evaluate(request,a,c))

_v80_previous_complex_summary=summary_rows
def summary_rows(report,single_rows):
    rows=_v80_previous_complex_summary(report,single_rows)
    d=(report.get("plan") or {}).get(_decision_v80.KEY)
    if d and _decision_v80.scope_text(d):
        rows.insert(0,{"id":"DECISION_COMPARISON_V80","title":"Порівняння альтернатив — межі фінансової оцінки","text":_decision_v80.scope_text(d)})
    return rows
