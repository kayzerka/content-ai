
"""V7: source-bound table factors and consultation presentation."""
import copy,re,json
from . import ai_affetics_17_v1 as aff
from . import modern_material_coverage_v1 as cov
VERSION="HORAR_TABLE_GRAPH_CONSULTATION_V7"
FID=aff.FID
KEYS=("domicile","exaltation","triplicity","term","face","detriment","fall")
MINOR=("triplicity","term","face")
EX={"Aries":"Sun","Taurus":"Moon","Cancer":"Jupiter","Virgo":"Mercury","Libra":"Saturn","Capricorn":"Mars","Pisces":"Venus"}
def enrich(packet,analysis):
    if packet is None or FID not in packet.get("facts",{}):return packet
    p=copy.deepcopy(packet)
    a=p["facts"][FID]
    if a.get("status") not in ("READY","PARTIAL") or not a.get("rows"):return p
    dc=analysis["doctrine_comparison"]
    view=dc["profile_evidence_v31"]["systems"]["REGIOMONTANUS"]
    native=view.get("native_affetics_v6")
    # Same immutable native packet as horarMAArchive, never a parallel scoring formula.
    # Older archives can lack the packet; without a matched preview their visible
    # table is unknown. Keep the separately computed engine context labelled,
    # never present that context as a visible table factor.
    if native is not None:
        if native.get("version")!="MODERN_10_AFFETICS_V6" or native.get("model")!="MODERN_10" or not aff.close(native.get("epoch_jd"),a["epoch_jd"]) or set(native.get("rows",{}))!=set(aff.PLANETS):
            raise ValueError("Native affetics archive identity mismatch")
    conditions=dc["contextual_judgment_v78"]["modern_primary"]["systems"]["REGIOMONTANUS"].get("PRIMARY",{}).get("conditions") or {}
    for row in a["rows"]:
        if row.get("kind")!="PLANET":continue
        planet=row["id"];n=native["rows"][planet] if native is not None else None
        if n is not None and (n.get("planet")!=planet or n.get("version")!="MODERN_10_AFFETICS_V6" or not aff.angle_close(n.get("longitude"),row["longitude"]) or not aff.close(n.get("speed_longitude"),row["speed_longitude"])):
            raise ValueError("Native affetics row mismatch: "+planet)
        refs={k:(n.get("rulers") or {}).get(k) if n is not None else None for k in KEYS}
        own=(n.get("own") or {}) if n is not None else {}
        known={k:own.get(k) if type(own.get(k)) is bool else None for k in KEYS}
        c=conditions.get(planet) or {}
        match=c.get("sign")==row["sign"] and c.get("occupied_house")==row["occupied_house"]
        row["table_v4_archived"]={"ruler_references":refs,"active_factors":known,
           "positive_factors":[k for k in KEYS if known[k] is True and k not in ("detriment","fall")],
           "negative_factors":[k for k in ("detriment","fall") if known[k] is True],
           "unknown_factors":[k for k in KEYS if known[k] is None],
           "traditional_reference_factors":list(MINOR),
           "availability":"ARCHIVED_NATIVE_V6" if n is not None else "UNAVAILABLE_WITHOUT_MATCHED_PREVIEW",
           "almuten":copy.deepcopy(n.get("almuten") or []) if n is not None else [],
           "motion_color":"RED" if row["speed_longitude"]<0 else "GREEN" if row["speed_longitude"]>0 else "NEUTRAL",
           "solar_distance_deg":c.get("solar_distance_deg") if match else None,
           "combustion_within_8_5_deg":c.get("combustion_within_8_5_deg") if match else None}
        # Never pass numeric scale weights as prose evidence. Keep the original
        # chart/technical report intact, but separate display facts in this copy.
        row["numerical_strength"]=None
    a["table_v4_projection"]={"source":"ARCHIVED_NATIVE_V6" if native is not None else "ARCHIVED_NATIVE_V6_MISSING",
        "sect":native.get("sect") if native is not None else None,"bars":"FACTOR_VISUALIZATION_NOT_INTEGRAL_STRENGTH","matched_preview_enrichment":"NOT_ASSUMED"}
    for k,ids in p["sections"].items():
        if k.startswith(("BRANCH_","ROLE_PAIR_")) or k in ("ARGUMENTS","PRIORITY","SYNTHESIS","ZODIAC","NAMED_PARTNER_CONTEXT","CONSULTATION_MOON","CLIENT_EXPLANATION"):
            if FID not in ids:ids.append(FID)
    return p
RULES="""
HORAR_TABLE_GRAPH_CONSULTATION_V7. Explain in Ukrainian as a live walkthrough:
«Давайте розберемо, як формується відповідь». Each section has one purpose.
Begin with the actual subject ruler and its occupied house; explain the
matter ruler and the reciprocal or nonreciprocal relationship; then other
required roles, Moon and material contacts where available; end in a clear
synthesis tied to the exact person, event and requested period. The order
adapts to actual roles, never to a memorized chart. Each explanation uses
fact → meaning in this question → contribution or limitation.
Use table_v4_archived.active_factors only for visible factor claims. For old archives with availability UNAVAILABLE_WITHOUT_MATCHED_PREVIEW do not claim that the table shows any essential dignity or bar. Separate native engine context may still be described as such, never as the visible table. TRUE
means active, FALSE inactive, NULL unknown. Ruler references are not own
dignities. Traditional T/t/f are display references, not MODERN_10 votes.
Green/red scales visualize factors, not integral strength. Never print
numeric dignity scores, +3 points, percentages of strength or bar lengths.
Use actual speed for D/R/S, not the dignity column D (detriment).
Only describe verified graph contacts supplied by the packet, distinguishing
geometric proximity, exact astronomical roots and admitted event contacts.
If graph evidence or same-epoch table data are missing, explicitly limit
the statement. No claim to have seen the UI or a screenshot.
No repeated lists, fixed technical reports or generic textbook definitions.
For CLIENT_EXPLANATION write independent concise natural Ukrainian: contrast
the actual material evidence (not «окремо й інакше») and answer exactly the
question within the adopted symbolic status and existing scope/length rules.
No medical prediction or claims of fertility, conception probability,
paternity or actual intentions. Keep JSON, fact IDs, immutable status and
review schema. Prioritize this style over earlier conflicting style rules,
never over factual, structural or scope constraints.
"""
REVIEW="""
HORAR_TABLE_GRAPH_CONSULTATION_V7 — independent grounding review: verify the concrete table factors against table_v4_archived,
not the sign-ruler names alone. Reject invented numeric strength, unknown
factors presented as active, traditional display factors as modern event
votes, unverified graph contacts and changed status. Accept natural
plain-language comparisons of supported symbolic links, without treating
them as medical probability. Reject vague client comparisons that omit
the actual distinction; do not require technical vocabulary in the client
answer. Preserve the existing review schema and independent factual review.
"""


# Accept exact aspect names and ordinary inflected Ukrainian forms.
# A generic "гармонійний аспект" is not a named trine.
ASPECT_LANGUAGE={
    "CONJUNCTION":r"з[’'ʼ‘]?єдн|кон[’'ʼ‘]?юнкц|сполуч",
    "SEXTILE":r"секстил",
    "SQUARE":r"квадрат|квадратур",
    "TRINE":r"трин|тригон",
    "OPPOSITION":r"опозиц",
}
def lunar_writer_contract(packet,correction,fixed):
    from . import modern_consultation_narrative_v1 as narrative
    f=packet.get("facts",{}).get(narrative.MOON)
    if not f or narrative.SECTION not in packet.get("sections",{}) or narrative.SECTION in fixed or narrative.SECTION in (correction or {}).get("preserved_sections",[]):
        return ""
    if f.get("contact_detail_status")!="VERIFIED_AT_MATCHED_ARCHIVE_EPOCH":
        return "\nCONSULTATION_MOON: verified contact identities unavailable; explicitly distinguish this limitation from absence of aspects."
    contacts=[{"planet":cov.NAMES[h["planet"]],"aspect":cov.ASPECTS[h["aspect"]]} for h in f["contacts"]]
    return ("\nMANDATORY CONSULTATION_MOON content: in the text of THIS row explicitly name the Moon, every listed planet "
      "and its exact aspect type, preserving the computed order and pairing. Do not substitute generic 'гармонійний аспект' "
      "or omit an aspect because it was mentioned in another row. Use normal Ukrainian inflection; "
      "a verified conjunction can be described as 'з’єднання' or 'з’єднається', a trine as 'трин' or 'тригон'. "
      "Use the supplied lunar course and solar distance/combustion state where established; no event prediction. "
      "These are actual native contacts, not an illustrative list: "+json.dumps(contacts,ensure_ascii=False))

def writer_contract(packet,correction,fixed):
    # Reassert the actual writer wire contract AFTER all narrative rules.
    # No prose, Markdown, reviewer schema, or alternative top-level envelope.
    preserved=set((correction or {}).get("preserved_sections",[]))
    expected={k:ids for k,ids in packet["sections"].items() if k not in fixed and k not in preserved}
    example={"primary_status":packet["primary_status"],"paragraphs":[{"section":k,"text":"Текст пояснення цього розділу українською мовою.","fact_ids":ids} for k,ids in expected.items()]}
    return ("\nFINAL WRITER JSON CONTRACT (not the reviewer): Return exactly ONE JSON object. "
      "Top-level keys must be exactly primary_status and paragraphs. primary_status is the unchanged value shown below. "
      "paragraphs is an array, not an object. Each row has exactly section, text, fact_ids. "
      "Generate every requested section exactly once, in the order shown, with all its required fact_ids. "
      "Do not return sections, verdict, issues, client_answer, headings, Markdown, or an outer wrapper. "
      "The consultation style and headings belong INSIDE the Ukrainian text where appropriate; the server builds the visual layout. "
      "Do not add fixed or previously accepted sections. Replace the illustrative text values with grounded original prose. "
      "If repairing a malformed answer, discard its invalid format and follow ONLY this exact response structure. "
      +lunar_writer_contract(packet,correction,fixed)+"\nExact response skeleton: "+json.dumps(example,ensure_ascii=False))
def check_writer_shape(packet,raw):
    if not isinstance(raw,dict):
        raise ValueError("Expert prose schema: expected JSON object, received "+type(raw).__name__)
    expected={"primary_status","paragraphs"}
    if set(raw)!=expected:
        raise ValueError("Expert prose schema: missing keys="+repr(sorted(expected-set(raw)))+"; unexpected keys="+repr(sorted(set(raw)-expected)))
    if raw["primary_status"]!=packet["primary_status"]:
        raise ValueError("Primary judgment changed")
    if not isinstance(raw["paragraphs"],list):
        raise ValueError("Expert prose schema: paragraphs must be an array")
    for i,row in enumerate(raw["paragraphs"]):
        if not isinstance(row,dict) or set(row)!={"section","text","fact_ids"}:
            raise ValueError("Expert prose schema: paragraph "+str(i)+" must have exactly section, text, fact_ids")
        if not isinstance(row["section"],str) or not isinstance(row["text"],str) or not isinstance(row["fact_ids"],list):
            raise ValueError("Expert prose schema: invalid field types at paragraph "+str(i))
    return raw

def check_text(packet,draft):
    for row in draft.get("paragraphs",[]):
        t=row.get("text","")
        # No numerical dignity score in generated consultation; real angles,
        # dates, speed and aspect offsets remain permissible.
        if re.search(r"(?i)(?:[+−-]\s*\d+(?:[.,]\d+)?\s*(?:бал\w*|point\w*)|\d+(?:[.,]\d+)?\s*бал\w*|бал\w*\s*[+:−-]?\s*\d+)",t):
            raise ValueError("V7: numerical dignity score is not a displayed factor")
    return draft
def project(result):
    if result.get("mode")!="AI_VALIDATED_PROSE" or result.get("expert_review")!={"accepted":True,"issues":[]}:return result
    p=result.get("expert_evidence") or {};d=result.get("expert_draft") or {}
    if not p.get("sections") or not d.get("paragraphs"):return result
    from . import modern_unified_expert_v1 as u
    fixed=set(u.fixed_rows(p))
    rows={r["section"]:r for r in d["paragraphs"]}
    if set(rows)!=set(p["sections"]):return result
    client=rows.get("CLIENT_EXPLANATION") or rows.get("ANSWER")
    if client is None:return result
    # Prefer the existing consultation projection (role-based headings);
    # otherwise retain every generated material row once, without raw report.
    existing=result.get("consultation_sections") or []
    bytext={r["text"]:r for k,r in rows.items() if k not in fixed and k not in ("CLIENT_EXPLANATION","ANSWER")}
    seen=set();sections=[]
    for s in existing:
        pars=[]
        for r in s.get("paragraphs",[]):
            t=r.get("text")
            if t in bytext and t not in seen:
                pars.append({"text":t,"fact_ids":list(bytext[t]["fact_ids"]),"authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION"});seen.add(t)
        if pars:sections.append({**s,"paragraphs":pars})
    # Explicitly retain all material generated rows not already selected.
    # Pure point inventory and alternate geometry are audit-only unless
    # the writer used them in a material argument.
    skip={"POINT_CONTEXT","GEOMETRY","AUTHORS"}
    titles={"ARGUMENTS":"Що показує таблиця та графік","PRIORITY":"Додаткові свідчення",
        "TIMING":"Що можна сказати про час","SYNTHESIS":"Який висновок можемо зробити?",
        "NAMED_PARTNER_CONTEXT":"Який висновок можемо зробити?",
        "CONSULTATION_MOON":"Дивимося на Місяць","ZODIAC":"Положення основних планет"}
    for k,r in rows.items():
        t=r["text"]
        if k in fixed or k in skip or k in ("CLIENT_EXPLANATION","ANSWER") or t in seen:continue
        seen.add(t)
        sections.append({"id":"v7_"+k.lower(),"title":titles.get(k,"Розбираємо свідчення карти"),
            "authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION",
            "paragraphs":[{"text":t,"fact_ids":list(r["fact_ids"]),"authority":"AI_REVIEWED_SYMBOLIC_INTERPRETATION"}]})
    if not sections:return result
    out=dict(result)
    out["audit_technical_expert_paragraphs"]=result.get("technical_expert_paragraphs",[])
    out["audit_server_fact_paragraphs"]=result.get("server_fact_paragraphs",{})
    out["consultation_sections"]=sections
    out["sections"]=sections
    out["technical_expert_paragraphs"]=[r for s in sections for r in s["paragraphs"]]
    out["consultation_text"]="\n\n".join(s["title"]+"\n"+"\n\n".join(r["text"] for r in s["paragraphs"]) for s in sections)
    out["consultation_presentation_contract"]=VERSION
    return out
