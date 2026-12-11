"""Manual operator graph, validated by the existing V78 role planner.
No new doctrine, no clinical evaluation, no provider or archive mutation.
"""
import json
from .manual_semantic_context_v1 import restricted_codes
VERSION="HORAR_MANUAL_MULTI_ROLE_V1"
KEY="manual_multi_role_v1"
# Only existing, independently checkable role topics are exposed. A missing
# registry item is not silently replaced by an approximate house.
CANDIDATES={
    "OWN_RESOURCES":("Власні ресурси",2,"RECEIVE"),
    "COMMUNICATION":("Повідомлення / комунікація",3,"OCCUR"),
    "LOCAL_JOURNEY":("Місцева поїздка",3,"OCCUR"),
    "SIBLING":("Брат / сестра",3,None),
    "HOME_LAND":("Житло / земля",4,"ACQUIRE"),
    "RELOCATION_DESTINATION":("Нове житло при переїзді",7,None),
    "CHILD":("Дитина (не вагітність чи пологи)",5,None),
    "CREATIVE_ACTIVITY":("Творчий проєкт",5,None),
    "SERVICE":("Робота / послуга",6,None),
    "PARTNER":("Партнер",7,None),
    "PARTNER_RESOURCES":("Ресурси іншої сторони",8,None),
    "BORROWED_RESOURCES":("Позикові ресурси",8,None),
    "HIGHER_EDUCATION":("Вища освіта",9,"BEGIN"),
    "FOREIGN_STUDY":("Навчання за кордоном",9,"BEGIN"),
    "LONG_JOURNEY":("Далека поїздка",9,"OCCUR"),
    "RELIGION":("Релігія",9,None),
    "CAREER_OFFICE":("Кар'єра / посада",10,"BEGIN"),
    "FRIEND_SUPPORT":("Друзі / підтримка",11,None),
    "LARGE_ANIMAL":("Велика тварина",12,None),
}
OWNERS={"ROOT":("Суб'єкт питання",1,None,None),
        "CHILD":("Дитина суб'єкта",5,"CHILD","HAS_CHILD"),
        "SPOUSE":("Партнер суб'єкта",7,"PARTNER","HAS_SPOUSE"),
        "EMPLOYEE":("Працівник суб'єкта",6,"SERVICE","HAS_EMPLOYEE")}
INTENTS={"STATE","QUALITY","ADVISABILITY","EVENT","BENEFIT_HARM","COMPARISON"}
LOGIC={"INDEPENDENT","ALL","ANY","SEQUENCE","DEPENDENCY"}
AXES={"ESSENTIAL_CONDITION","GEOMETRIC_POSITION","MOTION","OWNER_RECEPTION","GENERAL_CONDITION"}

def catalogue():
    from .complex_role_graph_v78 import INDEX,EVENT_TOPICS,SENSITIVE
    return [{"code":k,"label":label,"house":h,"event":event if k in EVENT_TOPICS else None}
            for k,(label,h,event) in CANDIDATES.items()
            if k in INDEX and INDEX[k].relative_house==h and k not in SENSITIVE]

def need(x,message):
    if not x:raise ValueError(message)
def text(x,n=180):
    need(isinstance(x,str) and 0<len(x.strip())<=n,"ROLE_LABEL_REQUIRED")
    return x.strip()
def house(x):
    need(type(x) is int and 1<=x<=12,"HOUSE_NUMBER_INVALID")
    return x
def turned(base,relative):
    return (house(base)+house(relative)-2)%12+1
def enum(x):return getattr(x,"value",x)
def as_dict(x):return x if isinstance(x,dict) else {}
def restricted(metadata,question,rows):
    from .complex_role_graph_v78 import SENSITIVE
    rec=as_dict(metadata.get("house_assistant"))
    graph=as_dict(as_dict(rec.get("semantic_graph")).get("graph"))
    snapshot=as_dict(metadata.get("manual_semantic_advisory"))
    hints=[graph.get("matter_code"),snapshot.get("matter_code")]
    hints.extend(as_dict(metadata.get(k)).get("matter") for k in ("subject_entity_v2","subject_entity_v2_1"))
    return (any(isinstance(x,str) and x.upper() in SENSITIVE for x in hints)
            or bool(restricted_codes(question))
            or any(restricted_codes(str(r.get("label",""))+" "+str(r.get("owner_label",""))) for r in rows if isinstance(r,dict)))

def build_graph(request,metadata,raw):
    from .house_assistant import HouseAssistantRequest
    from .models import SubjectPerspective
    from .semantic_graph_v3 import SemanticQuestionGraph
    from .complex_role_graph_v78 import plan
    need(isinstance(raw,dict) and set(raw)=={"version","confirmed","question","root_house","intent","logic","axis","criterion","rows"},
         "MANUAL_FORM_FIELDS_INVALID")
    need(raw["version"]==VERSION and raw["confirmed"] is True and raw["question"]==request.question,
         "MANUAL_FORM_NOT_CONFIRMED_OR_STALE")
    need(request.house_selection_source=="MANUAL","MANUAL_SOURCE_REQUIRED")
    rows=raw["rows"];need(isinstance(rows,list) and 2<=len(rows)<=6,"ROLE_COUNT_2_TO_6")
    need(not restricted(metadata,request.question,rows),"RESTRICTED_QUESTION_USE_EXISTING_DESCRIPTIVE_PATH")
    mode=metadata.get("subject_mode",request.subject_mode)
    perspective=enum(metadata.get("questioner_perspective",request.questioner_perspective))
    form=metadata.get("subject_perspective") or request.subject_perspective
    if form is not None:form=SubjectPerspective.model_validate(form)
    need(perspective in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"),"EXPLICIT_QUESTIONER_REQUIRED")
    if mode=="SELF":
        base=1;label="SELF";scope="SELF";rel=None
    elif mode=="OTHER_PERSON":
        need(form and form.accepted and form.explicit and form.subject_name and form.subject_base_house,
             "EXPLICIT_SUBJECT_REQUIRED")
        base=house(form.subject_base_house);label=form.subject_name
        rel=form.relationship;scope="UNRELATED_PERSON" if rel in (None,"OTHER") else "RELATED_PERSON"
    else:raise ValueError("EXPLICIT_PERSON_SUBJECT_REQUIRED")
    need(house(raw["root_house"])==base,"ROOT_HOUSE_MISMATCH")
    q=HouseAssistantRequest(question=request.question,subject_mode=mode,questioner_perspective=perspective,subject_perspective=form)
    intent=raw["intent"];logic=raw["logic"];axis=raw["axis"];criterion=text(raw["criterion"],300)
    need(intent in INTENTS and logic in LOGIC,"INTENT_OR_LOGIC_INVALID")
    need(logic=="INDEPENDENT" or intent=="EVENT","ORDER_REQUIRES_EVENT")
    need(logic!="DEPENDENCY" or len(rows)==2,"DEPENDENCY_REQUIRES_TWO_ROLES")
    need(intent!="BENEFIT_HARM" or len(rows)==2,"INFLUENCE_REQUIRES_TWO_ROLES")
    need((intent=="COMPARISON" and axis in AXES) or (intent!="COMPARISON" and axis is None),"COMPARISON_AXIS_REQUIRED")
    topics={x["code"]:x for x in catalogue()}
    es=[dict(entity_id="q",label=label,kind="PERSON",role="SUBJECT")]
    rs=[];steps=[];clauses=[];owner_ids={};expected=[];labels=set()
    for i,r in enumerate(rows):
        need(isinstance(r,dict) and set(r)=={"label","topic","relative_house","owner","owner_label","event_kind"},"ROLE_FIELDS_INVALID")
        name=text(r["label"]);need(name.casefold() not in labels,"DUPLICATE_ROLE_LABEL");labels.add(name.casefold())
        topic=r["topic"];need(isinstance(topic,str) and topic in topics,"UNSUPPORTED_ROLE_TOPIC")
        item=topics[topic];relative=house(r["relative_house"])
        need(relative==item["house"],"TOPIC_HOUSE_CONFLICT")
        owner=r["owner"];need(isinstance(owner,str) and owner in OWNERS,"UNSUPPORTED_OWNER_RELATION")
        _,owner_relative,owner_topic,relation=OWNERS[owner]
        if owner=="ROOT":
            need(r["owner_label"]=="","UNEXPECTED_OWNER_LABEL");oid="q";owner_base=base
        else:
            owner_name=text(r["owner_label"])
            key=(owner,owner_name.casefold())
            if key not in owner_ids:
                oid="o"+str(len(owner_ids));owner_ids[key]=oid
                es.append(dict(entity_id=oid,label=owner_name,kind="PERSON",role="RELATED_OWNER"))
                rs.append(dict(source_id="q",target_id=oid,relation=relation))
                steps.append(dict(owner_id="q",target_id=oid,topic=owner_topic))
            oid=owner_ids[key];owner_base=turned(base,owner_relative)
        bid="m"+str(i)
        role=("SOURCE_MATTER" if i==0 else "AFFECTED_MATTER") if intent=="BENEFIT_HARM" else "OPTION" if intent=="COMPARISON" else "MATTER"
        es.append(dict(entity_id=bid,label=name,kind="OTHER",role=role))
        rs.append(dict(source_id=oid,target_id=bid,relation="HAS_MATTER"))
        steps.append(dict(owner_id=oid,target_id=bid,topic=topic))
        if intent=="EVENT":
            need(item["event"] is not None and r["event_kind"] in ("OCCUR","BEGIN","COMPLETE","RESUME","ACQUIRE","RECEIVE"),"EVENT_TOPIC_UNAVAILABLE")
            clauses.append(dict(target_id=bid,intent="EVENT",event_kind=r["event_kind"]))
        else:need(r["event_kind"]=="STATE","NON_EVENT_ROLE_MUST_BE_STATE")
        expected.append((owner_base,turned(owner_base,relative)))
    # Semantic graph is generated from the operator selections, not a provider.
    # Top-level generic matter avoids assigning the first leaf to the whole graph.
    graw=dict(normalized_question=request.question,subject_scope=scope,subject_label=label,subject_relationship=rel,
              matter_code="NO_CERTIFIED_RULE",matter_description="; ".join(r["label"].strip() for r in rows),
              event_kind=clauses[0]["event_kind"] if clauses else "STATE",event_description=request.question,
              question_intent=intent,entities=es,relations=rs,knowledge_path=steps,qualifiers=[],ambiguity=[],
              decision_criterion=criterion,timing_intent="NONE")
    if clauses:graw["complex_clauses"]=clauses
    if logic!="INDEPENDENT":graw["complex_logic"]=logic
    if logic in ("SEQUENCE","DEPENDENCY"):graw["complex_order"]=[x["target_id"] for x in clauses]
    if axis:graw["complex_axis"]=axis
    g=SemanticQuestionGraph.model_validate_json(json.dumps(graw,ensure_ascii=False))
    p=plan(g,q)
    need([(b["subject_house"],b["matter_house"]) for b in p["branches"]]==expected,"NATIVE_ROLE_PLAN_MISMATCH")
    need(p["logic"]==logic and p["intent"]==intent,"NATIVE_LOGIC_MISMATCH")
    return g,q,p

def contract(request,metadata,resolved):
    if KEY not in metadata:return None
    raw=metadata[KEY]
    invalid={"version":VERSION,"status":"COMPLEX_BINDING_UNRESOLVED","source":"MANUAL_ROLE_FORM_REJECTED",
             "intent":None,"proposition":None,"subject_house":None,"matter_house":resolved.radical_house,
             "reason":"MANUAL_FORM_INVALID"}
    try:
        g,q,p=build_graph(request,metadata,raw)
        need(request.house.mode=="RADICAL" and resolved.radical_house==p["branches"][0]["matter_house"],"TRANSPORT_HOUSE_MISMATCH")
        from .complex_role_graph_v78 import recommendation,MARKER
        from .house_assistant import validate_recommendation
        rec=recommendation(g,q)
        need(MARKER in rec.reason_codes,"NATIVE_GRAPH_RECOMMENDATION_REJECTED")
        rec=validate_recommendation(rec.model_copy(update={"semantic_graph":{"source_question":request.question,"graph":g.model_dump(mode="json")},"recommendation_hash":None}))
        need(len(rec.alternatives)==1 and rec.alternatives[0].get("complex_role_graph")==p,"NATIVE_GRAPH_RECOMMENDATION_MISMATCH")
        # Existing archive consumers expect a typed semantic envelope. This is
        # derived by the server from the form, not a signed AI recommendation.
        metadata["house_assistant"]=rec.model_dump(mode="json")
        metadata["manual_role_graph_origin"]="OPERATOR_FORM_SERVER_RECOMPUTED"
        metadata.pop("manual_semantic_advisory",None)
        return {"version":p["version"],"status":"COMPLEX_ROLE_GRAPH_SYMBOLIC","source":"OPERATOR_ACCEPTED_RECOMPUTED_GRAPH",
                "operator_origin":VERSION,"semantic_intent_verified":False,"terminal_authority":False,
                "intent":p["intent"],"proposition":None,"subject_house":p["root_house"],
                "matter_house":resolved.radical_house,"plan":p}
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        # Never fall back to a single house after a rejected manual graph.
        invalid["reason"]=str(exc).splitlines()[0][:240]
        return invalid
