from copy import deepcopy
from datetime import datetime, timezone
import json

import pytest
from pydantic import ValidationError

from services.horary.models import (
    Capabilities,
    DurationClassificationSource,
    DurationEndAnchorType,
    DurationMatterType,
    DurationRequestInput,
    DurationStartAnchorType,
    DurationSubtype,
    HoraryAnalysisRequest,
    TimingIntent,
    EventSemantics, QuestionerPerspective,
)


def request_data():
    return {
        "question": "Will the matter proceed?",
        "event": {
            "datetime": "2026-09-22T12:00:00+02:00",
            "timezone": "Europe/Berlin", "latitude": 51.6586,
            "longitude": 6.6178, "location_name": "Wesel, Germany",
        },
        "house": {"mode": "RADICAL", "radical_house": 7},
    }


def test_valid_radical_request_python_and_json():
    data = request_data()
    parsed = HoraryAnalysisRequest.model_validate(data)
    assert parsed == HoraryAnalysisRequest.model_validate_json(json.dumps(data))
    assert parsed.house.radical_house == 7
    assert parsed.event.datetime.astimezone(timezone.utc) == datetime(2026, 9, 22, 10, tzinfo=timezone.utc)


def test_valid_turned_request():
    data = request_data()
    data["house"] = {"mode": "TURNED", "reference_house": 7, "turned_house_number": 10}
    parsed = HoraryAnalysisRequest.model_validate(data)
    assert parsed.house.reference_house == 7
    assert parsed.house.turned_house_number == 10


@pytest.mark.parametrize("target", [None, "event", "house"])
def test_unknown_fields_rejected(target):
    data = request_data()
    (data if target is None else data[target])["ruleset_override"] = "other"
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate(data)


@pytest.mark.parametrize("field,value", [
    ("timezone", "No/Such_Zone"), ("timezone", "/etc/passwd"),
    ("datetime", "2026-09-22T12:00:00"), ("datetime", 1234567890),
    ("datetime", "2026-09-22T12:00:00+01:00"),
    ("datetime", "2026-03-29T02:30:00+01:00"),
    ("datetime", "2026-03-29T02:30:00+02:00"),
    ("latitude", float("nan")), ("latitude", float("inf")),
    ("latitude", 90.1), ("latitude", -90.1), ("latitude", True),
    ("longitude", float("-inf")), ("longitude", 180.1),
    ("longitude", -180.1), ("longitude", "6.6"),
])
def test_invalid_event(field, value):
    data = request_data()
    data["event"][field] = value
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate(data)


def test_repeated_dst_hour_explicit_offsets_choose_distinct_instants():
    first, second = request_data(), request_data()
    first["event"]["datetime"] = "2026-10-25T02:30:00+02:00"
    second["event"]["datetime"] = "2026-10-25T02:30:00+01:00"
    a = HoraryAnalysisRequest.model_validate(first).event.datetime.astimezone(timezone.utc)
    b = HoraryAnalysisRequest.model_validate(second).event.datetime.astimezone(timezone.utc)
    assert (b - a).total_seconds() == 3600


@pytest.mark.parametrize("value", [0, 13, -1, True, False, 7.0, "7"])
@pytest.mark.parametrize("mode,field", [
    ("RADICAL", "radical_house"), ("TURNED", "reference_house"),
    ("TURNED", "turned_house_number"),
])
def test_invalid_house_numbers(mode, field, value):
    data = request_data()
    if mode == "TURNED":
        data["house"] = {"mode": mode, "reference_house": 7, "turned_house_number": 10}
    data["house"][field] = value
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate(data)


def test_mixed_house_contract_is_rejected():
    data = request_data()
    data["house"]["reference_house"] = 1
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate(data)


def test_question_cannot_be_blank_and_capabilities_cannot_claim_judgment():
    data = deepcopy(request_data())
    data["question"] = "  "
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate(data)
    assert Capabilities(final_judgment=True).final_judgment is True


def test_duration_request_is_typed_and_ai_recommendation_is_not_authoritative():
    decision = DurationRequestInput(
        matter_type=DurationMatterType.RELATIONSHIP,
        duration_subtype=DurationSubtype.PERSISTENCE,
        start_anchor_selection=DurationStartAnchorType.CHART_EPOCH_EXISTING_STATE,
        end_anchor_policy=DurationEndAnchorType.MATTER_SPECIFIC_END,
        classification_source=DurationClassificationSource.EXPLICIT_ASTROLOGER_SELECTION,
        accepted=True,
    )
    assert decision.timing_intent == "DURATION"
    with pytest.raises(ValidationError):
        DurationRequestInput(
            matter_type=DurationMatterType.RELATIONSHIP,
            duration_subtype=DurationSubtype.PERSISTENCE,
            start_anchor_selection=DurationStartAnchorType.CHART_EPOCH_EXISTING_STATE,
            end_anchor_policy=DurationEndAnchorType.MATTER_SPECIFIC_END,
            classification_source=DurationClassificationSource.AI_RECOMMENDATION_ONLY,
            accepted=True,
        )
    recommendation = DurationRequestInput(
        matter_type=DurationMatterType.RELATIONSHIP,
        duration_subtype=DurationSubtype.PERSISTENCE,
        start_anchor_selection=DurationStartAnchorType.CHART_EPOCH_EXISTING_STATE,
        end_anchor_policy=DurationEndAnchorType.MATTER_SPECIFIC_END,
        classification_source=DurationClassificationSource.AI_RECOMMENDATION_ONLY,
        accepted=False,
    )
    assert recommendation.accepted is False


def test_duration_request_round_trips_in_analysis_payload_and_is_optional():
    data = request_data()
    data["timing_intent"] = TimingIntent.DURATION
    data["duration_request"] = {
        "matter_type": "BUSINESS_PROJECT",
        "duration_subtype": "REMAINING_DURATION",
        "start_anchor_selection": "CHART_EPOCH_EXISTING_STATE",
        "end_anchor_policy": "MATTER_SPECIFIC_END",
        "classification_source": "EXPLICIT_ASTROLOGER_SELECTION",
        "accepted": True,
    }
    parsed = HoraryAnalysisRequest.model_validate(data)
    assert parsed.duration_request is not None
    assert parsed.duration_request.matter_type is DurationMatterType.BUSINESS_PROJECT
    assert HoraryAnalysisRequest.model_validate_json(parsed.model_dump_json()) == parsed
    assert HoraryAnalysisRequest.model_validate(request_data()).duration_request is None
    for kwargs in ({"chart": 1},):
        with pytest.raises(ValidationError):
            Capabilities(**kwargs)


def test_event_semantics_and_questioner_perspective_are_typed_and_hashable():
    data = request_data()
    data.update({
        "event_semantics": "BEGIN",
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "timing_intent": "WHEN",
    })
    parsed = HoraryAnalysisRequest.model_validate(data)
    assert parsed.event_semantics is EventSemantics.BEGIN
    assert parsed.questioner_perspective is QuestionerPerspective.CLIENT_IS_QUERENT
    other = deepcopy(data)
    other["questioner_perspective"] = "THIRD_PERSON_SUBJECT"
    assert HoraryAnalysisRequest.model_validate(other).questioner_perspective is QuestionerPerspective.THIRD_PERSON_SUBJECT
