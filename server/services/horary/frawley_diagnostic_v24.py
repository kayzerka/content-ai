
"""Source-scoped historical diagnostics, not empirically validated predictions.

First-edition Frawley: The Horary Textbook (2005), chapters 8 and 9,
pp. 71–78 and 84–99. The available transcription is not a verified
revised edition or independently transcribed dignity table.
"""
from itertools import combinations
from math import isfinite
from .context_evidence import PLANETS,position_dignities,POLICY

VERSION="HORAR_FRAWLEY_DIAGNOSTIC_V24"
SOURCE="https://pdfcoffee.com/john-frawley-the-horary-textbook-3-pdf-free.html"
RULES={
    "RECEPTION_DIRECTION":"2005 ch.8 pp.71–78",
    "RECEPTION_AMBIVALENCE":"2005 ch.8 pp.74–78",
    "EXACT_CONTACT_NO_MOIETY":"2005 ch.9 pp.97–98",
    "SIGN_CHANGE_CONTEXT":"2005 ch.9 pp.90–91",
    "FUTURE_TRANSLATION_COLLECTION":"2005 ch.9 pp.92–94",
    "INTERVENING_CONTACT_CONTEXT":"2005 ch.9 pp.94–97",
}
POS=("domicile","exaltation","triplicity","term","face")
NEG=("detriment","fall")
ASPECTS=(("CONJUNCTION",0.),("SEXTILE",60.),("SQUARE",90.),("TRINE",120.),("OPPOSITION",180.))
HORIZON=7.0 # Engineering bound, never symbolic timing or lifespan.
EPS=1e-7

def number(x):
    return type(x) in (float,int) and isfinite(x)

def position(chart,p):
    return chart["planets"][p]["longitude"]

def direction(chart,actor,target,sect):
    """Frawley's actor is the planet occupying the other planet's dignity.
    Do not copy the V14 receiver/received convention, or subtract scores.
    """
    d=position_dignities(position(chart,actor),sect)
    positive=[k for k in POS if d[k]==target]
    negative=[k for k in NEG if d[k]==target]
    unknown=["triplicity"] if sect=="UNRESOLVED" else []
    polarity=("AMBIVALENT" if positive and negative else
              "POSITIVE_IN_EVALUATED_FAMILIES" if positive and unknown else
              "NEGATIVE_IN_EVALUATED_FAMILIES" if negative and unknown else
              "POSITIVE_ONLY" if positive else "NEGATIVE_ONLY" if negative else
              "UNRESOLVED" if unknown else "NO_RECEPTION_IN_EVALUATED_FAMILIES")
    return {"actor":actor,"target":target,"actor_sign":d["sign"],"actor_degree":d["degree"],
            "positive_families":positive,"negative_families":negative,
            "unevaluated_families":unknown,"polarity":polarity,
            "strong_positive_families":[k for k in positive if k in {"domicile","exaltation"}],
            "moderate_positive_families":[k for k in positive if k=="triplicity"],
            "minor_positive_families":[k for k in positive if k in {"term","face"}],
            "status":"PARTIAL" if unknown else "COMPLETE",
            "interpretation_scope":"SYMBOLIC_PLANET_TO_PLANET_DISPOSITION_NOT_PERSON_FACT"}

def reception(chart,a,b,sect):
    if a==b or a not in PLANETS or b not in PLANETS:
        return {"status":"DISTINCT_CLASSICAL_PLANETS_REQUIRED","directions":[]}
    ab,ba=direction(chart,a,b,sect),direction(chart,b,a,sect)
    return {"status":"COMPLETE" if ab["status"]==ba["status"]=="COMPLETE" else "PARTIAL",
        "directions":[ab,ba],"positive_reciprocity":bool(ab["positive_families"] and ba["positive_families"]),
        "negative_reciprocity":bool(ab["negative_families"] and ba["negative_families"]),
        "any_ambivalence":any(x["polarity"]=="AMBIVALENT" for x in (ab,ba)),
        "dignity_table_policy":POLICY,"table_scope":"SHARED_NUMERICAL_TABLE_NOT_INDEPENDENTLY_TRANSCRIBED",
        "reception_algorithm":VERSION,"numerical_score_used":False,"aspect_required_for_disposition":False}

def elapsed(hit,horizon):
    t=getattr(hit,"time_from_chart_days",None)
    return float(t) if number(t) and EPS<t<=horizon+EPS else None

def pair_key(a,b):return tuple(sorted((a,b)))

def sign(x):return int((x%360)//30)

def sign_gate(chart,a,b,hit,ingresses,stations):
    """Separate exact geometry from historical ordinary-aspect eligibility.
    A sign transition is not automatic prohibition; context is required.
    Never applies this ordinary gate to the special lifespan chapter as a verdict.
    """
    if any(stations.get(p) is not None and stations[p]<=hit["t"]+EPS for p in (a,b)):
        return "STATION_CONTEXT_REVIEW"
    changes=[]
    for p,x in ((a,hit["longitude_a"]),(b,hit["longitude_b"])):
        initial=position(chart,p)
        ingress=ingresses.get(p)
        if not number(x):return "EXACT_POSITION_UNAVAILABLE"
        changed=sign(initial)!=sign(x)
        if ingress is not None and ingress<=hit["t"]+EPS and not changed:
            return "SIGN_PATH_REVIEW_REQUIRED"
        if changed:
            # At the boundary, avoid assuming whether the ingress is direct.
            delta=(sign(x)-sign(initial))%12
            if delta not in {1,11} or ingress is None or ingress>hit["t"]+EPS:
                return "SIGN_PATH_REVIEW_REQUIRED"
            degree=x%30 if delta==1 else 30-x%30
            changes.append(degree)
    if not changes:return "SAME_SIGN_CONTACT"
    if max(changes)<=3+EPS:return "EARLY_NEXT_SIGN_CONTEXT_REQUIRED"
    if max(changes)<=4+EPS:return "NEXT_SIGN_LIMIT_REVIEW"
    return "OUTSIDE_ORDINARY_NEXT_SIGN_LIMIT"

class ContactScan:
    """One bounded shared-ephemeris scan per chart; no Lilly evaluator dependency.
    First verified root per pair/aspect, no repeated-root completeness claim.
    """
    def __init__(self,chart,exact,station,ingress,horizon=HORIZON):
        self.chart=chart
        self.exact=exact
        self.station=station
        self.ingress=ingress
        self.horizon=horizon
        self.contacts={}
        self.stations={}
        self.ingresses={}
        self.errors=[]
        self.calls=0

    def scan(self):
        for p in PLANETS:
            for fn,store,kind in ((self.station,self.stations,"STATION"),(self.ingress,self.ingresses,"INGRESS")):
                try:
                    hit=fn(p,max_days=self.horizon)
                    t=elapsed(hit,self.horizon) if hit is not None else None
                    if hit is not None and t is None:self.errors.append({"planet":p,"kind":kind,"error":"UNVERIFIED_TIME"})
                    store[p]=t
                except Exception as exc:
                    self.errors.append({"planet":p,"kind":kind,"error":type(exc).__name__})
        for a,b in combinations(PLANETS,2):
            rows=[]
            for aspect,angle in ASPECTS:
                try:
                    self.calls+=1
                    h=self.exact(a,b,aspect_name=aspect,aspect_angle_deg=angle,max_days=self.horizon)
                    if h is None:continue
                    t=elapsed(h,self.horizon)
                    x,y=getattr(h,"longitude_a",None),getattr(h,"longitude_b",None)
                    if t is None or getattr(h,"dynamically_verified",False) is not True or not(number(x) and number(y)):
                        self.errors.append({"pair":[a,b],"aspect":aspect,"error":"UNVERIFIED_ROOT"})
                        continue
                    sep=abs((x-y+180)%360-180)
                    if abs(sep-angle)>1e-3:
                        self.errors.append({"pair":[a,b],"aspect":aspect,"error":"ROOT_ANGLE_MISMATCH"})
                        continue
                    item={"pair":[a,b],"aspect":aspect,"t":t,"longitude_a":x,"longitude_b":y}
                    item["sign_gate"]=sign_gate(self.chart,a,b,item,self.ingresses,self.stations)
                    rows.append(item)
                except Exception as exc:
                    self.errors.append({"pair":[a,b],"aspect":aspect,"error":type(exc).__name__})
            self.contacts[pair_key(a,b)]=sorted(rows,key=lambda h:(h["t"],h["aspect"]))
        return self

    def first(self,a,b):
        return next(iter(self.contacts.get(pair_key(a,b),[])),None)

    def between(self,p,until,exclude=()):
        """Other verified first roots, not an assertion that all roots are known."""
        out=[]
        for q in PLANETS:
            if q==p or q in exclude:continue
            for hit in self.contacts.get(pair_key(p,q),[]):
                if hit["t"]<until-EPS:out.append(hit)
        return sorted(out,key=lambda h:(h["t"],h["pair"],h["aspect"]))

def contact_view(hit):
    # A relative astronomical quantity is not a calendar prediction.
    return {"pair":hit["pair"],"aspect":hit["aspect"],
            "astronomical_elapsed_days":hit["t"],"sign_gate":hit["sign_gate"]}

def speed(chart,p):
    v=chart["planets"][p].get("speed_longitude")
    return abs(v) if number(v) else None

def mechanisms(scan,a,b,sect):
    first=scan.first(a,b)
    direct={"status":"NO_VERIFIED_ROOT_IN_FINITE_HORIZON","contact":None,"intervening_contacts":[]}
    if first:
        interruptions=scan.between(a,first["t"],(b,))+scan.between(b,first["t"],(a,))
        interruptions.sort(key=lambda h:(h["t"],h["pair"],h["aspect"]))
        direct={"status":"INTERVENING_CONTACT_CONTEXT_REQUIRED" if interruptions else
                "EXACT_CONTACT_GEOMETRY_FOUND" if first["sign_gate"]=="SAME_SIGN_CONTACT" else
                "SIGN_OR_STATION_CONTEXT_REQUIRED",
                "contact":contact_view(first),"intervening_contacts":[contact_view(h) for h in interruptions],
                "moiety_gate_used":False}
    candidates=[]
    for p in PLANETS:
        if p in {a,b}:continue
        one,two=scan.first(a,p),scan.first(b,p)
        if not one or not two:continue
        sa,sb,sp=(speed(scan.chart,x) for x in (a,b,p))
        if not all(number(v) for v in (sa,sb,sp)):continue
        if sp>max(sa,sb)+EPS:kind="TWO_FUTURE_CONTACT_TRANSLATION"
        elif sp<min(sa,sb)-EPS:kind="TWO_FUTURE_CONTACT_COLLECTION"
        else:continue
        legs=sorted((one,two),key=lambda h:h["t"])
        if abs(legs[1]["t"]-legs[0]["t"])<=EPS and kind.endswith("TRANSLATION"):
            continue # simultaneous contacts do not establish sequence
        interruptions=scan.between(p,legs[-1]["t"],(a,b))
        # Also note contacts of each original significator before its own leg.
        interruptions+=scan.between(a,one["t"],(p,))+scan.between(b,two["t"],(p,))
        unique={(tuple(h["pair"]),h["aspect"],h["t"]):h for h in interruptions}
        status=("ADDITIONAL_CONTACT_CONTEXT_REQUIRED" if unique else
                "SIGN_OR_STATION_CONTEXT_REQUIRED" if any(h["sign_gate"]!="SAME_SIGN_CONTACT" for h in legs)
                else "GEOMETRIC_CANDIDATE_CONTEXT_REQUIRED")
        candidates.append({"kind":kind,"mediator":p,"status":status,
            "legs":[contact_view(h) for h in legs],
            "intervening_contacts":[contact_view(h) for h in sorted(unique.values(),key=lambda h:(h["t"],h["pair"],h["aspect"]))],
            "mediator_receptions":[reception(scan.chart,p,a,sect),reception(scan.chart,p,b,sect)],
            "fixed_reception_threshold_used":False,"route_admitted":False})
    if scan.errors:direct["scan_incomplete"]=True
    return {"direct":direct,"indirect_candidates":candidates,
        "scan_status":"INCOMPLETE" if scan.errors else "BOUNDED_FIRST_ROOT_SCAN",
        "unimplemented_variants":["PAST_TO_FUTURE_TRANSLATION","CHAIN_REACTION_TRANSLATION",
            "PAST_LEG_COLLECTION","REPEATED_ROOT_SEQUENCE","CONTEXTUAL_PROHIBITION_JUDGMENT"],
        "route_admitted":False,"event_timing_available":False}

def evaluate(chart,context_report,*,exact,station,ingress):
    rows=[r for r in context_report.get("contexts",[]) if r.get("context_id") in {"FRAWLEY","FRAWLEY_H8"}]
    report={"schema_version":VERSION,"source":{"url":SOURCE,"edition":"2005 first edition, accessible transcription",
        "rules":RULES},"authority":"HISTORICAL_DIAGNOSTIC_ONLY","independent_reception_interpretation":True,
        "independent_contact_topology":True,"shared_ephemeris":True,"shared_dignity_table":True,
        "full_author_engine_complete":False,"event_judgment_changed":False,"event_timing_changed":False,
        "horizon_astronomical_days":HORIZON,"contexts":[]}
    if not rows:
        return {**report,"status":"NO_INDEPENDENT_FRAWLEY_ROLE_BINDINGS","ephemeris_calls":0}
    sect=(context_report.get("sect") or {}).get("sect","UNRESOLVED")
    if sect not in {"DAY","NIGHT","UNRESOLVED"}:sect="UNRESOLVED"
    valid=[r for r in rows if r.get("subject_planet") in PLANETS and r.get("event_planet") in PLANETS
           and r["subject_planet"]!=r["event_planet"]]
    if not valid:
        return {**report,"status":"DISTINCT_FRAWLEY_ROLE_PLANETS_REQUIRED","ephemeris_calls":0}
    try:
        if any(not number(position(chart,p)) for p in PLANETS):
            raise ValueError("Nonfinite classical planet position")
    except (KeyError,TypeError,ValueError):
        return {**report,"status":"CHART_POSITIONS_UNAVAILABLE","ephemeris_calls":0}
    scan=ContactScan(chart,exact,station,ingress).scan()
    for r in valid:
        a,b=r["subject_planet"],r["event_planet"]
        report["contexts"].append({"context_id":r["context_id"],"houses":[r["subject_house"],r["event_house"]],
            "planets":[a,b],"reception":reception(chart,a,b,sect),"mechanisms":mechanisms(scan,a,b,sect),
            "ordinary_aspect_scope":"COMPARATIVE_GEOMETRY_ONLY_NOT_SPECIAL_EVENT_JUDGMENT"})
    return {**report,"status":"DIAGNOSTICS_EVALUATED_WITH_GAPS" if scan.errors or len(valid)!=len(rows) else "DIAGNOSTICS_EVALUATED",
        "ephemeris_calls":scan.calls,"scan_errors":scan.errors}

def explain(report):
    if not report:return ""
    if not report.get("contexts"):
        if report.get("status")=="NO_INDEPENDENT_FRAWLEY_ROLE_BINDINGS":
            return "Окремі домові ролі Фроулі для цього питання не підтверджено; незалежний розрахунок не підмінено парами Ліллі."
        return "Окрему діагностику Фроулі не завершено: "+str(report.get("status"))+". Судження та строк не підмінено."
    names=dict(zip(PLANETS,("Сонце","Місяць","Меркурій","Венера","Марс","Юпітер","Сатурн")))
    families={"domicile":"обитель","exaltation":"екзальтація","triplicity":"трипліцитет",
              "term":"терм","face":"фейс","detriment":"вигнання","fall":"падіння"}
    lines=["V24: окремий алгоритм Фроулі. Числова таблиця гідностей і ефемериди спільні; "
           "напрям ставлення, суперечливі рецепції та послідовність контактів розраховано окремо."]
    for row in report["contexts"]:
        lines.append(row["context_id"]+": "+ " — ".join(names.get(p,p) for p in row["planets"])+".")
        for d in row["reception"]["directions"]:
            pos=", ".join(families[x] for x in d["positive_families"]) or "немає"
            neg=", ".join(families[x] for x in d["negative_families"]) or "немає"
            lines.append(f'{names[d["actor"]]} щодо {names[d["target"]]}: позитивні гідності — {pos}; негативні — {neg}.'
                         +(" Одночасні протилежні свідчення збережено." if d["polarity"]=="AMBIVALENT" else "")
                         +(" Трипліцитет не оцінено." if d["unevaluated_families"] else ""))
        m=row["mechanisms"]
        hit=m["direct"].get("contact")
        lines.append("Знайдено точний астрономічний контакт: "+hit["aspect"]+
                     ". Орб Ліллі не був умовою пошуку." if hit else
                     "У скінченному пошуку не знайдено підтвердженого прямого кореня.")
        if m["direct"]["intervening_contacts"]:
            lines.append("Є попередні контакти з іншими планетами; їх значення потребує предметного контексту.")
        lines.append("Кандидати майбутніх дволанкових механізмів: "+str(len(m["indirect_candidates"]))+
                     ". Не допущені як завершений маршрут події.")
    lines.append("Перевірка обмежена першими точними коренями; минулі ланки, повторні контакти та остаточне доктринальне судження не реалізовано. "
                 "Це не прогноз події або строку.")
    return " ".join(lines)
