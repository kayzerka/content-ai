"""Modern Expert prose V4: deterministic factual rendering and generated contextual prose.

The immutable modern judgment remains authoritative. AI relates facts to the
question; no invented event, date, probability or historical rule. A second
model call reviews the interpretation; it is not formal verification or empirical
validation. At most one revision; the existing server summary remains fallback.
"""
import json
import logging
from . import modern_unified_expert_v1 as unified  # HORAR_UNIFIED_EXPERT_V1
import re

VERSION="MODERN_EXPERT_PROSE_V5_NOTES"
from . import modern_note_synthesis_v1 as notes
from . import modern_conflict_priority_v1 as priority
from . import modern_structured_review_v1 as structured_review
from . import modern_complex_topics_v1 as complex_topics
from .modern_voc_gate import archived_gate
PREFIX="PARAM:MODERN_EXPERT:"
STATUSES={"YES","NO","CONDITIONAL","CONFLICTING","INDETERMINATE","SUPPORTING","OBSTRUCTIVE"}
SYSTEMS=("REGIOMONTANUS","PLACIDUS","WHOLE_SIGN")
AUTHORS=("LILLY","FRAWLEY")
SCOPE_NOTE="Це символічне астрологічне трактування, а не підтверджений прогноз фактичного результату."
STATUS_MEANING={
    "YES":"symbolic evidence supports the specified event; no guarantee",
    "NO":"symbolic evidence opposes the specified event; no guarantee",
    "CONDITIONAL":"favorable evidence with conditions, not certain yes",
    "CONFLICTING":"contrary evidence, no unconditional yes or no",
    "INDETERMINATE":"direction not established",
    "SUPPORTING":"favorable evidence without established outcome",
    "OBSTRUCTIVE":"obstacles indicated; NOT categorical no and NOT proof of failure",
}
def plain(x):
    return json.loads(json.dumps(x,ensure_ascii=False,allow_nan=False))

def subset(x,keys):
    return {k:x[k] for k in keys if k in x}

def role_table(r):
    """Distinguish house rulership from physical occupation using explicit archive fields."""
    binding=r["binding"]
    roles=binding["roles"]
    conditions=r["conditions"]
    extras=(r.get("co_significator_context") or {}).get("roles") or {}
    table={}
    for role,info in roles.items():
        p=info["planet"]
        c=conditions[p]
        extra=extras.get(role) or {}
        table[role]={"governed_house":info["radical_house"],"primary_ruler":p,
            "ruler_occupied_house":c["occupied_house"],"ruler_sign":c["sign"],
            "additional_house_occupants_not_primary_rulers":extra.get("occupant_co_rulers",[]),
            "intercepted_sign_rulers_not_primary_rulers":extra.get("intercepted_rulers",[])}
    return table

def condition_table(r):
    return {p:{"occupied_house":c["occupied_house"],"sign":c["sign"],
        "own_domicile":c.get("own_domicile"),"fall":(c.get("dignity_context") or {}).get("fall"),
        "exaltation":(c.get("dignity_context") or {}).get("exaltation"),
        "detriment":(c.get("dignity_context") or {}).get("detriment"),
        "motion":c.get("motion"),"house_class":c.get("house_class"),
        "combustion_within_8_5_deg":c.get("combustion_within_8_5_deg"),
        "dispositor":c.get("dispositor")} for p,c in r["conditions"].items()}

def evidence_difference(primary,other):
    def contacts(j,bucket):
        return {tuple(sorted(row.get("evidence_ids") or [])):row
            for row in (j or {}).get(bucket,[]) if row.get("evidence_ids")}
    result={}
    for bucket in ("support","obstacles"):
        a=contacts(primary.get("judgment"),bucket);b=contacts(other.get("judgment"),bucket)
        result[bucket]={"added_to_symbolic_assessment":[b[k] for k in b if k not in a],
            "not_included_in_alternative_assessment":[a[k] for k in a if k not in b]}
    result["ruler_changes"]={k:{"primary":v["primary_ruler"],"alternative":role_table(other)[k]["primary_ruler"]}
        for k,v in role_table(primary).items() if v["primary_ruler"]!=role_table(other)[k]["primary_ruler"]}
    result["occupied_house_changes"]={p:{"primary":c["occupied_house"],"alternative":other["conditions"][p]["occupied_house"]}
        for p,c in primary["conditions"].items() if c["occupied_house"]!=other["conditions"][p]["occupied_house"]}
    return result

def modern_branch(r):
    # Keep numerical roots and rule identities, but no raw full ephemeris grid.
    points=r.get("point_context") or {}
    return {
        "role_table":role_table(r),"condition_table":condition_table(r),
        "binding":r.get("binding"),"intent":r.get("intent"),"bound":r.get("bound"),
        "conditions":r.get("conditions"),"reception":r.get("reception"),
        "role_context":r.get("role_context"),"co_significator_context":r.get("co_significator_context"),
        "radicality_context":r.get("radicality_context"),"end_matter_context":r.get("end_matter_context"),
        "direct":r.get("direct"),"indirect":r.get("indirect"),
        "lunar":r.get("lunar"),"role_contact_network":r.get("role_contact_network"),
        "point_context":subset(points,("status","authority","points","sect","lunar_variants")),
        "timing":{k:r.get(k) for k in ("contact_timing","symbolic_timing_context","role_timing_context","timing_profile","transit_timing_context")},
        "judgment":r.get("judgment"),
        "contact_authority":"judgment.support/obstacles are the adopted symbolic assessment; raw contacts remain geometry and are not independently admitted outcomes",
        "recovery_factors":r.get("recovery_factors"),
    }

def _build_packet_v2(analysis):
    v=(analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}
    m=v.get("modern_primary") or {}
    if m.get("primary_model")!="MODERN_10" or v.get("complex"):return None
    systems=m.get("systems") or {}
    r=(systems.get("REGIOMONTANUS") or {}).get("PRIMARY") or {}
    j=r.get("judgment")
    if (r.get("intent")!="EVENT" or r.get("bound") is not True or not isinstance(j,dict)
        or m.get("judgment")!=j or j.get("status") not in STATUSES
        or j.get("real_event_date") is not None or m.get("terminal_authority") is not False):
        return None
    # Keep previous descriptive safety policy for sensitive scopes.
    if str(v.get("scope","")).startswith("MEDICAL_"):return None
    if len(r.get("conditions") or {})!=10:raise ValueError("Modern ten-planet evidence missing")
    meta=analysis.get("semantic_metadata") or {}
    semantic=meta.get("semantic_contract_v75") or {}
    timing=bool(analysis.get("timing_requested"))
    facts={}
    def add(key,value):
        fid=PREFIX+key
        facts[fid]=plain(value)
        return fid
    q=add("QUESTION",{"question":analysis.get("question"),"scope":v.get("scope"),
        "semantic":subset(semantic,("intent","subject_house","matter_house","matter_code","proposition")),
        "timing_requested":timing,"binding":r.get("binding")})
    jj=add("PRIMARY_JUDGMENT",{"status":j["status"],"meaning":STATUS_MEANING[j["status"]],
        "judgment":j,"policy":"symbolic, not factual prediction; no alternative replaces it"})
    rr=add("PRIMARY_ROLES",{"role_table":role_table(r),"binding":r.get("binding"),"co_significators":r.get("co_significator_context"),
        "end_matter":r.get("end_matter_context"),"radicality":r.get("radicality_context")})
    cc=add("PRIMARY_CONDITIONS",r.get("conditions"))
    rec=add("PRIMARY_RECEPTION",r.get("reception"))
    contacts=add("PRIMARY_CONTACTS",{"direct":r.get("direct"),"indirect":r.get("indirect"),
        "role_contact_network":r.get("role_contact_network"),
        "authority":"Raw contact network is contextual. Adopted PRIMARY_JUDGMENT support/obstacles determine the symbolic direction; CONTEXT_REQUIRED is not independently admitted perfection.",
        "recovery_factors":r.get("recovery_factors")})
    lunar=add("PRIMARY_LUNAR_POINTS",{"lunar":r.get("lunar"),"points":modern_branch(r)["point_context"]})
    sections={"ANSWER":[q,jj],"ARGUMENTS":[jj,rr,cc,rec,contacts,lunar]}
    geometry=[]
    for system in SYSTEMS[1:]:
        branch=(systems.get(system) or {}).get("PRIMARY")
        if branch:geometry.append(add(system,{**modern_branch(branch),"difference_from_regiomontanus":evidence_difference(r,branch)}))
    if geometry:sections["GEOMETRY"]=[jj,rr,cc]+geometry
    authors=[]
    for author in AUTHORS:
        models=v.get("models") or {}
        if author not in models:continue
        views={}
        for system in SYSTEMS:
            model=((v.get("systems") or {}).get(system) or {}).get("models",{}).get(author)
            if model:views[system]=subset(model,("pair","status","reason","symbolic_outcome","conditions",
                "reception","direct","indirect","admitted_routes","negative_testimonies","moon_void_of_course","alternative"))
        if "REGIOMONTANUS" not in views:views["REGIOMONTANUS"]=models[author]
        authors.append(add(author,{"systems":views,"implementation_limit_meaning":"Software has no admitted final judgment. This does not imply real-world obstacles, denial, or confirmation."}))
    if authors:sections["AUTHORS"]=authors
    if timing:
        sections["TIMING"]=[add("TIMING",{"context":modern_branch(r)["timing"],
             "real_event_date":None,"authority":"symbolic candidates only"})]
    return {"version":VERSION,"primary_status":j["status"],"facts":facts,"sections":sections}

def compact_contact(row):
    e=row.get("event") or {}
    return {"event_id":e.get("event_id"),"bodies":[e.get("body_1"),e.get("body_2")],
        "aspect":e.get("aspect"),"phase_at_question":row.get("phase"),
        "orb_deg_at_question":row.get("orb_deg"),"within_orb":row.get("within_orb"),
        "status":row.get("status",row.get("testimony")),
        "role_tiers":row.get("role_tiers"),"role_pairs":row.get("role_pairs"),
        "intervening_context_count":len(row.get("intervening_context") or []),
        "authority":"GEOMETRY_NOT_ADMITTED_OUTCOME"}

def contact_index(branch):
    index={}
    lunar=branch.get("lunar") or {}
    for row in (lunar.get("contacts") or [])+(branch.get("direct") or [])+((branch.get("role_contact_network") or {}).get("contacts") or []):
        x=compact_contact(row)
        if x["event_id"]:index[x["event_id"]]=x
    return index

def adopted(branch):
    j=branch.get("judgment") or {}
    index=contact_index(branch)
    result=subset(j,("status","reason","scope","source","symbolic_outcome","conditions","real_event_date","terminal_authority"))
    for bucket in ("support","obstacles"):
        rows=[]
        for row in j.get(bucket) or []:
            if not isinstance(row,dict):continue
            ids=row.get("evidence_ids") or []
            rows.append({**subset(row,("rule","aspect","bodies","evidence_ids","direction","status")),
                "classification":"ADOPTED_"+bucket.upper(),
                "geometry":[index[i] for i in ids if i in index]})
        result[bucket]=rows
    result["unresolved_count"]=len(j.get("unresolved") or [])
    result["unresolved"]=plain(j.get("unresolved") or [])
    result["authority"]="ADOPTED_SYMBOLIC_ASSESSMENT_NOT_CERTIFIED_EVENT"
    return result

def compact_roles(branch):
    return {"binding":branch["binding"],"role_table":role_table(branch),
        "lunar_role":"Moon is lunar context; where listed as an occupant, it is an additional role witness, never automatically the primary ruler.",
        "end_matter":branch.get("end_matter_context"),"radicality":branch.get("radicality_context")}

def compact_mechanisms(branch):
    indirect=branch.get("indirect") or {}
    routes=indirect.get("routes") or []
    counts={}
    for row in routes:
        key=str(row.get("kind"))+"/"+str(row.get("status"))
        counts[key]=counts.get(key,0)+1
    direct=[compact_contact(row) for row in branch.get("direct") or []]
    return {"direct":direct,"direct_count":len(direct),
        "native_evidence":subset(branch,("direct","indirect","role_contact_network","recovery_factors")),
        "direct_scope":"Applying principal contacts within configured search/orb only. Zero does not mean no aspect of any kind or denial.",
        "indirect_status":indirect.get("status"),"indirect_counts_by_kind_and_status":counts,
        "indirect_authority":"Candidates only unless explicitly admitted by the scoped judgment. No inference of perfection from count."}

def compact_lunar(branch):
    lunar=branch.get("lunar") or {}
    p=branch.get("point_context") or {}
    return {"first":[compact_contact(x) for x in lunar.get("first") or []],
        "native_evidence":{"lunar":lunar,"point_context":p},
        "last":[compact_contact(x) for x in lunar.get("last") or []],
        "sequence":[compact_contact(x) for x in lunar.get("contacts") or []],
        "scope":lunar.get("scope"),"point_positions":p.get("points"),
        "point_authority":"Fixed points are context, not independent event proof."}

def compact_author(model):
    out=plain(model)
    for key in ("direct","indirect","admitted_routes","negative_testimonies"):
        rows=model.get(key) or []
        out[key+"_count"]=len(rows) if isinstance(rows,(list,dict)) else None
    return out

def build_packet(analysis):
    """Single nonduplicated evidence view for language model, full archive untouched."""
    packet=_build_packet_v2(analysis)
    if packet is None:return None
    v=analysis["doctrine_comparison"]["contextual_judgment_v78"]
    systems=v["modern_primary"]["systems"]
    primary=systems["REGIOMONTANUS"]["PRIMARY"]
    facts=packet["facts"]
    facts[PREFIX+"PRIMARY_JUDGMENT"]["judgment"]=adopted(primary)
    facts[PREFIX+"PRIMARY_ROLES"]=compact_roles(primary)
    facts[PREFIX+"PRIMARY_CONTACTS"]=compact_mechanisms(primary)
    facts[PREFIX+"PRIMARY_LUNAR_POINTS"]=compact_lunar(primary)
    for system in SYSTEMS[1:]:
        key=PREFIX+system
        if key not in facts:continue
        branch=systems[system]["PRIMARY"]
        facts[key]={"role_table":role_table(branch),"condition_table":condition_table(branch),
            "judgment_status":branch.get("judgment",{}).get("status") if branch.get("judgment") else None,
            "difference_from_regiomontanus":evidence_difference(primary,branch),
            "authority":"ALTERNATIVE_GEOMETRY_NOT_AN_INDEPENDENT_VOTE"}
    for author in AUTHORS:
        key=PREFIX+author
        if key in facts:
            facts[key]["systems"]={k:compact_author(m) for k,m in facts[key]["systems"].items()}
    # Timing, if requested, remains explicitly separate and cannot certify a date.
    if PREFIX+"TIMING" in facts:
        facts[PREFIX+"TIMING"]["context"]={k:primary.get(k) for k in ("symbolic_timing_context","role_timing_context","timing_profile")}
    z=notes.build(analysis,primary)
    facts[notes.FID]=z
    facts[priority.FID]=priority.build(analysis,primary,archived_gate(analysis),facts[PREFIX+"PRIMARY_CONTACTS"])
    # Require a separate, cited synthesis of the sign/planet/house context,
    # not a sign-name dump or a second ungrounded outcome.
    sections={}
    for section,ids in packet["sections"].items():
        sections[section]=ids
        if section=="ARGUMENTS":
            sections["ZODIAC"]=[PREFIX+"QUESTION",PREFIX+"PRIMARY_JUDGMENT",PREFIX+"PRIMARY_ROLES",
                PREFIX+"PRIMARY_CONDITIONS",PREFIX+"PRIMARY_RECEPTION",notes.FID]
    facts[complex_topics.FID]=complex_topics.build(analysis,primary)
    # Mandatory cited explanation of conflicting evidence, independent of the
    # chart-coordinate rendering and the final outcome authority.
    sections["PRIORITY"]=[PREFIX+"QUESTION",PREFIX+"PRIMARY_JUDGMENT",PREFIX+"PRIMARY_ROLES",PREFIX+"PRIMARY_CONTACTS",PREFIX+"PRIMARY_RECEPTION",priority.FID,complex_topics.FID]
    packet["sections"]=sections
    return plain(packet)

PLANET_UK=dict(Sun="Сонце",Moon="Місяць",Mercury="Меркурій",Venus="Венера",Mars="Марс",Jupiter="Юпітер",Saturn="Сатурн",Uranus="Уран",Neptune="Нептун",Pluto="Плутон")
SIGN_UK=dict(Aries="Овен",Taurus="Телець",Gemini="Близнюки",Cancer="Рак",Leo="Лев",Virgo="Діва",Libra="Терези",Scorpio="Скорпіон",Sagittarius="Стрілець",Capricorn="Козоріг",Aquarius="Водолій",Pisces="Риби")
ASPECT_UK=dict(TRINE="трин",SEXTILE="секстиль",SQUARE="квадрат",OPPOSITION="опозиція",CONJUNCTION="з’єднання")
STATUS_UK=dict(YES="сприятливий напрямок",NO="несприятливий напрямок",CONDITIONAL="умовно сприятливий напрямок",CONFLICTING="суперечливі свідчення",INDETERMINATE="напрямок не визначено",SUPPORTING="сприятливі свідчення без остаточного висновку",OBSTRUCTIVE="свідчення перешкод без категоричної відмови")
PHASE_UK=dict(APPLYING="аплікаційний",SEPARATING="сепараційний",EXACT_OR_STATIONARY="точний або стаціонарний стан потребує уточнення")
def planet(p):
    return PLANET_UK[p]

def compact_delta(row):
    return subset(row,("rule","aspect","bodies","evidence_ids","direction","status"))

def fact_paragraphs(packet):
    """Render factual clauses directly from archived evidence, never model prose."""
    f=packet["facts"]
    j=f[PREFIX+"PRIMARY_JUDGMENT"]["judgment"]
    roles=f[PREFIX+"PRIMARY_ROLES"]["role_table"]
    conditions=f[PREFIX+"PRIMARY_CONDITIONS"]
    rec=f[PREFIX+"PRIMARY_RECEPTION"]
    contacts=f[PREFIX+"PRIMARY_CONTACTS"]
    groups={}
    lines=[]
    for role,caption in (("subject","Суб’єкт питання"),("matter","Предмет питання")):
        r=roles[role];p=r["primary_ruler"];c=conditions[p]
        line=f'{caption}: {planet(p)}, управитель H{r["governed_house"]}; розташування H{c["occupied_house"]}, {SIGN_UK[c["sign"]]}'
        extras=r["additional_house_occupants_not_primary_rulers"]
        if extras:line+=". Додаткові сигніфікатори за розташуванням у цьому домі: "+", ".join(planet(x) for x in extras)
        intercepted=r["intercepted_sign_rulers_not_primary_rulers"]
        if intercepted:line+=". Управителі включених знаків: "+", ".join(planet(x) for x in intercepted)
        lines.append(line+".")
    if rec.get("mutual_domicile") is True:lines.append("Є взаємна рецепція за обителлю між основними управителями.")
    elif rec.get("mutual_domicile") is False:lines.append("Взаємної рецепції за обителлю між основними управителями не встановлено.")
    if contacts["direct_count"]==0:lines.append("У межах пошуку аплікаційного аспекту між основними управителями не виявлено.")
    moon=conditions.get("Moon") or {}
    if moon.get("dignity_context",{}).get("fall") is True:
        lines.append("Місяць у падінні ("+SIGN_UK[moon["sign"]]+"). Це стан Місяця, а не основного управителя.")
    for bucket,label in (("support","Сприятливі свідчення"),("obstacles","Свідчення перешкод")):
        items=[]
        seen=set()
        for row in j.get(bucket,[]):
            bodies=row.get("bodies") or []
            aspect=ASPECT_UK.get(row.get("aspect"))
            if len(bodies)!=2 or not all(p in PLANET_UK for p in bodies) or not aspect:continue
            geometry=row.get("geometry") or []
            if not geometry:geometry=[{}]
            for g in geometry:
                orb=g.get("orb_deg_at_question")
                phase=g.get("phase_at_question")
                tier="основний" if row.get("rule","").startswith(("PRIMARY_","DIRECT_")) else "додатковий/контекстний"
                identity=(tuple(sorted(bodies)),aspect,phase,orb,tier)
                if identity in seen:continue
                seen.add(identity)
                detail=" — ".join(planet(p) for p in bodies)+", "+aspect+" ("+tier
                if phase in PHASE_UK:detail+=", "+PHASE_UK[phase]
                if type(orb) in (float,int):detail+=f", орбіс {orb:.2f}°"
                items.append(detail+")")
        if items:lines.append(label+": "+"; ".join(items)+".")
    groups["ARGUMENTS"]=[{"text":" ".join(lines),"fact_ids":packet["sections"]["ARGUMENTS"],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    z=f[notes.FID]
    element={"FIRE":"вогонь","EARTH":"земля","AIR":"повітря","WATER":"вода"}
    mode={"CARDINAL":"кардинальний","FIXED":"фіксований","MUTABLE":"мутабельний"}
    temp={"HOT":"гарячий","COLD":"холодний"}
    moist={"DRY":"сухий","MOIST":"вологий"}
    desc=[]
    relevant=list(dict.fromkeys([r["planet"] for r in z["roles"].values()]+["Moon"]))
    for p in relevant:
        r=z["planets"][p]
        quality=temp[r["temperature_symbolic"]]
        if r["moisture_source"]:quality+=", "+moist[r["moisture_source"]]
        label=f'{planet(p)} — {SIGN_UK[r["sign"]]} ({element[r["element"]]}, {mode[r["modality"]]}, {quality}); диспозитор — {planet(r["modern_dispositor"])}'
        # HORAR_SERVER_DISPOSITOR_V1
        host=z["planets"][r["modern_dispositor"]]
        label+=f' (перебуває у H{host["house"]["house"]}, {SIGN_UK[host["sign"]]})'
        if r["capacity_notes"]:label+="; "+", ".join(r["capacity_notes"])
        desc.append(label+".")
    if z["scope"] in {"LOST_PROPERTY_RECOVERY","PROPERTY_ACQUISITION","PROPERTY_CONDITION"}:
        r=z["planets"][z["roles"]["matter"]["planet"]]
        desc.append("Умовні просторові відповідності: "+r["places"]+". Символічний колір зайнятого дому: "+r["house"]["color_symbolic"]+". Це не встановлене місце чи колір предмета.")
    groups["ZODIAC"]=[{"text":" ".join(desc),"fact_ids":[notes.FID],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    groups["PRIORITY"]=[{"text":priority.summary(f[priority.FID]),"fact_ids":[priority.FID],"authority":"ARCHIVE_GROUNDED_SERVER"},
        {"text":complex_topics.summary(f[complex_topics.FID]),"fact_ids":[complex_topics.FID],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    if "GEOMETRY" in packet["sections"]:
        lines=[]
        for key,label in (("PLACIDUS","Placidus"),("WHOLE_SIGN","Whole Sign")):
            alt=f.get(PREFIX+key)
            if alt is None:continue
            d=alt["difference_from_regiomontanus"]
            text=label+": "+STATUS_UK.get(alt["judgment_status"],"окреме судження не визначено")+"."
            if d["ruler_changes"]:
                text+=" Зміни управителів: "+"; ".join(planet(x["primary"])+" → "+planet(x["alternative"]) for x in d["ruler_changes"].values())+"."
            else:text+=" Основні управителі не змінюються."
            for bucket,caption in (("support","Сприятливі"),("obstacles","Несприятливі")):
                for direction,title in (("added_to_symbolic_assessment","додані до оцінки"),("not_included_in_alternative_assessment","не включені до альтернативної оцінки")):
                    evidence=[]
                    for row in d[bucket][direction]:
                        ps=row.get("bodies") or []
                        asp=ASPECT_UK.get(row.get("aspect"))
                        if len(ps)==2 and all(p in PLANET_UK for p in ps) and asp:
                            item=" — ".join(planet(p) for p in ps)+", "+asp
                            if item not in evidence:evidence.append(item)
                    if evidence:text+=" "+caption+" свідчення, "+title+": "+"; ".join(evidence)+"."
            lines.append(text)
        groups["GEOMETRY"]=[{"text":" ".join(lines),"fact_ids":packet["sections"]["GEOMETRY"],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    if "AUTHORS" in packet["sections"]:
        lines=[]
        for key,label in (("LILLY","Ліллі"),("FRAWLEY","Фроулі")):
            a=f.get(PREFIX+key)
            if not a:continue
            r=a["systems"].get("REGIOMONTANUS") or {}
            pair=r.get("pair") or []
            text=label+": "
            if len(pair)==2 and all(p in PLANET_UK for p in pair):text+="основні сигніфікатори "+" — ".join(planet(p) for p in pair)+". "
            if r.get("status")=="IMPLEMENTATION_LIMIT":text+="Програмна реалізація не надала остаточного судження; це не доказ відмови чи здійснення."
            elif r.get("status")=="DETERMINATE":
                outcome=r.get("symbolic_outcome")
                text+="Визначене історичне судження: "+{"PERFECTION_SUPPORTED":"підтримано перфекцію","PERFECTION_DENIED":"перфекцію заперечено"}.get(outcome,"окремий визначений результат; деталі в аудиті")+"."
            elif r.get("status")=="MIXED":text+="Змішані історичні свідчення."
            else:text+="Статус альтернативної оцінки: "+STATUS_UK.get(r.get("status"),"остаточний висновок не встановлено")+"."
            lines.append(text)
        groups["AUTHORS"]=[{"text":" ".join(lines),"fact_ids":packet["sections"]["AUTHORS"],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    if "TIMING" in packet["sections"]:
        groups["TIMING"]=[{"text":"Фактичну календарну дату двигун не встановив.","fact_ids":packet["sections"]["TIMING"],"authority":"ARCHIVE_GROUNDED_SERVER"}]
    return groups

def writer_view(packet,server):
    """A small, unambiguous model view. Preserve the full packet in audit."""
    f=packet["facts"]
    view={"version":VERSION,"primary_status":packet["primary_status"],"sections":packet["sections"],"facts":{}}
    for key,value in f.items():
        name=key.removeprefix(PREFIX)
        if name=="PRIMARY_JUDGMENT":
            j=value["judgment"]
            v={**value,"support":[compact_delta(r) for r in j.get("support",[])],
                "obstacles":[compact_delta(r) for r in j.get("obstacles",[])],"conditions":j.get("conditions"),
                "unresolved_count":j.get("unresolved_count")}
        elif key==complex_topics.FID:
            v=complex_topics.model_view(value)
        elif key==notes.FID:
            v=notes.model_view(value)
            # HORAR_ROLE_DOMAIN_GROUNDING_V1: explicit, independent axes.
            v["role_domain_vs_placement"]={
                role:{"planet":r["planet"],"represented_house":r["governed_house"]["house"],
                      "represented_topics":r["governed_house"]["topics"],
                      "occupied_house":value["planets"][r["planet"]]["house"]["house"],
                      "occupied_topics":value["planets"][r["planet"]]["house"]["topics"],
                      "modality":value["planets"][r["planet"]]["modality"],
                      "element":value["planets"][r["planet"]]["element"]}
                for role,r in value["roles"].items()}
            v["role_domain_policy"]="Represented subject or matter follows governed house; actual placement follows occupied house. Neither replaces the other."
        elif name=="PRIMARY_CONDITIONS":
            v=value
        elif name in ("PLACIDUS","WHOLE_SIGN"):
            d=value["difference_from_regiomontanus"]
            v={**value,"judgment_status":value["judgment_status"],"ruler_changes":d["ruler_changes"],
                "occupied_house_changes":d["occupied_house_changes"],
                "support":{k:[compact_delta(r) for r in rows] for k,rows in d["support"].items()},
                "obstacles":{k:[compact_delta(r) for r in rows] for k,rows in d["obstacles"].items()}}
        elif name in ("LILLY","FRAWLEY"):
            v=value
        elif name=="PRIMARY_LUNAR_POINTS":
            v=value
        elif name=="TIMING":
            v=value
        else:v=value
        view["facts"][key]=v
    for section,rows in server.items():
        first=packet["sections"][section][0]
        v=view["facts"][first]
        if not isinstance(v,dict):raise ValueError("Invalid writer evidence")
        view["facts"][first]={**v,"server_rendered_"+section:[r["text"] for r in rows]}
    return plain(view)

# Astrology-specific factual language belongs to the deterministic renderer.
# This gate is intentionally conservative: no paraphrased chart coordinates.
TECHNICAL_RE=re.compile(r"\b(?:ов[еі]н|тельц|телець|близнюк|скорпіон|стрільц|стрілець|козор|водолі|риби|квадрат|трин|секстил|опозиц|орбіс|куспід|аплікац|сепарац|доміцил|рецепц|екзальтац|зодіак|лілл|фроул|плацид|регіомонтан|цілозн|цілосигн|placidus|whole\s+sign|regiomontanus)\w*",re.I)
# V5 R2: a thematic reference such as "у домі кар'єри" is a legitimate
# contextual explanation. Explicit numbered placements still belong to the
# server. Digits are independently rejected by the existing numeric gate.
HOUSE_WORD=r"(?:дім|дому|домі|домом|домів|доми|дома|будин\w*)"
HOUSE_ORDINAL=r"(?:перш|друг|трет|четверт|п['’]?ят|шост|сьом|восьм|дев['’]?ят|десят|одинадцят|дванадцят)\w*"
TECHNICAL_HOUSE_RE=re.compile(r"\b(?:"+HOUSE_ORDINAL+r"\s+"+HOUSE_WORD+r"|"+HOUSE_WORD+r"\s+(?:номер\s+)?"+HOUSE_ORDINAL+r")\b",re.I)

def writer_prompt(packet,correction=None):
    return unified.writer_prompt(packet,correction)


# HORAR_EVENT_PROSE_DIAGNOSTICS_V1
# Numeric text is not necessarily a numeric forecast. Allow only explicit
# small evidence counts, never numbers in client ANSWER or calendar claims.
_EVENT_COUNT_RE=re.compile(r"\b(?:[1-9]|1[0-2])\s+(?:свідчен\w*|ознак\w*|гілк\w*|гілок|систем\w*|розрахунк\w*|варіант\w*|частин\w*|умов\w*|підход\w*)\b",re.I)
_EVENT_FORECAST_RE=re.compile(r"\d\s*(?:[.,]\d+)?\s*(?:%|°|′|″|дн(?:і|ів|я|ем)|ден\w*|тиж\w*|місяц\w*|рок\w*|год\w*|хвил\w*|євро|грн|долар\w*|тис\w*)\b|\d\s*[%°′″]|\b(?:H|JD)\s*\d+\b|\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?\b",re.I)
def event_prose_tokens(section,t):
    for placeholder in ("Власне пояснення значення","Напишіть власний змістовний"):
        if placeholder in t:raise ValueError(section+": placeholder "+repr(placeholder))
    code=re.search(r"[A-Z]{3,}_[A-Z0-9_]+|PARAM:[A-Z0-9_:]+",t)
    if code:raise ValueError(section+": internal technical code "+repr(code.group(0)))
    bad=_EVENT_FORECAST_RE.search(t)
    if bad:raise ValueError(section+": numeric forecast or technical coordinate "+repr(bad.group(0)))
    # An explicit count is not timing, probability, or a new chart fact.
    # Its factual correctness still goes through mandatory model review.
    remaining=t if section in ("ANSWER","TIMING") else _EVENT_COUNT_RE.sub("",t)
    digit=re.search(r"\d",remaining)
    if digit:
        lo=max(0,digit.start()-25);hi=min(len(remaining),digit.end()+25)
        raise ValueError(section+": unsupported numeric expression "+repr(remaining[lo:hi]))

def validate(packet,raw):
    return unified.validate(packet,raw)

def review_prompt(packet,draft):
    # HORAR_STRUCTURED_REVIEW_V1
    return unified.review_prompt(packet,draft)


def validate_review(raw):
    if (not isinstance(raw,dict) or set(raw)!={"accepted","issues"} or type(raw["accepted"]) is not bool
        or not isinstance(raw["issues"],list) or any(type(x) is not str for x in raw["issues"])):
        raise ValueError("Expert reviewer schema")
    if raw["accepted"] is not True or raw["issues"]:
        raise ValueError("Expert grounding review rejected: "+"; ".join(raw["issues"])[:500])

def compact_payload(payload,packet):
    from .explanation import GroundedFact
    facts=tuple(GroundedFact(fact_id=i,category="PARAMETER",source="user_notes+analysis.doctrine_comparison.contextual_judgment_v78" if i==notes.FID else "analysis.doctrine_comparison.contextual_judgment_v78",
                    value={"authority":"source_scoped_descriptive_context" if i==notes.FID else "immutable_modern_archive","value":v}) for i,v in packet["facts"].items())
    # Do not let old top-level seven-planet judgment or traditional citations
    # contaminate the modern expert's primary evidence.
    return payload.model_copy(update={
        "decisive_evidence":facts,"qualifying_evidence":(),
        "final_judgment":{"status":packet["primary_status"],"model":"MODERN_10","symbolic_only":True},
        "perfection_of_matter":{},"house_resolution":{},"querent":None,"quesited":None,"moon":None,
        "proposition":None,"timing_answer":None,"timing_comparison":None,"timing_system_results":None,
        "certified_mechanisms":(),"direct_perfection":None,"translations":(),"collection":None,
        "reception_evidence":None,"condition_evidence":None,"moon_evidence":None,
        "unresolved_gates":(),"reason_codes":(),"doctrine_provenance":None,
        "limitations":("symbolic interpretation, not a factual prediction",),
    })

def interpret(completed,payload,provider,previous,*,fallback):
    analysis=completed.analysis.model_dump(mode="json")
    try:
        packet=build_packet(analysis)
    except (ValueError,TypeError,KeyError) as exc:
        result=fallback(completed,payload,None,previous)
        return {**result,"diagnostic":"Modern evidence packet: "+str(exc)[:400],"attempted_prose_contract":VERSION}
    if packet is None:return fallback(completed,payload,provider,previous)
    if provider is None:return fallback(completed,payload,None,previous)
    try:
        from .comparison_context_v71 import catalogue,sections_for
        server=fact_paragraphs(packet)
        model_packet=writer_view(packet,server)
        compact=compact_payload(payload,model_packet)
        review_history=[]
        writer_history=[]
        draft,review=unified.generate(packet,provider,compact,writer_history,review_history,validator=validate)
        writer_attempts=len(writer_history)
        rows=catalogue(payload)
        audit=sections_for(rows,[r["id"] for r in rows if r["required"]])
        for s in audit:s["authority"]="ARCHIVE_GROUNDED_SERVER"
        paragraphs=[]
        for r in draft["paragraphs"]:
            paragraphs.extend(server.get(r["section"],[]))
            paragraphs.append({"text":r["text"].strip(),"fact_ids":r["fact_ids"],"authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION"})
        paragraphs.append({"text":SCOPE_NOTE,"fact_ids":[PREFIX+"PRIMARY_JUDGMENT"],"authority":"ARCHIVE_GROUNDED_SERVER"})
        answer="\n\n".join(x["text"] for x in paragraphs)
        return {"version":"HORAR_EXPERT_PROSE_V24","mode":"AI_VALIDATED_PROSE",
            "prose_contract":VERSION,"structured_review_contract":structured_review.VERSION,"fact_rendering_contract":"SERVER_DISPOSITOR_V1","prose_scope_contract":"PROSE_SCOPE_V1","querent_term_contract":"QUERENT_TERM_V1","grounding_contract":"ROLE_DOMAIN_GROUNDING_V1","conflict_priority_contract":priority.VERSION,"complex_topics_contract":complex_topics.VERSION,"primary_status":packet["primary_status"],"client_answer":answer,
            "validation_scope":"STRUCTURAL_CITATION_CHECK_AND_MODEL_REVIEW_NOT_FORMAL_VERIFICATION",
            "narrative_authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION",
            "factual_authority":"ARCHIVE_GROUNDED_SERVER",
            "expert_evidence":packet,"expert_model_evidence":model_packet,"expert_draft":draft,"expert_review":review,
            "server_fact_paragraphs":server,
            "expert_review_history":review_history,"expert_writer_history":writer_history,"event_prose_validation_contract":"EVENT_PROSE_DIAGNOSTICS_V1","unified_expert_contract":unified.VERSION,"revision_count":writer_attempts-1,
            "sections":[{"id":"synthesis","title":"Відповідь клієнту",
                "authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION","paragraphs":paragraphs}],
            "technical_sections":audit,
            "cited_fact_ids":list(dict.fromkeys(i for s in [{"paragraphs":paragraphs}]+audit for p in s["paragraphs"] for i in p["fact_ids"]))}
    except Exception as exc:
        error=type(exc).__name__+": "+str(exc)[:600]
        logging.getLogger(__name__).warning("MODERN_EXPERT_PROSE_REJECTED %s",error)
        # At most one revision and second review; preserve deterministic fallback.
        result=fallback(completed,payload,None,previous)
        return {**result,"diagnostic":error,"attempted_prose_contract":VERSION,
                "attempted_grounding_contract":"ROLE_DOMAIN_GROUNDING_V1",
                "expert_rejected_review_history":locals().get("review_history",[]),"expert_writer_history":locals().get("writer_history",[]),"event_prose_validation_contract":"EVENT_PROSE_DIAGNOSTICS_V1","unified_expert_contract":unified.VERSION}


# HORAR_COMPLETION_V1: preserve the entire previously accepted Expert path.
from . import modern_completion_v1 as completion
_base_completion_build=build_packet
_base_completion_facts=fact_paragraphs
_base_completion_view=writer_view
_base_completion_writer=writer_prompt
_base_completion_review=review_prompt
_base_completion_validate=validate
_base_completion_interpret=interpret

def build_packet(analysis):
    p=_base_completion_build(analysis)
    if p is None:return None
    return completion.extend_packet(p,completion.build(analysis))

def fact_paragraphs(packet):
    return completion.extend_server(packet,_base_completion_facts(packet))

def writer_view(packet,server):
    return completion.extend_writer(packet,server,_base_completion_view(packet,server))

def writer_prompt(packet,correction=None):
    return unified.writer_prompt(packet,correction)

def review_prompt(packet,draft):
    return unified.review_prompt(packet,draft)

def validate(packet,raw):
    return completion.validate_geometry(packet,_base_completion_validate(packet,raw))

def interpret(completed,payload,provider,previous,*,fallback):
    from .modern_voc_gate import archived_gate,blocked_result
    a=completed.analysis.model_dump(mode="json")
    gate=archived_gate(a)
    if gate["blocked"]:return blocked_result(gate)
    v=(a.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}
    m=v.get("modern_primary") or {}
    if m.get("primary_model")=="MODERN_10":
        r=(m.get("systems") or {}).get("REGIOMONTANUS",{}).get("PRIMARY") or {}
        if v.get("complex") or not m.get("judgment") or r.get("intent")!="EVENT":
            try:c=completion.build(a)
            except (ValueError,TypeError,KeyError) as exc:
                logging.getLogger(__name__).warning("MODERN_COMPLETION_SCOPE_UNRESOLVED %s",str(exc)[:300])
                c={"scope":"UNRESOLVED","reason":str(exc)[:300],"systems":{},
                   "diagnostic_code":"MODERN_COMPLETION_EVIDENCE_ERROR",
                   "diagnostic_kind":"PROGRAM_ERROR"}
            return completion.scoped_interpret(completed,payload,provider,previous,coverage=c,compact_payload=compact_payload)
    result=_base_completion_interpret(completed,payload,provider,previous,fallback=fallback)
    if result.get("mode")=="AI_VALIDATED_PROSE" and completion.FID in (result.get("expert_evidence") or {}).get("facts",{}):
        result["completion_contract"]=completion.VERSION
        # The comparison sentence is exact server wording, not a model-
        # invented conclusion. Its draft still underwent mandatory review.
        c=result["expert_evidence"]["facts"][completion.FID]
        g=completion.geometry_statement(c)
        if g:
            for sec in result.get("sections",[]):
                for para in sec.get("paragraphs",[]):
                    if para.get("text")==g:para["authority"]="ARCHIVE_GROUNDED_SERVER"
    return result


# MODERN_RELATIONSHIP_CLIENT_V1
from . import modern_relationship_client_v1 as relationship_client
_previous_relationship_packet=build_packet
_previous_relationship_interpret=interpret
def build_packet(analysis):
    return relationship_client.add_client_section(_previous_relationship_packet(analysis),analysis)
def interpret(completed,payload,provider,previous,*,fallback):
    result=_previous_relationship_interpret(completed,payload,provider,previous,fallback=fallback)
    return relationship_client.present(result)

# HORAR_RUNTIME_EXPERT_SEMANTICS_V1
_build_packet_before_manual_v5 = build_packet
_writer_prompt_before_manual_v5 = writer_prompt
_review_prompt_before_manual_v5 = review_prompt
_interpret_before_manual_v5 = interpret

def _manual_primary_v5(analysis):
    v=(analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}
    return v.get("modern_primary") or {}

def _legacy_restricted_manual_v5(analysis):
    from .manual_semantic_context_v1 import restricted_codes
    m=_manual_primary_v5(analysis)
    return bool(m.get("manual_role_context") and m.get("judgment") is not None
                and restricted_codes(analysis.get("question")))

def build_packet(analysis):
    # Old archived event-mode medical reports are not rewritten or passed to
    # the event writer. Recalculation creates a separate descriptive result.
    if _legacy_restricted_manual_v5(analysis):return None
    packet=_build_packet_before_manual_v5(analysis)
    if packet is None:return None
    m=_manual_primary_v5(analysis)
    manual=m.get("manual_role_context")
    if manual:
        j=m.get("judgment") or {}
        if not (j.get("manual_context") is True and j.get("semantic_intent_verified") is False
                and j.get("event_prediction_certified") is False and j.get("terminal_authority") is False
                and j.get("real_event_date") is None):
            raise ValueError("Unexpected manual judgment authority")
        q=packet["facts"][PREFIX+"QUESTION"]
        q["manual_role_context"]=plain(manual)
        q["manual_semantic_context"]=plain(m.get("manual_semantic_context") or {})
        q["authority"]="OPERATOR_SELECTED_ROLES_SYMBOLIC_ONLY"
    return packet

def _manual_v5_instruction(packet):
    q=(packet.get("facts") or {}).get(PREFIX+"QUESTION") or {}
    if not q.get("manual_role_context"):return ""
    return ("\nOperator-selected houses are validated geometrical roles, NOT an AI-certified semantic proposition. "
            "Preserve the server-owned symbolic status and exact citations. Explain the actual role/contact evidence "
            "without inventing a partner's role, a real-world event, a guarantee, a medical outcome or a calendar date. "
            "Advisory semantic fields are context, not authority.")

def writer_prompt(packet,correction=None):
    return _writer_prompt_before_manual_v5(packet,correction)+_manual_v5_instruction(packet)

def review_prompt(packet,draft):
    return _review_prompt_before_manual_v5(packet,draft)+_manual_v5_instruction(packet)

def interpret(completed,payload,provider,previous,*,fallback):
    analysis=completed.analysis.model_dump(mode="json")
    if _legacy_restricted_manual_v5(analysis):
        r=fallback(completed,payload,None,previous)
        return {**r,"diagnostic":"Legacy manual restricted event archive: recalculate in descriptive mode.",
                "attempted_prose_contract":VERSION}
    return _interpret_before_manual_v5(completed,payload,provider,previous,fallback=fallback)

# HORAR_AI_AFFETICS_17_V1
from . import ai_affetics_17_v1 as _aff17
_aff17_build_packet_previous = build_packet
_aff17_writer_view_previous = writer_view
_aff17_writer_prompt_previous = writer_prompt
_aff17_review_prompt_previous = review_prompt
_aff17_validate_previous = validate
_aff17_compact_previous = compact_payload

def build_packet(analysis):
    return _aff17.add(_aff17_build_packet_previous(analysis),analysis)

def writer_view(packet,server):
    view=_aff17_writer_view_previous(packet,server)
    if _aff17.FID in packet["facts"]:
        # Explicit preservation through every older compact view.
        view["facts"][_aff17.FID]=plain(packet["facts"][_aff17.FID])
    return view

def writer_prompt(packet,correction=None):
    text=_aff17_writer_prompt_previous(packet,correction)
    return text+(_aff17.RULES if _aff17.FID in packet["facts"] else "")

def review_prompt(packet,draft):
    text=_aff17_review_prompt_previous(packet,draft)
    return text+(_aff17.RULES if _aff17.FID in packet["facts"] else "")

def validate(packet,raw):
    return _aff17.validate_point_section(packet,_aff17_validate_previous(packet,raw))

def compact_payload(payload,packet):
    result=_aff17_compact_previous(payload,packet)
    if _aff17.FID not in packet["facts"]:return result
    found=[f for f in (*result.decisive_evidence,*result.qualifying_evidence) if f.fact_id==_aff17.FID]
    if len(found)!=1 or found[0].value.get("value")!=packet["facts"][_aff17.FID]:
        raise ValueError("AFFETICS_17 dropped before provider")
    # Recomputed point values are not represented as immutable archived
    # positions: provenance is retained both here and per row.
    def rewrite(f):
        if f.fact_id!=_aff17.FID:return f
        return f.model_copy(update={"source":"archived_modern_chart+matched_epoch_point_display",
            "value":{"authority":"descriptive_affetics_no_outcome_authority","value":packet["facts"][_aff17.FID]}})
    return result.model_copy(update={"decisive_evidence":tuple(rewrite(f) for f in result.decisive_evidence),
        "qualifying_evidence":tuple(rewrite(f) for f in result.qualifying_evidence)})

# HORAR_NAMED_PARTNER_GEOMETRY_V1
_previous_named_partner_compact=compact_payload
def compact_payload(payload,packet):
    result=_previous_named_partner_compact(payload,packet)
    from . import named_partner_geometry_v1 as partner
    if partner.FID in packet.get("facts",{}):
        found=[f for f in (*result.decisive_evidence,*result.qualifying_evidence) if f.fact_id==partner.FID]
        if len(found)!=1 or found[0].value.get("value")!=packet["facts"][partner.FID]:
            raise ValueError("Named partner geometry lost before provider")
    return result

# HORAR_CONSULTATION_QUALITY_V8
_v8_previous_event_packet=build_packet
def build_packet(analysis):
    from . import modern_table_graph_consultation_v7 as v7
    # The ordinary event path must receive the same archived table factors
    # as the already integrated scoped path. No new calculation or scoring.
    return v7.enrich(_v8_previous_event_packet(analysis),analysis)

# HORAR_PARTICIPANT_COVERAGE_V9
_v9_previous_event_packet=build_packet
def build_packet(analysis):
    from . import modern_participant_coverage_v9 as v9
    return v9.build(_v9_previous_event_packet(analysis),analysis)

# HORAR_FINAL_CLIENT_SUMMARY_V10
_v10_previous_event_packet=build_packet
def build_packet(analysis):
    from . import modern_final_client_summary_v10 as v10
    return v10.extend_packet(_v10_previous_event_packet(analysis))

# HORAR_UNIVERSAL_ROLE_GRAPH_V1
_universal_previous_build_packet=build_packet
def build_packet(analysis):
    from . import modern_universal_role_graph_bridge_v1 as graph
    with graph.calculation_scope():
        return graph.enrich(_universal_previous_build_packet(analysis),analysis)

_universal_previous_interpret=interpret
def interpret(*args,**kwargs):
    from . import modern_universal_role_graph_bridge_v1 as graph
    with graph.calculation_scope():
        return _universal_previous_interpret(*args,**kwargs)

# HORAR_CLIENT_DELIVERY_V84
from . import client_delivery_v84 as _client_v84
_v84_previous_interpret=interpret
def interpret(completed,payload,provider,previous,*,fallback):
    result=_v84_previous_interpret(completed,payload,provider,previous,fallback=fallback)
    return _client_v84.separate_fallback(result,completed.primary_result)
