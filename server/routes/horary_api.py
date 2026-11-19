"""Internal-only deterministic API. External exposure requires access control."""

import logging
import os
import dataclasses
from datetime import datetime, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from services.horary.house_semantics_v2 import configured_semantic_provider, SemanticProviderError, SemanticIntent, certified_semantic_house
from services.horary.config import HorarySettings
from services.horary.access import configure_access, secure_headers
from services.horary.models import CompletedAnalysis, HoraryAnalysisRequest, ChartCalculationRequest
from services.horary.repository import (
    HoraryRepository, PersistenceFailure, StoredAnalysisIntegrityFailure,
)
from services.horary.worker import (
    HoraryWorker, CapacityExhausted, CalculationTimeout, WorkerFailure,
)
from services.horary.explanation import (
    ExplanationError, HORARY_EXPLANATION_SYSTEM_PROMPT, explanation_provider_prompt,
    build_grounding_payload, build_user_result, configured_explanation_provider, create_record,
    validate_provider_response, deterministic_safe_summary,
)
from services.horary.house_assistant import (
    HOUSE_ASSISTANT_SYSTEM_PROMPT, HouseAssistantError, HouseAssistantRequest,
    QuestionTargetRecommendation, configured_house_assistant_provider,
    deterministic_recommendation, validate_recommendation, classify_timing_intent, validate_subject_house,
    classify_event_semantics, question_subject_perspective, validate_provider_recommendation,
    rejected_provider_recommendation, recommendation_from_subject_entity,
    recommendation_from_subject_entity_v21,
    attach_dual_doctrine_recommendations,
    apply_explicit_lilly_role,
)
from services.horary.subject_entity_v2 import classify_subject_entity
from services.horary.subject_entity_v21 import classify_subject_entity_v21, looks_multi_entity_question
from services.horary import clarification as house_clarification
from horary_engine.case_database import CaseDatabase
from services.horary.location import LocationResolutionError, LocationResolver
from services.horary.timing_evidence import build_timing_evidence
from services.horary.matter_identity import resolve_exam_pass_identity

logger = logging.getLogger(__name__)


def _server_now() -> datetime:
    return datetime.now(timezone.utc)


def _capture_chart_moment(payload: HoraryAnalysisRequest) -> HoraryAnalysisRequest:
    """Resolve SERVER_NOW once and carry the same instant through the engine."""
    if payload.chart_time_source != "SERVER_NOW":
        return payload
    instant = _server_now().astimezone(ZoneInfo(payload.event.timezone))
    event = payload.event.model_copy(update={"datetime": instant})
    return payload.model_copy(update={"event": event, "question_understood_at": instant})


def error_response(http_status, code, stage, message, *, status="ERROR", candidate=None):
    return JSONResponse(status_code=http_status, content={
        "status": status, "code": code, "stage": stage,
        "engine_candidate_status": candidate, "message": message,
    })


class HoraryRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handle(request):
            # Lifecycle unavailability has precedence over operator access.
            # A disabled/uninitialized Horary service must preserve the
            # established HORAR_SERVICE_UNAVAILABLE contract.
            worker = getattr(request.app.state, "horary_worker", None)
            repository = getattr(request.app.state, "horary_repository", None)
            if worker is None or repository is None:
                return secure_headers(unavailable())

            try:
                return secure_headers(await original(request))
            except RequestValidationError as exc:
                # C42.47J.4 TEMPORARY LOCAL DIAGNOSTIC.
                # Keep the public API response unchanged; expose structured
                # validation diagnostics only in the local server log.
                logger.error(
                    "C42.47J.4 REQUEST VALIDATION ERROR: %s",
                    exc.errors(),
                )
                return error_response(422, "REQUEST_VALIDATION_ERROR", "request",
                                      "Request does not satisfy the horary contract.")
            except Exception:
                logger.exception("Unhandled horary API failure")
                return error_response(500, "HORAR_UNEXPECTED_ENGINE_FAILURE", "api",
                                      "Horary analysis failed.", status="UNEXPECTED_ENGINE_FAILURE")

        return handle


router = APIRouter(prefix="/api/horary", tags=["horary"], route_class=HoraryRoute)


def _review_at(payload: HoraryAnalysisRequest) -> str | None:
    """Derive only an explicit-horizon review moment; never a prediction."""
    if payload.horizon_mode == "DEADLINE" and payload.horizon_deadline is not None:
        return payload.horizon_deadline.isoformat()
    if payload.horizon_mode != "RELATIVE" or payload.horizon_amount is None or payload.horizon_unit is None:
        return None
    factors = {"MINUTE": "minutes", "HOUR": "hours", "DAY": "days", "WEEK": "weeks"}
    keyword = factors.get(payload.horizon_unit)
    if keyword is None:
        return None
    return (payload.question_understood_at + timedelta(**{keyword: payload.horizon_amount})).isoformat() \
        if payload.question_understood_at is not None else None


async def start_horary(app, settings: HorarySettings | None = None):
    """Explicit startup; absent configuration leaves only this feature disabled."""
    if getattr(app.state, "horary_worker", None) is not None:
        raise RuntimeError("Horary resources already started")
    configure_access(app)
    app.state.horary_worker = None
    app.state.horary_repository = None
    app.state.case_database = None
    app.state.location_resolver = None
    app.state.horary_explanation_provider = configured_explanation_provider()
    app.state.horary_house_assistant_provider = configured_house_assistant_provider()
    app.state.horary_semantic_provider_v2 = configured_semantic_provider()
    if settings is None:
        if not os.environ.get("HORARY_DB_PATH"):
            logger.warning("Horary disabled: HORARY_DB_PATH is unset; external exposure blocked")
            return
        settings = HorarySettings.from_env()
    repository = HoraryRepository(settings.db_path)
    await run_in_threadpool(repository.initialize)
    app.state.horary_repository = repository
    app.state.case_database = CaseDatabase(settings.db_path)
    app.state.location_resolver = LocationResolver(settings.location_cache_path)
    app.state.horary_worker = HoraryWorker(settings)


async def stop_horary(app):
    worker = getattr(app.state, "horary_worker", None)
    if worker is not None:
        await worker.shutdown()
    app.state.horary_worker = None
    app.state.horary_repository = None
    case_database = getattr(app.state, "case_database", None)
    if case_database is not None:
        case_database.close()
    app.state.case_database = None
    app.state.location_resolver = None
    app.state.horary_explanation_provider = None
    app.state.horary_house_assistant_provider = None
    app.state.horary_semantic_provider_v2 = None


def unavailable():
    return error_response(503, "HORAR_SERVICE_UNAVAILABLE", "lifecycle",
                          "Horary service is not initialized.")


@router.post("/analyze", response_model=CompletedAnalysis)
async def analyze(payload: HoraryAnalysisRequest, request: Request):
    worker = getattr(request.app.state, "horary_worker", None)
    repository = getattr(request.app.state, "horary_repository", None)
    if worker is None or repository is None:
        return unavailable()
    try:
        validate_subject_house(payload)
    except HouseAssistantError as exc:
        return error_response(422, exc.code, "subject_perspective", exc.message)
    payload = _capture_chart_moment(payload)
    try:
        result = await worker.execute(payload)
    except CapacityExhausted:
        return error_response(503, "HORAR_CAPACITY_EXHAUSTED", "execution",
                              "Horary calculation capacity is exhausted.")
    except CalculationTimeout:
        return error_response(504, "HORAR_CALCULATION_TIMEOUT", "execution",
                              "Horary calculation exceeded its time limit.")
    except WorkerFailure:
        logger.exception("Horary worker failure")
        return error_response(500, "HORAR_UNEXPECTED_ENGINE_FAILURE", "execution",
                              "Horary calculation failed.", status="UNEXPECTED_ENGINE_FAILURE")
    if result.status == "KNOWN_UNSUPPORTED_ENGINE_STATE":
        return error_response(
            422, "HORAR_PIPELINE_UNSUPPORTED_CANDIDATE_STATE", "perfection",
            "The engine pipeline cannot evaluate this candidate state.",
            status=result.status, candidate=result.error.engine_candidate_status,
        )
    if result.status == "UNEXPECTED_ENGINE_FAILURE":
        logger.error("Horary engine failure: %s", result.error.model_dump())
        return error_response(500, "HORAR_UNEXPECTED_ENGINE_FAILURE", "engine",
                              "Horary calculation failed.", status=result.status)
    try:
        await run_in_threadpool(repository.save, payload, result)
    except PersistenceFailure:
        logger.exception("Horary persistence failure")
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "persistence",
                              "The completed analysis could not be stored.")
    return result


@router.get("/analyses/{analysis_sha256}", response_model=CompletedAnalysis)
async def get_analysis(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    repository = getattr(request.app.state, "horary_repository", None)
    if repository is None:
        return unavailable()
    try:
        result = await run_in_threadpool(repository.get, analysis_sha256)
    except StoredAnalysisIntegrityFailure:
        logger.exception("Stored horary analysis integrity failure")
        return error_response(500, "HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE", "retrieval",
                              "Stored analysis failed integrity verification.")
    except PersistenceFailure:
        logger.exception("Horary retrieval failure")
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "retrieval",
                              "Stored analysis could not be read.")
    if result is None:
        return error_response(404, "HORAR_ANALYSIS_NOT_FOUND", "retrieval",
                              "Analysis was not found.")
    return result


@router.get("/analyses/{analysis_sha256}/timing-evidence")
async def get_timing_evidence(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    """Return canonical astronomical timing evidence, never a prediction."""
    repository = getattr(request.app.state, "horary_repository", None)
    if repository is None:
        return unavailable()
    try:
        completed = await run_in_threadpool(repository.get, analysis_sha256)
    except (PersistenceFailure, StoredAnalysisIntegrityFailure):
        logger.exception("Stored horary analysis integrity failure")
        return error_response(500, "HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE", "timing_evidence",
                              "Stored analysis failed integrity verification.")
    if completed is None:
        return error_response(404, "HORAR_ANALYSIS_NOT_FOUND", "timing_evidence", "Analysis was not found.")
    try:
        evidence = await run_in_threadpool(build_timing_evidence, completed)
    except (TypeError, ValueError, KeyError):
        logger.exception("Timing evidence projection failure")
        return error_response(500, "HORAR_TIMING_EVIDENCE_FAILURE", "timing_evidence",
                              "Timing evidence could not be projected.")
    return evidence


@router.post("/analyses/{analysis_sha256}/explanation")
async def explain_analysis(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    """Explain one immutable analysis through a grounded provider.

    Provider output is optional for presentation: when it is unavailable or
    cannot be grounded, the endpoint returns a deterministic safe summary from
    the immutable Engine snapshot.
    """
    repository = getattr(request.app.state, "horary_repository", None)
    if repository is None:
        return unavailable()
    try:
        completed = await run_in_threadpool(repository.get, analysis_sha256)
    except (PersistenceFailure, StoredAnalysisIntegrityFailure):
        logger.exception("Stored horary analysis integrity failure")
        return error_response(500, "HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE", "explanation",
                              "Stored analysis failed integrity verification.")
    if completed is None:
        return error_response(404, "HORAR_ANALYSIS_NOT_FOUND", "explanation", "Analysis was not found.")
    try:
        payload = build_grounding_payload(completed)
    except ExplanationError as exc:
        logger.info("C39 safe fallback analysis=%s reason=%s", analysis_sha256, exc.code)
        return deterministic_safe_summary(completed, reason=exc.code)
    # HORAR_EDUCATIONAL_OVERLAY_V1: opt-in, never modify grounding payload.
    import os
    _educational_overlay = None
    _append_educational_prompt = lambda prompt, overlay: prompt
    if True:  # HORAR educational context enabled by default
        try:
            from horary_engine.knowledge.production_educational_overlay_v1 import (
                build_overlay as _build_educational_overlay,
                append_educational_prompt as _append_educational_prompt,
            )
            _educational_overlay = _build_educational_overlay(completed.analysis.chart)
        except Exception:
            logger.exception("Educational overlay unavailable; continuing without it")
    if _educational_overlay is not None:
        logger.info("HORAR educational overlay analysis=%s sha256=%s",
                    analysis_sha256, _educational_overlay["sha256"])

    provider = getattr(request.app.state, "horary_explanation_provider", None)
    if provider is None:
        return deterministic_safe_summary(completed, reason="AI_EXPLANATION_PROVIDER_UNAVAILABLE")
    try:
        logger.info("C39 provider call analysis=%s model=%s", analysis_sha256, getattr(provider, "model", "configured-provider"))
        raw = await run_in_threadpool(
            provider.generate, system_prompt=_append_educational_prompt(explanation_provider_prompt(payload), _educational_overlay), payload=payload,
        )
        try:
            explanation = validate_provider_response(raw, payload)
        except ExplanationError as first_error:
            # One corrective retry is safe for provider-format/safety drift;
            # the same strict validator is applied to the retry and any
            # remaining failure is still rejected.
            retryable = {
                "AI_EXPLANATION_UNSUPPORTED_FACT",
                "AI_EXPLANATION_TIMING_HALLUCINATION",
                "AI_EXPLANATION_PROBABILITY_HALLUCINATION",
                "AI_EXPLANATION_STATUS_CONFLICT",
                "AI_EXPLANATION_GROUNDING_REJECTED",
                "AI_EXPLANATION_SCHEMA_INVALID",
            }
            if first_error.code not in retryable:
                raise
            corrective_prompt = explanation_provider_prompt(payload, corrective=True) + (
                "\nCORRECTIVE RETRY: return the same JSON schema. Cite only fact IDs "
                "present in the supplied payload. Do not mention or infer a date, "
                "duration, probability, percentage, or replacement judgment status; "
                "the Engine status is authoritative. Allowed fact IDs are: "
                + ", ".join(sorted(payload.fact_ids))
            )
            try:
                retry_raw = await run_in_threadpool(
                    provider.generate, system_prompt=corrective_prompt, payload=payload,
                )
                explanation = validate_provider_response(retry_raw, payload)
            except Exception:
                logger.warning("C39 provider retry rejected analysis=%s code=%s", analysis_sha256, first_error.code)
                return deterministic_safe_summary(completed, reason=first_error.code)
        record = create_record(payload, explanation, getattr(provider, "model", "configured-provider"))
        await run_in_threadpool(repository.save_explanation, record)
        logger.info(
            "Horary explanation validated analysis=%s prompt=%s model=%s outcome=%s",
            record.analysis_sha256, record.prompt_version, record.model, record.validation_status,
        )
    except ExplanationError as exc:
        logger.warning("Horary explanation rejected analysis=%s code=%s", analysis_sha256, exc.code)
        return deterministic_safe_summary(completed, reason=exc.code)
    except PersistenceFailure:
        logger.exception("Horary explanation persistence failure")
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "explanation",
                              "The explanation could not be stored.")
    except Exception:
        logger.exception("Horary explanation provider failure")
        return deterministic_safe_summary(completed, reason="AI_EXPLANATION_PROVIDER_UNAVAILABLE")
    response = record.model_dump(mode="json")
    # Keep the deterministic client contract available even when the AI
    # narrator succeeds.  The narrator remains wording-only; this projection
    # is derived from the immutable Engine snapshot.
    response["user_result"] = build_user_result(completed)
    return response


@router.get("/analyses/{analysis_sha256}/explanations")
async def list_explanations(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    repository = getattr(request.app.state, "horary_repository", None)
    if repository is None:
        return unavailable()
    try:
        records = await run_in_threadpool(repository.list_explanations, analysis_sha256)
    except PersistenceFailure:
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "explanation", "Explanations could not be read.")
    return {"analysis_sha256": analysis_sha256, "explanations": [record.model_dump(mode="json") for record in records]}


@router.get("/subject-relationships")
async def subject_relationships():
    from horary_engine.subject_perspective import RELATIONSHIPS, certified_subject_house
    return {role: certified_subject_house(role) for role in RELATIONSHIPS}


@router.post("/house-assistant", response_model=QuestionTargetRecommendation)
async def house_assistant(payload: HouseAssistantRequest, request: Request):
    try:
        if payload.clarification is not None:
            result = await house_clarification.advance(payload, request, _resolve_house_recommendation)
            return attach_dual_doctrine_recommendations(apply_explicit_lilly_role(result, payload.known_subject_role)) if isinstance(result, QuestionTargetRecommendation) else result
        recommendation = await _resolve_house_recommendation(payload, request)
        if isinstance(recommendation, QuestionTargetRecommendation):
            recommendation = apply_explicit_lilly_role(recommendation, payload.known_subject_role)
            # HORAR V3: single-pass semantic recommendation.
            # Do not start an automatic clarification conversation.
            # Preserve unresolved statuses and certified house boundaries.
            recommendation = recommendation.model_copy(update={
                "clarification": None,
                "clarification_required": False,
                "missing_fields": [],
                "ambiguity_fields": [],
            })
            return attach_dual_doctrine_recommendations(recommendation)
        return recommendation
    except HouseAssistantError as exc:
        status = 503 if exc.code in {'CLARIFICATION_PROVIDER_UNAVAILABLE', 'CLARIFICATION_CONFIGURATION_ERROR'} else 422
        return error_response(status, exc.code, "house_assistant", exc.message)


async def _resolve_house_recommendation(payload: HouseAssistantRequest, request: Request, *, semantic_only=False):
    """Recommend question-target fields without starting chart calculation."""
    try:
        if not payload.question.strip():
            raise HouseAssistantError(
                "QUESTION_REQUIRED",
                "Спочатку введіть хорарне питання.",
            )
        # Every fresh question must pass the independent semantic boundary first.
        # A semantic response is NEVER house authority. A missing/malformed provider
        # must not cause the old keyword classifier to silently pick a house.
        if not semantic_only:
            semantic_provider = getattr(request.app.state, "horary_semantic_provider_v2", None)
            if semantic_provider is None:
                return error_response(503, "HOUSE_SEMANTIC_PROVIDER_UNAVAILABLE", "house_assistant",
                                      "Семантичний аналіз DeepSeek недоступний; оберіть дім вручну.")
            try:
                intent = await run_in_threadpool(semantic_provider.classify, payload.question)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception(
                    "HORAR_SEMANTIC_PROVIDER_FAILURE type=%s",
                    type(exc).__name__,
                )
                return error_response(503, "HOUSE_SEMANTIC_PROVIDER_INVALID", "house_assistant",
                                      "Не вдалося перевірити семантику питання; оберіть дім вручну.")
            if not isinstance(intent, SemanticIntent):
                return error_response(503, "HOUSE_SEMANTIC_PROVIDER_INVALID", "house_assistant",
                                      "Некоректний формат семантики; оберіть дім вручну.")
            # Weather and precipitation have no certified house rule in the
            # supplied Lilly/Frawley policy. Never misroute to H3/H9.
            if intent.domain in {"WEATHER", "PRECIPITATION"}:
                return validate_recommendation(rejected_provider_recommendation(
                    "WEATHER_HOUSE_DOCTRINE_NOT_CERTIFIED", subject_mode=payload.subject_mode
                ).model_copy(update={"semantic_status": "HOUSE_DOCTRINE_UNRESOLVED"}))
            # Semantically classified communication/travel must be routed by a
            # versioned, locally certified Lilly policy, not by AI house fields
            # or a second keyword classifier that can reinterpret the question.
            if intent.domain in {"MESSAGE", "SHORT_TRAVEL", "LONG_TRAVEL"}:
                result = certified_semantic_house(intent, payload)
                return result
            if intent.domain == "AMBIGUOUS" or intent.ambiguity:
                return validate_recommendation(rejected_provider_recommendation(
                    "AI_SEMANTIC_AMBIGUITY", subject_mode=payload.subject_mode
                ))
        semantic_entity = payload.subject_entity_v2 or (
            classify_subject_entity(
                payload.question,
                questioner_role=payload.questioner_perspective,
                subject_mode="OTHER_ENTITY" if payload.subject_mode == "OTHER" else "QUESTIONER",
                semantic_hint=payload.subject_entity_hint,
            ) if payload.subject_entity_hint else None
        )
        # V2.1 acts as a semantic probe.  A specialized V2.1 proposition
        # owns the request; its generic unresolved fallback does not.
        semantic_probe_v21 = payload.subject_entity_v2_1 or classify_subject_entity_v21(
            payload.question,
            questioner_role=payload.questioner_perspective,
            armed_contact_home_side=payload.armed_contact_home_side,
        )

        v21_is_specialized = (
            payload.subject_entity_v2_1 is not None
            or semantic_probe_v21.proposition_type != "EVENT_OCCURRENCE"
            or semantic_probe_v21.semantic_status != "SEMANTICALLY_UNCLEAR"
            or semantic_probe_v21.matter != "UNRESOLVED"
        )

        semantic_entity_v21 = (
            semantic_probe_v21
            if v21_is_specialized
            else None
        )
        recommendation = (
            recommendation_from_subject_entity_v21(semantic_entity_v21)
            if semantic_entity_v21 is not None
            else recommendation_from_subject_entity(semantic_entity)
            if semantic_entity is not None
            else deterministic_recommendation(
                payload.question, payload.known_proposition_type,
                payload.questioner_perspective, payload.subject_perspective, payload.subject_mode,
            )
        )
        provider = getattr(request.app.state, "horary_house_assistant_provider", None)
        if semantic_only:
            # Clarification supplies semantic text, never provider house output.
            # A resolved perspective is an approved semantic continuation
            # input.  Consume it through the existing deterministic resolver;
            # do not let the V21 probe recreate the original ambiguity.
            if payload.subject_perspective is not None:
                recommendation = deterministic_recommendation(
                    payload.question, payload.known_proposition_type,
                    payload.questioner_perspective, payload.subject_perspective,
                    payload.subject_mode,
                ) or recommendation
            recommendation = recommendation or recommendation_from_subject_entity_v21(semantic_probe_v21)
            return validate_recommendation(recommendation.model_copy(update={
                "semantic_result": semantic_entity_v21,
                "event_semantics": classify_event_semantics(payload.question),
                "questioner_perspective": payload.questioner_perspective,
            }))
        # Deterministic doctrine alone may certify a house. Never use the old
        # provider recommendation to fill an unresolved doctrine gap.
        if recommendation is None:
            recommendation = rejected_provider_recommendation(
                "HOUSE_DOCTRINE_UNRESOLVED", subject_mode=payload.subject_mode
            ).model_copy(update={"semantic_status": "HOUSE_DOCTRINE_UNRESOLVED"})
        if recommendation.house_source in {"AMBIGUOUS", "UNSUPPORTED"}:
            recommendation = validate_recommendation(recommendation)
        else:
            # DERIVED stores the canonical result in resulting_radical_house.
            # radical_house is reserved for RADICAL recommendations.
            if (
                recommendation is not None
                and recommendation.house_source == "DERIVED"
                and recommendation.base_house is not None
                and recommendation.turned_house is not None
                and recommendation.radical_house is not None
            ):
                import importlib
                resolve_turned_house = importlib.import_module(
                    validate_recommendation.__module__
                ).resolve_turned_house

                canonical = resolve_turned_house(
                    recommendation.base_house,
                    recommendation.turned_house,
                ).radical_house

                if recommendation.resulting_radical_house == canonical:
                    recommendation = recommendation.model_copy(
                        update={"radical_house": None}
                    )

            recommendation = validate_recommendation(recommendation)
    except HouseAssistantError as exc:
        return error_response(422, exc.code, "house_assistant", exc.message)
    if recommendation is not None:
        intent = classify_timing_intent(payload.question)
        recommendation = recommendation.model_copy(update={
            "semantic_result": semantic_entity_v21,
            "timing_intent": intent,
            "timing_requested": intent != "NONE",
            "event_semantics": classify_event_semantics(payload.question),
            "questioner_perspective": payload.questioner_perspective,
            "subject_perspective": (
                None if payload.subject_mode == "OTHER"
                else question_subject_perspective(payload.question, payload.questioner_perspective, payload.subject_perspective)
            ),
        })
    return validate_recommendation(recommendation)


@router.get("/clients")
async def search_clients(request: Request, q: str = Query(default="")):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    rows = await run_in_threadpool(database.search_clients, q)
    return {"clients": [dataclasses.asdict(row) for row in rows]}


@router.post("/locations/resolve")
async def resolve_location(payload: dict, request: Request):
    resolver = getattr(request.app.state, "location_resolver", None)
    if resolver is None:
        return unavailable()
    country, place = payload.get("country", ""), payload.get("place", "")
    try:
        candidates = await run_in_threadpool(resolver.resolve, country, place)
    except LocationResolutionError as exc:
        return error_response(422, "HORAR_LOCATION_UNRESOLVED", "location", str(exc))
    return {"candidates": [item.as_dict() for item in candidates]}


@router.post("/clients")
async def create_client(payload: dict, request: Request):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    item = await run_in_threadpool(
        database.create_client,
        payload.get("display_name", ""), payload.get("city", ""), payload.get("country", ""),
        email=payload.get("email"), phone=payload.get("phone"), notes=payload.get("notes"),
    )
    return dataclasses.asdict(item)


@router.post("/cases/calculate")
async def calculate_and_save(payload: ChartCalculationRequest, request: Request):
    """Run the canonical calculation and persist one coherent case snapshot."""
    worker = getattr(request.app.state, "horary_worker", None)
    repository = getattr(request.app.state, "horary_repository", None)
    database = getattr(request.app.state, "case_database", None)
    if worker is None or repository is None or database is None:
        return unavailable()
    payload = _capture_chart_moment(payload)
    if payload.question_understood_at is None:
        return error_response(422, "QUESTION_UNDERSTOOD_AT_REQUIRED", "provenance",
                              "question_understood_at is required for a saved calculation.")
    if payload.event.datetime != payload.question_understood_at:
        return error_response(422, "CHART_MOMENT_MISMATCH", "provenance",
                              "The chart event moment must equal question_understood_at.")
    try:
        result = await worker.execute(payload)
    except CapacityExhausted:
        return error_response(503, "HORAR_CAPACITY_EXHAUSTED", "execution",
                              "Horary calculation capacity is exhausted.")
    except CalculationTimeout:
        return error_response(504, "HORAR_CALCULATION_TIMEOUT", "execution",
                              "Horary calculation exceeded its time limit.")
    except WorkerFailure:
        logger.exception("Horary worker failure")
        return error_response(500, "HORAR_UNEXPECTED_ENGINE_FAILURE", "execution",
                              "Horary calculation failed.", status="UNEXPECTED_ENGINE_FAILURE")
    if result.status != "COMPLETED_ANALYSIS":
        return result
    try:
        await run_in_threadpool(repository.save, payload, result)

        def persist():
            client_id = payload.client_id
            if client_id is None:
                if not (payload.client_name and payload.client_city and payload.client_country):
                    raise ValueError("client_name, client_city, and client_country are required")
                client = database.create_client(
                    payload.client_name, payload.client_city, payload.client_country,
                    email=payload.client_email, phone=payload.client_phone,
                )
                client_id = client.id
            understood = payload.question_understood_at
            case = database.create_case(
                client_id=client_id, original_question_text=payload.question,
                clarified_question_text=payload.clarified_question,
                question_channel=payload.question_channel,
                message_sent_at=payload.message_sent_at.isoformat() if payload.message_sent_at else None,
                question_first_seen_at=payload.question_first_seen_at.isoformat() if payload.question_first_seen_at else None,
                question_understood_at=understood.isoformat(),
                required_clarification=payload.clarified_question is not None,
                client_location=payload.client_city,
                chart_location=payload.event.location_name or "UNSPECIFIED",
                chart_input_country=payload.chart_input_country,
                chart_input_place=payload.chart_input_place,
                chart_time_source=payload.chart_time_source,
                chart_timezone=payload.event.timezone, chart_latitude=payload.event.latitude,
                chart_longitude=payload.event.longitude,
                # The stored canonical chart moment is the understood moment;
                # triggering/learned timestamps remain observational metadata.
                chart_datetime=understood.isoformat(),
                chart_origin_policy=payload.chart_origin_policy,
                trigger_event_at=payload.trigger_event_at.isoformat() if payload.trigger_event_at else None,
                client_learned_event_at=payload.client_learned_event_at.isoformat() if payload.client_learned_event_at else None,
                is_first_asking_this_question=payload.is_first_asking_this_question,
                previous_question_reference=payload.previous_question_reference,
                question_horizon={
                    "mode": payload.horizon_mode,
                    "amount": payload.horizon_amount,
                    "unit": payload.horizon_unit,
                    "deadline": payload.horizon_deadline.isoformat() if payload.horizon_deadline else None,
                },
            )
            prediction = database.save_calculation(
                case.id, result, engine_version=result.analysis.engine.package_version,
            )
            matter_identity = None
            # C147B is deliberately limited to the already-certified EXAM_PASS
            # semantic vertical.  Other propositions retain their existing
            # persistence behavior until their own identity contract exists.
            _analysis_proposition = getattr(getattr(result, "analysis", None), "proposition_type", None)
            _semantic_proposition = (
                payload.proposition_type
                or payload.semantic_metadata.get("proposition_type")
                or _analysis_proposition
            )
            if _semantic_proposition == "EXAM_PASS":
                matter_identity = resolve_exam_pass_identity(
                    database,
                    case_id=case.id,
                    client_id=client_id,
                    target_context=(payload.matter_target_context or payload.semantic_metadata.get("matter_target_context")),
                    identity_choice=(payload.matter_identity_choice or payload.semantic_metadata.get("matter_identity_choice")),
                )
            monitoring = database.create_monitoring(
                prediction.id, monitor_after=_review_at(payload),
                next_review_at=_review_at(payload),
            )
            return case.id, case.client_id, prediction.id, monitoring.id, matter_identity

        case_id, client_id, prediction_id, monitoring_id, matter_identity = await run_in_threadpool(persist)
    except ValueError as exc:
        return error_response(422, "REQUEST_VALIDATION_ERROR", "case", str(exc))
    except Exception:
        logger.exception("Saved horary case persistence failure")
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "persistence",
                              "The completed case could not be stored.")
    response = {"status": "SAVED_CALCULATION", "case_id": case_id, "client_id": client_id, "prediction_id": prediction_id,
                "monitoring_id": monitoring_id, "analysis": result}
    if matter_identity is not None:
        def _result_value(value):
            analysis = value.get("analysis") if isinstance(value, dict) else getattr(value, "analysis", None)
            judgment = analysis.get("final_judgment") if isinstance(analysis, dict) else getattr(analysis, "final_judgment", None)
            if isinstance(judgment, dict):
                return judgment.get("outcome_status") or judgment.get("status")
            return None

        raw_result = _result_value(result)
        response["matter_identity"] = matter_identity.as_dict()
        response["question_identity_state"] = matter_identity.state
        response["authority_status"] = matter_identity.authority_status
        response["matter_id"] = matter_identity.matter_id
        response["prior_authoritative_case_id"] = matter_identity.prior_authoritative_case_id
        response["clarification_required"] = matter_identity.clarification_required
        response["raw_result"] = raw_result
        if matter_identity.authority_status == "NON_AUTHORITATIVE_REPEAT":
            authoritative = await run_in_threadpool(
                database.get_authoritative_judgment, matter_identity.matter_id,
            )
            response["authoritative_judgment"] = authoritative
            response["authoritative_result"] = _result_value(authoritative.get("snapshot") if authoritative else None)
            response["question_status"] = "REPEATED_SAME_MATTER"
        elif matter_identity.authority_status == "PENDING_IDENTITY":
            response["question_status"] = "CANNOT_DETERMINE"
            response["authoritative_result"] = None
            response["clarification"] = {
                "question": (
                    "Це те саме питання про той самий іспит, який ви вже ставили раніше, "
                    "чи обставини змінилися / йдеться про інший іспит або нову спробу?"
                ),
                "choices": [
                    "SAME_UNCHANGED_MATTER", "CHANGED_CIRCUMSTANCES",
                    "DIFFERENT_EXAM", "NOT_SURE",
                ],
            }
        else:
            response["question_status"] = matter_identity.state
            response["authoritative_result"] = raw_result
    return response


@router.get("/cases")
async def list_cases(request: Request, q: str = Query(default=""), due: bool = False,
                     monitor_status: str | None = None, outcome: str | None = None):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    rows = await run_in_threadpool(
        database.due_cases if due else database.search_cases,
        **({} if due else {"query": q, "monitor_status": monitor_status, "outcome": outcome}),
    )
    return {"cases": [dict(row) for row in rows]}


@router.get("/cases/{case_id}")
async def get_case(case_id: Annotated[str, Path(min_length=1, max_length=128)], request: Request):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    detail = await run_in_threadpool(database.get_case_detail, case_id)
    if detail is None:
        return error_response(404, "HORAR_CASE_NOT_FOUND", "retrieval", "Case was not found.")
    return detail


@router.delete("/cases/{case_id}")
async def delete_case(case_id: Annotated[str, Path(min_length=1, max_length=128)], request: Request):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    try:
        deleted = await run_in_threadpool(database.delete_case, case_id)
    except ValueError:
        return error_response(422, "REQUEST_VALIDATION_ERROR", "deletion", "Invalid case identifier.")
    if not deleted:
        return error_response(404, "HORAR_CASE_NOT_FOUND", "deletion", "Case was not found.")
    return {"status": "DELETED", "case_id": case_id}


@router.get("/clients/{client_id}/history")
async def get_client_history(client_id: str, request: Request):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    rows = await run_in_threadpool(database.client_history, client_id)
    return {"history": [dict(row) for row in rows]}


@router.post("/cases/{case_id}/outcome")
async def record_case_outcome(case_id: str, payload: dict, request: Request):
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    prediction_id = payload.get("prediction_id")
    if not prediction_id:
        return error_response(422, "REQUEST_VALIDATION_ERROR", "outcome", "prediction_id is required.")
    try:
        detail = await run_in_threadpool(database.get_case_detail, case_id)
        if detail is None or prediction_id not in {item["id"] for item in detail["predictions"]}:
            return error_response(404, "HORAR_PREDICTION_NOT_FOUND", "outcome", "Prediction was not found.")
        item = await run_in_threadpool(
            database.record_outcome, prediction_id, payload.get("monitor_status", "UNKNOWN"),
            actual_outcome_text=payload.get("actual_outcome_text"),
            actual_event_at=payload.get("actual_event_at"), notes=payload.get("notes"),
        )
    except KeyError:
        return error_response(404, "HORAR_PREDICTION_NOT_FOUND", "outcome", "Prediction was not found.")
    return dataclasses.asdict(item)


@router.post("/cases/{case_id}/outcome-verification")
async def record_outcome_verification(case_id: str, payload: dict, request: Request):
    """Append research outcome evidence without changing the prediction snapshot."""
    database = getattr(request.app.state, "case_database", None)
    if database is None:
        return unavailable()
    analysis_sha256 = payload.get("analysis_sha256")
    if not isinstance(analysis_sha256, str) or len(analysis_sha256) != 64:
        return error_response(422, "REQUEST_VALIDATION_ERROR", "outcome", "analysis_sha256 is required.")
    try:
        detail = await run_in_threadpool(database.get_case_detail, case_id)
        if detail is None:
            return error_response(404, "HORAR_CASE_NOT_FOUND", "outcome", "Case was not found.")
        known_hashes = set()
        import json
        for prediction in detail.get("predictions", ()):
            try:
                snapshot = json.loads(prediction.get("snapshot_json") or "{}")
                known_hashes.add(snapshot.get("analysis_sha256") or (snapshot.get("analysis") or {}).get("analysis_sha256"))
            except (TypeError, ValueError):
                continue
        if analysis_sha256 not in known_hashes:
            return error_response(404, "HORAR_ANALYSIS_NOT_FOUND", "outcome", "Analysis was not found in this case.")
        item = await run_in_threadpool(
            database.record_outcome_verification,
            analysis_sha256=analysis_sha256,
            event_semantics=str(payload.get("event_semantics", "UNKNOWN")),
            actual_status=str(payload.get("actual_status", "UNKNOWN")),
            precision=str(payload.get("precision", "UNKNOWN")),
            actual_event_datetime=payload.get("actual_event_datetime"),
            actual_event_date=payload.get("actual_event_date"),
            actual_window_start=payload.get("actual_window_start"),
            actual_window_end=payload.get("actual_window_end"),
            timezone=payload.get("timezone"), source=payload.get("source"), notes=payload.get("notes"),
        )
    except ValueError as exc:
        return error_response(422, "REQUEST_VALIDATION_ERROR", "outcome", str(exc))
    return dataclasses.asdict(item)
