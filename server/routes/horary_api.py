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

from services.horary.semantic_graph_v3 import SemanticQuestionGraph, resolve_semantic_graph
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
from services.horary import adaptive_experience_v47 as experience_v47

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


async def _experience_access_v47(request):
    """Use configured operator access or strictly local same-origin access.

    The legacy desktop app may not configure HTTP Basic. Never expose the
    experience queue or reviews on a non-loopback origin in that mode.
    """
    from services.horary.access import guard_operator
    if getattr(request.app.state,"horary_access",None) is not None:
        return await guard_operator(request)
    import ipaddress
    host=request.url.hostname
    try:local_client=bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
    except ValueError:local_client=False
    if host not in {"localhost","127.0.0.1","::1"} or not local_client:
        return error_response(403,"HORAR_EXPERIENCE_LOCAL_ACCESS_REQUIRED","experience","Local operator access or configured authentication is required.")
    origin=f"{request.url.scheme}://{request.url.netloc}"
    if request.headers.get("origin",origin)!=origin or request.headers.get("sec-fetch-site","same-origin") not in {"same-origin","none"}:
        return error_response(403,"HORAR_EXPERIENCE_ORIGIN_REJECTED","experience","Same-origin request required.")
    if request.method not in {"GET","HEAD"} and (
        request.headers.get("x-horary-request")!="1" or
        request.headers.get("content-type","").split(";")[0].strip()!="application/json"):
        return error_response(403,"HORAR_EXPERIENCE_CSRF_REJECTED","experience","Explicit JSON operator request required.")
    return None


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

            # Bind retrieval to this authorized local request only; threadpool
            # context propagation keeps concurrent requests isolated.
            experience_path=None
            if (request.method=="POST" and request.url.path.endswith("/explanation")
                    and getattr(getattr(request.app.state,"horary_explanation_provider",None),"provider_kind",None)=="HYBRID_V3_TRIAL"):
                if await _experience_access_v47(request) is None:
                    experience_path=getattr(repository,"path",None)
            experience_token=experience_v47.DB_CONTEXT.set(experience_path)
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
            finally:
                experience_v47.DB_CONTEXT.reset(experience_token)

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
async def analyze(payload: HoraryAnalysisRequest | ChartCalculationRequest, request: Request):
    # HORAR_SUBJECT_BINDING_V85: validate new input before chart/DB work.
    from services.horary.subject_binding_v85 import normalize_manual_subject, SubjectBindingError
    try:
        payload = normalize_manual_subject(payload)
    except SubjectBindingError as exc:
        return error_response(422, "SUBJECT_BINDING_REQUIRED_V85", "subject_perspective", str(exc))
    worker = getattr(request.app.state, "horary_worker", None)
    repository = getattr(request.app.state, "horary_repository", None)
    if worker is None or repository is None:
        return unavailable()
    # Explicit CHART_CALCULATION_V1 requests use the production semantic
    # pipeline in the worker. Preserve the legacy analysis API for old clients.
    if not isinstance(payload, ChartCalculationRequest):
        try:
            validate_subject_house(payload)
        except HouseAssistantError as exc:
            return error_response(422, exc.code, "subject_perspective", exc.message)
    from services.horary.manual_childbearing_house_v1 import normalize as _normalize_childbearing_house_v1
    payload = _normalize_childbearing_house_v1(payload)  # HORAR_MANUAL_CHILD_BEARING_HOUSE_V1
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



# HORAR_JUDGMENT_READINESS_V72
@router.get("/judgment-coverage")
async def horar_judgment_coverage_v72():
    from services.horary.judgment_readiness_v72 import coverage_manifest
    return coverage_manifest()

@router.get("/analyses/{analysis_sha256}/judgment-readiness")
async def horar_judgment_readiness_v72(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
    option_a: int | None = None,
    option_b: int | None = None,
):
    # HORAR_UNIVERSAL_SYMBOLIC_V73
    if (option_a is None)!=(option_b is None) or (
        option_a is not None and (not 1<=option_a<=12 or not 1<=option_b<=12 or option_a==option_b)
    ):
        return error_response(422,"HORAR_INVALID_COMPARISON_OPTIONS","judgment_readiness","Select two distinct houses 1..12.")
    repository=getattr(request.app.state,"horary_repository",None)
    if repository is None:return unavailable()
    try:
        completed=await run_in_threadpool(repository.get,analysis_sha256)
    except (PersistenceFailure,StoredAnalysisIntegrityFailure):
        logger.exception("V72 archive read failure")
        return error_response(500,"HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE","judgment_readiness","Saved analysis could not be verified.")
    if completed is None:
        return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","judgment_readiness","Analysis was not found.")
    from services.horary.judgment_readiness_v72 import evaluate
    result=await run_in_threadpool(evaluate,completed.analysis)
    from services.horary.universal_bridge_v73 import build as universal_symbolic
    options=(option_a,option_b) if option_a is not None else None
    symbolic=await run_in_threadpool(universal_symbolic,completed.analysis,options)
    # The existing readiness checker is a traditional rule audit. Expose
    # the new primary independently, rather than relabel its legacy status.
    from services.horary.modern_primary_bridge import primary_projection
    primary=primary_projection(completed.analysis)
    if not primary["historical"]:
        return {"analysis_sha256":analysis_sha256,"primary_result":primary,
            "readiness":"CALCULATION_OR_DATA_ERROR" if primary["status"]=="CALCULATION_ERROR" else "IMPLEMENTATION_LIMIT",
            "canonical_status":(primary.get("judgment") or {}).get("status"),
            "manual_review_required":True,"implementation_gaps":["MODERN_10_FULL_TERMINAL_POLICY_UNCERTIFIED"],
            "input_gaps":[],"traditional_readiness":result,"universal_symbolic_v73":symbolic}
    return {"analysis_sha256":analysis_sha256,**result,"universal_symbolic_v73":symbolic}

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
    # HORAR_MODERN_VOC_API_GATE_V1
    from services.horary.modern_voc_gate import completed_gate
    voc_gate=completed_gate(completed)
    if voc_gate['blocked']:
        return JSONResponse(status_code=409,content={'status':'BLOCKED','code':'MOON_VOID_OF_COURSE','stage':'consultation_gate','message':voc_gate['warning'],'consultation_gate':voc_gate})
    # HORAR_CHART_GROUNDING_V1
    from services.horary.chart_explanation import (
        enrich_payload, chart_prompt, chart_summary, selection_explanation,
        parameter_only_payload, attach_chart_interpretation, recover_chart_sections, normalize_chart_citations,
    )
    try:
        payload = enrich_payload(completed, build_grounding_payload(completed))
    except ExplanationError as exc:
        logger.info("C39 safe fallback analysis=%s reason=%s", analysis_sha256, exc.code)
        # HORAR_WAR_END_DIAGNOSTIC_V232: explicit diagnostic reference route.
        from services.horary.war_end_diagnostic_v232 import eligible,select
        if eligible(completed,exc.code):
            diagnostic=await run_in_threadpool(select,completed,
                getattr(request.app.state,"horary_explanation_provider",None))
            if diagnostic is not None:
                record,body=diagnostic
                try:
                    await run_in_threadpool(repository.save_explanation,record)
                except PersistenceFailure:
                    logger.exception("V232 diagnostic persistence failure")
                    return error_response(500,"HORAR_PERSISTENCE_FAILURE","explanation",
                                          "The diagnostic explanation could not be stored.")
                return body
            return chart_summary(completed,reason="DIAGNOSTIC_REFERENCES_UNAVAILABLE")
        if exc.code == "FINAL_JUDGMENT_REQUIRED" and not completed.analysis.final_judgment:
            from services.horary.expert_interpretation import explain as explain_expert
            record, body = await run_in_threadpool(explain_expert, completed,
                getattr(request.app.state, "horary_explanation_provider", None))
            if record is not None:
                try:
                    await run_in_threadpool(repository.save_explanation, record)
                except PersistenceFailure:
                    logger.exception("Expert interpretation persistence failure")
                    return error_response(500, "HORAR_PERSISTENCE_FAILURE", "explanation",
                                          "The expert interpretation could not be stored.")
            return body
        return await run_in_threadpool(selection_explanation, completed, parameter_only_payload(completed),
            getattr(request.app.state, "horary_explanation_provider", None), exc.code)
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
            logger.info("Optional educational overlay unavailable; chart parameter catalogue remains available")
    if _educational_overlay is not None:
        logger.info("HORAR educational overlay analysis=%s sha256=%s",
                    analysis_sha256, _educational_overlay["sha256"])

    provider = getattr(request.app.state, "horary_explanation_provider", None)
    if provider is None:
        return chart_summary(completed, reason="AI_EXPLANATION_PROVIDER_UNAVAILABLE")
    # Hybrid trial: canonical judgment and timing remain server-rendered.
    if getattr(provider, "provider_kind", None) == "HYBRID_V3_TRIAL":
        from services.horary.hybrid_v3_provider import canonical_trial_response
        return await run_in_threadpool(canonical_trial_response, completed, payload, provider)
    recovered_sections = None  # HORAR_CLAIM_RECOVERY_V2
    try:
        logger.info("C39 provider call analysis=%s model=%s", analysis_sha256, getattr(provider, "model", "configured-provider"))
        raw = await run_in_threadpool(
            provider.generate, system_prompt=chart_prompt(payload, _append_educational_prompt(explanation_provider_prompt(payload), _educational_overlay)), payload=payload,
        )
        try:
            # HORAR_CITATION_CONTRACT_V3
            raw=normalize_chart_citations(raw,payload)
            explanation = validate_provider_response(raw, payload)
            panel_ids = {f.fact_id for f in payload.decisive_evidence
                         if f.fact_id.startswith("PARAM:") and f.value.get("priority") in {"primary","negative","support"}}
            if panel_ids and not panel_ids.intersection(explanation.cited_fact_ids):
                raise ExplanationError("AI_EXPLANATION_GROUNDING_REJECTED", "No relevant chart parameter cited.")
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
            # No untrusted free text bypasses the existing validator.
            # The corrective request selects only catalog IDs, rendered by the server.
            # HORAR_MECHANISM_AUTHORITY_V4
            # Explicitly ungrounded citations are not a transient format error.
            # Preserve the single-call safe-fallback contract. The raw response
            # has already passed request-local citation normalization above.
            citation_ids = raw.get("cited_fact_ids") if isinstance(raw, dict) else getattr(raw, "cited_fact_ids", None)
            if (isinstance(citation_ids, list) and citation_ids
                    and all(isinstance(item, str) for item in citation_ids)
                    and not payload.fact_ids.intersection(citation_ids)):
                logger.info("HORAR_UNGROUNDED_CITATIONS_NO_RETRY analysis=%s", analysis_sha256)
                return chart_summary(completed, reason=first_error.code)
            recovery = await run_in_threadpool(recover_chart_sections, raw, payload)
            if recovery is None:
                logger.info("HORAR_CHART_SELECTION_RETRY reason=%s", first_error.code)
                # A paid second provider call requires explicit operator opt-in.
                import os
                retry_provider = provider if os.getenv("HORAR_ALLOW_PAID_CONTEXT_REPAIR","0") == "1" else None
                return await run_in_threadpool(selection_explanation, completed, payload, retry_provider, first_error.code)
            explanation, rejected, retained = recovery
            recovered_sections = {"rejected_sections":rejected,"retained_sections":retained,
                                  "initial_error":first_error.code}
            logger.info("HORAR_PARTIAL_EXPLANATION retained=%s rejected=%s",retained,rejected)
        record = create_record(payload, explanation, getattr(provider, "model", "configured-provider"))
        if recovered_sections is not None:
            record=record.model_copy(update={"validation_status":"PARTIALLY_VALIDATED",
                                           "prompt_version":"HORARY_CHART_CLAIM_RECOVERY_V2"})
        await run_in_threadpool(repository.save_explanation, record)
        logger.info(
            "Horary explanation validated analysis=%s prompt=%s model=%s outcome=%s",
            record.analysis_sha256, record.prompt_version, record.model, record.validation_status,
        )
    except ExplanationError as exc:
        logger.warning("Horary explanation rejected analysis=%s code=%s", analysis_sha256, exc.code)
        return chart_summary(completed, reason=exc.code)
    except PersistenceFailure:
        logger.exception("Horary explanation persistence failure")
        return error_response(500, "HORAR_PERSISTENCE_FAILURE", "explanation",
                              "The explanation could not be stored.")
    except Exception:
        logger.exception("Horary explanation provider failure")
        return chart_summary(completed, reason="AI_EXPLANATION_PROVIDER_UNAVAILABLE")
    response = record.model_dump(mode="json")
    # Keep the deterministic client contract available even when the AI
    # narrator succeeds.  The narrator remains wording-only; this projection
    # is derived from the immutable Engine snapshot.
    response["user_result"] = build_user_result(completed)
    response=attach_chart_interpretation(completed, response)
    if recovered_sections is not None:
        response["chart_interpretation"].update(recovered_sections)
        response["chart_interpretation"]["mode"]="AI_VALIDATED_SECTIONS"
    # HORAR_CHRONOLOGY_V30_V32
    from services.horary.chronology_v30_v32 import coverage
    view=response.get("chart_interpretation")
    if isinstance(view,dict):view["ai_coverage_v32"]=coverage(view,response.get("validation_status"))
    return response



# HORAR_EXPERT_INTERPRETATION_V22
@router.post("/analyses/{analysis_sha256}/expert-interpretation")
async def expert_interpretation_v22(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    repository=getattr(request.app.state,"horary_repository",None)
    if repository is None:return unavailable()
    try:
        completed=await run_in_threadpool(repository.get,analysis_sha256)
    except (PersistenceFailure,StoredAnalysisIntegrityFailure):
        return error_response(500,"HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE","expert_interpretation","Saved analysis could not be verified.")
    if completed is None:
        return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","expert_interpretation","Analysis was not found.")
    # HORAR_MODERN_VOC_API_GATE_V1
    from services.horary.modern_voc_gate import completed_gate
    voc_gate=completed_gate(completed)
    if voc_gate['blocked']:
        return JSONResponse(status_code=409,content={'status':'BLOCKED','code':'MOON_VOID_OF_COURSE','stage':'consultation_gate','message':voc_gate['warning'],'consultation_gate':voc_gate})
    from services.horary.chart_explanation import enrich_payload,parameter_only_payload
    # HORAR_EXPERT_PROSE_V24
    from services.horary.expert_prose_v24 import interpret
    try:
        payload=enrich_payload(completed,build_grounding_payload(completed))
    except ExplanationError:
        payload=parameter_only_payload(completed)
        sig=completed.analysis.significators or {}
        payload=payload.model_copy(update={k:sig.get(k) for k in ("querent","quesited","moon")})
    # HORAR_MODERN_CLIENT_PLAN_V1
    from services.horary.modern_client_narrative import interpret as interpret_modern_client
    result=await run_in_threadpool(interpret_modern_client,completed,payload,getattr(request.app.state,"horary_explanation_provider",None),interpret)
    # HORAR_EXPERT_ARCHIVE_PERSISTENCE_V1
    from services.horary.expert_archive_v1 import complete_response
    return await run_in_threadpool(complete_response,repository,analysis_sha256,result)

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


# HORAR_V47_EXPERIENCE: no new model requests; reuse validated saved records.
@router.get("/experience/workspace", include_in_schema=False)
async def experience_workspace_v47(request: Request):
    """Separate operator page; never modify the live chart/rendering workspace."""
    denied=await _experience_access_v47(request)
    if denied is not None:return denied
    from fastapi.responses import HTMLResponse
    response=HTMLResponse("""<!doctype html>
<html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>HORAR · HYBRID V3 · Експертна пам'ять</title></head>
<body><main><p><a href="/horary">Повернутися до HORAR</a></p>
<h1>HYBRID V3 · Експертна пам'ять V4.7</h1>
<p>DeepSeek — лише джерело збережених прикладів. Пам'ять використовується тільки локальним HYBRID V3, без зміни ваг чи вибору провайдера.</p>
<p id="horar-experience-v47-provider" role="status">Перевірка активного провайдера…</p>
<section id="horar-experience-v47-root"></section>
<script type="module" src="/static/js/horary-experience-v47.js?v=standalone-v2"></script>
</main></body></html>""")
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    return response

@router.get("/experience/queue")
async def experience_queue_v47(request: Request, state: str=Query(default="PENDING"), limit: int=Query(default=30,ge=1,le=50)):
    denied=await _experience_access_v47(request)
    if denied is not None:return denied
    repository=request.app.state.horary_repository
    try:return await run_in_threadpool(experience_v47.review_queue,repository,state,limit)
    except experience_v47.ReviewError as exc:
        return error_response(422,str(exc),"experience","Invalid review queue request.")

@router.get("/analyses/{analysis_sha256}/experience")
async def experience_candidates_v47(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],
    request: Request,
    explanation_id: str | None=Query(default=None,max_length=128),
):
    denied=await _experience_access_v47(request)
    if denied is not None:return denied
    repository=request.app.state.horary_repository
    try:return await run_in_threadpool(experience_v47.review_candidates,repository,analysis_sha256,explanation_id)
    except experience_v47.ReviewError as exc:
        return error_response(404 if str(exc)=="ANALYSIS_NOT_FOUND" else 422,str(exc),"experience","Stored analysis unavailable.")

@router.post("/analyses/{analysis_sha256}/experience")
async def experience_review_v47(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],
    payload: experience_v47.ReviewInput,
    request: Request,
):
    denied=await _experience_access_v47(request)
    if denied is not None:return denied
    repository=request.app.state.horary_repository
    try:return await run_in_threadpool(experience_v47.review,repository,analysis_sha256,payload)
    except experience_v47.RevisionConflict as exc:
        return error_response(409,str(exc),"experience","Review changed; reload before saving.")
    except experience_v47.ReviewError as exc:
        return error_response(404 if str(exc) in {"ANALYSIS_NOT_FOUND","TEACHER_RECORD_NOT_FOUND"} else 422,
                              str(exc),"experience","Review was not saved; check source, evidence and redaction.")

@router.get("/subject-relationships")
async def subject_relationships():
    from horary_engine.subject_perspective import RELATIONSHIPS, certified_subject_house
    return {role: certified_subject_house(role) for role in RELATIONSHIPS}


@router.get("/provider-status")
async def provider_status(request: Request):
    """Read-only identity for local integration audits; never disclose keys."""
    names=("horary_semantic_provider_v2","horary_explanation_provider","horary_house_assistant_provider")
    providers={}
    for name in names:
        provider=getattr(request.app.state,name,None)
        providers[name]=getattr(provider,"provider_kind",type(provider).__name__) if provider is not None else "DISABLED"
    local=all(v=="HYBRID_V3_TRIAL" for v in providers.values())
    return {"providers":providers,"local_trial_active":local,"deepseek_fallback_allowed":False if local else None,
            "production_ready":False if local else None}


@router.post("/house-assistant", response_model=QuestionTargetRecommendation)
async def house_assistant(payload: HouseAssistantRequest, request: Request):
    try:
        if payload.clarification is not None:
            result = await house_clarification.advance(payload, request, _resolve_house_recommendation)
            return await _horar_expert_advice_v1(_modern_house_primary_v1(attach_dual_doctrine_recommendations(apply_explicit_lilly_role(result, payload.known_subject_role)),payload), payload) if isinstance(result, QuestionTargetRecommendation) else result
        # HORAR_DERIVED_OWNER_V65
        from services.horary.derived_owner_v65 import normalize_owner, guard_recommendation
        payload = normalize_owner(payload)
        recommendation = await _resolve_house_recommendation(payload, request)
        if isinstance(recommendation, QuestionTargetRecommendation):
            recommendation = apply_explicit_lilly_role(recommendation, payload.known_subject_role)
            recommendation = guard_recommendation(recommendation, payload)
            # HORAR V3: single-pass semantic recommendation.
            # Do not start an automatic clarification conversation.
            # Preserve unresolved statuses and certified house boundaries.
            recommendation = recommendation.model_copy(update={
                "clarification": None,
                "clarification_required": False,
                "missing_fields": [],
                "ambiguity_fields": [],
            })
            # HORAR_SEMANTIC_ENVELOPE_V10
            # Graph and legacy branches share the request-owned metadata.
            # Do not let schema defaults erase the original timing intent.
            intent = classify_timing_intent(payload.question)
            graph = (recommendation.semantic_graph or {}).get("graph") or {}
            # Preserve a multilingual timing request not recognized by the legacy lexical classifier.
            if intent == "NONE" and graph.get("timing_intent") in {"WHEN","TIME_UNTIL","BY_DEADLINE","WITHIN_PERIOD","DURATION","REMAINING_DURATION","WHEN_DID_IT_HAPPEN","TIME_SINCE","AMBIGUOUS"}:
                intent = graph["timing_intent"]
            updates = {
                "timing_intent": intent,
                "timing_requested": intent != "NONE",
                "event_semantics": classify_event_semantics(payload.question),
            }
            if payload.questioner_perspective != "UNRESOLVED":
                updates["questioner_perspective"] = payload.questioner_perspective
            if (payload.subject_mode != "OTHER" and recommendation.subject_perspective is None
                    and payload.subject_perspective is not None):
                updates["subject_perspective"] = payload.subject_perspective
            recommendation = recommendation.model_copy(update=updates)
            # attach_dual_doctrine_recommendations refreshes the hash after
            # attaching both projections. No house or judgment is invented.
            return await _horar_expert_advice_v1(_modern_house_primary_v1(attach_dual_doctrine_recommendations(recommendation),payload), payload)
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
                                      "Семантичний провайдер недоступний; оберіть дім вручну.")
            if (
                os.environ.get("HORARY_GRAPH_V3_ENABLED", "1") == "1"
                and callable(getattr(semantic_provider, "classify_graph", None))
            ):
                try:
                    contextual = getattr(semantic_provider, "classify_graph_with_context", None)
                    if callable(contextual):
                        from services.horary.derived_owner_v65 import operator_context
                        context = operator_context(payload)
                        graph = await run_in_threadpool(contextual, payload.question, context)
                    else:
                        from services.horary.derived_owner_v65 import explicit_other
                        if explicit_other(payload):
                            return error_response(503, "HOUSE_CONTEXT_PROVIDER_REQUIRED", "house_assistant",
                                "Потрібен AI-провайдер, що приймає контекст кверента та третьої особи.")
                        graph = await run_in_threadpool(
                            semantic_provider.classify_graph, payload.question
                        )
                    if not isinstance(graph, SemanticQuestionGraph):
                        raise TypeError("Invalid SemanticQuestionGraph")
                except Exception as exc:
                    logger.exception("HORAR_GRAPH_V3_FAILURE")
                    # HORAR_PROVIDER_ERRORS_V17: distinguish transport failures.
                    if isinstance(exc,SemanticProviderError) and str(exc).startswith("GRAPH_TRANSPORT_ERROR:"):
                        balance=str(exc).endswith(":402")
                        return error_response(503,
                            "HOUSE_SEMANTIC_PROVIDER_BALANCE_REQUIRED" if balance else "HOUSE_SEMANTIC_PROVIDER_TRANSPORT_ERROR",
                            "house_assistant",
                            "DeepSeek: недостатньо коштів на API-балансі (HTTP 402)." if balance else
                            "DeepSeek: помилка з’єднання або HTTP API. Перевірте доступність провайдера.")
                    if getattr(semantic_provider,"provider_kind",None)=="HYBRID_V3_TRIAL":
                        return error_response(503,"HOUSE_HYBRID_V3_SEMANTIC_REJECTED","house_assistant",
                            "Локальний HYBRID V3 не пройшов семантичну перевірку. Автоматичного переходу на DeepSeek немає.")
                    return error_response(
                        503,
                        "HOUSE_SEMANTIC_GRAPH_PROVIDER_INVALID",
                        "house_assistant",
                        "Помилка семантичного графа; оберіть дім вручну.",
                    )
                # Verify explicit career/income coverage before signing the
                # recommendation. The original question and owner remain intact.
                from services.horary.employment_income_coverage_v1 import normalize as normalize_employment_income
                graph = normalize_employment_income(graph, payload)
                from services.horary.relocation_comparison_v1 import normalize as normalize_relocation
                graph = normalize_relocation(graph, payload)
                def bind_graph(result):
                    # Preserve question intent and identity in the signed recommendation.
                    return validate_recommendation(result.model_copy(update={
                        "semantic_graph": {"source_question": payload.question,
                                           "graph": graph.model_dump(mode="json"),
                                           **({"provider_quality_status":"UNQUALIFIED_TRIAL","provider":"HYBRID_V3_TRIAL"}
                                              if getattr(semantic_provider,"provider_kind",None)=="HYBRID_V3_TRIAL" else {})},
                        "recommendation_hash": None,
                    }))
                # Explicit person questions must not fall through to the
                # legacy V2.1 classifier which assigns financial_owner=q.
                from services.horary.derived_owner_v65 import explicit_other
                if explicit_other(payload) and payload.known_subject_role not in {"RULER", "FOREIGN_RULER"}:
                    return bind_graph(resolve_semantic_graph(graph, payload))
                if graph.subject_scope in {"PUBLIC_EVENT", "NON_PERSON"} or graph.matter_code == "NO_CERTIFIED_RULE":
                    specialized = payload.subject_entity_v2_1 or classify_subject_entity_v21(
                        payload.question,
                        questioner_role=payload.questioner_perspective,
                        armed_contact_home_side=payload.armed_contact_home_side,
                    )
                    if (specialized.proposition_type != "EVENT_OCCURRENCE"
                        or specialized.matter != "UNRESOLVED"):
                        result = recommendation_from_subject_entity_v21(specialized)
                        # HORAR_SEMANTIC_TRANSPORT_V231: retain the backend
                        # semantic graph required by the production form.
                        if specialized.proposition_type in {
                            "WAR_START","WAR_END","ARMED_CONTACT_BETWEEN_SIDES",
                        }:
                            result=result.model_copy(update={
                                "semantic_result":specialized,
                                "event_semantics":classify_event_semantics(payload.question),
                                "questioner_perspective":payload.questioner_perspective,
                            })
                        # Preserve certified and genuinely multi-role paths.
                        # A generic unresolved single-target probe must not
                        # swallow an independently validated advisory.
                        candidate = resolve_semantic_graph(graph, payload)
                        if ("OPEN_HOUSE_ADVISORY_V1" in candidate.reason_codes
                            and result.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
                            and result.house_source == "UNSUPPORTED"
                            and not result.role_bindings
                            and not result.evidence_role_bindings
                            and not result.supporting_role_bindings
                            and not result.role_requirements
                            and specialized.proposition_type == "EVENT_OCCURRENCE"
                            and specialized.counterparty is None):
                            return bind_graph(candidate)
                        return bind_graph(result.model_copy(update={
                            "clarification": None,
                            "clarification_required": False,
                            "missing_fields": [],
                            "ambiguity_fields": [],
                        }))
                return bind_graph(resolve_semantic_graph(graph, payload))

            from services.horary.derived_owner_v65 import explicit_other
            if explicit_other(payload):
                return error_response(503, "HOUSE_CONTEXT_PROVIDER_REQUIRED", "house_assistant",
                    "Семантичний граф з контекстом форми необхідний для питання про іншу особу.")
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


@router.get("/chart-moment")
async def chart_moment(request: Request, zone: str = Query(...)):
    try:
        instant = _server_now().astimezone(ZoneInfo(zone))
    except (ValueError, KeyError):
        return error_response(422, "REQUEST_VALIDATION_ERROR", "provenance", "Invalid timezone.")
    return {"datetime": instant.isoformat(), "timezone": zone}


@router.post("/cases/calculate")
async def calculate_and_save(payload: ChartCalculationRequest, request: Request):
    """Run the canonical calculation and persist one coherent case snapshot."""
    # HORAR_SUBJECT_BINDING_V85: validate new input before chart/DB work.
    from services.horary.subject_binding_v85 import normalize_manual_subject, SubjectBindingError
    try:
        payload = normalize_manual_subject(payload)
    except SubjectBindingError as exc:
        return error_response(422, "SUBJECT_BINDING_REQUIRED_V85", "subject_perspective", str(exc))
    worker = getattr(request.app.state, "horary_worker", None)
    repository = getattr(request.app.state, "horary_repository", None)
    database = getattr(request.app.state, "case_database", None)
    if worker is None or repository is None or database is None:
        return unavailable()
    from services.horary.manual_childbearing_house_v1 import normalize as _normalize_childbearing_house_v1
    payload = _normalize_childbearing_house_v1(payload)  # HORAR_MANUAL_CHILD_BEARING_HOUSE_V1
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
                "monitoring_id": monitoring_id, "analysis": result, "chart_event": payload.event.model_dump(mode="json")}
    if matter_identity is not None:
        def _result_value(value):
            analysis = value.get("analysis") if isinstance(value, dict) else getattr(value, "analysis", None)
            if analysis is None:
                return None
            from services.horary.modern_primary_bridge import primary_projection
            primary = primary_projection(analysis)
            judgment = primary.get("judgment")
            if isinstance(judgment, dict):
                return (judgment.get("outcome_status") or judgment.get("status")) if primary["historical"] else judgment.get("status")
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

# HORAR_LIVE_CHART_V1: no provider, analysis worker, or repository write.
from services.horary.live_chart import LiveChartRequest, LiveChartBusy, calculate_live_chart

@router.post("/chart/preview")
async def preview_live_chart(payload: LiveChartRequest, request: Request):
    try:
        return await run_in_threadpool(calculate_live_chart, payload)
    except LiveChartBusy:
        return error_response(503, "HORAR_PREVIEW_BUSY", "chart_preview", "Chart preview is busy.")
    except (ValueError, RuntimeError) as exc:
        logger.warning("HORAR_PREVIEW_FAILED type=%s", type(exc).__name__)
        return error_response(422, "HORAR_PREVIEW_CALCULATION_FAILED", "chart_preview",
                              "Unable to calculate chart for the selected moment and location.")



# HORAR_CLIENT_PDF_ARCHIVE_V8
from services.horary.client_pdf_archive_v8 import report_identity as _client_report_identity_v8, save_report as _save_client_report_v8

@router.get("/analyses/{analysis_sha256}/client-report-identity")
async def horar_client_report_identity_v8(analysis_sha256: str, request: Request):
    return await _client_report_identity_v8(request,analysis_sha256)

@router.post("/analyses/{analysis_sha256}/client-report")
async def horar_client_report_save_v8(analysis_sha256: str, request: Request):
    return await _save_client_report_v8(request,analysis_sha256)




# HORAR_CLIENT_PDF_SVG_V11
from services.horary.client_pdf_archive_v8 import prepare_report_svg_v11,read_report_svg_v11

@router.post("/client-report-svg")
async def horar_prepare_report_svg_v11(request:Request):
    return await prepare_report_svg_v11(request)

@router.get("/client-report-svg/{token}")
async def horar_read_report_svg_v11(token:str,request:Request):
    return await read_report_svg_v11(request,token)


# HORAR_MODERN_HOUSE_PRIMARY_V1
from services.horary.modern_house_primary_v1 import apply_primary as _modern_house_primary_v1

# HORAR_EXPERT_ARCHIVE_PERSISTENCE_V1
@router.get("/analyses/{analysis_sha256}/expert-interpretation")
async def get_saved_expert_v1(
    analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)],
    request: Request,
):
    repository=getattr(request.app.state,"horary_repository",None)
    if repository is None:return unavailable()
    try:
        completed=await run_in_threadpool(repository.get,analysis_sha256)
        if completed is None:return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","expert_interpretation","Analysis was not found.")
        from services.horary.modern_voc_gate import completed_gate
        gate=completed_gate(completed)
        if gate["blocked"]:
            return JSONResponse(status_code=409,content={"status":"BLOCKED","code":"MOON_VOID_OF_COURSE","stage":"consultation_gate","message":gate["warning"],"consultation_gate":gate})
        from services.horary.expert_archive_v1 import latest
        saved=await run_in_threadpool(latest,repository,analysis_sha256)
        return saved if saved is not None else {"analysis_sha256":analysis_sha256,"expert_interpretation":None,"expert_generation":None}
    except PersistenceFailure:
        return error_response(500,"HORAR_EXPERT_ARCHIVE_FAILURE","expert_interpretation","Saved Expert generation could not be verified.")

# HORAR_HOUSE_EXPERT_ADVISORY_V1
from services.horary.house_expert_advisory_v1 import enrich as _horar_expert_advice_v1

# HORAR_BENEFIT_HARM_MOMENT_V1
_previous_capture_chart_moment_v1=_capture_chart_moment
def _capture_chart_moment(payload):
    resolved=_previous_capture_chart_moment_v1(payload)
    if isinstance(resolved,ChartCalculationRequest):
        from services.horary.chart_moment_v1 import moment_packet
        md=dict(resolved.semantic_metadata)
        md["chart_moment_v1"]=moment_packet(resolved)
        return resolved.model_copy(update={"semantic_metadata":md})
    return resolved


# HORAR_ARCHIVE_REPAIR_V2
@router.get("/analyses/{analysis_sha256}/archive-current",response_model=CompletedAnalysis)
async def get_archive_current_v2(analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],request: Request):
    repository=getattr(request.app.state,"horary_repository",None)
    if repository is None:return unavailable()
    from services.horary.archive_repair_v2 import current
    result=await run_in_threadpool(current,repository,analysis_sha256)
    if result is None:return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","archive","Analysis was not found.")
    return result

@router.post("/analyses/{analysis_sha256}/archive-repair",response_model=CompletedAnalysis)
async def repair_archive_v2(analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],request: Request):
    repository=getattr(request.app.state,"horary_repository",None)
    worker=getattr(request.app.state,"horary_worker",None)
    if repository is None or worker is None:return unavailable()
    from services.horary.archive_repair_v2 import current,prepare,persist,primary_error,verify
    try:
        existing=await run_in_threadpool(current,repository,analysis_sha256)
        if existing is None:return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","archive","Analysis was not found.")
        if existing.analysis_sha256!=analysis_sha256:return existing
        if not primary_error(existing):
            return error_response(409,"HORAR_ARCHIVE_REPAIR_NOT_REQUIRED","archive","Only a technical calculation error requires repair.")
        old,stored=await run_in_threadpool(prepare,repository,analysis_sha256)
        result=await worker.execute(stored)
        verify(old,result)
        return await run_in_threadpool(persist,repository,old,stored,result)
    except CapacityExhausted:
        return error_response(503,"HORAR_CAPACITY_EXHAUSTED","archive","Calculation capacity exhausted.")
    except CalculationTimeout:
        return error_response(504,"HORAR_CALCULATION_TIMEOUT","archive","Calculation timed out.")
    except (ValueError,LookupError) as exc:
        logger.warning("HORAR archive repair refused: %s",str(exc)[:240])
        return error_response(409,"HORAR_ARCHIVE_REPAIR_UNAVAILABLE","archive","Original chart could not be repaired without changing its identity.")
    except (WorkerFailure,PersistenceFailure,StoredAnalysisIntegrityFailure):
        logger.exception("HORAR archive repair failure")
        return error_response(500,"HORAR_ARCHIVE_REPAIR_FAILURE","archive","Archive repair failed.")


# HORAR_VOC_CLIENT_EXPLANATION_V1
async def _voc_client_v1(analysis_sha256,request,generate_new):
    repository=getattr(request.app.state,"horary_repository",None)
    if repository is None:return unavailable()
    from services.horary import voc_client_explanation_v1 as voc
    try:
        completed=await run_in_threadpool(repository.get,analysis_sha256)
        if completed is None:return error_response(404,"HORAR_ANALYSIS_NOT_FOUND","voc_explanation","Analysis was not found.")
        try:voc.require_voc(completed)
        except ValueError:return error_response(409,"VOC_NOT_CONFIRMED","voc_explanation","Confirmed VOC required.")
        old=await run_in_threadpool(voc.latest,repository,completed)
        if not generate_new:
            return old or {"analysis_sha256":analysis_sha256,"mode":"SERVER_VOC_EXPLANATION","label":voc.LABEL,"explanation":voc.fallback(),"generation_id":None}
        provider=getattr(request.app.state,"horary_explanation_provider",None)
        try:return await run_in_threadpool(voc.generate,repository,completed,provider)
        except Exception as exc:
            logger.warning("VOC descriptive generation failed: %s",type(exc).__name__)
            if old:return {**old,"generation_attempt":"REJECTED_PREVIOUS_RETAINED"}
            return error_response(502,"VOC_AI_GENERATION_FAILED","voc_explanation","AI descriptive explanation was not accepted.")
    except Exception:
        logger.exception("VOC archive explanation failure")
        return error_response(500,"VOC_ARCHIVE_FAILURE","voc_explanation","Stored VOC explanation could not be verified.")

@router.get("/analyses/{analysis_sha256}/voc-explanation")
async def get_voc_client_v1(analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],request: Request):
    return await _voc_client_v1(analysis_sha256,request,False)

@router.post("/analyses/{analysis_sha256}/voc-explanation")
async def post_voc_client_v1(analysis_sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64)],request: Request):
    return await _voc_client_v1(analysis_sha256,request,True)
