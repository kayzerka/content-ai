"""Contextual H4/H7 residence comparison. No real-world outcome authority."""
import json
import re

VERSION="HORAR_RELOCATION_COMPARISON_V1"
TOPIC="RELOCATION_DESTINATION"
CRITERION="Символічне зіставлення умов теперішнього та нового житла"
MOVE=re.compile(r"\b(?:переїждж\w*|переїх\w*|переїзд\w*|пересел\w*|переезж\w*|переех\w*|переезд\w*|move|moving|relocat\w*|umzieh\w*|umzug)\b",re.I)
HOME=re.compile(r"\b(?:квартир\w*|житл\w*|будин\w*|помешкан\w*|жиль\w*|дом\w*|apartment\w*|flat\w*|home\w*|housing|wohnung\w*|haus)\b",re.I)
DECISION=re.compile(r"\b(?:чи\s+варто|чи\s+краще|чи\s+доцільно|чи\s+буде\s+краще|сприятлив\w*|залиш\w*|стоит\s+ли|лучше\s+ли|should|advisable|better|remain|stay|soll\w*|lohnt\s+sich|bleiben)\b",re.I)
FIN=re.compile(r"\b(?:орендн\w*\s+плат\w*|вартіст\w*|дешев\w*|дорож\w*|ціна|ціни|стоимост\w*|дешевл\w*|дороже|rent|cheaper|expensive|cost|miete|günstig\w*|teurer|kosten)\b",re.I)

def matches(question):
    return bool(MOVE.search(question) and HOME.search(question) and DECISION.search(question))

def normalize(graph,request):
    # Repair only simple, verified self-owned residential decisions. Keep
    # original question, person, timing and decision criterion.
    if (not matches(request.question) or graph.ambiguity or
        request.subject_mode!="SELF" or graph.subject_scope!="SELF" or
        graph.subject_relationship is not None or
        graph.matter_code not in {"HOME_LAND","PROPERTY"} or
        graph.question_intent not in {"ADVISABILITY","COMPARISON"} or
        graph.event_kind not in {"STATE","OCCUR","UNKNOWN"} or
        graph.advisory_house_path is not None or graph.advisory_matter_house is not None or
        graph.complex_order or graph.complex_clauses or
        graph.complex_logic not in (None,"INDEPENDENT")):
        return graph
    form=request.subject_perspective
    if form is not None and (not form.accepted or not form.explicit or form.subject_base_house!=1
        or form.relationship is not None or form.questioner_perspective!=request.questioner_perspective):
        return graph
    roots=[x for x in graph.entities if x.kind=="PERSON" and x.role.upper()=="SUBJECT"]
    if not graph.entities and not graph.relations and not graph.knowledge_path:
        root={"entity_id":"q","label":graph.subject_label,"kind":"PERSON","role":"SUBJECT"}
    else:
        if len(roots)!=1 or roots[0].label.casefold().strip()!=graph.subject_label.casefold().strip():return graph
        r=roots[0];root=r.model_dump(mode="json")
        leaves=[x for x in graph.entities if x.kind!="PERSON" and x.role.upper() in {"MATTER","OPTION"}]
        if not 1<=len(leaves)<=2 or len(graph.entities)!=len(leaves)+1:return graph
        pairs={(r.entity_id,x.entity_id) for x in leaves}
        if len(graph.relations)!=len(pairs) or {(x.source_id,x.target_id) for x in graph.relations if x.relation.upper()=="HAS_MATTER"}!=pairs:return graph
        steps=graph.knowledge_path or []
        if steps and (len(steps)!=len(pairs) or {(x.owner_id,x.target_id) for x in steps}!=pairs or
            any(x.topic not in {"HOME_LAND",TOPIC} for x in steps)):return graph
    if root["entity_id"] in {"current_home","new_home"}:return graph
    raw=graph.model_dump(mode="json")
    qualifiers=list(dict.fromkeys([*raw["qualifiers"],VERSION,"REQUESTED_INTENT:"+graph.question_intent]))
    if len(qualifiers)>24:return graph
    oid=root["entity_id"]
    leaves=[("current_home","Теперішнє житло","HOME_LAND"),("new_home","Нове житло",TOPIC)]
    raw.update(normalized_question=request.question,question_intent="COMPARISON",event_kind="STATE",
        complex_logic="INDEPENDENT",complex_axis="GENERAL_CONDITION",
        decision_criterion=graph.decision_criterion or CRITERION,qualifiers=qualifiers,
        entities=[root]+[dict(entity_id=i,label=l,kind="OTHER",role="OPTION") for i,l,t in leaves],
        relations=[dict(source_id=oid,target_id=i,relation="HAS_MATTER") for i,l,t in leaves],
        knowledge_path=[dict(owner_id=oid,target_id=i,topic=t) for i,l,t in leaves])
    return type(graph).model_validate_json(json.dumps(raw,ensure_ascii=False))

def validate_plan(p,question):
    branches=p.get("branches") or []
    if not any(b.get("topic")==TOPIC for b in branches):return p
    if (not matches(question) or p.get("intent")!="COMPARISON" or p.get("root_house")!=1 or
        len(branches)!=2 or [(b.get("topic"),b.get("subject_house"),b.get("matter_house"),b.get("intent"))
          for b in branches]!=[("HOME_LAND",1,4,"QUALITY"),(TOPIC,1,7,"QUALITY")]):
        raise ValueError("RELOCATION_REQUIRES_SELF_CURRENT_HOME_AND_DESTINATION")
    return p

def attach(a,result,plan):
    # Only new calculations, before native graph attachment. Reuse the
    # existing unweighted comparator and actual chart-bound affetics.
    branches=plan.get("branches") or []
    if not any(b.get("topic")==TOPIC for b in branches):return result
    validate_plan(plan,a["question"])
    from .decision_comparison_v80 import KEY
    from .complex_synthesis_v78 import compare_options
    scope=plan.get(KEY) or {}
    profiles=a["doctrine_comparison"]["profile_evidence_v31"]["systems"]
    epoch=a["chart"]["jd_ut"]
    from horary_engine.modern_benefit_harm_v1 import checked_table
    reference=profiles["REGIOMONTANUS"]
    reference_table=reference.get("native_affetics_v6") or {}
    sect=reference_table.get("sect")
    for system,rows in result["systems"].items():
        c=result["synthesis"][system]["comparison"]
        if not isinstance(c,dict):raise ValueError("RELOCATION_COMPARISON_MISSING")
        context={"version":VERSION,"current_id":branches[0]["id"],"destination_id":branches[1]["id"],
            "requested_intent":"RESIDENTIAL_DECISION","status":"CONTEXT_ONLY",
            "real_world_winner":None,"terminal_authority":False}
        c["relocation_scope"]=context
        if (scope.get("status")!="SYMBOLIC_AXIS_READY" or FIN.search(a["question"]) or
            FIN.search(str(plan.get("criterion") or ""))):
            c.update(axis=None,selected=None,status="DOCTRINE_UNRESOLVED",real_world_winner=None)
            context["status"]="PRACTICAL_CRITERION_NOT_MAPPED"
            continue
        if plan.get("axis")!="GENERAL_CONDITION":
            context["status"]="SELECTED_AXIS_ONLY"
            continue
        profile=profiles[system]
        if (reference_table.get("epoch_jd")!=epoch or reference_table.get("model")!="MODERN_10"
            or sect not in ("DAY","NIGHT")):
            context["status"]="AFFETICS_UNAVAILABLE"
            continue
        # The profile producer stores V6 on Regiomontanus only. Recompute
        # degree factors through the existing checked-table contract for
        # the same epoch. The other systems keep their own native houses.
        checked_table(reference,epoch,sect)
        table=checked_table(profile,epoch,sect)
        values=[]
        for b in branches:
            row=rows[b["id"]];subject,planet=row["binding"]["pair"]
            condition=row["conditions"][planet]
            t=table[planet];own=t.get("own") or {}
            factors={"domicile","exaltation","triplicity","term","face","detriment","fall"}
            pf=profile["planet_facts"][planet];rf=reference["planet_facts"][planet]
            if (t.get("longitude")!=pf["longitude"] or pf["longitude"]!=rf["longitude"]
                or pf["speed_longitude"]!=rf["speed_longitude"] or t["sign"]!=condition["sign"] or
                set(own)!=factors or any(v is not None and type(v) is not bool for v in own.values()) or
                any(own[k]!=condition["dignity_context"].get(k) for k in ("domicile","exaltation","detriment","fall"))):
                break
            values.append(dict(id=b["id"],planet=planet,essential_band="CONFIGURED",
                positive_families=sorted(k for k in factors-{"detriment","fall"} if own[k] is True),
                negative_families=sorted(k for k in {"detriment","fall"} if own[k] is True),
                unevaluated_families=sorted(k for k in factors if own[k] is None),
                house_class=condition["house_class"],occupied_house=condition["occupied_house"],
                motion=condition["motion"],owner_reception=row["reception"],
                affetics_source="VERIFIED_NATIVE_V6_DEGREE_FACTORS",
                geometry_source="SYSTEM_NATIVE_HOUSE_CONDITION"))
        if len(values)!=2:
            context["status"]="AFFETICS_UNAVAILABLE"
            continue
        selected=compare_options(values,"GENERAL_CONDITION","MODERN_10")
        c.update(values=values,axis="GENERAL_CONDITION",selected=selected,
                 status="DESCRIPTIVE_AXIS_ONLY",real_world_winner=None)
        context["status"]="SYMBOLIC_CONDITIONS_COMPARED"
    return result
