"""Read-only live chart using the same engine as the final calculation."""
from datetime import datetime, timezone
from threading import Lock
from zoneinfo import ZoneInfo
from typing import Literal

from pydantic import Field, model_validator

from .models import StrictModel, EventRequest, RadicalHouseRequest, TurnedHouseRequest, HouseNumber
from .serialization import serialize_structure

_lock = Lock()


class LiveChartBusy(Exception):
    pass


class LiveChartRequest(StrictModel):
    event: EventRequest
    chart_time_source: Literal["SERVER_NOW", "MANUAL"] = "MANUAL"
    house: RadicalHouseRequest | TurnedHouseRequest | None = None
    role_houses: list[HouseNumber] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def exclusive_house(self):
        if self.house is not None and self.role_houses:
            raise ValueError("Select a single house or independent role houses")
        return self


def calculate_live_chart(payload: LiveChartRequest):
    from horary_engine.event import HoraryEvent
    from horary_engine.chart import build_chart_from_event
    from horary_engine.houses import resolve_radical_house, resolve_turned_house

    # Swiss Ephemeris may have process-global settings. Serialize preview calls.
    # Final chart analysis already runs in its own existing subprocess.
    if not _lock.acquire(blocking=False):
        raise LiveChartBusy()
    try:
        source = payload.event
        instant = (datetime.now(timezone.utc) if payload.chart_time_source == "SERVER_NOW"
                   else source.datetime.astimezone(timezone.utc))
        event = HoraryEvent.from_utc(
            utc_datetime=instant, timezone_name=source.timezone,
            latitude=source.latitude, longitude=source.longitude,
            location_name=source.location_name,
        )
        chart = build_chart_from_event(event)
        houses = list(dict.fromkeys(payload.role_houses))
        base = None
        if payload.house is not None:
            if payload.house.mode == "RADICAL":
                resolution = resolve_radical_house(payload.house.radical_house)
            else:
                base = payload.house.reference_house
                resolution = resolve_turned_house(base, payload.house.turned_house_number)
            houses = [resolution.radical_house]
        from .antiscia_preview import antiscia_evidence, five_degree_preview
        geometry = serialize_structure(chart)
        from .preview_conditions import collect_conditions
        return {
            "modern_affetics_v1": __import__("services.horary.modern_affetics_v1", fromlist=["collect_modern_affetics"]).collect_modern_affetics(chart, event),
            "engine_planet_conditions": collect_conditions(chart),
            "antiscia_preview": antiscia_evidence(geometry),
            "five_degree_reference": five_degree_preview(geometry),
            "chart": serialize_structure(chart),
            "event": event.to_dict(),
            "selected_houses": houses,
            "base_house": base,
            "chart_time_source": payload.chart_time_source,
            "preview_only": True,
        }
    finally:
        _lock.release()
