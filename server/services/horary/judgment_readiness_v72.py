"""V72: universal coverage/readiness gate over an immutable HORAR result.

The historical/astronomical result and the availability of its implementation
are different contracts. No astrology is inferred here, no new terminal rule,
no automatic NO, no AI calls, no edits to an archived analysis.
"""
from collections.abc import Mapping
from typing import get_args, Literal

VERSION="HORAR_JUDGMENT_READINESS_V72"
TERMINAL=frozenset(("YES","NO","MIXED","CONDITIONAL"))
UNRESOLVED=frozenset(("INDETERMINATE","NOT_EVALUABLE","CANNOT_DETERMINE","UNRESOLVED"))
NON_EVENT=frozenset(("ADVISABILITY","BENEFIT_HARM","QUALITY","COMPARISON","STATE","OTHER"))
# These are IMPLEMENTATION PROFILES, not new author rules or house assignments.
# Generic evaluator (C9B7F) consumes two booleans. EXAM_PASS alone has an
# extra co-significator branch there. The adapter has separate public-event
# and payment paths. Never describe a generic matrix as complete doctrine.
PROFILES={
    "EVENT_OCCURRENCE":"GENERIC_EVENT_MATRIX",
    "ACQUISITION":"GENERIC_EVENT_MATRIX",
    "SUCCESS_OF_ACTION":"GENERIC_EVENT_MATRIX",
    "PROFIT_OR_GAIN":"GENERIC_MATRIX_WITH_FINANCIAL_POLICY_GAP",
    "LOSS_OR_DAMAGE":"GENERIC_MATRIX_WITH_EVENT_POLARITY_GAP",
    "RELATIONSHIP_UNION":"GENERIC_MATRIX_WITH_RELATIONSHIP_SCOPE_GAP",
    "RECOVERY":"GENERIC_MATRIX_WITH_RECOVERY_SCOPE_GAP",
    "EXAM_PASS":"SPECIALIZED_EXAM_SUBSET",
    "COMPANY_PAYMENT":"SPECIALIZED_PAYMENT_SUBSET",
    "WAR_STATE_INVOLVEMENT":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "FOREIGN_ATTACK_ON_COUNTRY":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "COUNTRY_ATTACKS_COUNTRY":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "WAR_ON_TERRITORY":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "CIVIL_WAR_IN_COUNTRY":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "WAR_START":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "ARMED_CONTACT_BETWEEN_SIDES":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
    "WAR_END":"SPECIALIZED_PUBLIC_EVENT_SUBSET",
}
EXPLICIT_CODE_GAPS=frozenset((
    "EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED","JUDGMENT_DOCTRINE_MISSING",
    "EVENT_SPECIFIC_PERFECTION_DOCTRINE_UNRESOLVED",
    "DEATH_SPECIFIC_PERFECTION_PAIR_UNRESOLVED","HOUSE_ASSIGNMENT_REQUIRES_PROFIT_HOUSE",
))
EXPLICIT_INPUT_GAPS=frozenset(("COMPANY_PAYMENT_RELATIONSHIP_UNRESOLVED",))
PLANS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")

def _d(value):
    return value if isinstance(value,Mapping) else {}
def _seq(value):
    return value if isinstance(value,(list,tuple)) else ()
def _strings(value):
    return [v for v in _seq(value) if isinstance(v,str)]
def _codes(*values):
    return list(dict.fromkeys(x for value in values for x in _strings(value)))
def _pick(v,*keys):
    return {k:v[k] for k in keys if k in v}

def profile_for(proposition, intent):
    if intent in NON_EVENT:return "NON_EVENT_POLICY_NOT_CERTIFIED"
    return PROFILES.get(proposition,"UNKNOWN_PROPOSITION_POLICY")

def _semantic_graph(a):
    # Read only actual typed records, never infer intent from question words.
    # Older immutable archives may not retain a semantic graph. Explicitly
    # report missing graph rather than guessing EVENT.
    md=_d(a.get("semantic_metadata"))
    rec=_d(md.get("house_assistant"))
    # The current browser stores the signed recommendation under this key.
    # This is diagnostic only: a raw graph cannot grant rule authority.
    signed=_d(rec.get("semantic_graph"))
    for v in (signed.get("graph"),md.get("semantic_graph_v3"),md.get("semantic_graph"),
              md.get("question_graph"),_d(a.get("house_selection_provenance")).get("semantic_graph"),
              _d(a.get("proposition")).get("semantic_graph")):
        v=_d(v)
        if isinstance(v.get("graph"),Mapping):v=v["graph"]
        if v.get("schema_version")=="HORAR_SEMANTIC_QUESTION_GRAPH_V3":
            return v
    return {}

def _author_reports(a,proposition):
    terminal=_d(_d(_d(a.get("doctrine_comparison")).get("author_integration_v55")).get("author_terminal_v63"))
    out={}
    for name in ("lilly","frawley"):
        row=_d(_d(terminal.get("results")).get(name))
        if not row:
            out[name]={"status":"NOT_REQUESTED_OR_NOT_AVAILABLE","coverage":"NOT_EVALUATED"}
            continue
        scope=row.get("scope_satisfied") is True
        status=row.get("historical_judgment")
        reasons=_strings(row.get("unresolved"))
        blockers={}
        for family in ("primary","indirect","moon"):
            for route in _seq(row.get(family)):
                route=_d(route)
                for code in _strings(route.get("blockers")):
                    blockers[code]=blockers.get(code,0)+1
        if status in TERMINAL and scope:
            state="RESULT_WITHIN_RESTRICTED_AUTHOR_RULES"
        elif not scope:
            if proposition not in ("EVENT_OCCURRENCE","RELATIONSHIP_UNION"):
                state="AUTHOR_PROPOSITION_POLICY_GAP"
            else:
                state="AUTHOR_SCOPE_UNCONFIRMED_OR_UNSUPPORTED"
        else:
            state="AUTHOR_ROUTE_UNRESOLVED_PARTIAL_COVERAGE"
        out[name]={"status":status,"coverage":state,"scope_satisfied":scope,
            "source":row.get("source"),"unresolved":reasons,
            "admitted_routes":len(_seq(row.get("admitted_routes"))),
            "route_blocker_counts":blockers,"complete_doctrine":False}
    return out

def _route_rows(a):
    perf=_d(a.get("perfection"))
    pom=_d(perf.get("perfection_of_matter"))
    result=[]
    for family,key in (("DIRECT","direct"),("TRANSLATION","translations"),("COLLECTION","collections")):
        candidates=[pom.get(key)] if key=="direct" else _seq(pom.get(key))
        for r in candidates:
            r=_d(r)
            if not r:continue
            result.append({"family":family,**_pick(r,"mechanism_id","status","required_event_ids",
                "passed_gates","failed_gates","unresolved_gates","blocker_event_ids"),
                "context":_pick(_d(r.get("provenance")),"status","translator","collector",
                                "translation_status","collection_status","upstream_status")})
    return pom,result

def _planets(a):
    chart=_d(a.get("chart"))
    planets=_d(chart.get("planets"))
    return {p:_pick(_d(planets[p]),"longitude","latitude","speed_longitude","speed_latitude")
            for p in PLANS if p in planets}

def _primary(a):
    sig=_d(a.get("significators"))
    return {r:_pick(_d(sig.get(r)),"planet","role","radical_house","cusp_sign","basis")
            for r in ("querent","quesited","moon")}

def evaluate(analysis):
    """Classify an archived analysis; fail closed for absent/unknown evidence.

    No rule path currently declares exhaustive coverage. A lack of certified
    routes cannot therefore be certified as 'true chart indeterminacy'.
    Conflicting *verified* positive and negative testimonies are explicitly
    distinguished from absence of a terminal rule.
    """
    if hasattr(analysis,"model_dump"):
        analysis=analysis.model_dump(mode="json")
    a=_d(analysis)
    chart=_d(a.get("chart"))
    house=_d(a.get("house_resolution"))
    final=_d(a.get("final_judgment"))
    graph=_semantic_graph(a)
    prop=a.get("proposition_type") or final.get("proposition_type")
    intent=graph.get("question_intent")
    matter=graph.get("matter_code")
    timing=a.get("timing_intent") or graph.get("timing_intent")
    policy=profile_for(prop,intent)
    c75=_d(_d(a.get("semantic_metadata")).get("semantic_contract_v75"))
    codes=_codes(final.get("reason_codes"))
    if c75.get("status") in ("DERIVED_OWNER_SYMBOLIC_ONLY","NON_EVENT_SYMBOLIC_ONLY","LEGACY_PROPOSITION_CONFLICT","SEMANTIC_CONTRACT_UNRESOLVED"):
        codes=_codes(codes,[c75["status"]])
    pom,routes=_route_rows(a)
    primary=_primary(a)
    authors=_author_reports(a,prop)
    status=final.get("status")
    unresolved=[r for r in routes if r.get("status")=="NOT_EVALUABLE"]
    code_gaps=[]
    inputs=[]
    notes=[]
    if not prop and intent not in NON_EVENT:inputs.append("PROPOSITION_NOT_RECORDED")
    if c75.get("status") in ("SEMANTIC_CONTRACT_UNRESOLVED","LEGACY_PROPOSITION_CONFLICT"):
        inputs.append(c75["status"])
    if c75.get("status")=="DERIVED_OWNER_SYMBOLIC_ONLY":
        code_gaps.append("CANONICAL:OWNER_PAIR_TERMINAL_POLICY_UNCERTIFIED")
    if matter=="UNRESOLVED":inputs.append("MATTER_BINDING_UNRESOLVED")
    if matter=="NO_CERTIFIED_RULE":code_gaps.append("SEMANTIC:NO_CERTIFIED_MATTER_RULE")
    if graph.get("ambiguity"):inputs.append("SEMANTIC_AMBIGUITY_RECORDED")
    if not isinstance(house.get("radical_house"),int) or not 1<=house["radical_house"]<=12:
        inputs.append("HOUSE_BINDING_MISSING")
    subj=_d(a.get("subject_perspective"))
    if a.get("subject_mode")=="OTHER_PERSON" and not subj.get("accepted"):
        inputs.append("SUBJECT_OWNERSHIP_NOT_CONFIRMED")
    if not primary["querent"].get("planet") or not primary["quesited"].get("planet"):
        inputs.append("PRINCIPAL_SIGNIFICATORS_MISSING")
    if not graph:notes.append("SEMANTIC_GRAPH_NOT_RETAINED_IN_THIS_SNAPSHOT")
    if policy in ("NON_EVENT_POLICY_NOT_CERTIFIED","UNKNOWN_PROPOSITION_POLICY") or policy.endswith("_GAP"):
        code_gaps.append("CANONICAL:"+str(intent or prop or "UNKNOWN")+":"+policy)
    for code in codes:
        if code in EXPLICIT_CODE_GAPS:code_gaps.append("CANONICAL:"+code)
        if code in EXPLICIT_INPUT_GAPS:inputs.append(code)
    for name,r in authors.items():
        if r["coverage"]=="AUTHOR_PROPOSITION_POLICY_GAP":
            code_gaps.append(name.upper()+":"+str(prop)+":PROPOSITION_POLICY")
        elif r["coverage"]=="AUTHOR_SCOPE_UNCONFIRMED_OR_UNSUPPORTED":
            notes.append(name.upper()+":SCOPE_OR_MATTER_POLICY_UNRESOLVED")
        elif r["coverage"]=="AUTHOR_ROUTE_UNRESOLVED_PARTIAL_COVERAGE":
            notes.append(name.upper()+":ROUTE_ADMISSION_UNRESOLVED")
    if unresolved:notes.append("UNRESOLVED_ROUTE_GATES_PRESENT")
    if not pom:notes.append("PERFECTION_OF_MATTER_RECORD_UNAVAILABLE")
    chart_ok=(len(_seq(chart.get("cusps")))==12 and set(PLANS)<=set(_d(chart.get("planets"))))
    actual_conflict=(status=="MIXED" and "VERIFIED_PERFECTION_AND_INTERFERENCE" in codes)
    if a.get("doctrine_status")=="ERROR" or not chart_ok:
        readiness="CALCULATION_OR_DATA_ERROR"
    elif code_gaps:
        readiness="IMPLEMENTATION_LIMIT"
    elif inputs:
        readiness="INPUT_OR_BINDING_REQUIRED"
    elif actual_conflict:
        readiness="CONFLICTING_CERTIFIED_EVIDENCE"
    elif status in TERMINAL:
        readiness="RESULT_WITHIN_IMPLEMENTED_POLICY"
    else:
        readiness="UNRESOLVED_WITH_PARTIAL_COVERAGE"
        # This is deliberately not "CHART_INDETERMINATE": no exhaustive
        # proposition rule/route coverage proof exists in the archived schema.
    selected_incomplete=[n for n,r in authors.items() if r["coverage"] not in
        ("NOT_EVALUATED","RESULT_WITHIN_RESTRICTED_AUTHOR_RULES")]
    timing_record=_d(a.get("timing_answer"))
    timing_needed=bool(timing and timing!="NONE") or a.get("timing_requested") is True
    timing_unresolved=timing_needed and timing_record.get("status")!="TIMING_CERTIFIED"
    # Mixed/conditional and unresolved selected models require a practitioner
    # even if the primary matrix returned a finite label.
    manual=readiness!="RESULT_WITHIN_IMPLEMENTED_POLICY" or status in ("MIXED","CONDITIONAL") or bool(selected_incomplete) or timing_unresolved
    return {
        "version":VERSION,"readiness":readiness,"manual_review_required":manual,
        "proposition_type":prop,"question_intent":intent,"matter_code":matter,
        "implementation_profile":policy,"complete_doctrine_certified":False,
        "canonical_status":status,"canonical_reason_codes":codes,
        "conflicting_verified_evidence":actual_conflict,
        "implementation_gaps":list(dict.fromkeys(code_gaps)),"input_gaps":list(dict.fromkeys(inputs)),
        "notes":list(dict.fromkeys(notes)),
        "house_resolution":_pick(house,"radical_house","source","reference_house","turned_house_number"),
        "principal_significators":primary,"author_models":authors,
        "mechanism_status":pom.get("status"),"mechanism_routes":routes,
        "timing":{"requested":timing_needed,"status":timing_record.get("status"),
                  "needs_review":timing_unresolved},
        # Compact manual-review evidence from the exact archive only.
        "review_evidence":{"planets":_planets(a),"cusps":list(_seq(chart.get("cusps"))),
            "essential_conditions":a.get("essential_conditions"),
            "reception":a.get("reception"),"motion_conditions":a.get("motion_conditions"),
            "moon_last_next":a.get("next_moon_contact_evidence"),
            "moon_void_of_course":a.get("moon_void_of_course"),
            "judgment_evidence":list(_seq(final.get("evidence"))),
            "perfection_summary":a.get("perfection_summary")},
        "authority":"IMPLEMENTATION_READINESS_ONLY",
        "canonical_judgment_changed":False,"event_prediction_certified":False,
    }

def coverage_manifest():
    """Introspect installed contracts so future enum additions cannot silently
    appear as already implemented. No per-question or per-client branching."""
    from horary_engine.question_target import PropositionType
    from .semantic_graph_v3 import MatterCode,SemanticQuestionGraph
    from .models import HoraryAnalysisRequest
    def strings(t):
        if get_args(t):
            return [x for a in get_args(t) for x in ([a] if isinstance(a,str) else strings(a))]
        return []
    props=set(p.value for p in PropositionType)|set(strings(HoraryAnalysisRequest.model_fields["proposition_type"].annotation))|{"COMPANY_PAYMENT"}
    intents=set(strings(SemanticQuestionGraph.model_fields["question_intent"].annotation))
    return {"version":VERSION,"houses":list(range(1,13)),
        "matters":sorted(strings(MatterCode)),"intents":sorted(intents),
        "proposition_profiles":{p:profile_for(p,None) for p in sorted(props)},
        "unmapped_propositions":sorted(props-PROFILES.keys()),
        "non_event_profiles":{i:profile_for(None,i) for i in sorted(intents&NON_EVENT)},
        "complete_doctrine_certified":False}

# HORAR_CONTEXTUAL_JUDGMENT_V78
_evaluate_before_v78=evaluate
def evaluate(analysis):
    result=_evaluate_before_v78(analysis)
    raw=analysis.model_dump(mode="json") if hasattr(analysis,"model_dump") else analysis
    v=(_d(_d(raw).get("doctrine_comparison"))).get("contextual_judgment_v78")
    if v:
        result["contextual_v78"]={"status":v.get("status"),"scope":v.get("scope"),
            "models":{k:{"status":m["status"],"outcome":m.get("symbolic_outcome"),"reason":m["reason"]}
                      for k,m in v.get("models",{}).items()},
            "complete_doctrine":False}
        if v.get("complex"):
            result["contextual_v78"]["complex_synthesis"]=_d(v.get("synthesis"))
            result["contextual_v78"]["complex_timing"]=_d(v.get("timing"))
            result["contextual_v78"]["complex_branches"]=[
                {"id":row["binding"]["id"],"owner":row["binding"]["subject_house"],
                 "matter":row["binding"]["matter_house"],
                 "models":{k:{"status":m["status"],"outcome":m.get("symbolic_outcome"),"reason":m["reason"]}
                           for k,m in row["assessment"]["models"].items()}}
                for row in _d(_d(v.get("systems")).get("REGIOMONTANUS")).get("branches",[])]
    return result
