"""Canonical engine composition, with narrowly identified unsupported states."""

from datetime import timezone, timedelta
from zoneinfo import ZoneInfo
from dataclasses import asdict, dataclass, replace

from horary_engine.event import HoraryEvent as EngineEvent
from horary_engine.chart import build_chart_from_event
from horary_engine.houses import resolve_radical_house, resolve_turned_house
from horary_engine.integration import resolve_chart_significators, resolve_canonical_event_significators
from horary_engine.chart_perfection import evaluate_chart_perfection
from horary_engine.perfection_enumeration import enumerate_future_perfections
from horary_engine.judgment_evaluator import evaluate_final_judgment
from horary_engine.judgment_input import JudgmentInput
from horary_engine.question_target import PropositionType, StructuredQuestionTarget
from horary_engine.company_payment import evaluate_company_payment, CompanyPaymentSubtype
from horary_engine.reception import evaluate_mutual_reception
from horary_engine.significator_condition import evaluate_significator_essential_condition
from horary_engine.significator_motion_condition import evaluate_significator_motion_condition
from horary_engine.significator_aspects import resolve_significator_aspect
from horary_engine.horary_orb import aspect_orb_evidence
from horary_engine.dynamic_ephemeris import (
    find_dynamic_exact_aspect,
    find_first_dynamic_sign_ingress,
    find_first_dynamic_station,
)
from horary_engine.moon_chronology import certify_moon_chronology
from horary_engine.moon_voc import certify_moon_void_of_course
from horary_engine.moon_contact_evidence import build_next_moon_contact_evidence
from horary_engine.intervening_events import scan_intervening_aspect_events
from horary_engine.perfection import DirectPerfectionCandidate
from horary_engine.horary_orb import LILLY_PLANETARY_MOIETY_V1
from horary_engine.direct_timing_evidence import build_direct_timing_evidence
from horary_engine.symbolic_time_policy import (
    NaturalTimeScale, NaturalTimeScaleDecision, NaturalTimeScaleSource,
    resolve_symbolic_direct_timing, resolve_symbolic_timing,
)
from horary_engine.calendar_projection import project_symbolic_timing
from horary_engine.translation_timing_evidence import build_translation_timing_evidence
from horary_engine.collection_timing_evidence import build_collection_timing_evidence
from horary_engine.lilly_direct_timing import resolve_lilly_direct_timing
from horary_engine.frawley_direct_timing import resolve_frawley_direct_timing
from horary_engine.dual_timing_inputs import (
    JudgmentSource as EngineJudgmentSource,
    TimingUnit as EngineTimingUnit,
    LillyTimingJudgmentInput,
    FrawleyCandidateUnitRange,
    FrawleyVolitionInput,
    FrawleyApplyingPlanetInput,
    VolitionState,
)

from horary_engine.application import orchestrate_temporal_judgment
from horary_engine.question_temporal import (
    HorizonUnit,
    QuestionTemporalContext,
    RelativeHorizon,
)

from .config import LIMITATIONS, engine_identity
from .models import (
    CompletedAnalysis, HoraryAnalysisPayloadV1, HoraryAnalysisRequest,
    HoraryAnalysisResult, IntegrationError, RadicalHouseRequest,
    UnexpectedEngineFailure, UnsupportedEngineState,
    AnalysisDoctrineProvenance, MechanismDoctrineProvenance,
    TimingIntent,
)
from .house_assistant import (
    classify_timing_intent,
    classify_event_semantics,
    deterministic_recommendation,
    question_subject_perspective,
    validate_subject_house,
)
from .subject_entity_v21 import classify_subject_entity_v21
from .dual_timing import build_dual_timing_candidates
from .event_contract import HoraryEvent, normalize_blockers, timing_admission
from .timing_system_persistence import build_timing_system_results
from .serialization import analysis_sha256, serialize_structure
from .armed_contact import bind_armed_contact_roles, evaluate_armed_contact
from .doctrine_registry import resolve_doctrine
from .multi_role import resolve_directional_proposition
from .directional_public_event import evaluate_directional_public_event
from .war_start import (
    evaluate_war_start_threshold,
    derive_c99_positive_event_evidence,
    build_c101_event_topology,
    enumerate_certified_proposition_events,
    classify_negotiation_state,
)


@dataclass(frozen=True)
class _TimingUnavailable:
    system: str
    route_id: str | None = None
    status: str = ""
    reason_codes: tuple[str, ...] = ()
    doctrine_version: str | None = None

    def to_dict(self):
        doctrine = self.doctrine_version or {
            "LILLY": "HORAR_LILLY_TIMING_DOCTRINE_V1",
            "FRAWLEY": "HORAR_FRAWLEY_TIMING_DOCTRINE_V1",
            "ENGINE": "C68_CANONICAL_TIMING_GATE",
        }.get(self.system, "C68_CANONICAL_TIMING_GATE")
        return {
            "system": self.system,
            "route_id": self.route_id,
            "status": self.status,
            "reason_codes": list(self.reason_codes or ((self.status,) if self.status else ())),
            "doctrine_version": doctrine,
            "mechanism": "CANONICAL_EVENT_GATE",
        }


def _unsupported_candidate(exc: Exception) -> str | None:
    """Identify the actual scanner guard; never classify by message alone.

    Horar currently exposes ValueError, not a typed exception. Read only the
    original scanner frame's candidate for diagnostics. Do not rerun candidate
    calculation, retain traceback frames, or serialize frame locals.
    """
    if type(exc) is not ValueError or str(exc) != (
        "intervening-event scan requires DIRECT_PERFECTION_CANDIDATE"
    ):
        return None
    traceback = exc.__traceback__
    while traceback is not None:
        if traceback.tb_frame.f_code is scan_intervening_aspect_events.__code__:
            candidate = traceback.tb_frame.f_locals.get("candidate")
            if isinstance(candidate, DirectPerfectionCandidate) and not candidate.is_candidate:
                return candidate.status
        traceback = traceback.tb_next
    return None


def _engine_source(value):
    return EngineJudgmentSource(value.value if hasattr(value, "value") else value)


def _lilly_inputs(request, evidence, intent, event):
    results = []
    for item in request.lilly_timing_inputs:
        judgment = LillyTimingJudgmentInput(
            route_id=item.route_id,
            matter_scale=item.matter_scale,
            selected_unit=None if item.selected_unit is None else EngineTimingUnit(item.selected_unit.value),
            selected_range=tuple(EngineTimingUnit(value.value) for value in item.selected_range),
            mixed_indicator_judgment=item.mixed_indicator_judgment,
            source=_engine_source(item.source), accepted=item.accepted,
            reason=item.reason, doctrine_version=item.doctrine_version,
        )
        results.append(resolve_lilly_direct_timing(
            evidence, judgment, intent=intent, reference_epoch=event.utc_datetime,
            timezone_name=event.timezone_name,
        ))
    return results


def _canonical_timing_projection(canonical_event):
    """Return the immutable, route-owned evidence projection for legacy APIs.

    The upstream Lilly/Frawley resolvers predate ``TimingEvent`` and accept a
    route evidence mapping.  This projection is deliberately created only from
    an admitted canonical event; it carries the canonical identity and never
    discovers a route or an event itself.
    """
    if canonical_event is None or not canonical_event.timing_eligible:
        return None
    timing_event = canonical_event.timing_event()
    if timing_event is None or timing_event.source_event_id != canonical_event.event_id:
        return None
    raw = dict((canonical_event.timing_context or {}).get("raw_timing_evidence") or {})
    route = canonical_event.selected_perfection_route
    if not raw or not route:
        return None
    if route == "TRANSLATION_OF_LIGHT":
        raw = {
            **raw,
            "mechanism": "TRANSLATION",
            "querent": raw.get("source_significator"),
            "quesited": raw.get("target_significator"),
            "aspect": raw.get("source_aspect") or raw.get("target_aspect"),
            "raw_arc_distance_deg": raw.get("raw_arc_distance_deg"),
            "exact_astronomical_contact_utc": raw.get("target_exact_astronomical_utc"),
            "applying_planet": raw.get("translator"),
            "querent_sign": raw.get("source_sign"),
            "quesited_sign": raw.get("target_sign"),
            "querent_house": raw.get("source_house"),
            "quesited_house": raw.get("target_house"),
            "querent_house_condition": raw.get("source_house_condition"),
            "quesited_house_condition": raw.get("target_house_condition"),
            "querent_speed_deg_per_day": raw.get("source_signed_speed"),
            "quesited_speed_deg_per_day": raw.get("target_signed_speed"),
        }
    elif route == "COLLECTION_OF_LIGHT":
        raw = {
            **raw,
            "mechanism": "COLLECTION",
            "querent": raw.get("primary_a"),
            "quesited": raw.get("primary_b"),
            "aspect": raw.get("primary_a_aspect") or raw.get("primary_b_aspect"),
            "raw_arc_distance_deg": raw.get("raw_arc_distance_deg"),
            "exact_astronomical_contact_utc": raw.get("second_exact_astronomical_utc"),
            "applying_planet": raw.get("collector"),
            "querent_sign": raw.get("primary_a_sign"),
            "quesited_sign": raw.get("primary_b_sign"),
            "querent_house": raw.get("primary_a_house"),
            "quesited_house": raw.get("primary_b_house"),
            "querent_house_condition": raw.get("primary_a_house_condition"),
            "quesited_house_condition": raw.get("primary_b_house_condition"),
            "querent_speed_deg_per_day": raw.get("primary_a_signed_speed"),
            "quesited_speed_deg_per_day": raw.get("primary_b_signed_speed"),
        }
    # The legacy timing resolvers use the certified route identity carried by
    # their evidence (the direct perfection hash).  Keep that identity in the
    # immutable projection; replacing it with the generic route label would
    # make an otherwise valid accepted timing judgment fail its route identity
    # check.  The canonical route itself remains available separately on the
    # TimingEvent and ``canonical_route`` below.
    raw["route_id"] = raw.get("route_id") or timing_event.timing_context.get("route_id")
    raw["source_event_id"] = timing_event.source_event_id
    raw["timing_event_id"] = timing_event.timing_event_id
    raw["canonical_route"] = route
    return raw


def _frawley_inputs(request, evidence, intent, event):
    results = []
    for item in request.frawley_timing_inputs:
        range_input = item.candidate_unit_range
        candidate = None if range_input is None else FrawleyCandidateUnitRange(
            short_unit=EngineTimingUnit(range_input.short_unit.value),
            middle_unit=EngineTimingUnit(range_input.middle_unit.value),
            long_unit=EngineTimingUnit(range_input.long_unit.value),
            source=_engine_source(range_input.source), accepted=range_input.accepted,
            reason=range_input.reason, doctrine_version=range_input.doctrine_version,
        )
        volition_input = item.volition
        volition = None if volition_input is None else FrawleyVolitionInput(
            state=VolitionState(volition_input.state.value), source=_engine_source(volition_input.source),
            accepted=volition_input.accepted, reason=volition_input.reason,
            reception_evidence=tuple(volition_input.reception_evidence),
        )
        applying = FrawleyApplyingPlanetInput(
            route_id=item.route_id, planet=item.applying_planet,
            source=_engine_source(item.applying_planet_source),
            accepted=item.applying_planet_accepted, reason=item.applying_planet_reason,
        )
        results.append(resolve_frawley_direct_timing(
            evidence, applying, candidate, volition, intent=intent,
            reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
        ))
    return results



def _build_explicit_temporal_context(request, event):
    """Translate validated request horizon fields into canonical Horar context.

    NONE/no-horizon deliberately returns None so legacy behavior remains
    untouched. Calendar MONTH remains symbolic inside RelativeHorizon.
    """
    mode = getattr(request, "horizon_mode", None)

    if mode is None:
        return None

    mode_value = getattr(mode, "value", mode)

    if mode_value == "NONE":
        return None

    if mode_value == "RELATIVE":
        amount = getattr(request, "horizon_amount", None)
        unit = getattr(request, "horizon_unit", None)

        if amount is None or unit is None:
            raise ValueError(
                "RELATIVE requires horizon_amount and horizon_unit"
            )

        unit_value = getattr(unit, "value", unit)

        return QuestionTemporalContext.from_event(
            event,
            relative_horizon=RelativeHorizon(
                amount=float(amount),
                unit=HorizonUnit(unit_value),
            ),
        )

    if mode_value == "DEADLINE":
        deadline = getattr(request, "horizon_deadline", None)

        if deadline is None:
            raise ValueError(
                "DEADLINE requires horizon_deadline"
            )

        return QuestionTemporalContext.from_event(
            event,
            deadline=deadline,
        )

    raise ValueError(f"unsupported horizon_mode: {mode_value!r}")


# C154_F50_NAMED_PERSON_OWNERSHIP_V1
def _c154_f50_ownership_evidence(chart, request, house):
    subject = getattr(request, "subject_perspective", None)
    if subject is None or not getattr(subject, "accepted", False):
        return None
    base = getattr(subject, "subject_base_house", None)
    if base is None or not isinstance(base, int) or isinstance(base, bool) or not 1 <= base <= 12:
        return None
    event_house = house.radical_house
    # The certified generic resolver handles actual chart cusps; no invented signs.
    pair = resolve_canonical_event_significators(
        chart, base, event_house,
        principal_a_role="NAMED_PERSON", principal_b_role="EVENT_HOUSE",
    )
    querent = resolve_canonical_event_significators(
        chart, 1, event_house,
        principal_a_role="QUERENT", principal_b_role="EVENT_HOUSE",
    )
    return {
        "querent": serialize_structure(querent.querent),
        "named_person": serialize_structure(pair.querent),
        "event_house": serialize_structure(pair.quesited),
        "ownership_status": (
            "H1_SUBJECT_QUERENT_COLLISION" if base == 1
            else "DISTINCT_HOUSE_OWNERSHIP"
        ),
        "perfection_pair_certified": False,
        "doctrine_status": "DEATH_SPECIFIC_PERFECTION_PAIR_UNRESOLVED",
        "source": "EXPLICIT_SUBJECT_BASE_HOUSE",
    }


# C154_F51_SHADOW_EVENT_PERFECTION_V1
# C154_F53_EVENT_ADMISSION_V1

def _c154_f53_event_admission(diagnostic):
    """Advisory-only, fail-closed; mathematical evidence never certifies an event."""
    if not isinstance(diagnostic, dict):
        return {"status": "NOT_ADMITTED", "reason": "DIAGNOSTIC_UNAVAILABLE",
                "mathematical_calculation_allowed": False,
                "event_interpretation_allowed": False,
                "event_occurrence_certified": False, "timing_eligible": False}
    status = diagnostic.get("diagnostic_status")
    if diagnostic.get("ownership_status") != "DISTINCT_HOUSE_OWNERSHIP":
        reason = "OWNERSHIP_NOT_DISTINCT"
    elif status != "MATHEMATICAL_PERFECTION_EVALUATED":
        reason = status or "DIAGNOSTIC_NOT_EVALUATED"
    elif (diagnostic.get("subject_planet") != diagnostic.get("resolved_subject_planet")
          or diagnostic.get("event_planet") != diagnostic.get("resolved_event_planet")):
        reason = "OWNERSHIP_PLANET_MISMATCH"
    elif not isinstance(diagnostic.get("mathematical_perfection"), dict):
        reason = "MATHEMATICAL_EVIDENCE_MISSING"
    else:
        reason = "EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED"
    return {"status": "NOT_ADMITTED", "reason": reason,
            "mathematical_calculation_allowed": status == "MATHEMATICAL_PERFECTION_EVALUATED",
            "event_interpretation_allowed": False,
            "mathematical_diagnostic_status": status,
            "event_specific_doctrine_certified": False,
            "event_occurrence_certified": False,
            "timing_eligible": False,
            "contract_version": "C154_F53_EVENT_ADMISSION_V1"}


def _c154_f57_doctrine_engine_context(chart, *, doctrine, subject_house, event_house,
                                      additional_event_houses=(), reason=None):
    """Run the canonical mathematical evaluator in one isolated context."""
    try:
        pair = resolve_canonical_event_significators(
            chart, subject_house, event_house,
            principal_a_role=f"{doctrine}_SUBJECT",
            principal_b_role=f"{doctrine}_EVENT_HOUSE",
        )
        evidence = evaluate_chart_perfection(chart, pair)
        serialized = serialize_structure(evidence)
        relationship = resolve_significator_aspect(chart, pair)
        return {
            "aspect_geometry": relationship.geometry.to_dict() if relationship.geometry else {},
            "aspect_motion": relationship.motion.to_dict() if relationship.motion else {},
            "doctrine": doctrine,
            "status": "MATHEMATICAL_EVALUATED",
            "subject_house": subject_house,
            "event_house": event_house,
            "additional_event_houses": list(additional_event_houses),
            "significators": serialize_structure(pair),
            "perfection": serialized,
            "mathematical_calculation_allowed": True,
            "event_interpretation_allowed": False,
            "prediction_certified": False,
            "reason": reason or "EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",
        }
    except Exception as exc:
        return {
            "doctrine": doctrine,
            "status": "MATHEMATICAL_NOT_EVALUABLE",
            "subject_house": subject_house,
            "event_house": event_house,
            "additional_event_houses": list(additional_event_houses),
            "significators": None,
            "perfection": None,
            "mathematical_calculation_allowed": False,
            "event_interpretation_allowed": False,
            "prediction_certified": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }


def _c154_f59_doctrine_timing_diagnostic(context, doctrine, *, intent, event):
    """Run a doctrine timing evaluator against that context's own pair."""
    sig = context.get("significators") or {}
    direct = (context.get("perfection") or {}).get("direct") or {}
    evidence = {
        "route_id": None,
        "raw_arc_distance_deg": direct.get("primary_remaining_angular_distance_deg"),
        "querent": (sig.get("querent") or {}).get("planet"),
        "quesited": (sig.get("quesited") or {}).get("planet"),
        "aspect": direct.get("aspect_type"),
        "querent_sign": (sig.get("querent") or {}).get("cusp_sign"),
        "quesited_sign": (sig.get("quesited") or {}).get("cusp_sign"),
        "orb_policy_version": "LILLY_PLANETARY_MOIETY_V1",
    }
    if doctrine == "WILLIAM_LILLY":
        result = resolve_lilly_direct_timing(
            evidence, None, intent=intent,
            reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
        )
    else:
        result = resolve_frawley_direct_timing(
            evidence, None, None, None, intent=intent,
            reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
        )
    return [result.to_dict()]


def _c154_f60_aspect_diagnostic(chart, context, event):
    """Expose real future ephemeris evidence without admitting a judgment.

    The canonical engine deliberately keeps an applying aspect outside the
    Lilly moiety gate out of the direct-perfection candidate path.  F60 still
    needs the astronomical event itself, so this helper calls the canonical
    Swiss-Ephemeris root finder independently and records why it cannot be
    promoted to horary timing.
    """
    sig = context.get("significators") or {}
    direct = (context.get("perfection") or {}).get("direct") or {}
    a = (sig.get("querent") or {}).get("planet")
    b = (sig.get("quesited") or {}).get("planet")
    # HORAR_INTEGRATED_PIPELINE_V11: actual relationship, no fixed square.
    geometry = context.get("aspect_geometry") or {}
    motion = context.get("aspect_motion") or {}
    name = geometry.get("aspect_name")
    angle = geometry.get("aspect_angle_deg")
    result = {
        "aspect_name": name,
        "aspect_angle_deg": angle,
        "authority": "ASTRONOMICAL_EVIDENCE_ONLY",
        "search_horizon_days": 30.0,
        "planet_a": a,
        "planet_b": b,
        "astronomical_aspect_date": None,
        "astronomical_aspect_date_local": None,
        "time_from_chart_days": None,
        "degrees_to_exactness": direct.get("primary_remaining_angular_distance_deg"),
        "applying": bool(direct.get("mathematical_applying")),
        "application_in_orb": bool(direct.get("application_in_orb")),
        "perfection_admitted": False,
        "mathematical_direct_perfection_verified": bool(direct.get("direct_perfection_verified")),
        "horary_event_timing_candidate": None,
        "timing_rejection_reason": None,
        "retrograde_station": [],
        "sign_ingress": [],
        "intervening_aspects": [],
        "prohibition": [],
        "frustration": [],
    }
    if not a or not b:
        result["timing_rejection_reason"] = "SIGNIFICATORS_UNAVAILABLE"
        for diagnostic_key in ("retrograde_station", "sign_ingress"):
            result[diagnostic_key].sort(
                key=lambda item: str(item.get("planet", ""))
            )
        return result
    if a == b:
        result["timing_rejection_reason"] = "SELF_ASPECT_NOT_APPLICABLE"
        for diagnostic_key in ("retrograde_station", "sign_ingress"):
            result[diagnostic_key].sort(
                key=lambda item: str(item.get("planet", ""))
            )
        return result
    angles={"CONJUNCTION":0.0,"SEXTILE":60.0,"SQUARE":90.0,"TRINE":120.0,"OPPOSITION":180.0}
    if name not in angles or angle!=angles[name]:
        result["timing_rejection_reason"]="ASPECT_GEOMETRY_UNAVAILABLE"
        return result
    result["degrees_to_exactness"]=geometry.get("absolute_delta_deg")
    result["applying"]=bool(motion.get("mathematical_applying"))
    if motion.get("state")!="APPLYING":
        result["timing_rejection_reason"]="NO_APPLYING_PRIMARY_CONTACT"
        return result
    exact = find_dynamic_exact_aspect(chart,a,b,aspect_name=name,
                                      aspect_angle_deg=angle,max_days=30.0)
    if exact is None or not exact.dynamically_verified:
        result["timing_rejection_reason"]="NO_VERIFIED_CONTACT_IN_30_DAY_HORIZON"
        return result
    exact_utc = event.utc_datetime + timedelta(days=exact.time_from_chart_days)
    try:
        exact_local = exact_utc.astimezone(ZoneInfo(event.timezone_name))
    except Exception:
        exact_local = exact_utc
    result.update({
        "astronomical_aspect_date": exact_utc.isoformat(),
        "astronomical_aspect_date_local": exact_local.isoformat(),
        "time_from_chart_days": exact.time_from_chart_days,
        "exact_longitudes": {a: exact.longitude_a, b: exact.longitude_b},
        "exact_speeds_deg_per_day": {a: exact.speed_a, b: exact.speed_b},
        "signed_error_deg": exact.signed_error_deg,
        "dynamic_ephemeris_verified": exact.dynamically_verified,
    })
    # The doctrine context is explicitly diagnostic, not an admitted event.
    result["timing_rejection_reason"]="EVENT_INTERPRETATION_NOT_ADMITTED"
    horizon = max(exact.time_from_chart_days, 1e-6)
    for planet in {a, b}:
        station = find_first_dynamic_station(chart, planet, max_days=horizon)
        ingress = find_first_dynamic_sign_ingress(chart, planet, max_days=horizon)
        result["retrograde_station"].append(
            {"planet": planet, "event": serialize_structure(station) if station else None}
        )
        result["sign_ingress"].append(
            {"planet": planet, "event": serialize_structure(ingress) if ingress else None}
        )
    result["intervening_aspects"] = [{
        "status": "NOT_SCANNED",
        "reason": "NO_DIRECT_PERFECTION_CANDIDATE_BECAUSE_APPLICATION_IS_OUTSIDE_ORB",
    }]
    for diagnostic_key in ("retrograde_station", "sign_ingress"):
        result[diagnostic_key].sort(
            key=lambda item: str(item.get("planet", ""))
        )
    return result


def _c154_f51_shadow_perfection(chart, request, house):
    """Independent mathematical diagnostic; never an admitted event or timing."""
    ownership = _c154_f50_ownership_evidence(chart, request, house)
    if ownership is None:
        return None
    result = {
        "pair": "NAMED_PERSON_TO_EVENT_HOUSE",
        "subject_house": ownership["named_person"]["radical_house"],
        "event_house": ownership["event_house"]["radical_house"],
        "subject_planet": ownership["named_person"]["planet"],
        "event_planet": ownership["event_house"]["planet"],
        "ownership_status": ownership["ownership_status"],
        "perfection_pair_certified": False,
        "event_occurrence_certified": False,
        "timing_eligible": False,
        "doctrine_status": "EVENT_SPECIFIC_PERFECTION_DOCTRINE_UNRESOLVED",
    }
    if ownership["ownership_status"] != "DISTINCT_HOUSE_OWNERSHIP":
        result["diagnostic_status"] = "SUBJECT_QUERENT_COLLISION"
        result["event_admission"] = _c154_f53_event_admission(result)
        return result
    if result["subject_house"] == result["event_house"]:
        result["diagnostic_status"] = "SAME_HOUSE_ROLE_COLLISION"
        result["event_admission"] = _c154_f53_event_admission(result)
        return result
    if result["subject_planet"] == result["event_planet"]:
        result["diagnostic_status"] = "SAME_PLANET_ROLE_COLLISION"
        result["event_admission"] = _c154_f53_event_admission(result)
        return result
    try:
        pair = resolve_canonical_event_significators(
            chart, result["subject_house"], result["event_house"],
            principal_a_role="NAMED_PERSON", principal_b_role="EVENT_HOUSE",
        )
        # C154_F52_PLANET_CONSISTENCY_V1
        # Never evaluate a pair whose actual chart rulers disagree with F50 evidence.
        actual_subject = pair.querent.planet
        actual_event = pair.quesited.planet
        result["resolved_subject_planet"] = actual_subject
        result["resolved_event_planet"] = actual_event
        if (actual_subject != result["subject_planet"] or
                actual_event != result["event_planet"]):
            result["diagnostic_status"] = "OWNERSHIP_PLANET_MISMATCH"
            result["mathematical_perfection"] = None
            result["event_admission"] = _c154_f53_event_admission(result)
            return result
        evidence = evaluate_chart_perfection(chart, pair)
        result["diagnostic_status"] = "MATHEMATICAL_PERFECTION_EVALUATED"
        result["mathematical_perfection"] = serialize_structure(evidence)
    except Exception as exc:
        # Isolated shadow route cannot change the certified production answer.
        result["diagnostic_status"] = "DIAGNOSTIC_UNAVAILABLE"
        result["diagnostic_error_type"] = type(exc).__name__
    result["event_admission"] = _c154_f53_event_admission(result)
    return result


def analyze(
    request: HoraryAnalysisRequest,
    *,
    lilly_timing_results=None,
    frawley_timing_results=None,
) -> HoraryAnalysisResult:
    """Return a complete analysis or a typed failure, with no partial terminal."""
    if not isinstance(request, HoraryAnalysisRequest):
        raise TypeError("Expected a validated HoraryAnalysisRequest")
    stage = "subject_perspective"
    try:
        validate_subject_house(request)
        stage = "event"
        event = EngineEvent.from_utc(
            utc_datetime=request.event.datetime.astimezone(timezone.utc),
            timezone_name=request.event.timezone,
            latitude=request.event.latitude,
            longitude=request.event.longitude,
            location_name=request.event.location_name,
        )
        stage = "chart"
        chart = build_chart_from_event(event)
        multi_role_snapshot = None
        company_payment_judgment = None
        semantic_entity_v21 = request.subject_entity_v2_1
        if semantic_entity_v21 is None:
            # The production calculation endpoint must not require the
            # browser to duplicate semantic classification.  Use the same
            # deterministic V2.1 probe as House Assistant, but only promote a
            # semantically specialized result.  This probe also runs when a
            # legacy request proposition is present: stale/default metadata
            # must not suppress a newer explicit semantic event identity.
            probe = classify_subject_entity_v21(
                request.question,
                armed_contact_home_side=getattr(request, "armed_contact_home_side", None),
            )
            supported_probe_types = {item.value for item in PropositionType} | {
                "ARMED_CONTACT_BETWEEN_SIDES", "WAR_START", "WAR_END",
            }
            # The V2.1 subject classifier intentionally defaults ordinary
            # one-matter questions to EVENT_OCCURRENCE and may leave uncommon
            # inflections unresolved.  The certified House Assistant owns the
            # deterministic matter proposition mapping (income, career,
            # property, travel, etc.).  Let that existing recommendation
            # refine the neutral probe whenever it is certified; this is a
            # shared semantic adapter, not question-specific routing.
            recommendation = deterministic_recommendation(
                request.question,
                None,
                request.questioner_perspective.value,
                request.subject_perspective,
                request.subject_mode,
            ) if request.proposition_type is None else None
            recommendation_ready = (
                recommendation is not None
                and getattr(recommendation, "semantic_status", None) == "HOUSE_RECOMMENDATION_READY"
                and getattr(recommendation, "proposition_type", None) in supported_probe_types
            )
            probe_supported = (
                probe.proposition_type in supported_probe_types
                and (
                    probe.proposition_type != "EVENT_OCCURRENCE"
                    or probe.semantic_status.value != "SEMANTICALLY_UNCLEAR"
                    or probe.matter != "UNRESOLVED"
                )
            )
            if probe_supported or recommendation_ready:
                semantic_entity_v21 = probe
                if recommendation_ready:
                    semantic_entity_v21 = semantic_entity_v21.model_copy(
                        update={"proposition_type": recommendation.proposition_type}
                    )
        from .semantic_contract_v75 import select_legacy
        semantic_entity_v21 = select_legacy(semantic_entity_v21, request)
        if semantic_entity_v21 is not None:
            
            

            if semantic_entity_v21.proposition_type in {"ARMED_CONTACT_BETWEEN_SIDES", "WAR_START", "WAR_END"}:
                doctrine_resolution = (
                    resolve_doctrine(semantic_entity_v21)
                    if semantic_entity_v21.proposition_type == "WAR_END"
                    else None
                )
                armed_contact_bindings = (
                    bind_armed_contact_roles(semantic_entity_v21)
                    if doctrine_resolution is None or doctrine_resolution.apply_allowed
                    else ()
                )
                # WAR_END has certified H1/H7 house composition through C57,
                # but no certified termination event.  Keep it as its own
                # proposition and never evaluate it as armed-contact
                # occurrence evidence.
                if semantic_entity_v21.proposition_type == "WAR_END":
                    multi_role_snapshot = {
                        "schema_version": "HORARY_PROPOSITION_V1",
                        "proposition_family": "WAR_END",
                        "proposition_type": "WAR_END",
                        "matter": semantic_entity_v21.matter,
                        "semantic_status": semantic_entity_v21.semantic_status.value,
                        "judgment_status": "NOT_EVALUABLE" if armed_contact_bindings else "PERSPECTIVE_REQUIRED",
                        "event_type": "END_EVENT_UNRESOLVED",
                        "event_owner": "END_EVENT_UNRESOLVED",
                        "role_bindings": [
                            {
                                "role": binding.role,
                                "entity": binding.entity,
                                "radical_house": binding.house,
                                "rule_id": binding.rule_id,
                                "provenance": binding.provenance,
                            }
                            for binding in armed_contact_bindings
                        ],
                        "doctrine_rule_id": (doctrine_resolution.doctrine_id if doctrine_resolution else "C57.WAR_END_ARMED_CONFLICT_H1_H7"),
                        "doctrine_version": "C57",
                        "reason": "WAR_END termination event doctrine is unresolved; armed-contact occurrence is not substituted.",
                    }
                elif semantic_entity_v21.proposition_type == "WAR_START":
                    war_bindings = tuple(sorted(
                        (
                            binding for binding in armed_contact_bindings
                            if binding.role in {"COUNTRY_STATE", "OPPOSING_SIDE"}
                        ),
                        key=lambda binding: 0 if binding.role == "COUNTRY_STATE" else 1,
                    ))
                    war_diagnostic_bindings = tuple(
                        binding for binding in armed_contact_bindings
                        if binding.role not in {"COUNTRY_STATE", "OPPOSING_SIDE"}
                    )
                    # Keep armed-contact calculation diagnostic and separate
                    # from WAR_START admission.  It is still valuable to the
                    # C84 threshold trace, but PM_H3 forbids promoting this
                    # narrow H1/H7 occurrence route into WAR_START.
                    armed_contact_diagnostic = (
                        evaluate_armed_contact(chart, armed_contact_bindings)
                        if armed_contact_bindings else None
                    )
                    multi_role_snapshot = {
                        "schema_version": "HORARY_PROPOSITION_V1",
                        "proposition_family": "WAR_START",
                        "proposition_type": "WAR_START",
                        "matter": semantic_entity_v21.matter,
                        "semantic_status": semantic_entity_v21.semantic_status.value,
                        "judgment_status": "CANNOT_DETERMINE",
                        "role_bindings": [
                            {
                                "role": binding.role,
                                "entity": binding.entity,
                                "radical_house": binding.house,
                                "rule_id": binding.rule_id,
                                "provenance": binding.provenance,
                            }
                            for binding in (*war_bindings, *war_diagnostic_bindings)
                        ],
                        "diagnostic_role_bindings": [
                            {
                                "role": binding.role,
                                "entity": binding.entity,
                                "radical_house": binding.house,
                                "rule_id": binding.rule_id,
                                "provenance": binding.provenance,
                            }
                            for binding in armed_contact_bindings
                            if binding.role not in {"COUNTRY_STATE", "OPPOSING_SIDE"}
                        ],
                        "doctrine_rule_id": "C84.PRODUCT_WAR_START_THRESHOLD_V1",
                        "doctrine_version": "C84",
                        "existing_conflict_state": getattr(request, "existing_conflict_state", "UNKNOWN"),
                        "commencement_evidence": "UNKNOWN",
                        "armed_character_evidence": "UNKNOWN",
                        "negotiation_only": "UNKNOWN",
                        "isolated_contact_only": "UNKNOWN",
                        "continuation_of_existing_war": (
                            False if getattr(request, "existing_conflict_state", "UNKNOWN") == "NO_KNOWN_EXISTING_CONFLICT"
                            else True if getattr(request, "existing_conflict_state", "UNKNOWN") == "KNOWN_EXISTING_CONFLICT"
                            else "UNKNOWN"
                        ),
                        "armed_contact_diagnostic": (
                            armed_contact_diagnostic.to_dict()
                            if armed_contact_diagnostic is not None else None
                        ),
                    }
                elif armed_contact_bindings:
                    armed_contact_judgment = evaluate_armed_contact(
                        chart,
                        armed_contact_bindings,
                    )
                    multi_role_snapshot = {
                        "schema_version": "HORARY_PROPOSITION_V1",
                        "proposition_family": "ARMED_CONTACT",
                        "proposition_type": semantic_entity_v21.proposition_type,
                        "matter": semantic_entity_v21.matter,
                        "semantic_status": semantic_entity_v21.semantic_status.value,
                        "judgment_status": armed_contact_judgment.occurrence_status,
                        "armed_contact": armed_contact_judgment.to_dict(),
                        "role_bindings": [
                            {
                                "role": binding.role,
                                "entity": binding.entity,
                                "radical_house": binding.house,
                                "rule_id": binding.rule_id,
                                "provenance": binding.provenance,
                            }
                            for binding in armed_contact_bindings
                        ],
                        "doctrine_rule_id": (doctrine_resolution.doctrine_id if doctrine_resolution else None) or ("C42.37_ARMED_CONTACT_H1_H7" if semantic_entity_v21.proposition_type != "WAR_END" else "C57.WAR_END_ARMED_CONFLICT_H1_H7"),
                        "doctrine_version": "C57" if semantic_entity_v21.proposition_type == "WAR_END" else "C42.37",
                    }
                else:
                    multi_role_snapshot = {
                        "schema_version": "HORARY_PROPOSITION_V1",
                        "proposition_family": "ARMED_CONTACT",
                        "proposition_type": semantic_entity_v21.proposition_type,
                        "matter": semantic_entity_v21.matter,
                        "semantic_status": semantic_entity_v21.semantic_status.value,
                        "judgment_status": "PERSPECTIVE_REQUIRED",
                        "role_bindings": [],
                        "doctrine_rule_id": (doctrine_resolution.doctrine_id if doctrine_resolution else None) or ("C42.37_ARMED_CONTACT_H1_H7" if semantic_entity_v21.proposition_type != "WAR_END" else "C57.WAR_END_ARMED_CONFLICT_H1_H7"),
                        "doctrine_version": "C57" if semantic_entity_v21.proposition_type == "WAR_END" else "C42.37",
                    }

            elif semantic_entity_v21.proposition_type in {
                "FOREIGN_ATTACK_ON_COUNTRY",
                "COUNTRY_ATTACKS_COUNTRY",
            }:
                multi_role_snapshot = evaluate_directional_public_event(
                    semantic_entity_v21,
                    chart,
                )

            elif semantic_entity_v21.proposition_type == "COMPANY_PAYMENT":
                # Relationship-typed company payments own their route.  The
                # semantic layer supplies the certified relationship; house
                # composition and terminal mechanics remain Horar-owned.
                subtype = getattr(semantic_entity_v21, "company_payment_subtype", None) or "UNKNOWN"
                try:
                    typed_subtype = CompanyPaymentSubtype(subtype)
                except ValueError:
                    typed_subtype = CompanyPaymentSubtype.UNKNOWN
                certified = bool(
                    getattr(semantic_entity_v21, "matter_direction", None) == "MONEY_FROM_PAYER_TO_RECIPIENT"
                    and getattr(semantic_entity_v21, "payer", None) is not None
                    and getattr(semantic_entity_v21, "recipient", None) is not None
                )
                company_payment_judgment = evaluate_company_payment(
                    chart,
                    typed_subtype,
                    semantic_inputs_certified=certified,
                    relationship=getattr(semantic_entity_v21, "relationship_direction", None),
                )
                multi_role_snapshot = {
                    "schema_version": "HORARY_PROPOSITION_V1",
                    "proposition_family": "COMPANY_PAYMENT",
                    "proposition_type": "COMPANY_PAYMENT",
                    "judgment_status": company_payment_judgment.outcome,
                    "reason": company_payment_judgment.reason,
                    "company_payment": company_payment_judgment.to_dict(),
                    "role_bindings": [],
                }

            else:
                resolved_proposition, proposition_status = resolve_directional_proposition(
                    semantic_entity_v21, chart
                )
                if resolved_proposition is not None:
                    multi_role_snapshot = resolved_proposition.to_dict()
                elif semantic_entity_v21.matter in {"DEBT", "DEBT_REPAYMENT"}:
                    multi_role_snapshot = {
                        "schema_version": "HORARY_PROPOSITION_V1",
                        "proposition_family": "MULTI_ROLE_DIRECTIONAL",
                        "judgment_status": proposition_status,
                        "doctrine_rule_id": "C42.18_MULTI_ROLE_EVIDENCE_V1",
                        "doctrine_version": "C42.18",
                    }
        stage = "house_resolution"
        if isinstance(request.house, RadicalHouseRequest):
            house = resolve_radical_house(request.house.radical_house)
        else:
            house = resolve_turned_house(
                request.house.reference_house, request.house.turned_house_number,
            )
        stage = "significators"
        significators = resolve_chart_significators(chart, house)
        # A proposition-owned multi-role event may have principals that are
        # deliberately different from the generic H1/Hx query snapshot.  The
        # canonical pair is selected only from certified role bindings; if no
        # complete pair exists we retain the ordinary query significators and
        # the event remains fail-closed.
        perfection_significators = significators
        event_pair_bindings = tuple(
            item for item in ((multi_role_snapshot or {}).get("role_bindings") or ())
            if item.get("radical_house") is not None
        )
        preferred_pairs = (
            ("COUNTRY_STATE", "OPPOSING_SIDE"),
            ("SUBJECT_COUNTRY", "OPEN_OPPOSING_PARTY"),
        )
        selected_pair = None
        for role_a, role_b in preferred_pairs:
            a = next((item for item in event_pair_bindings if item.get("role") == role_a), None)
            b = next((item for item in event_pair_bindings if item.get("role") == role_b), None)
            if a and b:
                selected_pair = (a, b)
                break
        if selected_pair is None and len(event_pair_bindings) >= 2:
            selected_pair = (event_pair_bindings[0], event_pair_bindings[1])
        # Canonical role pairs are authoritative only for propositions whose
        # event contract explicitly owns those roles.  Legacy directional
        # fixtures may expose role bindings for diagnostics while their
        # judgment doctrine remains uncertified; do not silently reinterpret
        # those routes as canonical event pairs.
        canonical_pair_family = (multi_role_snapshot or {}).get("proposition_family") in {
            "ARMED_CONTACT", "WAR_START", "DIRECTIONAL_PUBLIC_EVENT",
        }
        if selected_pair is not None and canonical_pair_family and getattr(semantic_entity_v21, "proposition_type", None) != "WAR_END":
            perfection_significators = resolve_canonical_event_significators(
                chart,
                int(selected_pair[0]["radical_house"]),
                int(selected_pair[1]["radical_house"]),
                principal_a_role=str(selected_pair[0].get("role") or "EVENT_A"),
                principal_b_role=str(selected_pair[1].get("role") or "EVENT_B"),
            )
        querent_condition = evaluate_significator_essential_condition(
            chart, perfection_significators.querent.planet
        )
        quesited_condition = evaluate_significator_essential_condition(
            chart, perfection_significators.quesited.planet
        )
        reception = evaluate_mutual_reception(
            perfection_significators.querent.planet,
            querent_condition.sign,
            perfection_significators.quesited.planet,
            quesited_condition.sign,
        )
        moon_condition = evaluate_significator_essential_condition(
            chart, perfection_significators.moon.planet
        )
        motion_conditions = {
            "querent": evaluate_significator_motion_condition(
                chart, perfection_significators.querent.planet
            ).to_certified_dict(),
            "quesited": evaluate_significator_motion_condition(
                chart, perfection_significators.quesited.planet
            ).to_certified_dict(),
            "moon": evaluate_significator_motion_condition(
                chart, perfection_significators.moon.planet
            ).to_certified_dict(),
        }
        moon_chronology = certify_moon_chronology(chart)
        moon_void_of_course = certify_moon_void_of_course(chart)
        stage = "perfection"
        result = evaluate_chart_perfection(
            chart,
            perfection_significators,
            semantic_route=request.semantic_route,
            semantic_subroute=request.semantic_subroute,
        )
        exam_co_significator_result = None
        if getattr(semantic_entity_v21, "proposition_type", None) == "EXAM_PASS":
            moon_querent = replace(
                perfection_significators.querent,
                planet=perfection_significators.moon.planet,
                basis="Moon as querent co-significator for EXAM_PASS.",
            )
            exam_co_significator = replace(
                perfection_significators,
                querent=moon_querent,
            )
            exam_co_significator_result = evaluate_chart_perfection(
                chart, exam_co_significator,
                semantic_route="EXAM_PASS",
                semantic_subroute="MOON_L9",
            )
        # C104 additive upstream stream: preserve every Horar route terminal
        # for topology consumers while singular judgment remains unchanged.
        _horar_enumeration = enumerate_future_perfections(result)

        # C81_DIRECTIONAL_EVENT_PERFECTION_BRIDGE
        #
        # Directional public-event semantics already own a certified H10/H7
        # significator pair.  The generic Engine perfection calculation above
        # therefore evaluates the proposition-owned pair, not the browser's
        # generic H1/Hx snapshot.
        #
        # Normalize that already-calculated evidence back into the proposition
        # snapshot.  This is transport/judgment wiring only: no new aspect,
        # orb, reception, blocker, timing or country-specific doctrine is
        # invented here.
        if (
            isinstance(multi_role_snapshot, dict)
            and multi_role_snapshot.get("proposition_family")
                == "DIRECTIONAL_PUBLIC_EVENT"
        ):
            _c81_perfection = serialize_structure(result)
            _c81_direct = _c81_perfection.get("direct") or {}
            _c81_resolution = _c81_perfection.get("resolution") or {}

            _c81_direct_verified = bool(
                _c81_direct.get("direct_perfection_verified")
            )

            _c81_translation = next(
                (
                    serialize_structure(item)
                    for item in (result.translations or ())
                    if getattr(item, "status", None)
                        == "TRANSLATION_VERIFIED"
                ),
                None,
            )

            _c81_collection = next(
                (
                    serialize_structure(item)
                    for item in (result.collections or ())
                    if getattr(item, "status", None)
                        == "COLLECTION_VERIFIED"
                ),
                None,
            )

            _c81_verified_route = None
            _c81_route_evidence = None

            if _c81_direct_verified:
                _c81_verified_route = "DIRECT_PERFECTION"
                _c81_route_evidence = _c81_direct
            elif _c81_translation is not None:
                _c81_verified_route = "TRANSLATION_OF_LIGHT"
                _c81_route_evidence = _c81_translation
            elif _c81_collection is not None:
                _c81_verified_route = "COLLECTION_OF_LIGHT"
                _c81_route_evidence = _c81_collection

            _c81_resolution_status = str(
                _c81_resolution.get("status") or "NOT_EVALUABLE"
            )

            # A positive directional occurrence judgment requires an actual
            # Engine-verified perfection route for the event-owned H10/H7 pair.
            if _c81_verified_route is not None:
                _c81_status = "YES"
                _c81_reason = (
                    "Horar Engine підтвердив перфекцію між "
                    "сигніфікаторами сторін події "
                    f"({_c81_verified_route})."
                )
            else:
                # Absence of a verified route is NOT automatically NO.
                # Preserve fail-closed semantics unless the Engine itself
                # exposes a deterministic terminal negative status.
                _c81_negative_statuses = {
                    "NO_PERFECTION",
                    "PERFECTION_BLOCKED",
                    "BLOCKED",
                    "REFRANATION",
                    "PROHIBITION",
                    "FRUSTRATION",
                }

                if _c81_resolution_status in _c81_negative_statuses:
                    _c81_status = "NO"
                    _c81_reason = (
                        "Horar Engine не підтвердив реалізацію події: "
                        f"{_c81_resolution_status}."
                    )
                else:
                    _c81_status = "CANNOT_DETERMINE"
                    _c81_reason = (
                        "Для сигніфікаторів сторін події не знайдено "
                        "сертифікованого маршруту перфекції, достатнього "
                        "для надійного висновку «так» або «ні»."
                    )

            multi_role_snapshot = {
                **multi_role_snapshot,
                "judgment_status": _c81_status,
                "final_judgment": _c81_status,
                "reason": _c81_reason,
                "perfection_route": _c81_verified_route,
                "perfection_evidence": _c81_route_evidence,
                "engine_resolution_status": _c81_resolution_status,
                "event_perfection_evaluated": True,
                "event_perfection_pair": [
                    {
                        "role": item.get("role"),
                        "entity": item.get("entity"),
                        "radical_house": item.get("radical_house"),
                        "ruler": item.get("ruler"),
                    }
                    for item in (
                        multi_role_snapshot.get("role_bindings") or ()
                    )
                ],
            }

        if (
            isinstance(multi_role_snapshot, dict)
            and multi_role_snapshot.get("proposition_family") == "WAR_START"
        ):
            _war_perfection = serialize_structure(result)
            _war_direct = _war_perfection.get("direct") or {}
            _war_direct_verified = bool(_war_direct.get("direct_perfection_verified"))
            _war_route = "DIRECT_PERFECTION" if _war_direct_verified else None
            # Preserve the complete route-admission boundary even when the
            # first orb gate rejects the candidate.  This is diagnostic
            # evidence only; it does not bypass the certified gate.
            _war_route_context = {}
            try:
                _war_relationship = resolve_significator_aspect(
                    chart, perfection_significators
                )
                _war_geometry = (
                    _war_relationship.geometry.to_dict()
                    if _war_relationship.geometry is not None else {}
                )
                _war_motion = (
                    _war_relationship.motion.to_dict()
                    if _war_relationship.motion is not None else {}
                )
                _war_orb = (
                    aspect_orb_evidence(
                        perfection_significators.querent.planet,
                        perfection_significators.quesited.planet,
                        str(_war_geometry.get("aspect_name")),
                        float(_war_geometry.get("planet_1_longitude")),
                        float(_war_geometry.get("planet_2_longitude")),
                    ).to_dict()
                    if _war_geometry else {}
                )
                _war_time = float(_war_motion.get("time_to_exact_days") or 0.0)
                _war_horizon = max(30.0, _war_time * 3.0) if _war_time > 0 else 30.0
                _war_future = (
                    find_dynamic_exact_aspect(
                        chart,
                        perfection_significators.querent.planet,
                        perfection_significators.quesited.planet,
                        aspect_name=str(_war_geometry.get("aspect_name")),
                        aspect_angle_deg=float(_war_geometry.get("aspect_angle_deg")),
                        max_days=_war_horizon,
                    )
                    if _war_geometry and _war_motion.get("state") == "APPLYING"
                    else None
                )
                _war_future_days = (
                    float(_war_future.time_from_chart_days)
                    if _war_future is not None else None
                )
                _war_stations = {
                    planet: find_first_dynamic_station(chart, planet, max_days=_war_horizon)
                    for planet in (
                        perfection_significators.querent.planet,
                        perfection_significators.quesited.planet,
                    )
                }
                _war_ingresses = {
                    planet: find_first_dynamic_sign_ingress(chart, planet, max_days=_war_horizon)
                    for planet in _war_stations
                }
                _war_route_context = {
                    "aspect": _war_geometry.get("aspect_name"),
                    "aspect_angle_deg": _war_geometry.get("aspect_angle_deg"),
                    "current_separation_deg": _war_geometry.get("separation_deg"),
                    "deviation_from_exactness_deg": _war_orb.get("distance_from_exact_deg"),
                    "motion_state": _war_motion.get("state"),
                    "constant_speed_projection_days": _war_motion.get("time_to_exact_days"),
                    "within_current_orb": _war_orb.get("within_orb"),
                    "effective_orb_deg": _war_orb.get("effective_orb"),
                    "future_exactness_exists": _war_future is not None,
                    "future_exactness_datetime": (
                        (event.utc_datetime + __import__("datetime").timedelta(days=_war_future_days)).isoformat()
                        if _war_future_days is not None else None
                    ),
                    "future_exactness_days": _war_future_days,
                    "future_exactness_longitudes": (
                        {"a": _war_future.longitude_a, "b": _war_future.longitude_b}
                        if _war_future is not None else None
                    ),
                    "stations": {
                        planet: (
                            {"time_days": station.time_from_chart_days, "longitude": station.longitude}
                            if station is not None else None
                        ) for planet, station in _war_stations.items()
                    },
                    "sign_ingresses": {
                        planet: (
                            {"time_days": ingress.time_from_chart_days, "from": ingress.from_sign, "to": ingress.to_sign}
                            if ingress is not None else None
                        ) for planet, ingress in _war_ingresses.items()
                    },
                    "exactness_before_sign_change": all(
                        ingress is None or ingress.time_from_chart_days > (_war_future_days or float("inf"))
                        for ingress in _war_ingresses.values()
                    ) if _war_future is not None else None,
                    "exactness_before_station": all(
                        station is None or station.time_from_chart_days > (_war_future_days or float("inf"))
                        for station in _war_stations.values()
                    ) if _war_future is not None else None,
                    "refranation_clear": all(
                        station is None or station.time_from_chart_days > (_war_future_days or float("inf"))
                        for station in _war_stations.values()
                    ) if _war_future is not None else None,
                    "future_exactness_verified": _war_future is not None,
                }
            except (TypeError, ValueError, KeyError):
                _war_route_context = {"diagnostic_status": "NOT_EVALUABLE"}
            _war_snapshot_for_threshold = {
                **multi_role_snapshot,
                "event_id": "HORARY_EVENT:WAR_START:NONE",
                "horar_perfection_enumeration": _horar_enumeration.to_dict(),
                "translation_evidence": _war_perfection.get("translations") or [],
                "collection_evidence": _war_perfection.get("collections") or [],
                # A diagnostic contact route is evidence-only.  It may
                # satisfy the armed-character input only when the narrow
                # Engine route itself is certified; it never selects the
                # WAR_START route.
                "armed_character_evidence": (
                    True
                    if (multi_role_snapshot.get("armed_contact_diagnostic") or {}).get("occurrence_status") == "ARMED_CONTACT_YES"
                    else multi_role_snapshot.get("armed_character_evidence", "UNKNOWN")
                ),
            }
            context_scope = getattr(request, "event_context_scope", None) or {}
            _war_topology = build_c101_event_topology(
                proposition_type="WAR_START",
                direct_evidence=_war_direct,
                translation_evidence=_war_perfection.get("translations") or [],
                collection_evidence=_war_perfection.get("collections") or [],
                search_complete=bool(
                    getattr(request, "event_context_scope", None)
                    and getattr(request, "event_context_scope", {}).get("event_topology_search_complete") is True
                ),
            )
            _war_enumeration = enumerate_certified_proposition_events(
                proposition_type="WAR_START",
                direct_evidence=_war_direct,
                translation_evidence=_war_perfection.get("translations") or [],
                collection_evidence=_war_perfection.get("collections") or [],
                search_complete=_war_topology["search_complete"],
                search_horizon=context_scope,
            )
            _war_snapshot_for_threshold["event_ledger"] = _war_topology["ledger"]
            _war_snapshot_for_threshold["event_records"] = _war_enumeration["records"]
            _war_snapshot_for_threshold["event_enumeration"] = _war_enumeration
            _war_snapshot_for_threshold["event_topology"] = _war_topology["topology"]
            _war_snapshot_for_threshold["event_topology_search_complete"] = _war_topology["search_complete"]
            # Negotiation context is scoped product input. It is not an
            # astrology calculation and remains UNKNOWN when omitted.
            negotiation_context = getattr(request, "negotiation_context", "UNKNOWN")
            armed_yes = (_war_snapshot_for_threshold.get("armed_contact_diagnostic") or {}).get("occurrence_status") == "ARMED_CONTACT_YES"
            negotiation_result = classify_negotiation_state(
                negotiation_context=negotiation_context,
                armed_event=True if armed_yes else None,
                armed_event_evidence_complete=armed_yes,
                scope_match=context_scope.get("proposition_scope", "WAR_START") == "WAR_START",
                applicable=_war_route_context.get("motion_state") is not None,
            )
            negotiation_state = negotiation_result["state"]
            isolated_state = None
            if _war_topology["topology"] == "SINGLE_BOUNDED_EVENT":
                isolated_state = "ISOLATED_CONTACT_ONLY"
            elif _war_topology["topology"] == "MULTI_STAGE_LINKED_EVENT":
                isolated_state = "NOT_ISOLATED_CONTACT_ONLY"
            if negotiation_state in {"NEGOTIATION_ONLY", "NOT_NEGOTIATION_ONLY"} or isolated_state:
                _war_snapshot_for_threshold["certified_event_semantics"] = {
                    **({"negotiation_state": negotiation_state} if negotiation_state in {"NEGOTIATION_ONLY", "NOT_NEGOTIATION_ONLY"} else {}),
                    **({"isolated_contact_state": isolated_state} if isolated_state else {}),
                }
            _war_snapshot_for_threshold["negotiation_classifier"] = negotiation_result
            _c99_evidence = derive_c99_positive_event_evidence(
                _war_snapshot_for_threshold,
                direct_verified=_war_direct_verified,
                direct_evidence=_war_direct,
                route_context=_war_route_context,
            )
            _war_snapshot_for_threshold.update({
                key: _c99_evidence[key]
                for key in (
                    "commencement_evidence",
                    "negotiation_only",
                    "isolated_contact_only",
                )
            })
            _war_snapshot_for_threshold["c99_positive_event_evidence"] = _c99_evidence
            _war_judgment = evaluate_war_start_threshold(
                _war_snapshot_for_threshold,
                direct_verified=_war_direct_verified,
                selected_route=_war_route,
                direct_evidence=_war_direct,
                resolution_status=str((_war_perfection.get("resolution") or {}).get("status") or "NOT_EVALUABLE"),
                blockers=normalize_blockers(_war_perfection),
                route_context=_war_route_context,
            )
            multi_role_snapshot = {
                **multi_role_snapshot,
                "event_id": "HORARY_EVENT:WAR_START:NONE",
                "judgment_status": _war_judgment["status"],
                "final_judgment": _war_judgment["status"],
                "reason": _war_judgment["deterministic_reason"],
                "war_start_judgment": _war_judgment,
                "perfection_route": _war_route,
                "perfection_evidence": _war_direct if _war_direct_verified else None,
                "event_perfection_evaluated": True,
                "war_start_route_context": _war_route_context,
            }

        next_moon_contact_evidence = build_next_moon_contact_evidence(
            chart, moon_chronology, moon_void_of_course, perfection_significators, result
        )
        final_judgment = None
        specialized_proposition_active = (
            multi_role_snapshot is not None
            and multi_role_snapshot.get("proposition_family") in {
                "ARMED_CONTACT",
                "WAR_START",
                "WAR_END",
                "DIRECTIONAL_PUBLIC_EVENT",
                "MULTI_ROLE_DIRECTIONAL",
                "COMPANY_PAYMENT",
            }
        )
        # Once a structured semantic proposition exists, it owns event
        # identity.  A stale legacy request field must not replace WAR_START
        # with a neighboring public-event proposition.
        classified_proposition_type = (
            semantic_entity_v21.proposition_type
            if semantic_entity_v21 is not None
            else request.proposition_type
        )
        if classified_proposition_type is not None and not specialized_proposition_active:
            proposition = PropositionType(classified_proposition_type)
            if isinstance(request.house, RadicalHouseRequest):
                judgment_target = StructuredQuestionTarget.radical(
                    request.house.radical_house,
                    proposition_type=proposition,
                )
            else:
                judgment_target = StructuredQuestionTarget.turned(
                    reference_house=request.house.reference_house,
                    house=request.house.turned_house_number,
                    proposition_type=proposition,
                )
            judgment_input = JudgmentInput(
                querent_planet=perfection_significators.querent.planet,
                quesited_planet=perfection_significators.quesited.planet,
                perfection=result,
                querent_essential_condition=querent_condition,
                quesited_essential_condition=quesited_condition,
                mutual_reception=reception,
            )
            temporal_context = _build_explicit_temporal_context(
                request,
                event,
            )
            temporal_judgment = None
            if temporal_context is not None:
                temporal_judgment = orchestrate_temporal_judgment(
                    judgment_input,
                    chart=chart,
                    significators=perfection_significators,
                    event=event,
                    temporal_context=temporal_context,
                )

            final_judgment = serialize_structure(
                evaluate_final_judgment(
                    judgment_input,
                    proposition_type=classified_proposition_type,
                    co_significator_perfection=exam_co_significator_result,
                )
            )
            # Proposition identity and terminal polarity are transport
            # contract fields, not properties of a particular positive route.
            # Keep them on the final judgment for every EXAM_PASS outcome,
            # including prohibition-backed NO and fail-closed outcomes.  The
            # UI consumes this object directly and must never have to infer
            # identity from the Moon route.
            if classified_proposition_type == "EXAM_PASS" and final_judgment is not None:
                _exam_status = str(final_judgment.get("status") or "CANNOT_DETERMINE").upper()
                final_judgment = {
                    **final_judgment,
                    "proposition_type": "EXAM_PASS",
                    "outcome_status": _exam_status,
                }
                _exam_reasons = tuple(final_judgment.get("reason_codes") or ())
                _exam_obstruction_codes = {
                    str(item.get("code"))
                    for item in (final_judgment.get("obstructing_factors") or ())
                    if isinstance(item, dict)
                }
                if "PROHIBITION_VERIFIED" in _exam_reasons or "PROHIBITION_VERIFIED" in _exam_obstruction_codes:
                    final_judgment["human_reason"] = (
                        "Основний маршрут між L1 та L9 переривається "
                        "сертифікованою забороною (prohibition)."
                    )
                elif "EXAM_PASS_CERTIFIED_CO_SIGNIFICATOR_PERFECTION" in _exam_reasons:
                    final_judgment["human_reason"] = (
                        "Місяць як співсигніфікатор кверента формує "
                        "сертифіковану перфекцію з L9."
                    )
                elif _exam_status == "CANNOT_DETERMINE":
                    final_judgment["human_reason"] = (
                        "Сертифікованого позитивного або негативного "
                        "маршруту для EXAM_PASS не встановлено."
                    )
        direct_timing = build_direct_timing_evidence(chart, result.direct)
        scale_input = request.natural_scale_decision
        timing_intent = request.timing_intent or TimingIntent(classify_timing_intent(request.question))
        event_semantics = request.event_semantics
        if event_semantics.value == "UNKNOWN":
            from .models import EventSemantics
            event_semantics = EventSemantics(classify_event_semantics(request.question))
        timing_requested = timing_intent is not TimingIntent.NONE
        multi_role_active = multi_role_snapshot is not None and multi_role_snapshot.get("proposition_family") == "MULTI_ROLE_DIRECTIONAL"
        # C67: normalize one proposition-owned event before any timing route is
        # considered. WAR_END deliberately remains unresolved until doctrine
        # certification; it must never inherit armed-contact semantics.
        proposition_type = (
            semantic_entity_v21.proposition_type
            if semantic_entity_v21 is not None
            else request.proposition_type
        )
        proposition_family = (
            "WAR_END" if proposition_type == "WAR_END" else
            (multi_role_snapshot or {}).get("proposition_family") or proposition_type or event_semantics.value
        )
        proposition_status = (multi_role_snapshot or {}).get("judgment_status")
        if proposition_type == "WAR_END":
            proposition_status = "NOT_EVALUABLE"
        elif final_judgment is not None:
            proposition_status = final_judgment.get("status") or proposition_status
        perfection_dict = serialize_structure(result)
        if exam_co_significator_result is not None:
            perfection_dict["exam_co_significator_perfection"] = serialize_structure(exam_co_significator_result)
        resolution_status = str((perfection_dict.get("resolution") or {}).get("status") or "NOT_EVALUABLE")
        direct_dict = perfection_dict.get("direct") or {}
        direct_verified = bool(direct_dict.get("direct_perfection_verified"))
        route_id = direct_dict.get("route_id") or direct_timing.route_id
        selected_route_type = "DIRECT_PERFECTION" if direct_verified else None
        selected_candidate = direct_dict if direct_verified else None
        translation_items = [serialize_structure(item) for item in (result.translations or ())]
        collection_items = [serialize_structure(item) for item in (result.collections or ())]
        if selected_route_type is None:
            verified_translation = next((item for item in translation_items if item.get("status") == "TRANSLATION_VERIFIED"), None)
            verified_collection = next((item for item in collection_items if item.get("status") == "COLLECTION_VERIFIED"), None)
            if verified_translation is not None:
                selected_route_type = "TRANSLATION_OF_LIGHT"
                selected_candidate = verified_translation
            elif verified_collection is not None:
                selected_route_type = "COLLECTION_OF_LIGHT"
                selected_candidate = verified_collection
        # WAR_END has no certified termination event or perfection route.  The
        # generic perfection evaluator may still expose astronomical
        # translation/collection evidence, but that evidence belongs to the
        # occurrence/perfection machinery and cannot be admitted as a WAR_END
        # event.  Keep this proposition fail-closed at the canonical boundary.
        if proposition_type == "WAR_END":
            selected_route_type = None
            selected_candidate = None
        # Third-person derived eighth-house EVENT_OCCURRENCE currently has
        # only F51/F53 diagnostic authority. Do not bind a generic H1/Hx
        # outcome or timing route to that event.
        subject = request.subject_perspective
        named_event_scope = (
            proposition_type == "EVENT_OCCURRENCE"
            and subject is not None and subject.accepted
            and subject.subject_base_house not in (None,1)
            and getattr(request.house,"turned_house_number",None)==8
            and not canonical_pair_family
        )
        generic_judgment = None
        if named_event_scope:
            generic_judgment = dict(final_judgment or {})
            selected_route_type = None
            selected_candidate = None
            proposition_status = "INDETERMINATE"
            final_judgment = {
                "status":"INDETERMINATE","determinacy":"INDETERMINATE",
                "proposition_type":"EVENT_OCCURRENCE","outcome_status":"INDETERMINATE",
                "reason_codes":["EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED"],
                "deterministic_reason":"EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",
                "perfection_verified":False,"perfection_mechanisms":[],
                "supporting_factors":[],"obstructing_factors":[],"modifying_factors":[],
                "evidence":[],"authority_scope":"EVENT_SPECIFIC_DOCTRINE_UNRESOLVED",
            }
        # Build the route-owned raw evidence once, before the canonical event
        # is admitted.  This is evidence production only; route selection has
        # already been determined by the certified Engine result above.
        certified_route_ids = tuple(
            getattr(getattr(result, "perfection_of_matter", None), "certified_route_ids", ())
        )
        selected_timing_evidence = None
        if selected_route_type == "DIRECT_PERFECTION":
            selected_timing_evidence = direct_timing.to_dict()
        elif selected_route_type == "TRANSLATION_OF_LIGHT":
            selected_translation = next(
                (item for item in (result.translations or ())
                 if getattr(item, "status", None) == "TRANSLATION_VERIFIED"), None
            )
            if selected_translation is not None:
                selected_timing_evidence = build_translation_timing_evidence(
                    chart, selected_translation, certified_route_ids,
                ).to_dict()
        elif selected_route_type == "COLLECTION_OF_LIGHT":
            selected_collection = next(
                (item for item in (result.collections or ())
                 if getattr(item, "status", None) == "COLLECTION_VERIFIED"), None
            )
            if selected_collection is not None:
                selected_timing_evidence = build_collection_timing_evidence(
                    chart, selected_collection, certified_route_ids,
                ).to_dict()
        # Preserve subject ownership and turned-house provenance in the
        # canonical event even when the proposition is a single-target event
        # (the multi-role snapshot is intentionally reserved for directional
        # propositions).  This keeps spouse/child events from collapsing into
        # the querent while reusing the existing significator resolution.
        canonical_roles = tuple((multi_role_snapshot or {}).get("role_bindings") or ())
        canonical_event_owner = (multi_role_snapshot or {}).get("event_owner")
        canonical_event_target = (multi_role_snapshot or {}).get("event_target")
        if not canonical_roles and request.subject_perspective is not None and request.subject_perspective.accepted:
            subject = request.subject_perspective
            resolved_subject_house = (serialize_structure(significators).get("quesited") or {}).get("radical_house")
            canonical_event_owner = subject.relationship or subject.subject_name or "SUBJECT"
            canonical_event_target = (semantic_entity_v21.object_entity.role
                                      if semantic_entity_v21 is not None and semantic_entity_v21.object_entity is not None
                                      else proposition_type)
            canonical_roles = ({
                "role": subject.relationship or "SUBJECT",
                "entity": subject.subject_name,
                "reference_house": subject.subject_base_house,
                "turned_house_number": getattr(request.house, "turned_house_number", None),
                "radical_house": resolved_subject_house,
                "provenance": subject.provenance,
            },)
        if not canonical_roles:
            primary = (semantic_entity_v21.primary_subject
                       if semantic_entity_v21 is not None else None)
            if proposition_type == "WAR_START":
                canonical_event_owner = "STATE_PARTIES"
                canonical_event_target = "WAR_START"
                canonical_roles = tuple(
                    {
                        "role": "ROLE_UNRESOLVED",
                        "entity": getattr(item, "name", None),
                        "reference_house": None,
                        "turned_house_number": None,
                        "radical_house": None,
                        "provenance": "C84_NEUTRAL_STATE_ROLE_CONTRACT",
                    }
                    for item in (
                        getattr(semantic_entity_v21, "primary_subject", None),
                        getattr(semantic_entity_v21, "counterparty", None),
                    )
                    if item is not None
                )
            else:
                canonical_event_owner = canonical_event_owner or (
                    getattr(primary, "role", None) or "QUESTIONER"
                )
                canonical_event_target = canonical_event_target or (
                    getattr(getattr(semantic_entity_v21, "object_entity", None), "role", None)
                    if semantic_entity_v21 is not None else proposition_type
                )
                canonical_roles = ({
                    "role": "QUESTIONER",
                    "entity": getattr(primary, "name", None),
                    "reference_house": 1,
                    "turned_house_number": None,
                    "radical_house": 1,
                    "provenance": "HORARY_ENGINE_QUESTIONER_ROLE",
                },)
        # Legacy single-target snapshots may carry an unresolved owner even
        # though the role binding is deterministic.  Canonical transport must
        # expose the role owner rather than leaking that placeholder.
        if canonical_event_owner in {None, "", "UNRESOLVED", "UNKNOWN"}:
            canonical_event_owner = (
                "STATE_PARTIES"
                if proposition_type == "WAR_START"
                else (canonical_roles[0].get("role") if canonical_roles else None) or "QUESTIONER"
            )
        event_contract_obj = HoraryEvent(
            event_id=f"HORARY_EVENT:{proposition_family}:{route_id or 'NONE'}",
            proposition_family=proposition_family,
            intent=proposition_type,
            event_type=proposition_type or proposition_family,
            event_owner=canonical_event_owner,
            event_target=canonical_event_target,
            roles=canonical_roles,
            house_bindings=canonical_roles,
            significators=(
                {}
                if proposition_type == "WAR_START" and selected_pair is None
                else serialize_structure(perfection_significators)
            ),
            doctrine_id=(multi_role_snapshot or {}).get("doctrine_rule_id"),
            rule_ids=tuple((multi_role_snapshot or {}).get("rule_ids") or ()),
            source_provenance=tuple((multi_role_snapshot or {}).get("source_provenance") or ()),
            allowed_perfection_routes=("DIRECT_PERFECTION", "TRANSLATION_OF_LIGHT", "COLLECTION_OF_LIGHT"),
            selected_perfection_route=selected_route_type,
            perfection_status=("NOT_EVALUABLE" if named_event_scope else ("DIRECT_PERFECTION_VERIFIED" if direct_verified else ("CERTIFIED" if selected_route_type else resolution_status))),
            perfection_candidate=selected_candidate,
            blockers=(() if named_event_scope else normalize_blockers(perfection_dict)),
            judgment_status=proposition_status or "NOT_EVALUABLE",
            judgment_reason=(multi_role_snapshot or {}).get("reason", ""),
            # Only the existing certified direct timing doctrine is admitted.
            # Translation/collection evidence remains canonical audit input,
            # but their timing doctrines are not certified in this project.
            timing_allowed=(
                not named_event_scope and proposition_type != "WAR_END"
                and selected_route_type == "DIRECT_PERFECTION"
                and bool(selected_timing_evidence)
                and selected_timing_evidence.get("status") == "TIMING_INPUT_READY"
            ),
            timing_distance_source=selected_route_type,
            astronomical_exact_datetime=(direct_timing.exact_astronomical_contact_utc if direct_verified and not named_event_scope else None),
            timing_context={"raw_timing_evidence": selected_timing_evidence or {}},
        )
        event_timing_ok, event_timing_reason = timing_admission(event_contract_obj)
        event_contract_obj = replace(event_contract_obj, timing_eligible=event_timing_ok)
        # Directional public-event evidence has reached a canonical event and
        # has been evaluated against that event's principals.  Its remaining
        # limitation is the proposition-specific WAR_START judgment doctrine,
        # so expose a structured CANNOT_DETERMINE judgment instead of leaving
        # the renderer to misdiagnose the payload as an absent proposition.
        if (
            final_judgment is None
            and proposition_family in {"DIRECTIONAL_PUBLIC_EVENT", "ARMED_CONTACT", "WAR_START"}
        ):
            _directional_status = str(proposition_status or "CANNOT_DETERMINE")
            if _directional_status not in {"YES", "NO", "CONDITIONAL", "CANNOT_DETERMINE"}:
                _directional_status = "CANNOT_DETERMINE"
            if proposition_family == "WAR_START" and isinstance((multi_role_snapshot or {}).get("war_start_judgment"), dict):
                final_judgment = {
                    **dict(multi_role_snapshot["war_start_judgment"]),
                    "event_id": event_contract_obj.event_id,
                    "proposition_type": proposition_type,
                    "source": "CANONICAL_EVENT",
                }
            else:
                final_judgment = {
                "status": _directional_status,
                "outcome_status": _directional_status,
                "event_id": event_contract_obj.event_id,
                "proposition_type": proposition_type,
                "reason_codes": ["COMMENCEMENT_THRESHOLD_INCOMPLETE" if proposition_family == "WAR_START" else "JUDGMENT_DOCTRINE_MISSING"],
                "deterministic_reason": (
                    (multi_role_snapshot or {}).get("reason")
                    or "The directional public-event judgment contract is not certified."
                ),
                "source": "CANONICAL_EVENT",
                }
        # Specialized proposition evaluators intentionally remain judgment
        # fail-closed when their doctrine is unresolved.  If a deterministic
        # judgment exists, bind it to the canonical event; never manufacture
        # a generic NOT_EVALUABLE judgment merely to populate an identity.
        if final_judgment is not None and not final_judgment.get("event_id"):
            final_judgment = {
                **dict(final_judgment),
                "event_id": event_contract_obj.event_id,
                "source": "CANONICAL_EVENT",
            }
        if company_payment_judgment is not None:
            _company_status = company_payment_judgment.outcome
            final_judgment = {
                "status": _company_status,
                "outcome_status": _company_status,
                "proposition_type": "COMPANY_PAYMENT",
                "company_payment_subtype": company_payment_judgment.subtype.value,
                "authority": company_payment_judgment.authority.to_dict(),
                "reason_codes": [company_payment_judgment.reason],
                "deterministic_reason": company_payment_judgment.reason,
                "clarification_required": company_payment_judgment.reason == "COMPANY_PAYMENT_RELATIONSHIP_UNRESOLVED",
                "event_id": event_contract_obj.event_id,
                "source": "C148_COMPANY_PAYMENT_TERMINAL",
            }
        # EXAM_PASS owns a proposition even when no terminal evaluator could
        # produce a deterministic polarity.  Preserve the typed identity and
        # explicit CANNOT_DETERMINE result instead of allowing presentation
        # code to render undefined proposition/result fields.
        if proposition_type == "EXAM_PASS":
            if final_judgment is None:
                final_judgment = {
                    "status": "CANNOT_DETERMINE",
                    "outcome_status": "CANNOT_DETERMINE",
                    "proposition_type": "EXAM_PASS",
                    "reason_codes": ["EXAM_PASS_NO_CERTIFIED_TERMINAL"],
                    "human_reason": "Сертифікованого маршруту для EXAM_PASS не встановлено.",
                    "event_id": event_contract_obj.event_id,
                    "source": "CANONICAL_EVENT",
                }
            else:
                final_judgment = {
                    **final_judgment,
                    "proposition_type": "EXAM_PASS",
                    "outcome_status": str(final_judgment.get("status") or "CANNOT_DETERMINE").upper(),
                }
                _exam_reasons = tuple(final_judgment.get("reason_codes") or ())
                if "PROHIBITION_VERIFIED" in _exam_reasons:
                    final_judgment["human_reason"] = (
                        "Основний маршрут між L1 та L9 переривається "
                        "сертифікованою забороною (prohibition)."
                    )
                elif "EXAM_PASS_CERTIFIED_CO_SIGNIFICATOR_PERFECTION" in _exam_reasons:
                    final_judgment["human_reason"] = (
                        "Місяць як співсигніфікатор кверента формує "
                        "сертифіковану перфекцію з L9."
                    )
        # Timing systems are invoked only after the canonical event gate. The
        # route and event identity are selected above; these functions receive
        # only the lossless direct-route projection and never select an event.
        # Precomputed results supplied by persistence are retained as
        # diagnostic system output. New calculation is still gated below;
        # these inputs do not create or admit a TimingEvent themselves.
        dual_lilly_result = lilly_timing_results
        dual_frawley_result = frawley_timing_results
        lilly_timing_evaluator_called = lilly_timing_results is not None
        frawley_timing_evaluator_called = frawley_timing_results is not None
        if lilly_timing_results is None and frawley_timing_results is not None:
            dual_lilly_result = _TimingUnavailable("LILLY", status="LILLY_TIMING_NOT_ELIGIBLE")
        if frawley_timing_results is None and lilly_timing_results is not None:
            dual_frawley_result = _TimingUnavailable("FRAWLEY", status="FRAWLEY_TIMING_NOT_ELIGIBLE")
        if request.duration_request is not None and timing_intent is not TimingIntent.DURATION:
            raise ValueError("duration_request requires timing_intent=DURATION")
        scale_decision = NaturalTimeScaleDecision(
            None if scale_input is None else NaturalTimeScale(scale_input.scale),
            None if scale_input is None else NaturalTimeScaleSource(scale_input.source),
            bool(scale_input and scale_input.accepted),
            "" if scale_input is None else scale_input.reason,
        )
        symbolic_timing_evidence = resolve_symbolic_direct_timing(
            direct_timing, scale_decision
        )
        symbolic_timing = symbolic_timing_evidence.to_dict()
        calendar_projection = project_symbolic_timing(
            symbolic_timing_evidence,
            event.utc_datetime,
            timezone_name=event.timezone_name,
            direct_timing=direct_timing,
        ).to_dict()
        timing_candidates = [{
            "mechanism": "DIRECT",
            "route_id": direct_timing.route_id,
            "raw_timing_evidence": direct_timing.to_dict(),
            "symbolic_timing": symbolic_timing,
            "calendar_projection": calendar_projection,
        }]
        if multi_role_active:
            # Astronomical evidence may be retained in the proposition, but
            # no event-timing route is eligible without composite judgment.
            timing_candidates = []
        for certification in result.translations:
            if certification.status != "TRANSLATION_VERIFIED":
                continue
            translation_timing = build_translation_timing_evidence(
                chart, certification, certified_route_ids,
            )
            if selected_route_type == "TRANSLATION_OF_LIGHT" and event_timing_ok:
                translation_symbolic = resolve_symbolic_timing(
                    translation_timing.to_symbolic_input(), scale_decision,
                )
                translation_projection = project_symbolic_timing(
                    translation_symbolic, event.utc_datetime,
                    timezone_name=event.timezone_name,
                )
            else:
                # Translation timing doctrine is not certified in this
                # project. Preserve its astronomical/perfection evidence, but
                # do not run the generic unit engine or turn it into a timing
                # candidate while another route owns the event.
                translation_symbolic = None
                translation_projection = None
            timing_candidates.append({
                "mechanism": "TRANSLATION",
                "route_id": translation_timing.route_id,
                "raw_timing_evidence": translation_timing.to_dict(),
                "symbolic_timing": (
                    translation_symbolic.to_dict()
                    if translation_symbolic is not None else
                    {"status": "SYMBOLIC_TIMING_NOT_ELIGIBLE", "reason_codes": ["TRANSLATION_TIMING_DOCTRINE_UNRESOLVED"]}
                ),
                "calendar_projection": (
                    translation_projection.to_dict()
                    if translation_projection is not None else
                    {"status": "PROJECTION_NOT_ELIGIBLE"}
                ),
            })
        for certification in result.collections:
            if certification.status != "COLLECTION_VERIFIED":
                continue
            collection_timing = build_collection_timing_evidence(
                chart, certification, certified_route_ids,
            )
            if selected_route_type == "COLLECTION_OF_LIGHT" and event_timing_ok:
                collection_symbolic = resolve_symbolic_timing(
                    collection_timing.to_symbolic_input(), scale_decision,
                )
                collection_projection = project_symbolic_timing(
                    collection_symbolic, event.utc_datetime,
                    timezone_name=event.timezone_name,
                )
            else:
                collection_symbolic = None
                collection_projection = None
            timing_candidates.append({
                "mechanism": "COLLECTION",
                "route_id": collection_timing.route_id,
                "raw_timing_evidence": collection_timing.to_dict(),
                "symbolic_timing": (
                    collection_symbolic.to_dict()
                    if collection_symbolic is not None else
                    {"status": "SYMBOLIC_TIMING_NOT_ELIGIBLE", "reason_codes": ["COLLECTION_TIMING_DOCTRINE_UNRESOLVED"]}
                ),
                "calendar_projection": (
                    collection_projection.to_dict()
                    if collection_projection is not None else
                    {"status": "PROJECTION_NOT_ELIGIBLE"}
                ),
            })
        # Stable fact IDs are attached only to certified symbolic timing
        # candidates.  Non-eligible candidates remain diagnostic evidence and
        # cannot become AI timing claims.
        for candidate in timing_candidates:
            candidate.setdefault(
                "horary_timing_authority",
                "CANONICAL_EVENT_ROUTE" if event_timing_ok else "ASTRONOMICAL_EVIDENCE_ONLY",
            )
            route_id = candidate.get("route_id")
            symbolic = candidate.get("symbolic_timing") or {}
            if not route_id or symbolic.get("status") != "UNIT_CERTIFIED":
                continue
            prefix = f"TIMING:{route_id}"
            fact_ids = [f"{prefix}:MECHANISM", f"{prefix}:DURATION"]
            projection = candidate.get("calendar_projection") or {}
            if projection.get("status") in {"PROJECTED_POINT", "PROJECTED_WINDOW"}:
                fact_ids.append(f"{prefix}:WINDOW")
            candidate["fact_ids"] = fact_ids
        eligible_candidates = [
            item for item in timing_candidates
            if (item.get("symbolic_timing") or {}).get("status") == "UNIT_CERTIFIED"
        ]
        selected_mechanism = {
            "DIRECT_PERFECTION": "DIRECT",
            "TRANSLATION_OF_LIGHT": "TRANSLATION",
            "COLLECTION_OF_LIGHT": "COLLECTION",
        }.get(event_contract_obj.selected_perfection_route)
        if event_timing_ok and selected_mechanism:
            _owned_route_v37=(selected_timing_evidence or {}).get("route_id")
            for candidate in timing_candidates:
                if _owned_route_v37 and candidate.get("mechanism") == selected_mechanism and candidate.get("route_id")==_owned_route_v37:
                    candidate["source_event_id"] = event_contract_obj.event_id
                    candidate["timing_event_id"] = f"TIMING:{event_contract_obj.event_id}:{event_contract_obj.selected_perfection_route}"
                    candidate["horary_timing_authority"] = "CANONICAL_EVENT_ROUTE"
                else:
                    candidate["horary_timing_authority"]="ASTRONOMICAL_EVIDENCE_ONLY"
                    candidate.pop("fact_ids",None)
            eligible_candidates = [
                item for item in eligible_candidates
                if _owned_route_v37 and item.get("mechanism") == selected_mechanism and item.get("route_id")==_owned_route_v37
            ]
            if timing_requested and selected_mechanism:
                canonical_projection = _canonical_timing_projection(event_contract_obj)
                if dual_lilly_result is None:
                    dual_lilly_result = _lilly_inputs(request, canonical_projection, timing_intent.value, event)
                    if not dual_lilly_result:
                        dual_lilly_result = [resolve_lilly_direct_timing(
                            canonical_projection, None, intent=timing_intent.value,
                            reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
                        )]
                    lilly_timing_evaluator_called = True
                if dual_frawley_result is None:
                    dual_frawley_result = _frawley_inputs(request, canonical_projection, timing_intent.value, event)
                    if not dual_frawley_result:
                        dual_frawley_result = [resolve_frawley_direct_timing(
                            canonical_projection, None, None, None, intent=timing_intent.value,
                            reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
                        )]
                    frawley_timing_evaluator_called = True
        # F53 blocks event interpretation, not mathematical timing diagnosis.
        # Run the canonical doctrine evaluators against the available direct
        # aspect evidence even when no admitted TimingEvent exists.
        if timing_requested and named_event_scope:
            dual_lilly_result = _TimingUnavailable("LILLY",status="LILLY_TIMING_NOT_ELIGIBLE")
            dual_frawley_result = _TimingUnavailable("FRAWLEY",status="FRAWLEY_TIMING_NOT_ELIGIBLE")
        elif timing_requested and not event_timing_ok:
            diagnostic_evidence = direct_timing.to_dict()
            if dual_lilly_result is None:
                supplied = _lilly_inputs(request, diagnostic_evidence, timing_intent.value, event)
                dual_lilly_result = supplied or [resolve_lilly_direct_timing(
                    diagnostic_evidence, None, intent=timing_intent.value,
                    reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
                )]
                lilly_timing_evaluator_called = True
            if dual_frawley_result is None:
                supplied = _frawley_inputs(request, diagnostic_evidence, timing_intent.value, event)
                dual_frawley_result = supplied or [resolve_frawley_direct_timing(
                    diagnostic_evidence, None, None, None, intent=timing_intent.value,
                    reference_epoch=event.utc_datetime, timezone_name=event.timezone_name,
                )]
                frawley_timing_evaluator_called = True
        if not event_timing_ok:
            # Astronomical candidates remain diagnostic evidence, but cannot
            # become horary timing without the certified event route.
            eligible_candidates = []
            if proposition_type == "WAR_END" or named_event_scope:
                timing_candidates = []
        # Every requested timing analysis exposes an independent, typed result
        # for both source systems.  An absent route is not an empty branch:
        # it is an explicit source-specific non-eligibility result.  This
        # keeps Lilly, Frawley, and the canonical Engine route separate while
        # preserving their fail-closed contracts.
        if timing_requested:
            if dual_lilly_result is None:
                dual_lilly_result = _TimingUnavailable(
                    "LILLY",
                    route_id=None,
                    status=(
                        "LILLY_TIMING_REQUIRES_JUDGMENT"
                        if event_timing_ok else "LILLY_TIMING_NOT_ELIGIBLE"
                    ),
                )
            if dual_frawley_result is None:
                dual_frawley_result = _TimingUnavailable(
                    "FRAWLEY",
                    route_id=None,
                    status=(
                        "FRAWLEY_TIMING_REQUIRES_JUDGMENT"
                        if event_timing_ok else "FRAWLEY_TIMING_NOT_ELIGIBLE"
                    ),
                )
        if timing_intent is TimingIntent.NONE:
            timing_answer = {"status": "TIMING_NOT_REQUESTED", "intent": timing_intent.value, "candidate_count": 0, "candidate_route_ids": []}
        elif multi_role_active:
            timing_answer = {"status": "MULTI_ROLE_FINAL_JUDGMENT_NOT_CERTIFIED", "intent": timing_intent.value, "candidate_count": 0, "candidate_route_ids": []}
        elif timing_intent is TimingIntent.AMBIGUOUS:
            timing_answer = {"status": "TIMING_INTENT_AMBIGUOUS", "intent": timing_intent.value, "candidate_count": 0, "candidate_route_ids": []}
        elif event_semantics.value == "RESUME":
            timing_answer = {
                "status": "RESUME_DOCTRINE_NOT_IMPLEMENTED",
                "intent": timing_intent.value, "candidate_count": 0,
                "candidate_route_ids": [],
            }
        elif timing_intent in {
            TimingIntent.BY_DEADLINE, TimingIntent.WITHIN_PERIOD,
            TimingIntent.WHEN_DID_IT_HAPPEN, TimingIntent.TIME_SINCE,
            TimingIntent.REMAINING_DURATION,
        }:
            timing_answer = {
                "status": "TIMING_INTENT_NOT_IMPLEMENTED",
                "intent": timing_intent.value, "candidate_count": 0,
                "candidate_route_ids": [],
            }
        elif timing_intent is TimingIntent.DURATION:
            duration_request = request.duration_request
            if duration_request is None:
                duration_status = "DURATION_DOCTRINE_NOT_IMPLEMENTED"
            elif not duration_request.accepted:
                duration_status = "DURATION_CLASSIFICATION_NOT_ACCEPTED"
            elif duration_request.matter_type.value == "UNRESOLVED":
                duration_status = "DURATION_MATTER_UNRESOLVED"
            elif duration_request.matter_type.value == "OTHER":
                duration_status = "DURATION_MATTER_UNSUPPORTED"
            else:
                duration_status = "DURATION_POLICY_NOT_IMPLEMENTED"
            timing_answer = {"status": duration_status, "intent": timing_intent.value, "candidate_count": 0, "candidate_route_ids": []}
        elif not eligible_candidates:
            timing_answer = {"status": "TIMING_NOT_ELIGIBLE", "intent": timing_intent.value, "candidate_count": 0, "candidate_route_ids": []}
        else:
            timing_answer = {
                "status": "TIMING_CERTIFIED",
                "intent": timing_intent.value,
                "candidate_count": len(eligible_candidates),
                "candidate_route_ids": [item.get("route_id") for item in eligible_candidates],
                "presentation_priority": "CALENDAR_WINDOW" if timing_intent is TimingIntent.WHEN else "SYMBOLIC_DURATION",
            }
        # C154-F57: run isolated canonical mathematical contexts.  The
        # doctrine metadata is explicit input; a name never selects a house.
        doctrine_input = request.proposition or getattr(request, "semantic_metadata", {}).get("proposition") or getattr(request, "semantic_metadata", {}).get("doctrine_context") or {}
        subject_perspective = request.subject_perspective
        lilly_base = doctrine_input.get("lilly_subject_base_house")
        lilly_event = doctrine_input.get("lilly_event_house")
        if not isinstance(lilly_base, int):
            # Ordinary querent questions use radical H1 as the subject.
            # Explicit proposition and certified subject bindings take priority.
            lilly_base = getattr(subject_perspective, "subject_base_house", None) or 1
        if not isinstance(lilly_event, int):
            lilly_event = house.radical_house
        doctrine_engine_results = {
            "lilly": _c154_f57_doctrine_engine_context(
                chart, doctrine="WILLIAM_LILLY", subject_house=lilly_base,
                event_house=lilly_event,
                reason=("F53 event interpretation remains unadmitted; mathematical evidence is diagnostic."
                        if named_event_scope else "INDEPENDENT_HOUSE_CONTEXT_DIAGNOSTIC"),
            ),
            "frawley": {
                "doctrine": "JOHN_FRAWLEY",
                "status": "HOUSE_DOCTRINE_UNRESOLVED",
                "mathematical_calculation_allowed": False,
                "event_interpretation_allowed": False,
                "prediction_certified": False,
                "reason": ("FRAWLEY_FOREIGN_CONTEXT_REQUIRED"
                           if named_event_scope and doctrine_input.get("frawley_subject_role") == "FOREIGN_RULER"
                           else "FRAWLEY_HOUSE_SELECTION_NOT_CERTIFIED"),
            },
        }
        # HORAR_SOURCE_DOCTRINE_V12
        from .source_doctrine import ruler_house_plan, method_scope
        _role=doctrine_input.get("frawley_subject_role")
        _source_plan=ruler_house_plan(_role)
        _explicit_context=(
            named_event_scope and _source_plan is not None
            and subject_perspective is not None and subject_perspective.accepted
            and subject_perspective.subject_base_house==10
            and (_role!="FOREIGN_RULER" or doctrine_input.get("foreign_context_confirmed") is True)
        )
        if _explicit_context:
            for _key,_label in (("lilly","WILLIAM_LILLY"),("frawley","JOHN_FRAWLEY")):
                _rule=_source_plan[_key]
                _base=_rule["subject_house"]
                _houses=_rule["event_houses"]
                _ctx=_c154_f57_doctrine_engine_context(
                    chart,doctrine=_label,subject_house=_base,event_house=_houses[0],
                    additional_event_houses=tuple(_houses[1:]),
                    reason="Historical house rule verified; event judgment not admitted.")
                _ctx["source_rule"]=_rule
                _ctx["method_scope"]=method_scope(timing_intent.value)
                _ctx["additional_event_results"]=[
                    _c154_f57_doctrine_engine_context(
                        chart,doctrine=_label,subject_house=_base,event_house=_h,
                        reason="Independent radical-house diagnostic; not event judgment.")
                    for _h in _houses[1:]]
                doctrine_engine_results[_key]=_ctx
        elif named_event_scope and doctrine_input.get("frawley_subject_role") == "FOREIGN_RULER" and doctrine_input.get("foreign_context_confirmed") is True:
            doctrine_engine_results["frawley"] = _c154_f57_doctrine_engine_context(
                chart, doctrine="JOHN_FRAWLEY", subject_house=6, event_house=1,
                additional_event_houses=(8,),
                reason="Frawley historical house selection; event interpretation not admitted.",
            )
            doctrine_engine_results["frawley"]["additional_event_results"] = [
                _c154_f57_doctrine_engine_context(
                    chart, doctrine="JOHN_FRAWLEY", subject_house=6, event_house=8,
                    reason="Independent radical H8 diagnostic; not event judgment.",
                )
            ]
        timing_system_results_payload = (
            build_timing_system_results(
                dual_lilly_result,
                dual_frawley_result,
                source_event_id=event_contract_obj.event_id if event_timing_ok else None,
                timing_event_id=(
                    f"TIMING:{event_contract_obj.event_id}:{event_contract_obj.selected_perfection_route}"
                    if event_timing_ok else None
                ),
            )
            if timing_requested or lilly_timing_results is not None or frawley_timing_results is not None
            else None
        )
        doctrine_engine_results["lilly"]["timing_diagnostics"] = _c154_f59_doctrine_timing_diagnostic(
            doctrine_engine_results["lilly"], "WILLIAM_LILLY", intent=timing_intent.value, event=event,
        ) if timing_requested else []
        doctrine_engine_results["frawley"]["timing_diagnostics"] = (
            _c154_f59_doctrine_timing_diagnostic(
                doctrine_engine_results["frawley"], "JOHN_FRAWLEY", intent=timing_intent.value, event=event,
            ) if timing_requested and doctrine_engine_results["frawley"].get("status") == "MATHEMATICAL_EVALUATED"
            else [{"system": "FRAWLEY", "status": "FRAWLEY_TIMING_NOT_ELIGIBLE", "reason_codes": ["FRAWLEY_CONTEXT_UNRESOLVED"]}]
        )
        for additional in doctrine_engine_results["frawley"].get("additional_event_results", []):
            additional["timing_diagnostics"] = _c154_f59_doctrine_timing_diagnostic(
                additional, "JOHN_FRAWLEY", intent=timing_intent.value, event=event,
            ) if timing_requested else []
        # C154-F60: retain the actual future astronomical contact separately
        # from horary timing.  The latter remains fail-closed unless the
        # canonical perfection gate admits the event.
        doctrine_engine_results["lilly"]["aspect_diagnostics"] = _c154_f60_aspect_diagnostic(
            chart, doctrine_engine_results["lilly"], event
        )
        doctrine_engine_results["frawley"]["aspect_diagnostics"] = _c154_f60_aspect_diagnostic(
            chart, doctrine_engine_results["frawley"], event
        )
        for additional in doctrine_engine_results["frawley"].get("additional_event_results", []):
            additional["aspect_diagnostics"] = _c154_f60_aspect_diagnostic(chart, additional, event)
        doctrine_engine_results["lilly"]["timing_evaluator_called"] = lilly_timing_evaluator_called
        doctrine_engine_results["frawley"]["timing_evaluator_called"] = frawley_timing_evaluator_called
        timing_comparison = None
        if timing_intent is not TimingIntent.NONE:
            timing_comparison = {
                "schema_version": "DUAL_TIMING_COMPARISON_V1",
                "event_semantics": event_semantics.value,
                "timing_intent": timing_intent.value,
                "candidates": build_dual_timing_candidates(
                    timing_candidates,
                    event_semantics=event_semantics.value,
                    timing_intent=timing_intent.value,
                ),
            }
        # HORAR_CONTEXT_EVIDENCE_V14
        comparison_report={"status":"INDEPENDENT_CONTEXTS","event_interpretation_certified":False}
        # HORAR_AUDIT_INTEGRATION_V50
        if getattr(request,"include_doctrine_comparison",False):
            from .audit_integration_v50 import build as _audit_build_v50
            comparison_report["audit_integration_v50"]=_audit_build_v50(
                chart,request,house,doctrine_engine_results["frawley"],
                getattr(semantic_entity_v21,"matter",None))
            # HORAR_AUTHOR_INTEGRATION_V55
            from .author_integration_v55 import build as _author_build_v55
            comparison_report["author_integration_v55"]=_author_build_v55(
                chart,perfection_significators,doctrine_engine_results["frawley"],
                comparison_report["audit_integration_v50"],doctrine_input,request_context=request,resolved_proposition=proposition_type) # HORAR_AUTHOR_TERMINAL_V63


        if named_event_scope and (doctrine_engine_results["lilly"].get("source_rule") or
                                  doctrine_engine_results["frawley"].get("source_rule")):
            from .context_evidence import context_report
            comparison_report["context_evidence"]=context_report(
                serialize_structure(chart),doctrine_engine_results,
                {"status":"GENERIC_QUERY_DIAGNOSTIC","perfection":perfection_dict,
                 "significators":serialize_structure(perfection_significators)})
        # HORAR_EVENT_DOCTRINE_V20: source-scoped proposition diagnostics.
        from .event_specific_doctrine_v20 import (scope as event_scope_v20,
            party_pair, frawley_contact_research, report as event_report_v20)
        _matter_v20=getattr(semantic_entity_v21,"matter",None)
        if _matter_v20!="DEATH" and getattr(request.subject_entity_v2,"matter",None)=="DEATH":
            _matter_v20="DEATH"
        _kind_v20=event_scope_v20(proposition_type,_matter_v20,timing_intent.value)
        if _kind_v20:
            _snapshot_v20=multi_role_snapshot or {}
            _pair_v20=party_pair(_kind_v20,_snapshot_v20) if _kind_v20.startswith("WAR") else None
            _war_context_v20=None
            if _pair_v20:
                _war_context_v20=_c154_f57_doctrine_engine_context(chart,
                    doctrine=_kind_v20+"_PARTIES",
                    subject_house=_pair_v20[0]["radical_house"],
                    event_house=_pair_v20[1]["radical_house"],
                    reason="Party contact is diagnostic, not proof of war commencement or termination.")
                _war_context_v20["aspect_diagnostics"]=_c154_f60_aspect_diagnostic(chart,_war_context_v20,event)
            _checks_v20=[]
            if _kind_v20=="DEATH_TIMING":
                for _row_v20 in (comparison_report.get("context_evidence") or {}).get("contexts",[]):
                    if str(_row_v20.get("context_id","")).startswith("FRAWLEY"):
                        _checks_v20.append({"context_id":_row_v20["context_id"],**frawley_contact_research(
                            chart,_row_v20.get("subject_planet"),_row_v20.get("event_planet"),
                            exact=find_dynamic_exact_aspect,station=find_first_dynamic_station)})
            comparison_report["event_specific_doctrine"]=event_report_v20(_kind_v20,
                snapshot=_snapshot_v20,contexts=comparison_report.get("context_evidence") or {},
                contact_checks=_checks_v20,war_context=_war_context_v20,
                event=serialize_structure(asdict(event_contract_obj)),
                timing_answer=timing_answer or {},timing_candidates=timing_candidates)
        # HORAR_SOURCE_RESEARCH_V23: frozen source-scoped report.
        if _kind_v20:
            from .source_research_v23 import research
            _report_v23=comparison_report["event_specific_doctrine"]
            _report_v23["source_research_v23"]=research(
                serialize_structure(chart),_report_v23,
                comparison_report.get("context_evidence") or {},_snapshot_v20,
                contact_evaluator=lambda a,b:frawley_contact_research(chart,a,b,
                    exact=find_dynamic_exact_aspect,station=find_first_dynamic_station))
        # HORAR_FRAWLEY_DIAGNOSTIC_V24
        if _kind_v20:
            from .frawley_diagnostic_v24 import evaluate as _frawley_v24
            _report_v23["frawley_diagnostic_v24"]=_frawley_v24(
                serialize_structure(chart),comparison_report.get("context_evidence") or {},
                exact=lambda a,b,**kw:find_dynamic_exact_aspect(chart,a,b,**kw),
                station=lambda p,**kw:find_first_dynamic_station(chart,p,**kw),
                ingress=lambda p,**kw:find_first_dynamic_sign_ingress(chart,p,**kw))
        # HORAR_ALTERNATIVE_RESEARCH_V25
        if _kind_v20:
            from .alternative_research_v25 import review as _alternatives_v25
            _report_v23["alternative_research_v25"]=_alternatives_v25(
                serialize_structure(chart),_report_v23,comparison_report.get("context_evidence") or {},
                contact_evaluator=lambda a,b:frawley_contact_research(chart,a,b,
                    exact=find_dynamic_exact_aspect,station=find_first_dynamic_station))
        # HORAR_INTEGRATION_V26_V29
        from .integrated_doctrine_v26_v29 import conflict as _conflict_v26, timing as _timing_v27
        if _kind_v20 and _kind_v20.startswith("WAR"):
            _report_v23["conflict_doctrine_v26"]=_conflict_v26(
                serialize_structure(chart),_report_v23,_snapshot_v20,
                comparison_report.get("context_evidence") or {},
                exact=lambda a,b,**kw:find_dynamic_exact_aspect(chart,a,b,**kw),
                station=lambda p,**kw:find_first_dynamic_station(chart,p,**kw),
                ingress=lambda p,**kw:find_first_dynamic_sign_ingress(chart,p,**kw))
        _timing_report_v27=_timing_v27(serialize_structure(chart),kind=_kind_v20,
            proposition=proposition_type,intent=timing_intent.value,
            event=serialize_structure(asdict(event_contract_obj)),answer=timing_answer,
            candidates=timing_candidates,system_results=timing_system_results_payload,
            frawley_inputs=[x.model_dump(mode="json") for x in request.frawley_timing_inputs],
            lilly_inputs=[x.model_dump(mode="json") for x in request.lilly_timing_inputs])
        if _timing_report_v27 is not None:
            comparison_report["symbolic_timing_research_v27"]=_timing_report_v27
        # HORAR_CHRONOLOGY_V30_V32
        from .chronology_v30_v32 import report as _chrono_v30,timing_gate as _gate_v31
        comparison_report["frawley_chronology_v30"]=_chrono_v30(
            serialize_structure(chart),comparison_report,serialize_structure(perfection_significators),kind=_kind_v20)
        if timing_requested:
            comparison_report["timing_gate_v31"]=_gate_v31(
                serialize_structure(asdict(event_contract_obj)),timing_answer,event_timing_reason)
        # HORAR_ROUTE_AUTHORITY_V37
        if timing_requested:
            from .route_authority_v37 import gate as _gate_v33,author_review as _author_v34
            _event_v37=serialize_structure(asdict(event_contract_obj))
            comparison_report["timing_admission_v33"]=_gate_v33(
                _event_v37,timing_answer,_kind_v20,event_timing_reason)
            comparison_report["author_timing_v34"]=_author_v34(
                serialize_structure(chart),_event_v37,timing_answer,timing_system_results_payload,
                kind=_kind_v20,proposition=proposition_type,intent=timing_intent.value,
                frawley_inputs=[x.model_dump(mode="json") for x in request.frawley_timing_inputs],
                lilly_inputs=[x.model_dump(mode="json") for x in request.lilly_timing_inputs])
        # HORAR_WAR_SETTLEMENT_V38
        if _kind_v20=="WAR_END":
            from .war_settlement_v38 import evaluate as _settlement_v38
            _report_v23["war_settlement_v38"]=_settlement_v38(serialize_structure(chart),comparison_report)
        stage = "serialization"
        dual_engine_diagnostics = None
        if __import__("os").environ.get("HORAR_DUAL_DIAGNOSTICS_V1") == "1":
            from horary_engine.production_adapter_boundary import build_adapter_dual_diagnostics
            dual_engine_diagnostics = build_adapter_dual_diagnostics(event, house)
        # HORAR_COMPARISON_PROFILES_V25
        from .comparison_profiles_v25 import report as profile_report_v25
        comparison_report["profiles_v25"]=profile_report_v25(
            serialize_structure(chart),request.include_doctrine_comparison,doctrine_engine_results)
        # HORAR_PROFILE_EVIDENCE_V31
        from .profile_evidence_v31 import build as build_profile_v31
        try:
            comparison_report["profile_evidence_v31"]=build_profile_v31(
                event,chart,house,perfection_significators,request.include_house_system_comparison)
        except Exception as exc:
            __import__("logging").getLogger(__name__).exception("V31 profile evidence unavailable")
            comparison_report["profile_evidence_v31"]={"status":"UNAVAILABLE","reason":type(exc).__name__}
        payload = HoraryAnalysisPayloadV1(
            dual_engine_diagnostics=dual_engine_diagnostics,
            engine=engine_identity(),
            doctrine_provenance=AnalysisDoctrineProvenance(
                orb_policy_version=LILLY_PLANETARY_MOIETY_V1,
                direct=MechanismDoctrineProvenance(
                    evaluated=True,
                    orb_policy_version=LILLY_PLANETARY_MOIETY_V1,
                ),
                translation=MechanismDoctrineProvenance(
                    evaluated=True,
                    orb_policy_version=LILLY_PLANETARY_MOIETY_V1,
                ),
                collection=MechanismDoctrineProvenance(
                    evaluated=True,
                    orb_policy_version=LILLY_PLANETARY_MOIETY_V1,
                ),
            ),
            question=request.question,
            timing_requested=timing_requested,
            timing_intent=timing_intent,
            event_semantics=event_semantics,
            questioner_perspective=request.questioner_perspective,
            subject_mode=request.subject_mode,
            subject_perspective=(
                None if request.subject_mode == "OTHER" else question_subject_perspective(
                    request.question, request.questioner_perspective.value,
                    request.subject_perspective,
                    request.client_name if request.questioner_perspective.value == "CLIENT_IS_QUERENT" else None,
                )
            ),
            subject_entity_v2=request.subject_entity_v2,
            subject_entity_v2_1=semantic_entity_v21,
            proposition=multi_role_snapshot,
            duration_request=(
                None if request.duration_request is None
                else request.duration_request.model_dump(mode="json")
            ),
            natural_scale_decision=(
                None if scale_input is None else scale_input.model_dump(mode="json")
            ),
            proposition_type=proposition_type,
            event=event.to_dict(), house_resolution=serialize_structure(house),
            chart=serialize_structure(chart),
            significators={
                **serialize_structure(perfection_significators),
                **({"generic_query_judgment_diagnostic":generic_judgment}
                   if generic_judgment is not None else {}),
                **({"named_person_ownership": _c154_f50_ownership_evidence(chart, request, house)}
                   if _c154_f50_ownership_evidence(chart, request, house) is not None
                   else {}),
                **({"named_person_event_perfection_diagnostic": diagnostic}
                   if (diagnostic := _c154_f51_shadow_perfection(chart, request, house)) is not None
                   else {}),
            },
            perfection=perfection_dict,
            perfection_summary=result.resolution.to_dict(),
            reception=reception.to_dict(),
            essential_conditions={
                "querent": querent_condition.to_dict(),
                "quesited": quesited_condition.to_dict(),
                "moon": moon_condition.to_dict(),
            },
            motion_conditions=motion_conditions,
            moon_chronology=serialize_structure(moon_chronology),
            moon_void_of_course=serialize_structure(moon_void_of_course),
            next_moon_contact_evidence=serialize_structure(next_moon_contact_evidence),
            symbolic_timing=symbolic_timing,
            calendar_projection=calendar_projection,
            timing_candidates=timing_candidates,
            timing_system_results=timing_system_results_payload,
            lilly={"engine_result": doctrine_engine_results["lilly"], "timing_diagnostics": doctrine_engine_results["lilly"].get("timing_diagnostics")},
            frawley={"engine_result": doctrine_engine_results["frawley"], "timing_diagnostics": doctrine_engine_results["frawley"].get("timing_diagnostics")},
            doctrine_comparison=comparison_report,
            timing_comparison=timing_comparison,
            doctrine_engine_results=doctrine_engine_results,
            timing_answer=timing_answer,
            event_contract=serialize_structure({
                **asdict(event_contract_obj),
                "timing_event": (None if not event_contract_obj.timing_eligible else asdict(event_contract_obj.timing_event())),
            }),
            house_selection_provenance=(
                {
                    "source": request.house_selection_source,
                    "assistant_version": request.house_assistant_version,
                    "recommendation_hash": request.house_recommendation_hash,
                }
                if request.house_selection_source != "MANUAL"
                else None
            ),
            final_judgment=final_judgment,
            capabilities={"final_judgment": final_judgment is not None},
            limitations=LIMITATIONS,
        )
        # HORAR_THREE_HOUSE_BRIDGE_V1
        if request.include_house_system_comparison:
            from .house_system_bridge import compare_house_systems
            _raw = proposition_type or request.proposition_type or "EVENT_OCCURRENCE"
            try:
                _kind = PropositionType(_raw)
            except ValueError:
                _kind = PropositionType.EVENT_OCCURRENCE
            if request.house.mode == "RADICAL":
                _target = StructuredQuestionTarget.radical(request.house.radical_house, proposition_type=_kind)
            else:
                _target = StructuredQuestionTarget.turned(
                    reference_house=request.house.reference_house,
                    house=request.house.turned_house_number, proposition_type=_kind)
            _comparison = compare_house_systems(event, _target, primary_chart=chart)
            payload = HoraryAnalysisPayloadV1.model_validate_json(
                payload.model_copy(update={"house_system_comparison": _comparison}).model_dump_json())
        return CompletedAnalysis(analysis=payload, analysis_sha256=analysis_sha256(payload))
    except Exception as exc:
        candidate_status = _unsupported_candidate(exc) if stage == "perfection" else None
        if candidate_status is not None:
            return UnsupportedEngineState(error=IntegrationError(
                code="HORAR_PIPELINE_UNSUPPORTED_CANDIDATE_STATE", stage=stage,
                engine_candidate_status=candidate_status,
                exception_type=type(exc).__name__, message=str(exc),
            ))
        return UnexpectedEngineFailure(error=IntegrationError(
            code="HORAR_UNEXPECTED_ENGINE_FAILURE", stage=stage,
            exception_type=type(exc).__name__, message=str(exc),
        ))
