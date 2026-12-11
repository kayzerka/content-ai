"""Archive-safe universal role graph bridge; one native inventory per epoch."""
import copy,json
from contextlib import contextmanager
from contextvars import ContextVar
from horary_engine import modern_universal_role_graph_v1 as native
from horary_engine.dual_aspect_evidence import doctrine_contact_inventory as _native_inventory
FID="PARAM:MODERN_EXPERT:UNIVERSAL_ROLE_GRAPH_V1"
AFID="PARAM:MODERN_EXPERT:ADVISABILITY_JUDGMENT_V1"
J="PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT"
_CACHE=ContextVar("horar_universal_inventory_v1",default=None)

@contextmanager
def calculation_scope():
    if _CACHE.get() is not None:
        yield
        return
    token=_CACHE.set({})
    try:yield
    finally:_CACHE.reset(token)

def _key(model,chart):
    return (model,chart.jd_ut,chart.latitude,chart.longitude,
        tuple((p,x.longitude,x.latitude,x.distance,x.speed_longitude) for p,x in sorted(chart.planets.items())))

def inventory_for(model,chart,*args,**kwargs):
    if args or kwargs:return _native_inventory(model,chart,*args,**kwargs)
    cache=_CACHE.get()
    key=_key(model,chart)
    if cache is not None and key in cache:return cache[key]
    from horary_engine.ephemeris_runtime import configure_ephemeris
    configure_ephemeris()
    inv=_native_inventory(model,chart)
    if cache is not None:cache[key]=inv
    return inv

def _graph(a,m):
    plan=native.plan_from_archive(a,m)
    if plan is None:return None
    from .modern_primary_bridge import chart_views
    views=chart_views(a);ch=views["REGIOMONTANUS"]
    inv=(_CACHE.get() or {}).get(_key("MODERN_10",ch))
    if inv is None and native.needs_inventory(m,plan,views):inv=inventory_for("MODERN_10",ch)
    graph=native.build(a,m,plan,views,inv)
    return native.validate(a,m,graph)

def attach(a,m):
    with calculation_scope():
        graph=_graph(a,m)
    if graph is None:return m
    return {**m,"universal_role_graph_v1":graph}

def evidence(a):
    m=((a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    old=m.get("universal_role_graph_v1")
    if old is not None:return {"snapshot_source":"ARCHIVED_NATIVE_UNIVERSAL_ROLE_GRAPH","graph":native.validate(a,m,old)}
    with calculation_scope():
        g=_graph(a,m)
    return {"snapshot_source":"DERIVED_AT_IMMUTABLE_ARCHIVE_EPOCH","graph":g} if g is not None else None

def enrich(p,a):
    if p is None:return p
    ev=evidence(a)
    if ev is None:return p
    p=copy.deepcopy(p);g=ev["graph"];view=native.compact(g)
    p["facts"][FID]={"snapshot_source":ev["snapshot_source"],**view}
    # All actual branch roles and decisive witnesses are explicitly cited;
    # no change to the established per-section or global event status.
    for k,ids in p["sections"].items():
        if k.startswith("BRANCH_") or k in ("ANSWER","ARGUMENTS","PRIORITY","SYNTHESIS","CLIENT_EXPLANATION"):
            if FID not in ids:ids.append(FID)
    advisory=p["facts"].get(AFID)
    s=g["primary"]["synthesis"]
    if advisory and s["intent"]=="ADVISABILITY" and s["mode"]=="JOINT_DECISION":
        from . import modern_advisability_bridge_v1 as a_bridge
        # Preserve the old primary role, then attach the integrated result
        # using the same evidence and actual joint decision policy.
        advisory["original_single_role_assessment"]={"primary":copy.deepcopy(advisory["primary"]),"systems":copy.deepcopy(advisory["systems"])}
        advisory["systems"]={sys:native.effective_advisory(j,g,sys) for sys,j in advisory["systems"].items()}
        advisory["primary"]=advisory["systems"]["REGIOMONTANUS"]
        p["facts"][J]["advisability_status"]=s["status"]
        p["facts"][J]["meaning"]="integrated symbolic role-graph decision assessment; no empirical outcome or practical advice"
        p["answer"]=a_bridge.answer(advisory["primary"])
        cp=advisory.get("consultation_plan_v12")
        if cp is not None:
            cp["universal_role_graph"]={"source":ev["snapshot_source"],"roles":view["branches"],"synthesis":view["synthesis"]}
    return p

def policy(p):
    ev=p.get("facts",{}).get(FID)
    if not ev:return ""
    return (
        "\nMODERN_UNIVERSAL_ROLE_GRAPH_V1: this fact is the native role-graph assessment of the actual question. "
        "Do not reduce several explicit matters or participating owners to a single convenient ruler. "
        "Explain the verified role and actual table/geometry for each material branch, then connect it to that branch's adopted judgment. "
        "For JOINT_DECISION cover every material component (including additional policy-bound roles), and use the exact integrated advisory direction, not the original single-role status. "
        "For INDEPENDENT preserve separate conclusions; do not manufacture a global answer. "
        "For EVENT use only the established native event/combined-event policy; do not promote contextual or raw astronomical evidence to a new outcome. "
        "For COMPARISON use only the evaluated criterion and actual result; shared rulers do not distinguish alternatives. "
        "For BENEFIT_HARM preserve the verified direction, not a fabricated causal effect. "
        "Explain material favorable and unfavorable factors, unknowns, and relevant actual contacts. "
        "Dispositors, occupants, cross-role geometry and lunar context are not extra decisive votes. "
        "Network-context search scope is separate from the actual branch contact search; do not call a completed branch search unperformed because a cross-role search was not repeated. "
        "The same physical contact or dignity witness is one piece of evidence even if it serves several roles. "
        "Do not infer a real event, financial decision, diagnosis, motive, date or guarantee. "
        "Short client answer: requested matter and time, actual direction and concrete reason or uncertainty, ordinary Ukrainian. "
        "Preserve all protected medical and existing independent review requirements. "
        "\nVerified role graph: "+json.dumps(ev,ensure_ascii=False))

def validate(p,d):
    ev=p.get("facts",{}).get(FID)
    if ev is None:return d
    if ev["plan"]["aggregate"]!="JOINT_DECISION":return d
    # Require each material role ruler to be discussed, not a particular
    # canned sentence. The independent reviewer verifies the meaning.
    from . import modern_advisability_bridge_v1 as adv
    import re
    rows={r["section"]:r["text"] for r in d["paragraphs"]}
    text=" ".join(t for k,t in rows.items() if k.startswith("BRANCH_") or k in ("ARGUMENTS","SYNTHESIS")).casefold()
    for b in ev["branches"].values():
        if not re.search(adv.PLANET_UK[b["pair"][1]],text):
            raise ValueError("Role graph: missing material ruler for "+b["spec"]["label"])
    return d

def summary_context(p):
    ev=p.get("facts",{}).get(FID)
    if ev is None:return ""
    plan=ev["plan"]
    core={"question":plan["question"],"intent":plan["intent"],"aggregate":plan["aggregate"],
        "branches":{k:{"label":x["spec"]["label"],"status":x["status"]} for k,x in ev["branches"].items()},
        "synthesis":ev["synthesis"]}
    return ("\nMODERN_UNIVERSAL_ROLE_GRAPH_V1 FINAL CLIENT: use the actual role-graph synthesis or distinct branch conclusions, "
        "not a generic single-branch answer. State the real question and symbolic direction, decisive role-specific reason or uncertainty; "
        "do not add practical advice, fabricated factual causes, technical terms, or new predictions. "
        "Final client limit 270 characters. Relevant combined evidence: "+json.dumps(core,ensure_ascii=False))

def present(result):
    ev=(result.get("expert_evidence") or {}).get("facts",{}).get(FID)
    if ev is None:return result
    return {**result,"universal_role_graph":{"version":native.VERSION,"source":ev["snapshot_source"],
        "plan":ev["plan"],"synthesis":ev["synthesis"]}}

# HORAR_MANUAL_INTENT_ROLE_BINDING_V1
_manual_intent_previous_policy=policy
def policy(p):
    text=_manual_intent_previous_policy(p)
    ev=p.get("facts",{}).get(FID) or {}
    if ev.get("plan",{}).get("manual_intent_role_binding"):
        text+=(
            "\nMANUAL_INTENT_ROLE_BINDING_V1: the operator selected the houses; do not infer a verified event proposition from that selection. "
            "Use the actual separate question intent and the native role graph. "
            "A manual EVENT contact assessment is local symbolic contact context, never a globally adopted event judgment. "
            "Do not replace an ADVISABILITY judgment with event likelihood, or an unknown intent with EVENT. "
            "Keep manually selected houses and supplemental policy roles distinct; do not claim the AI recommended or certified them.")
    return text


# HORAR_BENEFIT_HARM_MOMENT_V1
_previous_benefit_attach_v1=attach
_previous_benefit_enrich_v1=enrich
_previous_benefit_policy_v1=policy
_previous_benefit_summary_v1=summary_context
def attach(a,m):
    from . import modern_benefit_harm_bridge_v1 as benefit
    with calculation_scope():
        return _previous_benefit_attach_v1(a,benefit.attach(a,m))
def enrich(p,a):
    from . import modern_benefit_harm_bridge_v1 as benefit
    return benefit.enrich(_previous_benefit_enrich_v1(p,a),a)
def policy(p):
    from . import modern_benefit_harm_bridge_v1 as benefit
    return _previous_benefit_policy_v1(p)+benefit.policy(p)
def summary_context(p):
    from . import modern_benefit_harm_bridge_v1 as benefit
    return _previous_benefit_summary_v1(p)+benefit.policy(p)


# HORAR_ADVISABILITY_AFFETICS_V2
_previous_attach_advisory_affetics_v2=attach
_previous_policy_advisory_affetics_v2=policy
_previous_summary_advisory_affetics_v2=summary_context

def _augment_single_advisability_v2(a,m):
    from . import modern_advisability_bridge_v1 as advisory
    from horary_engine.modern_advisability_affetics_v2 import KEY,VERSION,augment
    from .manual_semantic_context_v1 import restricted_codes
    if not advisory.eligible(a,m) or restricted_codes(a.get("question","")):return m
    plan=native.plan_from_archive(a,m)
    if not plan or plan["aggregate"]!="SINGLE":return m
    old=m.get("advisability_judgment")
    if not old or old.get(KEY):return m
    geos=a["doctrine_comparison"]["profile_evidence_v31"]["systems"];epoch=a["chart"]["jd_ut"]
    tab=geos["REGIOMONTANUS"].get("native_affetics_v6") or {}
    if tab.get("epoch_jd")!=epoch or tab.get("sect") not in ("DAY","NIGHT"):return m
    sect=tab["sect"]
    out=copy.deepcopy(m);packet=out["advisability_judgment"]
    if set(packet["systems"])!=set(out["systems"]) or packet["primary"]!=packet["systems"]["REGIOMONTANUS"]:raise ValueError("Original advisory systems mismatch")
    for s,j in list(packet["systems"].items()):
        b=out["systems"][s]["PRIMARY"]
        if b.get("advisability_judgment")!=j:raise ValueError("Original advisory branch mismatch")
        updated=augment(b,geos[s],epoch,sect,j)
        packet["systems"][s]=updated;b["advisability_judgment"]=updated
    packet["primary"]=packet["systems"]["REGIOMONTANUS"];packet[KEY]=VERSION
    return out

def attach(a,m):
    with calculation_scope():
        return _previous_attach_advisory_affetics_v2(a,_augment_single_advisability_v2(a,m))

def _affetics_advisory_policy_v2(p):
    from . import modern_advisability_bridge_v1 as advisory
    from horary_engine.modern_advisability_affetics_v2 import KEY
    j=((p.get("facts") or {}).get(advisory.FID) or {}).get("primary") or {}
    if KEY not in j:return ""
    return ("\nMODERN_ADVISABILITY_AFFETICS_V2: preserve the actual native "+j["status"]+
        " direction. Configured minor dignities of actual principals are capacity witnesses; a role-linked Moon qualifies the independent principal evidence. "
        "These specifically admitted witnesses must not be discarded as incidental factors. They are not independent event votes and do not establish factual profit, loss or a practical decision. "
        "Explain the actual supporting factor and actual caution in plain Ukrainian. Preserve the existing author alternatives and the non-event intent.")

def policy(p):
    return _previous_policy_advisory_affetics_v2(p)+_affetics_advisory_policy_v2(p)

def summary_context(p):
    return _previous_summary_advisory_affetics_v2(p)+_affetics_advisory_policy_v2(p)


# HORAR_CANONICAL_EVIDENCE_V3
_previous_canonical_enrich_v3=enrich
_previous_canonical_policy_v3=policy
_previous_canonical_summary_context_v3=summary_context
_previous_canonical_present_v3=present

def attach(a,m):
    from . import modern_evidence_core_bridge_v3 as canonical
    # This is the original V1 role-graph builder, before the two special
    # BENEFIT_HARM / ADVISABILITY overlays. They remain readable archive
    # policies but no longer determine direction on new calculations.
    with calculation_scope():
        old=_previous_benefit_attach_v1(a,m)
        return canonical.attach(a,old)

def enrich(p,a):
    from . import modern_evidence_core_bridge_v3 as canonical
    return canonical.enrich(_previous_canonical_enrich_v3(p,a),a)

def policy(p):
    from . import modern_evidence_core_bridge_v3 as canonical
    return _previous_canonical_policy_v3(p)+canonical.policy(p)

def summary_context(p):
    from . import modern_evidence_core_bridge_v3 as canonical
    return _previous_canonical_summary_context_v3(p)+canonical.policy(p)

def present(result):
    from . import modern_evidence_core_bridge_v3 as canonical
    out=_previous_canonical_present_v3(result)
    ev=(out.get("expert_evidence") or {}).get("facts",{}).get(canonical.FID)
    if ev is not None:
        s=ev["systems"]["REGIOMONTANUS"]["synthesis"]
        out={**out,"canonical_decision_scope":ev["version"],"canonical_symbolic_status":s["status"]}
    return out
