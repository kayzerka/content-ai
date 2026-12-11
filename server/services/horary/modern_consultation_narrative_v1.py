"""Reviewed consultation projection: actual chart roles, no duplicate raw
report. Compact PDF text stays backward compatible. No medical forecast."""
import copy,json,re
from math import isfinite
from . import modern_material_coverage_v1 as cov
from . import ai_affetics_17_v1 as aff
from . import modern_voc_gate as voc
VERSION="HORAR_CONSULTATION_NARRATIVE_V1"
Q=cov.PREFIX+"QUESTION";J=cov.PREFIX+"PRIMARY_JUDGMENT"
MOON=cov.PREFIX+"CONSULTATION_LUNAR_GEOMETRY"
SECTION="CONSULTATION_MOON"
SIGNS={"Aries":"Овен","Taurus":"Телець","Gemini":"Близнюки","Cancer":"Рак","Leo":"Лев","Virgo":"Діва","Libra":"Терези","Scorpio":"Скорпіон","Sagittarius":"Стрілець","Capricorn":"Козоріг","Aquarius":"Водолій","Pisces":"Риби"}
AUTH="AI_REVIEWED_SYMBOLIC_INTERPRETATION"

def named(p):
    return cov.partner.FID in p.get("facts",{}) and all(cov.fid(i) in p["facts"] for i in range(3))

def lunar_fact(a):
    dc=a["doctrine_comparison"];m=dc["contextual_judgment_v78"]["modern_primary"]
    view=dc["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    planets=view["planet_facts"];epoch=a["chart"]["jd_ut"]
    gate=voc.archived_gate(a)
    sun=planets["Sun"]["longitude"];moon=planets["Moon"]["longitude"]
    separation=abs((moon-sun+180)%360-180)
    b=m["systems"]["REGIOMONTANUS"]["PRIMARY"];c=b["conditions"]["Moon"]
    fact={"epoch_jd":epoch,"system":"REGIOMONTANUS","moon":copy.deepcopy(c),
          "sun_distance_deg":separation,"combustion_within_8_5_deg":c.get("combustion_within_8_5_deg"),
          "gate":copy.deepcopy(gate),"contacts":[],"contact_detail_status":"UNAVAILABLE",
          "authority":"ASTRONOMICAL_GEOMETRY_ONLY_NO_NEW_EVENT_VOTE","terminal_authority":False}
    ev=gate.get("evidence",{});end=ev.get("sign_exit_jd")
    # Old descriptive archives retain the count and first contact, not
    # identities. Recover details only at the identical verified epoch.
    # This never recalculates or changes the stored chart or its judgment.
    if gate["status"]!="NOT_VOC" or type(end) not in (int,float) or not epoch<end<=epoch+4:
        return fact
    try:
        from horary_engine.aspects import MAJOR_ASPECTS
        from horary_engine.dynamic_ephemeris import find_dynamic_exact_aspect
        chart=aff.matching_native_chart(a,planets,view["cusps"],epoch)
        contacts=[]
        for p in sorted(voc.PLANETS-{"Moon"}):
            for name,angle in MAJOR_ASPECTS:
                hit=find_dynamic_exact_aspect(chart,"Moon",p,aspect_name=name,aspect_angle_deg=angle,max_days=end-epoch,doctrine_id="MODERN_10")
                if hit is None:continue
                if hit.dynamically_verified is not True:raise ValueError("Unverified lunar root")
                jd=hit.jd_ut
                if epoch-voc.EPS<=jd<end-voc.EPS:
                    contacts.append({"planet":p,"aspect":name,"jd_ut":jd,"days_from_chart":jd-epoch})
        contacts.sort(key=lambda e:e["jd_ut"])
        if len(contacts)!=ev.get("contact_count") or not contacts or abs(contacts[0]["jd_ut"]-ev["first_contact_jd"])>1e-6:
            raise ValueError("Lunar details do not match archived count and first contact")
        fact["contacts"]=contacts
        fact["contact_detail_status"]="VERIFIED_AT_MATCHED_ARCHIVE_EPOCH"
    except Exception as exc:
        # Explicit unavailable detail; never invent contact names.
        fact["contact_detail_error"]=type(exc).__name__+": "+str(exc)[:180]
    return fact

def prepare(p,a):
    if p is None or not named(p):return p
    if p["scope"]!="DESCRIPTIVE":raise ValueError("Named-role narrative scope mismatch")
    p=copy.deepcopy(p)
    p["facts"][MOON]=lunar_fact(a)
    if "BRANCH_0" not in p["sections"] or cov.partner.SECTION not in p["sections"]:
        raise ValueError("Missing existing reviewed consultation roles")
    for k,ids in (("BRANCH_0",[cov.fid(0)]),
                  (cov.partner.SECTION,[MOON])):
        p["sections"][k]=list(dict.fromkeys(p["sections"][k]+ids))
    # Reuse existing reviewed role paragraphs instead of generating a
    # second long duplicate. Only lunar context requires an additional row.
    p["sections"]={key:ids for key,ids in p["sections"].items()}
    ordered={}
    for key,ids in p["sections"].items():
        if key==cov.partner.SECTION:ordered[SECTION]=[Q,J,MOON]
        ordered[key]=ids
    p["sections"]=ordered
    return p

def role_name(p,index):
    ctx=p["facts"][cov.partner.FID]["systems"]["REGIOMONTANUS"]["roles"]
    k=("SUBJECT","CHILDBEARING_TOPIC","QUESTION_REFERENCED_PARTNER")[index]
    return cov.NAMES[ctx[k]["planet"]]

def writing_rules(p):
    if "CLIENT_EXPLANATION" not in p.get("sections",{}):return ""
    general=(
      "\nHORAR_CONSULTATION_NARRATIVE_V1. The technical generated paragraphs will also be used as a readable, extended consultation, not copied together with the raw server report. "
      "Write for an actual client: address them respectfully as «ви», explain what a role represents, then the specific chart fact, then why it matters for this question. "
      "Use an explanatory walkthrough, not a glossary or an inventory. Explain technical terms the first time they are needed. "
      "Use idiomatic Ukrainian sign names (Лев, Водолій, Близнюки, Стрілець, Козоріг), never Лео or Акварій. "
      "Keep each paragraph focused; do not restate the same reception, contact count, timing limitation or chart fact in several sections. "
      "The compact CLIENT_EXPLANATION remains a separate PDF paragraph under its existing lexical/length contract. "
      "The longer consultation allows astrological vocabulary with an ordinary-language explanation. Preserve all adopted scope and factual limits.")
    if not named(p):return general
    lf=p["facts"][MOON];ctx=p["facts"][cov.partner.FID]
    plan={
      "BRANCH_0":"Перший крок: поясни клієнту, яка планета представляє його самого, яким домом управляє, у якому домі фактично розташована і чому це пов'язує її з темою питання. 2–3 речення. Не повторюй тут трин та рецепцію: це другий крок.",
      cov.section(0):"Другий крок: поясни планету теми материнства, її фактичне розташування, взаємний обмін домами/диспозиторами, якщо він є. Назви й поясни фактичну взаємну рецепцію за обителлю, точний аспект та його значення як астрологічної геометрії. Поясни просто, не стверджуй фізіологічної можливості. 3–5 речень.",
      cov.section(1):"Третій крок: поясни, чому для названого чоловіка потрібна окрема роль, назви його фактичного управителя, знак, дім розташування та рух, якщо відомий. Окремо поясни результат зіставлення з планетою клієнта: рецепцію й межі числового пошуку. Не приписуй чоловікові намірів.",
      cov.section(2):"Продовження третього кроку: коротко поясни друге зіставлення — планети теми материнства та названого чоловіка, його фактичну рецепцію і точний контакт або обмежений порожній пошук. Не повторюй усе попереднє; не роби висновку про плідність.",
      SECTION:"Четвертий крок: поясни Місяць як додатковий символічний контекст, фактичну відстань до Сонця, спалення лише якщо підтверджено геометричним критерієм, статус без курсу й усі перевірені контакти до виходу зі знака. Поясни, чому це важливо саме для структури карти, без перетворення на прогноз. Не вигадуй деталей, якщо вони недоступні.",
      cov.partner.SECTION:"Підсумок: зістав зв'язок клієнта з темою материнства з двома окремими зв'язками, що стосуються названого чоловіка. Поясни, чому це різні символічні свідчення, а не один загальний результат. Згадай запитаний період та особу, якщо вони є в питанні. Заверши одним природним поясненням, що карта не визначає настання вагітності, це не відповідь «ні» і медичні дані потрібні для фізіологічного питання. Медичну невизначуваність не пояснюй нестачею аспектів: вона зберігається за будь-якої карти."
    }
    # Include the observed details before generation, not merely a large
    # citation. No hard-coded planetary identities or outcome.
    return general+"\nThe following section-specific Ukrainian plan takes precedence over older stylistic instructions; keep existing structural and medical restrictions. "+json.dumps(plan,ensure_ascii=False)+"\nActual lunar evidence: "+json.dumps(lf,ensure_ascii=False)+"\nQuestion data: "+json.dumps(p["facts"][Q],ensure_ascii=False)+(
      "\nDo not quote a traditional numeric dignity score as MODERN_10 strength. Unknown modern numerical dignity is unknown. "
      "For this scope, one medical limitation is sufficient in the visible conclusion. Keep technical rows that are not in the visible consultation for audit. "
      "Do not repeat the fixed short client sentence in the long narrative.")

def review_rules(p):
    if not named(p):return ""
    return (
      "\nHORAR_CONSULTATION_NARRATIVE_V1: independently assess the new CONSULTATION_MOON row against its cited lunar fact. "
      "For verified matched-epoch contact details require the actual planets, actual aspect types, chronology and actual VOC state; distinguish them from event timing. "
      "Do not invent a contact if details are unavailable. A verified geometric combustion criterion describes chart condition, not a medical effect. "
      "Check the actual principal ruler and occupied house in BRANCH_0. In role-pair paragraphs check reception and contacts as before, plus any asserted sign, placement or motion. "
      "The longer paragraphs address the client directly and may explain technical terms; the compact CLIENT_EXPLANATION alone has its existing terminology ban. "
      "The named-role synthesis is a natural explanation, not a forecast or medical conclusion. Do not infer actual feelings or a positive/negative pregnancy outcome. "
      "Do not require every technical fact to be repeated in every section. Preserve the existing local-slot JSON review schema.")

def validate(p,draft):
    if not named(p):return draft
    rows={r["section"]:r for r in draft["paragraphs"]}
    row=rows.get(SECTION);f=p["facts"].get(MOON)
    if not row or not f or MOON not in row["fact_ids"]:
        raise ValueError("Missing consultation lunar evidence")
    t=row["text"].casefold()
    if "місяц" not in t and "місяць" not in t:raise ValueError("Explain actual Moon")
    if f.get("combustion_within_8_5_deg") is True and not re.search(r"спал|близьк|поблизу",t):
        raise ValueError("Explain lunar solar proximity")
    if f["gate"]["status"]=="NOT_VOC" and not re.search(r"курс|безкур",t):
        raise ValueError("Explain actual lunar course")
    if f["contact_detail_status"]=="VERIFIED_AT_MATCHED_ARCHIVE_EPOCH":
        for hit in f["contacts"]:
            if not re.search(cov.STEMS[hit["planet"]],t) or not re.search(cov.ASPECT_STEMS[hit["aspect"]],t):
                raise ValueError("Missing actual lunar contact "+hit["planet"]+" "+hit["aspect"])
    return draft

def reviewed_row(row):
    return {"text":row["text"],"fact_ids":list(row["fact_ids"]),"authority":AUTH}
def project(result):
    if result.get("mode")!="AI_VALIDATED_PROSE" or result.get("expert_review")!={"accepted":True,"issues":[]}:
        return result
    p=result.get("expert_evidence") or {};d=result.get("expert_draft") or {}
    if "CLIENT_EXPLANATION" not in p.get("sections",{}):return result
    rows={r["section"]:r for r in d.get("paragraphs",[])}
    if set(rows)!=set(p["sections"]):return result
    sections=[]
    def add(id,title,keys):
        actual=[reviewed_row(rows[k]) for k in keys if k in rows]
        if actual:sections.append({"id":id,"title":title,"authority":AUTH,"paragraphs":actual})
    if named(p):
        required=["BRANCH_0",cov.section(0),cov.section(1),cov.section(2),SECTION,cov.partner.SECTION]
        if MOON not in p["facts"] or any(k not in rows for k in required):return result
        validate(p,d)
        add("synthesis","Відповідь клієнту — перше: "+role_name(p,0),["BRANCH_0"])
        add("consultation_matter","Друге — дивимося на "+role_name(p,1),[cov.section(0)])
        add("consultation_counterpart","Третє — окремо розглядаємо "+role_name(p,2),[cov.section(1),cov.section(2)])
        add("consultation_moon","Четверте — дивимося на Місяць",[SECTION])
        add("consultation_conclusion","Який висновок можемо зробити?",[cov.partner.SECTION])
    else:
        # Same human-readable style for other categories, using their actual
        # reviewed sections and roles; never invent a named-partner template.
        branches=[k for k in rows if k.startswith("BRANCH_")]
        add("synthesis","Відповідь клієнту — що показує карта",["ZODIAC","ARGUMENTS"])
        for i,k in enumerate(branches):
            label=next((v.get("label") for fid in rows[k]["fact_ids"] if isinstance((v:=p["facts"].get(fid)),dict) and isinstance(v.get("label"),str)),None)
            add("consultation_branch_"+str(i+1),label or "Частина питання "+str(i+1),[k])
        add("consultation_priority","Додаткові свідчення та перебіг",["PRIORITY","POINT_CONTEXT"])
        add("consultation_combined","Як поєднуються свідчення",["SYNTHESIS"])
        add("consultation_timing","Що можна сказати про час",["TIMING"])
        add("consultation_conclusion","Який висновок можемо зробити?",["CLIENT_EXPLANATION"])
    if not sections:return result
    out=dict(result)
    out["consultation_presentation_contract"]=VERSION
    out["consultation_sections"]=sections
    out["consultation_text"]="\n\n".join(s["title"]+"\n"+"\n\n".join(r["text"] for r in s["paragraphs"]) for s in sections)
    # Preserve the exact old compact client_answer/client_explanation and
    # all reviewed draft, technical paragraphs and audit data for PDF.
    out["sections"]=sections
    return out
