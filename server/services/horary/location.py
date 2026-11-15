"""Chart-location geocoding and coordinate-based timezone resolution.

The provider is deliberately isolated so tests can replace it without network
access. Results are cached by normalized country/place, while the selected
coordinates and IANA timezone remain part of each calculation snapshot.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import requests
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:  # optional at import time; deployments install it from requirements
    from timezonefinder import TimezoneFinder
except ImportError:  # pragma: no cover - exercised by dependency checks
    TimezoneFinder = None


class LocationResolutionError(ValueError):
    pass


@dataclass(frozen=True)
class LocationCandidate:
    display_name: str
    city: str
    region: str | None
    country: str
    latitude: float
    longitude: float
    timezone: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocationResolver:
    def __init__(self, cache_path: str | Path | None = None, *, session=None, user_agent: str | None = None):
        self.cache_path = Path(cache_path or os.environ.get("HORARY_LOCATION_CACHE_PATH", "data/horary_location_cache.json"))
        self.session = session or requests.Session()
        self.user_agent = user_agent or os.environ.get("HORARY_GEOCODER_USER_AGENT", "Regresolog-Horary/1.0")
        self._lock = Lock()
        self._timezone_finder = TimezoneFinder() if TimezoneFinder is not None else None

    @staticmethod
    def _key(country: str, place: str) -> str:
        country = " ".join(country.split()).casefold()
        place = " ".join(place.split()).casefold()
        if not country or not place:
            raise LocationResolutionError("country and place are required")
        return f"{country}|{place}"

    def _read_cache(self) -> dict[str, list[dict[str, Any]]]:
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return {}

    def _write_cache(self, cache: dict[str, list[dict[str, Any]]]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="horary-location-", suffix=".json", dir=self.cache_path.parent)
        try:
            with open(fd, "w", encoding="utf-8") as fh:
                json.dump(cache, fh, ensure_ascii=False, sort_keys=True)
            os.replace(tmp, self.cache_path)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass

    def resolve(self, country: str, place: str) -> list[LocationCandidate]:
        key = self._key(country, place)
        with self._lock:
            cached = self._read_cache().get(key)
        if cached is not None:
            return [LocationCandidate(**item) for item in cached]
        if self._timezone_finder is None:
            raise LocationResolutionError("Coordinate timezone resolver is unavailable")
        try:
            response = self.session.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": f"{place}, {country}", "format": "jsonv2", "addressdetails": 1, "limit": 5},
                headers={"User-Agent": self.user_agent}, timeout=8,
            )
            response.raise_for_status()
            records = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise LocationResolutionError("Geocoding provider unavailable") from exc
        candidates: list[LocationCandidate] = []
        for record in records if isinstance(records, list) else []:
            try:
                lat, lon = float(record["lat"]), float(record["lon"])
                timezone = self._timezone_finder.timezone_at(lng=lon, lat=lat)
                if not timezone:
                    continue
                ZoneInfo(timezone)
                address = record.get("address") or {}
                city = (address.get("city") or address.get("town") or address.get("village")
                        or address.get("municipality") or place).strip()
                candidates.append(LocationCandidate(
                    display_name=str(record.get("display_name") or f"{place}, {country}"),
                    city=city, region=address.get("state") or address.get("region"),
                    country=str(address.get("country") or country), latitude=lat,
                    longitude=lon, timezone=timezone,
                ))
            except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
                continue
        if not candidates:
            raise LocationResolutionError("No unambiguous location with timezone found")
        with self._lock:
            cache = self._read_cache()
            cache[key] = [item.as_dict() for item in candidates]
            try:
                self._write_cache(cache)
            except OSError:
                pass
        return candidates
