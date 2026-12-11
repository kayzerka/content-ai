"""V73 read-only application boundary for the shared native symbolic kernel."""
from collections.abc import Mapping
from horary_engine.houses import resolve_turned_house
from horary_engine.universal_symbolic_v73 import assess,restore_chart,INTENTS
from .judgment_readiness_v72 import _semantic_graph

def d(x):return x if isinstance(x,Mapping) else {}
def house(x):return type(x) is int and 1<=x<=12

def select_roles(a):
    """Use actual archived house ownership; never ask an LLM for a ruler."""
    h=d(a.get("house_resolution"));target=h.get("radical_house")
    if not house(target):raise ValueError("No resolved matter house")
    md=d(a.get("semantic_metadata"));advisory=d(md.get("open_house_diagnostic"))
    c=d(md.get("semantic_contract_v75"))
    # HORAR_OWNER_ROUTE_V76: verify the explicitly archived owner role.
    if c.get("status")=="DERIVED_OWNER_SYMBOLIC_ONLY" and c.get("source")=="RECOMPUTED_TYPED_GRAPH":
        row=d(d(d(a.get("doctrine_comparison")).get("v75_contexts")).get("owner_event_geometry"))
        ps=d(row.get("significators"));asig=d(a.get("significators"))
        owner=d(asig.get("matter_owner"));matter=d(asig.get("quesited"))
        ra=d(ps.get("querent"));rb=d(ps.get("quesited"))
        if (row.get("version")=="HORAR_OWNER_ROUTE_V76" and house(c.get("subject_house"))
                and c.get("matter_house")==target and row.get("subject_house")==c["subject_house"]
                and row.get("event_house")==target and row.get("epoch_jd")==d(a.get("chart")).get("jd_ut")
                and row.get("status") in ("MATHEMATICAL_EVALUATED","SHARED_SIGNIFICATOR")
                and ra.get("radical_house")==owner.get("radical_house")==c["subject_house"]
                and rb.get("radical_house")==matter.get("radical_house")==target
                and row.get("principals")==[owner.get("planet"),matter.get("planet")]
                and [ra.get("planet"),rb.get("planet")]==row["principals"]):
            return c["subject_house"],target,"VERIFIED_ARCHIVED_ROLES","V76_ARCHIVED_OWNER_PAIR"
    if c.get("status") in ("DERIVED_OWNER_SYMBOLIC_ONLY","NON_EVENT_SYMBOLIC_ONLY") and house(c.get("subject_house")) and c.get("matter_house")==target:
        return c["subject_house"],target,"OPERATOR_HYPOTHESIS","V75_OWNER_OR_NON_EVENT_SYMBOLIC"
    if c.get("status") in ("SEMANTIC_CONTRACT_UNRESOLVED","LEGACY_PROPOSITION_CONFLICT"):
        raise ValueError("V75 semantic conflict requires operator review")
    sig=d(a.get("significators"))
    q=d(sig.get("querent"));m=d(sig.get("quesited"))
    if advisory:
        owner=advisory.get("matter_owner_house")
        if not house(owner):raise ValueError("Advisory matter owner missing")
        return owner,target,"OPERATOR_HYPOTHESIS","ARCHIVED_OPERATOR_ADVISORY"
    # Public/directional and other multi-role propositions cannot be reduced
    # to an arbitrary two-house pair.
    if d(a.get("proposition")).get("role_bindings"):
        if not house(q.get("radical_house")) or m.get("radical_house")!=target:
            raise ValueError("Multi-role proposition requires its own bound roles")
        return q["radical_house"],target,"OPERATOR_HYPOTHESIS","MULTI_ROLE_PAIR_DIAGNOSTIC"
    subject=d(a.get("subject_perspective"))
    if not subject:subject=d(md.get("subject_perspective"))
    base=subject.get("subject_base_house")
    if h.get("source")=="TURNED" or h.get("reference_house") is not None:
        ref=h.get("reference_house");relative=h.get("turned_house_number")
        if not house(ref) or not house(relative) or resolve_turned_house(ref,relative).radical_house!=target:
            raise ValueError("Turned house arithmetic mismatch")
        if subject.get("accepted") is True and base==ref:
            return ref,target,"VERIFIED_ARCHIVED_ROLES","ARCHIVED_ACCEPTED_DERIVED_OWNER"
        return ref,target,"OPERATOR_HYPOTHESIS","ARCHIVED_TURNED_HOUSE_UNCONFIRMED_OWNER"
    if a.get("subject_mode")=="OTHER_PERSON" or (house(base) and base!=1):
        # A radical target with an other-person owner must retain that owner.
        if not house(base):raise ValueError("Named subject base not available")
        return base,target,"OPERATOR_HYPOTHESIS","RADICAL_TARGET_WITH_OTHER_OWNER"
    if a.get("subject_mode")=="OTHER":
        raise ValueError("Non-person subject requires explicit role binding")
    if q.get("radical_house")==1 and m.get("radical_house")==target and (
            subject.get("accepted") is True and base==1 or
            a.get("questioner_perspective") in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT")):
        return 1,target,"VERIFIED_ARCHIVED_ROLES","ARCHIVED_SELF_ROLE_PAIR"
    return 1,target,"OPERATOR_HYPOTHESIS","ARCHIVED_RADICAL_TARGET"

def build(analysis,comparison_houses=None):
    if hasattr(analysis,"model_dump"):analysis=analysis.model_dump(mode="json")
    a=d(analysis);graph=_semantic_graph(a)
    intent=graph.get("question_intent")
    if intent not in INTENTS:intent=None
    # Explicit event semantics on a typed legacy snapshot is not text inference.
    if intent is None and not graph and a.get("event_semantics")=="OCCUR":
        intent="EVENT"
    timing=d(a.get("timing_answer"))
    requested=(a.get("timing_requested") is True or
        a.get("timing_intent") not in (None,"NONE") or graph.get("timing_intent") not in (None,"NONE"))
    try:
        base,target,binding,source=select_roles(a)
        chart=restore_chart(a["chart"])
        r=assess(chart,subject_house=base,matter_house=target,intent=intent,
            role_binding=binding,canonical=a.get("final_judgment"),
            perfection=d(a.get("perfection")).get("perfection_of_matter"),
            author_report=d(a.get("doctrine_comparison")).get("author_integration_v55"),
            timing=timing,timing_requested=requested,comparison_houses=comparison_houses,
            proposition_type=a.get("proposition_type"))
        r.update(binding_source=source,proposition_type=a.get("proposition_type"),
                 matter_code=graph.get("matter_code"),sections=render_sections(r))
        if source=="V76_ARCHIVED_OWNER_PAIR":
            row=d(d(d(a.get("doctrine_comparison")).get("v75_contexts")).get("owner_event_geometry"))
            if row["principals"]!=[r["subject_planet"],r["matter_planet"]]:
                raise ValueError("V76 archived owner route does not match calculated rulers")
            r["owner_route"]={k:row.get(k) for k in ("version","status","route_status","reason","principals",
                "perfection_status","certified_route_ids","unresolved_mechanisms","authority")}
            r["status"]="OWNER_ROUTE_EVALUATED" if row["status"]=="MATHEMATICAL_EVALUATED" else "SHARED_SIGNIFICATOR"
            labels={"YES":"підтверджений маршрут","NO":"підтверджене блокування перевірених маршрутів",
                "MIXED":"конфлікт позитивного маршруту та перешкоди","INDETERMINATE":"маршрут не встановлено однозначно"}
            reasons={"SHARED_RULER_REQUIRES_INDEPENDENT_ROLE_POLICY":"Одна планета представляє обидві ролі; потрібне окреме правило.",
                "VERIFIED_MATRIX_AND_ROUTE_CLASSIFIER":"Матричне судження узгоджується з класифікатором маршрутів.",
                "VERIFIED_INTERFERENCE_AND_CLOSED_ROUTE_CLASSIFIER":"Перешкода підтверджена; класифікатор не залишив невирішених механізмів.",
                "NO_VERIFIED_TERMINAL_OUTCOME":"Не встановлено підтвердженої перфекції або термінальної перешкоди.",
                "MATRIX_ROUTE_CLASSIFIER_DISAGREEMENT_OR_INCOMPLETE":"Матричний результат і класифікатор маршрутів не дають узгодженого остаточного свідчення."}
            r["sections"][0]["paragraphs"][2]="Окремо оцінено маршрут фактичного власника предмета; канонічний висновок не переноситься з H1."
            r["sections"].insert(1,{"title":"Формальне судження щодо маршруту власника",
                "paragraphs":["H"+str(base)+" → H"+str(target)+": "+name(row["principals"][0])+" / "+name(row["principals"][1])+".",
                    "Стан маршруту: "+labels.get(row["route_status"],"не встановлено")+".",
                    reasons.get(row["reason"],row["reason"]),
                    "Це результат наявної традиційної моделі перфекції, а не підтвердження прибутку, здійснення події чи її дати. Авторські підсумки Ліллі та Фроулі не підмінено."],
                "authority":"FORMAL_TRADITIONAL_ROUTE_ONLY"})
        from .shared_ruler_bridge_v77 import add_section
        add_section(r,a)
        return r
    except (ValueError,TypeError,KeyError) as exc:
        # Keep the existing readiness and immutable archive available.
        return {"version":"HORAR_UNIVERSAL_SYMBOLIC_V73","status":"ASSESSMENT_UNAVAILABLE",
                "intent":intent,"reason":str(exc),"sections":[],"canonical_judgment_changed":False,
                "complete_doctrine":False,"event_prediction_certified":False}

NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера",
       "Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
DIGNITIES={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет",
           "term":"терм","face":"фас","detriment":"вигнання","fall":"падіння"}
BANDS={"MAJOR_OWN_DIGNITY_OBSERVED":"наявне велике власне достоїнство",
       "LESSER_OWN_DIGNITY_OBSERVED":"наявне менше власне достоїнство",
       "MIXED_ESSENTIAL_TESTIMONY":"змішані есенціальні свідчення",
       "ESSENTIAL_DEBILITY_OBSERVED":"наявна есенціальна слабкість",
       "NO_OWN_DIGNITY_OBSERVED":"власних достоїнств не виявлено",
       "NO_OWN_DIGNITY_IN_EVALUATED_FAMILIES":"власних достоїнств у перевірених родинах не виявлено",
       "UNAVAILABLE":"есенціальне оцінювання недоступне"}
HOUSES={"ANGULAR":"кутовий","SUCCEDENT":"наступний","CADENT":"падаючий"}
MOTION={"DIRECT":"прямий рух","RETROGRADE":"ретроградний рух","ZERO_SPEED":"нульова швидкість"}
CHANNELS={"POSITIVE_CHANNEL_CERTIFIED":"Engine підтвердив позитивний маршрут цієї пари",
          "NEGATIVE_CHANNEL_CERTIFIED":"Engine підтвердив термінальну перешкоду для цієї пари",
          "CERTIFIED_CONFLICT":"Engine зафіксував конфлікт підтверджених свідчень",
          "TERMINAL_CHANNEL_UNRESOLVED":"Термінальний механізм не підтверджено; це не автоматичне «ні»",
          "ROLE_BINDING_NOT_ADMITTED":"Судження не переноситься на цю пару без підтвердженої прив’язки"}
def name(p):return NAMES.get(p,p or "не встановлено")
def families(items):return ", ".join(DIGNITIES.get(x,x) for x in items) or "не виявлено"
def role_text(c):
    text=(name(c["planet"])+": "+BANDS[c["essential_band"]]+". Власні достоїнства: "+
          families(c["positive_families"])+"; слабкості: "+families(c["negative_families"])+
          ". H"+str(c["occupied_house"])+" ("+HOUSES[c["house_class"]]+"), "+MOTION[c["motion"]]+
          ". Диспозитор: "+name(c["dispositor"])+".")
    if c["unevaluated_families"]:
        text+=" Не оцінено: "+families(c["unevaluated_families"])+"."
    return text

def render_sections(r):
    sections=[]
    def add(title,paragraphs):
        sections.append({"title":title,"paragraphs":paragraphs,
                         "authority":"DETERMINISTIC_SYMBOLIC_ASSESSMENT"})
    binding=("Підтверджена архівна прив’язка ролей." if r["role_binding"]=="VERIFIED_ARCHIVED_ROLES"
             else "Ролі використовуються як гіпотеза астролога, не підтверджене судження.")
    lead=[binding, "Суб’єкт: H"+str(r["subject_house"])+" — "+name(r["subject_planet"])+
          "; предмет: H"+str(r["matter_house"])+" — "+name(r["matter_planet"])+".",
          CHANNELS[r["event_channel"]["status"]]+"."]
    if r["shared_significator"]:lead.append("Одна планета виконує обидві ролі: незалежного аспекту між ними немає.")
    if r["intent"] in ("STATE","QUALITY"):
        lead.append("Стан та якість розглядаються окремо від здійснення події; відсутність аспекту не скасовує оцінку стану.")
    elif r["intent"] in ("ADVISABILITY","BENEFIT_HARM"):
        lead.append("Нижче окремо наведено сприятливі й несприятливі символічні ознаки. Вони не є рекомендацією щодо реальної дії.")
    elif r["intent"]=="COMPARISON" and r["status"]=="TWO_OPTION_BINDINGS_REQUIRED":
        lead.append("Для порівняння потрібні дві окремо визначені альтернативи; не підміняємо їх кверентом і предметом питання.")
    elif r["intent"] is None:lead.append("Тип наміру в архіві не зафіксовано; оцінюється символічний контекст без припущення про нього.")
    if r["timing"]["requested"]:lead.append("Статус терміну з архіву: "+str(r["timing"]["status"] or "не встановлено")+". Новий термін не обчислено.")
    add("Загальна оцінка",lead)
    for author,title in (("LILLY","Ліллі — стан і рецепції"),("FRAWLEY","Фроулі — стан і рецепції")):
        model=r["models"][author]
        paragraphs=[label+": "+role_text(model["roles"][key]) for key,label in (("subject","Суб’єкт"),("matter","Предмет"),("moon","Місяць"))]
        if author=="LILLY":
            for rec in model["reception"]:
                paragraphs.append("Рецепція: "+name(rec["receiver"])+" приймає "+name(rec["received"])+
                                  " — "+families(rec["families"])+".")
        else:
            for rec in d(model["reception"]).get("directions",[]):
                paragraphs.append("Спрямоване свідчення "+name(rec["actor"])+" → "+name(rec["toward"])+
                    ": достоїнства "+families(rec["positive_families"])+"; дебілітації "+families(rec["negative_families"])+
                    ". Не оцінено: "+families(rec["unevaluated_families"])+".")
        ev=model["historical_event"]
        if ev["status"]=="SCOPED_HISTORICAL_RESULT":
            paragraphs.append("Окреме історичне судження з архіву: "+str(ev["historical_status"])+".")
        else:paragraphs.append("Термінальне авторське правило не підтверджено для цієї прив’язки; оцінка стану не замінює його.")
        route=model["route_testimony"]
        if route["status"] in ("POSITIVE_ROUTE_TESTIMONY_SUPPORTED","ROUTE_TESTIMONY_UNRESOLVED"):
            paragraphs.append("Переоцінка маршрутів за вже прив’язаними ролями: допущених прямих свідчень — "+
                str(route["admitted_direct_count"])+". Це не незалежний вибір авторського дому та не підсумок події.")
            blockers=sorted({code for family in ("primary","indirect") for row in route[family] for code in row.get("blockers",[])})
            if blockers:
                labels={"INTERFERENCE_CONTEXT_REQUIRED":"потрібна оцінка втручання інших планет",
                    "OUTSIDE_PROJECT_LILLY_MOIETY":"поза орбом Ліллі у цій реалізації",
                    "LILLY_INGRESS_CONTEXT_REQUIRED":"потрібна оцінка переходу в інший знак за Ліллі",
                    "INGRESS_CHANGE_CONTEXT_REQUIRED":"потрібна оцінка зміни знака",
                    "INGRESS_BEYOND_DOCUMENTED_RANGE":"перехід поза реалізованою межею",
                    "FRAWLEY_ADVERSE_RECEPTION_CONTEXT_REQUIRED":"потрібна контекстна оцінка несприятливої рецепції",
                    "CONFIRMED_MEDIATOR_CONTEXT_REQUIRED":"роль посередника не підтверджено",
                    "LATER_CONTACT_REQUIRES_CONTEXT":"потрібна оцінка пізнішого контакту"}
                paragraphs.append("Невирішені допуски: "+"; ".join(labels.get(x,x) for x in blockers)+".")
        elif route["status"] not in ("ROLE_BINDING_NOT_ADMITTED","AUTHOR_CONTACT_INVENTORY_NOT_AVAILABLE"):
            paragraphs.append("Переоцінка маршрутів недоступна: "+route["status"]+".")
        paragraphs.append("Геометричне положення не дорівнює повній акцидентальній силі.")
        if model.get("comparison"):
            c=model["comparison"]
            paragraphs.extend(["Альтернатива A (H"+str(c["houses"][0])+"): "+role_text(c["option_a"]),
                "Альтернатива B (H"+str(c["houses"][1])+"): "+role_text(c["option_b"]),
                "Порівнюються окремі виміри; загальний переможець не встановлюється."])
        add(title,paragraphs)
    return sections

# HORAR_CONTEXTUAL_JUDGMENT_V78
_build_before_v78=build
def build(analysis,comparison_houses=None):
    from .contextual_bridge_v78 import append_view
    raw=analysis.model_dump(mode="json") if hasattr(analysis,"model_dump") else analysis
    report=d(d(raw.get("doctrine_comparison")).get("contextual_judgment_v78"))
    if report.get("complex"):
        return append_view({"version":"HORAR_UNIVERSAL_SYMBOLIC_V73","status":report["status"],
            "sections":[],"event_prediction_certified":False,"complete_doctrine":False},raw)
    return append_view(_build_before_v78(analysis,comparison_houses),raw)

# HORAR_PRIMARY_REPORT_AUTHORITY_V1
_previous_primary_report_build_v1=build
def _modern_report_sections_v1(a,report):
    m=report.get("modern_primary") or {}
    if m.get("primary_model")!="MODERN_10":return None
    labels={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс",
        "Jupiter":"Юпітер","Saturn":"Сатурн","Uranus":"Уран","Neptune":"Нептун","Pluto":"Плутон"}
    statuses={"CONDITIONAL":"умовно сприятливі свідчення","CONFLICTING":"суперечливі свідчення",
        "OBSTRUCTIVE":"свідчення перешкод","INDETERMINATE":"напрямок не визначено",
        "YES":"сприятливий символічний напрямок","NO":"несприятливий символічний напрямок",
        "DESCRIPTIVE":"описова оцінка","MIXED_CONTEXT":"подієві та описові оцінки","INDEPENDENT":"окремі незалежні оцінки",
        "SUPPORTING":"сприятливі свідчення","MIXED":"змішані свідчення"}
    def planet(p):return labels.get(p,p or "не встановлено")
    def status(s):return statuses.get(s,"оцінку не встановлено")
    def row(title,lines,authority="SOURCE_BOUNDED_MODERN_TESTIMONY"):
        return {"title":title,"paragraphs":lines,"authority":authority}
    systems=m.get("systems") or {};primary=systems.get("REGIOMONTANUS") or {}
    joint=(m.get("complex_symbolic_judgments") or {}).get("REGIOMONTANUS")
    ctx=m.get("named_partner_context")
    medical=bool(ctx and ctx.get("prediction_scope")=="MEDICAL_OUTCOME_NOT_EVALUATED") or m.get("prediction_scope")=="MEDICAL_OUTCOME_NOT_EVALUATED" or m.get("status")=="MODERN_MEDICAL_SYMBOLIC_GEOMETRY"
    lead=["Основна модель MODERN_10; Регіомонтан. Ліллі, Фроулі та старий традиційний ENGINE — окремі альтернативні оцінки."]
    if m.get("status")=="CALCULATION_ERROR" or not primary:
        lead.append("Основна оцінка недоступна або неповна; альтернативне судження її не замінює.")
    elif joint:
        lead.append("Комплексна символічна оцінка: "+status(joint.get("status"))+".")
    elif m.get("judgment"):
        lead.append("Основне символічне судження: "+status(m["judgment"].get("status"))+".")
    elif all(r.get("intent") in ("STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER") for r in primary.values()):
        lead.append("Описові параметри стану та ролей розраховано; подієвий висновок не сформовано.")
    else:
        lead.append("Основний подієвий напрямок не встановлено; це не підтверджена перешкода.")
    if medical:lead.append("Медичний результат за картою не визначається.")
    out=[row("MODERN_10 — загальна оцінка",lead)]
    branch_labels={b["id"]:b.get("label") for b in (report.get("plan") or {}).get("branches",[])}
    def branch_lines(rows):
        lines=[]
        for bid,r in rows.items():
            roles=r.get("binding",{}).get("roles",{});conditions=r.get("conditions") or {}
            parts=[]
            for key,caption in (("subject","Суб’єкт"),("matter","Предмет")):
                role=roles.get(key) or {};p=role.get("planet");c=conditions.get(p) or {}
                parts.append(caption+": управитель H"+str(role.get("radical_house","?"))+" — "+planet(p)+
                    "; розташування планети H"+str(c.get("occupied_house","?")))
            j=r.get("consultation_judgment") or r.get("judgment") or {}
            lines.append((branch_labels.get(bid) or "Основна пара")+": "+"; ".join(parts)+". "+
                         ("Символічна оцінка: "+status(j["status"])+"." if j.get("status") else "Подієве судження не сформовано."))
        return lines
    if primary:out.append(row("MODERN_10 — ролі та розташування",branch_lines(primary)))
    if medical and ctx:
        s=(ctx.get("systems") or {}).get("REGIOMONTANUS") or {}
        roles=s.get("roles") or {};pairs=s.get("pairs") or {}
        lines=["H7 — роль названого чоловіка в питанні; вона не підтверджує фактичні стосунки чи батьківство."]
        for key,label in (("SUBJECT","Суб’єкт"),("CHILDBEARING_TOPIC","Тема материнства"),("QUESTION_REFERENCED_PARTNER","Названий чоловік")):
            v=roles.get(key)
            if v:lines.append(label+": управитель H"+str(v["radical_house"])+" — "+planet(v["planet"])+"; розташування H"+str(v["occupied_house"])+".")
        for key,label in (("SUBJECT_CHILDBEARING","H1 ↔ H5"),("SUBJECT_PARTNER","H1 ↔ H7"),("CHILDBEARING_PARTNER","H5 ↔ H7")):
            v=pairs.get(key)
            if not v:continue
            rec=v.get("reception") or {};mut=rec.get("mutual_domicile")
            text=label+" ("+" / ".join(planet(p) for p in v["pair"])+"): взаємна рецепція за обителлю — "+("так" if mut is True else "ні" if mut is False else "не оцінено")+". "
            if v.get("search_status")=="BOUNDED_NUMERICAL_SEARCH_NOT_EXHAUSTIVE":
                contacts=v.get("exact_astronomical_contacts") or []
                text+="Точних астрономічних контактів у межах числового пошуку: "+str(len(contacts))+"."
            elif v.get("search_status")=="SHARED_RULER_NOT_INDEPENDENT":text+="Спільний управитель; незалежного аспекту немає."
            else:text+="Пошук контактів неповний або не виконаний."
            lines.append(text)
        lines.append("Рецепція H1/H5 не описує почуттів названого чоловіка. Контакти не є прогнозом вагітності.")
        out.append(row("MODERN_10 — контекст H1/H5/H7",lines))
    for k,title in (("PLACIDUS","Плацидус"),("WHOLE_SIGN","Цілі знаки")):
        if k not in systems:continue
        lines=branch_lines(systems[k])
        j=(m.get("complex_symbolic_judgments") or {}).get(k)
        if j:lines.insert(0,"Комплексна оцінка: "+status(j.get("status"))+".")
        if lines:out.append(row("MODERN_10 — "+title+" (порівняння)",lines))
    return out

def build(analysis,comparison_houses=None):
    raw=analysis.model_dump(mode="json") if hasattr(analysis,"model_dump") else analysis
    report=((raw.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {})
    old=_previous_primary_report_build_v1(analysis,comparison_houses)
    primary=_modern_report_sections_v1(raw,report)
    if primary is None:return old
    # Retain underlying legacy diagnostic fields and the immutable archive.
    # Only the rendered sections are projected; never transfer their vote.
    result=dict(old)
    alternatives=[]
    for sec in old.get("sections",[]):
        title=sec.get("title","")
        if title=="Загальна оцінка" or "MODERN_10" in title:continue
        alternatives.append({**sec,"title":"Альтернативна оцінка · "+title,
            "authority":"TRADITIONAL_ALTERNATIVE_NOT_PRIMARY"})
    result["sections"]=primary+alternatives
    result["primary_model"]="MODERN_10"
    result["legacy_event_channel_scope"]="TRADITIONAL_DIAGNOSTIC_NOT_MODERN_JUDGMENT"
    return result
