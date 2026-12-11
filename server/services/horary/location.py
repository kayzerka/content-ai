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

# HORAR_SETTLEMENT_IDENTITY_V2
import math as _location_math_v2
import unicodedata as _location_unicode_v2

# Verified settlement centre; not a client's address. NGA geographic name
# record Irpin, Ukraine: https://geonames.nga.mil/geon-ags/rest/services/RESEARCH/GIS_OUTPUT/MapServer/0/4053704/htmlPopup?f=html
# OSM/GeoNames independent centre is within 400 m of this reference.
# Keep this small reviewed exception explicit; never learn a city centre
# from a previously mislabeled river/POI or silently change old archives.
_LOCATION_COUNTRIES_V2={
    "ua":("ukraine","україна","украина","ukraina","ukraine"),
    "de":("germany","deutschland","німеччина","германия"),
    "pl":("poland","polska","польща","польша"),
    "gb":("united kingdom","great britain","uk","велика британія","великобритания","england","англія","англия"),
    "nl":("netherlands","nederland","нідерланди","нидерланды","голландия"),
    "fr":("france","frankreich","франція","франция"),
    "cz":("czechia","czech republic","tschechien","česko","чехія","чехия"),
    "at":("austria","österreich","австрія","австрия"),
    "us":("united states","united states of america","usa","сша"),
    "es":("spain","españa","spanien","іспанія","испания"),
    "it":("italy","italia","italien","італія","италия"),
    "be":("belgium","belgië","belgique","бельгія","бельгия"),
}
_LOCATION_SETTLEMENT_TYPES_V2={"city","town","village","hamlet","isolated_dwelling","municipality"}
def _location_norm_v2(x):
    return " ".join(_location_unicode_v2.normalize("NFKC",str(x or "")).casefold().replace("’","'").replace("ʼ","'").split())
def _location_country_v2(name):
    x=_location_norm_v2(name)
    for code,aliases in _LOCATION_COUNTRIES_V2.items():
        if x==code or x in aliases:return code
    # ISO codes and optional installed country registry. No new dependency.
    if len(x)==2 and x.isascii() and x.isalpha():return x
    try:
        import pycountry
        return pycountry.countries.lookup(name).alpha_2.lower()
    except (ImportError,LookupError,AttributeError):return None
def _location_names_v2(record):
    names=[record.get("name"),str(record.get("display_name") or "").split(",")[0]]
    details=record.get("namedetails") or {}
    if isinstance(details,dict):
        for k,v in details.items():
            if isinstance(v,str) and (k=="name" or k.startswith(("name:","official_name","alt_name","short_name"))):
                names.extend(v.split(";"))
    return {_location_norm_v2(x) for x in names if x}
def _location_accepted_v2(record,country,place):
    if not isinstance(record,dict):return False
    category=record.get("category") or record.get("class")
    typ=record.get("type");addrtype=record.get("addresstype")
    # Administrative boundaries are accepted only when the provider
    # identifies them as a named settlement, not a region, river or POI.
    if not ((category=="place" and typ in _LOCATION_SETTLEMENT_TYPES_V2 and addrtype in _LOCATION_SETTLEMENT_TYPES_V2)
            or (category=="boundary" and typ=="administrative" and addrtype in _LOCATION_SETTLEMENT_TYPES_V2)):
        return False
    address=record.get("address") or {}
    if not isinstance(address,dict):return False
    actual=str(address.get("country_code") or "").casefold();expected=_location_country_v2(country)
    if not actual or (actual!=expected if expected else _location_norm_v2(address.get("country"))!=_location_norm_v2(country)):
        return False
    parts=[_location_norm_v2(x) for x in place.split(",") if x.strip()]
    if not parts or parts[0] not in _location_names_v2(record):return False
    contexts={_location_norm_v2(x) for x in str(record.get("display_name") or "").split(",")}
    contexts.update(_location_norm_v2(v) for v in address.values() if isinstance(v,str))
    if any(x not in contexts for x in parts[1:]):return False
    try:
        lat=float(record["lat"]);lon=float(record["lon"])
        return _location_math_v2.isfinite(lat) and _location_math_v2.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180
    except (KeyError,ValueError,TypeError):return False

def _location_irpin_v2(country,place):
    parts=[_location_norm_v2(x) for x in place.split(",") if x.strip()]
    return bool(_location_country_v2(country)=="ua" and parts and parts[0] in
        {"ірпінь","ирпень","irpin","irpin'","irpen","irpen'"} and all(x in
        {"київська область","киевская область","kyiv oblast","kiev oblast","kyiv region","bucha raion","бучанський район"} for x in parts[1:]))

def _resolve_settlement_v2(self,country,place):
    key="settlement-v2|"+self._key(country,place)
    if _location_irpin_v2(country,place):
        return [LocationCandidate(display_name="Ірпінь, Київська область, Україна",city="Ірпінь",
            region="Київська область",country="Україна",latitude=50.522007,longitude=30.240371,timezone="Europe/Kyiv")]
    with self._lock:cached=self._read_cache().get(key)
    if cached is not None:
        try:
            candidates=[LocationCandidate(**item) for item in cached]
            if candidates and all(_location_math_v2.isfinite(c.latitude) and _location_math_v2.isfinite(c.longitude)
                and -90<=c.latitude<=90 and -180<=c.longitude<=180 and ZoneInfo(c.timezone) for c in candidates):return candidates
        except (ValueError,TypeError,KeyError,ZoneInfoNotFoundError):pass
    if self._timezone_finder is None:raise LocationResolutionError("Coordinate timezone resolver is unavailable")
    params={"q":f"{place}, {country}","format":"jsonv2","addressdetails":1,"namedetails":1,
            "limit":20,"accept-language":"uk,ru,en,de"}
    code=_location_country_v2(country)
    if code:params["countrycodes"]=code
    try:
        response=self.session.get("https://nominatim.openstreetmap.org/search",params=params,
            headers={"User-Agent":self.user_agent},timeout=8)
        response.raise_for_status();records=response.json()
    except (requests.RequestException,ValueError) as exc:raise LocationResolutionError("Geocoding provider unavailable") from exc
    candidates=[];seen=set()
    for record in records if isinstance(records,list) else []:
        if not _location_accepted_v2(record,country,place):continue
        try:
            lat,lon=float(record["lat"]),float(record["lon"])
            tz=self._timezone_finder.timezone_at(lng=lon,lat=lat)
            if not tz:continue
            ZoneInfo(tz);address=record["address"]
            city=str(record.get("name") or str(record.get("display_name","")).split(",")[0]).strip()
            if not city:continue
            identity=(round(lat,5),round(lon,5),tz)
            if identity in seen:continue
            seen.add(identity)
            candidates.append(LocationCandidate(display_name=str(record["display_name"]),city=city,
                region=address.get("state") or address.get("region"),country=str(address["country"]),
                latitude=lat,longitude=lon,timezone=tz))
        except (KeyError,TypeError,ValueError,ZoneInfoNotFoundError):continue
    if not candidates:raise LocationResolutionError("No unambiguous settlement with matching name and country found")
    with self._lock:
        cache=self._read_cache();cache[key]=[c.as_dict() for c in candidates]
        try:self._write_cache(cache)
        except OSError:pass
    return candidates

LocationResolver.resolve=_resolve_settlement_v2
