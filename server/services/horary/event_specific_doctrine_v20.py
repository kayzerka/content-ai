
"""Source-scoped historical rule evaluation, separate from event admission."""
from math import isfinite

LILLY_WAR="https://zodiac.stream/library/lilly/53-of-battle-warre-or-other-contentions/"
LILLY_LIFE="https://zodiac.stream/library/lilly/69-if-the-absent-party-be-alive-or-dead/"
FRAWLEY_WAR="https://www.johnfrawley.com/johns-aha-page"
FRAWLEY_BOOK="https://www.scribd.com/document/994667970/John-Frawley-The-Horary-Textbook-text-3"
ASPECTS=(("CONJUNCTION",0.0),("SEXTILE",60.0),("SQUARE",90.0),("TRINE",120.0),("OPPOSITION",180.0))
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}
DIGNITIES={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет","term":"терм","face":"фейс"}

def valid_house(h):
    return type(h) is int and 1<=h<=12

def scope(proposition,matter,intent):
    if proposition in {"WAR_START","WAR_END"}:
        return proposition
    if proposition=="EVENT_OCCURRENCE" and matter in {"DEATH","DEATH_MATTER_OF_PERSON"}:
        return "DEATH_TIMING" if intent in {"WHEN","TIME_UNTIL","BY_DEADLINE","WITHIN_PERIOD"} else "DEATH_OCCURRENCE"
    return None

def party_pair(kind,snapshot):
    rows=snapshot.get("role_bindings") or []
    left={"COUNTRY_STATE"} if kind=="WAR_START" else {"CONFLICT_SIDE","HOME_SIDE"}
    def unique(roles):
        found=[x for x in rows if isinstance(x,dict) and x.get("role") in roles and valid_house(x.get("radical_house"))]
        return found[0] if len(found)==1 else None
    a,b=unique(left),unique({"OPPOSING_SIDE"})
    if not a or not b or not a.get("entity") or not b.get("entity") or a["entity"]==b["entity"]:
        return None
    expected=(10,7) if kind=="WAR_START" else (1,7)
    if (a["radical_house"],b["radical_house"])!=expected:
        return None
    return (a,b)

def _time(item,horizon):
    t=getattr(item,"time_from_chart_days",None)
    return float(t) if type(t) in (int,float) and isfinite(t) and 0<t<=horizon else None

def frawley_contact_research(chart,a,b,*,exact,station,horizon=30.0):
    """Enumerate astronomical candidates without ordinary orb/ingress admission.
    Historical open-ended lifespan chapter, Frawley 2005 pp.183-184.
    The finite ephemeris horizon is an engineering search limit, not a lifespan.
    No alternative significator or event verdict is automatically selected.
    """
    base={"planets":[a,b],"search_horizon_astronomical_days":horizon,
          "authority":"HISTORICAL_METHOD_RESEARCH_ONLY",
          "event_timing_available":False,"event_date":None,
          "source":FRAWLEY_BOOK,"source_section":"2005, pp.183-184",
          "ordinary_orb_or_sign_ingress_not_terminal_in_this_research":True}
    if a not in NAMES or b not in NAMES or a==b:
        return {**base,"status":"DISTINCT_CLASSICAL_PLANETS_REQUIRED","contacts":[]}
    try:
        contacts=[]
        for aspect,angle in ASPECTS:
            hit=exact(chart,a,b,aspect_name=aspect,aspect_angle_deg=angle,max_days=horizon)
            t=_time(hit,horizon)
            if t is not None and getattr(hit,"dynamically_verified",False) is True:
                contacts.append({"aspect":aspect,"astronomical_elapsed_days":t})
        contacts.sort(key=lambda x:x["astronomical_elapsed_days"])
        if not contacts:
            return {**base,"status":"NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON","contacts":[],
                    "alternative_significator_review_required":True}
        earliest=contacts[0]["astronomical_elapsed_days"]
        barriers=[]
        incomplete=False
        for p in (a,b):
            s=station(chart,p,max_days=earliest)
            if s is not None:
                t=_time(s,earliest)
                if t is None:incomplete=True
                else:barriers.append({"planet":p,"kind":"STATION","astronomical_elapsed_days":t})
            if p!="Sun":
                h=exact(chart,p,"Sun",aspect_name="CONJUNCTION",aspect_angle_deg=0.0,max_days=earliest)
                if h is not None:
                    t=_time(h,earliest)
                    if t is None or getattr(h,"dynamically_verified",False) is not True:incomplete=True
                    else:barriers.append({"planet":p,"kind":"SOLAR_CONJUNCTION","astronomical_elapsed_days":t})
        barriers.sort(key=lambda x:x["astronomical_elapsed_days"])
        status="BARRIER_CHECK_INCOMPLETE" if incomplete else ("BARRIER_BEFORE_OR_AT_CONTACT" if barriers else "CONTACT_FOUND_WITHOUT_DETECTED_BARRIER")
        return {**base,"status":status,"contacts":contacts,"barriers":barriers,
                "alternative_significator_review_required":bool(barriers or incomplete)}
    except Exception as exc:
        return {**base,"status":"EPHEMERIS_RESEARCH_FAILED","error_type":type(exc).__name__,"contacts":[]}

def historical_context_text(row):
    """Render the stored role/reception/perfection evidence, not AI inventions."""
    a,b=row.get("subject_planet"),row.get("event_planet")
    def n(p):return NAMES.get(p,p or "невідомо")
    lines=[f'{n(a)} (H{row.get("subject_house")}) і {n(b)} (H{row.get("event_house")}) — окрема розрахункова пара.']
    for d in (row.get("reception") or {}).get("directions",[]):
        values=d.get("by_family") or {}
        present=[DIGNITIES[k] for k in DIGNITIES if values.get(k) is True]
        unknown=[DIGNITIES[k] for k in DIGNITIES if values.get(k) is None]
        text=f'{n(d.get("receiver"))} приймає {n(d.get("received"))}: '+(", ".join(present) if present else "позитивної рецепції в оцінених гідностях немає")
        if unknown:text+="; не оцінено: "+", ".join(unknown)
        lines.append(text+".")
    for route in row.get("translations",[]):
        if route.get("status")=="TRANSLATION_VERIFIED":
            lines.append("Математично підтверджено передачу світла через "+n(route.get("planet"))+".")
        else:lines.append("Передачу світла через "+n(route.get("planet"))+" не підтверджено.")
    for route in row.get("collections",[]):
        lines.append(("Підтверджено" if route.get("status")=="COLLECTION_VERIFIED" else "Не підтверджено")+" збирання світла через "+n(route.get("planet"))+".")
    if row.get("direct_status")=="NO_PRIMARY_PERFECTION":
        lines.append("Поточний прямий механізм не підтверджено.")
    lines.append("Це окремий математичний результат, а не підтвердження події чи її строку.")
    return " ".join(lines)

def admitted_windows(event,answer,candidates):
    """Only transport existing, proposition-owned symbolic timing.
    Never convert astronomical elapsed days or an unapproved unit to a date.
    """
    if not event.get("timing_eligible") or answer.get("status")!="TIMING_CERTIFIED":
        return []
    eid=event.get("event_id")
    route=event.get("selected_perfection_route")
    if not eid or not route:return []
    tid=f"TIMING:{eid}:{route}"
    out=[]
    for c in candidates or []:
        if c.get("source_event_id")!=eid or c.get("timing_event_id")!=tid:continue
        s=c.get("symbolic_timing") or {}
        p=c.get("calendar_projection") or {}
        if s.get("status")!="UNIT_CERTIFIED":continue
        start,end=p.get("window_start_local"),p.get("window_end_local")
        if isinstance(start,str) and isinstance(end,str) and start and end:
            out.append({"route_id":c.get("route_id"),"start":start,"end":end,
                        "authority":"EXISTING_ENGINE_SYMBOLIC_TIMING_NOT_EMPIRICAL_FORECAST"})
    return out

def report(kind,*,snapshot,contexts,contact_checks,war_context,event,timing_answer,timing_candidates):
    if kind is None:return None
    base={"schema_version":"HORAR_EVENT_DOCTRINE_V20","event_kind":kind,
          "authority":"HISTORICAL_RESEARCH_AND_EXISTING_ENGINE_RESULT",
          "real_world_prediction_validated":False,"event_id":event.get("event_id"),
          "engine_judgment_status":event.get("judgment_status"),
          "engine_timing_status":timing_answer.get("status"),
          "engine_symbolic_windows":admitted_windows(event,timing_answer,timing_candidates)}
    if kind.startswith("WAR"):
        pair=party_pair(kind,snapshot)
        war=snapshot.get("war_start_judgment") or {}
        rules=[
          {"system":"LILLY","rule":"CONFLICT_SIDE_SCOPE","source":LILLY_WAR,
           "finding":"Розділ про боротьбу та її результат не встановлює універсального правила початку або закінчення міждержавної війни."},
          {"system":"FRAWLEY","rule":"CONTACT_AMBIGUITY","source":FRAWLEY_WAR,
           "finding":"Контакт сторін сам по собі не розрізняє збройний конфлікт і переговори."}]
        if kind=="WAR_START":
            summary="Початок нової війни перевіряється окремо від продовження, ізольованого контакту та переговорів."
            status=war.get("status","NOT_EVALUABLE")
            missing=war.get("missing_requirements") or []
        else:
            summary="Завершення війни не тотожне одному контакту, перемозі в бою або переговорам. Потрібна окрема подієва ознака завершення."
            status="TERMINATION_RULE_UNRESOLVED"
            missing=["TERMINATION_EVENT_DEFINITION","SOURCE_SUPPORTED_TERMINAL_RULE"]
        return {**base,"rules":rules,"summary":summary,"doctrine_status":status,
                "role_pair":list(pair) if pair else [],"party_context":war_context,
                "missing_requirements":missing,"contact_is_event":False}
    rows=contexts.get("contexts") or []
    return {**base,"doctrine_status":"LIFESPAN_SOURCE_SCOPE_RESEARCH",
            "summary":"Історичні методи Ліллі та Фроулі розглянуто окремо від загальної перфекції. Астрологічні контакти не встановлюють тривалість життя реальної людини.",
            "rules":[
              {"system":"LILLY","rule":"DISTINCT_QUESTION_TYPES","source":LILLY_LIFE,
               "finding":"Автор окремо розглядає стан відсутньої особи, життя самого кверента та питання з часовим горизонтом. Правило власного життя не переноситься автоматично на третю особу."},
              {"system":"FRAWLEY","rule":"DUAL_EIGHTH_HOUSE","source":FRAWLEY_BOOK,
               "finding":"Для повернутої карти розглядаються управителі радикального й похідного восьмих домів."},
              {"system":"FRAWLEY","rule":"OPEN_ENDED_CONTACT_RESEARCH","source":FRAWLEY_BOOK,
               "finding":"В історичній методиці відкритого питання окремо перевіряються динамічний контакт, станція та сонячне з'єднання. Це не універсальне правило конкретної хвороби чи небезпеки."}],
            "context_interpretations":[{"context_id":x.get("context_id"),"text":historical_context_text(x)} for x in rows],
            "frawley_contact_research":contact_checks,
            "missing_requirements":["SOURCE_SCOPE_FOR_SPECIFIC_PERSON_JUDGMENT","NO_EMPIRICALLY_VALIDATED_LIFESPAN_TIMING"],
            "event_timing_available":False}
