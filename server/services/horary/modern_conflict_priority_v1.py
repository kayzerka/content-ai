"""Source-scoped conflict-resolution reference for the MODERN Expert.
Maryna Tsakhlo, Шпаргалка Що переважає.pdf, pp.2–6.
This layer explains priority and discrepancies; it cannot change Engine
judgment, activate an unsupported prediction or bypass the existing VOC gate.
"""
from math import isfinite

VERSION="TSAKHLO_CONFLICT_PRIORITY_V2"
from . import modern_lilith_context_v1 as lilith
FID="PARAM:MODERN_EXPERT:CONFLICT_PRIORITY"
SOURCE={"title":"Шпаргалка Що переважає.pdf","author":"Марина Цахло",
        "sha256":"57b3b7f41f04cd3d0a71ba287fa934a25da46ea5a5735227fffdf76101da895f","pages":[2,3,4,5,6]}
RULES=[
 {"step":1,"page":3,"rule":"VOC: стоп; символічно зберігається поточний стан, не автоматичне ні. Конспект згадує також сигніфікатор без курсу, але не визначає його окремого алгоритму."},
 {"step":2,"page":4,"rule":"Вузли і Ліліт тільки у двох домах самого питання переважають афетику в межах власного свідчення. Північний вузол сприятливіший, Південний менш сприятливий. Інші доми не впливають. Не скасовують автоматично відсутність аспекту у прямому питанні."},
 {"step":3,"page":5,"rule":"У прямому питанні-дії за методикою конспекту наявність аспекту між двома сигніфікаторами важливіша за його гармонійність; відсутність аспекту означає ні. Винятково сильна афетика (наприклад, екзальтація разом із трипліцитетом або взаємна рецепція) може дати позитивний напрям навіть без прямого аспекту. Слабка афетика не замінює аспект."},
 {"step":4,"page":6,"rule":"За наявності аспекту слабка афетика та напруга описують складність, можливу затримку, манеру реалізації, а не механічне ні. Вузли та Ліліт не універсальні вето."}]
def house_at(lon,cusps):
    if type(lon) not in (int,float) or not isfinite(lon) or len(cusps)!=12 or any(type(c) not in (int,float) or not isfinite(c) for c in cusps):
        raise ValueError("Invalid point or cusp geometry")
    lengths=[(cusps[(i+1)%12]-cusps[i])%360 for i in range(12)]
    if not all(0<x<360 for x in lengths) or abs(sum(lengths)-360)>1e-6:
        raise ValueError("Invalid zodiac cusp ordering")
    matches=[i+1 for i in range(12) if (lon-cusps[i])%360<lengths[i]]
    if len(matches)!=1:raise ValueError("Point house unresolved")
    return matches[0]
def node_context(points,cusps,role_houses):
    rows={}
    for pole in ("NORTH","SOUTH"):
        variants={}
        for variant in ("MEAN","TRUE"):
            key=pole+"_NODE_"+variant
            if key in points:
                h=house_at(points[key],cusps)
                variants[variant]={"house":h,"roles":[r for r,n in role_houses.items() if h==n]}
        # A convention was not selected by the Engine. Both variants must
        # agree on the exact house; one known variant does not settle it.
        agreed=len(variants)==2 and variants["MEAN"]==variants["TRUE"]
        roles=variants["MEAN"]["roles"] if agreed else []
        rows[pole]={"variants":variants,"status":"AGREED_IN_QUESTION_HOUSE" if agreed and roles else "AGREED_OUTSIDE_QUESTION" if agreed else "UNRESOLVED_VARIANT",
            "roles":roles,"symbolic_direction":("MORE_FAVORABLE" if pole=="NORTH" else "LESS_FAVORABLE") if roles else None}
    return rows
def build(analysis,branch,gate,contacts):
    roles=branch["binding"]["roles"]
    role_houses={k:roles[k]["radical_house"] for k in ("subject","matter")}
    pair=[roles[k]["planet"] for k in ("subject","matter")]
    if any(type(h) is not int or not 1<=h<=12 for h in role_houses.values()):raise ValueError("Invalid role house")
    point_context=branch.get("point_context") or {}
    points=point_context.get("points") or {}
    cusps=analysis["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]["cusps"]
    nodes=node_context(points,cusps,role_houses)
    lilith_context=lilith.context(point_context.get("lilith"),cusps,role_houses,analysis["chart"]["jd_ut"],house_at)
    conditions=branch["conditions"]
    capacities={}
    for p in dict.fromkeys(pair):
        d=conditions[p].get("dignity_context") or {}
        capacities[p]={"exaltation":d.get("exaltation"),"triplicity":d.get("triplicity"),"fall":d.get("fall"),"detriment":d.get("detriment"),
            "documented_exception_example":d.get("exaltation") is True and d.get("triplicity") is True}
    reception=(branch.get("reception") or {}).get("mutual_domicile")
    direct=[r for r in contacts.get("direct",[]) if len(r.get("bodies") or [])==2 and set(r["bodies"])==set(pair)]
    j=branch.get("judgment") or {}
    admitted=[]
    qualified=[]
    for bucket in ("support","obstacles"):
        for r in j.get(bucket) or []:
            if len(r.get("bodies") or [])==2 and set(r["bodies"])==set(pair):
                ids=set(r.get("evidence_ids") or [])
                for c in direct:
                    if c.get("event_id") in ids and c.get("phase_at_question") in ("APPLYING","EXACT"):
                        item={"event_id":c["event_id"],"aspect":c.get("aspect"),"bucket":bucket,"rule":r.get("rule")}
                        admitted.append(item)
                        if (c.get("within_orb") is True
                            and c.get("intervening_context_count")==0
                            and not r.get("ingress_station") and not r.get("intervening_contacts")):
                            qualified.append(item)
    strong=any(r["documented_exception_example"] for r in capacities.values()) or reception is True
    # Raw direct candidates are not equivalent to admitted perfection.
    # No contact in a finite search is not exhaustive proof of absence.
    aspect_state="ADMITTED_PRINCIPAL_CONTACT" if admitted else "CANDIDATES_ONLY" if direct else "NO_DIRECT_CONTACT_IN_CONFIGURED_SEARCH"
    gate_status=(gate or {}).get("status","UNKNOWN")
    notes_state="STOP" if gate_status=="VOC" else "VOC_UNRESOLVED" if gate_status!="NOT_VOC" else "CONTACT_PRESENT_REFERENCE" if qualified else "CONTACT_REQUIRES_CONTEXT" if admitted or direct else "POSSIBLE_STRONG_AFFETIC_EXCEPTION" if strong else "CONTACT_OR_EXCEPTION_NOT_ESTABLISHED"
    tensions=[]
    if admitted and j.get("status") in ("OBSTRUCTIVE","NO","CONFLICTING","INDETERMINATE"):
        tensions.append("NOTE_CONTACT_PRESENCE_RULE_DIFFERS_FROM_ADOPTED_JUDGMENT; describe discrepancy, not a new verdict")
    if strong and not admitted:
        tensions.append("NOTE_STRONG_AFFETIC_EXCEPTION_CANDIDATE; not certified sufficient for this event")
    if admitted and not qualified:tensions.append("DIRECTIONAL_CONTACT_NOT_UNOBSTRUCTED_PERFECTION")
    if lilith_context["roles"]:tensions.append("NOTE_LILITH_QUESTION_HOUSE_CONTEXT; no factual motive or universal polarity established")
    if any(r["roles"] for r in nodes.values()):
        tensions.append("NOTE_NODE_HOUSE_PRIORITY_CONTEXT; not independent event proof or automatic override")
    return {"version":VERSION,"source":SOURCE,"rules":RULES,
        "authority":"SOURCE_SCOPED_INTERPRETATION_PRIORITY_NOT_ENGINE_OVERRIDE",
        "scope":j.get("scope"),"primary_status":j.get("status"),"role_houses":role_houses,
        "role_planets":pair,"voc_status":gate_status,"nodes":nodes,"node_convention":"UNSELECTED_REQUIRE_VARIANT_AGREEMENT",
        "lilith":lilith_context,
        "aspect_state":aspect_state,"admitted_principal_contacts":admitted,"unobstructed_directional_candidates":qualified,
        "contact_authority":"DIRECTIONAL_EVIDENCE_NOT_CERTIFIED_PERFECTION",
        "strong_affetic_examples":capacities,"mutual_domicile":reception,
        "strong_affetic_exception_candidate":strong,"reference_state":notes_state,
        "indirect_status":contacts.get("indirect_status"),"tensions":tensions,
        "limits":["Do not infer a separate significator VOC algorithm from the note.",
                  "Do not apply action yes/no rules to descriptive or other unqualified scopes.",
                  "No actual event, delay duration, date, hidden motive, or psychological fact established.",
                  "The note's direct-action rule is not identical to MODERN_10 adopted judgment; disclose disagreements instead of silently overriding.",
                  "No missing triplicity or Lilith placement may be invented."]}
def summary(z):
    if z["voc_status"]=="VOC":return "Місяць без курсу: трактування зупинено."
    parts=[]
    if z["voc_status"]!="NOT_VOC":parts.append("Курс Місяця не підтверджено; правило зупинки не можна вважати перевіреним.")
    role_names={"subject":"суб’єкта","matter":"предмета"}
    for pole,row in z["nodes"].items():
        name="Північний" if pole=="NORTH" else "Південний"
        if row["roles"]:
            parts.append(name+" вузол: обидва варіанти у домі "+"/".join(role_names[r] for r in row["roles"])+".")
        elif row["status"]=="AGREED_OUTSIDE_QUESTION":parts.append(name+" вузол поза домами питання; за шпаргалкою не враховується.")
        else:parts.append(name+" вузол: положення за двома варіантами не узгоджене або недоступне.")
    l=z["lilith"]
    if l["status"]=="AGREED_IN_QUESTION_HOUSE":
        parts.append("Обидва варіанти Ліліт у домі "+"/".join(role_names[r] for r in l["roles"])+": додатковий контекст обережності, не доказ прихованих мотивів.")
    elif l["status"]=="AGREED_OUTSIDE_QUESTION":
        parts.append("Обидва варіанти Ліліт поза домами питання; за шпаргалкою не враховуються.")
    else:parts.append("Положення Ліліт для правила не узгоджене або недоступне; не враховується.")
    if z["aspect_state"]=="ADMITTED_PRINCIPAL_CONTACT":
        parts.append("Є допущене спрямоване свідчення контакту основних сигніфікаторів; його напруженість сама по собі не означає відмову за шпаргалкою.")
        if not z["unobstructed_directional_candidates"]:parts.append("Контакт потребує оцінки проміжних перешкод; підтвердження безперешкодної реалізації немає.")
    elif z["aspect_state"]=="CANDIDATES_ONLY":
        parts.append("Є кандидати контакту, але їх не допущено як достатнє свідчення події.")
    else:parts.append("Прямого контакту у межах налаштованого пошуку не встановлено; це не доказ повної відсутності аспекту.")
    if z["strong_affetic_exception_candidate"]:parts.append("Зафіксовано ознаку можливого винятку сильної афетики; достатність для події не підтверджено.")
    else:parts.append("Достатньо підтвердженого винятку сильної афетики не встановлено.")
    if z["tensions"]:parts.append("Порядок шпаргалки є окремим контекстом; основне судження MODERN_10 не підмінено.")
    return " ".join(parts)
