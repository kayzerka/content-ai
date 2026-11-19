"""C153I-R1: original bytes remain authoritative across model additions."""

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import sqlite3

import pytest

from services.horary.models import CompletedAnalysis
from services.horary.repository import HoraryRepository, StoredAnalysisIntegrityFailure
from services.horary.serialization import canonical_json, analysis_sha256
from services.horary.subject_entity_v21 import SubjectEntityV21
from test_horary_api import api, _configured_operator_access


@pytest.fixture
def historical_row(horary_completed, horary_request):
    data = horary_completed.analysis.model_dump(mode="json")
    entity = SubjectEntityV21(
        questioner={"role": "UNRESOLVED"},
        primary_subject={"kind": "QUESTIONER"},
        matter="UNRESOLVED", proposition_type="EVENT_OCCURRENCE",
        timing_intent="NONE",
    ).model_dump(mode="json")
    del entity["repayment_capacity_context"]
    del entity["repayment_capacity_predicate"]
    data["subject_entity_v2_1"] = entity
    request = horary_request.model_dump(mode="json")
    for field in ("existing_conflict_state", "negotiation_context", "semantic_route", "semantic_subroute"):
        del request[field]
    raw = canonical_json(data)
    return {
        "analysis_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "schema_version": data["schema_version"], "analysis_kind": data["analysis_kind"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request_json": canonical_json(request), "analysis_json": raw,
        "engine_source_sha256": data["engine"]["source_sha256"],
    }


def test_historical_hash_and_response_shape_preserved(historical_row):
    before = deepcopy(historical_row)
    result = HoraryRepository._decode(historical_row)
    assert historical_row == before
    assert analysis_sha256(result.analysis) == historical_row["analysis_sha256"]
    assert canonical_json(result.analysis.model_dump(mode="python")) == historical_row["analysis_json"]
    assert canonical_json(json.loads(result.model_dump_json())["analysis"]) == historical_row["analysis_json"]
    assert result.analysis_authority["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert CompletedAnalysis.model_validate(result).analysis_sha256 == result.analysis_sha256
    with pytest.raises(TypeError):
        result.analysis.chart["tampered"] = True


@pytest.mark.parametrize("corruption", [
    "digest", "payload", "noncanonical", "duplicate_key", "metadata", "timestamp",
    "schema", "unknown_field", "unapproved_omission", "coerced_value",
    "request_noncanonical", "request_unapproved_omission", "request_unknown_field",
])
def test_historical_compatibility_does_not_admit_corruption(historical_row, corruption):
    row = deepcopy(historical_row)
    if corruption == "digest":
        row["analysis_sha256"] = "0" * 64
    elif corruption == "payload":
        row["analysis_json"] = row["analysis_json"].replace('"question":', '"question":"tampered","unused":', 1)
    elif corruption == "metadata":
        row["engine_source_sha256"] = "0" * 64
    elif corruption == "timestamp":
        row["created_at"] = "2026-10-08T12:00:00"
    elif corruption.startswith("request_"):
        data = json.loads(row["request_json"])
        if corruption == "request_noncanonical":
            row["request_json"] = json.dumps(data, indent=2)
        else:
            if corruption == "request_unapproved_omission":
                del data["event_semantics"]
            else:
                data["unknown_field"] = None
            row["request_json"] = canonical_json(data)
    else:
        data = json.loads(row["analysis_json"])
        if corruption == "noncanonical":
            row["analysis_json"] = json.dumps(data, indent=2)
        elif corruption == "duplicate_key":
            row["analysis_json"] = '{"schema_version":"1.0",' + row["analysis_json"][1:]
        else:
            if corruption == "schema":
                data["schema_version"] = "2.0"
            elif corruption == "unknown_field":
                data["unknown_field"] = None
            elif corruption == "unapproved_omission":
                del data["event_semantics"]
            elif corruption == "coerced_value":
                data["subject_entity_v2_1"]["reason_codes"] = []
                data["subject_entity_v2_1"]["confidence"] = 123
            row["analysis_json"] = canonical_json(data)
        # Even a self-consistent digest must not bypass shape/schema checks.
        row["analysis_sha256"] = hashlib.sha256(row["analysis_json"].encode()).hexdigest()
    with pytest.raises(StoredAnalysisIntegrityFailure):
        HoraryRepository._decode(row)


def test_changed_loaded_default_is_not_hidden_from_hash(historical_row):
    result = HoraryRepository._decode(historical_row)
    entity = result.analysis.subject_entity_v2_1.model_copy(
        update={"repayment_capacity_predicate": "CAN_I_REPAY"},
    )
    changed = result.analysis.model_copy(update={"subject_entity_v2_1": entity})
    assert analysis_sha256(changed) != result.analysis_sha256
    with pytest.raises(ValueError, match="Analysis hash mismatch"):
        CompletedAnalysis(analysis=changed, analysis_sha256=result.analysis_sha256)


def test_historical_get_http_preserves_original_bytes(api, historical_row):
    client, app = api
    repository = app.state.horary_repository
    # Historical fixture insertion is confined to the existing temporary API DB.
    with sqlite3.connect(repository.path) as connection:
        connection.execute(
            "INSERT INTO horary_analyses VALUES (?, ?, ?, ?, ?, ?, ?)",
            tuple(historical_row.values()),
        )
    response = client.get("/api/horary/analyses/" + historical_row["analysis_sha256"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["analysis_sha256"] == historical_row["analysis_sha256"]
    assert canonical_json(body["analysis"]) == historical_row["analysis_json"]
    with sqlite3.connect(repository.path) as connection:
        assert connection.execute("SELECT analysis_json FROM horary_analyses").fetchone()[0] == historical_row["analysis_json"]
