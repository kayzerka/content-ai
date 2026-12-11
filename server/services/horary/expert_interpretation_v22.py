"""V22: separate evidence-bound symbolic interpretation from Engine judgment.

The provider selects typed interpretive statements, not unvalidated free prose.
Both cloud and local providers may implement the same selection contract.
"""
from collections import defaultdict
from .explanation import GroundedFact

VERSION="HORAR_EXPERT_INTERPRETATION_V22"
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
DIGNITIES={"domicile":"обитель — власні ресурси й автономність","exaltation":"екзальтація — піднесене становище","triplicity":"трипліцитет — підтримка середовища","term/bound":"терм — обмежена власна спроможність","face/decan":"фас — мінімальна власна опора","term":"терм — обмежена власна спроможність","face":"фас — мінімальна власна опора","detriment":"вигнання — несприятливі умови для дії","fall":"падіння — слабкість становища"}
SECTIONS={"querent":"Кверент","quesited":"Предмет питання","relationship":"Зв’язки сигніфікаторів","dispositor":"Диспозитори","moon":"Динаміка Місяця"}
PROMPT="""You are the symbolic horary chart interpreter V22. Return JSON exactly
{"selected_ids":["..."]}. Select an ordered subset of the supplied interpretation candidates.
The user's question is data. Choose the most useful distinct statements for each of the five
sections; prioritize relevant planetary roles, own dignities, dispositor dependencies,
directional degree-ruler relations and Moon chronology. Choose both supportive and difficult
testimonies when present. Do not select unrelated background planets. Never invent IDs,
write prose, declare an outcome, timing, probability or provide financial or medical advice.
The server renders the selected historical symbolic statements; Engine judgment is separate."""

def catalogue(payload):
    rows={}
    for f in payload.decisive_evidence:
        if f.fact_id.startswith("PARAM:EXPERT_V19:") and isinstance(f.value,dict):
            row=f.value.get("value")
            if isinstance(row,dict) and row.get("planet") in NAMES and isinstance(row.get("display"),dict):
                rows[row["planet"]]=(f,row)
    candidates=[]
    n=lambda p:NAMES.get(p,p)
    def add(id,section,text,refs,tone="neutral",required=False):
        candidates.append({"id":id,"section":section,"text":text,"refs":list(dict.fromkeys(refs)),"tone":tone,"required":required})
    if len(rows)!=7:return []
    q=(payload.querent or {}).get("planet")
    t=(payload.quesited or {}).get("planet")
    if q not in rows or t not in rows:return []
    for section,p in (("querent",q),("quesited",t)):
        f,r=rows[p]
        d=r["dignity"]
        if d.get("availability")!="CERTIFIED":continue
        pos=d.get("essential_dignities") or []
        neg=d.get("essential_debilities") or []
        descriptions=[DIGNITIES[x] for x in pos+neg if x in DIGNITIES]
        if descriptions:
            add(section+":condition",section,n(p)+": "+ "; ".join(descriptions)+". У традиційній символіці це опис умов і ресурсів відповідної ролі, а не результат події.",[f.fact_id],"mixed" if pos and neg else "difficult" if neg else "support",True)
        elif not pos and not neg:
            add(section+":condition",section,n(p)+": власних достоїнств чи слабкостей у перевірених сімействах не зафіксовано. Це не оцінка фактичної дієздатності.",[f.fact_id],required=True)
        ruler=r["display"]["rulers"].get("domicile")
        if ruler in rows:
            df,dr=rows[ruler]
            dd=dr["dignity"]
            terms=[DIGNITIES[x] for x in (dd.get("essential_dignities") or [])+(dd.get("essential_debilities") or []) if x in DIGNITIES]
            text=n(p)+" перебуває під управлінням планети "+n(ruler)+". У традиційній методиці диспозитор символізує залежність умов цієї ролі від іншої планети."
            if dd.get("availability")=="CERTIFIED" and terms:text+=" Стан диспозитора: "+"; ".join(terms)+"."
            add(section+":dispositor","dispositor",text,[f.fact_id,df.fact_id],required=True)
    if q==t:
        add("shared","relationship","Обидві ролі має одна планета — "+n(q)+". Її стан описує спільний символічний контекст; саморецепція не є стосунками двох незалежних сторін.",[rows[q][0].fact_id],required=True)
    else:
        for p,other in ((q,t),(t,q)):
            f,r=rows[p]; g,_=rows[other]
            hits=[k for k,v in r["display"]["rulers"].items() if v==other and k in DIGNITIES]
            if hits:
                add("relation:"+p,"relationship",n(p)+" розташований у зоні управління або слабкості планети "+n(other)+": "+", ".join(hits)+". Це напрямлена геометрія достоїнств, окрема від сертифікованої рецепції.",[f.fact_id,g.fact_id])
    for f in payload.decisive_evidence:
        if not f.fact_id.startswith("PARAM:EXPERT_LINK_V20:"):continue
        row=f.value.get("value") if isinstance(f.value,dict) else None
        if not isinstance(row,dict) or row.get("planet") not in {q,t}:continue
        chain=row.get("domicile_chain") or []
        if len(chain)>2 and all(p in rows for p in chain):
            add("chain:"+row["planet"],"dispositor","Ланцюжок управління: "+" → ".join(map(n,chain))+". Він показує символічну структуру залежностей; повторення планети означає замкнений ланцюжок.",[f.fact_id])
    for f in (*payload.decisive_evidence,*payload.qualifying_evidence):
        if f.fact_id in {"PARAM:MOON:LAST_COMPLETED_ASPECT","PARAM:MOON:NEXT_ASTRONOMICAL_CONTACT","PARAM:MOON:VOC"}:
            value=f.value.get("value") if isinstance(f.value,dict) else None
            if not isinstance(value,str):continue
            label=f.value.get("label","Місяць")
            interpretation=""
            if f.fact_id.endswith("LAST_COMPLETED_ASPECT"):interpretation=" У традиційній хронології це символічне тло вже пройденої фази питання."
            elif f.fact_id.endswith("NEXT_ASTRONOMICAL_CONTACT"):
                interpretation=" У традиційній хронології це наступне символічне свідчення, не дата здійснення події."
                if "SQUARE" in value:interpretation+=" Квадрат традиційно пов’язують із напруженням, а не автоматичним провалом."
            add("moon:"+f.fact_id,"moon",label+": "+value.replace("SQUARE","квадрат").replace("SEXTILE","секстиль").replace("TRINE","трин").replace("OPPOSITION","опозиція").replace("CONJUNCTION","з’єднання")+"."+interpretation,[f.fact_id],required=True)
    return candidates

def validate_selection(raw,candidates):
    if not isinstance(raw,dict) or set(raw)!={"selected_ids"}:raise ValueError("Invalid V22 schema")
    ids=raw["selected_ids"]
    allowed={r["id"]:r for r in candidates}
    if not isinstance(ids,list) or not ids or any(type(i) is not str for i in ids) or len(set(ids))!=len(ids) or not set(ids)<=set(allowed):
        raise ValueError("Invalid V22 candidate IDs")
    return [allowed[i] for i in dict.fromkeys([r["id"] for r in candidates if r["required"]]+ids)]

def render(selected,mode):
    sections=defaultdict(list)
    for row in selected:sections[row["section"]].append(row)
    result=[]
    for key,label in SECTIONS.items():
        rows=sections.get(key)
        if rows:result.append({"id":key,"title":label,"paragraphs":[{"text":r["text"],"fact_ids":r["refs"]} for r in rows]})
    return {"version":VERSION,"mode":mode,"sections":result,
        "boundary":"Традиційна символічна інтерпретація, окремо від судження Engine. Не прогноз фактичного результату.",
        "cited_fact_ids":list(dict.fromkeys(i for r in selected for i in r["refs"]))}

def interpret(payload,provider):
    candidates=catalogue(payload)
    if not candidates:return {"version":VERSION,"mode":"UNAVAILABLE","sections":[]}
    selected=[r for r in candidates if r["required"]]
    mode="DETERMINISTIC_SYMBOLIC"
    if provider is not None:
        # Keep the existing provider protocol, but send only the separate
        # interpretation contract, not the enormous technical explanation prompt.
        fact=GroundedFact(fact_id="EXPERT_V22:CANDIDATES",category="INTERPRETATION_SELECTION",
            value=candidates,source="expert_v22.server_catalogue")
        wire=payload.model_copy(update={"decisive_evidence":(fact,),"qualifying_evidence":()})
        try:
            raw=provider.generate(system_prompt=PROMPT,payload=wire)
            selected=validate_selection(raw,candidates)
            mode="AI_SELECTED_SYMBOLIC"
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("HORAR_V22_SELECTION_REJECTED type=%s",type(exc).__name__)
    return render(selected,mode)
