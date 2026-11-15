"""Canonical, non-predictive timing evidence projection.

This module exposes facts already present in an immutable Horar analysis.  It
does not select a route, convert degrees to units, or project a date.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
from typing import Any

from pydantic import Field, JsonValue, model_validator

from .models import CompletedAnalysis, StrictModel
from .serialization import canonical_json, freeze_json


class TimingRouteEvidence(StrictModel):
    route_id: str
    mechanism: str
    certification_status: str
    source_planet: str | None = None
    translator_or_collector: str | None = None
    target_planet: str | None = None
    source_event_id: str | None = None
    target_event_id: str | None = None
    completion_event_id: str | None = None
    applying_state: str | None = None
    degrees_to_completion: float | None = None
    astronomical_exact_jd: float | None = None
    astronomical_exact_datetime_utc: datetime | None = None
    astronomical_time_from_chart_days: float | None = None
    source_contact_jd: float | None = None
    source_contact_datetime_utc: datetime | None = None
    source_contact_relative_days: float | None = None
    target_contact_jd: float | None = None
    target_contact_datetime_utc: datetime | None = None
    target_contact_relative_days: float | None = None
    planetary_motion: dict[str, JsonValue] | None = None
    planetary_speed: float | None = None
    station_before_completion: bool | None = None
    refranation_before_completion: bool | None = None
    prohibition_before_completion: bool | None = None
    frustration_before_completion: bool | None = None
    sign: str | None = None
    sign_modality: str | None = None
    radical_house: int | None = Field(default=None, ge=1, le=12)
    house_condition: str | None = None
    qualification_codes: tuple[str, ...] = ()
    unresolved_fields: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    provenance: dict[str, JsonValue] = {}

    @model_validator(mode="after")
    def freeze_nested(self):
        object.__setattr__(self, "planetary_motion", freeze_json(self.planetary_motion))
        object.__setattr__(self, "provenance", freeze_json(self.provenance))
        return self


class HoraryTimingEvidence(StrictModel):
    schema_version: str = "1.0"
    analysis_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    chart_datetime_utc: datetime
    chart_jd: float
    timing_requested: bool | None
    timing_intent: str | None = None
    final_judgment_status: str | None = None
    perfection_status: str | None = None
    decisive_mechanism: tuple[str, ...] = ()
    routes: tuple[TimingRouteEvidence, ...] = ()
    moon_chronology: dict[str, JsonValue] | None = None
    unresolved_evidence: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    provenance: dict[str, JsonValue] = {}
    evidence_sha256: str

    @model_validator(mode="after")
    def freeze_nested(self):
        object.__setattr__(self, "moon_chronology", freeze_json(self.moon_chronology))
        object.__setattr__(self, "provenance", freeze_json(self.provenance))
        return self


def _event_index(value: Any, result: dict[str, dict[str, Any]] | None = None):
    result = {} if result is None else result
    if isinstance(value, dict):
        event_id = value.get("event_id")
        if isinstance(event_id, str):
            result[event_id] = value
        for item in value.values():
            _event_index(item, result)
    elif isinstance(value, list):
        for item in value:
            _event_index(item, result)
    return result


def _event_datetime(event: dict[str, Any] | None):
    if not event:
        return None


def _event_jd(event: dict[str, Any] | None):
    if not event:
        return None
    return event.get("exact_jd_ut", event.get("jd_ut"))
    value = event.get("exact_datetime")
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _planet_fact(chart: dict[str, Any], planet: str | None):
    if not planet:
        return None
    return chart.get("planets", {}).get(planet)


def _route_id(item: dict[str, Any], index: int) -> str:
    if item.get("route_id"):
        return str(item["route_id"])
    mechanism = "TRANSLATION"
    actor = item.get("translator") or item.get("collector") or "UNKNOWN"
    source = item.get("source_planet") or item.get("querent_planet") or "UNKNOWN"
    target = item.get("target_planet") or item.get("quesited_planet") or "UNKNOWN"
    event = item.get("target_event_id") or item.get("source_event_id") or f"INDEX-{index}"
    return f"{mechanism}:{actor}:{source}:{target}:{event}"


def build_timing_evidence(completed: CompletedAnalysis) -> HoraryTimingEvidence:
    """Project one saved analysis without adding timing doctrine."""
    if not isinstance(completed, CompletedAnalysis):
        raise TypeError("completed must be CompletedAnalysis")
    payload = completed.analysis.model_dump(mode="python")
    chart = payload["chart"]
    event = payload["event"]
    perfection = payload.get("perfection", {})
    aggregation = perfection.get("aggregation", {})
    translations = aggregation.get("translations", []) or []
    event_map = _event_index(payload.get("perfection"))
    event_map = _event_index(payload.get("moon_chronology"), event_map)
    event_map.update(_event_index(payload.get("next_moon_contact_evidence")))
    routes: list[TimingRouteEvidence] = []
    evidence_ids: list[str] = []
    unresolved: list[str] = []

    for index, item in enumerate(translations):
        source_id = item.get("source_event_id")
        target_id = item.get("target_event_id")
        target_event = event_map.get(target_id)
        source_event = event_map.get(source_id)
        target_dt = _event_datetime(target_event)
        source_dt = _event_datetime(source_event)
        target_jd = _event_jd(target_event)
        source_jd = _event_jd(source_event)
        target_planet = item.get("target_planet")
        target_fact = _planet_fact(chart, target_planet)
        sign = None
        modality = None
        if target_fact and isinstance(target_fact.get("longitude"), (int, float)):
            # Sign/modality are factual chart projections; no timing unit is selected.
            longitude = float(target_fact["longitude"]) % 360.0
            signs = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
                     "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces")
            sign = signs[int(longitude // 30)]
            modality = ("CARDINAL", "FIXED", "MUTABLE")[int(longitude // 30) % 3]
        rid = _route_id(item, index)
        prefix = f"TIME:ROUTE:{rid}"
        ids = (
            f"{prefix}:TARGET", f"{prefix}:DEGREES", f"{prefix}:RELATIVE_DAYS",
            f"{prefix}:MODALITY", f"{prefix}:MOTION",
        )
        unresolved_fields = []
        if target_jd is None:
            unresolved_fields.append("TARGET_EXACT_JD_UNAVAILABLE")
        if target_dt is None:
            unresolved_fields.append("TARGET_EXACT_DATETIME_UNAVAILABLE")
        unresolved_fields.extend(("HOUSE_CONDITION_UNAVAILABLE", "PROHIBITION_STATUS_UNAVAILABLE",
                                  "FRUSTRATION_STATUS_UNAVAILABLE"))
        motion = {}
        for role, planet in (("translator", item.get("translator")), ("target", target_planet)):
            fact = _planet_fact(chart, planet)
            if fact:
                speed = fact.get("speed_longitude")
                motion[role] = {
                    "planet": planet,
                    "direction": "RETROGRADE" if float(speed or 0) < 0 else "DIRECT",
                    "speed_longitude": speed,
                }
        route = TimingRouteEvidence(
            route_id=rid, mechanism="TRANSLATION",
            certification_status=item.get("status", "UNKNOWN"),
            source_planet=item.get("source_planet"),
            translator_or_collector=item.get("translator"),
            target_planet=target_planet,
            source_event_id=source_id, target_event_id=target_id,
            completion_event_id=target_id,
            degrees_to_completion=item.get("target_remaining_angular_distance_deg"),
            astronomical_exact_jd=target_jd,
            astronomical_exact_datetime_utc=target_dt,
            astronomical_time_from_chart_days=item.get("target_time_days"),
            source_contact_jd=source_jd, source_contact_datetime_utc=source_dt,
            source_contact_relative_days=item.get("source_time_days"),
            target_contact_jd=target_jd, target_contact_datetime_utc=target_dt,
            target_contact_relative_days=item.get("target_time_days"),
            planetary_motion=(motion or None),
            # A route has more than one moving body; preserving each speed in
            # planetary_motion avoids silently selecting a timing authority.
            planetary_speed=None,
            station_before_completion=(item.get("station_time_days") is not None),
            refranation_before_completion=item.get("refranation"),
            sign=sign, sign_modality=modality,
            qualification_codes=(() if item.get("translation_verified") else (item.get("status", "UNVERIFIED"),)),
            unresolved_fields=tuple(unresolved_fields), evidence_ids=ids,
            provenance={"source": "saved_analysis.perfection.aggregation.translations",
                        "completion_profile": "TARGET_CONTACT"},
        )
        routes.append(route); evidence_ids.extend(ids); unresolved.extend(
            f"{rid}:{field}" for field in unresolved_fields
        )

    direct = aggregation.get("direct", {})
    if direct:
        rid = "DIRECT:PRIMARY"
        if direct.get("direct_perfection_verified") or direct.get("primary_dynamic_event"):
            ids = tuple(f"TIME:ROUTE:{rid}:{x}" for x in ("TARGET", "DEGREES", "RELATIVE_DAYS", "MOTION"))
            primary_event = direct.get("primary_dynamic_event") or {}
            primary_ref = event_map.get(primary_event.get("event_id"), primary_event)
            routes.append(TimingRouteEvidence(
                route_id=rid, mechanism="DIRECT",
                certification_status=direct.get("status", "UNKNOWN"),
                source_planet=direct.get("querent_planet"), target_planet=direct.get("quesited_planet"),
                completion_event_id=primary_event.get("event_id"),
                degrees_to_completion=direct.get("primary_remaining_angular_distance_deg"),
                astronomical_exact_jd=_event_jd(primary_ref),
                astronomical_exact_datetime_utc=_event_datetime(primary_ref),
                astronomical_time_from_chart_days=primary_ref.get("time_from_chart_days") or direct.get("projected_primary_time_days"),
                unresolved_fields=("DIRECT_EXACT_EVENT_PROJECTION_UNAVAILABLE",), evidence_ids=ids,
                provenance={"source": "saved_analysis.perfection.aggregation.direct"},
            )); evidence_ids.extend(ids)
        else:
            unresolved.append("DIRECT:NO_CERTIFIED_ROUTE")

    for index, item in enumerate(aggregation.get("collections", []) or []):
        rid = f"COLLECTION:{item.get('collector', 'UNKNOWN')}:{index}"
        ids = tuple(f"TIME:ROUTE:{rid}:{x}" for x in ("CONTACTS", "MOTION", "HOUSE"))
        routes.append(TimingRouteEvidence(
            route_id=rid, mechanism="COLLECTION",
            certification_status=item.get("status", "COLLECTION_NOT_VERIFIED"),
            source_planet=item.get("querent_planet"),
            translator_or_collector=item.get("collector"),
            target_planet=item.get("quesited_planet"),
            qualification_codes=("COLLECTION_COMPLETION_UNRESOLVED",),
            unresolved_fields=("COLLECTION_COMPLETION_EVENT_UNRESOLVED", "SYMBOLIC_COMPLETION_UNRESOLVED"),
            evidence_ids=ids,
            provenance={"source": "saved_analysis.perfection.aggregation.collections"},
        ))
        evidence_ids.extend(ids)
        unresolved.extend((f"{rid}:COLLECTION_COMPLETION_EVENT_UNRESOLVED", f"{rid}:SYMBOLIC_COMPLETION_UNRESOLVED"))

    moon = payload.get("moon_chronology")
    if moon is not None:
        evidence_ids.append("TIME:MOON:CHRONOLOGY")
        evidence_ids.append("TIME:MOON:NEXT_CONTACT")
    if not routes:
        unresolved.append("NO_TIMING_ROUTE_EVIDENCE")
    if len([r for r in routes if r.certification_status == "TRANSLATION_VERIFIED"]) > 1:
        unresolved.append("MULTIPLE_CERTIFIED_ROUTES_ROUTE_PRIORITY_UNRESOLVED")
    result = HoraryTimingEvidence(
        analysis_sha256=completed.analysis_sha256,
        chart_datetime_utc=datetime.fromisoformat(event["utc_datetime"].replace("Z", "+00:00")),
        chart_jd=chart["jd_ut"], timing_requested=payload.get("timing_requested"),
        timing_intent=payload.get("timing_intent"),
        final_judgment_status=(payload.get("final_judgment") or {}).get("status"),
        perfection_status=(payload.get("perfection_summary") or {}).get("status"),
        decisive_mechanism=tuple((payload.get("perfection_summary") or {}).get("verified_mechanisms", ())),
        routes=tuple(routes), moon_chronology=moon,
        unresolved_evidence=tuple(sorted(set(
            unresolved + ([] if "timing_requested" in payload else ["TIMING_REQUEST_FLAG_NOT_PERSISTED"])
        ))),
        evidence_ids=tuple(evidence_ids),
        provenance={"source": "immutable_saved_analysis", "engine": payload["engine"]},
        evidence_sha256="0" * 64,
    )
    body = result.model_dump(mode="python"); body["evidence_sha256"] = None
    digest = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    return result.model_copy(update={"evidence_sha256": digest})


__all__ = ["TimingRouteEvidence", "HoraryTimingEvidence", "build_timing_evidence"]
