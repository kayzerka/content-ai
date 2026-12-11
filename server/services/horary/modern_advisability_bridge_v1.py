"""Bind the native advisory policy to verified single-matter question scope.

Fresh calculations archive the native assessment. Historical charts are
never rewritten: expert generation may derive a separate, same-epoch
assessment from their immutable native chart and verified roles.
"""
import copy,json,re
from horary_engine.modern_advisability_v1 import VERSION,STATUS_LABELS,assess
from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS
FID="PARAM:MODERN_EXPERT:ADVISABILITY_JUDGMENT_V1"
Q="PARAM:MODERN_EXPERT:QUESTION"
J="PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT"

def eligible(a,m):
    md=a.get("semantic_metadata") or {};c=md.get("semantic_contract_v75") or {}
    rec=md.get("house_assistant") or {};env=rec.get("semantic_graph") or {};g=env.get("graph") or {}
    if (c.get("intent")!="ADVISABILITY" or c.get("status")!="NON_EVENT_SYMBOLIC_ONLY"
        or c.get("source")!="INTEGRITY_CHECKED_HOUSE_HYPOTHESIS"
        or env.get("source_question")!=a.get("question") or g.get("question_intent")!="ADVISABILITY"
        or g.get("ambiguity") or g.get("matter_code")!=c.get("matter_code")
        or c.get("matter_code") in SENSITIVE_MATTERS or not c.get("matter_code")
        or c.get("matter_code") in ("DEATH","UNRESOLVED","NO_CERTIFIED_RULE")):
        return False
    if m.get("primary_model")!="MODERN_10" or m.get("terminal_authority") is not False:return False
    systems=m.get("systems") or {}
    if "REGIOMONTANUS" not in systems:return False
    if (a.get("house_resolution") or {}).get("radical_house")!=c.get("matter_house"):return False
    for branches in systems.values():
        if set(branches)!={"PRIMARY"}:return False
        b=branches["PRIMARY"];roles=(b.get("binding") or {}).get("roles") or {}
        if (b.get("intent")!="ADVISABILITY" or b.get("engine_id")!="MODERN_10"
            or (roles.get("subject") or {}).get("radical_house")!=c.get("subject_house")
            or (roles.get("matter") or {}).get("radical_house")!=c.get("matter_house")):return False
    return True

def assess_systems(a,m):
    if not eligible(a,m):return None
    from .modern_primary_bridge import chart_views
    from horary_engine.dual_aspect_evidence import doctrine_contact_inventory
    views=chart_views(a)
    if set(views)!=set(m["systems"]):raise ValueError("Advisability chart systems mismatch")
    epoch=a["chart"]["jd_ut"]
    # A restored archive bypasses chart.calculate(), which normally sets
    # the Swiss Ephemeris data path. Each independent worker must configure
    # the native runtime before scanning. Keep strict returned-flag checks.
    from horary_engine.ephemeris_runtime import configure_ephemeris
    configure_ephemeris()
    inventory=doctrine_contact_inventory("MODERN_10",views["REGIOMONTANUS"])
    result={}
    for system,chart in views.items():
        b=m["systems"][system]["PRIMARY"]
        result[system]=assess(chart,b,inventory)
        if result[system]["epoch_jd"]!=epoch:raise ValueError("Advisability epoch mismatch")
    return {"version":VERSION,"primary_system":"REGIOMONTANUS",
        "primary":result["REGIOMONTANUS"],"systems":result,
        "question_intent":"ADVISABILITY","authority":"NATIVE_MODERN_10_SYMBOLIC_DECISION_CONTEXT",
        "alternative_systems_are_votes":False,"event_judgment":None,
        "real_world_recommendation":None,"real_event_date":None}

def attach(a,m):
    if not eligible(a,m):return m
    r=assess_systems(a,m)
    out=copy.deepcopy(m)
    out["advisability_judgment"]=r
    for system,j in r["systems"].items():
        out["systems"][system]["PRIMARY"]["advisability_judgment"]=j
    # Keep event judgment and terminal authority unchanged.
    return out

def archive_evidence(a):
    dc=a.get("doctrine_comparison") or {}
    m=(dc.get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    if not eligible(a,m):return None
    stored=m.get("advisability_judgment")
    if stored is not None:
        if (stored.get("version")!=VERSION or stored.get("primary")!=stored.get("systems",{}).get("REGIOMONTANUS")
            or set(stored.get("systems",{}))!=set(m["systems"])):
            raise ValueError("Invalid archived advisability envelope")
        for system,row in stored["systems"].items():
            b=m["systems"][system]["PRIMARY"]
            if (row!=b.get("advisability_judgment") or row.get("epoch_jd")!=a["chart"]["jd_ut"]
                or row.get("pair")!=b["binding"]["pair"] or row.get("status") not in STATUS_LABELS
                or row.get("event_judgment") is not None or row.get("real_world_recommendation") is not None):
                raise ValueError("Invalid archived advisability row")
        return {**copy.deepcopy(stored),"snapshot_source":"ARCHIVED_NATIVE_ADVISABILITY"}
    # Derive only from the same immutable timestamp and chart geometry,
    # never from a current/live chart, a legacy judgment, or AI output.
    result=assess_systems(a,m)
    return {**result,"snapshot_source":"DERIVED_NATIVE_AT_IMMUTABLE_ARCHIVE_EPOCH"}

def answer(j):
    labels={
        "CAUTION":"Символічна оцінка умов рішення: потрібна обережність через встановлені ознаки перешкод.",
        "SUPPORTING":"Символічна оцінка умов рішення: є сприятливі свідчення, але вони не гарантують результату.",
        "MIXED":"Символічна оцінка умов рішення: є підтримка, але й установлені перешкоди.",
        "UNRESOLVED":"Напрямок символічної оцінки умов рішення за наявними свідченнями не встановлено."}
    return labels[j["status"]]

def enrich_packet(p,a):
    if p is None or p.get("scope")!="DESCRIPTIVE":return p
    ev=archive_evidence(a)
    if ev is None:return p
    p=copy.deepcopy(p)
    j=ev["primary"];p["facts"][FID]=ev
    p["facts"][J]["advisability_status"]=j["status"]
    p["facts"][J]["meaning"]="event occurrence not determined; separate native advisory direction is established by the cited advisability evidence"
    p["answer"]=answer(j)
    for section in ("ANSWER","BRANCH_0","CLIENT_EXPLANATION"):
        ids=p["sections"].get(section)
        if ids is None:raise ValueError("Advisability requires existing scoped section "+section)
        if FID not in ids:ids.append(FID)
    # Keep existing event primary_status INDETERMINATE. It must not be used
    # as a substitute for the independently established advisory direction.
    return p

RULES=(
    "\nMODERN_ADVISABILITY_V1: the question asks about the symbolic conditions of a decision, not whether an event happens. "
    "There is a separate native advisory judgment in ADVISABILITY_JUDGMENT_V1; the global event primary_status INDETERMINATE does NOT override this judgment. "
    "CAUTION means material symbolic cautions, SUPPORTING means actual symbolic support, MIXED means both, UNRESOLVED means neither direction established. "
    "Preserve the exact native advisory status and give a specific reason from its support/cautions. "
    "Explain relevant actual major debility, dignity, mutual reception and direct candidate only if present. "
    "Do not replace caution with generic uncertainty or say that the card gives no assessment at all. "
    "A positive or negative symbolic condition is not a forecast of the event or real-world advice. "
    "Do not convert CAUTION into 'do not enroll' or SUPPORTING into a guarantee. "
    "The geometry is a separate same-epoch bounded diagnostic contact search; do not describe the event proposition as verified or claim there was no search at all. "
    "Missing exact candidates do not prove absence of all aspects. Explain the Moon condition and its actual verified before-sign-exit contacts if present; they are contextual, not a second vote. "
    "Use the requested period once as question context, not a certified date. In CLIENT_EXPLANATION give the native direction and the main concrete reason in plain Ukrainian. "
    "Do not inventory unrelated nodes, points or cusps instead of explaining the material evidence. "
    "For an unchanged technical row, only report an actual substantive error; never label a correct quote as FAIL, placeholder, or 'not an error'."
)
def policy(p):
    ev=p.get("facts",{}).get(FID)
    if not ev:return ""
    j=ev["primary"]
    core={k:j[k] for k in ("status","label_uk","support","cautions","context","unknown","pair")}
    geo=j.get("geometry") or {}
    core["contact_search"]={k:geo.get(k) for k in ("status","reason","past_days","future_days","direct")}
    lunar=geo.get("lunar")
    core["lunar"]=lunar
    return RULES+"\nNative advisory evidence: "+json.dumps(core,ensure_ascii=False)

def summary_policy(p):
    ev=p.get("facts",{}).get(FID)
    if not ev:return ""
    return policy(p)+(
        "\nFor the final short synthesis, explicitly state the direction first and the decisive reason second; 120–180 characters. "
        "Do not merely restate that the future cannot be determined. Do not prescribe a real decision solely from the chart.")

def validate(p,d):
    ev=p.get("facts",{}).get(FID)
    if ev is None:return d
    status=ev["primary"]["status"]
    row=next(r for r in d["paragraphs"] if r["section"]=="CLIENT_EXPLANATION")
    t=row["text"].casefold()
    # Narrow coverage gate; independent reviewer still verifies meaning and
    # factual reasons. No automatic approval, no word-count scoring.
    cautious=bool(re.search(r"обереж|перешкод|ускладнен|труднощ|складно|складн\w* умов|потребує підготов",t))
    supportive=bool(re.search(r"сприятлив|підтрим|позитивн",t))
    if status in ("CAUTION","MIXED") and not cautious:
        raise ValueError("CLIENT_EXPLANATION: preserve native advisory cautions and their reason")
    if status in ("SUPPORTING","MIXED") and not supportive:
        raise ValueError("CLIENT_EXPLANATION: preserve native advisory support and its reason")
    if re.search(r"\b(?:не\s+варт[оа]|не\s+йдіть|не\s+починай|однозначно\s+йдіть|гарантовано\s+вдасться)\b",t):
        raise ValueError("CLIENT_EXPLANATION: symbolic assessment is not a real-world recommendation")
    return d

def present(result):
    ev=(result.get("expert_evidence") or {}).get("facts",{}).get(FID)
    if not ev:return result
    return {**result,"advisability_judgment":ev,
        "advisability_status":ev["primary"]["status"],
        "event_primary_status":result.get("primary_status")}

# HORAR_ADVISORY_CLIENT_QUALITY_V12
_quality_previous_enrich_v12=enrich_packet
_quality_previous_policy_v12=policy
_quality_previous_validate_v12=validate

def contact_context_v12(p):
    ev=p["facts"][FID];j=ev["primary"];geo=j["geometry"]
    completed=geo["status"]=="BOUNDED_NATIVE_CONTACT_SEARCH"
    count=len(geo.get("direct") or []) if completed else None
    return {"status":"BOUNDED_SEARCH" if completed else "NOT_EVALUATED_OR_INCOMPLETE",
            "candidate_count":count,"search_kind":"ADVISORY_CONTACT_GEOMETRY_NOT_EVENT_PERFECTION",
            "server_text":("Обмежений пошук контактів виконано: прямих кандидатів між управителями питання — "+str(count)+". Це не доказ відсутності всіх аспектів."
                           if completed else "Пошук контактів обмежений або неповний; остаточний висновок про відсутність аспектів не встановлено.")}

def enrich_packet(p,a):
    out=_quality_previous_enrich_v12(p,a)
    if not out or FID not in out.get("facts",{}):return out
    # The old EVENT-only branch projection reports no scan. Replace that
    # stale transport description, not the native geometry or event status.
    from . import modern_completion_v1 as c
    out=copy.deepcopy(out);facts=out["facts"];j=facts[FID]["primary"]
    branch=facts[c.PREFIX+"SCOPED_BRANCH_0"]
    original=branch["contact_scope"]["server_text"]
    contact=contact_context_v12(out)
    branch["contact_scope"]=copy.deepcopy(contact)
    facts[c.FID]["primary_branches"]["PRIMARY"]["contact_scope"]=copy.deepcopy(contact)
    for row in out.get("server",{}).get("BRANCH_0",[]):
        row["text"]=row["text"].replace(original,contact["server_text"])
    # Preserve the event-only fields as event-only; supply explicit source
    # distinctions, occupied houses and the actual question topic.
    graph=((a.get("semantic_metadata") or {}).get("house_assistant") or {}).get("semantic_graph") or {}
    topic=(graph.get("graph") or {}).get("matter_description")
    roles={}
    for role,info in j["roles"].items():
        planet=info["planet"];condition=branch["planets"][planet]
        roles[role]={"planet":planet,"governed_house":info["radical_house"],
                     "occupied_house":condition["occupied_house"],"sign":condition["sign"]}
    lunar=j["geometry"].get("lunar") or {}
    facts[FID]["consultation_plan_v12"]={"question":a["question"],"matter_description":topic,
        "roles":roles,"direct_search":contact,"lunar_proximity":[r for r in j["context"] if r["code"]=="LUNAR_SOLAR_PROXIMITY"],
        "next_lunar_contact":next(iter(lunar.get("contacts") or []),None)}
    return out

PLAIN_V12=re.compile(
    r"ослаблен\w*\s+(?:стан|положенн\w*)\s+(?:самої\s+)?справ\w*|"
    r"символічн\w*\s+(?:умов\w*|оцінк\w*|напрям\w*|статус\w*)|"
    r"не\s+доведен\w*\s+реальн\w*\s+труднощ\w*|"
    r"\b(?:нативн\w*|кверент\w*|сигніфікатор\w*|афетик\w*)\b",re.I)
ASPECT_UK={"TRINE":r"трин|тригон","SEXTILE":r"секстил","SQUARE":r"квадрат|квадратур","OPPOSITION":r"опозиц","CONJUNCTION":r"з[’'ʼ]?єднан"}
PLANET_UK={"Sun":r"сонц","Moon":r"місяц|місяць","Mercury":r"меркур","Venus":r"венер","Mars":r"марс","Jupiter":r"юпітер","Saturn":r"сатурн","Uranus":r"уран","Neptune":r"нептун","Pluto":r"плутон"}

def plain_client_v12(t):
    m=PLAIN_V12.search(t)
    if m:raise ValueError("CLIENT_EXPLANATION: V12 replace abstract/technical phrase with concrete meaning for this question: "+m.group(0))

def quality_rules_v12(p):
    ev=p.get("facts",{}).get(FID)
    if not ev:return ""
    plan=ev.get("consultation_plan_v12")
    if not plan:return ""
    return (
        "\nHORAR_ADVISORY_CLIENT_QUALITY_V12. Write a coherent Ukrainian consultation addressed to the client, not an audit report. "
        "BRANCH_0: explain who each planet represents, explicitly distinguish the HOUSE IT RULES from the HOUSE IT OCCUPIES, "
        "then link actual positive and negative table factors to the specific matter of the question. "
        "State what the main weakness/support means for the activity or relationship itself, in ordinary words. "
        "Explain the actual bounded advisory contact search using direct_search; the separate legacy event-perfection field does not say this search was omitted. "
        "If lunar_proximity is present, explicitly explain the Moon's solar proximity/combustion as context. "
        "If next_lunar_contact is present, name its actual bodies, aspect and application if verified; explain its contextual significance "
        "without turning it into an extra native advisory vote or an event date. "
        "Connect these observations to the native direction; avoid an inventory of general planetary meanings and repeated limitations. "
        "POINT_CONTEXT is a technical audit of points; do not make it the core interpretation. "
        "CLIENT_EXPLANATION: answer the actual question directly, using the requested subject and time. "
        "Translate the main evidence into what it symbolically suggests about the SPECIFIC activity/relationship, not 'ослаблений стан самої справи'. "
        "Use natural sentences addressed to the client, not the expressions 'символічні умови', 'нативна оцінка', or 'не доведені реальні труднощі'. "
        "A short attribution such as 'За картою' is enough. Never claim that a real difficulty or outcome is established, or prescribe a real decision solely from astrology. "
        "For CAUTION express potential complications and the lack of sufficient grounds for confident endorsement; do not invent the type of complication. "
        "For SUPPORTING express favorable symbolic conditions without guaranteeing success; for MIXED preserve both sides. "
        "For UNRESOLVED explain the actual missing evidence. "
        "Every sentence must answer or justify the question. Keep all existing required citations and independent review. "
        "Actual role and lunar evidence: "+json.dumps(plan,ensure_ascii=False))

def policy(p):
    return _quality_previous_policy_v12(p)+quality_rules_v12(p)

def validate(p,d):
    out=_quality_previous_validate_v12(p,d)
    ev=p.get("facts",{}).get(FID)
    if not ev or not ev.get("consultation_plan_v12"):return out
    plan=ev["consultation_plan_v12"]
    rows={r["section"]:r["text"] for r in d["paragraphs"]}
    # HORAR_ADVISORY_RUNTIME_V12_R2: final style is enforced by replace_summary.
    t=rows["BRANCH_0"].casefold()
    if plan["direct_search"]["status"]=="BOUNDED_SEARCH":
        if re.search(r"(?:пошук|перевірк\w*)[^.!?]{0,100}не\s+(?:виконан\w*|завершен\w*|проведен\w*)",t):
            raise ValueError("BRANCH_0: V12 bounded advisory contact scan WAS performed; distinguish it from event perfection")
    if plan["lunar_proximity"] and not (re.search(PLANET_UK["Moon"],t) and re.search(r"спален|спалюван|близьк\w*[^.!?]{0,55}сонц|поблизу\s+сонц|сонячн\w*\s+близьк",t)):
        raise ValueError("BRANCH_0: V12 explain actual lunar solar proximity")
    nxt=plan["next_lunar_contact"]
    if nxt:
        event=nxt["event"];bodies=[event["body_1"],event["body_2"]]
        if not all(re.search(PLANET_UK[b],t) for b in bodies) or not re.search(ASPECT_UK[event["aspect"]],t):
            raise ValueError("BRANCH_0: V12 explain actual next lunar contact "+str(bodies)+" "+event["aspect"])
    return out

# HORAR_ANALYTICAL_LANGUAGE_V13
_v13_previous_enrich=enrich_packet
_v13_previous_validate=validate
def enrich_packet(p,a):
    out=_v13_previous_enrich(p,a)
    if not out or FID not in out.get("facts",{}):return out
    ev=out["facts"][FID];plan=ev.get("consultation_plan_v12")
    if plan is None:raise ValueError("V13 requires verified V12 advisory plan")
    # Use the already calculated chart epoch, not a new ephemeris call.
    # LUNAR_SOLAR_PROXIMITY is emitted by the native engine only when its
    # combustion_within_8_5_deg flag is true.
    from . import modern_completion_v1 as c
    branch=out["facts"][c.PREFIX+"SCOPED_BRANCH_0"]
    moon=branch["planets"]["Moon"]
    state={"sign":moon["sign"],"occupied_house":moon["occupied_house"],
           "motion":moon["motion"],"solar_state":"NOT_ESTABLISHED",
           "solar_phase":"NOT_ESTABLISHED"}
    proximity=plan["lunar_proximity"]
    if proximity:
        chart=a["chart"]["planets"];m=chart["Moon"];sun=chart["Sun"]
        delta=(m["longitude"]-sun["longitude"]+180)%360-180
        distance=proximity[0]["distance_deg"]
        if abs(abs(delta)-distance)>1e-6 or not 0<=distance<=8.5:
            raise ValueError("V13 native lunar proximity/archived geometry mismatch")
        rate=(m["speed_longitude"]-sun["speed_longitude"])*(1 if delta>0 else -1)
        state.update(solar_state="COMBUST",distance_deg=distance,
            solar_phase=("SEPARATING_FROM_SUN" if rate>1e-9 else
                         "APPROACHING_SUN" if rate< -1e-9 else "STATIONARY_OR_UNRESOLVED")
                         if abs(delta)>1e-9 else "EXACT_OR_UNRESOLVED",
            source="ARCHIVED_NATIVE_COMBUSTION_AND_RELATIVE_LONGITUDE_SPEED")
    lunar=ev["primary"]["geometry"].get("lunar") or {}
    state["contact_search_complete"]=lunar.get("complete")
    state["next_contact"]=plan["next_lunar_contact"]
    state["course_state"]=("NOT_VOC" if state["next_contact"] else
        "NO_VERIFIED_BEFORE_INGRESS_CONTACT" if lunar.get("complete") is True else "UNRESOLVED")
    plan["lunar_state_v13"]=state
    return out

def quality_rules_v12(p):
    ev=p.get("facts",{}).get(FID)
    if not ev:return ""
    plan=ev.get("consultation_plan_v12")
    if not plan:return ""
    return (
        "\nHORAR_ANALYTICAL_LANGUAGE_V13. The main interpretation is for a practicing astrologer consulting a client. "
        "Build an argument in order: what the principal rulers represent, their actual table conditions and relative importance, "
        "whether the relationship/contact evidence supports the matter, what the Moon adds to the unfolding process, and the resulting native judgment. "
        "Distinguish governed house from occupied house; do not invent a house topic merely because a planet occupying it represents that topic. "
        "Use the specific matter of the question rather than a list of unrelated traditional house topics. "
        "Explain the meaning of each material fact for the question in ordinary Ukrainian. "
        "An active face is a minor table factor; do not say it neutralizes a major debility. "
        "Zero active factors is not proof of overall neutrality or strength. "
        "No domicile reception means only that this reception family is not established, not that all mutual support is absent. "
        "A bounded completed search with zero candidates is not an unperformed search. "
        "For the Moon use the exact solar_state and solar_phase from lunar_state_v13: COMBUST means 'Місяць спалений' or 'Місяць у спаленні', "
        "not 'поблизу спалення'. If SEPARATING_FROM_SUN, explain that the Moon is moving away from the Sun; "
        "if APPROACHING_SUN, explain the approach; do not conflate these. "
        "If verified, describe the next contact by its actual bodies and aspect and state what it adds symbolically to the matter. "
        "APPLYING is 'аплікаційний' or 'аспект, що формується', never 'застосовний'. "
        "Combustion may be described as a symbolic constraint on clarity or freedom of action, not a diagnosed emotion or actual inability. "
        "A supportive lunar context does not cancel the decisive debility or become another native advisory vote. "
        "Do not repeat protocol disclaimers after each fact; technical uncertainty is stated only when it materially limits the conclusion. "
        "POINT_CONTEXT remains audit-only unless a point actually contributes. "
        "CLIENT_EXPLANATION: one or two direct, natural sentences about the specific matter, direction and plain-language meaning of the decisive evidence; "
        "no planet names or jargon in the short client answer. No guarantee or real-world prescription. "
        "Use the verified facts: "+json.dumps(plan,ensure_ascii=False))

def validate(p,d):
    out=_v13_previous_validate(p,d)
    ev=p.get("facts",{}).get(FID)
    if not ev:return out
    state=(ev.get("consultation_plan_v12") or {}).get("lunar_state_v13")
    if state is None:raise ValueError("V13 advisory lunar state missing")
    t=next(r["text"] for r in d["paragraphs"] if r["section"]=="BRANCH_0").casefold()
    # Narrow deterministic gates for actual errors observed in the live draft.
    # No required canned sentence; use several natural synonyms.
    if re.search(r"застосовн\w*\s+(?:трин|секстил|квадрат|опозиц|з[’'ʼ]?єднан)\w*",t):
        raise ValueError("BRANCH_0: V13 applying aspect is аплікаційний or аспект, що формується")
    if state["solar_state"]=="COMBUST":
        if re.search(r"(?:поблизу|біля|на\s+межі)\s+спалення|наближа\w*\s+до\s+спалення",t):
            raise ValueError("BRANCH_0: V13 Moon is already combust, not near combustion")
        if not re.search(r"спален\w*|спалюван\w*|спалінн\w*|спалений",t):
            raise ValueError("BRANCH_0: V13 state actual lunar combustion")
        phase=state["solar_phase"]
        if phase=="SEPARATING_FROM_SUN" and not re.search(r"віддал\w*|відход\w*|відокрем\w*|розход\w*|сепарац\w*|відступ\w*|віддаленн\w*|виход\w*\s+з[і]?\s+спалення",t):
            raise ValueError("BRANCH_0: V13 explain Moon moving away from Sun")
        if phase=="APPROACHING_SUN" and not re.search(r"наближ\w*|зближ\w*|сход\w*|аплікац\w*",t):
            raise ValueError("BRANCH_0: V13 explain Moon approaching Sun")
    # V14: stylistic wording is assessed by the independent reviewer.
    return out

# HORAR_STAGE_AWARE_EXPERT_V14
_v14_previous_enrich=enrich_packet
def enrich_packet(p,a):
    out=_v14_previous_enrich(p,a)
    if not out or FID not in out.get("facts",{}):return out
    state=out["facts"][FID]["consultation_plan_v12"]["lunar_state_v13"]
    native=a["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]["systems"]["REGIOMONTANUS"]["PRIMARY"]["conditions"]["Moon"]
    flag=native.get("combustion_within_8_5_deg")
    distance=native.get("solar_distance_deg")
    if type(flag) is bool and isinstance(distance,(float,int)):
        chart=a["chart"]["planets"];m=chart["Moon"];sun=chart["Sun"]
        delta=(m["longitude"]-sun["longitude"]+180)%360-180
        if abs(abs(delta)-distance)>1e-6 or flag!=(distance<=8.5):
            raise ValueError("V14 archived lunar solar geometry mismatch")
        if flag is False:
            rate=(m["speed_longitude"]-sun["speed_longitude"])*(1 if delta>0 else -1)
            state.update(solar_state="NOT_COMBUST",distance_deg=distance,
                solar_phase=("SEPARATING_FROM_SUN" if rate>1e-9 else
                             "APPROACHING_SUN" if rate< -1e-9 else "STATIONARY_OR_UNRESOLVED")
                             if abs(delta)>1e-9 else "EXACT_OR_UNRESOLVED",
                source="ARCHIVED_NATIVE_COMBUSTION_AND_RELATIVE_LONGITUDE_SPEED")
    return out

# HORAR_FINANCED_PROPERTY_CONTEXT_V1
from horary_engine import modern_financed_property_context_v1 as _fin_v1
_fin_previous_archive=archive_evidence
_fin_previous_enrich=enrich_packet
_fin_previous_policy=policy
_fin_previous_validate=validate

def _fin_inventory(a):
    from .modern_primary_bridge import chart_views
    from horary_engine.dual_aspect_evidence import doctrine_contact_inventory
    from horary_engine.ephemeris_runtime import configure_ephemeris
    views=chart_views(a)
    configure_ephemeris()
    return views,doctrine_contact_inventory("MODERN_10",views["REGIOMONTANUS"])

def assess_systems(a,m):
    if not eligible(a,m):return None
    views,inventory=_fin_inventory(a)
    if set(views)!=set(m["systems"]):raise ValueError("Advisability chart systems mismatch")
    epoch=a["chart"]["jd_ut"]
    rows={s:assess(ch,m["systems"][s]["PRIMARY"],inventory) for s,ch in views.items()}
    if any(j["epoch_jd"]!=epoch for j in rows.values()):raise ValueError("Advisability epoch mismatch")
    base={"version":VERSION,"primary_system":"REGIOMONTANUS","primary":rows["REGIOMONTANUS"],
        "systems":rows,"question_intent":"ADVISABILITY","authority":"NATIVE_MODERN_10_SYMBOLIC_DECISION_CONTEXT",
        "alternative_systems_are_votes":False,"event_judgment":None,"real_world_recommendation":None,"real_event_date":None}
    # Reuse the same native inventory for all financing roles and systems.
    fin=_fin_v1.build(a,m,base,views,inventory)
    if fin is not None:
        _fin_v1.validate(a,m,base,fin)
        base["financing_context_v1"]=fin
    return base

def archive_evidence(a):
    ev=_fin_previous_archive(a)
    if ev is None or _fin_v1.scope(a) is None:return ev
    m=a["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]
    fin=ev.get("financing_context_v1")
    if fin is None:
        # Old archives did not record additional roles. Derive a separate
        # context from the immutable exact epoch and pinned ten-planet engine.
        views,inventory=_fin_inventory(a)
        fin=_fin_v1.build(a,m,ev,views,inventory)
        source="DERIVED_NATIVE_AT_IMMUTABLE_ARCHIVE_EPOCH"
    else:
        source=ev["snapshot_source"]
    _fin_v1.validate(a,m,ev,fin)
    return {**ev,"financing_context_v1":fin,"financing_snapshot_source":source}

def enrich_packet(p,a):
    out=_fin_previous_enrich(p,a)
    if not out or FID not in out.get("facts",{}):return out
    ev=out["facts"][FID];fin=ev.get("financing_context_v1")
    if fin is None:return out
    # Keep the property-only native assessment separate from the effective
    # full-question decision context used by the consultation.
    ev["property_only_advisability"]={"primary":copy.deepcopy(ev["primary"]),"systems":copy.deepcopy(ev["systems"])}
    ev["systems"]={s:_fin_v1.effective_primary(j,fin["systems"][s]) for s,j in ev["systems"].items()}
    ev["primary"]=ev["systems"]["REGIOMONTANUS"]
    out["facts"][J]["advisability_status"]=ev["primary"]["status"]
    out["facts"][J]["meaning"]="separate financed-property symbolic advisory assessment; no event or actual financial recommendation"
    out["answer"]=answer(ev["primary"])
    ev["consultation_plan_v12"]["financing_scope"]={"version":_fin_v1.VERSION,"source":ev["financing_snapshot_source"],
        "components":{k:{"roles":v["roles"],"status":v["status"],"condition":v["matter_condition"],
            "support":v["support"],"cautions":v["cautions"],"occupants_context":v["occupants_context"],
            "reception":v["domicile_reception"],"geometry":v["geometry"]} for k,v in fin["primary"]["components"].items()},
        "unresolved_components":fin["primary"]["unresolved_components"]}
    return out

def policy(p):
    base=_fin_previous_policy(p)
    ev=p.get("facts",{}).get(FID) or {};fin=ev.get("financing_context_v1")
    if fin is None:return base
    return base+(
        "\nHORAR_FINANCED_PROPERTY_CONTEXT_V1: the effective advisory status above is the integrated native "
        "symbolic context of the explicit property-financing question, not only the original property pair. "
        "BRANCH_0 must explain separately: the property role (H4), own resources (H2), borrowed resources (H8), "
        "their actual rulers, material table factors, motion and admitted contacts/reception. "
        "Explain why a material caution in own resources concerns the financing side, rather than a weakness of the property itself. "
        "Do not interpret the same witness twice when roles share a ruler. The subject dispositor, house occupants, "
        "cross-component receptions and lunar contacts are contextual unless separately admitted as decisive evidence. "
        "Do not invent a lender role or approval, creditworthiness, bank decision, interest rate, affordability or real-world advice. "
        "If a component is unresolved, say the direction for that component is not established; do not state there are no obstacles. "
        "A CAUTION is a symbolic limitation, not a practical recommendation to take or refuse a loan. "
        "The short answer must reflect the actual financing-related cause and the requested time, not merely the property-only uncertainty. "
        "Use natural Ukrainian and distinguish verified native facts from traditional symbolic interpretation. "
        "\nExact financed-property context: "+json.dumps(fin["primary"],ensure_ascii=False))

def validate(p,d):
    out=_fin_previous_validate(p,d)
    fin=(p.get("facts",{}).get(FID) or {}).get("financing_context_v1")
    if fin is None:return out
    t=next(r["text"] for r in d["paragraphs"] if r["section"]=="BRANCH_0").casefold()
    # Do not impose exact sentences; the independent reviewer checks meaning.
    for role,j in fin["primary"]["components"].items():
        planet=j["pair"][1]
        if not re.search(PLANET_UK[planet],t):
            raise ValueError("BRANCH_0: explain actual financing role "+role+" "+planet)
    if not re.search(r"власн|особист|сво[їєюя]",t) or not re.search(r"позик|кредит|залучен|іпотечн",t):
        raise ValueError("BRANCH_0: distinguish own and borrowed resources")
    return out

# HORAR_UNIVERSAL_ROLE_GRAPH_V1
# V16 was a topic-specific implementation. Keep old archived V16 evidence
# and old projection compatibility, but use one generic executor going forward.
_universal_original_archive=globals().get("_fin_previous_archive",archive_evidence)
def assess_systems(a,m):
    if not eligible(a,m):return None
    from .modern_primary_bridge import chart_views
    from . import modern_universal_role_graph_bridge_v1 as graph
    with graph.calculation_scope():
        views=chart_views(a)
        if set(views)!=set(m["systems"]):raise ValueError("Advisability chart systems mismatch")
        inv=graph.inventory_for("MODERN_10",views["REGIOMONTANUS"])
        rows={s:assess(ch,m["systems"][s]["PRIMARY"],inv) for s,ch in views.items()}
    if any(x["epoch_jd"]!=a["chart"]["jd_ut"] for x in rows.values()):raise ValueError("Advisability epoch mismatch")
    return {"version":VERSION,"primary_system":"REGIOMONTANUS","primary":rows["REGIOMONTANUS"],"systems":rows,
        "question_intent":"ADVISABILITY","authority":"NATIVE_MODERN_10_SYMBOLIC_DECISION_CONTEXT",
        "alternative_systems_are_votes":False,"event_judgment":None,"real_world_recommendation":None,"real_event_date":None}
def archive_evidence(a):
    ev=_universal_original_archive(a)
    if ev is None:return None
    # Legacy V16 extras remain in raw immutable analysis. The old specialized
    # Expert enrichment must not override the generic role graph.
    ev=dict(ev);ev.pop("financing_context_v1",None);ev.pop("financing_snapshot_source",None)
    return ev

# HORAR_MANUAL_INTENT_ROLE_BINDING_V1
_manual_intent_previous_eligible=eligible
def eligible(a,m):
    from horary_engine import manual_intent_role_binding_v1 as manual
    c=manual.archived(a)
    if c is None:return _manual_intent_previous_eligible(a,m)
    if c["intent"]!="ADVISABILITY" or m.get("primary_model")!="MODERN_10" or m.get("terminal_authority") is not False:return False
    systems=m.get("systems") or {}
    if "REGIOMONTANUS" not in systems:return False
    for branches in systems.values():
        if set(branches)!={"PRIMARY"}:return False
        b=branches["PRIMARY"];roles=b["binding"]["roles"]
        if (b["intent"]!="ADVISABILITY" or b["engine_id"]!="MODERN_10"
            or roles["subject"]["radical_house"]!=c["subject_house"] or roles["matter"]["radical_house"]!=c["matter_house"]
            or b.get("judgment") is not None):return False
    return True

_manual_intent_previous_enrich=enrich_packet
def enrich_packet(p,a):
    out=_manual_intent_previous_enrich(p,a)
    from horary_engine import manual_intent_role_binding_v1 as manual
    c=manual.archived(a)
    if c is not None and out and FID in out.get("facts",{}):
        ev=out["facts"][FID]
        ev["consultation_plan_v12"]["matter_description"]=c["matter_description"]
        ev["manual_role_authority"]=manual.SOURCE
    return out
