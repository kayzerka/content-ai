"""Page-scoped application of Tsakhlo's 'Складні теми' notes.
All dynamic evidence is from the immutable MODERN_10 archive. Static reference
geometry does not become an independent outcome or factual psychological claim.
"""
from math import isfinite
VERSION="TSAKHLO_COMPLEX_TOPICS_V1"
FID="PARAM:MODERN_EXPERT:COMPLEX_TOPICS"
SOURCE={"title":"Складні теми.pdf","author":"Марина Цахло","sha256":"8b3e08a59dcd4bd5a8cd142873f6f7bb77e723d73074c76dbb567739afc104a4","pages":[2,3,4]}
RULES={
 "derived":{"page":2,"rule":"Рахувати від дому власника, включаючи його як перший. Не змінювати вже перевірені ролі."},
 "prohibition":{"page":2,"rule":"Третя планета завершує контакт з одним із сигніфікаторів раніше за їхній спільний контакт."},
 "frustration":{"page":2,"rule":"До завершення контакту один із сигніфікаторів стає ретроградним або переходить в інший знак. Сам факт станції не доводить перехід у ретроградність."},
 "balance":{"page":3,"rule":"Зіставити докази за і проти, врахувати точність орбісу та стан сигніфікаторів. Близьке з'єднання може переважати широкий трин; числових ваг та універсального порогу конспект не дає."},
 "solar":{"page":3,"rule":"Спалення до 8°30′. У матеріалі «серце Сонця» до 17° з позитивним значенням; це суперечить чинному традиційному модулю. Не використовувати як гарантію чи модернову класифікацію."},
 "affliction":{"page":4,"rule":"Напружений контакт Марса або Сатурна, спалення, вигнання або падіння. Кожен стан окремо, без автоматичного негативного результату."},
 "antis":{"page":4,"rule":"Антис у конспекті символізує прихований мотив. Не встановлює реального мотиву клієнта; немає формули допуску орбісу або ваги."},
 "cusp":{"page":4,"rule":"Куспід — початкова межа дому."}}
EPS=1e-7
def number(x):return type(x) in (float,int) and isfinite(x)
def turned(base,relative):
    if any(type(x) is not int or not 1<=x<=12 for x in (base,relative)):raise ValueError("Invalid turned house")
    return (base+relative-2)%12+1
def separation(a,b):return abs((a-b+180)%360-180)
def chronology(direct,pair,epoch):
    rows=[]
    for row in direct or []:
        ev=row.get("event") or {};end=row.get("jd_ut")
        if len(set(pair))!=2 or set((ev.get("body_1"),ev.get("body_2")))!=set(pair):continue
        if not ev.get("event_id") or not number(end) or end<=epoch+EPS or row.get("within_orb") is not True or row.get("phase")!="APPLYING":continue
        third=[];ingress=[];station=[];uncertain=[]
        for x in row.get("intervening_context") or []:
            kind=x.get("kind")
            if kind=="INTERVENING_CONTACT":
                e=x.get("event") or {};bodies={e.get("body_1"),e.get("body_2")}
                # Archive exact identity and canonical timestamp are retained;
                # timestamp quantization requires a conservative tie margin.
                from datetime import datetime
                try:t=datetime.fromisoformat(e["exact_datetime"].replace("Z","+00:00")).timestamp()/86400+2440587.5
                except (KeyError,ValueError,TypeError,AttributeError):t=None
                if len(bodies)==2 and None not in bodies and len(bodies&set(pair))==1 and e.get("event_id") and number(t) and epoch+2e-6<t<end-2e-6:
                    third.append({"event_id":e["event_id"],"bodies":sorted(bodies),"third":next(iter(bodies-set(pair))),"jd_ut":t})
                else:uncertain.append({"kind":kind,"event_id":e.get("event_id")})
            elif kind in ("INGRESS","STATION"):
                t=x.get("jd_ut")
                if x.get("planet") in pair and number(t) and epoch+EPS<t<end-EPS:
                    item={"planet":x["planet"],"jd_ut":t}
                    (ingress if kind=="INGRESS" else station).append(item)
                else:uncertain.append({"kind":kind,"planet":x.get("planet")})
            else:uncertain.append({"kind":kind})
        rows.append({"event_id":ev["event_id"],"aspect":ev.get("aspect"),"orb_deg":row.get("orb_deg"),"completion_jd":end,
            "third_party_contact_candidates":third,"sign_ingress_candidates":ingress,"station_direction_unresolved":station,
            "other_or_tied_context":uncertain,"authority":"CHRONOLOGICAL_INTERFERENCE_CANDIDATES_NOT_CERTIFIED_EVENT_FAILURE"})
    return rows
def build(analysis,branch):
    from horary_engine.modern_primary_context import ORB
    from horary_engine.solar_condition import classify_solar_separation
    geo=analysis["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    positions=geo["planet_facts"];conditions=branch["conditions"];epoch=analysis["chart"]["jd_ut"]
    roles=branch["binding"]["roles"]
    base=roles["subject"]["radical_house"];target=roles["matter"]["radical_house"]
    rel=(target-base)%12+1
    assert turned(base,rel)==target
    pair=[roles[k]["planet"] for k in ("subject","matter")]
    houses={"base_house":base,"relative_house":rel,"radical_house":target,"authority":"EXISTING_VERIFIED_ROLES_ONLY"}
    # Exact same modern geometry/orb reference, not traditional strength weights.
    bodies=list(dict.fromkeys(pair+["Moon"]))
    aff={}
    for p in bodies:
        c=conditions[p];d=c.get("dignity_context") or {};lon=positions[p]["longitude"]
        distance=None if p=="Sun" else separation(lon,positions["Sun"]["longitude"])
        if distance is not None and (not number(c.get("solar_distance_deg")) or abs(distance-c["solar_distance_deg"])>1e-7):raise ValueError("Solar archive mismatch "+p)
        hard=[]
        for q in ("Mars","Saturn"):
            if p==q:continue
            sep=separation(lon,positions[q]["longitude"])
            for asp,angle in (("SQUARE",90),("OPPOSITION",180)):
                orb=abs(sep-angle)
                if orb<=ORB+EPS:hard.append({"planet":q,"aspect":asp,"orb_deg":orb,"authority":"STATIC_MODERN_ORB_GEOMETRY_NOT_ADMITTED_EVENT"})
        aff[p]={"hard_malefic_contacts":hard,"fall":d.get("fall"),"detriment":d.get("detriment"),
                "motion":c.get("motion"),"modern_combustion_threshold_flag":c.get("combustion_within_8_5_deg"),
                "sun_separation_deg":distance,"traditional_solar_reference":classify_solar_separation(distance) if distance is not None else None,
                "solar_reference_authority":"TRADITIONAL_ONLY_NOT_MODERN_OUTCOME"}
    j=branch.get("judgment") or {}
    evidence={}
    for bucket in ("support","obstacles"):
        unique={}
        for r in j.get(bucket) or []:
            ids=r.get("evidence_ids") or []
            for eid in ids:
                if isinstance(eid,str):unique[eid]=True
        evidence[bucket]=sorted(unique)
    conflict=sorted(set(evidence["support"])&set(evidence["obstacles"]))
    # The same physical event can be a conflicting classification, not two
    # independent votes. Retain the identity without arbitrary weighting.
    balance={"unique_support_ids":evidence["support"],"unique_obstacle_ids":evidence["obstacles"],
             "shared_ids_not_independent":conflict,"exclusive_support_count":len(set(evidence["support"])-set(conflict)),
             "exclusive_obstacle_count":len(set(evidence["obstacles"])-set(conflict)),
             "numeric_weights":None,"equal_count_not_equal_strength":True,"adopted_status":j.get("status")}
    chron=chronology(branch.get("direct"),pair,epoch)
    # Reflection geometry is a standard mathematical definition; the PDF
    # does not supply an admitted contact threshold. No contact or hidden
    # motive is inferred and no such longitude is sent to the writer.
    antis={"status":"REFERENCE_ONLY_NO_CONTACT_ADMISSION","definition":"(180-longitude)%360",
           "positions":{p:(180-positions[p]["longitude"])%360 for p in bodies},
           "orb_policy":None,"actual_hidden_motive":None}
    return {"version":VERSION,"source":SOURCE,"rules":RULES,"authority":"DESCRIPTIVE_SOURCE_CONTEXT_NO_VERDICT_OVERRIDE",
            "role_planets":pair,"derived_house":houses,"chronology":chron,"affliction":aff,"balance":balance,
            "antis":antis,"cusp_definition":"HOUSE_START_BOUNDARY","limitations":["NO_SOURCE_NUMERIC_WEIGHTS","NO_UNIVERSAL_EVENT_DENIAL_FROM_INTERFERENCE",
            "NO_CAZIMI_GUARANTEE","NO_HIDDEN_MOTIVE_INFERENCE","NO_REASSIGNMENT_OF_ROLE_HOUSES"]}
def model_view(z):
    # Avoid coordinates and IDs repeated in prose; exact evidence is in audit.
    v={k:x for k,x in z.items() if k!="antis"}
    v["antis"]={k:x for k,x in z["antis"].items() if k not in ("positions","definition")}
    return v
def summary(z):
    rows=z["chronology"];third=sum(len(r["third_party_contact_candidates"]) for r in rows)
    ing=sum(len(r["sign_ingress_candidates"]) for r in rows);sta=sum(len(r["station_direction_unresolved"]) for r in rows)
    parts=[]
    if rows:
        parts.append(f"Прямі аплікаційні кандидати: {len(rows)}; попередні контакти третьої планети: {third}; переходи знака: {ing}; станції з неуточненим напрямком: {sta}. Це не доказ зриву події.")
    else:parts.append("Прямих аплікаційних кандидатів у межах пошуку не встановлено; заборону або фрустрацію не можна підтвердити за відсутньою послідовністю.")
    b=z["balance"]
    parts.append(f"Окремі ідентифікатори сприятливих свідчень: {b['exclusive_support_count']}; несприятливих: {b['exclusive_obstacle_count']}; спільні: {len(b['shared_ids_not_independent'])}. Кількість не дорівнює силі.")
    names={"Sun":"Сонце","Moon":"Місяць","Mercury":"Меркурій","Venus":"Венера","Mars":"Марс","Jupiter":"Юпітер","Saturn":"Сатурн","Uranus":"Уран","Neptune":"Нептун","Pluto":"Плутон"}
    for p,a in z["affliction"].items():
        facts=[]
        if a["fall"] is True:facts.append("падіння")
        if a["detriment"] is True:facts.append("вигнання")
        if a["motion"]=="RETROGRADE":facts.append("ретроградність")
        if a["modern_combustion_threshold_flag"] is True:facts.append("у межах модернового порогу близькості до Сонця")
        for r in a["hard_malefic_contacts"]:
            facts.append(("квадрат" if r["aspect"]=="SQUARE" else "опозиція")+" з "+names[r["planet"]]+f" (орбіс {r['orb_deg']:.2f}°)")
        if facts:parts.append(names[p]+": "+", ".join(facts)+".")
    return " ".join(parts)
