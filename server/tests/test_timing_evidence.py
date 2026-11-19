import hashlib

from pydantic import ValidationError

from services.horary.adapter import analyze
from services.horary.models import HoraryAnalysisRequest
from services.horary.serialization import canonical_json
from services.horary.timing_evidence import build_timing_evidence


def _request(house=10):
    return HoraryAnalysisRequest.model_validate({
        "question": "Коли я закінчу розробку мого криптобота?",
        "proposition_type": "SUCCESS_OF_ACTION",
        "event": {
            "datetime": "2026-09-25T08:35:01.345496+02:00",
            "timezone": "Europe/Berlin",
            "latitude": 51.6576909,
            "longitude": 6.617087,
        },
        "house": {"mode": "RADICAL", "radical_house": house},
    })


def test_timing_evidence_is_immutable_and_hash_bound():
    result = analyze(_request())
    assert result.status == "COMPLETED_ANALYSIS"
    evidence = build_timing_evidence(result)
    assert evidence.analysis_sha256 == result.analysis_sha256
    assert evidence.evidence_sha256 != "0" * 64
    body = evidence.model_dump(mode="python")
    digest = body.pop("evidence_sha256")
    assert digest == hashlib.sha256(canonical_json({**body, "evidence_sha256": None}).encode()).hexdigest()
    try:
        evidence.final_judgment_status = "NO"
        assert False
    except (AttributeError, TypeError, ValidationError):
        pass


def test_multiple_translation_routes_are_preserved_without_selection():
    result = analyze(_request())
    evidence = build_timing_evidence(result)
    certified = [r for r in evidence.routes if r.certification_status == "TRANSLATION_VERIFIED"]
    assert certified == []
    assert all(r.certification_status != "TRANSLATION_VERIFIED" for r in evidence.routes)


def test_no_prediction_fields_are_produced_for_unresolved_timing():
    result = analyze(_request())
    evidence = build_timing_evidence(result)
    assert evidence.timing_requested is True
    assert evidence.timing_intent == "WHEN"
    assert not hasattr(evidence, "symbolic_unit")
    assert not hasattr(evidence, "predicted_datetime")
    assert not hasattr(evidence, "predicted_event_window")


def test_no_direct_route_is_manufactured():
    result = analyze(_request(1))
    evidence = build_timing_evidence(result)
    assert not any(route.mechanism == "DIRECT" for route in evidence.routes)
    assert "DIRECT:NO_CERTIFIED_ROUTE" in evidence.unresolved_evidence
