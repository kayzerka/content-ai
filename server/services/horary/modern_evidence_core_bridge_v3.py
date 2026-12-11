"""Production bridge for canonical MODERN_10 evidence.
The old role graph and old intent reducers remain immutable audit inputs.
No new provider request, no production DB migration, no archive rewrite.
"""
import copy
from horary_engine import modern_evidence_core_v3 as core
from horary_engine.modern_advisability_v1 import _contacts,STATUS_LABELS
from .manual_semantic_context_v1 import restricted_codes
FID="PARAM:MODERN_EXPERT:CANONICAL_EVIDENCE_V3"
GRAPH="PARAM:MODERN_EXPERT:UNIVERSAL_ROLE_GRAPH_V1"
ADVISORY="PARAM:MODERN_EXPERT:ADVISABILITY_JUDGMENT_V1"
BENEFIT="PARAM:MODERN_EXPERT:BENEFIT_HARM_V1"
J="PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT"

def attach(a,m):
    g=m.get("universal_role_graph_v1")
    if g is None or restricted_codes(a.get("question","")):return m
    if m.get(core.KEY) is not None:
        checked(a,m);return m
    from .modern_primary_bridge import chart_views
    from .modern_universal_role_graph_bridge_v1 import inventory_for
    # All newly required contact searches share one native astronomy scan
    # and reuse the exact accepted chart, never the running clock.
    extra={}
    missing=[]
    for system,row in g["systems"].items():
        for bid,b in row["branches"].items():
            if b["intent"] in core.DECISION and core.geometry_for(m,system,bid,b) is None:
                missing.append((system,bid,b))
    if missing:
        views=chart_views(a)
        inv=inventory_for("MODERN_10",views["REGIOMONTANUS"])
        for s,bid,b in missing:
            conditions=next(iter(m["systems"][s].values()))["conditions"]
            n=m["systems"][s].get(bid) or {"binding":b["binding"],"conditions":conditions,"reception":b["reception"]}
            extra.setdefault(s,{})[bid]=_contacts(views[s],n,inv)
    packet=core.build(a,m,g,extra)
    core.verify_native_tables(a,packet)
    return {**m,core.KEY:packet}

def checked(a,m):
    packet=m.get(core.KEY)
    if packet is None:return None
    if restricted_codes(a.get("question","")):raise ValueError("Protected question cannot receive canonical directional policy")
    from horary_engine import modern_universal_role_graph_v1 as u
    g=m["universal_role_graph_v1"]
    u.validate(a,m,g)
    core.verify_native_tables(a,packet)
    return core.validate(a,m,g,packet)

def compact(packet):
    systems={}
    for s,row in packet["systems"].items():
        syn=core.display_synthesis(row)
        branches={}
        for bid,b in row["branches"].items():
            # Keep role-specific witnesses and complete contact chronology,
            # but avoid copying the full ten-planet registry into every prompt.
            rel=list(dict.fromkeys(b["pair"]+["Moon"]+[row["planets"][p]["dispositor"] for p in b["pair"]]))
            evidence_ids=list(dict.fromkeys(b["support_ids"]+b["caution_ids"]+b["unknown_ids"]+b["context_ids"]))
            contextual=[row["registry"][i] for i in evidence_ids if row["registry"][i]["kind"] in ("RECEPTION","FIXED_POINT","POINT_GEOMETRY")]
            branches[bid]={k:copy.deepcopy(b[k]) for k in ("spec","pair","status","reason","capacity_status","coverage","contact_status","support_ids","caution_ids","unknown_ids","event_judgment")}
            branches[bid].update(
                # IDs alone cannot explain an unresolved rule or a contextual
                # witness. Preserve every referenced native record, including
                # unknowns, without promoting it into supporting testimony.
                evidence={i:copy.deepcopy(row["registry"][i]) for i in evidence_ids},
                context_ids=copy.deepcopy(b["context_ids"]),
                support=core.witnesses(row,b["support_ids"]),cautions=core.witnesses(row,b["caution_ids"]),
                conditions={p:copy.deepcopy(row["planets"][p]) for p in rel},
                context=contextual,
                direct=copy.deepcopy(row["geometry"][bid].get("direct") or []),
                indirect_context=copy.deepcopy(b["indirect_context"]),
                lunar_context=copy.deepcopy(b["lunar_context"]))
        systems[s]={"synthesis":syn,"branches":branches}
    return {"version":core.VERSION,"authority":core.AUTHORITY,"epoch_jd":packet["epoch_jd"],"primary_system":"REGIOMONTANUS","systems":systems,
            "terminal_authority":False,"real_event_date":None,"real_world_recommendation":None,"alternative_systems_are_votes":False}

def summary(packet):
    # Projection used by the browser. Evidence identifiers and directional
    # witnesses are server-owned, not calculated in JavaScript.
    systems={}
    for s,row in packet["systems"].items():
        syn=core.display_synthesis(row)
        branches={k:{x:copy.deepcopy(b[x]) for x in ("pair","status","reason","capacity_status","coverage","contact_status","support_ids","caution_ids")} for k,b in row["branches"].items()}
        systems[s]={"synthesis":syn,"branches":branches}
    return {"version":core.VERSION,"epoch_jd":packet["epoch_jd"],"systems":systems,"primary_system":"REGIOMONTANUS"}

def apply_advisory(row,assessment):
    out=copy.deepcopy(row);s=assessment["synthesis"];status=s["status"]
    out.update(status=status,label_uk=STATUS_LABELS.get(status,core.LABELS.get(status,status)),
               support=copy.deepcopy(s["support"]),cautions=copy.deepcopy(s["cautions"]),canonical_scope=core.VERSION,
               rule=s["reason"],event_judgment=None)
    return out

def adapt_graph_synthesis(prior,canonical):
    """Preserve the complete V1 transport contract, not just its status.

    Only canonical directional fields supersede the archived synthesis.
    Event policy evidence remains the native event policy's evidence.
    An absent event judgment is a null value, never an omitted field.
    """
    required=("mode","intent","branch_statuses","status","support","cautions",
              "unresolved_branches","existing_policy_result","event_judgment",
              "real_event_date","real_world_recommendation","terminal_authority")
    if any(k not in prior for k in required):
        raise ValueError("Incomplete V1 graph synthesis contract")
    if canonical["intent"]!=prior["intent"] or canonical["mode"]!=prior["mode"]:
        raise ValueError("Canonical graph scope mismatch")
    if prior["terminal_authority"] is not False or prior["real_event_date"] is not None or prior["real_world_recommendation"] is not None:
        raise ValueError("Unexpected V1 graph authority")
    out=copy.deepcopy(prior)
    out.update(copy.deepcopy(canonical))
    # Keep the older event-specific fields required by V17/V18 even though
    # the canonical synthesis itself is not a new event judgment.
    out.update(event_judgment=copy.deepcopy(prior["event_judgment"]),
               real_event_date=None,real_world_recommendation=None,terminal_authority=False)
    if canonical["intent"]=="EVENT":
        for key in ("support","cautions","existing_policy_result"):
            out[key]=copy.deepcopy(prior[key])
    elif prior["event_judgment"] is not None:
        raise ValueError("Non-event graph contains event judgment")
    return out

def enrich(p,a):
    if p is None:return p
    m=((a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    packet=checked(a,m)
    if packet is None:return p
    p=copy.deepcopy(p);view=compact(packet);facts=p["facts"];facts[FID]=view
    primary=view["systems"]["REGIOMONTANUS"];s=primary["synthesis"];intent=s["intent"]
    # Preserve the event-only primary_status contract. Do not feed stale
    # alternative direction into the provider as the adopted verdict.
    facts[J]["canonical_status"]=s["status"];facts[J]["canonical_scope"]=core.VERSION
    if intent!="EVENT":facts[J]["meaning"]="canonical symbolic non-event assessment; event occurrence is not established"
    if GRAPH in facts:
        old=facts[GRAPH];old["prior_native_synthesis"]=copy.deepcopy(old["synthesis"])
        old["synthesis"]=adapt_graph_synthesis(old["synthesis"],s)
        for bid,b in primary["branches"].items():
            if bid in old["branches"]:
                old["branches"][bid].update(status=b["status"],support=b["support"],cautions=b["cautions"],direct_search_status=b["contact_status"])
        old["alternative_statuses"]={sys:r["synthesis"]["branch_statuses"] for sys,r in view["systems"].items() if sys!="REGIOMONTANUS"}
    # Replace the legacy EVENT-only contact caption in non-event branches
    # with the actual shared native search result, not a second AI inference.
    from . import modern_completion_v1 as completion
    current=(facts.get(completion.FID) or {}).get("primary_branches") or {}
    for i,(bid,original) in enumerate(current.items()):
        b=primary["branches"].get(bid)
        if b is None or b["spec"]["intent"]=="EVENT" or original.get("pair")!=b["pair"]:continue
        fid=completion.PREFIX+"SCOPED_BRANCH_"+str(i)
        scoped=facts.get(fid)
        if not isinstance(scoped,dict) or scoped.get("pair")!=b["pair"]:continue
        previous=(scoped.get("contact_scope") or {}).get("server_text")
        complete=b["contact_status"]=="BOUNDED_NATIVE_CONTACT_SEARCH"
        count=len(b["direct"]) if complete else None
        contact={"status":"BOUNDED_SEARCH" if complete else "NOT_EVALUATED_OR_INCOMPLETE",
                 "candidate_count":count,"search_kind":"CANONICAL_NATIVE_CONTACT_GEOMETRY_NOT_EVENT_PERFECTION",
                 "server_text":("Нативний обмежений пошук прямих контактів виконано: "+str(count)+" кандидат(ів). Це не доказ відсутності всіх аспектів." if complete else
                                "Нативний пошук контактів обмежений або неповний; відсутність аспекту не встановлено.")}
        for obj in (scoped,original):
            obj["contact_scope"]=copy.deepcopy(contact);obj["canonical_status"]=b["status"];obj["canonical_coverage"]=b["coverage"]
        for row in p.get("server",{}).get("BRANCH_"+str(i),[]):
            if previous:row["text"]=row["text"].replace(previous,contact["server_text"])
            marker=" Контекстне судження MODERN_10: "
            if marker not in row["text"]:row["text"]+=marker+core.LABELS.get(b["status"],b["status"])+"."
            if isinstance(row.get("fact_ids"),list) and FID not in row["fact_ids"]:row["fact_ids"].append(FID)
    if intent=="ADVISABILITY" and s["mode"] in ("SINGLE","JOINT_DECISION") and ADVISORY in facts:
        adv=facts[ADVISORY]
        adv["prior_native_status"]=(m.get("advisability_judgment") or {}).get("primary",{}).get("status")
        for sys,r in view["systems"].items():
            if sys in adv["systems"]:adv["systems"][sys]=apply_advisory(adv["systems"][sys],r)
        adv["primary"]=adv["systems"]["REGIOMONTANUS"]
        facts[J]["advisability_status"]=s["status"]
    if intent=="BENEFIT_HARM" and s["mode"]=="SINGLE":
        facts[J]["benefit_harm_status"]=s["status"]
        if BENEFIT in facts:
            # Old optional V1 packet is a transport view, not a second vote.
            old=facts[BENEFIT];old["prior_native_status"]=old["primary"]["status"]
            for sys,r in view["systems"].items():
                if sys in old["systems"]:old["systems"][sys]=apply_advisory(old["systems"][sys],r)
            old["primary"]=old["systems"]["REGIOMONTANUS"]
    if intent!="EVENT":
        p["answer"]=core.LABELS.get(s["status"],s["status"])+". Оцінка стосується символічних умов, а не підтвердженого фактичного результату."
    for section,ids in p["sections"].items():
        if section.startswith("BRANCH_") or section in ("ANSWER","ARGUMENTS","PRIORITY","SYNTHESIS","CLIENT_EXPLANATION"):
            if FID not in ids:ids.append(FID)
    return p

def policy(p):
    ev=p.get("facts",{}).get(FID)
    if ev is None:return ""
    primary=ev["systems"]["REGIOMONTANUS"];s=primary["synthesis"]
    compact_view={"synthesis":s,"branches":{k:{x:v[x] for x in ("spec","pair","status","reason","coverage","support","cautions","conditions","direct","lunar_context")} for k,v in primary["branches"].items()}}
    import json
    return ("\nCANONICAL MODERN_10 EVIDENCE V3 — adopted source of symbolic direction. "
        "Use this exact status and intent, not the prior native audit status or the event-only INDETERMINATE label for a non-event question. "
        "Explain the actual role-linked witnesses and their hierarchy: major debility of a principal outranks its minor dignity, a role-linked Moon qualifies principal capacity, "
        "not an independent event vote. Geometry, dispositors, occupants, indirect contacts, nodes, lots and angles are contextual unless an existing native event policy admits them. "
        "Do not count duplicate witnesses or alternative house systems as votes. Do not treat IMPLEMENTATION_LIMIT as insufficient evidence, or INPUT_UNRESOLVED as a negative verdict. "
        "For independent roles give separate conclusions. A state description is not a factual finding; comparison only uses its verified criterion. "
        "No real-world guarantee, medical outcome, financial recommendation or invented event/date. "
        "Use plain Ukrainian and the actual requested matter. Cite "+FID+". "
        "\nCanonical compact direction: "+json.dumps(compact_view,ensure_ascii=False))


# HORAR_CANONICAL_EXPERT_REPAIR_V19
_v19_previous_enrich=enrich
_v19_previous_policy=policy

def enrich(p,a):
    import re
    from . import modern_completion_v1 as completion
    p=_v19_previous_enrich(p,a)
    if p is None or FID not in p.get("facts",{}):return p
    if p["facts"][FID]["systems"]["REGIOMONTANUS"]["synthesis"]["intent"]=="EVENT":return p
    primary=p["facts"][FID]["systems"]["REGIOMONTANUS"]["branches"]
    current=(p["facts"].get(completion.FID) or {}).get("primary_branches") or {}
    for i,(bid,original) in enumerate(current.items()):
        b=primary.get(bid)
        scoped=p["facts"].get(completion.PREFIX+"SCOPED_BRANCH_"+str(i))
        if not b or b["spec"]["intent"]=="EVENT" or not isinstance(scoped,dict) or original.get("pair")!=b["pair"] or scoped.get("pair")!=b["pair"]:continue
        for row in (original,scoped):
            for name,old in row.get("planets",{}).items():
                c=b["conditions"].get(name)
                if c is None:continue
                if old["sign"]!=c["sign"] or old["occupied_house"]!=c["house"] or old["motion"]!=c["motion"]:raise ValueError("V19 native condition identity")
                old["modern_dignity"]=copy.deepcopy(c["own"])
                old["modern_unresolved"]=[k for k,v in c["own"].items() if v is None]
        for row in p.get("server",{}).get("BRANCH_"+str(i),[]):
            for name,c in b["conditions"].items():
                if name not in scoped.get("planets",{}):continue
                n=completion.NAMES[name];own=c["own"]
                active=", ".join(completion.DIGNITY_NAMES[k] for k,v in own.items() if v is True) or "немає підтверджених"
                unknown=", ".join(completion.DIGNITY_NAMES[k] for k,v in own.items() if v is None) or "немає"
                # Replace only the explicitly labelled stale dignity clause.
                # Preserve the separately labelled traditional reference.
                pattern=re.escape(n)+r": модернові встановлені гідності/слабкості — [^;]*; невизначені — [^;]*;"
                text=n+": модернові встановлені гідності/слабкості — "+active+"; невизначені — "+unknown+";"
                row["text"]=re.sub(pattern,lambda _:text,row["text"])
    return p

def policy(p):
    base=_v19_previous_policy(p)
    ev=p.get("facts",{}).get(FID)
    if ev is None:return base
    return base+(
        "\nHORAR_CANONICAL_EXPERT_REPAIR_V19. Before writing any paragraph, check each canonical witness's role and polarity. "
        "A planet occupying the first house is a ROLE LINK, not proof of positive capacity. "
        "If a Moon dignity witness is admitted as ROLE_LINKED_LUNAR_CAPACITY_CAUTION, explicitly explain its restraining symbolic meaning; "
        "do not call that condition strengthening, favorable, supportive or a positive vote merely because of its house, sign or other contextual factors. "
        "Distinguish a contextual lunar contact from the admitted directional witness. "
        "For POINT_CONTEXT, if that section is requested, explicitly address all categories required by the existing validator: "
        "lunar nodes (вузли), Lilith (Ліліт), angles (кути), and the lot if present. "
        "Treat them as audit context unless the verified native policy admits them. Do not invent contacts or outcomes. "
        "For a mixed direction explain BOTH actual supporting and actual adverse factors, including in the short client answer in everyday language. "
        "The old event-contact-only GEOMETRY row is not a second or contradictory judgment of benefit. "
        "If correcting a rejected paragraph, correct the exact review issue without changing the engine status or preserved sections. "
        "Keep all validators and independent review requirements.")


# HORAR_CANONICAL_ROUTE_COVERAGE_V21
_v21_previous_attach=attach
_v21_previous_enrich=enrich
_v21_previous_policy=policy

def attach(a,m):
    from horary_engine import modern_universal_role_graph_v1 as roles
    route=roles.route_contract_v21(a,m)
    if restricted_codes(a.get("question","")):
        return _v21_previous_attach(a,m)
    if route in ("UNKNOWN_ACCEPTED_SOURCE","INVALID_ACCEPTED_IDENTITY"):
        c=(a.get("semantic_metadata") or {}).get("semantic_contract_v75") or {}
        # Legacy projection fixtures without the accepted graph envelope are
        # outside this canonical validator; retain native evidence rather
        # than treating the projection boundary as a calculation failure.
        if route=="INVALID_ACCEPTED_IDENTITY" and c.get("source")=="INTEGRITY_CHECKED_HOUSE_HYPOTHESIS":
            return _v21_previous_attach(a,m)
        raise ValueError("CANONICAL_ROUTE_V21: "+route)
    if route=="VERIFIED_CONTRACT":
        if m.get("universal_role_graph_v1") is None:
            raise ValueError("CANONICAL_ROUTE_V21: VERIFIED_CONTRACT_WITHOUT_ROLE_GRAPH")
        result=_v21_previous_attach(a,m)
        if checked(a,result) is None:
            raise ValueError("CANONICAL_ROUTE_V21: VERIFIED_CONTRACT_WITHOUT_EVIDENCE")
        return result
    return _v21_previous_attach(a,m)

def enrich(p,a):
    p=_v21_previous_enrich(p,a)
    if p is None or FID not in p.get("facts",{}):return p
    # Carry the exact original qualifiers, not inferred dates or quantities.
    md=a.get("semantic_metadata") or {}
    graph=(((md.get("house_assistant") or {}).get("semantic_graph") or {}).get("graph") or {})
    contract=md.get("semantic_contract_v75") or {}
    ev=p["facts"][FID]
    ev["question_scope_v21"]={
        "question":a["question"],"qualifiers":copy.deepcopy(graph.get("qualifiers") or []),
        "event_description":graph.get("event_description"),"matter_description":graph.get("matter_description"),
        "timing_intent":graph.get("timing_intent"),"semantic_intent":contract.get("intent"),
        "quantity_or_deadline_certified":False}
    return p

def policy(p):
    base=_v21_previous_policy(p)
    ev=p.get("facts",{}).get(FID)
    if ev is None:return base
    import json
    s=ev["systems"]["REGIOMONTANUS"]["synthesis"]
    scope=ev.get("question_scope_v21") or {}
    return base+(
        "\nHORAR_CANONICAL_ROUTE_COVERAGE_V21. This is the same canonical evidence contract for every verified intent and role topology. "
        "Use the native V6 conditions for actual evaluated dignity factors, including triplicity, term and face; older major-only doctrine fields describe a narrower historical rule, not missing native V6 factors. "
        "For EVENT the native event_judgment is preserved: distinguish its admitted support from additional contextual geometry and do not turn capacity scores into event proof. "
        "Explicitly describe material lunar contacts with their actual phase, aspect, role and direction; do not call a contact the only favorable one if other verified favorable context exists. "
        "Do not deny an active minor dignity just because it is not an event exception; distinguish existence of a factor from admission into the judgment. "
        "AUTHORS prose uses 'основна модель', 'Ліллі' and 'Фроулі', never the internal protocol token MODERN_10 or other raw status codes. "
        "For every intent, give the client a specific answer to the actual question, including names, explicit amount, unit, frequency, period and alternatives where relevant. "
        "If a quantity, recurrence or deadline is not certified, explicitly distinguish the general symbolic direction from that unconfirmed quantitative or temporal condition; never infer a numerical outcome. "
        "A comparison uses its actual verified axis and separate options; an independent set of roles needs separate conclusions; an unbound input is not a negative answer. "
        "The independent reviewer must identify one genuine factual error or missing required interpretation per issue, not list correct claims as contradictions. "
        "Missing context is MISSING_REQUIRED_INTERPRETATION; CONTRADICTION requires an actual conflicting claim. Keep the existing independent review and no unreviewed output. "
        "Exact question scope (data): "+json.dumps(scope,ensure_ascii=False))


# HORAR_DYNAMIC_EVIDENCE_V22
_v22_previous_enrich=enrich
_v22_previous_policy=policy
def enrich(p,a):
    from . import modern_dynamic_evidence_bridge_v1 as dynamic
    p=_v22_previous_enrich(p,a)
    p=dynamic.enrich_medical(p,a)
    if p is None or FID not in p.get("facts",{}):return p
    ctx=dynamic.expert_context(a)
    if ctx is not None:p["facts"][FID][dynamic.KEY]=ctx
    return p
def policy(p):
    from . import modern_dynamic_evidence_bridge_v1 as dynamic
    return _v22_previous_policy(p)+dynamic.policy(p)+dynamic.medical_policy(p)

# HORAR_DECISION_COMPARISON_V80
_v80_previous_enrich=enrich
_v80_previous_policy=policy
DECISION_V80_FID="PARAM:MODERN_EXPERT:DECISION_COMPARISON_V80"
def enrich(p,a):
    p=_v80_previous_enrich(p,a)
    from .decision_comparison_v80 import KEY,scope_text
    c=(a.get("semantic_metadata") or {}).get("semantic_contract_v75") or {}
    d=(c.get("plan") or {}).get(KEY)
    if p is None or not isinstance(d,dict) or not scope_text(d):return p
    p=copy.deepcopy(p)
    p["facts"][DECISION_V80_FID]={"context":d,"text":scope_text(d),"terminal_authority":False}
    for section,ids in p.get("sections",{}).items():
        if section in ("ANSWER","ARGUMENTS","SYNTHESIS","CLIENT_EXPLANATION","PRIORITY") and isinstance(ids,list) and DECISION_V80_FID not in ids:ids.append(DECISION_V80_FID)
    return p
def policy(p):
    text=_v80_previous_policy(p)
    f=(p.get("facts") or {}).get(DECISION_V80_FID)
    if not f:return text
    import json
    return text+"\nDECISION COMPARISON V80: use the original alternative labels and verified scope. The H10 career context is shared, not two independent jobs. If actual offer is not confirmed, no employer income is bound. H2 and H8 in the contextual Lavoie analogy are resource contexts, not a computed wage comparison. Do not rank options by a different symbolic axis, state a financial winner, or claim a guaranteed real outcome. Keep author-specific methods separate. Explain the scope in ordinary Ukrainian and cite "+DECISION_V80_FID+".\n"+json.dumps(f,ensure_ascii=False)

# HORAR_FINANCIAL_COMPARISON_V80_R2
_before_finance_v80_r2_enrich=enrich
_before_finance_v80_r2_policy=policy
FINANCE_V80_R2_FID="PARAM:MODERN_EXPERT:FINANCIAL_COMPARISON_V80_R2"
def enrich(p,a):
    p=_before_finance_v80_r2_enrich(p,a)
    if p is None:return p
    from horary_engine import financial_comparison_v80_r2 as finance
    m=((a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    data=m.get(finance.KEY)
    if data is None:return p
    if data!=finance.build(a,m):raise ValueError("Unverified financial comparison")
    p=copy.deepcopy(p);p["facts"][FINANCE_V80_R2_FID]=data
    p["facts"][J]["financial_symbolic_status"]=data["status"]
    p["answer"]=finance.answer(data)
    for section,ids in p.get("sections",{}).items():
        if section in ("ANSWER","ARGUMENTS","PRIORITY","SYNTHESIS","CLIENT_EXPLANATION") and isinstance(ids,list) and FINANCE_V80_R2_FID not in ids:ids.insert(max(0,len(ids)-1),FINANCE_V80_R2_FID)
    return p
def policy(p):
    base=_before_finance_v80_r2_policy(p)
    d=(p.get("facts") or {}).get(FINANCE_V80_R2_FID)
    if d is None:return base
    import json
    return base+"\nFINANCIAL_COMPARISON_V80_R2 is the adopted dedicated financial CONTEXT result; the old generic criterion INPUT_UNRESOLVED is an audit of a different axis, not the client status. Explain actual current/offer role-linked exact contact evidence, separate unknowns and lack of contact from adverse geometry. A symbolic preference is only a comparison of the two resource contexts under an explicit project policy, never a financial prediction or recommendation to resign or accept. VOC_STOP overrides every direction. If no concrete offer, do not invent one. Cite "+FINANCE_V80_R2_FID+".\n"+json.dumps(d,ensure_ascii=False)

# HORAR_CAREER_LOCATION_SCOPE_V81
_V81_LIMIT_TEXT="Карту розраховано, але для цього питання необхідне правило оцінки події ще не реалізовано. Тому висновок про результат за цим розрахунком не сформовано."
def implementation_limit_text_v81(p):
    ev=(p.get("facts") or {}).get(FID) or {}
    syn=((ev.get("systems") or {}).get("REGIOMONTANUS") or {}).get("synthesis") or {}
    # Do not override the dedicated financial comparison or protected
    # descriptive modes, or a formed native judgment.
    if syn.get("status")!="IMPLEMENTATION_LIMIT":return None
    if (p.get("facts") or {}).get("PARAM:MODERN_EXPERT:FINANCIAL_COMPARISON_V80_R2"):return None
    if p.get("primary_status") not in (None,"INDETERMINATE"):return None
    return _V81_LIMIT_TEXT
_v81_previous_enrich=enrich
def enrich(p,a):
    p=_v81_previous_enrich(p,a)
    if not p:return p
    text=implementation_limit_text_v81(p)
    if not text:return p
    p=copy.deepcopy(p)
    p["answer"]=text
    p["facts"][J]["meaning"]="implementation limit: a required event rule was not evaluated; not insufficient astronomical testimony"
    p["facts"][J]["implementation_limit_client_text"]=text
    for section in ("ANSWER","CLIENT_EXPLANATION","ARGUMENTS","SYNTHESIS"):
        ids=p.get("sections",{}).get(section)
        if isinstance(ids,list) and FID not in ids:ids.insert(max(0,len(ids)-1),FID)
    return p
_v81_previous_policy=policy
def policy(p):
    base=_v81_previous_policy(p)
    if not implementation_limit_text_v81(p):return base
    return base+"\nIMPLEMENTATION_LIMIT V81: The engine did not evaluate a required rule. Do not equate this with a lack of chart testimonies, an adverse judgment, or absence of an event. Explain verified geometry separately from unevaluated rules. The client answer is the exact server-owned scope statement: "+_V81_LIMIT_TEXT

# HORAR_MANUAL_V21_BOUNDARY_V85_R5
from collections.abc import Mapping as _V85Mapping
_v85_previous_canonical_attach=attach

def _v85_object(x):
    return x if isinstance(x,_V85Mapping) else {}

def _v85_verify_manual_hypothesis(a,m):
    """Admit geometry only. Never promote manual house selection to graph authority."""
    from .models import SubjectPerspective
    from horary_engine.subject_perspective import resolve_subject_base
    md=_v85_object(a.get("semantic_metadata"))
    c=_v85_object(md.get("semantic_contract_v75"))
    if c.get("source")!="OPERATOR_SELECTED_HOUSE_HYPOTHESIS":return False
    def require(ok,label):
        if not ok:raise ValueError("CANONICAL_MANUAL_V85: "+label)
    from horary_engine import manual_intent_role_binding_v1 as manual
    require(manual.archived(a)==c,"INVALID_MANUAL_CONTRACT_REPLAY")
    intent=c.get("intent")
    require(c.get("version")=="HORAR_SEMANTIC_CONTRACT_V75" and
            c.get("status")==("MANUAL_EVENT_CONTACT_ONLY" if intent=="EVENT" else "NON_EVENT_SYMBOLIC_ONLY") and
            intent in ("STATE","EVENT","QUALITY","ADVISABILITY","BENEFIT_HARM","OTHER") and
            c.get("proposition") is None and c.get("event_judgment_authorized") is False and
            c.get("semantic_intent_verified") is False,"INVALID_MANUAL_CONTRACT")
    require(m.get("primary_model")=="MODERN_10" and m.get("terminal_authority") is False
            and m.get("judgment") is None and m.get("combined_judgment") is None,
            "INVALID_MANUAL_AUTHORITY")
    # A universal native role graph is not a certified event contract.
    # Its actual plan and contents are checked below.
    require(bool(a.get("question")),"MISSING_QUESTION")
    mc=_v85_object(m.get("manual_role_context"))
    require(mc.get("version")=="MODERN_MANUAL_HOUSE_CONTEXT_V1" and
            mc.get("source")=="OPERATOR_SELECTED_HOUSES" and
            mc.get("selection_source") in ("MANUAL","AI_RECOMMENDED_MODIFIED") and
            mc.get("event_judgment_authorized") is False and
            mc.get("semantic_intent_verified") is False,"INVALID_MANUAL_CONTEXT")
    owner,target=c.get("subject_house"),c.get("matter_house")
    require(type(owner) is int and 1<=owner<=12 and type(target) is int and 1<=target<=12 and
            (owner,target)==(mc.get("subject_house"),mc.get("matter_house")),"ROLE_MISMATCH")
    h=_v85_object(a.get("house_resolution"))
    require(h.get("radical_house")==target,"TARGET_MISMATCH")
    if h.get("source")=="TURNED":
        ref,n=h.get("reference_house"),h.get("turned_house_number")
        require(ref==owner and type(n) is int and 1<=n<=12 and (ref+n-2)%12+1==target,"TURNED_MISMATCH")
    else:
        require(h.get("source")=="RADICAL","UNKNOWN_HOUSE_SOURCE")
    mode=md.get("subject_mode","SELF")
    perspective=md.get("questioner_perspective")
    require(mode==mc.get("subject_mode") and perspective==mc.get("questioner_perspective") and
            perspective in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"),"IDENTITY_MISMATCH")
    f=md.get("subject_perspective")
    if mode=="OTHER_PERSON":
        form=SubjectPerspective.model_validate(f)
        require(form.accepted and form.explicit and bool(form.subject_name) and
                form.questioner_perspective==perspective and form.subject_base_house==owner and
                resolve_subject_base(form.relationship,form.subject_base_house)==owner,"SUBJECT_MISMATCH")
    elif mode=="SELF":
        require(owner==1,"SELF_OWNER_MISMATCH")
        if f is not None:
            form=SubjectPerspective.model_validate(f)
            require(form.accepted and form.explicit and form.relationship is None and
                    form.subject_base_house in (None,1) and form.questioner_perspective==perspective,
                    "SELF_SUBJECT_MISMATCH")
    else:
        require(False,"UNSUPPORTED_MANUAL_SUBJECT")
    systems=_v85_object(m.get("systems"))
    require(bool(systems.get("REGIOMONTANUS")),"MISSING_NATIVE_EVIDENCE")
    for system,rows in systems.items():
        branch=_v85_object(_v85_object(rows).get("PRIMARY"))
        rr=_v85_object(_v85_object(branch.get("binding")).get("roles"))
        require((_v85_object(rr.get("subject")).get("radical_house"),
                 _v85_object(rr.get("matter")).get("radical_house"))==(owner,target),
                "NATIVE_ROLE_MISMATCH:"+system)
    from horary_engine import modern_universal_role_graph_v1 as roles
    graph=m.get("universal_role_graph_v1")
    require(isinstance(graph,_V85Mapping),"MISSING_NATIVE_ROLE_GRAPH")
    # Use the installed deterministic validator, including archive identity,
    # registry, role binding, ephemeris and per-system witness verification.
    roles.validate(a,m,graph)
    plan=_v85_object(graph.get("plan"))
    specs=plan.get("branches") or []
    expected_intent=c.get("intent")
    require(plan.get("question")==a["question"] and plan.get("intent")==expected_intent and
            ((plan.get("aggregate")=="SINGLE" and len(specs)==1) or
             (expected_intent=="ADVISABILITY" and plan.get("aggregate")=="JOINT_DECISION" and 2<=len(specs)<=6)) and
            specs[0].get("id")=="PRIMARY" and specs[0].get("intent")==expected_intent and
            (specs[0].get("subject_house"),specs[0].get("matter_house"))==(owner,target),
            "MANUAL_GRAPH_PLAN_MISMATCH")
    require(graph.get("terminal_authority") is False and graph.get("real_event_date") is None
            and graph.get("real_world_recommendation") is None,"MANUAL_GRAPH_EVENT_AUTHORITY")
    for system,row in graph["systems"].items():
        require(row["epoch_jd"]==a["chart"]["jd_ut"],"MANUAL_GRAPH_EPOCH")
        require(all(b.get("event_judgment") is None for b in row["branches"].values()),
                "MANUAL_GRAPH_EVENT_JUDGMENT:"+system)
        syn=row["synthesis"]
        require(syn.get("event_judgment") is None and syn.get("terminal_authority") is False,
                "MANUAL_GRAPH_SYNTHESIS_AUTHORITY:"+system)
    return True

def _v85_check_manual_core(a,m):
    packet=checked(a,m)
    if packet is None:
        raise ValueError("CANONICAL_MANUAL_V85: MISSING_CANONICAL_EVIDENCE")
    if packet.get("terminal_authority") is not False or packet.get("real_event_date") is not None or packet.get("real_world_recommendation") is not None:
        raise ValueError("CANONICAL_MANUAL_V85: INVALID_CORE_AUTHORITY")
    for system,row in packet["systems"].items():
        syn=row["synthesis"]
        expected=(_v85_object(a.get("semantic_metadata")).get("semantic_contract_v75") or {}).get("intent")
        if syn.get("intent")!=expected or (expected=="STATE" and syn.get("status")!="DESCRIPTIVE") or (expected=="EVENT" and syn.get("status")=="DESCRIPTIVE") or any(
                b.get("event_judgment") is not None for b in row["branches"].values()):
            raise ValueError("CANONICAL_MANUAL_V85: INVALID_CORE_SCOPE:"+system)
    return packet

def attach(a,m):
    from horary_engine import modern_universal_role_graph_v1 as roles
    # Keep every existing V21 rule and specialized path intact. Only the
    # exact known rejection of this producer may be handled separately.
    route=roles.route_contract_v21(a,m)
    if route=="UNKNOWN_ACCEPTED_SOURCE" and _v85_verify_manual_hypothesis(a,m):
        # Continue through the established native canonical builder, not
        # through graph-admission checks meant for signed AI recommendations.
        # The native graph remains intact and every core witness is validated.
        result=_v21_previous_attach(a,m)
        _v85_check_manual_core(a,result)
        return result
    return _v85_previous_canonical_attach(a,m)
