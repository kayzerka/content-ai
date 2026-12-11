"""MODERN_10 comprehensive interpretation coverage, archive only.

This module does not change calculation, house selection, VOC or admitted
judgments. Traditional minor dignities are an explicitly separate reference;
antiscia distances and timing candidates are not admitted outcome evidence.
"""
from itertools import combinations
from math import isfinite
import json,re,logging
from . import modern_unified_expert_v1 as unified  # HORAR_UNIFIED_EXPERT_V1
VERSION="MODERN_COMPLETION_V1"
SCOPED="MODERN_SCOPED_EXPERT_V1"
PREFIX="PARAM:MODERN_EXPERT:"
FID=PREFIX+"COMPLETION"
Q=PREFIX+"QUESTION";J=PREFIX+"PRIMARY_JUDGMENT"
NAMES=dict(Sun="Сонце",Moon="Місяць",Mercury="Меркурій",Venus="Венера",Mars="Марс",Jupiter="Юпітер",Saturn="Сатурн",Uranus="Уран",Neptune="Нептун",Pluto="Плутон")
SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
SIGN_UK=dict(zip(SIGNS,("Овен","Телець","Близнюки","Рак","Лев","Діва","Терези","Скорпіон","Стрілець","Козоріг","Водолій","Риби")))
SYSTEMS=("REGIOMONTANUS","PLACIDUS","WHOLE_SIGN")
SYSTEM_NAMES=dict(REGIOMONTANUS="Regiomontanus",PLACIDUS="Placidus",WHOLE_SIGN="Whole Sign")
STATUS=dict(YES="сприятливий напрямок",NO="несприятливий напрямок",CONDITIONAL="умовно сприятливі свідчення",CONFLICTING="суперечливі свідчення",INDETERMINATE="напрямок не визначено",SUPPORTING="сприятливі свідчення без остаточного висновку",OBSTRUCTIVE="свідчення перешкод без категоричної відмови")
CONTACT=dict(SUPPORTING="сприятливе контактне свідчення",OBSTRUCTIVE="несприятливе контактне свідчення",CONDITIONAL="умовне контактне свідчення",CONFLICTING="суперечливі контакти",CONTEXT_REQUIRED="контакти потребують контексту",UNRESOLVED="напрямок контактів не встановлено")
UNITS=dict(MINUTES="хвилини",HOURS="години",DAYS="дні",WEEKS="тижні",MONTHS="місяці",YEARS="роки")
DIGNITY_NAMES=dict(domicile="обитель",exaltation="екзальтація",detriment="вигнання",fall="падіння",triplicity="трипліцитет",term="терм",face="фас")
INTENTS={"STATE","QUALITY","ADVISABILITY","BENEFIT_HARM","COMPARISON","OTHER","EVENT"}
SCOPE_NOTE="Це символічне астрологічне трактування, а не підтверджений прогноз фактичного результату."
def obj(x):return x if isinstance(x,dict) else {}
def finite(x):return type(x) in (float,int) and isfinite(x)
def valid_house(h):return type(h) is int and 1<=h<=12
def subset(x,keys):return {k:x[k] for k in keys if k in x}
def plain(x):return json.loads(json.dumps(x,ensure_ascii=False,allow_nan=False))
def separation(a,b):return abs((a-b+180)%360-180)
def antiscia(lon):
    if not finite(lon) or not 0<=lon<360:raise ValueError("Invalid antiscia longitude")
    return (180-lon)%360
def reference_dignity(planet,sign,degree,sect):
    """Use existing frozen traditional tables without relabeling them modern."""
    from horary_engine.dignities import triplicity_rulers,term_ruler,face_ruler,TRADITIONAL_PLANETS
    if sign not in SIGNS or not finite(degree) or not 0<=degree<30:raise ValueError("Invalid reference dignity")
    tr=triplicity_rulers(sign)
    rulers={"triplicity":tr.get(sect) if sect in ("DAY","NIGHT") else None,"term":term_ruler(sign,degree),"face":face_ruler(sign,degree)}
    return {"authority":"TRADITIONAL_REFERENCE_ONLY_NOT_MODERN_DIGNITY","sect":sect,"rulers":rulers,"triplicity_variants":tr,
            "matches":{k:(planet==v if v is not None and planet in TRADITIONAL_PLANETS else None) for k,v in rulers.items()},
            "numerical_strength":None,"admitted_to_modern_judgment":False}
def timing(b,epoch):
    role=obj(b.get("role_timing_context"));recovery=obj(b.get("symbolic_timing_context"));profile=obj(b.get("timing_profile"))
    candidates=[]
    for name,row,qkey in (("ROLE_MODALITY",role,"quantity"),("RECOVERY",recovery,"symbolic_quantity")):
        q=row.get(qkey);units=row.get("candidate_units") or []
        if finite(q) and q>0 and units and all(u in UNITS for u in units):
            candidates.append({"method":name,"quantity":q,"units":list(dict.fromkeys(units)),"source":row.get("source"),"status":row.get("status"),"selected_unit":None})
    domain=obj(profile.get("symbolic_unit_domain"))
    if finite(domain.get("quantity")) and domain["quantity"]>0 and domain.get("units") and all(u in UNITS for u in domain["units"]):
        candidates.append({"method":"LAVOIE_UNIT_DOMAIN","quantity":domain["quantity"],"units":domain["units"],"source":domain.get("source"),"status":domain.get("status"),"selected_unit":None})
    contacts=[]
    for r in obj(b.get("contact_timing")).get("contacts",[]) or []:
        if not isinstance(r,dict):continue
        d=r.get("days_from_chart")
        if finite(d) and d>=0:contacts.append(subset(r,("kind","contact_ids","days_from_chart","status","authority")))
    return {"status":"SYMBOLIC_CANDIDATES_ONLY" if candidates else "UNIT_OR_ROUTE_UNRESOLVED",
            "astronomical_contacts":contacts,"candidate_units":candidates,"qualitative":subset(profile,("modality","house_class","modality_speed","house_speed")),
            "historical_matrix_routes":profile.get("historical_matrix_routes",[]),"historical_matrix_is_author_preference":False,
            "selected_unit":None,"real_event_date":None,"epoch_jd":epoch,"authority":"ARCHIVED_CONTACTS_AND_SYMBOLIC_REFERENCE_NOT_EVENT_DATE"}
def branch_view(b,geo,epoch):
    from .modern_note_synthesis_v1 import properties,house
    from horary_engine.doctrine_profiles import get_doctrine_profile
    profile=get_doctrine_profile("MODERN_10")
    cs=b["conditions"];positions=geo["planet_facts"];roles=b["binding"]["roles"]
    if set(cs)!=set(NAMES) or set(positions)!=set(NAMES) or set(roles)!={"subject","matter"}:raise ValueError("Incomplete ten-planet role evidence")
    if b.get("intent") not in INTENTS:raise ValueError("Unsupported archived intent")
    sect=obj(b.get("point_context")).get("sect")
    planets={}
    for p,c in cs.items():
        f=positions[p];lon=f["longitude"]
        if not finite(lon) or not 0<=lon<360 or f.get("jd_ut")!=epoch or f.get("planet")!=p:raise ValueError("Chart identity mismatch "+p)
        sign=SIGNS[int(lon//30)];h=c["occupied_house"]
        if c.get("sign")!=sign or c.get("dispositor")!=profile.ruler_of(sign) or not valid_house(h):raise ValueError("Condition mismatch "+p)
        d=obj(c.get("dignity_context"));pr=properties(sign)
        planets[p]={"sign":sign,"degree":lon%30,"longitude":lon,"occupied_house":h,"house_topics":house(h)["topics"],
            "dispositor":c["dispositor"],"motion":c.get("motion"),"house_class":c.get("house_class"),
            "modern_dignity":{k:d.get(k) for k in DIGNITY_NAMES},"modern_unresolved":d.get("unresolved",c.get("unevaluated_dignities",[])),
            "modern_disagreement":d.get("source_disagreement"),"traditional_minor_reference":reference_dignity(p,sign,lon%30,sect),
            "element":pr["element"],"modality":pr["modality"],"process":pr["process"],
            "combustion_threshold_flag":c.get("combustion_within_8_5_deg")}
    bound_roles={}
    for k,r in roles.items():
        h=r["radical_house"];p=r["planet"]
        if not valid_house(h) or p not in planets:raise ValueError("Invalid role")
        cusp=geo["cusps"][h-1]
        if not finite(cusp) or not 0<=cusp<360 or profile.ruler_of(SIGNS[int(cusp//30)])!=p:raise ValueError("Cusp role mismatch")
        bound_roles[k]={"house":h,"planet":p,"topics":house(h)["topics"]}
    base=bound_roles["subject"]["house"];target=bound_roles["matter"]["house"]
    pair=[bound_roles[k]["planet"] for k in ("subject","matter")]
    if b["binding"]["pair"]!=pair:raise ValueError("Pair identity mismatch")
    relevant=list(dict.fromkeys(pair+["Moon"]))
    anti=[]
    for x,y in combinations(relevant,2):
        a=planets[x]["longitude"];z=planets[y]["longitude"]
        anti.append({"bodies":[x,y],"antiscia_longitudes":[antiscia(a),antiscia(z)],
                     "antiscia_distance_deg":separation(antiscia(a),z),
                     "contra_antiscia_distance_deg":separation((antiscia(a)+180)%360,z),
                     "orb_limit":None,"admitted_contact":False})
    pctx=obj(b.get("point_context"))
    points=[subset(r,("planet","point","aspect","orb_deg","phase","geometry_id","authority")) for r in pctx.get("geometry",[]) if isinstance(r,dict) and r.get("planet") in relevant]
    j=obj(b.get("judgment"))
    return {"intent":b["intent"],"bound":b.get("bound") is True,"roles":bound_roles,"pair":pair,"relative_house":(target-base)%12+1,
            "planets":planets,"relevant_planets":relevant,"judgment_status":j.get("status"),"judgment_reason":j.get("reason"),
            "contact_testimony":b.get("symbolic_testimony"),"reception":b.get("reception"),"support":j.get("support",[]),"obstacles":j.get("obstacles",[]),
            "direct_count":len(b.get("direct") or []),"contact_evaluation":b.get("status"),"contact_evaluation_reason":b.get("reason"),"timing":timing(b,epoch),
            "points":{"geometry":points,"applications":pctx.get("applications",[]),"lilith":pctx.get("lilith"),"authority":"FIXED_POINT_CONTEXT_ONLY"},
            "antiscia":{"status":"DISTANCES_ONLY_NO_ADMISSION_THRESHOLD","pairs":anti,"orb_policy":None,"actual_hidden_motive":None},
            "terminal_authority":False}
def build(analysis):
    v=obj(obj(analysis.get("doctrine_comparison")).get("contextual_judgment_v78"));m=obj(v.get("modern_primary"))
    if m.get("primary_model")!="MODERN_10":return None
    if m.get("terminal_authority") is not False:raise ValueError("Unexpected modern authority")
    meta=obj(obj(analysis.get("semantic_metadata")).get("semantic_contract_v75"));systems=obj(m.get("systems"))
    complex_scope=bool(v.get("complex")) or meta.get("status") in ("COMPLEX_ROLE_GRAPH_SYMBOLIC","COMPLEX_BINDING_UNRESOLVED")
    primary=obj(systems.get("REGIOMONTANUS"))
    if not primary:return {"version":VERSION,"scope":"UNRESOLVED","reason":m.get("status"),"systems":{},"combined_judgment":None,"real_event_date":None}
    kind="COMPLEX" if complex_scope else "SINGLE_EVENT" if obj(primary.get("PRIMARY")).get("intent")=="EVENT" else "DESCRIPTIVE"
    plan=obj(meta.get("plan") or v.get("plan"))
    if complex_scope:
        if meta.get("status")!="COMPLEX_ROLE_GRAPH_SYMBOLIC" or meta.get("source")!="OPERATOR_ACCEPTED_RECOMPUTED_GRAPH":raise ValueError("Unverified complex graph")
        branches=plan.get("branches") or []
        labels={r["id"]:r["label"] for r in branches}
        if len(labels)!=len(branches) or set(labels)!=set(primary):raise ValueError("Complex branch identity mismatch")
    else:
        if set(primary)!={"PRIMARY"}:raise ValueError("Unexpected single branch")
        labels={"PRIMARY":"Предмет питання"}
    epoch=analysis["chart"]["jd_ut"];geos=analysis["doctrine_comparison"]["profile_evidence_v31"]["systems"]
    result={}
    for k in SYSTEMS:
        if k not in systems:continue
        if set(systems[k])!=set(primary):raise ValueError("Geometry branch scope mismatch")
        result[k]={bid:branch_view(b,geos[k],epoch) for bid,b in systems[k].items()}
        if complex_scope:
            for r in branches:
                x=result[k][r["id"]]
                if (x["roles"]["subject"]["house"],x["roles"]["matter"]["house"],x["intent"])!=(r["subject_house"],r["matter_house"],r["intent"]):raise ValueError("Graph/branch mismatch")
    if set(result)!=set(systems):raise ValueError("Unknown geometry")
    adopted=obj(m.get("judgment"))
    if kind=="SINGLE_EVENT" and adopted and adopted!=primary["PRIMARY"].get("judgment"):raise ValueError("Primary judgment mismatch")
    synthesis=obj(m.get("synthesis"))
    return plain({"version":VERSION,"scope":kind,"epoch_jd":epoch,"labels":labels,"systems":result,"semantic_intent":meta.get("intent") or plan.get("intent"),
        "graph":subset(plan,("intent","logic","order","axis","direction")) if complex_scope else None,
        "synthesis":synthesis,"primary_status":adopted.get("status") if kind=="SINGLE_EVENT" else None,
        "combined_judgment":None,"real_event_date":None,"authority":"ARCHIVE_GROUNDED_SYMBOLIC_CONTEXT",
        "policy":{"modern_minor_dignities":"UNSELECTED_SOURCE_TABLE","traditional_minor_dignities":"REFERENCE_ONLY",
                  "outer_exaltations":"ARCHIVED_MODERN_REFERENCE_OR_UNRESOLVED","antiscia":"DISTANCES_ONLY_ORB_UNSELECTED",
                  "timing":"NO_EVENT_DATE_FROM_CONTACT_TIME","alternative_systems":"NOT_INDEPENDENT_VOTES"}})
def geometry_statement(c):
    rows=c["systems"]
    if len(rows)<2:return None
    base={k:v["judgment_status"] or v["contact_testimony"] for k,v in rows["REGIOMONTANUS"].items()}
    alt=[{k:v["judgment_status"] or v["contact_testimony"] for k,v in rows[s].items()} for s in SYSTEMS[1:] if s in rows]
    if any(v is None for v in base.values()) or any(any(v is None for v in x.values()) for x in alt):
        return "Альтернативні розрахунки не в усіх випадках дають зіставну оцінку; невизначеність не замінює основного судження."
    if all(x==base for x in alt):
        return "Альтернативні розрахунки мають однакові статуси оцінки з основною системою; відмінності окремих свідчень не є незалежними підтвердженнями."
    return "Альтернативні розрахунки дають відмінні статуси оцінки; цю розбіжність необхідно зберегти окремо, не замінюючи основного судження."
def geometry_detail(c,include_summary=True):
    parts=[]
    for k,rows in c["systems"].items():
        parts.append(SYSTEM_NAMES[k]+": "+"; ".join(c["labels"][bid]+" — "+STATUS.get(b["judgment_status"],CONTACT.get(b["contact_testimony"],"окремий напрямок не встановлено")) for bid,b in rows.items())+".")
    if include_summary and geometry_statement(c):parts.append(geometry_statement(c))
    return " ".join(parts)
def timing_text(t):
    parts=[]
    for c in t["candidate_units"]:
        units=", ".join(UNITS[u] for u in c["units"])
        parts.append(f"Символічна величина {c['quantity']:.3f}; допустимий архівний набір одиниць: {units}. Одиницю не обрано.")
    if not parts:parts.append("Підтверджену символічну одиницю часу за наявними правилами не встановлено.")
    if t["astronomical_contacts"]:
        ds=sorted({r["days_from_chart"] for r in t["astronomical_contacts"]})
        parts.append("Астрономічні контакти від моменту карти (дні): "+", ".join(f"{d:.4f}" for d in ds[:12])+". Це не строки події.")
    parts.append("Фактичну календарну дату не встановлено.")
    return " ".join(parts)
def dignity_text(b):
    parts=[]
    for p in b["relevant_planets"]:
        d=b["planets"][p]["modern_dignity"]
        active=[DIGNITY_NAMES[k] for k,x in d.items() if x is True]
        unknown=[DIGNITY_NAMES[k] for k,x in d.items() if x is None]
        ref=b["planets"][p]["traditional_minor_reference"];matches=[DIGNITY_NAMES[k] for k,x in ref["matches"].items() if x is True]
        parts.append(NAMES[p]+": модернові встановлені гідності/слабкості — "+(", ".join(active) or "немає підтверджених")+
                     "; невизначені — "+(", ".join(unknown) or "немає")+"; традиційна довідка (не голос у MODERN_10) — "+(", ".join(matches) or "немає підтверджених збігів")+".")
    return " ".join(parts)
def reception_scope(b):
    r=obj(b.get("reception"))
    if r.get("status")=="DOMICILE_ONLY":
        a,other,m=(r.get(k) for k in ("a_hosts_b","b_hosts_a","mutual_domicile"))
        if any(type(x) is not bool for x in (a,other,m)) or m!=(a and other):raise ValueError("Invalid domicile reception evidence")
        if m:text="Взаємна рецепція за обителлю встановлена."
        elif a:text="Управитель суб’єкта приймає управителя предмета за обителлю; взаємності за обителлю немає."
        elif other:text="Управитель предмета приймає управителя суб’єкта за обителлю; взаємності за обителлю немає."
        else:text="Рецепції за обителлю в обох напрямках не встановлено."
        return {"evaluated_family":"DOMICILE","subject_hosts_matter":a,"matter_hosts_subject":other,"mutual":m,"other_families_evaluated":False,"server_text":text+" Інші форми рецепції цим розрахунком не визначено."}
    return {"evaluated_family":None,"subject_hosts_matter":None,"matter_hosts_subject":None,"mutual":None,"other_families_evaluated":False,"server_text":"Окрему рецепцію двох управителів не оцінено."}
def contact_scope(b):
    local=b.get("manual_contact_result_v1") or {}
    evaluated=b.get("intent")=="EVENT" and (b.get("bound") is True or
        (local.get("contact_evaluation_status")=="EVALUATED" and local.get("pair")==b.get("pair"))) and len(set(b["pair"]))==2 and b.get("contact_evaluation")=="SOURCE_BOUNDED_TESTIMONY"
    return {"status":"BOUNDED_SEARCH" if evaluated else "NOT_EVALUATED_OR_INCOMPLETE",
            "candidate_count":b["direct_count"] if evaluated else None,
            "server_text":("Прямих контактних кандидатів у межах пошуку: "+str(b["direct_count"])+". Це не доказ відсутності будь-якого аспекту." if evaluated else "Повний подієвий пошук прямих контактів для цієї гілки не виконано або не завершено; відсутність аспекту не встановлено.")}
HOUSE_CLASS_UK={"ANGULAR":"кутовий","SUCCEDENT":"наступний","CADENT":"падаючий"}
def branch_text(label,b):
    x=b["roles"]["subject"];y=b["roles"]["matter"];p=b["planets"][x["planet"]];q=b["planets"][y["planet"]]
    parts=[label+": суб’єкт H"+str(x["house"])+" — "+NAMES[x["planet"]]+", предмет H"+str(y["house"])+" — "+NAMES[y["planet"]]+
           "; похідний дім H"+str(b["relative_house"])+".",
           NAMES[x["planet"]]+" — "+SIGN_UK[p["sign"]]+", H"+str(p["occupied_house"])+"; "+NAMES[y["planet"]]+" — "+SIGN_UK[q["sign"]]+", H"+str(q["occupied_house"])+".",
           "Диспозитори: "+NAMES[p["dispositor"]]+" / "+NAMES[q["dispositor"]]+"."]
    for planet in b["relevant_planets"]:
        h=b["planets"][planet].get("house_class")
        if h in HOUSE_CLASS_UK:parts.append(NAMES[planet]+": "+HOUSE_CLASS_UK[h]+" дім.")
    if b["intent"]=="EVENT":
        parts.append("Окрема оцінка: "+STATUS.get(b["judgment_status"],CONTACT.get(b["contact_testimony"],"не визначено"))+".")
    else:parts.append("Це опис стану та умов, а не судження про здійснення події.")
    if x["planet"]==y["planet"]:parts.append("Спільний управитель не є двома незалежними свідченнями.")
    parts.append(reception_scope(b)["server_text"])
    parts.append(contact_scope(b)["server_text"])
    if b["intent"]=="EVENT":
        aspects=dict(TRINE="трин",SEXTILE="секстиль",SQUARE="квадрат",OPPOSITION="опозиція",CONJUNCTION="з’єднання")
        for bucket,label0 in (("support","Сприятливі"),("obstacles","Перешкоди")):
            seen=[]
            for row in b[bucket]:
                ps=row.get("bodies") or [];asp=aspects.get(row.get("aspect"))
                if len(ps)==2 and all(p in NAMES for p in ps) and asp:
                    line=NAMES[ps[0]]+" — "+NAMES[ps[1]]+", "+asp
                    if line not in seen:seen.append(line)
            if seen:parts.append(label0+": "+"; ".join(seen)+".")
    parts.append(dignity_text(b))
    return " ".join(parts)
def synth_text(c):
    s=obj(c["synthesis"].get("REGIOMONTANUS"));parts=[]
    ev=obj(s.get("event"));cmp=obj(s.get("comparison"));inf=obj(s.get("influence"))
    if ev:
        collisions=any(b.get("collisions") for b in ev.get("branches",[]))
        logic={"ALL":"усі частини","ANY":"будь-яка з частин","SEQUENCE":"послідовність","DEPENDENCY":"залежність","INDEPENDENT":"незалежні частини"}.get(ev.get("logic"),"не визначено")
        state={"SUPPORTING_TESTIMONY":"сприятливі контактні свідчення","BLOCKING_TESTIMONY":"свідчення блокування","CONFLICTING_TESTIMONY":"суперечливі свідчення","CONDITIONAL_TESTIMONY":"умовні свідчення","UNRESOLVED_TESTIMONY":"сукупне контактне свідчення не встановлено","ORDER_CONTRADICTORY_TESTIMONY":"послідовність суперечлива","DEPENDENCY_TESTIMONY_ONLY":"лише свідчення щодо залежності","INDEPENDENT_TESTIMONIES":"окремі свідчення"}.get(ev.get("status"),"не визначено")
        parts.append("Композиція подій: "+logic+". Статус контактної композиції: "+state+". Це не спільний прогноз.")
        if collisions:parts.append("Спільні управителі або контакти не є незалежними підтвердженнями.")
        order=obj(ev.get("timing")).get("status")
        if order:parts.append("Порядок астрономічних контактів: "+{"CONTACT_ORDER_CONSISTENT":"узгоджений","CONTACT_ORDER_REVERSED":"зворотний","CONTACT_ORDER_OVERLAPS_OR_TIES":"перекривається або збігається","INCOMPLETE_CONTACT_TIME":"час контактів неповний","NO_COMBINED_CONTACT_ORDER":"спільний порядок не встановлено"}.get(order,"не встановлено")+".")
    if cmp:
        sel=obj(cmp.get("selected"));preferred=sel.get("preferred_id")
        if preferred in c["labels"] and sel.get("status")=="SYMBOLIC_PREFERENCE":
            parts.append("За вибраною символічною віссю окремо виділено: "+c["labels"][preferred]+". Це не рекомендація щодо реального вибору.")
        else:parts.append("Єдиної переваги за вибраною символічною віссю не встановлено.")
    if inf:parts.append("Оцінено рольові взаємини у вказаному напрямку; реальний причинний вплив не встановлено.")
    if not parts:parts.append("Глобальне судження не встановлено; окремі ролі та умови не слід зливати в одну відповідь так або ні.")
    return " ".join(parts)
def model_view(c):
    # Only relevant primary roles; never send all fixed-point geometry or
    # traditional reference tables as if these were new modern outcome facts.
    rows={}
    for bid,b in c["systems"].get("REGIOMONTANUS",{}).items():
        rows[bid]={**subset(b,("intent","bound","roles","pair","relative_house","judgment_status","contact_testimony","direct_count","reception")),
            "planets":{p:subset(b["planets"][p],("sign","element","modality","process","occupied_house","modern_dignity","modern_unresolved","motion","dispositor")) for p in b["relevant_planets"]},
            "timing":subset(b["timing"],("status","candidate_units","selected_unit","real_event_date")),
            "antiscia":{"orb_policy":None,"admitted_contact":False}}
    return {"version":VERSION,"scope":c["scope"],"labels":c.get("labels",{}),"primary_branches":rows,
            "geometry_statuses":{s:{k:b["judgment_status"] or b["contact_testimony"] for k,b in bs.items()} for s,bs in c["systems"].items()},
            "policy":c.get("policy",{}),"graph":c.get("graph"),"synthesis":c.get("synthesis",{}).get("REGIOMONTANUS"),"real_event_date":None}
def paragraph(t,ids):return {"text":t,"fact_ids":ids,"authority":"ARCHIVE_GROUNDED_SERVER"}
def extend_packet(packet,c):
    if c is None or c["scope"]!="SINGLE_EVENT":return packet
    packet["facts"][FID]=c
    for s in ("PRIORITY","GEOMETRY","TIMING"):
        if s in packet["sections"] and FID not in packet["sections"][s]:packet["sections"][s].append(FID)
    return packet
def extend_server(packet,server):
    c=packet["facts"].get(FID)
    if not c:return server
    b=c["systems"]["REGIOMONTANUS"]["PRIMARY"]
    server.setdefault("PRIORITY",[]).append(paragraph(dignity_text(b)+" Антиси: розраховано геометричні відстані; орбіс допуску джерелом не визначений, тому нового свідчення немає.",[FID]))
    if "GEOMETRY" in packet["sections"]:server.setdefault("GEOMETRY",[]).append(paragraph(geometry_detail(c,False),[FID]))
    if "TIMING" in packet["sections"]:server.setdefault("TIMING",[]).append(paragraph(timing_text(b["timing"]),[FID]))
    return server
def extend_writer(packet,server,view):
    if FID in packet["facts"]:
        view["facts"][FID]=model_view(packet["facts"][FID])
    return view
def writer_rules(packet):
    c=packet["facts"].get(FID)
    if not c:return ""
    t=geometry_statement(c)
    out="\nMODERN_COMPLETION_V1: the server owns traditional reference tables, antiscia distances, time candidates and geometry status comparison. Do not treat these as modern outcome votes, infer actual dates or select a symbolic unit. "
    if t:out+="The GEOMETRY paragraph is a fixed archive-grounded sentence. Copy exactly this text (no additional sentence): "+json.dumps(t,ensure_ascii=False)+". "
    return out
def validate_geometry(packet,draft):
    c=packet["facts"].get(FID)
    if c and "GEOMETRY" in packet["sections"]:
        expected=geometry_statement(c);actual=next(r["text"] for r in draft["paragraphs"] if r["section"]=="GEOMETRY")
        if expected and actual!=expected:raise ValueError("GEOMETRY must reproduce exact server-owned status comparison: "+expected)
    return draft
def scoped_model_view(c):
    v=model_view(c)
    for bid,row in v["primary_branches"].items():
        b=c["systems"]["REGIOMONTANUS"][bid]
        row.pop("reception",None);row.pop("direct_count",None)
        row["reception_scope"]=reception_scope(b)
        row["contact_scope"]=contact_scope(b)
        for planet,info in row["planets"].items():
            h=b["planets"][planet].get("house_class")
            info["house_class"]={"code":h,"uk":HOUSE_CLASS_UK.get(h)}
        row["house_class_glossary"]=dict(HOUSE_CLASS_UK)
        if b["intent"]!="EVENT":row["contact_testimony"]=None
    return v
def scoped_packet(analysis,c):
    if c["scope"]=="UNRESOLVED":
        return None
    if c["scope"]=="SINGLE_EVENT" and c.get("primary_status") is not None:return None
    facts={Q:{"question":analysis.get("question"),"scope":c["scope"],"semantic_intent":c.get("semantic_intent")},
           J:{"status":"INDETERMINATE","meaning":"no global event judgment; symbolic description only","real_event_date":None},
           FID:scoped_model_view(c)}
    sections={"ANSWER":[Q,J,FID]};server={}
    answer=("Карта дає окрему символічну оцінку кожної частини питання, але не встановлює єдиного результату події." if c["scope"]=="COMPLEX" else
            "Карта дає символічний опис умов цього питання; фактичний стан і результат за нею не встановлено.")
    for i,(bid,b) in enumerate(c["systems"]["REGIOMONTANUS"].items()):
        fid=PREFIX+"SCOPED_BRANCH_"+str(i)
        facts[fid]=plain(facts[FID]["primary_branches"][bid])
        facts[fid]["label"]=c["labels"][bid]
        section="BRANCH_"+str(i);sections[section]=[Q,J,fid]
        server[section]=[paragraph(branch_text(c["labels"][bid],b),[fid])]
    if c["scope"]=="COMPLEX":
        sections["SYNTHESIS"]=[Q,J,FID];server["SYNTHESIS"]=[paragraph(synth_text(c),[FID])]
    if len(c["systems"])>1:
        sections["GEOMETRY"]=[J,FID];server["GEOMETRY"]=[paragraph(geometry_detail(c),[FID])]
    if analysis.get("timing_requested"):
        sections["TIMING"]=[J,FID]
        server["TIMING"]=[paragraph(" ".join(c["labels"][k]+": "+timing_text(b["timing"]) for k,b in c["systems"]["REGIOMONTANUS"].items()),[FID])]
    return {"version":SCOPED,"primary_status":"INDETERMINATE","scope":c["scope"],"facts":facts,"sections":sections,"server":server,"answer":answer}
SCOPED_VALIDATION="SCOPED_EVIDENCE_SCOPE_V4"
SCOPED_TEXT_MAX=4000

def validate_scoped(p,raw):
    return unified.validate(p,raw)
def scoped_prompt(p,correction=None):
    return unified.writer_prompt(p,correction)
def scoped_interpret(completed,payload,provider,previous,*,coverage,compact_payload):
    from .modern_voc_gate import archived_gate,blocked_result
    from .modern_structured_review_v1 import normalize,prompt as review_prompt
    from .comparison_context_v71 import catalogue,sections_for
    a=completed.analysis.model_dump(mode="json");gate=archived_gate(a)
    if gate["blocked"]:return blocked_result(gate)
    p=scoped_packet(a,coverage)
    if p is None:
        text="Не встановлено перевірених ролей або достатнього модернового контексту; автоматичне судження не сформовано."
        if coverage.get("diagnostic_kind")=="PROGRAM_ERROR":
            text="Не вдалося завершити перевірку карти. Відповідь на питання поки недоступна."
        return {"version":"HORAR_EXPERT_PROSE_V24","mode":"SERVER_GROUNDED_CLIENT_SUMMARY","prose_contract":SCOPED,
                "scope_contract":VERSION,"primary_status":"INDETERMINATE","client_answer":text,"sections":[{"id":"synthesis","title":"Відповідь клієнту","paragraphs":[paragraph(text,[])]}],"cited_fact_ids":[],
                "diagnostic":coverage.get("reason") or "UNRESOLVED_MODERN_SCOPE",
                "diagnostic_code":coverage.get("diagnostic_code","MODERN_SCOPE_UNRESOLVED"),
                "diagnostic_kind":coverage.get("diagnostic_kind","SEMANTIC_SCOPE_UNRESOLVED")}
    history=[];attempt_history=[];draft=None;review=None;error="PROVIDER_UNAVAILABLE" if provider is None else None
    if provider is not None:
        try:
            model=compact_payload(payload,p)
            draft,review=unified.generate(p,provider,model,attempt_history,history,validator=validate_scoped)
        except Exception as exc:
            error=type(exc).__name__+": "+str(exc)[:1200]
            logging.getLogger(__name__).warning("SCOPED_EXPERT_REJECTED %s",error)
    rows=catalogue(payload);audit=sections_for(rows,[r["id"] for r in rows if r["required"]])
    for s in audit:s["authority"]="ARCHIVE_GROUNDED_SERVER"
    paragraphs=[]
    if draft:
        for r in draft["paragraphs"]:
            paragraphs.extend(p["server"].get(r["section"],[]))
            paragraphs.append({"text":r["text"],"fact_ids":r["fact_ids"],"authority":"ARCHIVE_GROUNDED_SERVER" if r["section"] in ("ANSWER","GEOMETRY") else "AI_REVIEWED_SYMBOLIC_INTERPRETATION"})
    else:
        paragraphs=[paragraph(p["answer"],p["sections"]["ANSWER"])]
        for s in p["sections"]:paragraphs.extend(p["server"].get(s,[]))
    paragraphs.append(paragraph(SCOPE_NOTE,[J]))
    answer="\n\n".join(r["text"] for r in paragraphs)
    out={"version":"HORAR_EXPERT_PROSE_V24","mode":"AI_VALIDATED_PROSE" if draft else "SERVER_GROUNDED_CLIENT_SUMMARY",
         "prose_contract":SCOPED,"scope_contract":VERSION,"scope_kind":coverage["scope"],"primary_status":p["primary_status"],
         "client_answer":answer,"factual_authority":"ARCHIVE_GROUNDED_SERVER",
         "narrative_authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION" if draft else "ARCHIVE_GROUNDED_SERVER",
         "expert_evidence":p,"completion_evidence":coverage,"expert_model_evidence":scoped_model_view(coverage),
         "expert_draft":draft,"expert_review":review,"expert_review_history":history,"scoped_validation_contract":SCOPED_VALIDATION,"unified_expert_contract":unified.VERSION,"scoped_attempt_history":attempt_history,"server_fact_paragraphs":p["server"],
         "sections":[{"id":"synthesis","title":"Відповідь клієнту","authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION" if draft else "ARCHIVE_GROUNDED_SERVER","paragraphs":paragraphs}],
         "technical_sections":audit,"cited_fact_ids":list(dict.fromkeys(i for s in [{"paragraphs":paragraphs}]+audit for r in s["paragraphs"] for i in r.get("fact_ids",[])))}
    if error:out["diagnostic"]=error
    return out


# MODERN_MANUAL_HOUSE_CONTEXT_V1
_previous_manual_coverage_build=build
_previous_manual_scoped_model_view=scoped_model_view
_previous_manual_scoped_packet=scoped_packet
def build(analysis):
    c=_previous_manual_coverage_build(analysis)
    m=obj(obj(obj(analysis.get("doctrine_comparison")).get("contextual_judgment_v78")).get("modern_primary"))
    manual=m.get("manual_role_context")
    if manual is None:return c
    manual_contract=(analysis.get("semantic_metadata") or {}).get("semantic_contract_v75") or {}
    expected_scope=("DESCRIPTIVE" if manual_contract.get("source")=="OPERATOR_SELECTED_HOUSE_HYPOTHESIS"
                    and manual_contract.get("intent")!="EVENT" else "SINGLE_EVENT")
    if not c or c.get("scope")!=expected_scope:raise ValueError("Invalid manual symbolic context")
    adopted=m.get("judgment")
    if adopted is not None:
        primary=(m.get("systems") or {}).get("REGIOMONTANUS",{}).get("PRIMARY",{})
        if not (isinstance(adopted,dict) and adopted==primary.get("judgment")
                and adopted.get("manual_context") is True
                and adopted.get("semantic_intent_verified") is False
                and adopted.get("event_prediction_certified") is False
                and adopted.get("terminal_authority") is False
                and adopted.get("real_event_date") is None
                and adopted.get("status")==c.get("primary_status")):
            raise ValueError("Invalid manual adopted symbolic authority")
    if manual.get("version")!="MODERN_MANUAL_HOUSE_CONTEXT_V1" or manual.get("source")!="OPERATOR_SELECTED_HOUSES" or manual.get("event_judgment_authorized") is not False:raise ValueError("Invalid manual context authority")
    for rows in c["systems"].values():
        b=rows["PRIMARY"]
        if (b["roles"]["subject"]["house"],b["roles"]["matter"]["house"])!=(manual["subject_house"],manual["matter_house"]):raise ValueError("Manual role identity mismatch")
    c["manual_role_context"]=plain(manual)
    c["semantic_intent"]="OPERATOR_SELECTED_PAIR_CONTACT_CONTEXT"
    c["labels"]={"PRIMARY":"Предмет за вручну обраним домом"}
    return c

def scoped_model_view(c):
    v=_previous_manual_scoped_model_view(c)
    if c.get("manual_role_context"):
        v["manual_role_context"]=plain(c["manual_role_context"])
        for b in v["primary_branches"].values():
            b["manual_role_context"]=plain(c["manual_role_context"])
    return v

def scoped_packet(analysis,c):
    p=_previous_manual_scoped_packet(analysis,c)
    if not p or not c.get("manual_role_context"):return p
    # Actual contact candidates and local testimony are available. They are
    # provisional because the semantic relation has not been auto-verified.
    b=c["systems"]["REGIOMONTANUS"]["PRIMARY"]
    labels={"YES":"Є сприятливі контактні свідчення","SUPPORTING":"Є сприятливі контактні свідчення",
            "CONDITIONAL":"Є сприятливі свідчення, які залежать від умов",
            "OBSTRUCTIVE":"Є свідчення перешкод","NO":"Є несприятливі контактні свідчення",
            "MIXED":"Контактні свідчення неоднозначні","CONFLICTING":"Контактні свідчення суперечливі"}
    direction=labels.get(b.get("judgment_status"),labels.get(b.get("contact_testimony"),"Однозначний напрямок контактних свідчень не встановлено"))
    p["answer"]=direction+" за вручну обраними домами; це символічна оцінка, а не підтвердження події."
    p["facts"][Q]["semantic_intent"]="OPERATOR_SELECTED_PAIR_CONTACT_CONTEXT"
    p["facts"][J]["meaning"]="no adopted event judgment; local contact testimony only for operator-selected pair"
    p["facts"][FID]["manual_role_context"]=plain(c["manual_role_context"])
    return p


# MODERN_RELATIONSHIP_CLIENT_V1
from . import modern_relationship_client_v1 as relationship_client
_previous_relationship_scoped_packet=scoped_packet
def scoped_packet(analysis,c):
    return relationship_client.add_client_section(_previous_relationship_scoped_packet(analysis,c),analysis)

# HORAR_RUNTIME_EXPERT_SEMANTICS_V1
_build_before_semantic_manual_v5 = build
_scoped_packet_before_semantic_manual_v5 = scoped_packet
_scoped_prompt_before_semantic_manual_v5 = scoped_prompt

def build(analysis):
    c=_build_before_semantic_manual_v5(analysis)
    if c is None:return c
    m=obj(obj(obj(analysis.get("doctrine_comparison")).get("contextual_judgment_v78")).get("modern_primary"))
    ctx=m.get("manual_semantic_context")
    if ctx:
        if ctx.get("semantic_intent_verified") is not False or ctx.get("event_prediction_certified") is not False:
            raise ValueError("Invalid manual semantic authority")
        c["manual_semantic_context"]=plain(ctx)
        if ctx.get("restricted_matter_codes"):
            if c["scope"]!="DESCRIPTIVE" or c.get("primary_status") is not None:
                raise ValueError("Restricted question requires descriptive packet")
            c["semantic_intent"]="RESTRICTED_SYMBOLIC_DESCRIPTION"
    return c

def scoped_packet(analysis,c):
    p=_scoped_packet_before_semantic_manual_v5(analysis,c)
    if p and c.get("manual_semantic_context"):
        p["facts"][Q]["manual_semantic_context"]=plain(c["manual_semantic_context"])
        p["facts"][FID]["manual_semantic_context"]=plain(c["manual_semantic_context"])
        if c["manual_semantic_context"].get("restricted_matter_codes"):
            p["answer"]="Карта дає лише символічний опис ролей та умов питання. Вона не визначає медичний стан, настання події чи її дату."
            p["facts"][J]["meaning"]="restricted symbolic description only; no medical outcome or date"
    return p

def scoped_prompt(p,correction=None):
    text=_scoped_prompt_before_semantic_manual_v5(p,correction)
    ctx=(p.get("facts",{}).get(Q) or {}).get("manual_semantic_context") or {}
    if ctx.get("restricted_matter_codes"):
        text+="\nRestricted manual question: explain only chart role/condition symbolism; never predict pregnancy, diagnosis, death, treatment outcome or date; do not bind an unconfirmed partner."
    return text

# HORAR_AI_AFFETICS_17_V1
from . import ai_affetics_17_v1 as _aff17
_aff17_scoped_packet_previous = scoped_packet
_aff17_scoped_prompt_previous = scoped_prompt
_aff17_validate_scoped_previous = validate_scoped

def scoped_packet(analysis,c):
    return _aff17.add(_aff17_scoped_packet_previous(analysis,c),analysis)

def scoped_prompt(p,correction=None):
    text=_aff17_scoped_prompt_previous(p,correction)
    return text+(_aff17.RULES if _aff17.FID in p["facts"] else "")

def validate_scoped(p,raw):
    return _aff17.validate_point_section(p,_aff17_validate_scoped_previous(p,raw))

# HORAR_NAMED_PARTNER_GEOMETRY_V1
_previous_named_partner_packet=scoped_packet
def scoped_packet(analysis,c):
    p=_previous_named_partner_packet(analysis,c)
    m=((analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    ctx=m.get("named_partner_context")
    if p is None or ctx is None:return p
    from . import named_partner_geometry_v1 as partner
    if (p["scope"]!="DESCRIPTIVE" or p["primary_status"]!="INDETERMINATE" or
        ctx["terminal_authority"] is not False or ctx["judgment"] is not None or ctx["real_event_date"] is not None):
        raise ValueError("Invalid named partner scope")
    p["facts"][partner.FID]=plain(ctx)
    p["facts"][J]["meaning"]="medical outcome not evaluated; no event or date determination"
    p["sections"][partner.SECTION]=[Q,J,partner.FID]
    p["sections"]["CLIENT_EXPLANATION"]=list(dict.fromkeys([*p["sections"]["CLIENT_EXPLANATION"],partner.FID]))
    p["answer"]=partner.ANSWER
    return p

# HORAR_NAMED_PARTNER_CONTEXTUAL_CLIENT_V2
_partner_contextual_packet_v2=scoped_packet
def scoped_packet(analysis,c):
    p=_partner_contextual_packet_v2(analysis,c)
    if p is None:return p
    from . import named_partner_geometry_v1 as partner, ai_affetics_17_v1 as aff
    if partner.FID not in p["facts"]:return p
    if p.get("scope")!="DESCRIPTIVE" or p.get("primary_status")!="INDETERMINATE":
        raise ValueError("Named partner client scope changed")
    ids=list(p["sections"]["CLIENT_EXPLANATION"])
    for k in (Q,J,FID,partner.FID,aff.FID):
        if k not in p["facts"]:
            raise ValueError("Missing named partner client evidence "+k)
        if k not in ids:ids.append(k)
    p["sections"]["CLIENT_EXPLANATION"]=ids
    return p

# HORAR_SCOPED_GEOMETRY_STATUS_V1
_previous_geometry_statement_status_v1=geometry_statement
def geometry_statement(c):
    """Report each archived branch's effective status, never compare it
    with the packet-wide status. This also handles the flattened view used
    by unified.fixed_rows. Unknown values remain unknown."""
    rows=c.get("systems") or {}
    if len(rows)<2:return None
    if "REGIOMONTANUS" not in rows or set(rows)-set(SYSTEMS):
        raise ValueError("Invalid geometry comparison systems")
    ids=sorted(rows["REGIOMONTANUS"])
    if not ids or any(set(bs)!=set(ids) for bs in rows.values()):
        raise ValueError("Geometry comparison branch identity mismatch")
    values={s:[rows[s][k].get("judgment_status") or rows[s][k].get("contact_testimony") for k in ids]
            for s in SYSTEMS if s in rows}
    labels={None:"оцінку не сформовано","UNRESOLVED":"напрямок контактних свідчень не встановлено",
        "INDETERMINATE":"символічний напрямок не визначено","CONTEXT_REQUIRED":"контакти потребують додаткового контексту",
        "CONDITIONAL":"умовна оцінка свідчень","CONFLICTING":"суперечливі свідчення",
        "SUPPORTING":"сприятливі символічні свідчення","OBSTRUCTIVE":"символічні свідчення перешкод",
        "YES":"сприятливий символічний напрямок","NO":"несприятливий символічний напрямок",
        "IMPLEMENTATION_LIMIT":"межа реалізованої оцінки","DESCRIPTIVE":"описова оцінка",
        "MIXED":"змішані свідчення","NOT_EVALUATED":"оцінку не виконано"}
    def label(v):return labels.get(v,"зіставну оцінку не встановлено")
    names=[SYSTEM_NAMES[s] for s in values]
    all_values=[v for vs in values.values() for v in vs]
    if all(v=="UNRESOLVED" for v in all_values):
        text="У системах "+", ".join(names)+" напрямок контактних свідчень не встановлено."
    elif all(v is None for v in all_values):
        text="У системах "+", ".join(names)+" зіставної оцінки не сформовано."
    else:
        parts=[]
        for system,vs in values.items():
            summary="; ".join(label(v) for v in vs) if len(vs)==1 else "; ".join("гілка "+str(i+1)+" — "+label(v) for i,v in enumerate(vs))
            parts.append(SYSTEM_NAMES[system]+": "+summary)
        text=". ".join(parts)+"."
    return text+" Це окремі оцінки гілок, а не зіставлення із загальним статусом відповіді чи незалежні підтвердження результату."

# HORAR_MODERN_COMPLEX_ROLE_NETWORK_V1
_previous_network_packet_v1=scoped_packet
def scoped_packet(analysis,c):
    p=_previous_network_packet_v1(analysis,c)
    if p is None or p.get("scope")!="COMPLEX":return p
    m=((analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    networks=m.get("complex_role_network")
    if networks is None:return p  # historical archive, never recompute it
    from horary_engine.modern_complex_role_network import provider_view,VERSION
    if set(networks)!=set(m["systems"]):raise ValueError("Incomplete native complex role network")
    fid=PREFIX+"COMPLEX_ROLE_NETWORK"
    p["facts"][fid]=plain({"version":VERSION,"systems":{s:provider_view(n) for s,n in networks.items()}})
    for k in ("SYNTHESIS","CLIENT_EXPLANATION"):
        if k not in p["sections"]:raise ValueError("Complex network section missing "+k)
        if fid not in p["sections"][k]:p["sections"][k].append(fid)
    return p

# HORAR_COMPLEX_NETWORK_EXPERT_V2
_network_v2_previous_packet=scoped_packet
def network_catalog_v2(fact):
    """Deduplicate identical numerical evidence across house systems.
    Role usage is system-dependent; physical astronomy is not a new vote.
    Preserve any actual variant instead of silently merging it."""
    from copy import deepcopy
    systems={};catalog={}
    for s,network in fact["systems"].items():
        context={k:deepcopy(v) for k,v in network.items() if k!="physical_pairs"}
        context["physical_pair_keys"]=list(network["physical_pairs"])
        systems[s]=context
        for key,pair in network["physical_pairs"].items():
            entry=catalog.setdefault(key,{"planets":pair["planets"],"variants":[],"role_usage_by_system":{}})
            if entry["planets"]!=pair["planets"]:raise ValueError("Physical pair identity mismatch")
            matches=[x for x in entry["variants"] if x["evidence"]==pair]
            if matches:matches[0]["systems"].append(s)
            else:entry["variants"].append({"systems":[s],"evidence":deepcopy(pair)})
            entry["role_usage_by_system"][s]=[{"roles":e["roles"],"branch_ids":e["branch_ids"],"status":e["status"]}
                for e in network["edges"] if e["physical_pair"]==key]
    return {"version":fact["version"],"presentation_contract":"COMPLEX_NETWORK_EXPERT_CATALOG_V2",
        "primary_system":"REGIOMONTANUS","systems":systems,"physical_pair_catalog":catalog,
        "pair_authority":"BOUNDED_ASTRONOMICAL_CONTEXT_NOT_ADMITTED_PERFECTION",
        "system_membership_meaning":"PAIR_USED_BY_ROLE_NETWORK_IN_SYSTEM_NOT_PHYSICAL_CONTACT_EXISTENCE",
        "global_judgment":None}
def scoped_packet(analysis,c):
    p=_network_v2_previous_packet(analysis,c)
    if p is None:return p
    fid=PREFIX+"COMPLEX_ROLE_NETWORK"
    if fid in p["facts"]:
        p["facts"][fid]=plain(network_catalog_v2(p["facts"][fid]))
    return p

# HORAR_COMPLEX_SYMBOLIC_JUDGMENT_V1
_previous_combined_packet_v1=scoped_packet
def scoped_packet(analysis,c):
    p=_previous_combined_packet_v1(analysis,c)
    if p is None or p.get("scope")!="COMPLEX":return p
    m=((analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    combined=m.get("complex_symbolic_judgments")
    if combined is None:return p  # historical snapshots remain immutable
    from horary_engine.modern_complex_symbolic_judgment import VERSION,assess
    if set(combined)!=set(m["complex_role_network"]):raise ValueError("Incomplete integrated symbolic judgments")
    for s,j in combined.items():
        if j!=assess(m["complex_role_network"][s],m["synthesis"][s]):raise ValueError("Archived integrated symbolic judgment mismatch")
    fid=PREFIX+"COMPLEX_SYMBOLIC_JUDGMENT"
    p["facts"][fid]=plain({"version":VERSION,"systems":combined,
        "scope":"PROJECT_SYMBOLIC_COMBINATION_NOT_TERMINAL","primary_system":"REGIOMONTANUS"})
    for k in ("SYNTHESIS","CLIENT_EXPLANATION"):
        if k not in p["sections"]:raise ValueError("Missing integrated symbolic judgment section")
        if fid not in p["sections"][k]:p["sections"][k].append(fid)
    return p

# HORAR_EXPERT_MATERIAL_COVERAGE_V1
_previous_material_packet_v1=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_material_coverage_v1 as coverage
    return coverage.add(_previous_material_packet_v1(analysis,c))

# HORAR_EXPERT_FIRST_DRAFT_V4
_previous_local_review_packet_v4=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_material_coverage_v1 as coverage
    return coverage.add_client_pair_citations(_previous_local_review_packet_v4(analysis,c))

# HORAR_CONSULTATION_NARRATIVE_V1
_previous_consultation_packet_v1=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_consultation_narrative_v1 as narrative
    return narrative.prepare(_previous_consultation_packet_v1(analysis,c),analysis)

# HORAR_TABLE_GRAPH_CONSULTATION_V7
_v7_packet=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_table_graph_consultation_v7 as v7
    return v7.enrich(_v7_packet(analysis,c),analysis)

# HORAR_PARTICIPANT_COVERAGE_V9
_v9_previous_scoped_packet=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_participant_coverage_v9 as v9
    return v9.build(_v9_previous_scoped_packet(analysis,c),analysis)

# HORAR_FINAL_CLIENT_SUMMARY_V10
_v10_previous_scoped_packet=scoped_packet
def scoped_packet(analysis,c):
    from . import modern_final_client_summary_v10 as v10
    return v10.extend_packet(_v10_previous_scoped_packet(analysis,c))

# HORAR_MODERN_ADVISABILITY_V1
_advisability_previous_packet_v1=scoped_packet
_advisability_previous_validate_v1=validate_scoped
def scoped_packet(analysis,c):
    from . import modern_advisability_bridge_v1 as advisory
    return advisory.enrich_packet(_advisability_previous_packet_v1(analysis,c),analysis)
def validate_scoped(p,raw):
    from . import modern_advisability_bridge_v1 as advisory
    return advisory.validate(p,_advisability_previous_validate_v1(p,raw))

# HORAR_UNIVERSAL_ROLE_GRAPH_V1
_universal_previous_scoped_packet=scoped_packet
_universal_previous_scoped_validate=validate_scoped
def scoped_packet(analysis,c):
    from . import modern_universal_role_graph_bridge_v1 as graph
    with graph.calculation_scope():
        return graph.enrich(_universal_previous_scoped_packet(analysis,c),analysis)
def validate_scoped(p,raw):
    from . import modern_universal_role_graph_bridge_v1 as graph
    return graph.validate(p,_universal_previous_scoped_validate(p,raw))

# HORAR_MANUAL_INTENT_ROLE_BINDING_V1
_manual_intent_previous_coverage_build=build
_manual_intent_previous_scoped_packet=scoped_packet
def build(analysis):
    c=_manual_intent_previous_coverage_build(analysis)
    from horary_engine import manual_intent_role_binding_v1 as manual
    contract=manual.archived(analysis)
    if contract is None or c is None:return c
    c["semantic_intent"]=contract["intent"]
    c["labels"]={"PRIMARY":contract["matter_description"]}
    return c

def scoped_packet(analysis,c):
    p=_manual_intent_previous_scoped_packet(analysis,c)
    from horary_engine import manual_intent_role_binding_v1 as manual
    contract=manual.archived(analysis)
    if p is None or contract is None:return p
    q=p["facts"][Q]
    q["semantic_intent"]=contract["intent"]
    q["requested_intent"]=contract["requested_intent"]
    q["manual_intent_role_binding"]=contract
    if contract["intent"] not in ("ADVISABILITY","EVENT"):
        p["answer"]="Карта дає символічний опис умов за вручну обраними домами; фактичний стан або результат не встановлено."
        p["facts"][J]["meaning"]="operator-selected roles; descriptive context, no adopted event judgment"
    return p


# HORAR_HISTORICAL_SCHOOL_REFERENCE_V1
_before_school_reference_build_v1=build
_before_school_reference_packet_v1=scoped_packet
def build(analysis):
    from .historical_school_reference_v1 import contextual_completion
    return contextual_completion(analysis,_before_school_reference_build_v1(analysis))
def scoped_packet(analysis,c):
    from .historical_school_reference_v1 import contextual_completion,packet
    c=contextual_completion(analysis,c)
    return packet(analysis,c,_before_school_reference_packet_v1(analysis,c))


# HORAR_MEDICAL_CLIENT_BOUNDARY_V1
_before_medical_boundary_packet_v1=scoped_packet
def scoped_packet(analysis,c):
    from .medical_client_boundary_v1 import packet
    return packet(analysis,_before_medical_boundary_packet_v1(analysis,c))


# HORAR_MANUAL_SYMBOLIC_EXPERT_HANDOFF_V1
_before_manual_symbolic_coverage=build
_before_manual_symbolic_packet=scoped_packet

def _manual_symbolic_rows(analysis):
    c=(analysis.get("semantic_metadata") or {}).get("semantic_contract_v75") or {}
    if c.get("status")!="MANUAL_EVENT_CONTACT_ONLY":return {}
    from horary_engine.doctrine_profiles import project_primary_result
    from .manual_symbolic_handoff_v1 import projection_rows
    return projection_rows(analysis,project_primary_result(analysis))

def build(analysis):
    c=_before_manual_symbolic_coverage(analysis)
    from .manual_symbolic_handoff_v1 import apply_coverage
    return apply_coverage(c,_manual_symbolic_rows(analysis))

def scoped_packet(analysis,c):
    p=_before_manual_symbolic_packet(analysis,c)
    from .manual_symbolic_handoff_v1 import apply_packet
    return apply_packet(p,_manual_symbolic_rows(analysis))
