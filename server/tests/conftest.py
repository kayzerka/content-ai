"""Shared deterministic fixtures; never import the full application."""

import pytest

from services.horary.adapter import analyze
from services.horary.models import HoraryAnalysisRequest


@pytest.fixture(scope="session")
def horary_request():
    return HoraryAnalysisRequest.model_validate({
        "question": "Will the matter proceed?",
        "event": {
            "datetime": "2026-09-22T12:00:00+02:00", "timezone": "Europe/Berlin",
            "latitude": 51.6586, "longitude": 6.6178,
        },
        "house": {"mode": "RADICAL", "radical_house": 7},
    })


@pytest.fixture(scope="session")
def horary_completed(horary_request):
    result = analyze(horary_request)
    assert result.status == "COMPLETED_ANALYSIS", result
    return result
