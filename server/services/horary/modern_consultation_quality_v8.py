"""V8: improve reviewed consultation prose using the existing V7 table evidence.
No new doctrine, no numerical strength, no change to the Engine judgment.
"""
import copy,json,re
from . import modern_table_graph_consultation_v7 as v7
from . import modern_material_coverage_v1 as cov
VERSION="HORAR_CONSULTATION_QUALITY_V8"
PREFIX=cov.PREFIX
FACTOR_NAMES={"domicile":"власна обитель","exaltation":"екзальтація","triplicity":"трипліцитет","term":"терм","face":"фас","detriment":"вигнання","fall":"падіння"}
FACTOR_STEMS={"domicile":r"обител|володін","exaltation":r"екзальтац","triplicity":r"трипліцитет","term":r"\bтерм","face":r"\bфас|декан","detriment":r"вигнан|ущерб","fall":r"падін"}
MOTION={"GREEN":"прямий рух (зелена D)","RED":"ретроградний рух (червона R)","NEUTRAL":"не встановлювати D/R за кольором"}
def table_plan(packet,fixed=()):
    facts=packet.get("facts",{});sections=packet.get("sections",{})
    evidence=facts.get(v7.FID) or {}
    rows={r["id"]:r for r in evidence.get("rows",[]) if r.get("kind")=="PLANET" and r.get("id") in cov.NAMES}
    targets={}
    def assign(section,planet):
        if section in fixed or section not in sections or v7.FID not in sections[section] or planet not in rows:return
        targets.setdefault(section,[])
        if planet not in targets[section]:targets[section].append(planet)
    # Named role data is supplied by the actual packet, not a fixed planet list.
    for i in range(3):
        f=facts.get(cov.fid(i)) or {}
        pair=(f.get("pair_context") or {}).get("pair") or []
        if i==0 and len(pair)==2:
            assign("BRANCH_0",pair[0]);assign(cov.section(i),pair[1])
        elif i==1 and len(pair)==2:assign(cov.section(i),pair[1])
    named=any(facts.get(cov.fid(i)) for i in range(3))
    if not named:
        role_table=(facts.get(PREFIX+"PRIMARY_ROLES") or {}).get("role_table") or {}
        for role in role_table.values():
            if isinstance(role,dict):
                assign("ARGUMENTS",role.get("primary_ruler"))
        for section,ids in sections.items():
            if not section.startswith("BRANCH_"):continue
            for fid in ids:
                if not fid.startswith(PREFIX+"SCOPED_BRANCH_"):continue
                f=facts.get(fid) or {}
                pair=f.get("pair") or []
                if not pair:
                    pair=list((f.get("planets") or {}).keys())
                for planet in pair:assign(section,planet)
    if "CONSULTATION_MOON" in sections:assign("CONSULTATION_MOON","Moon")
    else:assign("PRIORITY","Moon")
    # Assign a planet's condition once, but preserve distinct branch/role
    # arguments in the existing writer/validator contract.
    seen=set();plan={}
    for section,planets in targets.items():
        for planet in planets:
            if planet in seen:continue
            seen.add(planet);r=rows[planet];t=r.get("table_v4_archived") or {}
            known=t.get("active_factors") or {}
            if t.get("availability")!="ARCHIVED_NATIVE_V6":
                continue
            positive=[k for k in ("domicile","exaltation","triplicity","term","face") if known.get(k) is True]
            negative=[k for k in ("detriment","fall") if known.get(k) is True]
            plan.setdefault(section,[]).append({
                "planet":planet,"name":cov.NAMES[planet],
                "positive_factors":[FACTOR_NAMES[k] for k in positive],
                "negative_factors":[FACTOR_NAMES[k] for k in negative],
                "positive_keys":positive,"negative_keys":negative,
                "unknown_factors":[FACTOR_NAMES[k] for k in FACTOR_NAMES if known.get(k) is None],
                "motion":MOTION.get(t.get("motion_color")),
                "active_traditional_display_factors":[FACTOR_NAMES[k] for k in ("triplicity","term","face") if k in positive],
                "inactive_factors":[FACTOR_NAMES[k] for k in FACTOR_NAMES if known.get(k) is False],
                "minor_factor_authority":"COMPUTED_TABLE_DISPLAY_NOT_INDEPENDENT_MODERN_EVENT_VOTE",
                "occupied_house":r.get("occupied_house"),"sign":r.get("sign")
            })
    return plan

def evidence_layers(packet):
    """Display activation and doctrinal admission are different predicates."""
    table=(packet.get("facts",{}).get(v7.FID) or {})
    native={r["id"]:r.get("table_v4_archived") or {} for r in table.get("rows",[]) if r.get("kind")=="PLANET"}
    out={}
    for section,ids in packet.get("sections",{}).items():
        if not section.startswith("BRANCH_"):continue
        for fid in ids:
            if not fid.startswith(PREFIX+"SCOPED_BRANCH_"):continue
            fact=packet["facts"].get(fid) or {}
            for planet,condition in (fact.get("planets") or {}).items():
                t=native.get(planet,{})
                active=t.get("active_factors") or {}
                available=t.get("availability")=="ARCHIVED_NATIVE_V6"
                out.setdefault(section,{})[planet]={
                    "table_state":{k:("ACTIVE" if active.get(k) is True else "INACTIVE" if active.get(k) is False else "UNKNOWN")
                                   for k in FACTOR_NAMES} if available else None,
                    "table_available":available,
                    "doctrinal_minor_factors_not_evaluated":condition.get("modern_unresolved",[]),
                    "sign":condition.get("sign"),"element":condition.get("element"),"modality":condition.get("modality"),
                    "symbolic_process_gloss":condition.get("process")}
    return out

LAYER_RULES=(
    " EVIDENCE_LAYERS_V8_R2: A computed table factor and doctrinal admission are different predicates. "
    "The table_v4_archived active_factors TRUE/FALSE/NULL exclusively determine ACTIVE/INACTIVE/UNKNOWN of a visible factor. "
    "In the scoped branch modern_dignity NULL and modern_unresolved mean the separate doctrinal assessment did not evaluate that factor; they do not mean the native table is unknown. "
    "An active traditional minor factor (triplicity, term, face) is a real active positive table factor, but is not an independent modern event vote. "
    "Do not call it reference-only, inactive, unknown or absent when the table says TRUE. "
    "An inactive factor is not unknown; an unknown factor is not inactive. "
    "A table with no active positive or negative factors does not establish overall neutrality, complete strength, or an absence of other obstacles. "
    "Use the actual question to explain the decisive material positive and negative factors, not every unresolved item. "
    "When discussing an unevaluated doctrinal factor explicitly identify the DOCTRINAL assessment, not the table. "
    "For zodiac process gloss, FIRE/MUTABLE may naturally be rendered as 'вогняний/мінливий (мутабельний)' and 'активність/адаптація до змін'. "
    "These are symbolic interpretations of the actual sign/element/modality, not properties calculated by the affetics table. "
    "Do not attribute the process gloss to that table, or treat a correct ordinary paraphrase of element/modality as a contradiction. "
    "No new event vote, factual prediction or invented active factor. "
)
def writer_policy(packet,correction,fixed):
    plan=table_plan(packet,fixed)
    preserved=set((correction or {}).get("preserved_sections",[]))
    plan={k:v for k,v in plan.items() if k not in preserved}
    return (
      "\n"+VERSION+" — ЯКІСТЬ КОНСУЛЬТАЦІЇ. Це пояснення для живої людини, не протокол розрахунку. "
      "Звертайся безпосередньо на «ви», не називай людину кверентом. Почни з того, кого представляє планета; "
      "далі конкретне свідчення, його просте значення саме для запитання та внесок або обмеження висновку. "
      "Наприклад, взаємну рецепцію пояснюй як символічну взаємну підтримку двох ролей, а не взаємні почуття. "
      "Термін можна назвати один раз і одразу пояснити; не створюй словника. "
      "Не кажи «власна роль пряма», «символічний контекст виражений інакше», «структура карти», якщо не пояснюєш, у чому саме різниця. "
      "Уникай протокольних фраз «геометрія не є прийнятим контактом», «числовий пошук не вичерпний» у кожному абзаці. "
      "Для непідтвердженого контакту достатньо природного речення «у перевіреному інтервалі точного аспекту не знайдено»; "
      "це не означає, що аспект неможливий. Не перелічуй найближчі не допущені аспекти, якщо вони не потрібні для аргументу. "
      "Пояснюй графік за фактичними даними аспектів: назви учасників, тип контакту та його символічне значення, "
      "відрізняй точну астрономічну геометрію від допущеного механізму події. Не стверджуй, що особисто бачиш екран. "
      "У розділі про Місяць пиши «Місяць не перебуває без курсу», якщо статус NOT_VOC; "
      "спалення пояснюй як традиційний символічний стан, не фізіологічний ефект. "
      "Не повторюй дату астрономічного аспекту в розділі про час; якщо одиниця часу невідома, скажи це коротко. "
      "У підсумку зістав головні свідчення, відповідай на конкретне запитання, не переповідай весь аналіз. "
      "Одне загальне застереження у розгорнутій консультації достатнє, але локальне обмеження конкретного доказу має залишитися. "
      "Коротка відповідь CLIENT_EXPLANATION незалежна від розгорнутої: конкретний контраст або основна причина, "
      "без повтору висновку двічі; збережи існуючу довжину, обов’язкове медичне обмеження та прийнятий статус. "
      "Не виводь нових прогнозів, мотивів або реальних дат. Не змінюй обов’язкові розділи чи fact_ids. "
      "ТАБЛИЦЯ: нижче призначені фактичні стани основних планет, узяті тільки з table_v4_archived. "
      "У відповідному розділі назви щонайменше один активний позитивний фактор і один активний негативний фактор, "
      "якщо вони є у конкретної планети; поясни їх значення для її ролі. "
      "Якщо позитивних або негативних факторів немає, не вигадуй їх і не виводь загальну слабкість з порожнього списку. "
      "Трипліцитет, терм і фас можуть бути активними позитивними факторами таблиці, але не самостійними сучасними підтвердженнями події. "
      "Посилання на управителя знака не означає власну гідність. Не називай невідомий фактор активним або відсутнім. "
      "У доречному місці поясни червону R / зелену D, коли рух підтверджено; прямий рух не усуває перешкод, ретроградність не є відмовою. "
      "Шкали показують фактори, не загальну силу; жодних балів і відсотків. "
      "Не перетворюй таблицю на перелік усіх планет. План аргументів за розділами: "+json.dumps(plan,ensure_ascii=False)+
      "\nУсі попередні фактологічні, структурні та медичні обмеження залишаються чинними. "
      "Цей стиль має пріоритет лише над старими вимогами повторювати технічний звіт. "
      "Далі поверни саме JSON-контракт генератора, а не Markdown або схему рев’юера."
      +LAYER_RULES+"\nРозмежовані джерела фактичних ознак: "+json.dumps(evidence_layers(packet),ensure_ascii=False))

def review_policy(packet,draft,fixed):
    plan=table_plan(packet,fixed)
    return (
      "\n"+VERSION+" — independent consultation quality review, in addition to all existing factual checks. "
      "A paragraph that merely lists parameters without explaining why the material evidence matters for this question "
      "does not fulfill its interpretation task. Check the actual meaning, not the presence of astrology terms alone. "
      "Check the assigned table factors below against the cited immutable facts; require at least one active positive and one active negative "
      "where the respective list is nonempty, with a meaningful explanation for that specific planet and role. "
      "Traditional reference factors cannot be treated as new event votes. Unknown factors remain unknown. "
      "Do not require invented factors, numeric strength, or repetition of the same planet's condition across sections. "
      "Check that exact named contacts and limits remain correct. Check that the summary compares the decisive evidence, not simply restates inventory. "
      "Reject material missing interpretation, ambiguous conclusion or unsupported factual implication using the existing issue kinds, "
      "exact quote and allowed citation/slot rules. Do not invent a new issue kind or reject stylistic synonyms. "
      "A necessary repeated scope limit is not an error. Mere verbosity or personal taste is not a factual contradiction. "
      "Use the existing response JSON only; never output a rewritten consultation or automatically PASS. "
      "Assigned table evidence: "+json.dumps(plan,ensure_ascii=False)
      +LAYER_RULES+
      "Review semantic meaning, not literal equivalence to a gloss. A correct statement that a factor is not evaluated in the separate doctrinal assessment is NOT a contradiction of a computed table factor. "
      "A statement about table activation must agree with the table. If the text fails to distinguish the two and changes the meaning, reject it. "
      "Do not infer a claim about a pending active factor from the word 'невизначений' alone; inspect the attributed source and actual claim. "
      "Apply the normal independent review and reject real substantive errors with exact quotes and allowed citations. "
      "Source-layer map: "+json.dumps(evidence_layers(packet),ensure_ascii=False))

def quality_validate(packet,draft,fixed):
    """Additional narrow local gates; all V7 validations have already run."""
    rows={r["section"]:r for r in draft["paragraphs"]}
    for section,entries in table_plan(packet,fixed).items():
        t=rows[section]["text"].casefold()
        for e in entries:
            planet=e["planet"];stem=r"міся[цьц]" if planet=="Moon" else cov.STEMS[planet]
            if not re.search(stem,t):
                raise ValueError(section+": V8 explain actual table condition of "+e["name"])
            for label in ("positive_keys","negative_keys"):
                keys=e[label]
                if keys and not any(re.search(FACTOR_STEMS[k],t) for k in keys):
                    raise ValueError(section+": V8 missing active "+label+" for "+e["name"]+": "+", ".join(FACTOR_NAMES[k] for k in keys))
    seen={}
    for k,row in rows.items():
        if k in fixed or k in ("ANSWER","CLIENT_EXPLANATION","GEOMETRY","AUTHORS","POINT_CONTEXT"):continue
        t=row["text"].casefold()
        if re.search(r"курс\w*\s+без\s+(?:курс\w*|рух\w*)\s+немає",t):
            raise ValueError(k+": V8 use natural lunar-course wording according to actual VOC state")
        for sentence in re.split(r"(?<=[.!?])\s+",t):
            key=" ".join(sentence.split()).strip(" .!?")
            # Long verbatim repetition only. The reviewer handles semantic overlap.
            if len(key)<85:continue
            if key in seen and seen[key]!=k:
                raise ValueError(k+": V8 duplicated sentence from "+seen[key]+"; explain only this section's contribution")
            seen[key]=k
    return draft

def project(result):
    if result.get("mode")!="AI_VALIDATED_PROSE" or result.get("expert_review")!={"accepted":True,"issues":[]}:return result
    if result.get("consultation_presentation_contract")!=v7.VERSION:return result
    # Preserve exact independently reviewed paragraph texts and citation IDs.
    # Only reorder existing visible sections; never rewrite a reviewed answer.
    sections=copy.deepcopy(result.get("consultation_sections") or [])
    if not sections:return result
    def category(s):
        sid=s.get("id","")
        if sid in ("consultation_conclusion","consultation_combined","v7_synthesis","v7_named_partner_context"):return 2
        if sid in ("consultation_timing","v7_timing"):return 1
        return 0
    sections=sorted(sections,key=category)
    for s in sections:
        if s.get("id")=="synthesis" and s.get("title","").startswith("Відповідь клієнту — перше: "):
            s["title"]="Перше — дивимося на "+s["title"].split(": ",1)[1]
    out=dict(result)
    out["sections"]=sections
    out["consultation_sections"]=sections
    out["technical_expert_paragraphs"]=[r for s in sections for r in s["paragraphs"]]
    out["consultation_text"]="\n\n".join(s["title"]+"\n"+"\n\n".join(r["text"] for r in s["paragraphs"]) for s in sections)
    out["consultation_quality_contract"]=VERSION
    return out
