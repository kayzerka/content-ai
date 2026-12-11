"""V80: typed comparison context, distinct alternatives and explicit offer ownership.

The Lavoie pp. 164-168 example is an event-chart case about a real offer.
We implement a bounded, operator-confirmed contextual analogy, not a
general wage prediction, not a certified formula and not Frawley's rule.
All chart calculations remain in the existing native MODERN_10 engine.
"""
from copy import deepcopy
import re
KEY="decision_comparison_v80"
VERSION="HORAR_DECISION_COMPARISON_V80"
FIN=re.compile(r"фінанс|зароб|зарплат|дох[іо]д|доход|прибут|грош|оплат|винагород|матеріальн|financial|salary|wage|income|earnings|pay\b|profit|finanzi|gehalt|verdienst|einkommen",re.I)
STAY=re.compile(r"залиш|теперіш|поточ|ниніш|стар(?:а|ій|ому)|остаться|нынеш|текущ|stay|remain|current|existing|bleib|bisher|aktuell",re.I)
CHANGE=re.compile(r"змін|нов(?:а|е|ій|им|ому|ої|у)|перей|перехід|смен|нов(?:ая|ой|ую)|поменя|change|switch|new|next|wechsel|neu",re.I)
AXES={"ESSENTIAL_CONDITION","GEOMETRIC_POSITION","MOTION","OWNER_RECEPTION","GENERAL_CONDITION"}
MODES={"OFFER_CONFIRMED","NO_CONCRETE_OFFER"}
SOURCE={"author":"Alphee Lavoie","work":"Horary at Its Best","pages":"164–168",
 "scope":"CASE_ANALOGY_EVENT_CHART_WITH_ACTUAL_JOB_OFFER",
 "url":"https://www.scribd.com/document/493778324/Alphee-Lavoie-Horary-At-Its-Best-Must",
 "rule_authority":"PROJECT_CONTEXTUAL_POLICY_NOT_UNIVERSAL_AUTHOR_FORMULA"}

def annotate(p,question):
    if p.get("intent")!="COMPARISON":return p
    if not isinstance(p.get("branches"),list) or len(p["branches"])<2:raise ValueError("COMPARISON_OPTIONS_MISSING")
    out=deepcopy(p)
    options=[{"id":b["id"],"label":b["label"],"topic":b["topic"],
              "subject_house":b["subject_house"],"matter_house":b["matter_house"]} for b in p["branches"]]
    criterion=str(p.get("criterion") or "")
    financial=bool(FIN.search(criterion))
    # A provider must not replace an explicitly financial question with a
    # geometric axis. Only use wording as a conservative scope guard,
    # never as a house selector.
    if not financial and isinstance(question,str) and FIN.search(question):financial=True
    pairs={(b["subject_house"],b["matter_house"]) for b in options}
    stay=[b for b in options if STAY.search(b["label"])]
    change=[b for b in options if CHANGE.search(b["label"])]
    employment=(financial and p.get("root_house")==1 and len(options)==2 and
        all(b["topic"] in ("CAREER_OFFICE","SERVICE") for b in options) and
        len(stay)==len(change)==1 and stay[0]["id"]!=change[0]["id"] and
        all(b["subject_house"]==1 for b in options))
    kind="EMPLOYMENT_FINANCIAL" if employment else "FINANCIAL" if financial else "SYMBOLIC"
    status=("OFFER_CONTEXT_REQUIRED" if employment else
            "FINANCIAL_CRITERION_NOT_MAPPED" if financial else
            "SHARED_HOUSE_BINDING" if len(pairs)!=len(options) else
            "SYMBOLIC_AXIS_READY" if p.get("axis") in AXES else "CRITERION_NOT_BOUND")
    out[KEY]={"version":VERSION,"kind":kind,"status":status,"criterion":criterion or "Не визначено",
        "alternatives":options,"requested_symbolic_axis":p.get("axis"),
        "current_option_id":stay[0]["id"] if employment else None,
        "change_option_id":change[0]["id"] if employment else None,
        "requires_context_confirmation":employment,
        "real_world_winner":None,"terminal_authority":False}
    if status!="SYMBOLIC_AXIS_READY":out["axis"]=None
    return out

def confirm_context(p,confirmation,*,question,recommendation_hash,compose):
    """Expand only an explicitly accepted employment comparison, never AI guesses."""
    d=p.get(KEY) or {}
    if d.get("kind")!="EMPLOYMENT_FINANCIAL":return p
    expected=[x["id"] for x in d["alternatives"]]
    if (not isinstance(confirmation,dict) or set(confirmation)!={"version","mode","question","recommendation_hash","option_ids"}
        or confirmation["version"]!=VERSION or confirmation["mode"] not in MODES
        or confirmation["question"]!=question or not recommendation_hash or
        confirmation["recommendation_hash"]!=recommendation_hash or confirmation["option_ids"]!=expected):
        raise ValueError("COMPARISON_OFFER_CONTEXT_NOT_CONFIRMED")
    if p.get("root_house")!=1:raise ValueError("COMPARISON_ROOT_NOT_SUPPORTED")
    out=deepcopy(p);d=out[KEY];mode=confirmation["mode"]
    current=d["current_option_id"];change=d["change_option_id"];root=p["root_id"]
    def branch(id,label,topic,code,relative,owner,option_ids):
        trace=compose(1,relative)
        return {"id":id,"label":label,"owner_id":owner,
            "subject_house":trace["trace"][-1]["base_house"],"matter_house":trace["resulting_radical_house"],
            "topic":topic,"matter_code":code,"proposition":None,"composition":trace,
            "intent":"QUALITY","event_kind":"STATE","topics":(["PARTNER","OWN_RESOURCES"] if relative==[7,2] else [topic]),
            "decision_option_ids":option_ids,"decision_context_role":True}
    branches=[branch("v80_career","Професійний контекст обох варіантів","CAREER_OFFICE","CAREER",[10],root,[current,change]),
              branch("v80_current_resources","Власні ресурси — фінансовий контекст теперішнього становища","OWN_RESOURCES","MONEY",[2],root,[current])]
    links=[{"option_id":current,"role_id":"v80_current_resources","relation":"CURRENT_RESOURCES_CONTEXT"},
           {"option_id":current,"role_id":"v80_career","relation":"SHARED_CAREER_CONTEXT"},
           {"option_id":change,"role_id":"v80_career","relation":"SHARED_CAREER_CONTEXT"}]
    if mode=="OFFER_CONFIRMED":
        branches.extend([
            branch("v80_employer","Інша сторона — роботодавець за підтвердженою пропозицією","PARTNER","PARTNER",[7],root,[change]),
            branch("v80_offer_resources","Ресурси роботодавця за пропозицією — H2 від H7","OWN_RESOURCES","MONEY",[7,2],"v80_employer",[change]),
            branch("v80_duties","Умови та обов’язки запропонованої роботи","SERVICE","SERVICE",[6],root,[change])])
        links.extend([{"option_id":change,"role_id":"v80_employer","relation":"CONFIRMED_OFFER_COUNTERPARTY"},
                      {"option_id":change,"role_id":"v80_offer_resources","relation":"OFFER_RESOURCE_CONTEXT"},
                      {"option_id":change,"role_id":"v80_duties","relation":"OFFER_DUTIES_CONTEXT"}])
    d.update(mode=mode,status="OFFER_CONTEXT_BOUND" if mode=="OFFER_CONFIRMED" else "NEXT_OFFER_NOT_IDENTIFIED",
        source=deepcopy(SOURCE) if mode=="OFFER_CONFIRMED" else None,
        links=links,role_ids=[b["id"] for b in branches],financial_prediction_certified=False,
        author_specific_alternatives_certified=False)
    out.update(branches=branches,axis=None,logic="INDEPENDENT",order=[],direction=None,
        combined_event_policy=False,authority="OPERATOR_CONFIRMED_CONTEXTUAL_ANALOGY_NOT_CERTIFIED")
    return out

def scope_text(d):
    if not isinstance(d,dict):return ""
    if d.get("kind")=="EMPLOYMENT_FINANCIAL":
        if d.get("mode")=="OFFER_CONFIRMED":
            return ("Порівнюються два варіанти роботи. Для поточного становища розглядаються власні ресурси H2; "
                    "для підтвердженої пропозиції — ресурси роботодавця H8 (другий від H7). "
                    "H10 є спільним професійним контекстом, H6 описує обов’язки. "
                    "Це контекстна аналогія з прикладом Лавуа про реальну пропозицію, а не формула зарплати. "
                    "Незалежний фінансовий прогноз і фактичний переможець не встановлені.")
        if d.get("mode")=="NO_CONCRETE_OFFER":
            return ("Конкретної нової пропозиції ще немає. Розраховано професійний контекст H10 та власні ресурси H2. "
                    "Окрему фінансову сторону майбутнього роботодавця не визначено. Порівняльний прогноз доходів не сформовано.")
        return "Потрібно підтвердити, чи існує конкретна пропозиція роботи; фінансові ролі поки не прив’язані."
    if d.get("kind")=="FINANCIAL":
        return "Фінансовий критерій розпізнано, але підтвердженої моделі зіставлення доходів немає. Загальний стан планет не замінює фінансовий висновок."
    if d.get("status")=="SHARED_HOUSE_BINDING":
        return "Обидві альтернативи мають спільну прив’язку дому; незалежний порівняльний висновок не встановлено."
    if d.get("status")=="CRITERION_NOT_BOUND":
        return "Критерій не прив’язано до підтримуваної символічної шкали; переможець не визначається."
    return ""

def suppress_unmapped_comparison(report):
    """No generic axis winner may leak into a financial comparison."""
    p=report.get("plan") or {};d=p.get(KEY) or {}
    if p.get("intent")!="COMPARISON" or d.get("status")=="SYMBOLIC_AXIS_READY":return report
    if not d:return report
    for sys in (report.get("systems") or {}).values():
        for item in ((sys.get("synthesis") or {}).get("comparison") or {}).values():
            item.update(status="REAL_WORLD_CRITERION_NOT_MAPPED",selected_axis=None,selected=None,axes={},real_world_winner=None)
    primary=(report.get("systems") or {}).get("REGIOMONTANUS") or {}
    if primary.get("synthesis"):
        report["synthesis"]=primary["synthesis"]
        report["combined_symbolic_comparison"]=primary["synthesis"].get("comparison")
    report["combined_comparison_winner"]=None
    return report
