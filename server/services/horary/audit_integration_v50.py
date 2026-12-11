"""Diagnostic bridge. No changes to canonical judgment or timing."""
from horary_engine.question_target import StructuredQuestionTarget
from horary_engine.author_house_context import frawley_house_context
from horary_engine.significator_condition import evaluate_significator_essential_condition
from horary_engine.chart import PLANETS

def build(chart, request, house, author_result, matter=None):
    rows={p:evaluate_significator_essential_condition(chart,p).to_fact_dict() for p in PLANETS}
    if house.reference_house is None:
        target=StructuredQuestionTarget.radical(house.radical_house)
    else:
        target=StructuredQuestionTarget.turned(reference_house=house.reference_house,house=house.turned_house_number)
    perspective=request.subject_perspective
    confirmed=perspective is not None and perspective.accepted is True
    context=frawley_house_context(target=target,
        subject_house=getattr(perspective,"subject_base_house",None),
        subject_confirmed=confirmed,matter_code=matter if isinstance(matter,str) else None)
    # Preserve the existing author context rather than replacing its status.
    context["existing_author_status"]=author_result.get("status")
    context["existing_author_reason"]=author_result.get("reason")
    return {"contract":"AUDIT_INTEGRATION_V50","authority":"DIAGNOSTIC_ONLY",
            "essential":rows,"frawley_house_context":context,
            "judgment_changed":False,"timing_changed":False}
