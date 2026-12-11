"""Narrow manual-house admission for explicit first-person childbearing topics.

Correct the unbound radical H1 default before chart calculation and persistence.
This is a topic/role correction, not a medical event or timing rule.
Never reinterpret old archived requests or accepted/modified recommendations.
"""
import re
import unicodedata

VERSION="MANUAL_CHILD_BEARING_HOUSE_V1"
AUDIT_KEY="manual_house_correction_v1"
# First person future conception, not current pregnancy diagnosis, delivery,
# another woman's pregnancy, treatment, or an arbitrary occurrence of a keyword.
_OWN_FUTURE=re.compile(
    r"^\s*чи\s+(?:(?:я\s+)?завагітнію(?:\s+я)?\b|"
    r"(?:я\s+)?буду(?:\s+я)?\s+вагітною\b|"
    r"настане\s+(?:у|в)\s+мене\s+вагітність\b|"
    r"(?:я\s+)?зможу(?:\s+я)?\s+завагітніти\b)",
    re.I,
)
_MULTIPLE=re.compile(r"\b(?:і|й|та|або|чи)\s+чи\b|[;\n]|\?\s*\S",re.I)

def _value(x):
    return getattr(x,"value",x)

def normalize(request):
    md=getattr(request,"semantic_metadata",None)
    if not isinstance(md,dict):return request
    if request.house_selection_source!="MANUAL" or request.house.mode!="RADICAL" or request.house.radical_house!=1:
        return request
    if request.house_recommendation_hash or request.house_assistant_version:return request
    if any(md.get(k) for k in ("house_assistant","manual_semantic_advisory",
            "semantic_contract_v75","subject_entity_v2","subject_entity_v2_1",
            "proposition","operator_subject_role","open_house_operator_confirmed")):
        return request
    if md.get("subject_mode")!="SELF":return request
    perspective=_value(md.get("questioner_perspective",request.questioner_perspective))
    if perspective not in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"):return request
    form=md.get("subject_perspective") or request.subject_perspective
    if form is not None:
        if hasattr(form,"model_dump"):form=form.model_dump(mode="json")
        if (not isinstance(form,dict) or not form.get("accepted") or not form.get("explicit")
            or form.get("relationship") is not None or form.get("subject_base_house") not in (None,1)
            or form.get("questioner_perspective")!=perspective):return request
        if form.get("subject_name") and form.get("querent_name") and form["subject_name"].casefold()!=form["querent_name"].casefold():return request
    text=unicodedata.normalize("NFKC",request.question).casefold().strip()
    if not _OWN_FUTURE.match(text) or _MULTIPLE.search(text):return request
    # A separately clarified question must not silently change the original
    # topic; any mismatch stays under the explicit operator selection.
    if request.clarified_question and request.clarified_question.strip()!=request.question.strip():return request
    from .manual_semantic_context_v1 import restricted_codes
    if set(restricted_codes(request.question))!={"PREGNANCY_STATUS"}:return request
    corrected=dict(md)
    corrected[AUDIT_KEY]={
        "version":VERSION,
        "source":"EXPLICIT_SELF_CHILDBEARING_TOPIC_POLICY",
        "requested_radical_house":1,
        "effective_radical_house":5,
        "subject_house":1,
        "relative_matter_house":5,
        "reason_uk":"Предмет запитання — майбутнє материнство. Вхідний H1 замінено на H5; H1 залишається домом суб’єкта.",
        "partner_role":"NOT_BOUND",
        "event_prediction_certified":False,
        "timing_authorized":False,
    }
    # Keep the original question, subject identity, event, horizon, selection
    # source and all other fields. The audit is descriptive provenance only.
    return request.model_copy(update={
        "house":request.house.model_copy(update={"radical_house":5}),
        "semantic_metadata":corrected,
    })
