"""C46.2 presentation/authority invariants; Engine doctrine is unchanged."""
import copy
from datetime import datetime, timezone

import pytest

from services.horary.adapter import analyze
from services.horary.models import HoraryAnalysisRequest
from services.horary.serialization import canonical_json
from services.horary.explanation import (
    ExplanationError, build_grounding_payload, deterministic_safe_summary,
    explanation_provider_prompt, validate_provider_response, create_record,
)
from services.horary.house_assistant import (
    HouseAssistantError, HouseAssistantRequest, deterministic_recommendation,
    validate_provider_recommendation, recommendation_from_subject_entity_v21,
)
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.repository import HoraryRepository


@pytest.fixture(scope="module")
def real_request():
    # Same persisted PROFIT_OR_GAIN event, not a substitute chart.
    return HoraryAnalysisRequest.model_validate({
        "question": "Чі принесе мені прибуток криптобот, який я зараз розробляю?",
        "event": {"datetime": "2026-09-25T08:35:01.345496+02:00", "timezone": "Europe/Berlin",
                  "latitude": 51.6576909, "longitude": 6.617087, "location_name": "Wesel"},
        "house": {"mode": "RADICAL", "radical_house": 2}, "proposition_type": "PROFIT_OR_GAIN",
    })


@pytest.fixture(scope="module")
def current(real_request):
    result = analyze(real_request)
    assert result.status == "COMPLETED_ANALYSIS"
    return result


@pytest.fixture(scope="module")
def payload(current):
    return build_grounding_payload(current)


def response(text, *ids):
    return {"summary": text, "judgment_explanation": "Пояснення зберігає розраховане судження.",
            "cited_fact_ids": list(ids)}


def test_no_primary_container_never_means_available(payload):
    assert payload.direct_perfection["status"] == "NO_PRIMARY_PERFECTION"
    assert "PERFECTION_AVAILABLE=NO" in explanation_provider_prompt(payload)
    assert "PERFECTION_AVAILABLE=YES" not in explanation_provider_prompt(payload)


@pytest.mark.parametrize("status,available", [("CERTIFIED", "YES"), ("NOT_EVALUABLE", "NO"), ("REFRAINED", "NO"), ("BLOCKED", "NO")])
def test_availability_uses_canonical_status(payload, status, available):
    p = payload.model_copy(update={"perfection_of_matter": {"status": status}})
    assert f"PERFECTION_AVAILABLE={available}" in explanation_provider_prompt(p)


def test_actual_pom_projection_is_lossless(current, payload):
    assert payload.perfection_of_matter == current.analysis.perfection["perfection_of_matter"]
    assert payload.perfection_of_matter["status"] == "NOT_EVALUABLE"
    assert payload.perfection_of_matter["provenance"]


@pytest.mark.parametrize("status", ["SOURCE_OUTSIDE_ORB", "TARGET_OUTSIDE_ORB"])
def test_translation_failure_is_citable_without_provenance_loss(current, payload, status):
    route = next(r for r in payload.perfection_of_matter["translations"] if r["provenance"]["upstream_status"] == status)
    facts = {f.fact_id: f for f in payload.decisive_evidence}
    prefix = f"MECHANISM:{route['mechanism_id']}"
    assert facts[prefix + ":FAILED_GATES"].value == [status]
    assert facts[prefix + ":UNRESOLVED_GATES"].value == []
    assert facts[prefix + ":PROVENANCE:UPSTREAM_STATUS"].value == status
    for key in ("UPSTREAM_EVIDENCE", "SOURCE_ORB", "TARGET_ORB"):
        assert facts[prefix + ":PROVENANCE:" + key].value == route["provenance"][key.lower()]
    assert facts[prefix + ":PROVENANCE:UPSTREAM_STATUS"].source.endswith(".provenance.upstream_status")


def test_material_facts_have_specific_ids(payload):
    ids = payload.fact_ids
    assert {"ROLE:QUERENT:PLANET", "ROLE:QUESITED:PLANET", "ROLE:MOON:PLANET",
            "ROLE:QUERENT:RADICAL_HOUSE", "HOUSE:RADICAL_HOUSE", "HOUSE:SOURCE",
            "DIRECT:STATUS", "DIRECT:EVIDENCE", "DIRECT:APPLICATION_OWNERSHIP",
            "JUDGMENT:STATUS", "JUDGMENT:REASON_CODES"} <= ids
    assert any(k.startswith("EVIDENCE:COLLECTIONS:") and k.endswith(":COLLECTOR") for k in ids)
    assert any(k.startswith("MECHANISM:COLLECTION:") and k.endswith(":FAILED_GATES") for k in ids)


@pytest.mark.parametrize("text,ids", [
    ("Сигніфікатор кверента — Юпітер.", ["JUDGMENT:STATUS"]),
    ("Кверент представлений Юпітером.", ["ROLE:QUERENT:PLANET"]),
    ("Venus is not the querent significator.", ["ROLE:QUERENT:PLANET"]),
    ("Сигніфікатор квезита — Венера.", ["ROLE:QUESITED:PLANET"]),
    ("Місячна роль — Венера.", ["ROLE:MOON:PLANET"]),
    ("Сигніфікатор кверента — Венера.", ["JUDGMENT:STATUS"]),
    ("Остаточний статус: YES.", ["JUDGMENT:STATUS"]),
    ("Остаточний висновок позитивний.", ["JUDGMENT:STATUS"]),
    ("Перфекція сертифікована.", ["POM:STATUS"]),
    ("Передача світла сертифікована.", ["JUDGMENT:STATUS"]),
    ("Обрано радикальний дім H9.", ["HOUSE:RADICAL_HOUSE", "HOUSE:SOURCE"]),
    ("Обрано радикальний дім H2.", ["JUDGMENT:STATUS"]),
    ("Ліллі надав сертифікований строк.", ["JUDGMENT:STATUS"]),
    ("Фроулі надав сертифікований строк.", ["JUDGMENT:STATUS"]),
])
def test_adversarial_identity_and_verdict_claims_rejected(payload, text, ids):
    with pytest.raises(ExplanationError) as exc:
        validate_provider_response(response(text, *ids), payload)
    assert exc.value.code == "AI_EXPLANATION_GROUNDING_REJECTED"


@pytest.mark.parametrize("text,ids", [
    ("Сигніфікатор кверента — Венера.", ["ROLE:QUERENT:PLANET"]),
    ("Кверент представлений Венерою.", ["ROLE:QUERENT:PLANET"]),
    ("Марс є сигніфікатором квезита.", ["ROLE:QUESITED:PLANET"]),
    ("Місячна роль — Місяць.", ["ROLE:MOON:PLANET"]),
    ("Остаточний статус: INDETERMINATE.", ["JUDGMENT:STATUS"]),
    ("Сертифікованої перфекції немає.", ["POM:STATUS"]),
    ("Обрано радикальний дім H2.", ["HOUSE:RADICAL_HOUSE", "HOUSE:SOURCE"]),
])
def test_grounded_natural_paraphrases_accepted(payload, text, ids):
    assert validate_provider_response(response(text, *ids), payload).summary == text


def test_not_evaluable_fallback_is_a_formed_judgment(current):
    result = deterministic_safe_summary(current)
    text = result["explanation"]["judgment_explanation"]
    assert "Статус Horar Engine: INDETERMINATE." in text
    assert "Використано структуру дому: радикальний H2." in text
    assert "NOT_EVALUABLE" not in text
    assert "не може сертифікувати" not in text
    assert "Сертифіковану перфекцію" in result["explanation"]["mechanism_explanation"]
    assert "не встановлено" in result["explanation"]["mechanism_explanation"]
    assert result["engine_status"] == "INDETERMINATE"
    assert result["analysis_authority"]["type"] == "CURRENT_RECALCULATION"


@pytest.mark.parametrize("house,accepted", [(2, True), (9, False)])
def test_provider_house_requires_canonical_financial_gain_policy(real_request, house, accepted):
    req = HouseAssistantRequest(question=real_request.question)
    raw = deterministic_recommendation(req.question).model_dump()
    raw.update(radical_house=house, resulting_radical_house=house)
    if accepted:
        assert validate_provider_recommendation(raw, request=req).radical_house == 2
    else:
        with pytest.raises(HouseAssistantError, match="deterministic"):
            validate_provider_recommendation(raw, request=req)


def test_provider_derived_subject_must_match_canonical_policy():
    req = HouseAssistantRequest(question="Чи отримає мій чоловік гроші?")
    raw = deterministic_recommendation(req.question).model_dump()
    assert validate_provider_recommendation(raw, request=req).resulting_radical_house == 8
    raw.update(base_house=5, turned_house=2, resulting_radical_house=6)
    with pytest.raises(HouseAssistantError):
        validate_provider_recommendation(raw, request=req)


def test_provider_each_multirole_binding_is_validated():
    entity = classify_subject_entity_v21("Чи буде війна між Німеччиною та Росією?", armed_contact_home_side="Germany")
    expected = recommendation_from_subject_entity_v21(entity)
    assert len(expected.role_bindings) >= 2
    raw = expected.model_dump()
    assert validate_provider_recommendation(raw, expected=expected).role_bindings == expected.role_bindings
    for index in range(len(raw["role_bindings"])):
        changed = copy.deepcopy(raw)
        changed["role_bindings"][index]["radical_house"] = 9
        with pytest.raises(HouseAssistantError):
            validate_provider_recommendation(changed, expected=expected)
    changed = copy.deepcopy(raw)
    changed["role_bindings"].append(changed["role_bindings"][0])
    with pytest.raises(HouseAssistantError):
        validate_provider_recommendation(changed, expected=expected)


def test_snapshot_authority_does_not_change_payload_hash(current, real_request):
    row = {
        "analysis_json": canonical_json(current.analysis.model_dump(mode="python")),
        "analysis_sha256": current.analysis_sha256,
        "schema_version": current.analysis.schema_version, "analysis_kind": current.analysis.analysis_kind,
        "engine_source_sha256": current.analysis.engine.source_sha256,
        "created_at": datetime(2026, 9, 25, tzinfo=timezone.utc).isoformat(),
        "request_json": canonical_json(real_request.model_dump(mode="json")),
    }
    saved = HoraryRepository._decode(row)
    assert saved.analysis == current.analysis
    assert saved.analysis_sha256 == current.analysis_sha256
    assert saved.analysis_authority["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert current.analysis_authority["type"] == "CURRENT_RECALCULATION"
    assert saved.analysis_authority["analysis_timestamp"] == row["created_at"]
    p = build_grounding_payload(saved)
    assert p.analysis_authority == saved.analysis_authority
    record = create_record(p, validate_provider_response(response("Даних недостатньо."), p), "test")
    assert record.analysis_authority["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert deterministic_safe_summary(saved)["analysis_authority"] == saved.analysis_authority
