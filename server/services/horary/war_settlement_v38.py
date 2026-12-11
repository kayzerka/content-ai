
"""Source-limited historical settlement judgments. No change to canonical verdict."""
from math import isfinite
from .context_evidence import PLANETS,pair_reception,solar_sect,position_dignities
from .integrated_doctrine_v26_v29 import (principal_pair,match_calculated_pair,
    planet_position,ruler,cusps,aspect_name,lilly_hard_translation)
from .frawley_diagnostic_v24 import reception as frawley_reception

VERSION="HORAR_WAR_SETTLEMENT_V38"
SOURCES={
 "LILLY_WAR":{"url":"https://zodiac.stream/library/lilly/53-of-battle-warre-or-other-contentions/",
              "section":"What will ensue of the Warre","scope":"WAR_OUTCOME_OR_ATTEMPTED_RECONCILIATION"},
 "LILLY_EMBASSY":{"url":"https://zodiac.stream/library/lilly/43-of-embassadours-or-messengers/",
              "section":"Of Embassadours or Messengers","scope":"EXPLICIT_DIPLOMATIC_MISSION"},
 "LILLY_DISPUTE":{"url":"https://zodiac.stream/library/lilly/55-of-hunting/",
              "section":"Of a Law-suit or Controversie betwixt two","scope":"LEGAL_DISPUTE_ANALOGY_NOT_WAR_END_RULE"},
 "LILLY_H4":{"url":"https://www.skyscript.co.uk/lilly_houses.html",
              "section":"CA p.52, Fourth House","scope":"OUTCOME_CONTEXT_ONLY"},
 "FRAWLEY_WAR":{"url":"https://www.johnfrawley.com/johns-aha-page",
              "section":"Wars and rumours of wars","scope":"ACTUAL_ADVERSARY_GOAL_AND_CONTACT_AMBIGUITY"},
 "FRAWLEY_H4":{"url":"https://pdfcoffee.com/john-frawley-the-horary-textbook-3-pdf-free.html",
              "section":"Chapter 3, 4th house","scope":"LAST_RESORT_OUTCOME_CONTEXT_NOT_AUTOMATIC_TERMINAL_RULER"},
 "BONATTI_WAR":{"url":"https://pdfcoffee.com/guido-bonatti-benjamin-dykes-1-pdf-free.html",
              "section":"Treatise VI, questions of the seventh house, ch.21, Dykes translation",
              "comparison_url":"https://errarium.com/en/library/editions/bonatti/bonatti-t06-p02-chapter-021",
              "scope":"CONDITIONAL_RECONCILIATION_AND_DURABILITY_NOT_CALENDAR_TERMINATION",
              "scope_limit":"H1/H7 branch for commander or concerned proxy, not sovereign H10/H4 branch"},
 "BONATTI_RECEPTION":{"url":"https://zodiac.stream/library/bonatti/120-the-6th-consideration/",
              "section":"Sixth consideration","scope":"PERFECT_RECEPTION_DEFINITION"}
}
SOFT={"SEXTILE","TRINE"}
HARD={"SQUARE","OPPOSITION"}
HOME={10,11,12,1,2,3}
TOL=.001
FAMILIES=("domicile","exaltation","triplicity","term","face")
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера",
       "Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн"}

def num(x):return type(x) in (float,int) and isfinite(x)
def sep(x,y):return abs((x-y+180)%360-180)

def condition(chart,p,sect):
    pos=planet_position(chart,p)
    if pos is None:return None
    d=position_dignities(pos["longitude"],sect)
    return {**pos,"own_dignities":[f for f in FAMILIES if d[f]==p],
        "own_debilities":[f for f in ("detriment","fall") if d[f]==p],
        "sect":sect,"retrograde":(chart["planets"][p].get("speed_longitude",0)<0
            if num(chart["planets"][p].get("speed_longitude")) else None)}

def war_outcome_pattern(chart,a,b,sect):
    """CA 'What will ensue': both lords in H1, favorable testimony to H2
    from querent's side. The source leaves 'good planets' contextual.
    Evaluate a conservative partile, natural-benefic, essential dignity
    subset; never interpret absence as a disproof of the broader rule.
    This is NOT a rule that discriminates victory from reconciliation.
    """
    positions=[condition(chart,p,sect) for p in (a,b)]
    both=all(p and p["house"]==1 for p in positions)
    c=cusps(chart)
    candidates=[]
    if c:
        for p in ("Venus","Jupiter"):
            row=condition(chart,p,sect)
            if row is None:continue
            angle=sep(row["longitude"],c[1])
            target=min((60,120),key=lambda q:abs(angle-q))
            residual=abs(angle-target)
            sun=(chart.get("planets") or {}).get("Sun",{}).get("longitude")
            # Deliberately conservative geometry subset, not a purported
            # complete historical test of accidental beneficence.
            eligible=(row["house"] in HOME and residual<=TOL and
                bool(set(row["own_dignities"])&{"domicile","exaltation"}) and
                not row["own_debilities"] and row["retrograde"] is False and
                num(sun) and sep(row["longitude"],sun)>8.5 and
                p not in {ruler(chart,h) for h in (6,8,12)})
            candidates.append({"planet":p,"house":row["house"],"aspect":"SEXTILE" if target==60 else "TRINE",
                "distance_from_exact_deg":residual,"partile_subset":residual<=TOL,
                "own_dignities":row["own_dignities"],"own_debilities":row["own_debilities"],
                "conservative_benefic_subset":bool(eligible)})
    matched=bool(both and any(x["conservative_benefic_subset"] for x in candidates))
    status=("CONSERVATIVE_SOURCE_PATTERN_MATCHED" if matched else
            "BOTH_LORDS_IN_H1_NOT_ESTABLISHED" if not both else
            "BENEFIC_CUSP_TESTIMONY_NOT_ESTABLISHED_IN_CONSERVATIVE_SUBSET")
    return {"rule_id":"LILLY_WAR_OUTCOME_RECONCILIATION","source":"LILLY_WAR",
        "status":status,"both_lords_in_h1":bool(both),"party_positions":positions,
        "h2_testimonies":candidates,"partile_tolerance_deg":TOL,
        "house_policy":"GEOMETRIC_CUSP_INTERVAL",
        "qualification_policy":"CONSERVATIVE_PROJECT_SUBSET_NOT_COMPLETE_LILLY_FORTITUDE_RULE",
        "historical_alternatives":["VICTORY","ATTEMPTED_RECONCILIATION"] if matched else [],
        "actual_outcome_identified":False,"absence_disproves_rule":False}

def composition_analogy(direct,rec):
    """Rule from lawsuit/controversy chapter, never promoted to WAR_END.
    Restrict to verified direct route, with actual direction-specific reception.
    Where the passage is ambiguous (e.g. conjunction without reception),
    leave the condition unresolved rather than force a precedence.
    """
    a=aspect_name(direct)
    mutual=rec.get("mutual_in_evaluated_families") is True
    dirs=rec.get("directions") or []
    complete=rec.get("status")=="COMPLETE" and len(dirs)==2
    count=sum(bool(x.get("reception_types")) for x in dirs)
    status="DIRECT_COMPOSITION_CONDITION_NOT_ESTABLISHED"
    if direct.get("direct_perfection_verified") is True and a:
        if mutual and a in SOFT|{"CONJUNCTION"}:
            status="EASY_COMPOSITION_ANALOGY"
        elif mutual and a in HARD:
            status="COMPOSITION_AFTER_DISPUTE_ANALOGY"
        elif complete and count==1 and a in SOFT|{"CONJUNCTION"}:
            status="THIRD_PARTY_INTERCESSION_ANALOGY"
        elif complete and count==0 and a in SOFT:
            status="COMPOSITION_AFTER_DISPUTE_ANALOGY"
        elif not complete:
            status="RECEPTION_COMPLETENESS_REQUIRED"
        else:
            status="NO_POSITIVE_COMPOSITION_RULE_MATCHED"
    return {"rule_id":"LILLY_DISPUTE_COMPOSITION","source":"LILLY_DISPUTE",
        "scope":"ANALOGY_ONLY","status":status,"aspect":a,
        "direct_verified":direct.get("direct_perfection_verified") is True,
        "mutual_reception":mutual,"reception_complete":complete,
        "directional_reception_count":count,"war_termination_inferred":False}

def mediated(perf,a,b):
    rows=[]
    for t in perf.get("translations") or []:
        p=t.get("translator")
        if (p in PLANETS and p not in {a,b} and {t.get("source_planet"),t.get("target_planet")}=={a,b}
            and t.get("status")=="TRANSLATION_VERIFIED" and
            all(t.get(k) is True for k in ("translation_verified","dynamic_ephemeris_verified","chronology_verified","motion_verified"))):
            rows.append({"kind":"TRANSLATION","mediator":p,
                "leg_aspects":[(t.get(k) or {}).get("aspect") for k in ("source_orb","target_orb")],
                "source":"PARTY_CONTEXT_VERIFIED_TRANSLATION"})
    for c in perf.get("collections") or []:
        p=c.get("collector")
        if (p in PLANETS and p not in {a,b} and {c.get("querent_planet"),c.get("quesited_planet")}=={a,b}
            and c.get("status")=="COLLECTION_VERIFIED" and
            all(c.get(k) is True for k in ("collection_verified","dynamic_contacts_verified","motion_gate_passed",
                "refranation_clear","reception_gate_passed","strength_gate_passed"))):
            provenance=c.get("gate_provenance") or {}
            rows.append({"kind":"COLLECTION","mediator":p,
                "leg_aspects":[provenance.get("querent_aspect"),provenance.get("quesited_aspect")],
                "source":"PARTY_CONTEXT_VERIFIED_COLLECTION"})
    return rows

def motion_contacts(chron,a,b):
    if a==b or a not in PLANETS or b not in PLANETS:return []
    if chron.get("status")!="BOUNDED_CHRONOLOGY_EVALUATED" or not chron.get("epoch_positions_verified"):
        return []
    out=[]
    for x in chron.get("contact_motion_v35") or []:
        if set(x.get("pair") or [])!={a,b}:continue
        t=x.get("astronomical_offset_days")
        if not num(t):continue
        out.append({"aspect":x["aspect"],"phase":"PAST" if t< -1e-6 else "FUTURE" if t>1e-6 else "EPOCH",
            "astronomical_offset_days":t,"exact_longitudes_deg":x.get("exact_longitudes_deg") or {}})
    return sorted(out,key=lambda x:x["astronomical_offset_days"])

def diplomacy(chart,a,b,perf,chron,sect):
    """H5/H11 from the explicit embassy chapter. These are candidate roles,
    not assertions that diplomats or a real negotiation exist.
    """
    h5,h11=ruler(chart,5),ruler(chart,11)
    routes=mediated(perf,a,b)
    for x in routes:
        x["h11_ruler_match"]=x["mediator"]==h11
        x["h5_ruler_match"]=x["mediator"]==h5
    pairs=[]
    for p,q,scope in ((h5,a,"H5_H1"),(h5,b,"H5_H7"),(h5,h11,"H5_H11")):
        contacts=motion_contacts(chron,p,q)
        distinct=p!=q and p in PLANETS and q in PLANETS
        pairs.append({"context":scope,"planets":[p,q],"distinct":distinct,
            "reception":pair_reception(chart,p,q,sect) if distinct else None,
            "future_contact_types":[x["aspect"] for x in contacts if x["phase"]=="FUTURE"],
            "past_contact_types":[x["aspect"] for x in contacts if x["phase"]=="PAST"]})
    return {"rule_id":"LILLY_EMBASSY_ALLIANCE","source":"LILLY_EMBASSY",
        "candidate_embassy_ruler":h5,"candidate_alliance_ruler":h11,
        "status":"H11_MEDIATOR_GEOMETRY_FOUND_MISSION_SCOPE_UNCONFIRMED" if any(x["h11_ruler_match"] for x in routes)
            else "DIPLOMATIC_CONTEXT_UNCONFIRMED",
        "verified_party_mediation":routes,"supporting_contexts":pairs,
        "explicit_embassy_identity_established":False,"alliance_renewal_established":False,
        "not_a_ceasefire_or_termination_rule":True}

def frawley_review(chart,a,b,conflict,chron,sect):
    """Use Frawley's own direction convention; retain contact ambiguity.
    Contact-epoch reception changes are computed only from V35 verified
    exact longitudes; future triplicity is deliberately unassessed.
    """
    current=frawley_reception(chart,a,b,sect)
    contacts=motion_contacts(chron,a,b)
    next_hit=next((x for x in contacts if x["phase"]=="FUTURE"),None)
    future=None
    if next_hit:
        ll=next_hit["exact_longitudes_deg"]
        target={"CONJUNCTION":0,"SEXTILE":60,"SQUARE":90,"TRINE":120,"OPPOSITION":180}.get(next_hit["aspect"])
        if target is not None and all(num(ll.get(p)) for p in (a,b)) and abs(sep(ll[a],ll[b])-target)<=TOL:
            positions=dict(chart["planets"])
            for p in (a,b):positions[p]={**positions[p],"longitude":ll[p]}
            future=frawley_reception({**chart,"planets":positions},a,b,"UNRESOLVED")
    original=conflict.get("frawley") or {}
    return {"rule_id":"FRAWLEY_WAR_SETTLEMENT_DISAMBIGUATION","source":"FRAWLEY_WAR",
        "status":"CONTACT_TYPE_UNRESOLVED" if next_hit or (original.get("contact") or {}).get("aspect")
            else "NO_CONTACT_FOUND_IN_EVALUATED_SCOPE",
        "current_reception":current,"future_contact_aspect":next_hit["aspect"] if next_hit else None,
        "reception_at_future_contact":future,
        "future_reception_triplicity_unassessed":future is not None,
        "actual_enemy_independently_established":False,"objectives_independently_established":False,
        "admitted_interpretation":"CONTACT_MAY_BE_NEGOTIATION_OR_CONFLICT",
        "historical_contact_is_terminal_event":False}

def bonatti_review(chart,a,b,direct,rec,prior_conflict):
    """Separate medieval author. Ch.21 concerns war/contest, with a specific
    querent scope. Do not equate an H1/H7 home-side binding to the author's
    commander/proxy qualification or replace his sovereign H10/H4 branch.
    Evaluate the conditional pattern; no real intentions inferred.
    """
    asp=aspect_name(direct)
    dirs=rec.get("directions") or []
    perfect=[]
    for d in dirs:
        fs=set(d.get("reception_types") or [])
        if fs&{"domicile","exaltation"} or len(fs&{"term","triplicity","face"})>=2:
            perfect.append({"receiver":d.get("receiver"),"received":d.get("received"),"families":sorted(fs)})
    complete=rec.get("status")=="COMPLETE" and len(dirs)==2
    no_reception=complete and not any(d.get("reception_types") for d in dirs)
    status="PEACE_PATTERN_NOT_ESTABLISHED"
    if direct.get("direct_perfection_verified") is True:
        if asp in SOFT and perfect:
            status="BEFORE_CLASH_PATTERN_OUTSIDE_ONGOING_WAR" if prior_conflict else "BEFORE_CLASH_PATTERN_CONDITIONAL"
        elif asp in HARD or (asp in SOFT and no_reception):
            status="AFTER_CONTENTION_RECONCILIATION_PATTERN_CONDITIONAL"
        elif asp in SOFT and not complete:
            status="RECEPTION_COMPLETENESS_REQUIRED"
    speeds={p:chart["planets"][p].get("speed_longitude") for p in (a,b)}
    states={p:"UNKNOWN" if not num(v) else "DIRECT" if v>1e-7 else "RETROGRADE" if v< -1e-7 else "STATIONARY"
            for p,v in speeds.items()}
    # A before-clash condition cannot be transported into an already
    # ongoing war. Durability is conditional on the peace pattern itself.
    applicable=status in {"AFTER_CONTENTION_RECONCILIATION_PATTERN_CONDITIONAL","BEFORE_CLASH_PATTERN_CONDITIONAL"}
    durability="PEACE_PATTERN_NOT_ESTABLISHED_OR_SCOPE_INAPPLICABLE"
    if applicable:
        if "RETROGRADE" in states.values():durability="HISTORICAL_UNSTABLE_PEACE_TESTIMONY_CONDITIONAL"
        elif all(v=="DIRECT" for v in states.values()):durability="HISTORICAL_FIRM_PEACE_TESTIMONY_CONDITIONAL"
        else:durability="MOTION_STATE_UNRESOLVED"
    return {"rule_id":"BONATTI_RECONCILIATION_AND_DURABILITY","sources":["BONATTI_WAR","BONATTI_RECEPTION"],
        "status":status,"aspect":asp,"perfect_receptions":perfect,"no_reception_established":no_reception,
        "reception_table_policy":"SHARED_LILLY_TABLE_NOT_INDEPENDENT_BONATTI_TABLE",
        "motion_states":states,"durability_testimony":durability,
        "stronger_soft_aspect_condition":asp in SOFT and durability=="HISTORICAL_FIRM_PEACE_TESTIMONY_CONDITIONAL",
        "author_role_scope":"COMMANDER_OR_CONCERNED_PROXY_NOT_ESTABLISHED",
        "author_role_scope_verified":False,"actual_peace_confirmed":False,
        "real_person_intent_inferred":False,"calendar_timing_available":False}

def h4_context(chart,a,b,chron,sect):
    p=ruler(chart,4)
    return {"sources":["LILLY_H4","FRAWLEY_H4"],"house":4,"ruler":p,
        "condition":condition(chart,p,sect) if p in PLANETS else None,
        "party_contacts":[{"party_planet":q,"distinct":p!=q,
            "future_aspects":[x["aspect"] for x in motion_contacts(chron,p,q) if x["phase"]=="FUTURE"]} for q in (a,b)],
        "status":"SUPPORTING_OUTCOME_CONTEXT_ONLY",
        "automatically_selected_as_terminal_significator":False}

def evaluate(chart,comparison):
    event_report=comparison.get("event_specific_doctrine") or {}
    if event_report.get("event_kind")!="WAR_END":return None
    conflict=event_report.get("conflict_doctrine_v26") or {}
    ctx=event_report.get("party_context") or {}
    pair=principal_pair(chart,event_report.get("role_pair") or [],
        (({"HOME_SIDE","CONFLICT_SIDE"},1),({"OPPOSING_SIDE"},7)))
    ready=(pair and pair==conflict.get("party_pair") and
        conflict.get("party_calculation_verified") is True and match_calculated_pair(pair,ctx)
        and pair[0]["planet"]!=pair[1]["planet"])
    base={"schema_version":VERSION,"authority":"HISTORICAL_SOURCE_SCOPED_SUBEVENT_ASSESSMENT",
        "event_kind":"WAR_END","party_pair":pair or [],"sources":SOURCES,
        "existing_conflict_state":conflict.get("existing_conflict_state","UNKNOWN"),
        "prior_conflict_confirmed":conflict.get("existing_conflict_state") in {"EXISTING_CONFLICT","KNOWN_EXISTING_CONFLICT"},
        "terminal_event_rule_certified":False,"event_judgment_changed":False,
        "event_timing_changed":False,"empirical_prediction_validated":False,"subevents":[]}
    if not ready:return {**base,"status":"DISTINCT_H1_H7_PARTY_CALCULATION_REQUIRED",
        "terminal_assessment":"INDETERMINATE","terminal_missing":["VERIFIED_PARTY_CALCULATION","SOURCE_SPECIFIC_TERMINATION_RULE"]}
    a,b=(r["planet"] for r in pair)
    perf=ctx.get("perfection") or {}
    sect=((comparison.get("context_evidence") or {}).get("sect") or {}).get("sect")
    if sect not in {"DAY","NIGHT","UNRESOLVED"}:sect=solar_sect(chart)["sect"]
    rec=pair_reception(chart,a,b,sect)
    chron=comparison.get("frawley_chronology_v30") or {}
    l=war_outcome_pattern(chart,a,b,sect)
    analogy=composition_analogy(perf.get("direct") or {},rec)
    dip=diplomacy(chart,a,b,perf,chron,sect)
    f=frawley_review(chart,a,b,conflict,chron,sect)
    h4=h4_context(chart,a,b,chron,sect)
    bonatti=bonatti_review(chart,a,b,perf.get("direct") or {},rec,base["prior_conflict_confirmed"])
    # Positive testimony for a narrowly defined intermediate event cannot
    # become a terminal event, even when both authors' geometry is positive.
    subevents=[
      {"id":"RECONCILIATION_ATTEMPT","status":l["status"],
       "historical_alternatives":l["historical_alternatives"],"source":"LILLY_WAR"},
      {"id":"MEDIATED_AGREEMENT","status":dip["status"],"source":"LILLY_EMBASSY"},
      {"id":"NEGOTIATED_SETTLEMENT","status":f["status"],"source":"FRAWLEY_WAR"},
      {"id":"CEASEFIRE","status":"NO_DISTINCT_SOURCE_RULE_ESTABLISHED"},
      {"id":"PEACE_AGREEMENT","status":"NO_DISTINCT_SOURCE_RULE_ESTABLISHED"},
      {"id":"DURABLE_TERMINATION","status":"CONDITIONAL_PEACE_DURABILITY_IS_NOT_TERMINATION",
       "historical_durability_testimony":bonatti["durability_testimony"],"source":"BONATTI_WAR"}]
    missing=["EXPLICIT_TERMINATION_DEFINITION","SOURCE_SUPPORTED_TERMINAL_DISCRIMINATOR"]
    if not base["prior_conflict_confirmed"]:missing.insert(0,"PRIOR_CONFLICT_STATE_NOT_CONFIRMED")
    return {**base,"status":"SOURCE_SCOPED_SUBEVENTS_EVALUATED",
        "lilly":{"war_outcome":l,"composition_analogy":analogy,"diplomacy":dip},
        "frawley":f,"bonatti":bonatti,"h4_context":h4,"subevents":subevents,
        "terminal_assessment":"INDETERMINATE","terminal_missing":missing,
        "symbolic_event_timing_available":False}

def section_view(report,key):
    if not report:return {}
    if key=="LILLY":return report.get("lilly") or {}
    if key=="FRAWLEY":return report.get("frawley") or {}
    if key=="COMPARISON":return {"subevents":report["subevents"],"h4_context":report.get("h4_context"),"bonatti":report.get("bonatti"),
        "prior_conflict_confirmed":report["prior_conflict_confirmed"],"terminal_assessment":report["terminal_assessment"]}
    if key=="TIMING":return {"terminal_assessment":report["terminal_assessment"],
        "terminal_missing":report["terminal_missing"],"symbolic_event_timing_available":False}
    return {}

def describe(key,row):
    if not row:return ""
    if key=="LILLY":
        w=row["war_outcome"];c=row["composition_analogy"];d=row["diplomacy"]
        lines=["V38. Ліллі: "+("обидва управителі розташовані у H1" if w["both_lords_in_h1"]
            else "умова розташування обох управителів у H1 не виконана")+".",
            "Правило результату війни: "+w["status"]+".",
            "Правило узгодження суперечки (аналогія, не завершення війни): "+c["status"]+".",
            "Дипломатичні кандидати: H5 — "+str(NAMES.get(d["candidate_embassy_ruler"],"не визначено"))+
            ", H11 — "+str(NAMES.get(d["candidate_alliance_ruler"],"не визначено"))+
            "; підтверджених математичних посередників — "+str(len(d["verified_party_mediation"]))+
            ". Реальну дипломатичну місію не встановлено."]
        if w["historical_alternatives"]:lines.append("Історичне правило допускає дві альтернативи — перемогу або спробу примирення; не розрізняє їх.")
        return " ".join(lines)
    if key=="FRAWLEY":
        return ("V38. Фроулі: окремо перевірено спрямовані рецепції та "+
            ("наступний геометричний контакт; "+("рецепції у момент контакту також обчислено. " if row["reception_at_future_contact"] else "")
              if row["future_contact_aspect"] else "наявність майбутнього контакту у скінченному горизонті. ")+
            "Тип контакту не визначено як перемир'я або угоду; цілі та фактичного противника не можна вивести з аспекту.")
    if key=="COMPARISON":
        return ("V38. Спроба примирення, посередництво, переговорне врегулювання, перемир'я, мирна угода та тривале завершення — різні події. "+
            ("H4 розглянуто лише як допоміжний контекст результату. " if row.get("h4_context") else "")+
            ("Окрема перевірка Бонатті: "+row["bonatti"]["status"]+"; "+row["bonatti"]["durability_testimony"]+
              ". Авторську перспективу полководця або уповноваженого запитувача не підтверджено. " if row.get("bonatti") else "")+
            "Наведені історичні свідчення не встановлюють остаточного припинення війни.")
    return "V38. Для остаточного завершення не встановлено окремого правила події та допущеного маршруту. Календарний строк не визначено."
