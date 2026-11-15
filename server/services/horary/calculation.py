"""Chart-first execution boundary. Semantic metadata never authorizes doctrine."""
from datetime import timezone

from horary_engine.event import HoraryEvent
from horary_engine.chart import build_chart_from_event
from horary_engine.houses import resolve_radical_house, resolve_turned_house
from horary_engine.question_target import PropositionType

from .adapter import analyze
from .config import engine_identity
from .models import (
    ChartCalculationRequest, HoraryAnalysisRequest, HoraryAnalysisPayloadV1,
    CompletedAnalysis, SEMANTIC_INPUT_FIELDS, SubjectPerspective, QuestionerPerspective,
)
from .serialization import serialize_structure, analysis_sha256
from .house_assistant import (
    validate_subject_house, HouseAssistantError, QuestionTargetRecommendation,
    deterministic_recommendation, recommendation_hash,
)
from .financial_route_dispatch import dispatch_financial_route
from .subject_entity_v21 import SubjectEntityV21
from .subject_entity_v2 import classify_subject_entity


def _certified_death_semantic_bridge(request, metadata):
    """Reconcile a stale V2.1 shadow with a server-recomputed F33 result.

    The browser may carry the original classifier's unresolved V2.1 record
    alongside a completed house recommendation.  Only a complete, accepted
    F33 recommendation whose canonical hash and deterministic recomputation
    agree may replace that stale shadow.  No client status or house number is
    accepted as proof by itself.
    """
    raw_recommendation = metadata.get("house_assistant")
    if not isinstance(raw_recommendation, dict):
        return None
    if raw_recommendation.get("matter_role") != "DEATH_MATTER_OF_PERSON":
        return None
    if not any(str(ref).endswith("C154_F33_DERIVED_DEATH_HOUSE_V1") for ref in (raw_recommendation.get("doctrine_refs") or [])):
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified death-house provenance is missing.")
    if request.house_selection_source != "AI_RECOMMENDED_ACCEPTED":
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified house recommendation was not accepted.")
    try:
        supplied = QuestionTargetRecommendation.model_validate(raw_recommendation)
    except Exception as exc:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified house recommendation is invalid.") from exc
    if not request.house_recommendation_hash or request.house_recommendation_hash != supplied.recommendation_hash:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified house recommendation hash is missing or mismatched.")
    if recommendation_hash(supplied.model_copy(update={"recommendation_hash": None})) != request.house_recommendation_hash:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified house recommendation hash is invalid.")
    try:
        # The accepted recommendation is the server-authenticated semantic
        # continuation.  The browser may still submit its pre-clarification
        # form snapshot in request.subject_perspective; never let that stale
        # shadow override the hash-validated recommendation evidence.
        subject_perspective = supplied.subject_perspective or request.subject_perspective or SubjectPerspective.model_validate(
            metadata.get("subject_perspective")
        )
    except Exception as exc:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified subject ownership is incomplete.") from exc
    questioner_perspective = (
        supplied.questioner_perspective
        if supplied.questioner_perspective != "UNRESOLVED"
        else metadata.get("questioner_perspective", request.questioner_perspective)
    )
    if not subject_perspective.accepted or not subject_perspective.perspective_resolved:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified subject ownership is incomplete.")
    if subject_perspective.subject_name and subject_perspective.subject_name.casefold() not in request.question.casefold():
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified subject does not match the original question.")
    recomputed = deterministic_recommendation(
        request.question, metadata.get("proposition_type", request.proposition_type),
        questioner_perspective.value if hasattr(questioner_perspective, "value") else questioner_perspective,
        subject_perspective, metadata.get("subject_mode", request.subject_mode),
    )
    if recomputed is None or recomputed.matter_role != "DEATH_MATTER_OF_PERSON" or recomputed.house_source != "DERIVED":
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "F33 death-house recommendation cannot be recomputed.")
    recomputed = recomputed.model_copy(update={"recommendation_hash": recommendation_hash(recomputed)})
    for field in ("base_house", "turned_house", "resulting_radical_house", "proposition_type", "timing_intent", "subject_perspective"):
        if getattr(supplied, field) != getattr(recomputed, field):
            raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Certified semantic evidence conflicts with the current question.")
    entity = classify_subject_entity(
        request.question,
        questioner_role=questioner_perspective.value if hasattr(questioner_perspective, "value") else questioner_perspective,
        subject_mode="QUESTIONER" if subject_perspective.relationship is None else "OTHER_PERSON",
        subject_name=subject_perspective.subject_name,
        relationship=subject_perspective.relationship,
    )
    if entity.matter != "DEATH" or entity.semantic_status.value != "HOUSE_RECOMMENDATION_READY":
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Death semantic evidence is not ready.")
    return entity.model_dump(mode="json"), supplied, questioner_perspective


def calculate(request: ChartCalculationRequest):
    # Only validated astronomical inputs and canonical Engine house resolvers
    # participate here. Failure here remains an actual calculation failure.
    event = HoraryEvent.from_utc(
        utc_datetime=request.event.datetime.astimezone(timezone.utc),
        timezone_name=request.event.timezone, latitude=request.event.latitude,
        longitude=request.event.longitude, location_name=request.event.location_name,
    )
    chart = build_chart_from_event(event)
    house = (resolve_radical_house(request.house.radical_house)
             if request.house.mode == "RADICAL" else
             resolve_turned_house(request.house.reference_house, request.house.turned_house_number))
    metadata = dict(request.semantic_metadata)
    bridge_error = None
    try:
        bridge_entity = _certified_death_semantic_bridge(request, metadata)
    except HouseAssistantError as exc:
        bridge_entity = None
        bridge_error = exc.code
    if bridge_error:
        metadata["semantic_status"] = bridge_error
    if bridge_entity is not None:
        bridge_entity, bridge_recommendation, bridge_questioner = bridge_entity
        # Reconcile the request object used by the downstream validator too.
        # Otherwise validate_subject_house() would still inspect the stale
        # browser form snapshot even though the certified bridge succeeded.
        request = request.model_copy(update={
            "questioner_perspective": QuestionerPerspective(bridge_questioner),
            "subject_perspective": bridge_recommendation.subject_perspective,
        })
        metadata["questioner_perspective"] = bridge_questioner
        metadata["subject_perspective"] = bridge_recommendation.subject_perspective.model_dump(mode="json")
        metadata["subject_entity_v2"] = bridge_entity
        metadata.pop("subject_entity_v2_1", None)
        metadata["semantic_status"] = "HOUSE_RECOMMENDATION_READY"
    reason = None
    doctrine_status = "UNRESOLVED"
    proposition_supported = True
    statuses = [metadata.get("semantic_status")]
    for key in ("subject_entity_v2", "subject_entity_v2_1"):
        entity = metadata.get(key)
        if isinstance(entity, dict):
            statuses.append(entity.get("semantic_status"))
    ready_statuses = {"HOUSE_RECOMMENDATION_READY", "HOUSE_BINDING_READY", "SEMANTIC_STRUCTURE_READY"}
    if any(status is not None and (not isinstance(status, str) or status not in ready_statuses)
           for status in statuses):
        reason = "SEMANTIC_READINESS_UNRESOLVED"
    else:
        # C141: canonical financial routes bind typed semantics directly to
        # the frozen C135 kernel.  This branch is deliberately before the
        # generic PropositionType adapter, which has no route-specific
        # financial terminal contract.
        entity_data = metadata.get("subject_entity_v2_1")
        entity_route = entity_data.get("canonical_financial_route") if isinstance(entity_data, dict) else None
        if isinstance(entity_data, dict) and (entity_route in {"BORROWING", "BANK_LOAN", "REPAYMENT", "COMPANY_PAYMENT", "DEBT_REPAYMENT_CAPACITY"} or entity_data.get("matter") == "DEBT_REPAYMENT" or entity_data.get("proposition_type") in {"COMPANY_PAYMENT", "DEBT_REPAYMENT_CAPACITY"}):
            try:
                entity = SubjectEntityV21.model_validate(entity_data)
                financial = dispatch_financial_route(chart, entity)
            except (ValueError, TypeError) as exc:
                financial = {"terminal": {"outcome": "CANNOT_DETERMINE", "reason": str(exc)}}
            terminal = financial.get("terminal", {})
            kernel = terminal.get("kernel", {}) if isinstance(terminal, dict) else {}
            assessment = terminal.get("assessment", {}) if isinstance(terminal, dict) else {}
            authority = (kernel.get("authority", {}) if isinstance(kernel, dict) else {}) or (
                assessment.get("authority", {}) if isinstance(assessment, dict) else {}
            )
            terminal_status = (
                kernel.get("perfection_status") if isinstance(kernel, dict) else None
            ) or (
                assessment.get("assessment_state") if isinstance(assessment, dict) else None
            ) or "NOT_EVALUABLE"
            terminal_reason = (
                kernel.get("reason") if isinstance(kernel, dict) else None
            ) or (
                assessment.get("reason") if isinstance(assessment, dict) else None
            ) or "FINANCIAL_ROUTE_DISPATCH"
            payload = HoraryAnalysisPayloadV1(
                engine=engine_identity(), question=request.question,
                chart_calculation="SUCCESS", doctrine_status="EVALUATED",
                semantic_metadata=metadata, event=event.to_dict(),
                chart=serialize_structure(chart),
                house_resolution=serialize_structure(house),
                significators={"financial_obligation": authority},
                perfection={"status": terminal_status},
                perfection_summary={
                    "status": terminal_status,
                    "verified_mechanisms": kernel.get("verified_mechanisms", []) if isinstance(kernel, dict) else [],
                    "reason": terminal_reason,
                },
                capabilities={"significators": True, "perfection_analysis": True, "final_judgment": True, "outcome_timing": False},
                limitations=(),
                final_judgment=financial,
            )
            payload = _attach_house_comparison(payload, request, event, chart)
            return CompletedAnalysis(analysis=payload, analysis_sha256=analysis_sha256(payload))
        raw = request.model_dump(mode="json", exclude={"calculation_contract", "semantic_metadata"})
        raw.update({key: value for key, value in metadata.items()
                    if key in SEMANTIC_INPUT_FIELDS and key in HoraryAnalysisRequest.model_fields})
        if raw.get("proposition_type") is None:
            for key in ("subject_entity_v2_1", "subject_entity_v2"):
                entity = metadata.get(key)
                if isinstance(entity, dict) and entity.get("proposition_type") is not None:
                    raw["proposition_type"] = entity["proposition_type"]
                    break
        try:
            doctrine_request = HoraryAnalysisRequest.model_validate(raw)
            validate_subject_house(doctrine_request)
            # The generic analysis adapter requires this Engine-owned type.
            # Specialized/future propositions remain metadata, never coerced
            # into EVENT_OCCURRENCE or admitted through a growing whitelist.
            if (
                doctrine_request.proposition_type is not None
                and doctrine_request.proposition_type not in {"ARMED_CONTACT_BETWEEN_SIDES", "WAR_START", "WAR_END"}
            ):
                try:
                    PropositionType(doctrine_request.proposition_type)
                except ValueError:
                    # Public/multi-role semantic propositions remain metadata
                    # until their specialized final-judgment doctrine is
                    # certified. They must not prevent chart evidence from
                    # being calculated and rendered.
                    proposition_supported = False
                    doctrine_request = doctrine_request.model_copy(
                        update={"proposition_type": None}
                    )
        except (ValueError, HouseAssistantError):
            reason = "DOCTRINE_INPUT_UNRESOLVED"
        else:
            result = analyze(doctrine_request)
            if isinstance(result, CompletedAnalysis):
                payload = result.analysis.model_copy(update={
                    "chart_calculation": "SUCCESS",
                    "doctrine_status": "EVALUATED" if proposition_supported else "UNRESOLVED",
                    "semantic_metadata": metadata,
                })
                payload = HoraryAnalysisPayloadV1.model_validate_json(payload.model_dump_json())
                return CompletedAnalysis(analysis=payload, analysis_sha256=analysis_sha256(payload))
            reason = result.error.code
            doctrine_status = "ERROR" if result.status == "UNEXPECTED_ENGINE_FAILURE" else "UNRESOLVED"
    payload = HoraryAnalysisPayloadV1(
        engine=engine_identity(), question=request.question,
        chart_calculation="SUCCESS", doctrine_status=doctrine_status,
        semantic_metadata=metadata, event=event.to_dict(), chart=serialize_structure(chart),
        house_resolution=serialize_structure(house), significators={}, perfection={},
        perfection_summary={"status": "NOT_EVALUABLE", "verified_mechanisms": [], "reason": reason},
        capabilities={"significators": False, "perfection_analysis": False,
                      "final_judgment": False, "outcome_timing": False},
        limitations=(reason,),
    )
    payload = _attach_house_comparison(payload, request, event, chart)
    return CompletedAnalysis(analysis=payload, analysis_sha256=analysis_sha256(payload))


def _attach_house_comparison(payload, request, event, chart):
    # HORAR_THREE_HOUSE_BRIDGE_V1
    if not request.include_house_system_comparison:
        return payload
    from .house_system_bridge import compare_house_systems
    from horary_engine.question_target import StructuredQuestionTarget, PropositionType
    try:
        kind = PropositionType(request.proposition_type or "EVENT_OCCURRENCE")
    except ValueError:
        kind = PropositionType.EVENT_OCCURRENCE
    if request.house.mode == "RADICAL":
        target = StructuredQuestionTarget.radical(request.house.radical_house, proposition_type=kind)
    else:
        target = StructuredQuestionTarget.turned(
            reference_house=request.house.reference_house,
            house=request.house.turned_house_number, proposition_type=kind)
    comparison = compare_house_systems(event, target, primary_chart=chart)
    return HoraryAnalysisPayloadV1.model_validate_json(
        payload.model_copy(update={"house_system_comparison": comparison}).model_dump_json())
