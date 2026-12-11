
"""Versioned, trusted interpretation guidance. Not a source of chart facts."""
from functools import lru_cache
import json
from pathlib import Path

VERSION="HORAR_INTERPRETATION_KNOWLEDGE_V21"
KB_PATH=Path(__file__).with_name("knowledge")/"event_interpretation_v21.json"
SCOPES={"ALL","TIMING","WAR_START","WAR_END","LIFE_DEATH"}
LIFE_CODES={"DEATH","DEATH_MATTER_OF_PERSON","DEATH_OCCURRENCE","DEATH_TIMING"}

@lru_cache(maxsize=1)
def _load():
    data=json.loads(KB_PATH.read_text(encoding="utf-8"))
    if data.get("schema_version")!=VERSION or data.get("authority")!="HISTORICAL_INTERPRETATION_GUIDANCE_NOT_ENGINE_FACTS":
        raise ValueError("Invalid interpretation knowledge version")
    ids=set()
    for r in data["rules"]:
        if r["id"] in ids or not r["scopes"] or not set(r["scopes"])<=SCOPES:
            raise ValueError("Invalid interpretation knowledge rule")
        if not all(isinstance(r.get(k),str) and r[k] for k in ("id","kind","principle","source")):
            raise ValueError("Invalid interpretation knowledge text")
        ids.add(r["id"])
    return tuple(data["rules"])

def select_scopes(payload):
    """Route by trusted semantic metadata; never parse the free-text question."""
    out={"ALL"}
    prop=getattr(payload,"proposition_type",None)
    meta=getattr(payload,"proposition",None)
    meta=meta if isinstance(meta,dict) else {}
    if prop in {"WAR_START","WAR_END"}:out.add(prop)
    elif prop in LIFE_CODES:out.add("LIFE_DEATH")
    elif prop=="EVENT_OCCURRENCE":
        if any(isinstance(meta.get(k),str) and meta[k] in LIFE_CODES for k in ("matter","matter_role","event_kind")):
            out.add("LIFE_DEATH")
        # Existing V12/V17 explicit death-source evidence. Do not equate any
        # arbitrary EVENT_SCOPE blocker with death.
        for f in (*getattr(payload,"qualifying_evidence",()),*getattr(payload,"decisive_evidence",())):
            if f.fact_id=="PARAM:DOCTRINE_HOUSES:FRAWLEY" and isinstance(f.value,dict):
                row=f.value.get("value")
                if isinstance(row,dict) and row.get("rule_id")=="FRAWLEY_2005_RULER_AND_BOTH_EIGHTH_HOUSES":
                    out.add("LIFE_DEATH")
    intent=getattr(payload,"timing_intent",None)
    if intent and intent!="NONE":out.add("TIMING")
    return out

def selected_rules(payload):
    scopes=select_scopes(payload)
    return tuple(r for r in _load() if scopes.intersection(r["scopes"]))

def knowledge_prompt(payload):
    rules=selected_rules(payload)
    lines=["\n\n"+VERSION+": TRUSTED INTERPRETATION GUIDE.",
        "These rules are historical and project interpretation guidance, not new chart facts, a new judgment policy, or evidence of predictive validity.",
        "The existing output schema and every existing validation rule remain mandatory.",
        "Use only the supplied Engine facts for this chart. Cite their existing fact IDs, not knowledge rule IDs. Do not invent missing fields or enable unadmitted judgments or timing.",
        "When discussing a context, explicitly name it and keep generic canonical POM separate from its diagnostic counterpart. For independently validated context rows the server provides a separate readable evidence explanation.",
        "Selected rules (apply only where matching facts exist):"]
    lines.extend("["+r["id"]+"] "+r["principle"] for r in rules)
    return "\n".join(lines)+"\n"

NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
FAMILIES={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет","term":"терм","face":"фейс / декан"}
def render_context(row):
    """Deterministic readable evidence; never mislabel it as AI prose."""
    def n(p):return NAMES.get(p,"невідомо")
    lines=[f'Суб’єкт: {n(row.get("subject_planet"))} (H{row.get("subject_house")}). Дім події: {n(row.get("event_planet"))} (H{row.get("event_house")}).']
    rec=row.get("reception") or {}
    for d in rec.get("directions",[]):
        values=d.get("by_family") or {}
        positive=[label for k,label in FAMILIES.items() if values.get(k) is True]
        negative=[label for k,label in FAMILIES.items() if values.get(k) is False]
        unknown=[label for k,label in FAMILIES.items() if values.get(k) is None]
        s=f'{n(d.get("receiver"))} приймає {n(d.get("received"))}: '
        parts=[]
        if positive:parts.append("наявна рецепція за гідностями — "+", ".join(positive))
        if negative:parts.append("рецепції немає за гідностями — "+", ".join(negative))
        if unknown:parts.append("не оцінено — "+", ".join(unknown))
        lines.append(s+"; ".join(parts)+".")
    mutual=rec.get("mutual_in_evaluated_families")
    if mutual is False:lines.append("Взаємної рецепції в оцінених гідностях не встановлено.")
    elif mutual is True:lines.append("У межах оцінених гідностей зафіксовано взаємну рецепцію.")
    else:lines.append("Взаємність рецепції не встановлена через недостатність оцінки.")
    if row.get("direct_status")=="NO_PRIMARY_PERFECTION":
        lines.append("Поточний прямий механізм перфекції не підтверджено.")
    elif row.get("direct_status")=="DIRECT_PERFECTION_VERIFIED":
        lines.append("Прямий механізм математично підтверджено.")
    elif row.get("direct_status"):
        lines.append("Для прямого механізму доступний окремий розрахунковий статус.")
    for route in row.get("translations") or []:
        if route.get("status")=="TRANSLATION_VERIFIED":
            lines.append("Математично підтверджено передачу світла. Планета-посередник: "+n(route.get("planet"))+".")
        else:lines.append("Передачу світла не підтверджено. Планета-посередник: "+n(route.get("planet"))+".")
    for route in row.get("collections") or []:
        lines.append(("Математично підтверджено" if route.get("status")=="COLLECTION_VERIFIED" else "Не підтверджено")+" збирання світла. Планета-збирач: "+n(route.get("planet"))+".")
    if row.get("perfection_status")=="CERTIFIED":
        lines.append("У цій окремій парі підтверджено математичний механізм перфекції.")
    elif row.get("perfection_status")=="NOT_EVALUABLE":
        lines.append("Для цієї окремої пари немає підтвердженої оцінки перфекції.")
    lines.append("Цей розрахунковий контекст не є самостійним судженням або строком події.")
    return " ".join(lines)
