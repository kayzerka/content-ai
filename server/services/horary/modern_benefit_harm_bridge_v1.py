"""Archive-bound benefit assessment; calculation only, never on archive read."""
import copy
from horary_engine import modern_benefit_harm_v1 as native
from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS
FID="PARAM:MODERN_EXPERT:BENEFIT_HARM_V1"
J="PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT"

def eligible(a,m):
    md=a.get("semantic_metadata") or {};c=md.get("semantic_contract_v75") or {}
    rec=md.get("house_assistant") or {};env=rec.get("semantic_graph") or {};g=env.get("graph") or {}
    if (c.get("intent")!="BENEFIT_HARM" or c.get("status")!="NON_EVENT_SYMBOLIC_ONLY" or c.get("source")!="INTEGRITY_CHECKED_HOUSE_HYPOTHESIS"
        or env.get("source_question")!=a.get("question") or g.get("question_intent")!="BENEFIT_HARM"
        or g.get("ambiguity") or g.get("matter_code")!=c.get("matter_code")
        or c.get("matter_code") in SENSITIVE_MATTERS or c.get("matter_code") in (None,"DEATH","UNRESOLVED","NO_CERTIFIED_RULE")):return False
    if m.get("primary_model")!="MODERN_10" or m.get("terminal_authority") is not False or m.get("judgment") is not None:return False
    if (a.get("house_resolution") or {}).get("radical_house")!=c.get("matter_house"):return False
    from .manual_semantic_context_v1 import restricted_codes
    if restricted_codes(a.get("question","")):return False
    systems=m.get("systems") or {}
    if "REGIOMONTANUS" not in systems:return False
    for branches in systems.values():
        if set(branches)!={"PRIMARY"}:return False
        b=branches["PRIMARY"];r=b.get("binding",{}).get("roles",{})
        if b.get("intent")!="BENEFIT_HARM" or b.get("engine_id")!="MODERN_10" or (r.get("subject") or {}).get("radical_house")!=c.get("subject_house") or (r.get("matter") or {}).get("radical_house")!=c.get("matter_house"):return False
    return True

def attach(a,m):
    if not eligible(a,m):return m
    if m.get("benefit_harm_assessment") is not None:
        validate(a,m);return m
    from .modern_primary_bridge import chart_views
    from .modern_universal_role_graph_bridge_v1 import inventory_for
    views=chart_views(a);geos=a["doctrine_comparison"]["profile_evidence_v31"]["systems"];epoch=a["chart"]["jd_ut"]
    primary_table=geos["REGIOMONTANUS"].get("native_affetics_v6") or {}
    if primary_table.get("epoch_jd")!=epoch or primary_table.get("sect") not in ("DAY","NIGHT"):return m
    sect=primary_table["sect"]
    inv=inventory_for("MODERN_10",views["REGIOMONTANUS"])
    rows={s:native.assess(ch,m["systems"][s]["PRIMARY"],geos[s],sect,inv) for s,ch in views.items()}
    packet={"version":native.VERSION,"intent":"BENEFIT_HARM","primary_system":"REGIOMONTANUS","primary":rows["REGIOMONTANUS"],"systems":rows,"authority":native.AUTHORITY,"event_judgment":None,"terminal_authority":False,"real_world_recommendation":None,"real_event_date":None,"alternative_systems_are_votes":False}
    result={**m,"benefit_harm_assessment":packet}
    validate(a,result)
    return result

def validate(a,m):
    packet=m.get("benefit_harm_assessment")
    if packet is None:return None
    if not eligible(a,m) or packet.get("version")!=native.VERSION or packet.get("authority")!=native.AUTHORITY or packet.get("intent")!="BENEFIT_HARM" or packet.get("primary_system")!="REGIOMONTANUS" or packet.get("terminal_authority") is not False or packet.get("alternative_systems_are_votes") is not False or any(packet.get(k) is not None for k in ("event_judgment","real_world_recommendation","real_event_date")):raise ValueError("Benefit scope envelope")
    rows=packet["systems"];epoch=a["chart"]["jd_ut"];geos=a["doctrine_comparison"]["profile_evidence_v31"]["systems"]
    sect=geos["REGIOMONTANUS"]["native_affetics_v6"]["sect"]
    if set(rows)!=set(m["systems"]) or packet["primary"]!=rows["REGIOMONTANUS"]:raise ValueError("Benefit system identity")
    for s,j in rows.items():
        expected=native.assemble(m["systems"][s]["PRIMARY"],geos[s],epoch,sect,j["geometry"])
        if j!=expected:raise ValueError("Benefit witness mismatch "+s)
    return packet

def enrich(p,a):
    if p is None:return p
    m=(a.get("doctrine_comparison") or {}).get("contextual_judgment_v78",{}).get("modern_primary") or {}
    packet=validate(a,m)
    if packet is None:return p
    p=copy.deepcopy(p);j=packet["primary"]
    p["facts"][FID]=copy.deepcopy(packet)
    p["facts"][J]["benefit_harm_status"]=j["status"]
    p["facts"][J]["meaning"]="separate native symbolic benefit/harm direction; no event judgment"
    p["answer"]=j["label_uk"]+" Це символічне трактування, не прогноз фактичного прибутку або користі."
    for section,ids in p["sections"].items():
        if section.startswith("BRANCH_") or section in ("ANSWER","ARGUMENTS","PRIORITY","SYNTHESIS","CLIENT_EXPLANATION"):
            if FID not in ids:ids.append(FID)
    return p

def policy(p):
    e=p.get("facts",{}).get(FID)
    if not e:return ""
    j=e["primary"]
    return ("\nBENEFIT_HARM: preserve the independent native "+j["status"]+" direction; do not substitute the global event INDETERMINATE status. "
        "Explain the specific support/cautions from this evidence. Role-linked lunar capacity is a qualification, not an event prediction. "
        "Configured dignity factors are application policy; no asserted author certification, no real-world financial recommendation, no guaranteed profit, no date. "
        "No absence-of-contact denial. Use plain Ukrainian and the actual question. Cite "+FID+".")
