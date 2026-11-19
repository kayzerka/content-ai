"""C154-F61 timestamp provenance regressions."""

from datetime import datetime, timezone

from services.horary.models import HoraryAnalysisRequest
from routes import horary_api


def _request(source: str, understood=None):
    return HoraryAnalysisRequest.model_validate({
        "question": "Коли помре Путін?",
        "event": {
            "datetime": "2026-09-22T12:00:00+02:00",
            "timezone": "Europe/Berlin",
            "latitude": 51.6586,
            "longitude": 6.6178,
        },
        "house": {"mode": "RADICAL", "radical_house": 1},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "SELF",
        "chart_time_source": source,
        "question_understood_at": understood,
    })


def test_server_now_is_captured_once_and_replaces_client_placeholder(monkeypatch):
    captured = datetime(2026, 10, 13, 18, 0, 0, 123456, tzinfo=timezone.utc)
    monkeypatch.setattr(horary_api, "_server_now", lambda: captured)
    request = _request("SERVER_NOW")
    resolved = horary_api._capture_chart_moment(request)
    assert resolved.event.datetime == captured
    assert resolved.question_understood_at == captured
    assert resolved.event.datetime == resolved.question_understood_at


def test_manual_historical_fixture_is_unchanged():
    original = "2026-09-22T12:00:00+02:00"
    request = _request("MANUAL", original)
    resolved = horary_api._capture_chart_moment(request)
    assert resolved.event.datetime.isoformat() == original
    assert resolved.question_understood_at.isoformat() == original
