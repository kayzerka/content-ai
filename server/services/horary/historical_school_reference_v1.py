"""Independent historical reference profiles for confirmed treatment-role charts.
No medical diagnosis, prognosis, efficacy, safety ranking or event judgment.
Only archive-grounded house/ruler/position facts and scope distinctions.
"""
import copy
from itertools import combinations
from math import isclose,isfinite
from .historical_medical_role_form_v3 import GEOMETRY,KEY,ROLES,REQUIRED,turned
VERSION="HORAR_HISTORICAL_SCHOOL_REFERENCE_V2"
REPORT="historical_school_reference_v2"
FID="PARAM:MODERN_EXPERT:HISTORICAL_SCHOOL_REFERENCE_V2"
PRIMARY="REGIOMONTANUS"
SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
NAMES={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн","Uranus":"Уран","Neptune":"Нептун","Pluto":"Плутон"}
SIGNS_UK=dict(zip(SIGNS,("Овен","Телець","Близнюки","Рак","Лев","Діва","Терези","Скорпіон","Стрілець","Козоріг","Водолій","Риби")))
ANSWER="Хорарна карта описує історичні символічні ролі, але не визначає ефективність або безпечність лікування. Це оцінюється за клінічними даними з лікарем."
SOURCES={
    "MODERN_10":{"label":"MODERN_10 — основний розрахунковий профіль","authority":"OPERATOR_CONFIRMED_HISTORICAL_ROLE_MAP","reference":"Підтверджена оператором історична схема; не сертифікована медична доктрина Лавуа."},
    "LILLY":{"label":"Вільям Ліллі — історична довідка","authority":"HISTORICAL_HOUSE_TAXONOMY_ONLY","reference":"William Lilly, Christian Astrology (1647), Book II, розділ Judgment of Sicknesse by Astrology; с. 282: Physician, Medicine, end of sickness."},
    "FRAWLEY":{"label":"Джон Фроулі — історична довідка","authority":"PARTIAL_HISTORICAL_HOUSE_TAXONOMY_ONLY","reference":"John Frawley, The Horary Textbook, Medical Questions; Doctors, Medicine and Surgery, с. 179–180, 188–189. H6 не є автоматичним сигніфікатором хвороби."},
}
def need(ok,message):
    if not ok:raise ValueError(message)
CLASSICAL=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")
MODERN=CLASSICAL+("Uranus","Neptune","Pluto")
FAMILIES=("domicile","exaltation","triplicity","term","face","detriment","fall")
def pick(row,keys):
    return {k:copy.deepcopy(row[k]) for k in keys if k in row}
def number(value):
    return type(value) in (int,float) and isfinite(value)
def sep(x,y):
    return abs((x-y+180)%360-180)
def angle_table(geo,epoch):
    """Chart-wide instantaneous geometry, not role-pair testimony or perfection."""
    positions=geo["planet_facts"];result=[]
    for p in MODERN:
        f=positions[p]
        need(f.get("planet")==p and f.get("jd_ut")==epoch and number(f.get("longitude"))
             and 0<=f["longitude"]<360,"SCHOOL_REFERENCE_ANGLE_EPOCH")
    native=geo.get("aspect_geometry") or []
    index={}
    for row in native:
        pair=frozenset((row["planet_a"],row["planet_b"]))
        need(len(pair)==2 and pair<=set(MODERN) and pair not in index,"SCHOOL_REFERENCE_ANGLE_IDENTITY")
        index[pair]=row
    need(not native or len(index)==45,"SCHOOL_REFERENCE_ANGLE_COVERAGE")
    for x,y in combinations(MODERN,2):
        a,b=positions[x]["longitude"],positions[y]["longitude"]
        distance=sep(a,b)
        # Native geometry is a reference. If not archived (secondary system),
        # use pure angular distance; no aspect admission or temporal search.
        row=index.get(frozenset((x,y)))
        if row:
            g=row["geometry"]
            need(isclose(distance,g["separation_deg"],abs_tol=1e-8),"SCHOOL_REFERENCE_ANGLE_MISMATCH")
            nearest=g["aspect_name"];error=g["absolute_delta_deg"]
            need(number(error),"SCHOOL_REFERENCE_ANGLE_VALUE")
            source="ARCHIVED_V31_NEAREST_GEOMETRY"
        else:
            nearest,error=None,None;source="LONGITUDE_SEPARATION_ONLY"
        result.append({"bodies":[x,y],"separation_deg":distance,"nearest_geometry":nearest,
                       "distance_from_nearest_deg":error,"source":source,
                       "aspect_admitted":None,"application":None,"perfection":None})
    return result

def chart_reference(geo,branch,epoch,modern,traditional,angles):
    """Independent planet tables for general historical chart study.
    Do not calculate a medical role score, directional clinical testimony,
    treatment comparison, effectiveness, prognosis, or timing.
    """
    from .modern_completion_v1 import reference_dignity
    from horary_engine.reception import evaluate_mutual_reception
    positions=geo["planet_facts"];conditions=branch["conditions"]
    need(set(positions)==set(conditions)==set(MODERN),"SCHOOL_REFERENCE_CHART_PLANETS")
    sect=(branch.get("point_context") or {}).get("sect")
    native=geo.get("native_affetics_v6") or {}
    if native:
        need(native.get("epoch_jd")==epoch and native.get("model")=="MODERN_10","SCHOOL_REFERENCE_AFFETICS_EPOCH")
        if sect is None:sect=native.get("sect")
        if sect in ("DAY","NIGHT") and native.get("sect") in ("DAY","NIGHT"):
            need(sect==native["sect"],"SCHOOL_REFERENCE_SECT_MISMATCH")
    if sect not in ("DAY","NIGHT"):sect=None
    modern_rows={};classical_rows={}
    for p in MODERN:
        f=positions[p];c=conditions[p];lon=f["longitude"];sign=SIGNS[int(lon//30)]
        need(f.get("planet")==p and f.get("jd_ut")==epoch and f["sign"]==sign==c["sign"]
             and c["dispositor"]==modern.ruler_of(sign),"SCHOOL_REFERENCE_CHART_IDENTITY")
        common={"planet":p,"sign":sign,"longitude":lon,"speed_longitude":f["speed_longitude"],
                "occupied_house":c["occupied_house"],"longitude_only_house":f["house_longitude_only"],
                "house_class":c.get("house_class"),"motion":c.get("motion")}
        dignity=c.get("dignity_context") or {}
        aff=(native.get("rows") or {}).get(p)
        if aff is not None:
            need(aff.get("planet")==p and aff.get("sign")==sign and isclose(aff["longitude"],lon,abs_tol=1e-8)
                 and aff.get("terminal_authority") is False,"SCHOOL_REFERENCE_AFFETICS_ROW")
        modern_rows[p]={**common,"dispositor":modern.ruler_of(sign),
                        "dignity_reference":pick(dignity,(*FAMILIES,"unresolved","sources","reference_status","source_disagreement")),
                        "native_affetics_reference":pick(aff,("rulers","own","ruler_sources","version")) if aff is not None else None,
                        "affetics_scope":"ARCHIVED_NATIVE_REFERENCE_ONLY" if aff is not None else "NATIVE_AFFETICS_TABLE_NOT_ARCHIVED"}
        if p in CLASSICAL:
            opposite=SIGNS[(SIGNS.index(sign)+6)%12]
            classical_rows[p]={**common,"dispositor":traditional.ruler_of(sign),
                              "domicile":traditional.ruler_of(sign)==p,"detriment":traditional.ruler_of(opposite)==p,
                              "minor_dignity_reference":reference_dignity(p,sign,lon%30,sect),
                              "major_exaltation_fall":"NOT_RECOMPUTED_IN_THIS_REFERENCE"}
    # Shared 7-planet table, not a claim that Lilly and Frawley use identical
    # admissibility, orb, reception or interpretation doctrine.
    common_reception=[]
    if sect is not None:
        for x,y in combinations(CLASSICAL,2):
            a,b=classical_rows[x],classical_rows[y]
            raw=evaluate_mutual_reception(x,a["sign"],y,b["sign"],planet_a_degree=a["longitude"]%30,
                  planet_b_degree=b["longitude"]%30,sect=sect).to_dict()
            common_reception.append({"bodies":[x,y],"native_reference":raw})
    else:
        common_reception=None
    # Domicile relationships describe the configured ruler table only.
    modern_reception=[{"receiver":x,"received":y,"by_domicile":modern_rows[y]["dispositor"]==x}
                       for x in MODERN for y in MODERN if x!=y]
    classical_angles=[row["bodies"] for row in angles if set(row["bodies"])<=set(CLASSICAL)]
    return {"scope":"GENERAL_CHART_REFERENCE_ONLY","epoch_jd":epoch,"sect":sect,
            "MODERN_10":{"planets":modern_rows,"reception_scope":"CONFIGURED_DOMICILE_REFERENCE_ONLY",
                         "domicile_reference":modern_reception,"angle_pair_count":45},
            "TRADITIONAL_7_COMMON_REFERENCE":{"planets":classical_rows,
                 "reception_scope":"COMMON_NATIVE_TRADITIONAL_REFERENCE_NOT_AUTHOR_VERDICT",
                 "reception_reference":common_reception,"angle_pairs":classical_angles,"angle_pair_count":21},
            "medical_outcome_authorized":False,"terminal_authority":False}

def project(a):
    dc=a.get("doctrine_comparison") or {}
    m=(dc.get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    g=m.get(GEOMETRY)
    if g is None:return None
    need(m.get("primary_model")=="MODERN_10" and m.get("status")=="MODERN_MEDICAL_SYMBOLIC_GEOMETRY"
         and m.get("terminal_authority") is False and m.get("event_prediction_certified") is False
         and m.get("judgment") is None and m.get("combined_judgment") is None and a.get("final_judgment") is None,
         "SCHOOL_REFERENCE_RESTRICTED_SCOPE")
    need(g.get("scope")=="HISTORICAL_DESCRIPTIVE_ONLY" and g.get("medical_outcome_authorized") is False
         and g.get("terminal_authority") is False,"SCHOOL_REFERENCE_GEOMETRY_AUTHORITY")
    base=g["root_house"];roles=g["roles"]
    need(type(base) is int and 1<=base<=12,"SCHOOL_REFERENCE_ROOT")
    ids=[r["id"] for r in roles]
    need(len(ids)==len(set(ids)) and REQUIRED<=set(ids)<=set(ROLES),"SCHOOL_REFERENCE_ROLE_IDS")
    for row in roles:
        rel,label=ROLES[row["id"]]
        need(row["relative_house"]==rel and row["radical_house"]==turned(base,rel) and row["label"]==label,
             "SCHOOL_REFERENCE_ROLE_IDENTITY")
    from horary_engine.doctrine_profiles import MODERN_10,TRADITIONAL_7,get_doctrine_profile
    modern=get_doctrine_profile(MODERN_10)
    traditional=get_doctrine_profile(TRADITIONAL_7)
    from .modern_primary_bridge import chart_views
    views=chart_views(a)
    systems=dc["profile_evidence_v31"]["systems"]
    need(set(systems)==set(g["systems"])==set(m["systems"])==set(views),"SCHOOL_REFERENCE_SYSTEM_COVERAGE")
    epoch=a["chart"]["jd_ut"]
    report={"version":VERSION,"scope":"HISTORICAL_CHART_REFERENCE_ONLY","primary_model":"MODERN_10",
            "root_house":base,"epoch_jd":epoch,"medical_outcome_authorized":False,"terminal_authority":False,
            "judgment":None,"combined_judgment":None,"real_event_date":None,"systems":{},"chart_reference":{},
            "shared_angle_geometry":angle_table(systems[PRIMARY],epoch)}
    for sys,geo in systems.items():
        rulers=geo["candidate_house_rulers"];cusps=geo["cusps"];facts=geo["planet_facts"]
        traditional_rulers=[traditional.ruler_of(SIGNS[int(c%360//30)]) for c in cusps]
        need(len(rulers)==len(cusps)==len(traditional_rulers)==12 and len(facts)==10
             and rulers==[modern.ruler_of(SIGNS[int(c%360//30)]) for c in cusps],
             "SCHOOL_REFERENCE_NATIVE_COVERAGE")
        saved={r["id"]:r for r in g["systems"][sys]}
        conditions=m["systems"][sys]["PRIMARY"]["conditions"]
        need(set(saved)==set(ids) and set(conditions)==set(facts),"SCHOOL_REFERENCE_NATIVE_IDS")
        for r in roles:
            p=rulers[r["radical_house"]-1];old=saved[r["id"]]
            need(old["planet"]==p and old["radical_house"]==r["radical_house"]
                 and old["occupied_house"]==conditions[p]["occupied_house"] and old["motion"]==conditions[p]["motion"],
                 "SCHOOL_REFERENCE_ARCHIVED_ROLE_MISMATCH")
        per={}
        for school,source in SOURCES.items():
            prof_rulers=rulers if school=="MODERN_10" else traditional_rulers
            rows=[]
            for r in roles:
                rid=r["id"]
                if school=="FRAWLEY" and rid=="ILLNESS":
                    rows.append({"id":rid,"label":r["label"],"status":"NOT_ASSIGNED_BY_HOUSE","relative_house":None,"radical_house":None,"planet":None,
                                 "note":"Не призначається автоматично за H6; окреме медичне визначення не виконується."})
                    continue
                if school=="FRAWLEY" and rid=="HISTORICAL_END":
                    rows.append({"id":rid,"label":r["label"],"status":"NOT_IMPORTED_FROM_LILLY","relative_house":None,"radical_house":None,"planet":None,
                                 "note":"Не переноситься автоматично з історичної схеми Ліллі."})
                    continue
                p=prof_rulers[r["radical_house"]-1];f=facts[p];c=conditions[p]
                need(f["jd_ut"]==epoch and f["sign"]==c["sign"],
                     "SCHOOL_REFERENCE_POSITION_MISMATCH")
                rows.append({**r,"status":"HISTORICAL_ROLE_POSITION","planet":p,"sign":f["sign"],
                             "occupied_house":c["occupied_house"],"motion":c["motion"]})
            per[school]={**source,"roles":rows,"status":"DESCRIPTIVE_REFERENCE_ONLY","judgment":None,
                         "chart_profile":"MODERN_10" if school=="MODERN_10" else "TRADITIONAL_7_COMMON_REFERENCE",
                         "terminal_authority":False,"medical_outcome_authorized":False}
        report["systems"][sys]=per
        # All systems use identical planetary epochs/longitudes. House geometry stays local.
        for p in MODERN:
            need(facts[p]["jd_ut"]==epoch and isclose(facts[p]["longitude"],systems[PRIMARY]["planet_facts"][p]["longitude"],abs_tol=1e-8),
                 "SCHOOL_REFERENCE_SHARED_LONGITUDE_MISMATCH")
        report["chart_reference"][sys]=chart_reference(geo,m["systems"][sys]["PRIMARY"],epoch,modern,traditional,report["shared_angle_geometry"])
    return report

def attach(completed):
    from .models import CompletedAnalysis,HoraryAnalysisPayloadV1
    from .serialization import analysis_sha256
    if not isinstance(completed,CompletedAnalysis):return completed
    a=completed.analysis.model_dump(mode="json")
    report=project(a)
    if report is None:return completed
    dc=a["doctrine_comparison"];v=dc["contextual_judgment_v78"];m=v["modern_primary"]
    if m.get(REPORT)==report:return completed
    need(REPORT not in m,"SCHOOL_REFERENCE_EXISTING_MISMATCH")
    new=completed.analysis.model_copy(update={"doctrine_comparison":{**dc,"contextual_judgment_v78":{**v,"modern_primary":{**m,REPORT:report}}}})
    payload=HoraryAnalysisPayloadV1.model_validate_json(new.model_dump_json())
    out=CompletedAnalysis(analysis=payload,analysis_sha256=analysis_sha256(payload))
    b=out.analysis.model_dump(mode="json")
    need(project(b)==report and b["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"][REPORT]==report,
         "SCHOOL_REFERENCE_ARCHIVE_MISMATCH")
    need(b.get("final_judgment") is None and analysis_sha256(out.analysis)==out.analysis_sha256,"SCHOOL_REFERENCE_HASH")
    return out

def reference_text(report):
    sections=[]
    for school in ("MODERN_10","LILLY","FRAWLEY"):
        profile=report["systems"][PRIMARY][school]
        terms=[]
        for r in profile["roles"]:
            if r["planet"] is None:terms.append(r["label"]+": "+r["note"]);continue
            terms.append(r["label"]+": дім "+str(r["radical_house"])+", "+NAMES[r["planet"]]+
                         " у знаку "+SIGNS_UK[r["sign"]]+", дім положення "+str(r["occupied_house"])+
                         (" (ретроградний рух)" if r["motion"]=="RETROGRADE" else ""))
        sections.append(profile["label"]+": "+"; ".join(terms)+".")
    return " ".join(sections)+" Це порівняння історичних відповідностей, а не оцінка стану організму або лікування."

def expert_view(report):
    """Keep immutable full role tables but only primary generic chart facts
    in the provider packet. Alternative system reference tables stay archived.
    """
    view=copy.deepcopy(report)
    view["chart_reference"]={PRIMARY:view["chart_reference"][PRIMARY]}
    view["alternate_chart_reference_scope"]="FULL_TABLES_ARCHIVED_NOT_PROVIDER_DUPLICATION"
    return view

def packet(analysis,c,p):
    if p is None:return p
    report=project(analysis)
    if report is None:return p
    need(c["scope"]=="DESCRIPTIVE" and p["scope"]=="DESCRIPTIVE" and p["primary_status"]=="INDETERMINATE","SCHOOL_REFERENCE_EXPERT_SCOPE")
    p=copy.deepcopy(p)
    p["facts"][FID]=expert_view(report)
    for name in ("ANSWER","BRANCH_0","CLIENT_EXPLANATION"):
        ids=p["sections"].get(name)
        if isinstance(ids,list) and FID not in ids:ids.append(FID)
    p["answer"]=ANSWER
    if "BRANCH_0" in p["sections"]:
        p.setdefault("server",{})["BRANCH_0"]=[{"text":reference_text(report),"fact_ids":[FID],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    return p

def contextual_completion(analysis,c):
    if c is None or project(analysis) is None:return c
    need(c["scope"]=="DESCRIPTIVE","SCHOOL_REFERENCE_COMPLETION_SCOPE")
    c=copy.deepcopy(c)
    c["labels"]["PRIMARY"]="Історичні ролі пацієнта та лікування"
    for branches in c["systems"].values():
        roles=branches["PRIMARY"]["roles"]
        roles["subject"]["topics"]="Пацієнт (підтверджена історична роль)"
        roles["matter"]["topics"]="Призначене лікування (історична роль; не клінічний висновок)"
    return c


# HORAR_SCHOOL_REVIEW_SCOPE_V1
_before_review_scope_expert_view_v1=expert_view

def primary_role_index_v1(report):
    """Explicit school + house system + role identity. Not a medical score."""
    need(report.get("scope")=="HISTORICAL_CHART_REFERENCE_ONLY" and
         report.get("medical_outcome_authorized") is False and
         report.get("terminal_authority") is False and
         report.get("judgment") is None,"SCHOOL_REVIEW_SCOPE_AUTHORITY")
    result={}
    for system,profiles in report["systems"].items():
        need(set(profiles)==set(SOURCES),"SCHOOL_REVIEW_PROFILE_IDENTITY")
        for model,profile in profiles.items():
            need(profile.get("terminal_authority") is False and
                 profile.get("medical_outcome_authorized") is False and
                 profile.get("judgment") is None,"SCHOOL_REVIEW_PROFILE_AUTHORITY")
            for role in profile["roles"]:
                key=system+"/"+model+"/"+role["id"]
                need(key not in result,"SCHOOL_REVIEW_DUPLICATE_ROLE")
                result[key]=pick(role,("label","relative_house","radical_house","planet","sign","occupied_house","motion","status","note"))
    return result

def expert_view(report):
    view=_before_review_scope_expert_view_v1(report)
    view["primary_house_system"]=PRIMARY
    view["primary_school"]="MODERN_10"
    view["role_reference_index"]=primary_role_index_v1(report)
    view["reference_scope_note"]="Each role belongs exclusively to its HOUSE_SYSTEM/SCHOOL/ROLE key. Shared positions are not shared authority."
    return view

def reference_text(report):
    # This is server evidence, independent of the model's generated prose.
    sections=[]
    for school in ("MODERN_10","LILLY","FRAWLEY"):
        profile=report["systems"][PRIMARY][school]
        terms=[]
        for r in profile["roles"]:
            if r["planet"] is None:terms.append(r["label"]+": "+r["note"]);continue
            terms.append(r["label"]+": дім "+str(r["radical_house"])+", "+NAMES[r["planet"]]+
                         " у знаку "+SIGNS_UK[r["sign"]]+", дім положення "+str(r["occupied_house"])+
                         (" (ретроградний рух)" if r["motion"]=="RETROGRADE" else ""))
        sections.append("Regiomontanus (REGIOMONTANUS) — "+profile["label"]+": "+"; ".join(terms)+".")
    return " ".join(sections)+" Це порівняння історичних відповідностей, а не оцінка стану організму або лікування."
