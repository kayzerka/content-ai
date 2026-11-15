import pytest
from pydantic import ValidationError
from services.horary.house_semantics_v2 import SemanticIntent, DeepSeekSemanticProvider, SemanticProviderError

VALID = {"domain":"WEATHER", "matter":"weather forecast", "subject":"Wesel", "event":"forecast", "qualifiers":["tomorrow"], "ambiguity":[], "normalized_question":"Якою буде погода завтра у Везелі?"}

def test_weather_semantics_has_no_house_fields():
    semantic = SemanticIntent.model_validate(VALID)
    assert semantic.domain == "WEATHER"
    assert "radical_house" not in semantic.model_dump()

def test_model_cannot_inject_house():
    with pytest.raises(ValidationError):
        SemanticIntent.model_validate({**VALID, "radical_house":3})

def test_malformed_provider_fails_closed(monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"choices":[{"message":{"content":"not-json"}}]}
    monkeypatch.setattr("services.horary.house_semantics_v2.requests.post", lambda *a, **kw: Response())
    with pytest.raises(SemanticProviderError):
        DeepSeekSemanticProvider("test", "test", "https://example.invalid").classify("weather tomorrow")

def test_provider_cannot_supply_house(monkeypatch):
    import json
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"choices":[{"message":{"content":json.dumps({**VALID,"radical_house":3})}}]}
    monkeypatch.setattr("services.horary.house_semantics_v2.requests.post", lambda *a, **kw: Response())
    with pytest.raises(SemanticProviderError):
        DeepSeekSemanticProvider("test", "test", "https://example.invalid").classify("weather tomorrow")


def test_certified_lilly_message_and_travel_are_distinct():
    from types import SimpleNamespace
    from services.horary.house_semantics_v2 import certified_semantic_house
    for domain, house in [("MESSAGE", 3), ("SHORT_TRAVEL", 3), ("LONG_TRAVEL", 9)]:
        intent = SemanticIntent.model_validate({**VALID, "domain": domain})
        request = SimpleNamespace(subject_mode="SELF", subject_perspective=None,
                                  question="Чи отримаю лист?" if domain == "MESSAGE" else "Чи відбудеться поїздка?")
        rec = certified_semantic_house(intent, request)
        assert rec.house_source == "RADICAL"
        assert rec.radical_house == house
        assert rec.recommendation_hash


def test_other_person_cannot_get_querent_house_from_semantic_category():
    from types import SimpleNamespace
    from services.horary.house_semantics_v2 import certified_semantic_house
    intent = SemanticIntent.model_validate({**VALID, "domain": "LONG_TRAVEL"})
    request = SimpleNamespace(subject_mode="OTHER_PERSON", subject_perspective=None, question="Його поїздка")
    rec = certified_semantic_house(intent, request)
    assert rec.house_source == "AMBIGUOUS"
    assert rec.radical_house is None


def test_unknown_extra_field_rejected():
    with pytest.raises(ValidationError):
        SemanticIntent.model_validate({**VALID, "unapproved": "house 3"})


def test_missing_semantic_fields_rejected():
    with pytest.raises(ValidationError):
        SemanticIntent.model_validate({"domain": "WEATHER"})


def test_certified_catalog_has_expected_provenance():
    from services.horary.house_doctrine import target_catalog
    codes = {x.code: x for x in target_catalog()}
    assert codes["SHORT_TRAVEL_OR_MESSAGE"].radical_house == 3
    assert codes["LONG_TRAVEL_OR_FOREIGN_LEARNING"].radical_house == 9
    assert codes["SHORT_TRAVEL_OR_MESSAGE"].source == "LILLY_H3"


def test_provider_normalizes_qualifiers_dictionary(monkeypatch):
    import json

    payload = {
        **VALID,
        "qualifiers": {
            "location": "Wesel",
            "time": "tomorrow",
        },
    }

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {"message": {"content": json.dumps(payload)}}
                ]
            }

    monkeypatch.setattr(
        "services.horary.house_semantics_v2.requests.post",
        lambda *args, **kwargs: Response(),
    )

    result = DeepSeekSemanticProvider(
        "test", "test", "https://example.invalid"
    ).classify("Weather tomorrow in Wesel?")

    assert result.domain == "WEATHER"
    assert result.qualifiers == [
        "location: Wesel",
        "time: tomorrow",
    ]


def test_provider_normalizes_none_ambiguity(monkeypatch):
    import json

    payload = {**VALID, "ambiguity": "none"}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {"message": {"content": json.dumps(payload)}}
                ]
            }

    monkeypatch.setattr(
        "services.horary.house_semantics_v2.requests.post",
        lambda *args, **kwargs: Response(),
    )

    result = DeepSeekSemanticProvider(
        "test", "test", "https://example.invalid"
    ).classify("Weather tomorrow?")

    assert result.ambiguity == []


def test_provider_rejects_nested_qualifiers(monkeypatch):
    import json

    payload = {
        **VALID,
        "qualifiers": {
            "location": {"unexpected": "nested"},
        },
    }

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {"message": {"content": json.dumps(payload)}}
                ]
            }

    monkeypatch.setattr(
        "services.horary.house_semantics_v2.requests.post",
        lambda *args, **kwargs: Response(),
    )

    with pytest.raises(SemanticProviderError):
        DeepSeekSemanticProvider(
            "test", "test", "https://example.invalid"
        ).classify("Weather tomorrow?")
