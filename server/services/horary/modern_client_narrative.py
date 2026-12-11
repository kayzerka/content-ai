"""Client-oriented modern narration of an immutable analysis.

AI selects a grounded ordered narrative plan, not an unrestricted forecast.
The renderer owns the sentences, provenance and scope. No legacy fallback.
Single, bound EVENT with a modern judgment only; existing interpreter handles
other intents. No date or empirical probability inferred from astrology.
"""
import json
import logging
from horary_engine.modern_consultation import VERSION as CONSULTATION_VERSION

VERSION="MODERN_CLIENT_PLAN_V1"
FID="PARAM:MODERN_CLIENT:NARRATIVE"
V78="PARAM:V78:CONTEXTUAL_JUDGMENT"
NAMES=dict(Sun="Сонце",Moon="Місяць",Mercury="Меркурій",Venus="Венера",
           Mars="Марс",Jupiter="Юпітер",Saturn="Сатурн",Uranus="Уран",
           Neptune="Нептун",Pluto="Плутон")
ASPECTS=dict(TRINE="трин",SEXTILE="секстиль",SQUARE="квадрат",OPPOSITION="опозиція",CONJUNCTION="з’єднання")
SYSTEMS={"REGIOMONTANUS":"Regiomontanus","PLACIDUS":"Placidus","WHOLE_SIGN":"Whole Sign"}
LABELS={"YES":"сприятливе","NO":"несприятливе судження","SUPPORTING":"сприятливі свідчення",
        "OBSTRUCTIVE":"свідчення перешкод","CONDITIONAL":"умовно сприятливе",
        "CONFLICTING":"суперечливе","INDETERMINATE":"невизначене"}
VERDICTS={
 "YES":("За основною символічною оцінкою карта підтримує здійснення події.",
        "Основне хорарне судження сприятливе щодо здійснення події."),
 "NO":("За основною символічною оцінкою свідчення карти спрямовані проти здійснення події.",
       "Основне хорарне судження щодо здійснення події несприятливе."),
 "SUPPORTING":("Карта містить сприятливі свідчення, але вони не встановлюють остаточного результату.",),
 "OBSTRUCTIVE":("Основна карта вказує на перешкоди в реалізації запитаного, але не дає підстав для категоричної відмови.",
                "У символічній оцінці виявлено перешкоди; остаточне «ні» з цих свідчень не випливає."),
 "CONDITIONAL":("Карта дає сприятливі свідчення, однак реалізація запитаного залишається умовною.",),
 "CONFLICTING":("Карта містить як сприятливі, так і несприятливі свідчення. Однозначна відповідь не обґрунтована.",),
 "INDETERMINATE":("Наявні свідчення карти не визначають однозначного напрямку результату.",)}
REASONS={
 "NO_ROLE_RELEVANT_DIRECTIONAL_TESTIMONY":"Не виявлено спрямованого контакту між релевантними ролями.",
 "SHARED_RULER_REQUIRES_INDEPENDENT_ROLE_EVIDENCE":"Дві ролі мають спільного управителя, тому не можна вважати їх двома незалежними свідченнями.",
 "RELEVANT_INVENTORY_TRUNCATED":"Пошук релевантних контактів залишився неповним.",
 "REQUIRED_CONTACT_INVENTORY_UNAVAILABLE":"Не отримано необхідної хронології контактів.",
 "PRINCIPAL_CONTACT_POLARITY_REQUIRES_CONTEXT":"Характер основного контакту потребує додаткової оцінки.",
 "INDIRECT_GEOMETRY_WITHOUT_ADMITTED_OUTCOME":"Непрямий контакт не допущений як механізм здійснення події.",
 "RECOVERY_SECT_UNAVAILABLE":"Для спеціального судження про повернення речі бракує визначення секти карти."}
CONDITIONS={"MOTION_REQUIRES_REVIEW":"рух сигніфікатора потребує врахування",
 "SOLAR_CONDITION_REQUIRES_REVIEW":"близькість сигніфікатора до Сонця потребує врахування",
 "SIGN_OR_MOTION_CHANGE_BEFORE_CONTACT":"до контакту відбувається зміна знака або руху",
 "INTERVENING_CONTACT_NEEDS_CONTEXT":"до основного контакту є проміжний контакт",
 "QUERENT_CHOICE_OR_EFFORT":"потрібні вибір або зусилля кверента",
 "DELAY_AND_THOROUGH_SEARCH":"можливі затримка та необхідність ретельного пошуку"}
AUTHOR_LABELS={"DETERMINATE":"визначене історичне судження","CONDITIONAL":"умовне історичне судження",
               "MIXED":"змішані історичні свідчення","IMPLEMENTATION_LIMIT":"остаточне судження не допущено",
               "INPUT_UNRESOLVED":"рольовий контекст не визначено"}
OUTCOMES={"PERFECTION_SUPPORTED":"підтримано перфекцію","PERFECTION_DENIED":"перфекцію заперечено"}
def name(p):return NAMES.get(p,"невизначений сигніфікатор")
def evidence_rows(j,bucket):
    return [r for r in j.get(bucket,[]) if isinstance(r,dict)]
def evidence_key(r):
    ids=tuple(sorted(r.get("evidence_ids") or []))
    if not ids:return None
    return (r.get("aspect"),tuple(sorted(str(x) for x in r.get("bodies") or [])),ids)
def evidence_text(r):
    bodies=r.get("bodies") or []
    asp=ASPECTS.get(r.get("aspect"))
    if len(bodies)==2 and all(x in NAMES for x in bodies) and asp:
        tier="основний" if r.get("rule","").startswith("PRIMARY_") else "додатковий" if r.get("rule","").startswith(("SECONDARY_","LAST_LUNAR_")) else "рольовий"
        return name(bodies[0])+" — "+name(bodies[1])+", "+asp+" ("+tier+")"
    return None

def build_plan(analysis):
    v=(analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}
    m=v.get("modern_primary") or {}
    if m.get("primary_model")!="MODERN_10" or v.get("complex"):return None
    systems=m.get("systems") or {}
    r=(systems.get("REGIOMONTANUS") or {}).get("PRIMARY") or {}
    j=r.get("judgment")
    if r.get("intent")!="EVENT" or r.get("bound") is not True or not isinstance(j,dict):return None
    if m.get("judgment")!=j or j.get("status") not in VERDICTS or j.get("real_event_date") is not None:return None
    if j.get("source") not in ("MODERN_CONSULTATION_V1",CONSULTATION_VERSION):return None
    a,b=r["binding"]["pair"]
    if a not in NAMES or b not in NAMES:raise ValueError("Invalid modern principal identity")
    slots=[]
    def add(slot,variants,provenance):
        slots.append({"slot":slot,"required":True,"choices":[{"id":slot+"_"+str(i+1),"text":t,"source":provenance} for i,t in enumerate(variants)]})
    add("CONCLUSION",VERDICTS[j["status"]],"REGIOMONTANUS.PRIMARY.judgment.status")
    add("ROLES",(name(a)+" представляє суб’єкта питання, "+name(b)+" — предмет питання.",),
        "REGIOMONTANUS.PRIMARY.binding")
    details=[]
    for bucket,label in (("support","Сприятливі свідчення"),("obstacles","Свідчення перешкод")):
        rows=[evidence_text(x) for x in evidence_rows(j,bucket)]
        rows=list(dict.fromkeys(x for x in rows if x))
        if rows:details.append(label+": "+"; ".join(rows)+".")
    if details:
        add("EVIDENCE",(" ".join(details),"У карті виділено такі рольові контакти. "+" ".join(details)),
            "REGIOMONTANUS.PRIMARY.judgment.support/obstacles")
    else:
        why=REASONS.get(j.get("reason"),"Наявні контакти не дають підстав уточнити остаточний результат.")
        add("EVIDENCE",(why,),"REGIOMONTANUS.PRIMARY.judgment.reason")
    context=[]
    rec=r.get("reception") or {}
    if rec.get("mutual_domicile") is True:context.append("Між основними сигніфікаторами встановлено взаємну рецепцію за обителлю.")
    elif rec.get("mutual_domicile") is False:context.append("Взаємної рецепції саме за обителлю між основними сигніфікаторами не встановлено.")
    role_conditions=r.get("conditions") or {}
    if a!=b and all(p in role_conditions for p in (a,b)):
        x,y=role_conditions[a],role_conditions[b]
        if all(type(z.get("occupied_house")) is int and 1<=z["occupied_house"]<=12 for z in (x,y)):
            context.append(name(a)+" розташований у домі "+str(x["occupied_house"])+", "+name(b)+" — у домі "+str(y["occupied_house"])+".")
    cs=list(dict.fromkeys(CONDITIONS[x["code"]] for x in j.get("conditions",[]) if x.get("code") in CONDITIONS))
    if cs:context.append("Умови оцінки: "+"; ".join(cs)+".")
    if context:add("CONTEXT",(" ".join(context),),"REGIOMONTANUS.PRIMARY.conditions/reception/judgment.conditions")
    comparisons=[]
    for system in ("PLACIDUS","WHOLE_SIGN"):
        q=(systems.get(system) or {}).get("PRIMARY")
        if not q:continue
        other=q.get("judgment") or {}
        s=other.get("status")
        if s not in LABELS:
            comparisons.append(SYSTEMS[system]+": окреме судження не визначено.")
            continue
        same_pair=q["binding"]["pair"]==r["binding"]["pair"]
        line=SYSTEMS[system]+": "+LABELS[s]+"."
        if not same_pair:
            line+=" Основні сигніфікатори змінюються на "+ " / ".join(name(p) for p in q["binding"]["pair"])+"."
        for bucket,plus,minus in (("support","Додатково враховані сприятливі контакти","Не включені до сприятливих свідчень"),
                                 ("obstacles","Додатково враховані перешкоди","Не включені до свідчень перешкод")):
            base={evidence_key(x):evidence_text(x) for x in evidence_rows(j,bucket) if evidence_key(x) and evidence_text(x)}
            alt={evidence_key(x):evidence_text(x) for x in evidence_rows(other,bucket) if evidence_key(x) and evidence_text(x)}
            added=list(dict.fromkeys(alt[k] for k in alt if k not in base))
            removed=list(dict.fromkeys(base[k] for k in base if k not in alt))
            if added:line+=" "+plus+": "+"; ".join(added)+"."
            if removed:line+=" "+minus+": "+"; ".join(removed)+"."
        comparisons.append(line)
    if comparisons:
        same=all((((systems.get(k) or {}).get("PRIMARY") or {}).get("judgment") or {}).get("status")==j["status"] for k in ("PLACIDUS","WHOLE_SIGN") if k in systems)
        conclusion=" Напрямок оцінки в розрахованих системах збігається." if same else " Альтернативна геометрія змінює або не визначає напрямок оцінки."
        add("GEOMETRY",(" ".join(comparisons)+conclusion+" Це варіанти однієї карти, не незалежні підтвердження події.",),
            "modern_primary.systems.PLACIDUS/WHOLE_SIGN")
    authors=[]
    for key,label in (("LILLY","Ліллі"),("FRAWLEY","Фроулі")):
        rr=(v.get("models") or {}).get(key)
        if not rr:continue
        status=rr.get("status")
        line=label+": "+AUTHOR_LABELS.get(status,"окреме судження не визначено")
        if status=="DETERMINATE" and rr.get("symbolic_outcome") in OUTCOMES:line+=", "+OUTCOMES[rr["symbolic_outcome"]]
        line+="."
        if status=="IMPLEMENTATION_LIMIT":line+=" Відсутність допущеного механізму не є доказом відмови."
        authors.append(line)
    if authors:add("AUTHORS",(" ".join(authors)+" Ці альтернативні школи не замінюють основне модернове судження.",),
                   "contextual_judgment_v78.models.LILLY/FRAWLEY")
    timing_intent=analysis.get("timing_intent")
    if timing_intent and timing_intent!="NONE":
        add("TIMING",("Надійно визначеного строку реалізації ця символічна оцінка не дає.",),"REGIOMONTANUS.PRIMARY.judgment.real_event_date")
    add("SCOPE",("Це символічне астрологічне трактування, а не підтверджений прогноз фактичного результату.",),"modern_primary.terminal_authority")
    return {"version":VERSION,"primary_model":"MODERN_10","status":j["status"],"slots":slots}

def select(plan,raw):
    if not isinstance(raw,dict) or set(raw)!={"claim_ids","cited_fact_ids"}:raise ValueError("Invalid client plan schema")
    ids=raw["claim_ids"]
    if raw["cited_fact_ids"]!=[FID]:raise ValueError("Invalid client plan citation")
    if not isinstance(ids,list) or len(ids)!=len(plan["slots"]) or any(type(i) is not str for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("Incomplete or duplicated client plan")
    parts=[]
    for slot,i in zip(plan["slots"],ids):
        choices={x["id"]:x["text"] for x in slot["choices"]}
        if i not in choices:raise ValueError("Unknown or misplaced client claim: "+i)
        parts.append(choices[i])
    return parts

def complete_selection(plan,raw):
    """AI chooses one conclusion wording; all mandatory evidence is server-owned.
    This is not a free-prose interpretation or a new astrological judgment.
    """
    if not isinstance(raw,dict) or set(raw)!={"claim_ids","cited_fact_ids"}:
        raise ValueError("Invalid conclusion selection schema")
    ids=raw["claim_ids"]
    if raw["cited_fact_ids"]!=[FID] or not isinstance(ids,list) or len(ids)!=1 or type(ids[0]) is not str:
        raise ValueError("Invalid conclusion selection")
    first=plan["slots"][0]
    if first["slot"]!="CONCLUSION" or ids[0] not in {x["id"] for x in first["choices"]}:
        raise ValueError("Unknown conclusion wording")
    full={"claim_ids":[ids[0]]+[s["choices"][0]["id"] for s in plan["slots"][1:]],"cited_fact_ids":[FID]}
    return full

def interpret(completed,payload,provider,previous):
    analysis=completed.analysis.model_dump(mode="json")
    plan=build_plan(analysis)
    if plan is None or V78 not in payload.fact_ids:return previous(payload,provider)
    from .explanation import GroundedFact
    from .comparison_context_v71 import catalogue,sections_for
    fact=GroundedFact(fact_id=FID,category="PARAMETER",source="analysis.doctrine_comparison.contextual_judgment_v78",
                      value={"authority":"archive_grounded_client_plan","value":plan})
    enriched=payload.model_copy(update={"qualifying_evidence":payload.qualifying_evidence+(fact,)})
    allowed=[c["id"] for c in plan["slots"][0]["choices"]]
    prompt=("HORAR_EXPERT_COMPACT_CONTRACT_V28\nHORAR_EXPERT_EVIDENCE_V1\n"
            "Choose exactly ONE conclusion wording from the allowed IDs. "
            "Return JSON "+json.dumps({"claim_ids":[allowed[0]],"cited_fact_ids":[FID]})+". "
            "The server appends all required roles, evidence, context, alternative schools, geometry and scope. "
            "Do not select other slots, change the judgment or invent facts. "
            "Allowed conclusion wordings: "+json.dumps(plan["slots"][0]["choices"],ensure_ascii=False))
    error=None
    raw=None
    provider_claim_ids=[]
    if provider is not None:
        try:
            raw=provider.generate(system_prompt=prompt,payload=enriched)
            raw=complete_selection(plan,raw)
            parts=select(plan,raw)
            provider_claim_ids=raw['claim_ids'][:1]
        except Exception as exc:
            error=type(exc).__name__+": "+str(exc)[:300]
            logging.getLogger(__name__).warning("MODERN_CLIENT_PLAN_REJECTED %s",error)
    else:error="PROVIDER_UNAVAILABLE"
    if error is not None:
        raw={"claim_ids":[s["choices"][0]["id"] for s in plan["slots"]],"cited_fact_ids":[FID]}
        parts=select(plan,raw)
    # A recorded new fact is derived solely from the immutable archive and is
    # included with its provenance so callers can audit every chosen sentence.
    body=" ".join(parts)
    rows=catalogue(payload)
    audit=sections_for(rows,[r["id"] for r in rows if r["required"]])
    for s in audit:s["authority"]="ARCHIVE_GROUNDED_SERVER"
    return {"version":"HORAR_EXPERT_PROSE_V24","mode":"AI_VALIDATED_SELECTION" if error is None else "SERVER_GROUNDED_CLIENT_SUMMARY",
            "prose_contract":VERSION,"client_answer":body,"client_plan":plan,
            "selected_claim_ids":raw["claim_ids"],"primary_status":plan["status"],
            "provider_selected_claim_ids":provider_claim_ids,
            "server_selected_claim_ids":raw["claim_ids"][len(provider_claim_ids):],
            "narrative_authority":"SERVER_GROUNDED_WITH_OPTIONAL_AI_WORDING",
            "sections":[{"id":"synthesis","title":"Відповідь клієнту",
                "authority":"ARCHIVE_GROUNDED_SERVER",
                "paragraphs":[{"text":body,"fact_ids":[V78,FID]}]}]+audit,
            "cited_fact_ids":list(dict.fromkeys([V78,FID]+[i for s in audit for p in s["paragraphs"] for i in p["fact_ids"]])),
            **({"diagnostic":error} if error is not None else {})}


# HORAR_MODERN_EXPERT_PROSE_V1
# Keep the already verified server narrative available if the AI writer or
# reviewer cannot provide a grounded new interpretation.
_server_narrative=interpret
def interpret(completed,payload,provider,previous):
    # HORAR_MODERN_VOC_DIRECT_GATE_V1
    from .modern_voc_gate import completed_gate,blocked_result
    voc_gate=completed_gate(completed)
    if voc_gate['blocked']:return blocked_result(voc_gate)
    from .modern_expert_prose import interpret as expert
    return expert(completed,payload,provider,previous,fallback=_server_narrative)
