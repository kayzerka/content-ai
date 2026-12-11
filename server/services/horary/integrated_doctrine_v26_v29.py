
"""Source-scoped historical conflict and timing evidence, not event admission."""
from math import isfinite
from .context_evidence import DOM,PLANETS,SIGNS,pair_reception,solar_sect
from .frawley_diagnostic_v24 import evaluate as frawley_evaluate

VERSION="HORAR_INTEGRATION_V26_V29"
LILLY_BATTLE="https://zodiac.stream/library/lilly/59-of-commanders-in-armies-their-abilities-fidelity-and-whether-by-them/"
LILLY_OUTCOME="https://zodiac.stream/library/lilly/53-of-battle-warre-or-other-contentions/"
LILLY_EMBASSY="https://zodiac.stream/library/lilly/43-of-embassadours-or-messengers/"
LILLY_GAIN="https://zodiac.stream/library/lilly/29-whether-the-querent-shall-be-rich-or-have-a-competent-fortune-by-what/"
LILLY_LOST="https://zodiac.stream/library/lilly/52-of-servants-fled-beasts-strayed-and-things-lost/"
FRAWLEY_WAR="https://www.johnfrawley.com/johns-aha-page"
FRAWLEY_TIME="https://saptarishisastrology.com/how-to-beat-time-by-john-frawley/"
ANGULAR={1,4,7,10}
SUCCEDENT={2,5,8,11}
CADENT={3,6,9,12}
UNITS=("MINUTES","HOURS","DAYS","WEEKS","MONTHS","YEARS")
PLANET_UA=dict(zip(PLANETS,("Сонце","Місяць","Меркурій","Венера","Марс","Юпітер","Сатурн")))
FAMILY_UA={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет",
           "term":"терм","face":"фас","detriment":"вигнання","fall":"падіння"}
ASPECT_UA={"CONJUNCTION":"з’єднання","SEXTILE":"секстиль","SQUARE":"квадратура",
           "TRINE":"трин","OPPOSITION":"опозиція"}

def num(x):return type(x) in (float,int) and isfinite(x)
def hvalid(x):return type(x) is int and 1<=x<=12

def cusps(chart):
    c=chart.get("cusps") or []
    if len(c)!=12 or not all(num(x) for x in c):return None
    c=[x%360 for x in c]
    spans=[(c[(i+1)%12]-c[i])%360 for i in range(12)]
    return c if min(spans)>0 and abs(sum(spans)-360)<1e-6 else None

def ruler(chart,h):
    c=cusps(chart)
    return DOM[int(c[h-1]//30)] if c is not None and hvalid(h) else None

def planet_position(chart,p):
    x=(chart.get("planets") or {}).get(p,{}).get("longitude")
    c=cusps(chart)
    if p not in PLANETS or not num(x) or c is None:return None
    x=x%360
    hs=[i+1 for i in range(12) if (x-c[i])%360 < (c[(i+1)%12]-c[i])%360]
    if len(hs)!=1:return None
    return {"planet":p,"sign":SIGNS[int(x//30)],"house":hs[0],"longitude":x,
        "house_policy":"GEOMETRIC_CUSP_INTERVAL_NO_FIVE_DEGREE_REASSIGNMENT"}

def text_name(s):return " ".join(s.casefold().split()) if isinstance(s,str) else ""

def principal_pair(chart,roles,expected):
    """Exact role identity + house binding; no name or geometry based selection."""
    if len(roles)!=2:return None
    found=[]
    for role_set,h in expected:
        matches=[r for r in roles if r.get("role") in role_set and r.get("radical_house")==h]
        if len(matches)!=1:return None
        row=matches[0]
        if not text_name(row.get("entity")):return None
        p=ruler(chart,h)
        if p not in PLANETS or (row.get("ruler") is not None and row["ruler"]!=p):return None
        found.append({"entity":row["entity"],"role":row["role"],"house":h,"planet":p})
    if text_name(found[0]["entity"])==text_name(found[1]["entity"]):return None
    return found

def match_calculated_pair(pair,ctx):
    if not pair or ctx.get("status")!="MATHEMATICAL_EVALUATED":return False
    sig=ctx.get("significators") or {}
    return all((sig.get(k) or {}).get("planet")==r["planet"] and
               (sig.get(k) or {}).get("radical_house")==r["house"]
               for k,r in zip(("querent","quesited"),pair))

def aspect_name(d):
    # The V20 astronomical square search is not the selected direct route.
    dynamic=d.get("primary_dynamic_event") or {}
    v=d.get("aspect_type") or d.get("aspect_name") or d.get("primary_aspect_type") or dynamic.get("aspect_name") or dynamic.get("aspect")
    return v if isinstance(v,str) and v in ASPECT_UA else None

# Traditional order from fastest to most ponderous. This is a declared
# historical implementation convention, not a measured personal property.
PONDEROUS_ORDER=("Moon","Mercury","Venus","Sun","Mars","Jupiter","Saturn")

def lilly_hard_translation(chart,a,b,t,sect):
    """Sufficient historical geometry condition, with the reception exception.
    Both legs must be verified hard aspects. Mixed legs are not decided here.
    """
    mediator=t.get("translator")
    pair=[t.get("source_planet"),t.get("target_planet")]
    if (t.get("status")!="TRANSLATION_VERIFIED" or t.get("translation_verified") is not True
            or t.get("dynamic_ephemeris_verified") is not True
            or t.get("chronology_verified") is not True or t.get("motion_verified") is not True
            or mediator not in PLANETS or mediator in {a,b} or set(pair)!={a,b}):
        return None
    legs=[(t.get(k) or {}).get("aspect") for k in ("source_orb","target_orb")]
    item={"mediator":mediator,"source_planet":pair[0],"target_planet":pair[1],"leg_aspects":legs,
          "status":"SOURCE_LEG_AND_RECEPTION_REVIEW_REQUIRED","route_admitted":False}
    if not all(x in {"SQUARE","OPPOSITION"} for x in legs):
        item["status"]="BOTH_HARD_LEGS_NOT_ESTABLISHED";return item
    heavier=max((a,b),key=PONDEROUS_ORDER.index)
    rec=pair_reception(chart,heavier,mediator,sect)
    direction=next((x for x in rec.get("directions",[]) if x.get("receiver")==heavier and x.get("received")==mediator),{})
    if not direction:return item
    positive=direction.get("reception_types") or []
    unknown=rec.get("unevaluated_families") or []
    item.update(ponderous_planet=heavier,ponderous_policy="TRADITIONAL_PLANETARY_ORDER",
                reception_families=positive,unevaluated_families=unknown)
    item["status"]=("HISTORICAL_COMPOSITION_EXCEPTION_TESTIMONY" if positive else
                    "RECEPTION_EXCEPTION_UNRESOLVED" if unknown else
                    "HISTORICAL_HARD_TRANSLATION_TESTIMONY")
    return item

def lilly_conflict(chart,pair,ctx,sect):
    """Lilly's combat/reconciliation passage applies to explicitly bound H1/H7.
    Preserve geometric testimonies separately, including missing translation legs.
    """
    base={"source":LILLY_BATTLE,"outcome_source":LILLY_OUTCOME,"embassy_source":LILLY_EMBASSY,
        "status":"H1_H7_AUTHOR_CONTEXT_REQUIRED","testimonies":[],"route_admitted":False}
    if not pair or [r["house"] for r in pair]!=[1,7]:return base
    if not match_calculated_pair(pair,ctx):
        return {**base,"status":"AUTHOR_PAIR_CALCULATION_UNAVAILABLE"}
    a,b=[r["planet"] for r in pair]
    if a==b:return {**base,"status":"SHARED_RULER_NOT_TWO_DISTINCT_PLANETS"}
    perf=ctx.get("perfection") or {}
    d=perf.get("direct") or {}
    aspect=aspect_name(d)
    verified=d.get("direct_perfection_verified") is True
    pos=[planet_position(chart,p) for p in (a,b)]
    angular=all(p and p["house"] in ANGULAR for p in pos)
    hard=aspect in {"SQUARE","OPPOSITION"}
    if verified and (hard or aspect=="CONJUNCTION" and angular):
        direct="HISTORICAL_HARD_CONTACT_TESTIMONY"
    elif verified and aspect=="CONJUNCTION":
        direct="ANGULAR_CONJUNCTION_CONDITION_NOT_ESTABLISHED"
    elif verified and aspect:
        direct="OTHER_VERIFIED_CONTACT"
    else:direct="DIRECT_TESTIMONY_NOT_ESTABLISHED"
    testimonies=[{"rule_id":"LILLY_ARMY_CONTACT","status":direct,"aspect":aspect,
        "direct_verified":verified,"both_angular_geometrically":bool(angular),"positions":pos}]
    translations=[x for t in perf.get("translations") or [] if (x:=lilly_hard_translation(chart,a,b,t,sect)) is not None]
    testimonies.append({"rule_id":"LILLY_TRANSLATED_CONTACT","status":"HISTORICAL_TRANSLATION_TESTIMONIES_EVALUATED" if translations
        else "NO_VERIFIED_TRANSLATION_IN_CONTEXT","candidates":translations})
    rec=pair_reception(chart,a,b,sect)
    testimonies.append({"rule_id":"LILLY_RECONCILIATION","status":"RECEPTION_EVIDENCE_ONLY",
        "reception":rec,"reconciliation_is_durable_termination":False})
    return {**base,"status":"HISTORICAL_TESTIMONIES_EVALUATED","testimonies":testimonies,
            "unimplemented":["MIXED_HARD_SOFT_LEG_INTERPRETATION",
                             "FULL_VICTORY_VS_RECONCILIATION_TESTIMONY","DIPLOMATIC_ROLE_BINDING"]}

def conflict(chart,report,snapshot,contexts,*,exact,station,ingress):
    kind=report.get("event_kind")
    if kind not in {"WAR_START","WAR_END"}:return None
    raw=report.get("role_pair") or []
    expected=(({"COUNTRY_STATE"},10),({"OPPOSING_SIDE"},7)) if kind=="WAR_START" else (({"HOME_SIDE","CONFLICT_SIDE"},1),({"OPPOSING_SIDE"},7))
    pair=principal_pair(chart,raw,expected)
    ctx=report.get("party_context") or {}
    ready=match_calculated_pair(pair,ctx)
    state=snapshot.get("existing_conflict_state","UNKNOWN")
    base={"schema_version":"HORAR_CONFLICT_DOCTRINE_V26","event_kind":kind,
        "authority":"HISTORICAL_DIAGNOSTIC_ONLY","party_pair":pair or [],
        "party_calculation_verified":ready,"existing_conflict_state":state,
        "engine_status":report.get("engine_judgment_status"),
        "contact_is_commencement":False,"contact_is_termination":False,
        "event_judgment_changed":False,"event_timing_changed":False,
        "source_rules":[{"id":"LILLY_CONTACT","source":LILLY_BATTLE,"scope":"ARMY_ENGAGEMENT"},
            {"id":"LILLY_RECONCILIATION","source":LILLY_OUTCOME,"scope":"CONFLICT_OUTCOME_OR_RECONCILIATION"},
            {"id":"LILLY_EMBASSY","source":LILLY_EMBASSY,"scope":"DIPLOMATIC_QUESTION"},
            {"id":"FRAWLEY_CONFLICT","source":FRAWLEY_WAR,"scope":"OWN_SIDE_ACTUAL_ENEMY_AND_GOAL"}]}
    flags={k:snapshot.get(k,"UNKNOWN") for k in ("commencement_evidence","armed_character_evidence",
           "negotiation_only","isolated_contact_only","continuation_of_existing_war")}
    requirements=[]
    if not ready:requirements.append("VERIFIED_DISTINCT_PARTY_ROLE_CALCULATION")
    if kind=="WAR_START":
        if state!="NO_KNOWN_EXISTING_CONFLICT":requirements.append("EXPLICIT_PRIOR_NO_CONFLICT_STATE")
        if flags["commencement_evidence"] is not True:requirements.append("NEW_COMMENCEMENT_EVIDENCE")
        if flags["armed_character_evidence"] is not True:requirements.append("ARMED_CHARACTER_EVIDENCE")
        for k in ("negotiation_only","isolated_contact_only","continuation_of_existing_war"):
            if flags[k] is not False:requirements.append("EXCLUDE_"+k.upper())
    else:
        if state not in {"EXISTING_CONFLICT","KNOWN_EXISTING_CONFLICT"}:
            requirements.append("PRIOR_CONFLICT_STATE")
        # No approved terminal event contract currently exists. Neither a
        # ceasefire label nor a contact is proof of durable termination.
        requirements.extend(["EXPLICIT_TERMINATION_KIND","SOURCE_SUPPORTED_TERMINAL_RULE",
                             "DISTINGUISH_CEASEFIRE_FROM_DURABLE_TERMINATION"])
    # Only existing H1/H7 roles justify author-side analysis. Never reinterpret
    # state H10/H7 as "us" or presume the actual enemy from the wording.
    author_pair=pair if ready and [r["house"] for r in pair]==[1,7] else None
    sect=(contexts.get("sect") or {}).get("sect")
    if sect not in {"DAY","NIGHT","UNRESOLVED"}:
        sect=solar_sect(chart)["sect"]
    lilly=lilly_conflict(chart,author_pair,ctx,sect)
    frawley={"status":"EXPLICIT_H1_H7_PERSPECTIVE_REQUIRED","source":FRAWLEY_WAR,
             "actual_enemy_independently_established":False,"goal_established":False,
             "route_admitted":False}
    if author_pair and author_pair[0]["planet"]!=author_pair[1]["planet"]:
        a,b=[r["planet"] for r in author_pair]
        research=frawley_evaluate(chart,{"sect":{"sect":sect},"contexts":[
            {"context_id":"FRAWLEY","subject_house":1,"event_house":7,
             "subject_planet":a,"event_planet":b}]},exact=exact,station=station,ingress=ingress)
        rows=research.get("contexts") or []
        if rows:
            m=rows[0]["mechanisms"]
            d=m["direct"]
            hit=d.get("contact") or {}
            frawley.update(status=research["status"],planets=[a,b],reception=rows[0]["reception"],
                contact={"status":d.get("status"),"aspect":hit.get("aspect"),
                         "sign_gate":hit.get("sign_gate"),"intervening_count":len(d.get("intervening_contacts") or [])},
                indirect_candidates=[{"kind":r["kind"],"mediator":r["mediator"],"status":r["status"]}
                    for r in m["indirect_candidates"]],
                ephemeris_calls=research["ephemeris_calls"],scan_errors=research.get("scan_errors") or [])
        else:frawley["status"]=research.get("status","UNAVAILABLE")
    return {**base,"status":"PARTY_DIAGNOSTICS_AVAILABLE" if ready else "PARTY_DIAGNOSTICS_UNAVAILABLE",
        "explicit_flags":flags,"unresolved_requirements":requirements,
        "lilly":lilly,"frawley":frawley,"terminal_rule_certified":False}

def relative_scale(sign,h,volition):
    """Frawley article: matching extremes only; other combinations middle."""
    if sign not in SIGNS or not hvalid(h) or volition not in {"NATURAL_UNFOLDING","WILLING_AND_ABLE"}:
        return None
    s=(0,2,1)[SIGNS.index(sign)%3]
    q=2 if h in ANGULAR else 1 if h in SUCCEDENT else 0
    if volition=="WILLING_AND_ABLE":q=2-q
    return ("SHORT","MIDDLE","LONG")[s] if s==q else "MIDDLE"

def accepted(x,source_key="source",accepted_key="accepted"):
    return isinstance(x,dict) and x.get(accepted_key) is True and x.get(source_key) in {"ASTROLOGER_JUDGMENT","DETERMINISTIC_PROPOSITION_POLICY"}

def unit_range(x):
    if not accepted(x):return None
    u=[x.get(k) for k in ("short_unit","middle_unit","long_unit")]
    if any(v not in UNITS for v in u):return None
    i=[UNITS.index(v) for v in u]
    return u if i==list(range(i[0],i[0]+3)) else None

def timing(chart,*,kind,proposition,intent,event,answer,candidates,system_results,
           frawley_inputs=(),lilly_inputs=()):
    """Expose historical scale selection only for a canonical event-owned route.
    No degree-to-date conversion, no implicit acceptance or new authority.
    """
    if intent=="NONE":return None
    base={"schema_version":"HORAR_SYMBOLIC_TIMING_RESEARCH_V27","intent":intent,
        "proposition_type":proposition,"engine_status":answer.get("status"),
        "authority":"HISTORICAL_DIAGNOSTIC_ONLY","event_judgment_changed":False,
        "event_timing_changed":False,"new_calendar_window":False,
        "sources":{"frawley":FRAWLEY_TIME,"lilly_gain":LILLY_GAIN,"lilly_lost":LILLY_LOST,"lilly_messenger":LILLY_EMBASSY},
        "lilly":{"status":"CHAPTER_SCOPE_AND_EXPLICIT_JUDGMENT_REQUIRED"},
        "frawley":{"status":"ADMITTED_ROUTE_AND_CONTEXT_REQUIRED"},"canonical_author_results":[]}
    def finish(status,message):
        return {**base,"status":status,"text":message}
    if kind in {"DEATH_TIMING","WAR_START","WAR_END"}:
        return finish("SPECIAL_EVENT_TIMING_NOT_EXTENDED",
                      "Для цього предметного питання V27 не встановлює новий строк. Астрономічна відстань та час контакту не є календарною датою події.")
    if intent not in {"WHEN","TIME_UNTIL"}:
        return finish("INTENT_OUTSIDE_DIRECT_SCALE_SCOPE","Цей тип часової задачі не є прямим майбутнім строком; окреме правило V27 не застосовується.")
    if not event.get("timing_eligible") or not event.get("timing_allowed") or answer.get("status")!="TIMING_CERTIFIED":
        return finish("CANONICAL_ROUTE_NOT_ADMITTED","Строк не допущено канонічним маршрутом. V27 не вибирає одиницю часу за самою картою.")
    eid=event.get("event_id");route=event.get("selected_perfection_route")
    if not eid or not route:
        return finish("EVENT_ROUTE_IDENTITY_MISSING","Не встановлено належність часового маршруту конкретній події.")
    tid="TIMING:"+eid+":"+route
    valid=[c for c in candidates or [] if c.get("source_event_id")==eid and c.get("timing_event_id")==tid
        and c.get("route_id") in (answer.get("candidate_route_ids") or [])
        and (c.get("symbolic_timing") or {}).get("status")=="UNIT_CERTIFIED"]
    if len(valid)!=1:
        return finish("UNIQUE_CANONICAL_CANDIDATE_REQUIRED","Не встановлено один допущений часовий кандидат.")
    c=valid[0];rid=c["route_id"];raw=c.get("raw_timing_evidence") or {}
    base.update(source_event_id=eid,timing_event_id=tid,route_id=rid)
    for system in ("lilly","frawley"):
        for r in (system_results or {}).get(system) or []:
            if r.get("source_event_id")==eid and r.get("timing_event_id")==tid and r.get("route_id")==rid:
                base["canonical_author_results"].append({"system":system.upper(),"status":r.get("status"),
                    "doctrine_version":r.get("doctrine_version"),"reason_codes":r.get("reason_codes") or []})
    if c.get("mechanism")!="DIRECT":
        return finish("INDIRECT_ROUTE_PRESERVED","Канонічний непрямий маршрут збережено. Пряму шкалу Фроулі не перенесено на нього.")
    li=[x for x in lilly_inputs if x.get("route_id")==rid and accepted(x)]
    base["lilly"]={"status":"ACCEPTED_ROUTE_JUDGMENT_PRESENT" if len(li)==1 else "CHAPTER_SCOPE_AND_EXPLICIT_JUDGMENT_REQUIRED",
        "chapter_scope":"GAIN" if proposition=="PROFIT_OR_GAIN" else "OTHER_OR_UNRESOLVED",
        "chapter_source":LILLY_GAIN if proposition=="PROFIT_OR_GAIN" else None,
        "selected_unit":li[0].get("selected_unit") if len(li)==1 else None,
        "selected_range":li[0].get("selected_range") or [] if len(li)==1 else [],
        "universal_fixed_unit_table_used":False}
    fi=[x for x in frawley_inputs if x.get("route_id")==rid]
    explicit=fi[0] if len(fi)==1 else {}
    ownership=raw.get("application_ownership") or {}
    p=raw.get("applying_planet") or ownership.get("applicant")
    ep=explicit.get("applying_planet") if accepted(explicit,"applying_planet_source","applying_planet_accepted") else None
    pair=[raw.get("querent"),raw.get("quesited")]
    if p is None:
        p=ep if ep in PLANETS and ep in pair else None
    if (p is not None and (p not in PLANETS or p not in pair)) or ep and ep!=p:
        return finish("APPLICANT_CONFLICT","Прийнята планета не збігається з доказом маршруту; шкалу не вибрано.")
    pos=planet_position(chart,p)
    if pos is None:
        return finish("APPLICANT_POSITION_UNAVAILABLE","Не підтверджено знак і фактичний дім планети, що застосовується.")
    scales={v:relative_scale(pos["sign"],pos["house"],v) for v in ("NATURAL_UNFOLDING","WILLING_AND_ABLE")}
    vol=explicit.get("volition") or {}
    # The typed API's enum differs from the internal historical classroom labels.
    raw_state=vol.get("state") if accepted(vol) else None
    state={"NATURAL_PROCESS":"NATURAL_UNFOLDING","HAS_POWER_AND_WILL":"WILLING_AND_ABLE"}.get(raw_state)
    # Lack of power in a cadent house is the source's slow active branch;
    # outside that condition the available source does not establish a unit.
    if raw_state=="LACKS_POWER_TO_ACT" and pos["house"] in CADENT:
        state="WILLING_AND_ABLE"
    units=unit_range(explicit.get("candidate_unit_range"))
    # Volition must be accepted by the astrologer and the applicant explicitly
    # accepted, even when both geometric branches happen to yield the same unit.
    selected=scales.get(state) if ep==p and units is not None else None
    unit=units[("SHORT","MIDDLE","LONG").index(selected)] if selected is not None else None
    base["frawley"]={"status":"EXPLICIT_RELATIVE_UNIT_REVIEW" if unit else "CONTEXTUAL_SCALE_NOT_ACCEPTED",
        "applicant":pos,"relative_scales":scales,"accepted_volition":raw_state,"applied_scale_branch":state,
        "accepted_unit_range":units,"selected_unit_for_research":unit,
        "distance_policy":"TRUE_PERFECTION_VS_TRANSIT_REQUIRES_CONTEXTUAL_JUDGMENT",
        "raw_arc_distance_deg":raw.get("raw_arc_distance_deg") if num(raw.get("raw_arc_distance_deg")) else None,
        "symbolic_duration_created":False}
    return finish("SOURCE_SCALE_REVIEWED","Фроулі: знак і фактичний дім планети, що застосовується, визначають відносну шкалу; вибір одиниці потребує прийнятого контексту. Ліллі: правило залежить від розділу питання. Канонічний строк не змінено.")

def compact_conflict(r,key):
    if not r:return {}
    return {"event_kind":r["event_kind"],"party_pair":r["party_pair"],"party_calculation_verified":r["party_calculation_verified"],
            "engine_status":r["engine_status"],"unresolved_requirements":r["unresolved_requirements"],
            "source":r[key.lower()] if key in {"LILLY","FRAWLEY"} else {},
            "contact_is_commencement":False,"contact_is_termination":False}

def conflict_text(r,key):
    if not r:return ""
    pair=r.get("party_pair") or []
    title=" — ".join(f'{PLANET_UA.get(p["planet"],p["planet"])} (H{p["house"]})' for p in pair)
    lines=[]
    if title:lines.append("Перевірена рольова пара: "+title+"." if r["party_calculation_verified"] else "Рольова пара: "+title+"; математичне зв’язування не підтверджено.")
    s=r.get("source") or {}
    if key=="LILLY":
        if s.get("status")=="HISTORICAL_TESTIMONIES_EVALUATED":
            d=s["testimonies"][0]
            lines.append("Ліллі, окремий контур H1/H7: "+ASPECT_UA.get(d.get("aspect"),"прямий аспект не встановлено")+
                ". "+("Пряма геометрія підтверджена." if d.get("direct_verified") else "Пряма перфекція не підтверджена."))
            lines.append("Рецепції, передача світла й примирення оцінюються окремо; вони не встановлюють тривалого миру.")
        else:lines.append("Для авторського правила Ліллі потрібна окрема підтверджена пара H1/H7; державний контур H10/H7 не підставлено.")
    elif key=="FRAWLEY":
        contact=s.get("contact") or {}
        if contact:
            lines.append("Фроулі, незалежний контур H1/H7: "+ASPECT_UA.get(contact.get("aspect"),"контакт у межах пошуку не встановлено")+
                "; проміжних контактів — "+str(contact.get("intervening_count",0))+".")
            for d in (s.get("reception") or {}).get("directions",[]):
                pos=", ".join(FAMILY_UA[x] for x in d["positive_families"]) or "немає"
                neg=", ".join(FAMILY_UA[x] for x in d["negative_families"]) or "немає"
                lines.append(PLANET_UA[d["actor"]]+" → "+PLANET_UA[d["target"]]+": позитивні — "+pos+"; негативні — "+neg+".")
        else:lines.append("Незалежний контур Фроулі потребує підтвердженої перспективи H1/H7 та окремого розрахунку.")
        lines.append("Контакт не визначає, чи йдеться про бій або угоду; фактичного противника та мету не виводимо з карти.")
    else:
        lines.append("Предметне судження Engine: "+str(r.get("engine_status"))+
                     ". Відсутні передумови: "+", ".join(r.get("unresolved_requirements") or ["не додано нової передумови"])+".")
    return " ".join(lines)
