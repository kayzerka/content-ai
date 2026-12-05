"""Approved lecture-based first-sale method shared by CRM and editorial planner.

The calendar is editorial, not a timed DM sequence. No prices, bonus names,
publication counts (except day zero), or delivery permissions are inferred.
"""
import json
from datetime import timedelta
from fastapi import HTTPException

KEY = "stories_first_sale_4d_v1"
NAME = "Продаж через Stories — 4 дні"
DAYS = (
    {"day":0,"stage":"intrigue","title":"Інтрига","blocks":["Одна коротка сторіс: повідомити, що підготували щось цікаве; розкрити завтра.","Клікабельний вогник."],"cta":"🔥"},
    {"day":1,"stage":"offer","title":"Відкриття продажів","blocks":["Показати реальні реакції дня 0.","Розкрити пропозицію, для кого продукт, його цінність і результат.","Бонус коротко, на одній сторіс, якщо є.","Пропозиція діє три дні.","Клікабельний плюсик для заявки.","Написати тим, хто поставив плюсик; показати справжні реакції, запити та оплати."],"cta":"+"},
    {"day":2,"stage":"objections","title":"Підтримка продажів","blocks":["Показати реальну зацікавленість та подякувати за запитання.","Нагадати дату завершення.","Повторити продукт, аудиторію та цінність.","Відповісти на фактичні питання."],"cta":None},
    {"day":3,"stage":"close","title":"Закриття продажів","blocks":["Повідомити, що сьогодні останній день.","Повторити аудиторію, цінність, ціну та що отримує клієнт.","Звернутися до тих, хто вагається, показати справжні докази.","Фінальний CTA; нагадати тим, хто реагував, не писати пасивним глядачам.","Повідомити про закриття."],"cta":None},
)
RULES = (
    "Одна думка на одну сторіс; короткий хук на початку.",
    "Проста мова, розмовний стиль як із подругою; не перевантажувати текстом.",
    "Два, максимум три шрифти, єдина палітра, читабельність і контраст.",
    "Чергувати відео та фото-текст; бажано не більше двох розмовних поспіль без тексту, три — виняток.",
    "Кожен сторітелінг завершується конкретною дією.",
    "Кількість сторіс дня 1–3 визначає оператор, лекція не встановлює числа.",
    "Використовувати лише справжні реакції, запитання, відгуки та оплати; за відсутності доказів не вигадувати їх.",
)
DIRECT = (
    "Вогник дня 0: зафіксувати інтерес, не підміняти реакцію заявкою.",
    "Плюсик на пропозиції: почати діалог із посиланням на конкретну сторіс.",
    "З'ясувати актуальний запит; після відповіді пов'язати продукт із запитом і запропонувати формат.",
    "Дочекатися згоди; відповісти на питання; після згоди домовитися про оплату.",
    "На завершальному етапі нагадати зацікавленим, що ставили плюсик або лайк; не писати тим, хто лише переглянув.",
    "Без автоматично вигаданих інтервалів, повторів, знижок, безоплатних пробних послуг, реквізитів чи додаткових продуктів.",
)

def method():
    return {"id":KEY,"name":NAME,"scenario":"first_sale","days":list(DAYS),"rules":list(RULES),"direct":list(DIRECT),
            "optional_day_four":"Лише за окремим рішенням оператора, якщо продажі йдуть повільно: кейси, особисті історії, відгуки."}

def validate_editorial_plan(plan):
    """Validate AI's method-specific four-day plan before relaxing the generic duration rule."""
    if not isinstance(plan, list) or len(plan) != len(DAYS):
        return ["invalid_stories_four_day_plan"]
    for entry, expected in zip(plan, DAYS):
        if (not isinstance(entry, dict)
            or type(entry.get("day")) is not int
            or entry["day"] != expected["day"]
            or entry.get("stage") != expected["stage"]
            or not isinstance(entry.get("text"), str)
            or not entry["text"].strip()):
            return ["invalid_stories_four_day_plan"]
    return []


def campaign_quality_issues(payload, product, generic_validator, algorithm=None):
    """Retain every generic safety/quality rule except the incompatible seven-day duration."""
    issues = list(generic_validator(payload, product))
    if algorithm != KEY:
        return issues
    plan_issues = validate_editorial_plan(payload.get("editorial_plan") if isinstance(payload, dict) else None)
    if plan_issues:
        return issues + plan_issues
    return [issue for issue in issues if issue != "missing_seven_day_plan"]


def crm_method(report):
    return report.get("sales_algorithm") if isinstance(report,dict) else None

def validate_selection(scenario, algorithm, channel):
    if algorithm and (algorithm != KEY or scenario != "first_sale" or channel not in ("instagram","all")):
        raise HTTPException(422,"Алгоритм Stories доступний лише для першого продажу в Instagram.")

def bound_campaign(db,draft):
    if not draft.sales_algorithm:
        return None
    if draft.sales_algorithm != KEY or draft.days != 4 or draft.platforms != ["instagram"] or draft.all_products or len(draft.product_ids)!=1:
        raise HTTPException(422,"Алгоритм потребує 4 днів, Instagram і одного продукту.")
    counts=draft.story_counts
    if not isinstance(counts,list) or len(counts)!=4 or counts[0]!=1 or any(type(n) is not int or n<1 for n in counts):
        raise HTTPException(422,"День 0 — одна сторіс. Вкажіть кількість для днів 1–3.")
    if not draft.crm_campaign_id:
        raise HTTPException(422,"Оберіть CRM-воронку з цим алгоритмом.")
    row=db.execute("SELECT id,title,product_id,scenario,channel,blocks_json,report_json FROM crm_marketing_campaign_drafts_v3 WHERE id=?",(draft.crm_campaign_id,)).fetchone()
    if not row:
        raise HTTPException(422,"CRM-кампанію не знайдено.")
    r=dict(row)
    report=json.loads(r.pop("report_json"))
    if crm_method(report)!=KEY or r["scenario"]!="first_sale" or r["product_id"]!=draft.product_ids[0] or r["channel"] not in ("instagram","all"):
        raise HTTPException(422,"Воронка, продукт або алгоритм не збігаються.")
    r["blocks"]=json.loads(r.pop("blocks_json"))
    r["offer"]=report.get("sales_offer","")
    return r

def plan_context(db,draft):
    bound=bound_campaign(db,draft)
    if not bound:
        return {}
    days=[dict(d,date=(draft.start_date+timedelta(days=d["day"])).isoformat(),story_count=draft.story_counts[d["day"]]) for d in DAYS]
    return {"sales_method":method(),"sales_days":days,"linked_crm_campaign":bound}

def annotate_plan(items,draft):
    if not draft.sales_algorithm:
        return items
    days={(draft.start_date+timedelta(days=i)).isoformat():i for i in range(4)}
    for date,i in days.items():
        rows=[x for x in items if x["date"]==date]
        if len(rows)!=draft.story_counts[i]:
            raise HTTPException(422,f"День {i}: очікується {draft.story_counts[i]} Stories, отримано {len(rows)}.")
        if any(x["platform"]!="instagram" or x["format"].strip().casefold() not in ("story","stories","сторіс") for x in rows):
            raise HTTPException(422,"Методика використовує лише Instagram Stories.")
        for n,row in enumerate(rows,1):
            row.update(campaign_day=i,stage=DAYS[i]["stage"],story_index=n)
    return sorted(items,key=lambda x:(x["campaign_day"],x["story_index"]))

def direct_guidance(campaign):
    if campaign.get("sales_algorithm")!=KEY:
        return ""
    return "\\nFor this Stories first-sale campaign only, the approved lecture method overrides generic consultation-first and trial defaults. This is a response to actual interest in a published offer, not cold outreach. " + " ".join(DIRECT) + " Follow the approved offer in sales_offer. No invented price, payment or booking; wait for explicit agreement. Do not automatically offer a free horary question or redirect to a different product."


def prior_events(db,cid,before_date):
    """Only attributed, real prior-day events; no personal identifiers or claims."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marketing_event_v1'").fetchone():
        return []
    rows=db.execute("""SELECT e.event_type,e.comment_text,c.brief_json
        FROM marketing_event_v1 e JOIN marketing_publication_v1 p ON p.id=e.publication_id
        JOIN marketing_content_v1 c ON c.id=p.content_id
        WHERE e.campaign_id=? AND e.status IN ('ATTRIBUTED_REVIEW_REQUIRED','ANALYTICS_ONLY')
        ORDER BY e.received_at""",(cid,)).fetchall()
    result=[]
    for kind,comment,brief in rows:
        meta=json.loads(brief)
        if meta.get("date","9999")>=before_date:
            continue
        result.append({"day":meta.get("campaign_day"),"event_type":kind,
            "message":comment if kind in ("message","comment") else None})
    return result

def story_reaction_role(brief,event_type,text):
    """Classify a verified attributed reaction, not a passive view or aggregate."""
    if event_type=="referral":
        return "request" if brief.get("campaign_day") in (1,2,3) else "ignore"
    if event_type not in ("message","reply","comment","like"):
        return "ignore"
    day=brief.get("campaign_day")
    text=(text or "").strip()
    if day==0:
        return "interest"
    if __import__("re").search(r"\b(стоп|stop|не пишіть|не пиши|не цікаво|не цікавить|не треба)\b",text.casefold()):
        return "ignore"
    if day in (1,2,3) and text in ("+","➕"):
        return "request"
    if day in (1,2,3) and event_type in ("message","reply","comment") and any(ch.isalpha() for ch in text):
        return "review_question"
    if day==3 and event_type=="like":
        return "reminder_review"
    return "interest"


DIRECT_COPY_KEYS=("opening","offer","question","payment")

def direct_graph(copy):
    """Fixed lecture goals, AI-authored reviewable wording, no timed broadcasts."""
    if not isinstance(copy,dict) or set(copy)!=set(DIRECT_COPY_KEYS) or any(
        not isinstance(copy[k],str) or not copy[k].strip() or len(copy[k])>1000 for k in DIRECT_COPY_KEYS):
        raise HTTPException(422,"AI не повернув повний сценарій Direct за методикою.")
    spec=[
        ("message","Початок діалогу",copy["opening"],"Послатися на реакцію на пропозицію, з'ясувати запит."),
        ("wait","Чекаємо запит","Чекати фактичної відповіді.","Не надсилати наступну пропозицію без відповіді."),
        ("branch","Відповідь клієнта","Визначити зміст відповіді.","Запит, питання або відмова."),
        ("message","Персональна пропозиція",copy["offer"],"Пов'язати формат із запитом та запитати, чи підходить."),
        ("wait","Чекаємо рішення","Чекати фактичної відповіді.","Не вважати інтерес згодою."),
        ("branch","Рішення клієнта","Визначити згоду, питання чи відмову.","До оплати переходити лише після згоди."),
        ("message","Відповідь на питання",copy["question"],"Відповісти на конкретне питання, не вигадувати умов."),
        ("message","Домовитися про оплату",copy["payment"],"Після явної згоди узгодити оплату за перевіреними умовами."),
        ("end","Завершення діалогу","Завершити; не тиснути.","Оплата має підтверджуватися фактично, не самим повідомленням."),
        ("message","Питання перед пропозицією",copy["question"],"Відповісти на питання; повернутися до з’ясування запиту, не перескакувати до оплати."),
    ]
    nodes=[dict(id=f"campaign_{i}",kind=k,title=t,text=text.strip(),goal=g,
                delay_seconds=0,response_timeout_seconds=0,x=40+i%3*310,y=55+i//3*175,
                attachment="",branchA="",branchB="") for i,(k,t,text,g) in enumerate(spec)]
    edges=[dict(**{"from":f"campaign_{a}","to":f"campaign_{b}","label":l})
           for a,b,l in [(0,1,"очікувати"),(1,2,"відповідь"),(2,3,"запит"),(2,9,"питання"),(2,8,"відмова"),
                         (3,4,"очікувати"),(4,5,"відповідь"),(5,7,"згода"),(5,6,"питання"),(5,8,"відмова"),
                         (6,4,"очікувати"),(7,8,"узгоджено"),(9,1,"очікувати")]]
    graph={"nodes":nodes,"edges":edges,"execution_enabled":False,"conversation_mode":"adaptive_v1","media_files_embedded":False}
    from crm_campaign_graph_engine_v1 import compile_graph
    compile_graph(graph)
    return graph


def rolling(campaign):
    return campaign.get("draft",{}).get("sales_algorithm")==KEY and campaign.get("status") in ("SCHEDULED","ACTIVE","PAUSED")

def task_locked(db,tid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marketing_publication_v1'").fetchone():
        return False
    return bool(db.execute("SELECT 1 FROM marketing_publication_v1 WHERE content_id=?",(tid,)).fetchone())
