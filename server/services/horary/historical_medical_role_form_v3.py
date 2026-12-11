"""Operator-confirmed historical medical role labels and descriptive chart data.
No diagnosis, treatment efficacy, clinical prognosis, event or timing judgement.
The existing restricted primary route remains unchanged.
"""
import re
from .manual_semantic_context_v1 import restricted_codes
KEY="historical_medical_role_form_v3"
VERSION="HORAR_HISTORICAL_MEDICAL_ROLE_FORM_V3"
GEOMETRY="historical_role_geometry_v3"
ROLES={"PATIENT":(1,"Пацієнт"),"ILLNESS":(6,"Захворювання"),
       "PRACTITIONER":(7,"Лікар"),"TREATMENT":(10,"Лікування"),
       "HISTORICAL_END":(4,"Завершення захворювання (історична роль Ліллі)")}
REQUIRED={"PATIENT","ILLNESS","PRACTITIONER","TREATMENT"}
def need(ok,message):
    if not ok:raise ValueError(message)
def turned(base,relative):
    return (base+relative-2)%12+1
def enum(x):return getattr(x,"value",x)
def as_dict(x):return x if isinstance(x,dict) else {}
def validate(request):
    md=request.semantic_metadata or {}
    if KEY not in md:return None
    raw=md[KEY]
    need(isinstance(raw,dict) and set(raw)=={"version","confirmed","question","root_house","roles","scope"},"HISTORICAL_ROLE_FORM_FIELDS_INVALID")
    need(raw["version"]==VERSION and raw["confirmed"] is True and raw["question"]==request.question
         and raw["scope"]=="HISTORICAL_DESCRIPTIVE_ONLY","HISTORICAL_ROLE_FORM_NOT_CONFIRMED")
    need(request.house_selection_source=="MANUAL","HISTORICAL_ROLE_FORM_MANUAL_REQUIRED")
    need("manual_multi_role_v1" not in md,"HISTORICAL_ROLE_FORM_CONFLICT")
    need(bool(restricted_codes(request.question)) or bool(re.search(r"ліки|ліків|препарат|терапі|медикамент|кардіолог|лекарств|therapy|medication",request.question,re.I)),"HISTORICAL_TREATMENT_CONTEXT_REQUIRED")
    from .models import SubjectPerspective
    mode=md.get("subject_mode",request.subject_mode)
    perspective=enum(md.get("questioner_perspective",request.questioner_perspective))
    form=md.get("subject_perspective") or request.subject_perspective
    if form is not None:form=SubjectPerspective.model_validate(form)
    need(perspective in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"),"HISTORICAL_ROLE_QUESTIONER_REQUIRED")
    if mode=="SELF":
        need(form is None or (form.accepted and form.explicit and form.relationship is None and form.subject_base_house in (None,1) and form.questioner_perspective==perspective),"HISTORICAL_ROLE_SELF_CONFLICT")
        base=1
    elif mode=="OTHER_PERSON":
        need(form and form.accepted and form.explicit and form.subject_name and type(form.subject_base_house) is int and 1<=form.subject_base_house<=12 and form.questioner_perspective==perspective,"HISTORICAL_ROLE_SUBJECT_REQUIRED")
        base=form.subject_base_house
    else:raise ValueError("HISTORICAL_ROLE_SUBJECT_REQUIRED")
    need(type(raw["root_house"]) is int and raw["root_house"]==base,"HISTORICAL_ROLE_ROOT_MISMATCH")
    rows=raw["roles"];need(isinstance(rows,list) and 4<=len(rows)<=5,"HISTORICAL_ROLE_COUNT")
    seen=set();resolved=[]
    for row in rows:
        need(isinstance(row,dict) and set(row)=={"id","relative_house"},"HISTORICAL_ROLE_ROW_INVALID")
        k=row["id"]
        need(isinstance(k,str) and k in ROLES and k not in seen,"HISTORICAL_ROLE_ID_INVALID")
        h,label=ROLES[k]
        need(type(row["relative_house"]) is int and row["relative_house"]==h,"HISTORICAL_ROLE_HOUSE_MISMATCH")
        seen.add(k);resolved.append({"id":k,"label":label,"relative_house":h,"radical_house":turned(base,h)})
    need(REQUIRED<=seen,"HISTORICAL_ROLE_REQUIRED")
    target=turned(base,10)
    if base==1:
        need(request.house.mode=="RADICAL" and request.house.radical_house==target,"HISTORICAL_ROLE_TRANSPORT_MISMATCH")
    else:
        need(request.house.mode=="TURNED" and request.house.reference_house==base and request.house.turned_house_number==10,"HISTORICAL_ROLE_TRANSPORT_MISMATCH")
    snap=as_dict(md.get("manual_semantic_advisory"))
    need(snap.get("source")=="WITHDRAWN_RECOMMENDATION_ADVISORY_ONLY" and snap.get("question")==request.question
         and snap.get("matter_code")=="MEDICAL_TREATMENT" and snap.get("subject_house")==base
         and snap.get("subject_mode")==mode and snap.get("questioner_perspective")==perspective,
         "HISTORICAL_ROLE_RESTRICTED_CONTEXT_REQUIRED")
    return {"version":VERSION,"scope":"HISTORICAL_DESCRIPTIVE_ONLY","root_house":base,"roles":resolved,
            "medical_outcome_authorized":False,"event_prediction_certified":False,"terminal_authority":False}

def complete(result,request):
    """Project neutral role geometry from the final verified native profile.
    Never re-enter build() or create another event branch.
    """
    form=validate(request)
    if form is None:return result
    from .models import CompletedAnalysis,HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    from .modern_primary_bridge import chart_views
    need(isinstance(result,CompletedAnalysis),"HISTORICAL_ROLE_CALCULATION_INCOMPLETE")
    a=result.analysis.model_dump(mode="json")
    comparison=as_dict(a.get("doctrine_comparison"))
    report=as_dict(comparison.get("contextual_judgment_v78"))
    m=as_dict(report.get("modern_primary"))
    checks={
        "primary_model":m.get("primary_model")=="MODERN_10",
        "restricted_status":m.get("status")=="MODERN_MEDICAL_SYMBOLIC_GEOMETRY",
        "no_final_judgment":a.get("final_judgment") is None,
        "no_primary_judgment":m.get("judgment") is None,
        "no_combined_judgment":m.get("combined_judgment") is None,
        "no_terminal_authority":m.get("terminal_authority") is False,
        "no_event_date":m.get("real_event_date") is None,
    }
    failed=[k for k,v in checks.items() if not v]
    if failed:
        raise ValueError("HISTORICAL_ROLE_RESTRICTED_PRIMARY_REQUIRED: "+str(failed)+
                         "; status="+str(m.get("status"))+"; reason="+str(m.get("reason"))[:300])
    views=chart_views(a)
    profiles=comparison["profile_evidence_v31"]["systems"]
    systems=m.get("systems") or {}
    expected={"REGIOMONTANUS"}
    if request.include_house_system_comparison:expected.update(("PLACIDUS","WHOLE_SIGN"))
    need(set(views)==set(profiles)==set(systems)==expected,"HISTORICAL_ROLE_SYSTEM_MISMATCH")
    table={}
    for system in views:
        branches=systems[system]
        need(set(branches)=={"PRIMARY"},"HISTORICAL_ROLE_PRIMARY_SCOPE_MISMATCH")
        b=branches["PRIMARY"];conditions=b.get("conditions") or {}
        rulers=profiles[system].get("candidate_house_rulers") or []
        need(b.get("intent")=="STATE" and b.get("judgment") is None and b.get("consultation_judgment") is None,
             "HISTORICAL_ROLE_NO_EVENT_AUTHORITY")
        need(len(conditions)==10 and len(rulers)==12 and set(conditions)==set(views[system].planets),
             "HISTORICAL_ROLE_NATIVE_PLANET_COVERAGE")
        pair=b["binding"]["roles"]
        for key,h in (("subject",form["root_house"]),("matter",turned(form["root_house"],10))):
            need(pair[key]["radical_house"]==h and pair[key]["planet"]==rulers[h-1],
                 "HISTORICAL_ROLE_NATIVE_BINDING_MISMATCH")
        table[system]=[]
        for r in form["roles"]:
            p=rulers[r["radical_house"]-1]
            need(p in conditions,"HISTORICAL_ROLE_NATIVE_RULER_MISSING")
            c=conditions[p]
            table[system].append({**r,"planet":p,"occupied_house":c.get("occupied_house"),"motion":c.get("motion")})
    geometry={**form,"systems":table}
    # This is a new current calculation, not an update to a stored snapshot.
    # Preserve the entire existing report and primary result.
    comparison={**comparison,"contextual_judgment_v78":{**report,"modern_primary":{**m,GEOMETRY:geometry}}}
    payload=HoraryAnalysisPayloadV1.model_validate_json(
        result.analysis.model_copy(update={"doctrine_comparison":comparison}).model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    check=out.analysis.model_dump(mode="json")
    saved=check["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]
    need(saved.get(GEOMETRY)==geometry,"HISTORICAL_ROLE_ARCHIVE_PROJECTION_MISMATCH")
    need(check.get("final_judgment") is None and saved.get("judgment") is None and saved.get("combined_judgment") is None,
         "HISTORICAL_ROLE_ARCHIVE_AUTHORITY_MISMATCH")
    need(check.get("semantic_metadata",{}).get(KEY)==request.semantic_metadata[KEY],"HISTORICAL_ROLE_ARCHIVE_FORM_MISMATCH")
    need(analysis_sha256(out.analysis)==out.analysis_sha256,"HISTORICAL_ROLE_ARCHIVE_HASH_MISMATCH")
    return out


# HORAR_HISTORICAL_SCHOOL_REFERENCE_V1
_previous_complete_school_reference_v1=complete
def complete(result,request):
    from .historical_school_reference_v1 import attach
    return attach(_previous_complete_school_reference_v1(result,request))
