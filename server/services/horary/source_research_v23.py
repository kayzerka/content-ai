
"""Source-scoped historical evidence, not event admission."""
from math import isfinite
from .context_evidence import DOM,PLANETS,SIGNS,pair_reception

VERSION="HORAR_SOURCE_RESEARCH_V23"
LILLY_BATTLE="https://zodiac.stream/library/lilly/59-of-commanders-in-armies-their-abilities-fidelity-and-whether-by-them/"
LILLY_OUTCOME="https://zodiac.stream/library/lilly/53-of-battle-warre-or-other-contentions/"
LILLY_RECONCILIATION="https://zodiac.stream/library/lilly/55-of-hunting/"
LILLY_TIME="https://zodiac.stream/library/lilly/24-questions-concerning-the-first-house/"
FRAWLEY_WAR="https://www.johnfrawley.com/johns-aha-page"
FRAWLEY_TIME="https://www.skyscript.co.uk/timing.html"
FRAWLEY_BOOK="https://www.scribd.com/document/994667970/John-Frawley-The-Horary-Textbook-text-3"
RULES={
 "LILLY_ARMY_CONTACT":{"system":"LILLY","source":LILLY_BATTLE,"section":"If the Armies shall fight","scope":"ARMED_CONTACT","finding":"У розділі про зустріч армій розрізняються прямий напружений контакт та передача світла; рецепція може змінити трактування. Це не правило початку всієї війни."},
 "LILLY_OUTCOME":{"system":"LILLY","source":LILLY_OUTCOME,"section":"What will ensue of the Warre","scope":"CONFLICT_OUTCOME","finding":"Порівнюються показники двох сторін; перемога або спроба примирення не тотожна завершенню всієї війни."},
 "LILLY_RECONCILIATION":{"system":"LILLY","source":LILLY_RECONCILIATION,"section":"Reconciliation in disputes","scope":"RECONCILIATION","finding":"Для спорів автор розглядає рецепцію, гармонійний аспект і посередництво як окремі ознаки узгодження. Переносити їх на остаточний мир без окремого правила не можна."},
 "FRAWLEY_PARTY_OWNERSHIP":{"system":"FRAWLEY","source":FRAWLEY_WAR,"section":"Wars and rumours of wars","scope":"PARTY_BINDING","finding":"Власна сторона може належати H1; фактичний противник не завжди збігається з безпосереднім учасником бойових дій. Аспект сторін сам не відрізняє конфлікт від угоди."},
 "FRAWLEY_GOAL":{"system":"FRAWLEY","source":FRAWLEY_WAR,"section":"Wars and rumours of wars","scope":"CONFLICT_OUTCOME","finding":"Потрібно відокремлювати перемогу від досягнення конкретної мети сторони; не припускати мету або належність ролі за результатом карти."},
 "FRAWLEY_ALTERNATIVE_SCOPE":{"system":"FRAWLEY","source":FRAWLEY_BOOK,"section":"2005, p.184; accessible transcription, revised edition not verified","scope":"HISTORICAL_ALTERNATIVES","finding":"Історичний текст допускає заміну проблемного сигніфікатора за спеціальних умов. Відсутність контакту у скінченному пошуку не визначає, який сигніфікатор потрібно замінити; роль іншого має залишатися незмінною."},
 "LILLY_TIMING_SCOPE":{"system":"LILLY","source":LILLY_TIME,"section":"The time when any of these ACCIDENTS shall happen","scope":"HISTORICAL_TIMING","finding":"Приклад співвідношення градусів і часових одиниць залежить від виду питання та інших показників; це не універсальна таблиця для всіх подій."},
 "FRAWLEY_TIMING_SCOPE":{"system":"FRAWLEY","source":FRAWLEY_TIME,"section":"How to Beat Time","scope":"HISTORICAL_TIMING","finding":"Відстань до перфекції, природний масштаб питання, знак і дім планети, що застосовується, розглядаються окремо. Кутовий дім може означати швидкість за наявності можливості та бажання діяти."},
}

def rules_for(kind):
    if kind in {"WAR_START","WAR_END"}:
        keys=("LILLY_ARMY_CONTACT","LILLY_OUTCOME","LILLY_RECONCILIATION","FRAWLEY_PARTY_OWNERSHIP","FRAWLEY_GOAL")
    else:
        keys=("FRAWLEY_ALTERNATIVE_SCOPE",)
    return [{"rule_id":k,**RULES[k]} for k in (*keys,"LILLY_TIMING_SCOPE","FRAWLEY_TIMING_SCOPE")]

def valid_house(h):return type(h) is int and 1<=h<=12
def cusp_ruler(chart,h):
    if not valid_house(h):return None
    cusps=chart.get("cusps") or []
    if len(cusps)!=12:return None
    x=cusps[h-1]
    if type(x) not in (int,float) or not isfinite(x):return None
    return DOM[int((x%360)//30)]

def independent_contexts(chart,context_report):
    """Independently recompute each pair's ownership and shared dignity facts."""
    sect=(context_report.get("sect") or {}).get("sect","UNRESOLVED")
    rows=[]
    for row in context_report.get("contexts") or []:
        a,b=row.get("subject_planet"),row.get("event_planet")
        expected=[cusp_ruler(chart,row.get("subject_house")),cusp_ruler(chart,row.get("event_house"))]
        match=all(expected) and expected==[a,b]
        try:rec=pair_reception(chart,a,b,sect)
        except (KeyError,ValueError,TypeError):rec=None
        stored=row.get("reception")
        reception_match=rec is not None and rec==stored
        rows.append({"context_id":row["context_id"],"houses":[row.get("subject_house"),row.get("event_house")],
            "actual_planets":[a,b],"expected_planets":expected,"ownership_matches":bool(match),
            "shared_reception_replay_matches":reception_match,
            "perfection_status":row.get("perfection_status"),
            "status":"MATCH" if match and reception_match else "REVIEW_REQUIRED"})
    return {"rows":rows,"status":"MATCH" if rows and all(x["status"]=="MATCH" for x in rows) else
            "REVIEW_REQUIRED" if rows else "NOT_APPLICABLE",
            "method_scope":"INDEPENDENT_HOUSE_BINDINGS_SHARED_LILLY_RECEPTION_AND_PERFECTION_ENGINE",
            "independent_author_perfection_algorithms":False}

def alternative_review(rows,checks,*,chart=None,contact_evaluator=None):
    """Ownership-constrained alternative review. No automatic candidate switching.
    A recorded barrier identifies a role; missing contacts alone do not.
    """
    by_id={r["context_id"]:r for r in rows}
    out=[]
    for check in checks:
        cid=check.get("context_id")
        row=by_id.get(cid)
        if not row:continue
        if not check.get("alternative_significator_review_required"):continue
        pair=[row.get("subject_planet"),row.get("event_planet")]
        barriers=[x for x in check.get("barriers") or [] if x.get("kind") in {"STATION","SOLAR_CONJUNCTION"} and x.get("planet") in pair]
        # Only a fully verified barrier uniquely identifies the obstructed role.
        blocked={x["planet"] for x in barriers} if check.get("status")=="BARRIER_BEFORE_OR_AT_CONTACT" else set()
        item={"context_id":cid,"original_pair":pair,"blocked_planet":None,
            "retained_planet":None,"candidate_contexts":[],"historical_candidates":[],"selected_candidate":None,
            "event_timing_available":False,"source":FRAWLEY_BOOK}
        if len(blocked)!=1 or pair[0]==pair[1]:
            item["status"]="OBSTRUCTED_ROLE_NOT_ESTABLISHED"
        else:
            p=next(iter(blocked))
            i=pair.index(p)
            item.update(blocked_planet=p,retained_planet=pair[1-i],
                        blocked_role="SUBJECT" if i==0 else "EVENT",
                        status="EXPLICIT_ALTERNATIVE_ROLE_REVIEW_REQUIRED")
            # Alternative already authorized by the separate radical/turned house
            # context. No natural-significator substitution without source-scope
            # and role admission. Do not select by the most convenient contact.
            for other in rows:
                oid=other.get("context_id")
                if oid==cid or oid not in {"FRAWLEY","FRAWLEY_H8"}:continue
                op=[other.get("subject_planet"),other.get("event_planet")]
                if op[1-i]==pair[1-i] and op[i] in PLANETS and op[i] not in pair:
                    item["candidate_contexts"].append({"context_id":oid,"pair":op,
                        "basis":"ALREADY_BOUND_INDEPENDENT_AUTHOR_CONTEXT","perfection_status":other.get("perfection_status")})
            # The first-edition source names natural alternatives. In a
            # turned chart Moon is not automatically the subject's co-ruler.
            natural="Sun" if i==0 else "Saturn"
            if natural not in pair:
                candidate_pair=list(pair);candidate_pair[i]=natural
                candidate={"pair":candidate_pair,"substituted_role":item["blocked_role"],
                    "basis":"FRAWLEY_2005_P184_NATURAL_ALTERNATIVE_RESEARCH",
                    "status":"HISTORICAL_CANDIDATE_ONLY","event_admission":False}
                if chart is not None:
                    try:
                        a,b=(chart["planets"][x]["longitude"] for x in candidate_pair)
                        candidate["current_separation_deg"]=abs((a-b+180)%360-180)
                    except (KeyError,ValueError,TypeError):
                        candidate["current_separation_deg"]=None
                item["historical_candidates"].append(candidate)
            item["unadmitted_alternatives"]=["MOON_REQUIRES_SUBJECT_OWNED_COSIGNIFICATOR",
                "LOT_DISPOSITOR_REQUIRES_INDEPENDENT_SOURCE_AND_CHART_REFERENCE"] if i==0 else ["LOT_DISPOSITOR_REQUIRES_INDEPENDENT_SOURCE_AND_CHART_REFERENCE"]
            if contact_evaluator is not None:
                cache={}
                for candidate in item["candidate_contexts"]+item["historical_candidates"]:
                    try:
                        key=tuple(candidate["pair"])
                        if key not in cache:cache[key]=contact_evaluator(*key)
                        evidence=cache[key]
                        # Astronomical diagnostics only; no dates or elapsed
                        # times are returned from alternative-contact research.
                        candidate["contact_research"]={"status":evidence.get("status"),
                            "verified_contact_count":len(evidence.get("contacts") or []),
                            "barrier_kinds":[x.get("kind") for x in evidence.get("barriers") or []]}
                    except Exception as exc:
                        candidate["contact_research"]={"status":"RESEARCH_FAILED","error_type":type(exc).__name__}
        out.append(item)
    return out

def conflict_review(kind,report,snapshot):
    """Explicit event identity, not a new verdict. Separate contact and outcome."""
    if kind not in {"WAR_START","WAR_END"}:return None
    pair=report.get("role_pair") or []
    ctx=report.get("party_context") or {}
    perf=ctx.get("perfection") or {}
    direct=perf.get("direct") or {}
    motion=ctx.get("aspect_diagnostics") or {}
    binding_ok=len(pair)==2 and all(x.get("entity") and valid_house(x.get("radical_house")) for x in pair)
    if binding_ok:binding_ok=pair[0]["entity"]!=pair[1]["entity"]
    roles=[{"role":r.get("role"),"entity":r.get("entity"),"house":r.get("radical_house")} for r in pair]
    return {"event_kind":kind,"roles":roles,"party_binding_complete":bool(binding_ok),
        "direct_perfection_verified":direct.get("direct_perfection_verified") is True,
        "direct_status":direct.get("status"),"aspect_name":motion.get("aspect_name"),
        "translation_statuses":[{"planet":x.get("translator"),"status":x.get("status")} for x in perf.get("translations") or []],
        "existing_conflict_state":snapshot.get("existing_conflict_state","UNKNOWN"),
        "distinctions":["NEW_CONFLICT","CONTINUATION","ARMED_CONTACT","NEGOTIATION","CEASEFIRE","PEACE_AGREEMENT","DURABLE_TERMINATION"],
        "required_identity":["DISTINCT_PARTIES","PRIOR_CONFLICT_STATE"]+
          (["NEW_ARMED_COMMENCEMENT"] if kind=="WAR_START" else ["EXPLICIT_TERMINATION_KIND","DISTINGUISH_CEASEFIRE_FROM_DURABLE_TERMINATION"]),
        "event_admission_changed":False,"contact_is_event":False}

def frawley_relative_scale(sign,house,volition):
    """Historical classroom scale only. No degrees->calendar projection.
    The active/passive issue is an explicit assumption, never inferred by AI.
    """
    if sign not in SIGNS or not valid_house(house) or volition not in {"NATURAL_UNFOLDING","WILLING_AND_ABLE"}:
        return None
    s=(0,2,1)[SIGNS.index(sign)%3]
    h=2 if house%3==1 else 1 if house%3==2 else 0
    if volition=="WILLING_AND_ABLE":h=2-h
    return ("SHORT","MEDIUM","LONG")[s] if s==h else "MEDIUM"

def timing_research(kind,report,contexts,chart):
    # This is method availability, not event date or a candidate duration.
    # Preserve the already admitted canonical timing result verbatim.
    return {"lilly":{"rule_id":"LILLY_TIMING_SCOPE","status":"CONTEXT_SPECIFIC_SCALE_REQUIRED"},
        "frawley":{"rule_id":"FRAWLEY_TIMING_SCOPE","status":"APPLICANT_NATURAL_SCALE_VOLITION_REQUIRED",
            "natural_scale_auto_selected":False},
        "existing_engine_status":report.get("engine_timing_status"),
        "canonical_symbolic_windows":report.get("engine_symbolic_windows") or [],
        "new_symbolic_window_created":False,"empirical_forecast":False}

def research(chart,report,contexts,snapshot,*,contact_evaluator=None):
    kind=report.get("event_kind")
    return {"schema_version":VERSION,"authority":"HISTORICAL_DIAGNOSTIC_ONLY",
        "rules":rules_for(kind),"independence":independent_contexts(chart,contexts),
        "alternative_review":alternative_review(contexts.get("contexts") or [],report.get("frawley_contact_research") or [],chart=chart,contact_evaluator=contact_evaluator),
        "conflict_review":conflict_review(kind,report,snapshot),
        "timing_research":timing_research(kind,report,contexts,chart),
        "judgment_changed":False,"timing_changed":False}

def explain(key,r):
    if not r:return ""
    if key in {"LILLY","FRAWLEY"}:
        lines=[x["finding"] for x in r.get("rules") or [] if x.get("system")==key and x.get("scope")!="HISTORICAL_TIMING"]
        if key=="FRAWLEY":
            for alt in r.get("alternative_review") or []:
                if alt["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED":
                    lines.append(alt["context_id"]+": немає однозначного підтвердження, який сигніфікатор потребує заміни. Автоматична заміна відхилена.")
                else:
                    lines.append(alt["context_id"]+": визначено роль із перешкодою; інший сигніфікатор збережено. "+
                      ("Є окремий уже прив’язаний авторський контекст для перевірки." if alt["candidate_contexts"] else "Допущеного альтернативного контексту не знайдено."))
        return " ".join(lines)
    if key=="COMPARISON":
        i=r.get("independence") or {}
        rows=i.get("rows") or []
        line=("Повторна перевірка управителів і спільної таблиці рецепцій: "+str(sum(x["status"]=="MATCH" for x in rows))+
              " з "+str(len(rows))+".") if rows else "Авторські пари недоступні для окремої перевірки."
        return line+" Це не дві незалежні реалізації авторських механізмів: математична база поки спільна."
    return " ".join(x["finding"] for x in r.get("rules") or [] if x.get("scope")=="HISTORICAL_TIMING")
