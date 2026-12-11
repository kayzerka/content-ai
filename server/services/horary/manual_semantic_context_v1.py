"""Conservative manual-question context. Classification is advisory only.

A house is never treated as proof of the proposition or a named person's role.
The raw-question safety screen may restrict interpretation; it cannot grant
an event or timing authority. It is not a comprehensive medical classifier.
"""
import re
import unicodedata

PATTERNS = (
    ("PREGNANCY_STATUS", r"\b(?:завагіт\w*|вагітн\w*|заберемен\w*|беремен\w*|pregnan\w*|schwanger\w*|зачат\w*|зачинати дитину|зачати дитину)"),
    ("CHILDBIRTH", r"\b(?:пологи|пологів|народжу|народить|народження дитини|роды|рожу|childbirth|geburt)\b"),
    ("DEATH", r"\b(?:помру|помре|померти|смерт\w*|умру|умрет|умрёт|умереть|death|sterben)\b"),
    ("HEALTH_STATE", r"\b(?:здоров['’]?я|хвороб\w*|діагноз\w*|лікуван\w*|одуж\w*|операці\w*|онколог\w*|рак|болезн\w*|здоровь\w*|лечени\w*|выздоров\w*|diagnos\w*|treatment|cancer|surgery|krankheit|behandlung)\b"),
)

def restricted_codes(question):
    text=unicodedata.normalize("NFKC",question or "").casefold()
    return sorted({code for code,pattern in PATTERNS if re.search(pattern,text,re.UNICODE)})

def valid_snapshot(request,manual):
    md=request.semantic_metadata or {}
    s=md.get("manual_semantic_advisory") or {}
    if not isinstance(s,dict) or s.get("source")!="WITHDRAWN_RECOMMENDATION_ADVISORY_ONLY":
        return {}
    if (s.get("question")!=request.question or s.get("subject_house")!=manual["subject_house"]
            or s.get("questioner_perspective")!=manual["questioner_perspective"]
            or s.get("subject_mode")!=manual["subject_mode"]):
        return {}
    return s

def advisory(a,request,manual,codes):
    metadata=request.semantic_metadata or {}
    # Reuse only a matching-question advisory snapshot; never re-admit a
    # withdrawn AI recommendation, hash or house authority.
    snapshot=valid_snapshot(request,manual)
    rec=metadata.get("house_assistant") or {}
    if not isinstance(rec,dict):rec={}
    graph=(rec.get("semantic_graph") or {})
    graph=graph.get("graph") if isinstance(graph,dict) else {}
    graph=graph if isinstance(graph,dict) else {}
    allowed=("matter_code","question_intent","event_kind","proposition_type","timing_intent")
    hints={k:graph[k] for k in allowed if isinstance(graph.get(k),str)}
    for k in allowed:
        if isinstance(snapshot.get(k),str) and k not in hints:
            hints[k]=snapshot[k]
    # Recompute the existing baseline classifier independently of the house
    # choice when the question has no surviving advisory classification.
    if not hints.get("matter_code"):
        try:
            from .subject_entity_v2 import classify_subject_entity
            raw=metadata.get("subject_perspective") or request.subject_perspective
            if hasattr(raw,"model_dump"):raw=raw.model_dump(mode="json")
            raw=raw if isinstance(raw,dict) else {}
            entity=classify_subject_entity(request.question,
                questioner_role=manual["questioner_perspective"],
                subject_mode="QUESTIONER" if manual["subject_mode"]=="SELF" else "OTHER_PERSON",
                subject_name=raw.get("subject_name"),relationship=raw.get("relationship"))
            for k,v in (("matter_code",entity.matter),("proposition_type",entity.proposition_type),
                        ("timing_intent",entity.timing_intent)):
                if isinstance(v,str) and v not in ("UNRESOLVED","OTHER"):
                    hints.setdefault(k,v)
        except (ValueError,TypeError,AttributeError):
            pass
    codes=sorted(set(codes))
    return {"version":"MANUAL_SEMANTIC_CONTEXT_V1","source":"RAW_QUESTION_RESTRICTION_AND_ADVISORY_ONLY",
            "subject_house":manual["subject_house"],"matter_house":manual["matter_house"],
            "restricted_matter_codes":codes,"advisory_semantic_fields":hints,
            "semantic_intent_verified":False,"partner_role":"NOT_BOUND",
            "event_prediction_certified":False,"timing_authorized":False,
            "scope":"RESTRICTED_SYMBOLIC_DESCRIPTION" if codes else "MANUAL_SYMBOLIC_CONTACT_CONTEXT"}
