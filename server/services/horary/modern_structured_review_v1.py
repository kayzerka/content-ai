"""Strict structured semantic review for Expert V5. No automatic acceptance
of a rejected or malformed review. Preserve legacy accepted/issues projection
for the existing PDF client. This is model review, not formal factual proof.
"""
VERSION="STRUCTURED_GROUNDING_REVIEW_V1"
KINDS={"CONTRADICTION","UNSUPPORTED_CLAIM","OUTCOME_OVERRIDE","MISSING_REQUIRED_INTERPRETATION"}
def prompt(packet,draft):
    import json
    sample={"sections":[{"section":r["section"],"verdict":"PASS","issues":[]} for r in draft["paragraphs"]]}
    return (
        "HORAR_EXPERT_COMPACT_CONTRACT_V28\nHORAR_EXPERT_EVIDENCE_V1\n"
        "Review NEW Ukrainian symbolic interpretation only against the supplied immutable MODERN_10 evidence. The server already renders precise facts. "
        "Check each section independently. For a supported section return verdict PASS and an empty issues array. Do not write explanations of correct statements into issues. "
        "For a substantive error return verdict FAIL and one or more issues, each exactly {kind,quote,fact_ids,reason}. "
        "kind is CONTRADICTION, UNSUPPORTED_CLAIM, OUTCOME_OVERRIDE, or MISSING_REQUIRED_INTERPRETATION. quote must be a nonempty exact contiguous substring of that section's draft (not paraphrase or technical server text). "
        "fact_ids must be a nonempty array of exact IDs cited by that paragraph; reason must identify the precise conflict or missing support and required correction, not restate a correct assertion. For missing required interpretation quote the relevant inadequate sentence. "
        "Do not return a global accepted flag. The application derives acceptance only when EVERY section passes. "
        "SERVER_DISPOSITOR_V1: the server-rendered dispositor facts are authoritative, not review targets. Dispositor means the configured ruler of the sign occupied by the first planet; the ruler's own sign and occupied house do not change that relationship. Never recalculate or reject server facts. The writer is prohibited from restating named dispositor relationships and actual planet placement. Evaluate only the new symbolic prose; no new placement statement is needed. "
        "Distinguish governed role from actual occupied house: a planet representing career can occupy a resources house. Its sign modality can describe the symbolic career process without claiming it occupies the career house. "
        "Do not demand actual placement statements; verify the meaning of the cited role and symbolic context. Sign modality and element describe process, not intrinsic planet nature or actual psychology. Moon sign description is not an independent vote unless it is used to infer an outcome. "
        "Reject wrong planet, role, modality, element, disposition, unsupported dignity, fabricated contact, factual motives/emotions/identity, guaranteed result, actual dates, or altered primary status. Lack of mutual domicile does not prove no reception of any kind. Empty bounded direct search does not prove universal absence. "
        "In PRIORITY verify actual question-house node/Lilith variant agreement and scope; an unknown or out-of-house point is not evidence. Do not turn directional contacts into certified perfection. Strong-affetic exceptions require documented conditions. "
        "If COMPLEX_TOPICS is present, check chronology, deduplicated evidence, static malefic geometry, unresolved solar convention and antiscia. Station alone does not establish retrogradation. No arbitrary numerical vote, guaranteed solar result or actual hidden motive. "
        "PROSE_SCOPE_V1: the current question and immutable role facts are the only authority; do not use a career example to label a housing question. Generic aspect wording is allowed. The server owns exact planet roles and named contact pairs; the draft explains their significance without restating them in ARGUMENTS, GEOMETRY and PRIORITY (Moon course is allowed in PRIORITY). ZODIAC interprets sign qualities of named planets without repeating role labels. Reject any unsupported directional, capacity or outcome claim; never require a new named factual restatement. "
        "If alternatives are present, verify their own evidence and no promotion to primary. Missing historical author evaluation is not support or denial. No requirement to restate technical facts; ordinary Ukrainian synonyms are allowed. "
        "Return exact JSON schema shown below, every section once in given order. Replace PASS only where there is a specific substantive issue. No discussion or correct claims in issues. "
        "Example all-pass schema (not a suggested verdict): "+json.dumps(sample,ensure_ascii=False)+"\nDraft: "+json.dumps(draft,ensure_ascii=False))
def normalize(packet,draft,raw):
    if not isinstance(raw,dict) or set(raw)!={"sections"} or not isinstance(raw["sections"],list):
        raise ValueError("Structured review schema: expected sections")
    rows=draft["paragraphs"]
    if len(raw["sections"])!=len(rows):raise ValueError("Structured review missing section")
    errors=[]
    for expected,row in zip(rows,raw["sections"]):
        if not isinstance(row,dict) or set(row)!={"section","verdict","issues"} or row["section"]!=expected["section"]:
            raise ValueError("Structured review section identity")
        issues=row["issues"]
        if not isinstance(issues,list) or row["verdict"] not in ("PASS","FAIL") or (row["verdict"]=="PASS")!= (not issues):
            raise ValueError("Structured review verdict/issues contradiction")
        for issue in issues:
            if not isinstance(issue,dict) or set(issue)!={"kind","quote","fact_ids","reason"} or issue["kind"] not in KINDS:
                raise ValueError("Structured review issue schema")
            quote=issue["quote"];reason=issue["reason"];ids=issue["fact_ids"]
            if not isinstance(quote,str) or not quote.strip() or quote not in expected["text"]:
                raise ValueError("Structured review quote not in draft")
            if not isinstance(reason,str) or not reason.strip() or len(reason)>4096:
                raise ValueError("Structured review reason missing or too long")
            if not isinstance(ids,list) or not ids or any(type(i) is not str for i in ids) or len(set(ids))!=len(ids) or not set(ids)<=set(expected["fact_ids"]) or not set(ids)<=set(packet["facts"]):
                raise ValueError("Structured review fact citation not in paragraph")
            errors.append(expected["section"]+" | "+issue["kind"]+" | «"+quote+"» | "+reason)
    return {"accepted":not errors,"issues":errors}

# HORAR_AI_AFFETICS_17_V1
from . import ai_affetics_17_v1 as _aff17
_aff17_review_prompt_previous = prompt
def prompt(packet,draft):
    text=_aff17_review_prompt_previous(packet,draft)
    if _aff17.FID in packet.get("facts",{}):
        text += _aff17.RULES + "\nIn POINT_CONTEXT reject invented point testimony, a fabricated aspect or outcome, unknown values treated as facts, or missing treatment of the three named point families. Return the existing structured per-section verdict schema."
    return text

# HORAR_GRAPH_EXPERT_REVIEW_V16: preserve longer real rejection reasons; all structural checks unchanged.
