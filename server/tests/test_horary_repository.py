from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
import hashlib
import json
import sqlite3

import pytest

from services.horary.config import HorarySettings
from services.horary.models import HoraryAnalysisPayloadV1
from services.horary.repository import (
    HoraryRepository, AnalysisIntegrityFailure, PersistenceFailure,
    StoredAnalysisIntegrityFailure,
)
from services.horary.serialization import canonical_json


@pytest.fixture
def repository(tmp_path):
    repo = HoraryRepository(tmp_path / "horary.sqlite")
    assert not repo.path.exists()
    repo.initialize()
    return repo


def row(repository):
    with closing(sqlite3.connect(repository.path)) as con:
        con.row_factory = sqlite3.Row
        return dict(con.execute("SELECT * FROM horary_analyses").fetchone())


def corrupt(repository, field, value):
    # Deliberate out-of-band corruption of a disposable test DB. Normal SQL
    # UPDATE/DELETE is blocked by triggers; the repository never uses either.
    with closing(sqlite3.connect(repository.path)) as con, con:
        con.execute("DROP TRIGGER horary_analyses_no_update")
        con.execute(f"UPDATE horary_analyses SET {field} = ?", (value,))


def test_persist_canonical_bytes_and_retrieve(repository, horary_request, horary_completed):
    repository.save(horary_request, horary_completed)
    stored = row(repository)
    assert stored["analysis_json"] == canonical_json(horary_completed.analysis.model_dump())
    assert hashlib.sha256(stored["analysis_json"].encode()).hexdigest() == stored["analysis_sha256"]
    assert "created_at" not in json.loads(stored["analysis_json"])
    assert datetime.fromisoformat(stored["created_at"]).utcoffset().total_seconds() == 0
    restored = repository.get(stored["analysis_sha256"])
    assert restored.analysis == horary_completed.analysis
    assert restored.analysis_sha256 == horary_completed.analysis_sha256
    assert restored.analysis_authority["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert restored.analysis_authority["analysis_sha256"] == horary_completed.analysis_sha256
    assert restored.analysis_authority["engine"] == horary_completed.analysis.engine.model_dump(mode="json")
    assert restored.analysis.reception == horary_completed.analysis.reception


def test_duplicate_is_idempotent_including_first_timestamp(repository, horary_request, horary_completed):
    repository.save(horary_request, horary_completed)
    before = row(repository)
    repository.save(horary_request, horary_completed)
    assert row(repository) == before


def test_concurrent_identical_inserts_are_idempotent(repository, horary_request, horary_completed):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(repository.save, horary_request, horary_completed) for _ in range(2)]
        for future in futures:
            future.result()
    with closing(sqlite3.connect(repository.path)) as con:
        assert con.execute("SELECT COUNT(*) FROM horary_analyses").fetchone()[0] == 1


def test_mismatched_incoming_hash_rejected(repository, horary_request, horary_completed):
    data = horary_completed.analysis.model_dump()
    data["question"] = "Changed payload"
    altered = HoraryAnalysisPayloadV1.model_validate(data)
    forged = horary_completed.model_copy(update={"analysis": altered})
    with pytest.raises(AnalysisIntegrityFailure):
        repository.save(horary_request, forged)
    assert repository.get(horary_completed.analysis_sha256) is None


def test_conflicting_existing_hash_never_overwritten(repository, horary_request, horary_completed):
    repository.save(horary_request, horary_completed)
    corrupt(repository, "analysis_json", "{}")
    with pytest.raises(AnalysisIntegrityFailure):
        repository.save(horary_request, horary_completed)
    assert row(repository)["analysis_json"] == "{}"


@pytest.mark.parametrize("corruption", ["json", "schema", "hash", "noncanonical", "metadata", "request"])
def test_corruption_detected(repository, horary_request, horary_completed, corruption):
    repository.save(horary_request, horary_completed)
    data = horary_completed.analysis.model_dump(mode="json")
    if corruption == "json":
        field, value = "analysis_json", "not JSON"
    elif corruption == "schema":
        data["final_judgment"] = "YES"
        field, value = "analysis_json", canonical_json(data)
    elif corruption == "hash":
        data["question"] = "different but schema-valid"
        field, value = "analysis_json", canonical_json(data)
    elif corruption == "noncanonical":
        field, value = "analysis_json", json.dumps(data, indent=2)
    elif corruption == "metadata":
        field, value = "engine_source_sha256", "0" * 64
    else:
        field, value = "request_json", "{}"
    corrupt(repository, field, value)
    with pytest.raises(StoredAnalysisIntegrityFailure):
        repository.get(horary_completed.analysis_sha256)


def test_created_at_does_not_enter_hash(repository, horary_request, horary_completed):
    repository.save(horary_request, horary_completed)
    corrupt(repository, "created_at", "2030-01-01T00:00:00+00:00")
    restored = repository.get(horary_completed.analysis_sha256)
    assert restored.analysis == horary_completed.analysis
    assert restored.analysis_sha256 == horary_completed.analysis_sha256
    assert restored.analysis_authority["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert restored.analysis_authority["analysis_sha256"] == horary_completed.analysis_sha256
    assert restored.analysis_authority["engine"] == horary_completed.analysis.engine.model_dump(mode="json")


def test_database_blocks_updates_and_deletes(repository, horary_request, horary_completed):
    repository.save(horary_request, horary_completed)
    with closing(sqlite3.connect(repository.path)) as con:
        for sql in ("UPDATE horary_analyses SET analysis_json='{}'", "DELETE FROM horary_analyses"):
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                con.execute(sql)


def test_initialization_is_explicit_and_absolute(tmp_path):
    repo = HoraryRepository(tmp_path / "new" / "horary.sqlite")
    assert not repo.path.parent.exists()
    with pytest.raises(PersistenceFailure):
        repo.get("0" * 64)
    assert not repo.path.exists()
    with pytest.raises(ValueError, match="absolute"):
        HoraryRepository("relative.sqlite")
    with pytest.raises(ValueError, match="absolute"):
        HorarySettings("relative.sqlite")
    repo.initialize()
    repo.initialize()
    assert repo.get("0" * 64) is None


@pytest.mark.parametrize("field,value", [
    ("max_workers", 0), ("max_workers", 33), ("max_workers", True), ("max_workers", 1.5),
    ("calculation_timeout_seconds", 0), ("calculation_timeout_seconds", -1),
    ("calculation_timeout_seconds", float("nan")), ("calculation_timeout_seconds", float("inf")),
    ("calculation_timeout_seconds", True), ("calculation_timeout_seconds", 3601),
])
def test_configuration_validation(tmp_path, field, value):
    with pytest.raises(ValueError):
        HorarySettings(tmp_path / "db", **{field: value})


def test_environment_configuration(tmp_path, monkeypatch):
    monkeypatch.delenv("HORARY_DB_PATH", raising=False)
    with pytest.raises(ValueError, match="required"):
        HorarySettings.from_env()
    monkeypatch.setenv("HORARY_DB_PATH", str(tmp_path / "db"))
    monkeypatch.setenv("HORARY_MAX_WORKERS", "2")
    monkeypatch.setenv("HORARY_CALCULATION_TIMEOUT_SECONDS", "12.5")
    settings = HorarySettings.from_env()
    assert settings.max_workers == 2
    assert settings.calculation_timeout_seconds == 12.5
    monkeypatch.setenv("HORARY_MAX_WORKERS", "invalid")
    with pytest.raises(ValueError):
        HorarySettings.from_env()
