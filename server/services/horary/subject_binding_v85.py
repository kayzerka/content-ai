
"""Manual third-person input guard. Never modifies an archived model."""
from .models import SubjectPerspective, ChartCalculationRequest
from horary_engine.subject_perspective import certified_subject_house,resolve_subject_base

class SubjectBindingError(ValueError):
    pass

def effective_subject_fields(payload):
    """ChartCalculationRequest quarantines semantic fields in metadata.
    Inherited SELF/UNRESOLVED/None are defaults, not user selections."""
    md=getattr(payload,"semantic_metadata",None) or {}
    mode=md.get("subject_mode",payload.subject_mode)
    perspective=md.get("questioner_perspective",payload.questioner_perspective)
    perspective=getattr(perspective,"value",perspective)
    raw=md.get("subject_perspective",payload.subject_perspective)
    if mode!="OTHER_PERSON":
        return mode,perspective,None
    try:
        form=SubjectPerspective.model_validate(raw) if raw is not None else None
    except (ValueError,TypeError) as exc:
        raise SubjectBindingError("Некоректна перспектива особи.") from exc
    return mode,perspective,form

def normalize_manual_subject(payload):
    if payload.house_selection_source not in ("MANUAL","AI_RECOMMENDED_MODIFIED"):
        return payload
    mode,perspective,form=effective_subject_fields(payload)
    if mode!="OTHER_PERSON":
        return payload
    if form is None or not form.explicit or not form.subject_name or not form.subject_name.strip():
        raise SubjectBindingError("Вкажіть особу, про яку поставлено питання.")
    expected={"CLIENT_IS_QUERENT":"CLIENT","ASTROLOGER_IS_QUERENT":"ASTROLOGER"}.get(perspective)
    if not expected or form.querent_role!=expected or form.questioner_perspective!=perspective:
        raise SubjectBindingError("Підтвердьте, хто поставив питання та про кого воно.")
    if form.relationship is None:
        raise SubjectBindingError("Вкажіть відношення особи до кверента.")
    try:
        base=resolve_subject_base(form.relationship,form.subject_base_house)
    except ValueError as exc:
        raise SubjectBindingError("Базовий дім суперечить визначеному відношенню.") from exc
    if base is None:
        raise SubjectBindingError("Явно виберіть базовий дім особи.")
    if payload.house is not None and payload.house.mode=="TURNED" and payload.house.reference_house!=base:
        raise SubjectBindingError("Базовий дім похідного розрахунку має збігатися з базовим домом особи.")
    if not form.accepted:
        if (form.subject_base_house is not None or certified_subject_house(form.relationship)!=base
                or form.reason!="BASE_HOUSE_NOT_SELECTED" or not form.perspective_resolved
                or form.source!="EXPLICIT_ASTROLOGER_SELECTION"):
            raise SubjectBindingError("Перспективу особи не підтверджено.")
        raw=form.model_dump(mode="json")
        raw.update(subject_base_house=base,base_house_source="RELATIONSHIP_POLICY",
                   accepted=True,reason="Базовий дім визначено за підтвердженим відношенням і політикою двигуна.")
        new_form=SubjectPerspective.model_validate(raw)
    else:
        new_form=form
    raw=payload.model_dump(mode="json")
    if isinstance(payload,ChartCalculationRequest):
        md=dict(raw.get("semantic_metadata") or {})
        md["subject_mode"]=mode
        md["questioner_perspective"]=perspective
        md["subject_perspective"]=new_form.model_dump(mode="json")
        hint=md.get("manual_semantic_advisory")
        if isinstance(hint,dict) and (hint.get("subject_house")!=base or hint.get("subject_mode")!=mode):
            md.pop("manual_semantic_advisory",None)
        raw["semantic_metadata"]=md
    else:
        raw["subject_perspective"]=new_form.model_dump(mode="json")
    try:
        result=type(payload).model_validate(raw)
        final_mode,final_perspective,final_form=effective_subject_fields(result)
        if (final_mode,final_perspective,final_form)!=(mode,perspective,new_form):
            raise SubjectBindingError("Перспектива втрачена під час серіалізації.")
        return result
    except ValueError as exc:
        raise SubjectBindingError("Неузгоджені дані особи або похідного дому.") from exc

