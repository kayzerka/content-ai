"""Interpretation reference distilled from the five user-supplied Maryna Tsakhlo notes.

No astronomical calculation, no change of the immutable adopted judgment.
Traditional note rulers and modern configured rulers are explicitly different.
This module is a descriptive teaching layer, not a medical, fertility, identity,
legal, financial or real-world prediction engine.
"""
from math import isfinite
from collections import Counter
VERSION="MODERN_NOTE_SYNTHESIS_V1"
FID="PARAM:MODERN_EXPERT:ZODIAC_SYNTHESIS"
SIGNS=("Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces")
PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Uranus","Neptune","Pluto")
SOURCES={
 "ZODIAC":{"file":"Знаки зодіаку(1).pdf","sha256":"f6972ec54b158a144bb5e7202238c177b28d007613f5a71c5faafed949536341","pages":13},
 "ASPECTS":{"file":"Конспект Аспекти.pdf","sha256":"13373714c242c00f6105f0083608f1fb324991d7873accec6ea46f535d0499a4","pages":4},
 "AFFETICS":{"file":"Конспект Афетика.pdf","sha256":"932e245b6538110795ebf5c40dc01eacd9ac8553083c09e1cdcf6d3ae8dc9c35","pages":2},
 "HOUSES":{"file":"Конспект Доми.pdf","sha256":"eaa90cd73524750a1e28f492966463840a756007a7fe193e6d7bd267603f2812","pages":7},
 "SYNTHESIS":{"file":"Конспект синтез сигналів та формула.pdf","sha256":"d3453669d1ad3f2cb1b034217a0f33709a92650a4cbc634cc0cbb6588659b1e4","pages":4}
}
# Data distilled from each specific sign page. No sign color table appears
# in this edition. The body descriptions and fertility labels are historical
# associations; never use them to diagnose, identify or judge actual people.
# temperature, moisture, temperament, direction, fertility, source ruler,
# distinctive qualities, locations, physical-description reference
SIGN_ROWS={
"Aries":("HOT","DRY","CHOLERIC","E","MEDIUM","Mars","рухливість, рівнодення, тваринний знак","піщані ділянки, пасовища дрібної худоби, дах або стеля, щойно оброблена земля","струнка невисока статура, міцні кінцівки, довгасте обличчя"),
"Taurus":("COLD","DRY","MELANCHOLIC","S","MEDIUM","Venus","фіксований, тваринний, нічний","низькі будівлі, комори для знарядь, рівні поля, погреби, підвали","невисока міцна статура, широкий лоб, кругле обличчя"),
"Gemini":("HOT","MOIST","SANGUINE","W","BARREN","Mercury","денний, людський, двотілий","кімнати з дерев'яними панелями, переговорні, коридори, високі місця, склади зерна","висока пряма статура, довгі руки, темне волосся"),
"Cancer":("COLD","MOIST","PHLEGMATIC","N","FERTILE","Moon","нічний, рухливий, мовчазний, сонцестояння","моря, річки, канали, колодязі, погреби, пральні, береги","невисокий зріст, кругле бліде обличчя"),
"Leo":("HOT","DRY","CHOLERIC","E","BARREN","Sun","денний, тваринний, керуючий","ліси, хащі, важкодоступні місця, адміністрація, парки, біля вогню або печі","велика кругла голова, сильна статура, широкі плечі"),
"Virgo":("COLD",None,"MELANCHOLIC","S","BARREN","Mercury","нічний, земний, мутабельний","навчальні місця, книги, шафи, сховища зерна, місця переробки врожаю","струнка статура, середній зріст, темне волосся"),
"Libra":("HOT","MOIST","SANGUINE","W","MEDIUM","Venus","денний, людський, рухливий, рівнодення","амбари, господарські споруди, парки, лісопильні, вершини, верхні поверхи","пряма висока струнка статура"),
"Scorpio":("COLD",None,"PHLEGMATIC","N","FERTILE","Mars","нічний, фіксований, водний","сади, виноградники, місця біля води, заболочені місця, кухонна раковина, туалет, клітка","міцна статура, широке або кругле обличчя, темне волосся"),
"Sagittarius":("HOT","DRY","CHOLERIC","E","MEDIUM","Jupiter","денний, двотілий, мутабельний","стайні, сараї, височини, іподроми, верхні кімнати, біля вогню або батареї","пропорційна статура, видовжене обличчя, зріст вище середнього"),
"Capricorn":("COLD","DRY","MELANCHOLIC","S","MEDIUM","Saturn","нічний, кардинальний, сонцестояння","сараї для великої худоби, інструменти обробітку землі, низькі темні місця, пороги, пустирі","невисока сухорлява статура, довге худе обличчя"),
"Aquarius":("HOT","MOIST","SANGUINE","W","MEDIUM","Saturn","денний, фіксований, раціональний","нерівна місцевість, дахи, карнизи, верхні частини, джерела, ванни, крани, водопровід","коренаста або невисока статура"),
"Pisces":("COLD","MOIST","PHLEGMATIC","N","FERTILE","Jupiter","нічний, двотілий, мінливий","водойми, рибні озера, ізольовані місця, насоси, ванни, колодязі","невисока статура, кругле бліде обличчя")
}
# The sign pages describe Virgo as cold and Scorpio as cold/watery, without
# explicitly saying dry/moist in those rows. Keep missing source data null;
# elemental moisture is a separately labelled inference, not transcription.
ELEMENT=("FIRE","EARTH","AIR","WATER")
MODE=("CARDINAL","FIXED","MUTABLE")
ELEMENT_HINT={"FIRE":"активний імпульс","EARTH":"матеріальні й практичні умови","AIR":"обмін інформацією та взаємодія","WATER":"емоційна або чутлива сторона"}
MODE_HINT={"CARDINAL":"ініціація змін","FIXED":"сталість або інерція","MUTABLE":"пристосування до змін"}
# Source houses, page-specific; topics do not replace accepted House Assistant.
HOUSES={
1:("кверент, сам клієнт, спільне «ми»","білий, блідість","верхня частина голови, обличчя"),
2:("майно, власні ресурси, прибутки, доходи, позики та витрати","зелений","нижня частина голови, шия"),
3:("контакти, листи, новини, близьке оточення, короткі поїздки","червоний, жовтий","плечі, руки, кисті, пальці"),
4:("земля, житло, батько, завершення справи","червоний","груди, легені"),
5:("діти, творчість, розваги, вагітність як тема питання","медовий","шлунок, серце, печінка, боки, спина"),
6:("підлеглі, працівники, повсякденні обов'язки, режим","чорний","нижня частина живота, кишківник"),
7:("інша сторона, партнер, шлюб, договори, відкриті опоненти","глибокий чорний","стегна, репродуктивна система"),
8:("спадок, чужі гроші, ресурси партнера, завершення життя як тема","зелений, чорний","сечостатева система"),
9:("далекі подорожі, закордон, вчителі, світогляд і навчання","зелений, білий","сідниці, стегна"),
10:("кар'єра, професія, соціальний статус, керівники","червоний, білий","коліна і нижче"),
11:("друзі, надії, подарунки, кошти керівника, підтримка","шафрановий, жовтий","ноги від колін до кісточок"),
12:("ізоляція, приховані обмеження, лікарня, ув'язнення як тема","зелений","ступні")
}
AFFETICS={
"domicile":"власна обитель — сильний символічний ресурс дії",
"exaltation":"екзальтація — посилений стан",
"triplicity":"трипліцитет — відносна стабільність",
"term":"терм — невелика підтримка",
"face":"фас — мінімальний ресурс",
"peregrine":"перегрин — відсутність визначених гідностей лише за повною перевіркою",
"fall":"падіння — ослаблена можливість прояву",
"detriment":"вигнання — обмежений ресурс дії"}
ASPECTS={
"CONJUNCTION":"нейтральне зближення; оцінка залежить від стану і взаємин планет",
"SEXTILE":"можливість підтримки або полегшення",
"SQUARE":"труднощі й напруга, не автоматична відмова",
"TRINE":"легкість перебігу дії, не автоматично бажаний результат",
"OPPOSITION":"протистояння або роз'єднання; рецепція потребує окремої оцінки"}
CONFLICTS=[
 {"id":"RULERS","source":"ZODIAC pp.9,12,13","note":"Марс, Сатурн, Юпітер у традиційних обителях Скорпіона, Водолія, Риб","applied":"configured MODERN_10 exclusive rulers remain authoritative"},
 {"id":"AFFETICS_PRIORITY","source":"SYNTHESIS p.2","note":"Конспект ставить афетику вище аспекту та дає швидкі так/ні за гідністю","applied":"describe capacity; do not override adopted judgment or invent minor dignities"},
 {"id":"HOUSE_5_DEGREE","source":"SYNTHESIS p.3","note":"Ближче ніж 5 градусів до наступного куспіда лише в тому самому знаку","applied":"reference only; no silent reassignment of Engine house"},
 {"id":"CO_RULERS","source":"SYNTHESIS p.3","note":"Один управитель знака на куспіді","applied":"primary ruler remains unique; occupants/interceptions are context only"},
 {"id":"VOC","source":"SYNTHESIS p.4","note":"Поточний стан триває, не автоматичне ні","applied":"existing user-configured VOC STOP; no AI request"},
 {"id":"SOLAR_TERMS","source":"ASPECTS p.4","note":"Конспект описує спалення до 8°30′ та «у серці Сонця» 8°30′–17°","applied":"source wording retained as discrepancy; no new solar classification"},
 {"id":"OPPOSITION_BOUNDARIES","source":"ASPECTS pp.3–4; SYNTHESIS p.4","note":"Рецепція може змінювати значення опозиції; перетин межі потребує оцінки","applied":"use only Engine admitted evidence, no new terminal rules"}]
def sign_at(lon):
    if type(lon) not in (int,float) or not isfinite(lon):raise ValueError("Nonfinite longitude")
    return SIGNS[int(lon%360//30)]
def properties(sign):
    i=SIGNS.index(sign);temp,moist,temper,direction,fert,old,qual,places,appearance=SIGN_ROWS[sign]
    e=ELEMENT[i%4];m=MODE[i%3]
    return {"sign":sign,"element":e,"modality":m,"temperature_symbolic":temp,"moisture_source":moist,
        "moisture_elemental_inference":moist or ("DRY" if e in ("FIRE","EARTH") else "MOIST"),
        "temperament_symbolic":temper,"direction_symbolic":direction,"gender_symbolic":"MASCULINE" if i%2==0 else "FEMININE",
        "sect_symbolic":"DAY" if i%2==0 else "NIGHT","fertility_reference_only":fert,
        "traditional_note_ruler":old,"qualities":qual,"places":places,"appearance_reference_only":appearance,
        "sign_color":None,"source":{"document":"ZODIAC","page":i+2},
        "process":{"element":ELEMENT_HINT[e],"modality":MODE_HINT[m],"authority":"PROJECT_INTERPRETIVE_GLOSS_NOT_DIRECT_QUOTE"}}
def house(n):
    topics,color,body=HOUSES[n]
    return {"house":n,"topics":topics,"color_symbolic":color,"body_reference_only":body,
        "source":{"document":"HOUSES","page":2+(n-1)//2}}
def build(analysis,branch):
    from horary_engine.doctrine_profiles import MODERN_10,get_doctrine_profile
    profile=get_doctrine_profile(MODERN_10)
    geo=analysis["doctrine_comparison"]["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    positions=geo["planet_facts"];conditions=branch["conditions"]
    if set(conditions)!=set(PLANETS) or not set(PLANETS)<=set(positions):raise ValueError("Ten-planet zodiac context missing")
    rows={}
    for p in PLANETS:
        lon=positions[p]["longitude"];s=sign_at(lon);c=conditions[p]
        if c["sign"]!=s or c["dispositor"]!=profile.ruler_of(s):raise ValueError("Archived zodiac mismatch "+p)
        d=c.get("dignity_context") or {};h=c["occupied_house"]
        row=properties(s)
        row.update(planet=p,degree_in_sign=lon%30,modern_dispositor=c["dispositor"],
            house=house(h),motion=c.get("motion"),house_class=c.get("house_class"),
            dignity={k:d.get(k) for k in ("domicile","exaltation","triplicity","term","face","fall","detriment")},
            unresolved_dignities=list(d.get("unresolved") or c.get("unevaluated_dignities") or []),
            combustion=c.get("combustion_within_8_5_deg"),
            decan_number=int((lon%30)//10)+1,decan_ruler=None)
        row["capacity_notes"]=[AFFETICS[k] for k,v in row["dignity"].items() if v is True]
        rows[p]=row
    for p,r in rows.items():
        host=rows[r["modern_dispositor"]]
        r["dispositor_condition"]={"planet":host["planet"],"sign":host["sign"],"dignity":host["dignity"],"motion":host["motion"],"house":host["house"]["house"]}
    roles={}
    extras=(branch.get("co_significator_context") or {}).get("roles") or {}
    for k,v in branch["binding"]["roles"].items():
        h=v["radical_house"];s=sign_at(geo["cusps"][h-1])
        if profile.ruler_of(s)!=v["planet"]:raise ValueError("Role cusp mismatch "+k)
        roles[k]={"planet":v["planet"],"governed_house":house(h),"cusp_sign":properties(s),
            "additional_occupants":extras.get(k,{}).get("occupant_co_rulers",[]),
            "intercepted_rulers_context_only":extras.get(k,{}).get("intercepted_rulers",[])}
    j=branch.get("judgment") or {}
    contacts=[]
    for bucket in ("support","obstacles"):
        for r in j.get(bucket) or []:
            if r.get("aspect") in ASPECTS:
                contacts.append({"bucket":bucket,"bodies":r.get("bodies"),"aspect":r["aspect"],"meaning":ASPECTS[r["aspect"]],"evidence_ids":r.get("evidence_ids"),"rule":r.get("rule")})
    relevant=list(dict.fromkeys([r["planet"] for r in roles.values()]+["Moon"]+
        [p for r in roles.values() for p in r["additional_occupants"]+r["intercepted_rulers_context_only"]]+
        [p for r in contacts for p in (r["bodies"] or []) if p in rows]))
    return {"version":VERSION,"authority":"SOURCE_SCOPED_DESCRIPTIVE_CONTEXT_NO_VERDICT_OVERRIDE",
        "sources":SOURCES,"planets":rows,"roles":roles,"relevant_planets":relevant,
        "scope":j.get("scope"),"primary_status":j.get("status"),"adopted_aspect_context":contacts,
        "reception":branch.get("reception"),"role_modality_counts":dict(Counter(rows[p]["modality"] for p in relevant)),
        "signals":{"capacity":"AFFETICS p.2","orientation_toward_other":"SYNTHESIS p.2; ASPECTS p.4","contact":"ASPECTS pp.2–4"},
        "conflicts":CONFLICTS,"limitations":["NO_ACTUAL_TEMPERATURE_COLOR_FERTILITY_OR_HEALTH_FINDING","NO_VERDICT_OVERRIDE","NO_NEW_TIMING_OR_HOUSE_ASSIGNMENT","NO_PERSONALITY_OR_MOTIVE_AS_FACT"]}
def model_view(z):
    # Sensitive historical body/medical/fertility descriptions are never model
    # inputs. Colors belong to the relevant house, not a sign. Place clues
    # apply only to a lost article or property description, not people.
    lost=z["scope"]=="LOST_PROPERTY_RECOVERY"
    property_scope=z["scope"] in {"PROPERTY_ACQUISITION","PROPERTY_CONDITION"}
    spatial=lost or property_scope
    rows={}
    for p in z["relevant_planets"]:
        r=z["planets"][p]
        keys=("sign","element","modality","temperature_symbolic","moisture_source","temperament_symbolic","qualities","process","modern_dispositor","dispositor_condition","motion","dignity","unresolved_dignities","capacity_notes","house_class")
        out={k:r[k] for k in keys}
        out["house"]={k:r["house"][k] for k in ("house","topics")}
        if spatial and p==z["roles"]["matter"]["planet"]:
            out["symbolic_place_clues"]=r["places"]
            out["symbolic_direction"]=r["direction_symbolic"]
            out["house_color_symbolic"]=r["house"]["color_symbolic"]
        rows[p]=out
    roles={k:{"planet":r["planet"],"governed_house":r["governed_house"]["house"],
        "governed_topics":r["governed_house"]["topics"],"cusp_sign":r["cusp_sign"]["sign"],
        "additional_occupants":r["additional_occupants"]} for k,r in z["roles"].items()}
    return {"version":VERSION,"authority":z["authority"],"scope":z["scope"],"primary_status":z["primary_status"],
        "roles":roles,"planets":rows,"adopted_aspect_context":z["adopted_aspect_context"],
        "signals":z["signals"],"spatial_clues_allowed":spatial,
        "limitations":z["limitations"],"source_priority":"Note meanings descriptive only. Adopted MODERN judgment and roles unchanged. No unsupported lesser dignity or peregrine status."}
