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
from .models import TimingIntent
from .house_assistant import (
    validate_subject_house, HouseAssistantError, QuestionTargetRecommendation,
    deterministic_recommendation, recommendation_hash,
)
from .financial_route_dispatch import dispatch_financial_route
from .subject_entity_v21 import SubjectEntityV21
from .subject_entity_v2 import classify_subject_entity



# HORAR_RESULT_PIPELINE_V1
def _explicit_ruler_calculation_bridge(request, metadata, supplied):
    """Recompute the existing operator-selected ruler doctrine at calculation."""
    import re
    from .house_assistant import apply_explicit_lilly_role
    role = metadata.get("operator_subject_role")
    if role not in {"RULER", "FOREIGN_RULER"}:
        return None
    def reject(message):
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", message)
    if supplied.subject_role != role or "LILLY_EXPLICIT_RULER_H10" not in supplied.reason_codes:
        reject("Explicit ruler role conflicts with recommendation.")
    try:
        form = SubjectPerspective.model_validate(metadata.get("subject_perspective"))
    except Exception as exc:
        raise HouseAssistantError("SEMANTIC_READINESS_UNRESOLVED", "Invalid explicit subject ownership.") from exc
    if (form.source != "EXPLICIT_ASTROLOGER_SELECTION" or not form.explicit
        or not form.perspective_resolved or not form.subject_name
        or form.relationship != "OTHER" or form.subject_base_house not in {None,10}
        or metadata.get("subject_mode") != "OTHER_PERSON"):
        reject("Explicit ruler identity is incomplete or conflicting.")
    if not re.search(r"(?<!\w)" + re.escape(form.subject_name.strip()) + r"(?!\w)", request.question, re.I):
        reject("Confirmed subject does not occur in question.")
    questioner = metadata.get("questioner_perspective")
    if questioner != form.questioner_perspective:
        reject("Questioner ownership conflicts with explicit subject.")
    entity = classify_subject_entity(request.question, questioner_role=questioner,
                                    subject_mode="OTHER_PERSON", subject_name=form.subject_name,
                                    relationship="OTHER")
    if entity.matter != "DEATH" or entity.semantic_status.value != "HOUSE_RECOMMENDATION_READY":
        reject("Original question does not identify this matter.")
    # Recompute the role contract using the existing canonical policy, not the
    # numbers received from the browser. The form confirms role, not prediction.
    baseline = deterministic_recommendation(request.question, None, questioner, form, "OTHER_PERSON")
    if baseline is None:
        reject("Existing role doctrine cannot be recomputed.")
    recomputed = apply_explicit_lilly_role(baseline, role)
    for field in ("base_house", "turned_house", "resulting_radical_house", "proposition_type"):
        if getattr(recomputed,field) != getattr(supplied,field):
            reject("Supplied house differs from canonical role policy.")
    if recomputed.house_source != "DERIVED" or request.house.mode != "TURNED" or (
        request.house.reference_house,request.house.turned_house_number) != (
        recomputed.base_house,recomputed.turned_house):
        reject("Calculation house conflicts with accepted ruler doctrine.")
    subject = SubjectPerspective.model_validate({
        **form.model_dump(mode="json"), "subject_base_house":recomputed.base_house,
        "base_house_source":"EXPLICIT_BASE_HOUSE","accepted":True,
        "reason":"Operator explicitly selected ruler role; existing Lilly role policy resolved its base.",
    })
    # The existing F50/F51/F53 evidence and admission rules remain untouched.
    accepted = supplied.model_copy(update={"subject_perspective":subject,
                                          "questioner_perspective":questioner})
    # HORAR_SOURCE_DOCTRINE_V12
    from .source_doctrine import ruler_house_plan
    from .house_assistant import classify_timing_intent
    plan=ruler_house_plan(role)
    metadata["proposition"]={
        "source_doctrine_plan":plan,
        "frawley_subject_role":role,
        "foreign_context_confirmed":role=="FOREIGN_RULER",
        "lilly_subject_base_house":plan["lilly"]["subject_house"],
        "lilly_event_house":plan["lilly"]["event_houses"][0],
    }
    metadata["proposition_type"] = recomputed.proposition_type
    metadata["timing_requested"] = classify_timing_intent(request.question)!="NONE"
    metadata["timing_intent"] = classify_timing_intent(request.question)
    return entity.model_dump(mode="json"), accepted, questioner



def _reconcile_graph_relative(request, metadata):
    """Repair only a default H1 form shadow when explicit kinship matches existing policy."""
    from .house_assistant import question_subject_perspective
    from .subject_entity_v2 import resolve_house_doctrine_v2
    raw = metadata.get("house_assistant")
    if not isinstance(raw,dict) or raw.get("house_source")!="DERIVED":
        return
    if "HORAR_SEMANTIC_QUESTION_GRAPH_V3" not in (raw.get("reason_codes") or []):
        return
    if raw.get("matter_role")=="DEATH_MATTER_OF_PERSON":
        return
    if request.house_selection_source!="AI_RECOMMENDED_ACCEPTED" or request.house.mode!="TURNED":
        return
    previous=metadata.get("subject_perspective")
    if previous is not None:
        form=SubjectPerspective.model_validate(previous)
        if form.source!="QUESTIONER_PERSPECTIVE" or form.relationship is not None or form.subject_base_house!=1:
            return
    if metadata.get("subject_mode","SELF")!="SELF":
        return
    supplied=QuestionTargetRecommendation.model_validate(raw)
    if not request.house_recommendation_hash or request.house_recommendation_hash!=supplied.recommendation_hash:
        return
    if recommendation_hash(supplied.model_copy(update={"recommendation_hash":None}))!=supplied.recommendation_hash:
        return
    questioner=metadata.get("questioner_perspective","UNRESOLVED")
    subject=question_subject_perspective(request.question,questioner)
    if subject is None or not subject.accepted or subject.relationship not in {"SPOUSE","CHILD"}:
        return
    entity=classify_subject_entity(request.question,questioner_role=questioner,subject_mode="OTHER_PERSON",
        subject_name=subject.subject_name,relationship=subject.relationship)
    policy=resolve_house_doctrine_v2(entity,base_house=subject.subject_base_house)
    expected=(policy.base_house,policy.derived_house_number,policy.resulting_radical_house)
    if policy.status.value!="HOUSE_RECOMMENDATION_READY" or expected!=(supplied.base_house,supplied.turned_house,supplied.resulting_radical_house):
        return
    if expected[:2]!=(request.house.reference_house,request.house.turned_house_number):
        return
    metadata["subject_perspective"]=subject.model_dump(mode="json")
    metadata["subject_mode"]="OTHER_PERSON"
    metadata["subject_entity_v2"]=entity.model_copy(update={"proposition_type":supplied.proposition_type}).model_dump(mode="json")
    metadata["semantic_status"]="HOUSE_RECOMMENDATION_READY"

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
    explicit_ruler = _explicit_ruler_calculation_bridge(request, metadata, supplied)
    if explicit_ruler is not None:
        return explicit_ruler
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
    # HORAR_BENEFIT_HARM_MOMENT_V1
    from .chart_moment_v1 import moment_packet
    metadata['chart_moment_v1']=moment_packet(request)
    _reconcile_graph_relative(request, metadata)
    from .semantic_contract_v75 import contract as semantic_contract_v75, symbolic_payload, context as v75_context
    v75 = semantic_contract_v75(request, metadata, house)
    if v75 is not None:
        metadata["semantic_contract_v75"] = v75
        # A manual house override may carry a verified question intent while
        # deliberately withholding terminal event authority.  Let the native
        # MODERN_10/contact path consume that scoped contract; only unresolved
        # or non-event contracts take the symbolic short circuit.
        if v75["status"] != "BOUND_SINGLE_TARGET" and v75["status"] != "MANUAL_EVENT_CONTACT_ONLY":
            return symbolic_payload(request, metadata, event, chart, house, v75)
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
    # An explicit manual selection authorizes mathematical diagnostics,
    # never a certified event interpretation or date.
    advisory = _open_house_diagnostic(request, metadata, chart, house)
    if advisory is not None:
        payload = HoraryAnalysisPayloadV1(
            engine=engine_identity(), question=request.question,
            chart_calculation="SUCCESS", doctrine_status="UNRESOLVED",
            semantic_metadata={**metadata, "open_house_diagnostic": advisory},
            event=event.to_dict(), chart=serialize_structure(chart),
            house_resolution=serialize_structure(house),
            timing_intent=TimingIntent(advisory["timing_intent"]),
            timing_requested=advisory["timing_intent"] != "NONE",
            timing_answer={"status": "TIMING_NOT_REQUESTED" if advisory["timing_intent"] == "NONE" else "TIMING_NOT_ELIGIBLE",
                           "intent": advisory["timing_intent"], "reason": "EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED"},
            significators=advisory.get("actual_significators") or {},
            doctrine_comparison={"status": "OPERATOR_ADVISORY_ONLY",
                                 "context_evidence": advisory["context_evidence"]},
            perfection={},
            perfection_summary={
                "status": "NOT_EVALUABLE", "verified_mechanisms": [],
                "reason": "EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",
            },
            capabilities={"significators": bool(advisory.get("actual_significators")),
                          "perfection_analysis": False, "final_judgment": False,
                          "outcome_timing": False},
            limitations=("EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",),
        )
        payload = _attach_house_comparison(payload, request, event, chart)
        return CompletedAnalysis(analysis=payload, analysis_sha256=analysis_sha256(payload))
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
            # HORAR_SEMANTIC_CONTRACT_V75: retain the recomputed single-target
            # proposition through the legacy adapter; isolate this invocation.
            if v75 is not None:
                doctrine_request = doctrine_request.model_copy(update={"proposition_type":v75["proposition"]})
            with v75_context(v75):
                result = analyze(doctrine_request)
            if (v75 is not None and isinstance(result, CompletedAnalysis)
                    and result.analysis.proposition_type != v75["proposition"]):
                conflict = {**v75, "status":"LEGACY_PROPOSITION_CONFLICT",
                            "observed_proposition":result.analysis.proposition_type}
                metadata["semantic_contract_v75"] = conflict
                return symbolic_payload(request, metadata, event, chart, house, conflict)
            if isinstance(result, CompletedAnalysis):
                payload = result.analysis.model_copy(update={
                    "chart_calculation": "SUCCESS",
                    "doctrine_status": "EVALUATED" if proposition_supported else "UNRESOLVED",
                    "semantic_metadata": metadata,
                })
                # HORAR_SHARED_RULER_V77: the accepted self-event can also
                # have two roles carried by one classical cusp ruler.
                from .shared_ruler_bridge_v77 import build_shared
                shared_v77=build_shared(chart,v75,request.include_doctrine_comparison,payload.significators)
                if shared_v77 is not None:
                    payload=payload.model_copy(update={"doctrine_comparison":{
                        **(payload.doctrine_comparison or {}),"shared_ruler_v77":shared_v77}})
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


def _open_house_diagnostic(request, metadata, chart, house):
    """Manual hypothesis only; do not promote client metadata to doctrine."""
    raw = metadata.get("house_assistant")
    if (request.house_selection_source != "MANUAL"
        or not isinstance(raw, dict)
        or raw.get("house_source") != "UNSUPPORTED"
        or raw.get("semantic_status") != "HOUSE_DOCTRINE_UNRESOLVED"
        or metadata.get("open_house_operator_confirmed") is not True):
        return None
    try:
        rec = QuestionTargetRecommendation.model_validate(raw)
        if (rec.recommendation_hash != request.house_recommendation_hash
            or recommendation_hash(rec.model_copy(update={"recommendation_hash": None})) != rec.recommendation_hash
            or "OPEN_HOUSE_ADVISORY_V1" not in rec.reason_codes
            or rec.role_bindings or rec.evidence_role_bindings or rec.supporting_role_bindings):
            return None
        if rec.semantic_graph is not None and rec.semantic_graph.get("source_question") != request.question:
            return None
        proposals = [p for p in rec.alternatives if p.get("id") == "OPEN_HOUSE_ADVISORY_V1"
                     and p.get("status") == "ADVISORY_NOT_CERTIFIED"]
        if len(proposals) != 1:
            return None
        p = proposals[0]
        if p.get("resulting_radical_house") != house.radical_house:
            return None
        if p.get("composition") is not None:
            from .house_composer import compose_house_path
            composition = p["composition"]
            if not isinstance(composition,dict) or composition != compose_house_path(
                p.get("base_house") or 1, composition.get("steps") or []):
                return None
            if composition["resulting_radical_house"] != house.radical_house:
                return None
            if request.house.mode == "TURNED" and composition["equivalent_relative_house"] != request.house.turned_house_number:
                return None
        if request.house.mode == "TURNED":
            form = SubjectPerspective.model_validate(metadata.get("subject_perspective"))
            if (not form.accepted or not form.explicit
                or p.get("house_source") != "DERIVED"
                or form.subject_base_house != request.house.reference_house
                or p.get("base_house") != request.house.reference_house
                or p.get("turned_house") != request.house.turned_house_number):
                return None
            base = form.subject_base_house
        else:
            if p.get("house_source") != "RADICAL" or p.get("radical_house") != house.radical_house:
                return None
            base = 1
        from .adapter import _c154_f57_doctrine_engine_context
        from .context_evidence import context_report
        composition = p.get("composition") or {}
        trace = composition.get("trace") or []
        owner = trace[-1]["base_house"] if trace else base
        advisory = _c154_f57_doctrine_engine_context(
            chart, doctrine="OPERATOR_ADVISORY", subject_house=owner,
            event_house=house.radical_house,
            reason="EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",
        )
        generic = _c154_f57_doctrine_engine_context(
            chart, doctrine="GENERIC_QUERY", subject_house=1,
            event_house=house.radical_house,
            reason="QUERENT_DIAGNOSTIC_NOT_SUBJECT_JUDGMENT",
        )
        # Never relabel the subject of a turned house as the radical querent.
        actual = dict(generic.get("significators") or {})
        subject_context = (_c154_f57_doctrine_engine_context(
            chart, doctrine="OPERATOR_SUBJECT", subject_house=base,
            event_house=house.radical_house, reason="NAMED_SUBJECT_DIAGNOSTIC_ONLY")
            if owner != base else advisory)
        pair = subject_context.get("significators") or {}
        if base != 1 and actual and pair:
            actual["named_person_ownership"] = {
                "querent": actual.get("querent"),
                "named_person": pair.get("querent"),
                "event_house": pair.get("quesited"),
                "ownership_status": "DISTINCT_HOUSE_OWNERSHIP",
                "source": "OPERATOR_CONFIRMED_ADVISORY",
                "perfection_pair_certified": False,
            }
        if owner != base and (advisory.get("significators") or {}).get("querent"):
            actual["matter_owner"] = advisory["significators"]["querent"]
        advisory["actual_significators"] = actual
        advisory["timing_intent"] = rec.timing_intent
        advisory["original_subject_house"] = base
        advisory["matter_owner_house"] = owner
        contexts = {"operator_advisory": advisory}
        if owner != base:
            contexts["operator_subject"] = subject_context
        advisory["context_evidence"] = context_report(serialize_structure(chart), contexts, generic)
        return advisory
    except (ValueError, TypeError, KeyError):
        return None

# HORAR_CONTEXTUAL_JUDGMENT_V78
_calculate_before_v78=calculate
def calculate(request):
    from .contextual_bridge_v78 import attach
    return attach(request,_calculate_before_v78(request))

# HORAR_MANUAL_CHILD_BEARING_HOUSE_V1
_calculate_before_childbearing_house_v1=calculate
def calculate(request):
    from .manual_childbearing_house_v1 import normalize
    return _calculate_before_childbearing_house_v1(normalize(request))


# HORAR_HISTORICAL_MEDICAL_ROLE_FORM_V3
_before_historical_role_calculate_v3 = calculate
def calculate(request):
    from .historical_medical_role_form_v3 import validate,complete
    selected=validate(request)
    if selected is None:return _before_historical_role_calculate_v3(request)
    # Force the existing unresolved, restricted semantic route. Do not
    # permit inherited generic proposition defaults to select a legacy verdict.
    md=dict(request.semantic_metadata)
    md["semantic_status"]="HOUSE_DOCTRINE_UNRESOLVED"
    request=request.model_copy(update={"semantic_metadata":md})
    result=_before_historical_role_calculate_v3(request)
    return complete(result,request)


# HORAR_DYNAMIC_EVIDENCE_V22
_v22_previous_calculate=calculate
def calculate(request):
    from .modern_universal_role_graph_bridge_v1 import calculation_scope
    from .modern_dynamic_evidence_bridge_v1 import attach
    # Share the existing physical inventory with canonical V3 when it
    # was already calculated at the same epoch.
    with calculation_scope():
        return attach(_v22_previous_calculate(request))

# HORAR_NATIVE_VISUAL_V8
_visual_v8_previous_calculate=calculate
def calculate(request):
    from .native_visual_v8 import attach
    return attach(_visual_v8_previous_calculate(request))
