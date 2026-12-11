"""Separate, non-predictive context for a question-referenced co-parent.

H7 is a configured topical role, not a verified personal relationship or
paternity. Preserve H1/H5 and the medical gate. All astronomical events
are bounded geometry, never testimony for a medical outcome.
"""
import re
from math import isfinite
from copy import deepcopy
FID="PARAM:MODERN_EXPERT:NAMED_PARTNER_CONTEXT"
SECTION="NAMED_PARTNER_CONTEXT"
VERSION="NAMED_PARTNER_GEOMETRY_V1"
CLIENT="За астрологічною картою неможливо встановити, чи настане вагітність від названого чоловіка. Для оцінки можливості вагітності потрібні медичні дані."
ANSWER="Розраховано символічні ролі суб’єкта, теми материнства і названого чоловіка. Медичний результат за картою не визначається."
START=re.compile(r"^\s*чи\s+(?:я\s+)?завагітнію(?:\s+я)?\b",re.I)
PERSON=re.compile(r"^[А-ЯІЇЄҐ][а-яіїєґ’'\-]+(?:\s+[А-ЯІЇЄҐ][а-яіїєґ’'\-]+)?$")
GENERIC={"партнера","чоловіка","мого партнера","мого чоловіка"}
ROLES=(("SUBJECT",1),("CHILDBEARING_TOPIC",5),("QUESTION_REFERENCED_PARTNER",7))
PAIRS=(("SUBJECT_CHILDBEARING",1,5),("SUBJECT_PARTNER",1,7),("CHILDBEARING_PARTNER",5,7))
def explicit_person(question):
    if not isinstance(question,str) or not START.match(question) or re.search(r"[;\n]|\?\s*\S|\b(?:і|й|та|або)\s+чи\b",question,re.I):return None
    parts=re.split(r"\s+від\s+",question.strip().rstrip("?").strip(),flags=re.I)
    if len(parts)!=2:return None
    name=parts[1].strip()
    if name.casefold() in GENERIC or PERSON.fullmatch(name):return name
    return None

def eligible(a,request,m):
    from .manual_semantic_context_v1 import restricted_codes
    q=getattr(request,"question",a.get("question"))
    if a.get("question")!=q or set(restricted_codes(q))!={"PREGNANCY_STATUS"}:return None
    name=explicit_person(q)
    if not name or (a.get("house_resolution") or {}).get("radical_house")!=5:return None
    md=getattr(request,"semantic_metadata",None) or {}
    if md.get("subject_mode",getattr(request,"subject_mode",None))!="SELF":return None
    form=md.get("subject_perspective") or getattr(request,"subject_perspective",None)
    if hasattr(form,"model_dump"):form=form.model_dump(mode="json")
    if not isinstance(form,dict) or not form.get("accepted") or not form.get("explicit") or form.get("subject_base_house")!=1 or form.get("relationship") is not None:return None
    if form.get("questioner_perspective") not in {"CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"}:return None
    if m.get("judgment") is not None or m.get("terminal_authority") is not False:return None
    systems=m.get("systems") or {}
    if not systems:return None
    for branches in systems.values():
        if set(branches)!={"PRIMARY"}:return None
        b=branches["PRIMARY"];r=b.get("binding",{}).get("roles",{})
        if b.get("intent")!="STATE" or b.get("judgment") is not None or b.get("consultation_judgment") is not None:return None
        if [r.get(k,{}).get("radical_house") for k in ("subject","matter")]!=[1,5]:return None
    return name

def compute(a,request,m,views):
    name=eligible(a,request,m)
    if name is None:return None
    from horary_engine.dual_significators import resolve_doctrine_role_pair
    from horary_engine.dual_aspect_evidence import doctrine_aspect_geometry,doctrine_contact_inventory
    from horary_engine.modern_primary_context import sign,pair_reception,_checked_events
    epoch=views["REGIOMONTANUS"].jd_ut
    # One native ten-planet numerical scan. No EVENT evaluation or timing.
    try:
        inventory=doctrine_contact_inventory("MODERN_10",views["REGIOMONTANUS"],past_days=2.,future_days=35.)
        events=_checked_events(views["REGIOMONTANUS"],inventory)
        trunc=inventory["truncated_routes"]
        state="BOUNDED_NUMERICAL_SEARCH_NOT_EXHAUSTIVE"
        error=None
    except Exception as exc:
        events=[];trunc=[];state="NOT_EVALUATED_OR_INCOMPLETE"
        error=type(exc).__name__+": "+str(exc)[:240]
    out={"version":VERSION,"authority":"QUESTION_ROLE_HYPOTHESIS_AND_ASTRONOMICAL_GEOMETRY_ONLY",
        "partner_label":name,"partner_role":"QUESTION_REFERENCED_PARTNER_H7",
        "partner_relationship_verified":False,"paternity_verified":False,
        "prediction_scope":"MEDICAL_OUTCOME_NOT_EVALUATED",
        "terminal_authority":False,"judgment":None,"real_event_date":None,
        "epoch_jd":epoch,"search":{"status":state,"past_days":2,"future_days":35,"error":error},
        "systems":{}}
    def event_row(e):
        keys=("kind","planet","planet_a","planet_b","aspect_name","aspect_angle_deg","jd_ut","direction_before","direction_after","from_sign","to_sign")
        return {**{k:e[k] for k in keys if k in e},"days_from_chart":e["jd_ut"]-epoch}
    for system,ch in views.items():
        primary=m["systems"][system]["PRIMARY"]
        conditions=primary["conditions"]
        cusp_signs=tuple(sign(x) for x in ch.cusps)
        roles={}
        for label,h in ROLES:
            b=resolve_doctrine_role_pair("MODERN_10",cusp_signs,1,h)
            role=b["roles"]["matter"];p=role["planet"];c=conditions[p]
            roles[label]={**role,"longitude":ch.planets[p].longitude,
                "speed_longitude":ch.planets[p].speed_longitude,"occupied_house":c["occupied_house"],
                "sign":c["sign"],"motion":c["motion"],"dispositor":c["dispositor"],
                "dignity_context":deepcopy(c.get("dignity_context"))}
        pairs={}
        for label,h1,h2 in PAIRS:
            b=resolve_doctrine_role_pair("MODERN_10",cusp_signs,h1,h2)
            p,q=b["pair"]
            reception=pair_reception(conditions,p,q)
            geom=doctrine_aspect_geometry("MODERN_10",ch,p,q) if p!=q else None
            matches=[event_row(e) for e in events if e["kind"]=="ASPECT" and {e["planet_a"],e["planet_b"]}=={p,q}] if p!=q else []
            stations=[event_row(e) for e in events if e["kind"] in {"STATION","INGRESS"} and e["planet"] in {p,q}]
            incomplete=state=="NOT_EVALUATED_OR_INCOMPLETE" or any(set(route)&{p,q} for route in trunc)
            pairs[label]={"houses":[h1,h2],"pair":[p,q],"reception":reception,"geometry":geom,
                "search_status":"SHARED_RULER_NOT_INDEPENDENT" if p==q else "NOT_EVALUATED_OR_INCOMPLETE" if incomplete else state,
                "exact_astronomical_contacts":matches,"motion_and_ingress_events":stations,
                "perfection":None,"event_prediction":None}
        out["systems"][system]={"roles":roles,"pairs":pairs}
    return out

RULES=(
    "\nNAMED_PARTNER_GEOMETRY_V1. Treat H7 only as the question-referenced partner role, not verified relationship, fertility or paternity. "
    "Explain the three distinct pair contexts from NAMED_PARTNER_CONTEXT: subject–childbearing, subject–named partner, childbearing–named partner. "
    "The first pair is NOT the couple; mutual domicile of its rulers cannot imply affection or consent of the named man. "
    "Describe the actual computed reception and geometry, and the bounded astronomical contact search. An exact aspect, station, or empty search is not an event forecast. "
    "Do not give a pregnancy prediction, probability, pregnancy timing, or infer the man's real feelings, intentions, consent, fertility or paternity. "
    "The medical outcome was not evaluated; do not describe the absence of a medical judgment as contradictory chart evidence. "
    "Keep the adopted status and fixed client statement. Use this evidence only for descriptive technical context; no new outcome vote."
)
