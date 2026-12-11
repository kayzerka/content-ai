"""Server-owned client limitation for restricted treatment chart descriptions.

Never convert astrological data into a clinical outcome. No new verdict,
clinical advice, treatment ranking, timing, or mutation of stored analyses.
"""
import copy
from .historical_medical_role_form_v3 import GEOMETRY
VERSION="HORAR_MEDICAL_CLIENT_BOUNDARY_V1"
FID="PARAM:MODERN_EXPERT:MEDICAL_CLIENT_BOUNDARY_V1"
Q="PARAM:MODERN_EXPERT:QUESTION"
BOUNDARY="Це символічне астрологічне трактування, не медичний висновок і не оцінка клінічної ефективності лікування. Рішення щодо лікування узгоджуйте з лікарем."
BODY="У карті окремо розглянуто історичні ролі пацієнта, лікаря та лікування."
FALLBACK="Розрахунок описує символічні параметри карти, а не дію призначеної терапії."
def projection(a):
    dc=a.get("doctrine_comparison") or {}
    m=(dc.get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    if m.get("primary_model")!="MODERN_10" or m.get("status")!="MODERN_MEDICAL_SYMBOLIC_GEOMETRY":
        return None
    ctx=m.get("manual_semantic_context") or {}
    geometry=m.get(GEOMETRY)
    advisory=(ctx.get("advisory_semantic_fields") or {})
    treatment=(geometry is not None or advisory.get("matter_code")=="MEDICAL_TREATMENT"
               or "MEDICAL_TREATMENT" in (ctx.get("restricted_matter_codes") or []))
    if not treatment:return None
    if not (a.get("final_judgment") is None and m.get("judgment") is None and
            m.get("combined_judgment") is None and m.get("terminal_authority") is False and
            m.get("event_prediction_certified") is False):
        raise ValueError("Treatment reference requires restricted descriptive authority")
    body=FALLBACK
    if geometry is not None:
        if geometry.get("scope")!="HISTORICAL_DESCRIPTIVE_ONLY" or geometry.get("medical_outcome_authorized") is not False:
            raise ValueError("Invalid historical treatment reference")
        roles=geometry.get("systems",{}).get("REGIOMONTANUS") or []
        if {"PATIENT","PRACTITIONER","TREATMENT"}<={r["id"] for r in roles}:
            body=BODY
    text=body+" "+BOUNDARY
    if not 35<=len(text)<=270:raise ValueError("Fixed client text outside PDF length")
    return {"version":VERSION,"scope":"HISTORICAL_DESCRIPTIVE_ONLY","question":a.get("question"),
            "body":body,"boundary":BOUNDARY,"text":text,"medical_outcome_authorized":False}
def fact(p):
    f=(p.get("facts") or {}).get(FID)
    if f is None:return None
    if (f.get("version")!=VERSION or f.get("scope")!="HISTORICAL_DESCRIPTIVE_ONLY" or
        f.get("boundary")!=BOUNDARY or f.get("medical_outcome_authorized") is not False or
        f.get("body") not in (BODY,FALLBACK) or f.get("text")!=f["body"]+" "+BOUNDARY or
        p.get("scope")!="DESCRIPTIVE" or p.get("primary_status")!="INDETERMINATE"):
        raise ValueError("Invalid medical client boundary")
    return f
def packet(a,p):
    if p is None:return p
    f=projection(a)
    if f is None:return p
    if p.get("scope")!="DESCRIPTIVE" or p.get("primary_status")!="INDETERMINATE":
        raise ValueError("Treatment client summary requires descriptive scope")
    p=copy.deepcopy(p)
    p["facts"][FID]=f
    # Preserve the actual technical rows; only the two short conclusions
    # are server-owned. Never let a generated summary override them.
    p["answer"]=f["text"]
    for k in ("ANSWER","CLIENT_EXPLANATION"):
        ids=p["sections"].get(k)
        if isinstance(ids,list) and FID not in ids:ids.append(FID)
    return p
def rules(p):
    return ("\n"+VERSION+": The server supplies the exact treatment-related client limitation. "
            "Keep factual chart descriptions and author-specific historical roles separate from clinical conclusions. "
            "No claim of efficacy, ineffectiveness, safety, harm, cure, deterioration, diagnosis, medical prognosis or treatment changes based on astrology. "
            "Absence of a medical judgment is a scope limitation, not missing or negative astrological testimony.") if fact(p) else ""
def replace(p,d,raw):
    f=fact(p)
    if f is None:raise ValueError("No treatment client boundary")
    # Use only the server-owned text. No part of model-written raw is
    # promoted to an accepted client answer. Final real review still runs.
    out=copy.deepcopy(d)
    row=next(x for x in out["paragraphs"] if x["section"]=="CLIENT_EXPLANATION")
    row["text"]=f["text"]
    row["fact_ids"]=list(dict.fromkeys([*row["fact_ids"],*p["sections"]["CLIENT_EXPLANATION"]]))
    return out
