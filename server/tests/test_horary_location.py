import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

from services.horary import location
from datetime import datetime
from zoneinfo import ZoneInfo


def test_timezonefinder_runtime_dependency_is_available():
    assert location.TimezoneFinder is not None


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


class FakeSession:
    def __init__(self, body):
        self.body = body
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse(self.body)


class FailingSession:
    def get(self, *args, **kwargs):
        raise location.requests.RequestException("offline")


class FakeTimezoneFinder:
    timezone = "Europe/Berlin"
    def timezone_at(self, *, lng, lat):
        return self.timezone


def test_resolves_and_caches_canonical_location(monkeypatch, tmp_path):
    monkeypatch.setattr(location, "TimezoneFinder", FakeTimezoneFinder)
    session = FakeSession([{
        "display_name": "Wesel, Kreis Wesel, Nordrhein-Westfalen, Deutschland",
        "lat": "51.657", "lon": "6.62",
        "address": {"city": "Wesel", "state": "Nordrhein-Westfalen", "country": "Deutschland"},
    }])
    resolver = location.LocationResolver(tmp_path / "locations.json", session=session)
    first = resolver.resolve("Germany", "Wesel")
    second = resolver.resolve(" germany ", " wesel ")
    assert first[0].timezone == "Europe/Berlin"
    assert first[0].city == "Wesel"
    assert first[0].latitude == 51.657
    assert len(session.calls) == 1
    assert second == first


def test_empty_provider_result_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(location, "TimezoneFinder", FakeTimezoneFinder)
    resolver = location.LocationResolver(tmp_path / "locations.json", session=FakeSession([]))
    try:
        resolver.resolve("Germany", "Unknown Place")
    except location.LocationResolutionError as exc:
        assert "No unambiguous" in str(exc)
    else:
        raise AssertionError("unresolved location must fail closed")


def test_ukraine_city_resolves_to_iana_zone(monkeypatch, tmp_path):
    class KyivFinder(FakeTimezoneFinder):
        timezone = "Europe/Kyiv"
    monkeypatch.setattr(location, "TimezoneFinder", KyivFinder)
    session = FakeSession([{"display_name": "Kyiv, Ukraine", "lat": "50.4501", "lon": "30.5234",
                            "address": {"city": "Kyiv", "country": "Ukraine"}}])
    candidate = location.LocationResolver(tmp_path / "locations.json", session=session).resolve("Ukraine", "Kyiv")[0]
    assert candidate.timezone == "Europe/Kyiv"


def test_provider_network_and_malformed_responses_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(location, "TimezoneFinder", FakeTimezoneFinder)
    resolver = location.LocationResolver(tmp_path / "network.json", session=FailingSession())
    try:
        resolver.resolve("Germany", "Wesel")
    except location.LocationResolutionError as exc:
        assert "provider unavailable" in str(exc)
    else:
        raise AssertionError("network failure must fail closed")
    malformed = location.LocationResolver(tmp_path / "malformed.json", session=FakeSession({"unexpected": True}))
    try:
        malformed.resolve("Germany", "Wesel")
    except location.LocationResolutionError as exc:
        assert "No unambiguous" in str(exc)
    else:
        raise AssertionError("malformed provider response must fail closed")


def test_iana_timezone_identity_handles_dst_without_fixed_offset():
    zone = ZoneInfo("Europe/Berlin")
    winter = datetime(2026, 1, 15, 12, tzinfo=zone)
    summer = datetime(2026, 7, 15, 12, tzinfo=zone)
    assert winter.tzinfo.key == summer.tzinfo.key == "Europe/Berlin"
    assert winter.utcoffset().total_seconds() == 3600
    assert summer.utcoffset().total_seconds() == 7200
