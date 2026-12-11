
"""Bounded subject interpretation. AI chooses supported emphasis; server renders facts."""
from .interpretation_knowledge_v21 import render_context
from .explanation import GroundedFact

VERSION="HORAR_EVENT_INTERPRETATION_V22"
PREFIX="PARAM:EVENT_DOCTRINE_V22:"
SECTIONS=("LILLY","FRAWLEY","COMPARISON","TIMING")
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
ASPECTS={"CONJUNCTION":"з’єднання","SEXTILE":"секстиль","SQUARE":"квадрат","TRINE":"тригон","OPPOSITION":"опозиція"}
BARRIERS={"STATION":"станція","SOLAR_CONJUNCTION":"з’єднання із Сонцем"}

def rows_for(completed):
    a=completed.analysis
    comparison=getattr(a,"doctrine_comparison",None) or {}
    report=comparison.get("event_specific_doctrine")
    if not isinstance(report,dict) or report.get("schema_version")!="HORAR_EVENT_DOCTRINE_V20":
        return {}
    context=(comparison.get("context_evidence") or {}).get("contexts") or []
    by_id={r["context_id"]:r for r in context}
    kind=report.get("event_kind")
    rules=report.get("rules") or []
    party=report.get("party_context")
    checks=report.get("frawley_contact_research") or []
    missing=report.get("missing_requirements") or []
    common={"event_kind":kind,"authority":"DIAGNOSTIC_ONLY","event_id":report.get("event_id")}
    # HORAR_SOURCE_RESEARCH_V23
    common["source_research_v23"]=report.get("source_research_v23") or {}
    # HORAR_FRAWLEY_DIAGNOSTIC_V24
    frawley_v24=report.get("frawley_diagnostic_v24") or {}
    return {
        "LILLY":{**common,"rules":[r for r in rules if r.get("system")=="LILLY"],
            "contexts":[by_id["LILLY"]] if "LILLY" in by_id else [],
            "party_context":party if kind in {"WAR_START","WAR_END"} else None,
            "allowed_emphasis":["SCOPE","MECHANISMS"] if "LILLY" in by_id else ["SCOPE"]},
        "FRAWLEY":{**common,"alternative_research_v25":report.get("alternative_research_v25") or {},"frawley_diagnostic_v24":frawley_v24,"rules":[r for r in rules if r.get("system")=="FRAWLEY"],
            "contexts":[by_id[k] for k in ("FRAWLEY","FRAWLEY_H8") if k in by_id],
            "contact_research":checks,
            "party_context":party if kind in {"WAR_START","WAR_END"} else None,
            "allowed_emphasis":["SCOPE","CONTACTS"] if checks else ["SCOPE"]},
        "COMPARISON":{**common,"frawley_diagnostic_v24":{"contexts":[r["context_id"] for r in frawley_v24.get("contexts",[])],"status":frawley_v24.get("status")} if frawley_v24 else {},"context_pairs":[{k:r.get(k) for k in
            ("context_id","subject_house","subject_planet","event_house","event_planet","perfection_status")}
            for r in context],
            "role_pair":report.get("role_pair") or [],
            "contact_is_event":report.get("contact_is_event",False),
            "missing_requirements":missing,
            "doctrine_status":report.get("doctrine_status"),
            "allowed_emphasis":["ROLE_DIFFERENCE","METHOD_DIFFERENCE"] if context else ["METHOD_DIFFERENCE"]},
        "TIMING":{**common,"engine_timing_status":report.get("engine_timing_status"),
            "engine_judgment_status":report.get("engine_judgment_status"),
            "engine_symbolic_windows":report.get("engine_symbolic_windows") or [],
            "missing_requirements":missing,
            "allowed_emphasis":["AUTHORITY"]},
    }

def enrich(completed,payload):
    rows=rows_for(completed)
    if not rows:return payload
    facts=tuple(GroundedFact(fact_id=PREFIX+key,category="PARAMETER",
        value={"authority":"diagnostic","value":row},
        source="analysis.doctrine_comparison.event_specific_doctrine")
        for key,row in rows.items() if PREFIX+key not in payload.fact_ids)
    return payload.model_copy(update={"qualifying_evidence":payload.qualifying_evidence+facts})

def catalogue(payload):
    out={}
    for f in payload.qualifying_evidence:
        if not f.fact_id.startswith(PREFIX):continue
        key=f.fact_id[len(PREFIX):]
        if key not in SECTIONS:continue
        envelope=f.value
        row=envelope.get("value") if isinstance(envelope,dict) else None
        if not isinstance(row,dict) or envelope.get("authority")!="diagnostic":continue
        out[key]={"fact_id":f.fact_id,"allowed_emphasis":row["allowed_emphasis"]}
    return out

def resolve(raw,payload):
    """Reject arbitrary prose, cross-section citations, extra keys and unsupported emphasis."""
    if not isinstance(raw,dict):return {}
    from .chart_explanation import chart_citation_tokens
    aliases=chart_citation_tokens(payload)
    out={}
    for key,rule in catalogue(payload).items():
        item=raw.get(key)
        if not isinstance(item,dict) or set(item)!={"fact_id","emphasis"}:continue
        fid=item["fact_id"]
        focus=item["emphasis"]
        if not isinstance(fid,str) or not isinstance(focus,str):continue
        if aliases.get(fid,fid)!=rule["fact_id"] or focus not in rule["allowed_emphasis"]:continue
        out[key]={"fact_id":rule["fact_id"],"emphasis":focus}
    return out

def template(cat):
    return {"event_references":{key:{"fact_id":r["fact_id"],"emphasis":r["allowed_emphasis"][0]} for key,r in cat.items()}}

def prompt_suffix(payload):
    import json
    cat=catalogue(payload)
    if not cat:return ""
    return ("\n"+VERSION+": REQUIRED SUBJECT-SPECIFIC SECTIONS. Read the actual V20 evidence in "
        "PARAM:EVENT_DOCTRINE_V22 facts, not merely the generic query. Return event_references "
        "with every section and its exact fact_id. For each select the most relevant emphasis "
        "from allowed_emphasis. No numerical copying, arbitrary claims or new verdicts in this object. "
        "The server will materialize the full independent explanations from these facts. "
        "In ordinary prose explicitly scope generic perfection to the generic pair; do not make a "
        "universal statement that all contexts lack a mechanism. Do not mix historical calculation "
        "with event prediction. Allowed section references: "+json.dumps(cat,ensure_ascii=False)+
        "\nExact JSON field example (choose a supported emphasis per section): "+
        json.dumps(template(cat),ensure_ascii=False)+"\n")

def n(p):return NAMES.get(p,"невідомо")
def contact_text(check):
    cid=check.get("context_id")
    title="Похідний восьмий дім" if cid=="FRAWLEY" else "Радикальний восьмий дім"
    status=check.get("status")
    if status=="CONTACT_FOUND_WITHOUT_DETECTED_BARRIER":
        contacts=check.get("contacts") or []
        aspect=ASPECTS.get(contacts[0].get("aspect"),"аспект") if contacts else "аспект"
        text=f"{title}: перший знайдений астрономічний контакт — {aspect}; у межах виконаної перевірки до нього не виявлено станції або сонячного з’єднання."
    elif status=="NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON":
        text=f"{title}: в межах заданого пошукового горизонту підтвердженого контакту немає. Це не доказ відсутності контакту за його межами."
    elif status=="BARRIER_BEFORE_OR_AT_CONTACT":
        text=f"{title}: до або в момент контакту виявлено перешкоду — "+", ".join(n(x.get("planet"))+": "+BARRIERS.get(x.get("kind"),"перешкода") for x in check.get("barriers") or [])+"."
    else:
        text=f"{title}: повний результат спеціальної перевірки недоступний."
    if check.get("alternative_significator_review_required"):
        text+=" Потрібна окрема перевірка альтернативних сигніфікаторів; вона не завершена."
    return text

def mechanisms(row):
    verified=[n(x.get("planet")) for x in row.get("translations") or [] if x.get("status")=="TRANSLATION_VERIFIED"]
    collection=[n(x.get("planet")) for x in row.get("collections") or [] if x.get("status")=="COLLECTION_VERIFIED"]
    lines=[]
    if verified:lines.append("Підтверджена передача світла через "+", ".join(verified)+". Це непрямий математичний зв’язок саме цієї пари.")
    if collection:lines.append("Підтверджене збирання світла: "+", ".join(collection)+".")
    if row.get("direct_status")=="NO_PRIMARY_PERFECTION":
        lines.append("Поточний прямий механізм не підтверджено; це не скасовує окремо перевірені непрямі механізми.")
    return " ".join(lines)

def render_section(key,row,emphasis):
    if key in {"LILLY","FRAWLEY"}:
        scope=[r["finding"] for r in row.get("rules",[]) if isinstance(r.get("finding"),str)]
        details=[]
        for r in row.get("contexts",[]):
            if key=="FRAWLEY" and row.get("frawley_diagnostic_v24",{}).get("contexts"):
                continue # legacy shared reception/perfection stays in V14 diagnostic table
            details.append(render_context(r))
            t=mechanisms(r)
            if t:details.append(t)
        if key=="FRAWLEY":
            details.extend(contact_text(c) for c in row.get("contact_research",[]))
        if row.get("event_kind") in {"WAR_START","WAR_END"}:
            details.append("Контакт між сторонами не встановлює сам по собі початку війни, її завершення або переговорів.")
            if not row.get("party_context"):details.append("Окремий розрахунок сторін недоступний у збереженій структурі.")
        ordered=details+scope if emphasis in {"MECHANISMS","CONTACTS"} else scope+details
        return " ".join(ordered)
    if key=="COMPARISON":
        pairs=row.get("context_pairs") or []
        labels={"GENERIC_QUERY":"Загальна пара","LILLY":"Ліллі","FRAWLEY":"Фроулі, похідний дім","FRAWLEY_H8":"Фроулі, радикальний H8"}
        descriptions=[f'{labels.get(p["context_id"],p["context_id"])}: {n(p["subject_planet"])} (H{p["subject_house"]}) і {n(p["event_planet"])} (H{p["event_house"]}).' for p in pairs]
        l=next((p for p in pairs if p["context_id"]=="LILLY"),None)
        f=[p for p in pairs if p["context_id"] in {"FRAWLEY","FRAWLEY_H8"}]
        conclusions=[]
        if l and f:
            if any((p["subject_house"],p["event_house"])!=(l["subject_house"],l["event_house"]) for p in f):
                conclusions.append("Авторські контексти використовують різні доми, тому їхні показники не можна підміняти загальною парою.")
            if l["perfection_status"]=="CERTIFIED" and all(p["perfection_status"]!="CERTIFIED" for p in f):
                conclusions.append("У парі Ліллі математична перфекція підтверджена, а в наведених парах Фроулі не підтверджена. Спеціальний пошук контактів Фроулі — інша перевірка, не звичайна перфекція.")
            conclusions.append("Таблиця гідностей у цих контекстах спільна; вона не є незалежною доктриною рецепцій Фроулі.")
        elif row.get("event_kind") in {"WAR_START","WAR_END"}:
            conclusions.append("Результат окремого бою та контакт сторін не тотожні заявленій події всієї війни. Правило початку не переноситься на завершення.")
        return " ".join((descriptions+conclusions) if emphasis=="ROLE_DIFFERENCE" else (conclusions+descriptions))
    status=row.get("engine_timing_status")
    if status=="TIMING_CERTIFIED" and row.get("engine_symbolic_windows"):
        return "Engine має окремо допущене символічне часове вікно. Його межі наведені в канонічному часовому результаті, а не в діагностичних контактах; це не емпіричний прогноз."
    return "Запитаний строк не встановлено." if status=="TIMING_NOT_ELIGIBLE" and not row.get("engine_symbolic_windows") and not row.get("missing_requirements") else (
        "Допущеного часового результату для цієї події немає. Астрономічні контакти не дають підстав самостійно вибирати дні, місяці або роки. "
        +" ".join({
            "SOURCE_SCOPE_FOR_SPECIFIC_PERSON_JUDGMENT":"Предметне правило для конкретної особи не встановлено.",
            "NO_EMPIRICALLY_VALIDATED_LIFESPAN_TIMING":"Астрологія не має емпірично підтвердженого способу встановлення тривалості життя людини.",
            "TERMINATION_EVENT_DEFINITION":"Не визначено окремої завершальної події.",
            "SOURCE_SUPPORTED_TERMINAL_RULE":"Не встановлено предметного правила завершення.",
        }.get(x,"") for x in row.get("missing_requirements") or []).strip()
    ).strip() if status!="TIMING_CERTIFIED" else "Статус часового результату наведено окремо; підтверджене вікно у цьому предметному звіті відсутнє."

def panel(completed,refs=None):
    rows=rows_for(completed)
    if not rows:return None
    refs=refs or {}
    sections=[]
    for key,row in rows.items():
        ref=refs.get(key) or {}
        valid=ref.get("fact_id")==PREFIX+key and ref.get("emphasis") in row["allowed_emphasis"]
        focus=ref["emphasis"] if valid else row["allowed_emphasis"][0]
        sections.append({"section_id":key,"fact_id":PREFIX+key,"emphasis":focus,
            "source":"AI_SELECTED_ENGINE_RENDERED" if valid else "ENGINE_RENDERED",
            "text":render_section(key,row,focus)})
    count=sum(x["source"]=="AI_SELECTED_ENGINE_RENDERED" for x in sections)
    return {"schema_version":VERSION,"sections":sections,"ai_selected_count":count,
        "expected_count":len(sections),"mode":"AI_GUIDED_ENGINE_RENDERING" if count==len(sections) else "PARTIAL_AI_GUIDANCE" if count else "ENGINE_ONLY",
        "event_authority_changed":False}

def attach(completed,response,refs=None):
    view=response.get("chart_interpretation")
    if not isinstance(view,dict):return response
    event=panel(completed,refs)
    if event:
        view["event_interpretation_v22"]=event
        # V20 used to overwrite V21's detailed per-context prose.
        source={r["context_id"]:r for key in ("LILLY","FRAWLEY")
                for r in rows_for(completed)[key]["contexts"]}
        comparison=completed.analysis.doctrine_comparison or {}
        source.update({r["context_id"]:r for r in (comparison.get("context_evidence") or {}).get("contexts",[])})
        for row in (view.get("context_explanations") or {}).get("contexts",[]):
            if row["context_id"] in source:row["explanation"]=render_context(source[row["context_id"]])
    return response


_v23_render_previous=render_section
def render_section(key,row,emphasis):
    from .source_research_v23 import explain
    return (_v23_render_previous(key,row,emphasis)+" "+explain(key,row.get("source_research_v23"))).strip()


_v24_previous_render=render_section
def render_section(key,row,emphasis):
    text=_v24_previous_render(key,row,emphasis)
    r=row.get("frawley_diagnostic_v24") or {}
    if key=="FRAWLEY" and r:
        from .frawley_diagnostic_v24 import explain
        return (text+" "+explain(r)).strip()
    if key=="COMPARISON" and r.get("contexts"):
        return text+" V24 додатково обчислює власний напрям рецепції та геометричну послідовність контактів Фроулі; повна авторська перфекція ще не допущена."
    return text


# HORAR_ALTERNATIVE_RESEARCH_V25
_v25_previous_render=render_section
def render_section(key,row,emphasis):
    text=_v25_previous_render(key,row,emphasis)
    if key=="FRAWLEY":
        from .alternative_research_v25 import explain
        return (text+" "+explain(row.get("alternative_research_v25"))).strip()
    return text


# HORAR_INTEGRATION_V26_V29
_v28_previous_rows=rows_for
_v28_previous_render=render_section
_v28_previous_prompt=prompt_suffix

def rows_for(completed):
    rows=_v28_previous_rows(completed)
    if not rows:return rows
    comparison=completed.analysis.doctrine_comparison or {}
    report=comparison.get("event_specific_doctrine") or {}
    from .integrated_doctrine_v26_v29 import compact_conflict
    conflict=report.get("conflict_doctrine_v26")
    if conflict:
        for key in ("LILLY","FRAWLEY","COMPARISON"):
            rows[key]["conflict_evidence_v26"]=compact_conflict(conflict,key)
            rows[key]["allowed_emphasis"]=[*rows[key]["allowed_emphasis"],"PARTY_EVIDENCE"]
    timing=comparison.get("symbolic_timing_research_v27")
    if timing:
        rows["TIMING"]["symbolic_timing_research_v27"]=timing
    return rows

def render_section(key,row,emphasis):
    text=_v28_previous_render(key,row,emphasis)
    from .integrated_doctrine_v26_v29 import conflict_text
    detail=conflict_text(row.get("conflict_evidence_v26"),key)
    if detail:
        return ((detail+" "+text) if emphasis=="PARTY_EVIDENCE" else (text+" "+detail)).strip()
    if key=="TIMING" and row.get("symbolic_timing_research_v27"):
        return (text+" "+row["symbolic_timing_research_v27"]["text"]).strip()
    return text

def prompt_suffix(payload):
    extra=_v28_previous_prompt(payload)
    if not extra:return extra
    return extra+("\nHORAR_INTEGRATION_V26_V29: PARTY_EVIDENCE selects order, not a verdict. "
        "Use the section-local party identity, house and actor-to-target reception; never "
        "describe one author pair as the other. The H10/H7 state pair is not an H1/H7 conflict perspective. "
        "Separate geometric evidence from historical symbolic judgment. In prose, keep each factual "
        "statement within a cited context and avoid generic claims that all mechanisms are absent. "
        "Never turn finite non-detection into impossibility, an aspect into war onset/termination, "
        "or a symbolic disposition into a factual claim about a person's motives. "
        "Use canonical timing status, not astronomical elapsed days; historical scale review "
        "does not grant a new unit or date. If evidence is insufficient, say so plainly.\n")


# HORAR_WAR_SETTLEMENT_V38
_v38_rows_previous=rows_for
_v38_render_previous=render_section
_v38_prompt_previous=prompt_suffix
def rows_for(completed):
    rows=_v38_rows_previous(completed)
    if not rows:return rows
    c=getattr(completed.analysis,"doctrine_comparison",None) or {}
    v=(c.get("event_specific_doctrine") or {}).get("war_settlement_v38")
    if not v:return rows
    from .war_settlement_v38 import section_view
    for key in ("LILLY","FRAWLEY","COMPARISON","TIMING"):
        rows[key]["war_settlement_v38"]=section_view(v,key)
    return rows
def render_section(key,row,emphasis):
    text=_v38_render_previous(key,row,emphasis)
    from .war_settlement_v38 import describe
    extra=describe(key,row.get("war_settlement_v38"))
    return (text+" "+extra).strip() if extra else text
def prompt_suffix(payload):
    extra=_v38_prompt_previous(payload)
    if "PARAM:WAR_SETTLEMENT_V38" not in payload.fact_ids:return extra
    return extra+"\nV38: distinct source-scoped subevent assessments. Legal composition is analogy only; diplomatic candidates are not confirmed missions; contacts and reception do not discriminate combat from an agreement. Never infer a real-world terminal event or its date.\n"
