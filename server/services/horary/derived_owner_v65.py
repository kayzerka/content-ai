"""Explicit subject ownership, no AI house authority.
HORAR_DERIVED_OWNER_V65. Scope: single-person matters, not directional payments.
"""
from horary_engine.subject_perspective import resolve_subject_base
from horary_engine.houses import resolve_turned_house

MARK="HORAR_DERIVED_OWNER_V65"

def explicit_other(request):
    form=request.subject_perspective
    return bool(request.subject_mode=="OTHER_PERSON" and form and form.explicit
                and form.subject_name and form.source=="EXPLICIT_ASTROLOGER_SELECTION")

def normalize_owner(request):
    """The form role is explicit operator evidence; only Engine resolves its base."""
    if not explicit_other(request):
        return request
    form=request.subject_perspective
    if form.querent_role=="UNRESOLVED" or form.questioner_perspective!=request.questioner_perspective:
        return request
    base=resolve_subject_base(form.relationship,form.subject_base_house)
    if base is None:
        return request
    from .models import SubjectPerspective
    resolved=SubjectPerspective.model_validate({
        **form.model_dump(),
        "subject_base_house":base,
        "base_house_source":form.base_house_source or ("EXPLICIT_BASE_HOUSE" if form.subject_base_house is not None else "RELATIONSHIP_POLICY"),
        "accepted":True,"perspective_resolved":True,
        "reason":"V65: explicit operator relationship/base; resolved by Horar Engine.",
    })
    return request.model_copy(update={"subject_perspective":resolved})

def operator_context(request):
    """Form identity and Engine-owned base houses are distinct facts.
    The AI classifies the matter and owner; it never reassigns these houses.
    """
    form=request.subject_perspective
    perspective=request.questioner_perspective
    role=form.querent_role if form else {
        "CLIENT_IS_QUERENT":"CLIENT","ASTROLOGER_IS_QUERENT":"ASTROLOGER"
    }.get(perspective,"UNRESOLVED")
    identity=bool(form and form.explicit and form.subject_name
                  and form.querent_role!="UNRESOLVED"
                  and form.questioner_perspective==perspective
                  and (form.perspective_resolved or form.accepted))
    return {
        "context_version":"HORAR_OPERATOR_CONTEXT_V65_1",
        "subject_mode":request.subject_mode,
        "questioner_perspective":perspective,
        "querent_role":role,
        "querent_name":form.querent_name if form else None,
        "querent_base_house":1 if role!="UNRESOLVED" else None,
        "astrologer_is_querent":role=="ASTROLOGER",
        "subject_name":form.subject_name if form else None,
        "subject_is_querent":request.subject_mode=="SELF",
        "relationship":form.relationship if form else None,
        "accepted_identity":identity,
        "subject_base_house":form.subject_base_house if form and form.accepted else None,
        "subject_base_confirmed":bool(form and form.accepted and form.subject_base_house is not None),
        "base_house_source":form.base_house_source if form and form.accepted else None,
        "known_subject_role":request.known_subject_role,
    }

def validate_graph_owner(graph,request):
    if not explicit_other(request):
        return None
    form=request.subject_perspective
    # Public ruler branch retains its independently certified explicit role.
    if request.known_subject_role in {"RULER","FOREIGN_RULER"} and graph.matter_code=="DEATH":
        return None
    if graph.subject_scope not in {"RELATED_PERSON","UNRELATED_PERSON"}:
        return "V65_MATTER_OWNER_CONFLICT"
    norm=lambda s:" ".join(s.casefold().split()) if s else ""
    if norm(graph.subject_label)!=norm(form.subject_name):
        return "V65_SUBJECT_IDENTITY_CONFLICT"
    if graph.subject_relationship not in {None,form.relationship} and not (
        graph.subject_relationship=="SIBLING" and form.relationship in {"BROTHER","SISTER"}
    ):
        return "V65_SUBJECT_RELATION_CONFLICT"
    # Leave an unresolved base to the existing graph resolver, which retains
    # special death/explicit-ruler metadata. The final guard still rejects
    # any ready single-person house without confirmed ownership.
    return None

def business_net_profit(graph,request,unresolved):
    """Explicit net profit of an owner's enterprise (H2 from career H10).
    Application policy; no independent Frawley event or timing certification.
    Source: Houlding, Temples of the Sky, second house (profit of business).
    """
    from .house_assistant import _result,validate_recommendation
    if graph.ambiguity or graph.event_kind in {"TRANSFER","SEND","UNKNOWN"}:
        return unresolved("V65_BUSINESS_NET_PROFIT_OWNER_UNRESOLVED")
    if explicit_other(request):
        base=request.subject_perspective.subject_base_house
        if not base:
            return unresolved("V65_SUBJECT_BASE_UNRESOLVED")
        rec=_result("DERIVED","PROFIT_OR_GAIN",graph.subject_label,"BUSINESS_NET_PROFIT",
                    [MARK,"BUSINESS_NET_PROFIT_H11"],
                    "Чистий прибуток підприємства: другий від десятого дому його власника.",
                    base=base,turned=11,timing_question=request.question,
                    doctrine_ref="APPLICATION_H11_BUSINESS_NET_PROFIT_HOULDING")
    elif request.subject_mode=="SELF" and graph.subject_scope=="SELF":
        rec=_result("RADICAL","PROFIT_OR_GAIN",graph.subject_label,"BUSINESS_NET_PROFIT",
                    [MARK,"BUSINESS_NET_PROFIT_H11"],
                    "Чистий прибуток власного підприємства: другий від десятого дому.",
                    radical=11,timing_question=request.question,
                    doctrine_ref="APPLICATION_H11_BUSINESS_NET_PROFIT_HOULDING")
    else:
        return unresolved("V65_BUSINESS_NET_PROFIT_OWNER_UNRESOLVED")
    return validate_recommendation(rec.model_copy(update={
        "subject_perspective":request.subject_perspective,
        "questioner_perspective":request.questioner_perspective,
        "clarification":None,"clarification_required":False,
    }))

def guard_recommendation(rec,request):
    """Never accept a single-target radical fallback for an explicitly other owner.
    No conversion of arbitrary radical houses: only validated semantic graph
    may select the relative matter. Preserve independent multi-role evidence.
    """
    if not explicit_other(request) or rec.structure_type=="MULTI_ROLE":
        return rec
    if request.known_subject_role in {"RULER","FOREIGN_RULER"} and rec.matter_role=="DEATH_MATTER_OF_PERSON":
        return rec
    form=request.subject_perspective
    if rec.house_source=="DERIVED" and form.accepted and rec.base_house==form.subject_base_house:
        canonical=resolve_turned_house(rec.base_house,rec.turned_house).radical_house
        if rec.resulting_radical_house==canonical:
            return rec.model_copy(update={"subject_perspective":form})
    if rec.house_source not in {"RADICAL","DERIVED"}:
        return rec.model_copy(update={"subject_perspective":form})
    from .house_assistant import _result,validate_recommendation
    blocked=_result("UNSUPPORTED",rec.proposition_type,form.subject_name,rec.matter_role,
                    [MARK,"V65_MATTER_OWNER_CONFLICT"],
                    "Автоматичне застосування зупинено: дім не відповідає підтвердженому власнику предмета.",
                    confidence="UNSUPPORTED",semantic_status="HOUSE_DOCTRINE_UNRESOLVED",
                    timing_question=request.question)
    return validate_recommendation(blocked.model_copy(update={
        "subject_perspective":form,"questioner_perspective":request.questioner_perspective,
        "clarification":None,"clarification_required":False,
    }))
