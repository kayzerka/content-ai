
"""MODERN_RELATIONSHIP_CLIENT_V1: typed semantic subtype, not house or outcome AI.
The qualifier travels in the already signed semantic graph. No invented
event, no new native perfection rule, no reinterpretation of archived verdicts.
"""
import copy,re
VERSION="MODERN_RELATIONSHIP_CLIENT_V1"
PREFIX="PARAM:MODERN_EXPERT:"
Q=PREFIX+"QUESTION";J=PREFIX+"PRIMARY_JUDGMENT"
TAG="REL_EVENT:"
SUBTYPES={
 "MARRIAGE":({"RELATIONSHIP","PARTNER"},7,"Укладення шлюбу"),
 "ROMANTIC_RECONCILIATION":({"RELATIONSHIP","PARTNER"},7,"Відновлення романтичних стосунків"),
 "FRIENDLY_RECONNECTION":({"FRIEND_OR_ALLY"},11,"Відновлення дружнього спілкування"),
 "MESSAGE_RECEIPT":({"SHORT_TRAVEL_OR_MESSAGE"},3,"Отримання повідомлення"),
 "OTHER_RELATIONSHIP_EVENT":({"RELATIONSHIP","PARTNER"},7,"Інша подія у стосунках"),
}
def subtype(g):
    if not isinstance(g,dict):return None
    tags=[q[len(TAG):] for q in (g.get("qualifiers") or []) if isinstance(q,str) and q.startswith(TAG)]
    if not tags:return None
    if len(tags)!=1 or tags[0] not in SUBTYPES:return "INVALID"
    t=tags[0];topics,_,_=SUBTYPES[t]
    if g.get("matter_code") not in topics or g.get("question_intent")!="EVENT" or g.get("ambiguity"):return "INVALID"
    return t
def check_binding(g,binding):
    t=subtype(g)
    if t=="INVALID":return False
    if t is None or binding is None:return True
    h=SUBTYPES[t][1];base=binding.get("base_house") or 1
    expected=(base+h-2)%12+1
    return binding.get("resulting_radical_house")==expected
def context(a,report,branch):
    if report.get("complex") or report.get("binding")!="VERIFIED" or branch.get("intent")!="EVENT":return None
    md=a.get("semantic_metadata") or {};rec=md.get("house_assistant") or {};env=rec.get("semantic_graph") or {}
    if env.get("source_question")!=a.get("question"):return None
    g=env.get("graph") or {};t=subtype(g)
    if t not in SUBTYPES:return None
    topics,h,label=SUBTYPES[t]
    if branch.get("matter_code") not in topics or branch.get("matter_code")!=g.get("matter_code"):return None
    if (branch["matter"]-branch["owner"])%12+1!=h:return None
    return {"version":VERSION,"event":t,"label":label,"subject_house":branch["owner"],
            "matter_house":branch["matter"],"relative_house":h,
            "source":"SIGNED_SEMANTIC_SUBTYPE","event_date_authority":False}
def native_scope(scope,ctx):
    # Existing marriage/union policy is not automatically transferred to
    # a different relationship event, including an untyped relationship.
    if scope=="RELATIONSHIP_UNION" and (not ctx or ctx.get("event")!="MARRIAGE"):
        return None
    return scope
def archived_context(a):
    m=((a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    r=((m.get("systems") or {}).get("REGIOMONTANUS") or {}).get("PRIMARY") or {}
    return copy.deepcopy(r.get("relationship_event_context"))
def add_client_section(p,a):
    if p is None:return None
    ctx=archived_context(a)
    if ctx:p["facts"][Q]["relationship_event_context"]=ctx
    # Both single-event and scoped packets use one reviewed client paragraph.
    # All existing technical evidence and the original ANSWER stay available.
    ids=[Q,J]
    for k in ("ARGUMENTS","ZODIAC","PRIORITY","SYNTHESIS","GEOMETRY","TIMING"):
        ids.extend(p["sections"].get(k,[]))
    for k,values in p["sections"].items():
        if k.startswith("BRANCH_"):ids.extend(values)
    ids=[i for i in dict.fromkeys(ids) if i in p["facts"]]
    p["sections"]["CLIENT_EXPLANATION"]=ids
    return p
# Programming vocabulary is excluded from the CLIENT presentation only.
# Do not impose astrology word bans on the technical Expert review.
CODE=re.compile(r"\b(?:AI|API|LLM|JSON|DeepSeek|Engine|provider|MODERN_10|TRADITIONAL_7|[A-Z]{3,}(?:_[A-Z0-9]+)+)\b|штучн(?:ий|ого|им)\s+інтелект|нейромереж|мовн(?:а|ої)\s+модел",re.I)
def validate_client(packet,draft):
    if "CLIENT_EXPLANATION" not in packet["sections"]:return draft
    row=next((x for x in draft["paragraphs"] if x["section"]=="CLIENT_EXPLANATION"),None)
    t=row.get("text","").strip() if row else ""
    if not 35<=len(t)<=270 or CODE.search(t):
        raise ValueError("CLIENT_EXPLANATION: plain Ukrainian, 35–270 characters, no software jargon")
    return draft
def writer_rules(packet):
    if "CLIENT_EXPLANATION" not in packet["sections"]:return ""
    ctx=packet["facts"].get(Q,{}).get("relationship_event_context")
    return (
      "\nMODERN_RELATIONSHIP_CLIENT_V1: CLIENT_EXPLANATION is the ONLY text delivered to the client and printed as the PDF explanation. "
      "Write 1–3 short natural Ukrainian sentences, total 35–270 characters. Directly address the actual requested event and its direction or uncertainty, then the most relevant reason or condition. "
      "Use ordinary language, no programming terminology, no internal statuses, no planet/house/aspect inventory, no duplication of the technical analysis. "
      "Do not give a new yes/no, fabricate intentions, dates, guarantees, or infer factual future outcomes from astrology. "
      "Say what the symbolic evidence supports, not what the client wants to hear. A message is not a reconciliation; a reconciliation is not a marriage; friendship is not romance. "
      "An unresolved direction is not a refusal. No positive or negative forecast beyond the adopted primary status. "
      "For manual role context distinguish provisional pair evidence from a confirmed outcome. For compound questions cover the core requested relationship without an invented global verdict. "
      "Keep all other sections technical and nonredundant: each paragraph adds a different interpretation, not a copy of the server table. "
      "ANSWER is preserved for audit, but do not merely copy it as CLIENT_EXPLANATION; give the brief reason if evidence permits. "
      +("Exact signed event: "+ctx["label"]+". " if ctx else ""))
def review_rules(packet):
    if "CLIENT_EXPLANATION" not in packet["sections"]:return ""
    return (
      "\nMODERN_RELATIONSHIP_CLIENT_V1: additionally review CLIENT_EXPLANATION for plain Ukrainian and direct relevance to the exact question, "
      "consistent with the adopted status and cited facts. Do not equate any contact, message, friendship or romantic reconciliation with marriage. "
      "No invented partner intention, actual outcome, date or unsupported certainty. Accept clear uncertainty when evidence is insufficient. "
      "Reject substantive errors only, not a stylistic synonym. Technical sections may contain grounded astrology terminology, client explanation should be accessible. "
      "Do not require the client paragraph to repeat a planet list, coordinate, or technical status.")
def unique_rows(rows):
    out=[];seen=set()
    for r in rows:
        t=r.get("text") if isinstance(r,dict) else None
        if not isinstance(t,str) or not t.strip():continue
        k=" ".join(t.split()).casefold()
        if k in seen:continue
        seen.add(k);out.append(copy.deepcopy(r))
    return out
def present(result):
    # Only an actually reviewed paragraph is admitted to the client view.
    if result.get("mode")!="AI_VALIDATED_PROSE" or result.get("expert_review")!={"accepted":True,"issues":[]}:return result
    p=result.get("expert_evidence") or {};d=result.get("expert_draft") or {}
    if "CLIENT_EXPLANATION" not in (p.get("sections") or {}):return result
    validate_client(p,d)
    r=next(x for x in d["paragraphs"] if x["section"]=="CLIENT_EXPLANATION")
    client={"text":r["text"].strip(),"fact_ids":list(r["fact_ids"]),"authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION"}
    # Preserve full prior output for technical auditing. Display the exact
    # server facts and technical prose once in a separately named section.
    technical=[]
    server=result.get("server_fact_paragraphs") or {}
    for row in d["paragraphs"]:
        k=row["section"]
        if k in ("CLIENT_EXPLANATION","ANSWER"):continue
        technical.extend(server.get(k,[]))
        technical.append({"text":row["text"],"fact_ids":row["fact_ids"],
                          "authority":"ARCHIVE_GROUNDED_SERVER" if k=="GEOMETRY" else "AI_REVIEWED_SYMBOLIC_INTERPRETATION"})
    technical=unique_rows(technical)
    out=dict(result)
    out["client_presentation_contract"]=VERSION
    out["client_answer"]=client["text"]
    out["client_explanation"]=client
    out["technical_expert_paragraphs"]=technical
    out["sections"]=[{"id":"synthesis","title":"Відповідь клієнту","authority":client["authority"],"paragraphs":[client]}]
    if technical:out["sections"].append({"id":"astrologer_context","title":"Технічне трактування для астролога","authority":"MIXED_GROUNDED_EVIDENCE","paragraphs":technical})
    return out

# HORAR_CONSULTATION_NARRATIVE_V1
_previous_consultation_present_v1=present
def present(result):
    from . import modern_consultation_narrative_v1 as narrative
    return narrative.project(_previous_consultation_present_v1(result))

# HORAR_TABLE_GRAPH_CONSULTATION_V7
_v7_present=present
def present(result):
    from . import modern_table_graph_consultation_v7 as v7
    return v7.project(_v7_present(result))

# HORAR_CONSULTATION_QUALITY_V8
_v8_previous_present=present
def present(result):
    from . import modern_consultation_quality_v8 as v8
    return v8.project(_v8_previous_present(result))

# HORAR_FINAL_CLIENT_SUMMARY_V10
_v10_previous_present=present
def present(result):
    from . import modern_final_client_summary_v10 as v10
    return v10.present(_v10_previous_present(result))

# HORAR_MODERN_ADVISABILITY_V1
_advisability_previous_present_v1=present
def present(result):
    from . import modern_advisability_bridge_v1 as advisory
    return advisory.present(_advisability_previous_present_v1(result))

# HORAR_ADVISORY_CLIENT_QUALITY_V12
_quality_previous_present_v12=present
def present(result):
    from . import modern_advisability_bridge_v1 as advisory
    out=_quality_previous_present_v12(result)
    if out.get("mode")!="AI_VALIDATED_PROSE" or out.get("expert_review")!={"accepted":True,"issues":[]}:return out
    ev=(out.get("expert_evidence") or {}).get("facts",{}).get(advisory.FID)
    if not ev or not ev.get("consultation_plan_v12"):return out
    # Keep point inventory in the immutable reviewed draft/audit, but not
    # the client-facing reasoning when no point contributes to this verdict.
    rows=out["expert_draft"]["paragraphs"]
    point=next((r["text"] for r in rows if r["section"]=="POINT_CONTEXT"),None)
    if not point:return out
    sections=[]
    for s in out.get("consultation_sections",[]):
        pars=[r for r in s.get("paragraphs",[]) if r.get("text")!=point]
        if pars:sections.append({**s,"paragraphs":pars})
    if not sections:return out
    return {**out,"consultation_sections":sections,"sections":sections,
        "technical_expert_paragraphs":[r for s in sections for r in s["paragraphs"]],
        "consultation_text":"\n\n".join(s["title"]+"\n"+"\n\n".join(r["text"] for r in s["paragraphs"]) for s in sections),
        "advisory_consultation_quality":"HORAR_ADVISORY_CLIENT_QUALITY_V12"}

# HORAR_STAGE_AWARE_EXPERT_V14
_v14_previous_validate_client=validate_client
def validate_client(packet,draft):
    from . import modern_unified_expert_v1 as u
    if not u.provisional_client_active_v14() or not u.provisional_eligible_v14(packet):
        return _v14_previous_validate_client(packet,draft)
    row=next((x for x in draft["paragraphs"] if x["section"]=="CLIENT_EXPLANATION"),None)
    t=row.get("text","").strip() if row else ""
    if not 35<=len(t)<=u.PROVISIONAL_CLIENT_LIMIT_V14 or CODE.search(t):
        raise ValueError("CLIENT_EXPLANATION: provisional plain Ukrainian, 35–600 characters, no software jargon")
    return draft

# HORAR_UNIVERSAL_ROLE_GRAPH_V1
_universal_previous_present=present
def present(result):
    from . import modern_universal_role_graph_bridge_v1 as graph
    return graph.present(_universal_previous_present(result))
