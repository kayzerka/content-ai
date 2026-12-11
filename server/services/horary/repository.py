"""Explicitly initialized, append-only SQLite storage for deterministic payloads."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import sqlite3

from pydantic import ValidationError

from .models import CompletedAnalysis, HoraryAnalysisPayloadV1, HoraryAnalysisRequest, parse_stored_request
from .explanation import ExplanationRecord
from .serialization import canonical_json
from .snapshot_compatibility import (
    PAYLOAD_DEFAULTS, REQUEST_DEFAULTS, canonical_stored_object, historical_omissions,
)


class PersistenceFailure(Exception):
    pass


class StoredAnalysisIntegrityFailure(PersistenceFailure):
    pass


class AnalysisIntegrityFailure(PersistenceFailure):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS horary_analyses (
    analysis_sha256 TEXT PRIMARY KEY NOT NULL,
    schema_version TEXT NOT NULL,
    analysis_kind TEXT NOT NULL,
    created_at TEXT NOT NULL,
    request_json TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    engine_source_sha256 TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS horary_analyses_no_update
BEFORE UPDATE ON horary_analyses BEGIN
    SELECT RAISE(ABORT, 'horary analyses are immutable');
END;
CREATE TRIGGER IF NOT EXISTS horary_analyses_no_delete
BEFORE DELETE ON horary_analyses BEGIN
    SELECT RAISE(ABORT, 'horary analyses are immutable');
END;
CREATE TABLE IF NOT EXISTS horary_explanations (
    explanation_id TEXT PRIMARY KEY NOT NULL,
    analysis_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    explanation_json TEXT NOT NULL,
    FOREIGN KEY (analysis_sha256) REFERENCES horary_analyses(analysis_sha256)
);
CREATE INDEX IF NOT EXISTS horary_explanations_analysis_idx
ON horary_explanations (analysis_sha256, created_at);
"""


def validate_hash(value: str):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("Expected 64 lowercase hexadecimal characters")


class HoraryRepository:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise ValueError("HORARY_DB_PATH must be absolute")

    def initialize(self):
        """Explicit lifecycle operation; importing/constructing never writes."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=5)
            try:
                connection.executescript(SCHEMA)
            finally:
                connection.close()
        except (OSError, sqlite3.Error) as exc:
            raise PersistenceFailure("Cannot initialize horary database") from exc

    def _connect(self):
        # mode=rw prevents an uninitialized/missing database being created by a
        # save/get operation. Connections belong to one operation/thread only.
        connection = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _decode(row) -> CompletedAnalysis:
        try:
            original = canonical_stored_object(row["analysis_json"])
            digest = hashlib.sha256(row["analysis_json"].encode("utf-8")).hexdigest()
            if digest != row["analysis_sha256"]:
                raise ValueError("Stored payload bytes/hash mismatch")
            payload = HoraryAnalysisPayloadV1.model_validate_json(row["analysis_json"])
            omissions = historical_omissions(
                original, payload.model_dump(mode="json"), PAYLOAD_DEFAULTS,
            )
            payload._historical_omissions = omissions
            canonical = canonical_json(payload.model_dump(mode="python"))
            if canonical != row["analysis_json"]:
                raise ValueError("Stored payload bytes/hash mismatch")
            if (row["schema_version"] != payload.schema_version
                    or row["analysis_kind"] != payload.analysis_kind
                    or row["engine_source_sha256"] != payload.engine.source_sha256):
                raise ValueError("Stored metadata mismatch")
            created_at = datetime.fromisoformat(row["created_at"])
            if created_at.tzinfo is None or created_at.utcoffset().total_seconds() != 0:
                raise ValueError("Stored created_at must be aware UTC")
            original_request = canonical_stored_object(row["request_json"])
            request = parse_stored_request(row["request_json"])
            historical_omissions(original_request, request.model_dump(mode="json"), REQUEST_DEFAULTS)
            return CompletedAnalysis(analysis=payload, analysis_sha256=digest, analysis_authority={
                "type": "SAVED_ANALYSIS_SNAPSHOT",
                "analysis_timestamp": created_at.isoformat(),
                "timestamp_basis": "PERSISTED_AT",
                "analysis_sha256": digest,
                "engine": payload.engine.model_dump(mode="json"),
            })
        except (ValueError, TypeError, KeyError, ValidationError) as exc:
            raise StoredAnalysisIntegrityFailure("Stored analysis failed integrity validation") from exc

    def save(self, request: HoraryAnalysisRequest, result: CompletedAnalysis):
        """Insert or verify an identical row, atomically; never UPDATE/REPLACE."""
        try:
            # Revalidate even if a caller used a validation-bypassing model API.
            payload = HoraryAnalysisPayloadV1.model_validate_json(result.analysis.model_dump_json())
            canonical = canonical_json(payload.model_dump(mode="python"))
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if digest != result.analysis_sha256:
                raise ValueError("Supplied analysis hash does not match payload")
            request = parse_stored_request(request.model_dump_json())
            request_json = canonical_json(request.model_dump(mode="json"))
        except (ValueError, TypeError, AttributeError) as exc:
            raise AnalysisIntegrityFailure("Refusing invalid analysis/hash") from exc

        connection = None
        try:
            connection = self._connect()
            with connection:
                connection.execute(
                    "INSERT INTO horary_analyses VALUES (?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(analysis_sha256) DO NOTHING",
                    (digest, payload.schema_version, payload.analysis_kind,
                     datetime.now(timezone.utc).isoformat(), request_json, canonical,
                     payload.engine.source_sha256),
                )
                row = connection.execute(
                    "SELECT * FROM horary_analyses WHERE analysis_sha256 = ?", (digest,),
                ).fetchone()
                if row["analysis_json"] != canonical:
                    raise AnalysisIntegrityFailure("Existing hash has different payload bytes")
                self._decode(row)
        except sqlite3.Error as exc:
            raise PersistenceFailure("Cannot persist horary analysis") from exc
        finally:
            if connection is not None:
                connection.close()

    def get(self, analysis_sha256: str) -> CompletedAnalysis | None:
        validate_hash(analysis_sha256)
        connection = None
        try:
            connection = self._connect()
            row = connection.execute(
                "SELECT * FROM horary_analyses WHERE analysis_sha256 = ?", (analysis_sha256,),
            ).fetchone()
            return None if row is None else self._decode(row)
        except sqlite3.Error as exc:
            raise PersistenceFailure("Cannot read horary analysis") from exc
        finally:
            if connection is not None:
                connection.close()

    def save_explanation(self, record: ExplanationRecord):
        """Persist an immutable, hash-bound validated explanation."""
        connection = None
        try:
            connection = self._connect()
            encoded = canonical_json(record.model_dump(mode="python"))
            with connection:
                parent = connection.execute(
                    "SELECT 1 FROM horary_analyses WHERE analysis_sha256 = ?",
                    (record.analysis_sha256,),
                ).fetchone()
                if parent is None:
                    raise PersistenceFailure("Explanation parent analysis was not found")
                connection.execute(
                    "INSERT INTO horary_explanations VALUES (?, ?, ?, ?)",
                    (record.explanation_id, record.analysis_sha256,
                     record.generated_at.isoformat(), encoded),
                )
        except sqlite3.IntegrityError as exc:
            raise PersistenceFailure("Explanation is already persisted or invalid") from exc
        except sqlite3.Error as exc:
            raise PersistenceFailure("Cannot persist horary explanation") from exc
        finally:
            if connection is not None:
                connection.close()

    def list_explanations(self, analysis_sha256: str) -> list[ExplanationRecord]:
        validate_hash(analysis_sha256)
        connection = None
        try:
            connection = self._connect()
            rows = connection.execute(
                "SELECT explanation_json FROM horary_explanations "
                "WHERE analysis_sha256 = ? ORDER BY created_at ASC",
                (analysis_sha256,),
            ).fetchall()
            records = [ExplanationRecord.model_validate_json(row["explanation_json"]) for row in rows]
            parent = connection.execute(
                "SELECT * FROM horary_analyses WHERE analysis_sha256 = ?", (analysis_sha256,),
            ).fetchone()
            authority = self._decode(parent).analysis_authority if parent is not None else None
            return [record.model_copy(update={"analysis_authority": authority}) for record in records]
        except sqlite3.Error as exc:
            raise PersistenceFailure("Cannot read horary explanations") from exc
        finally:
            if connection is not None:
                connection.close()

# HORAR_EXPERT_ARCHIVE_PERSISTENCE_V1
from .expert_archive_v1 import SCHEMA as _EXPERT_ARCHIVE_SCHEMA_V1
SCHEMA += _EXPERT_ARCHIVE_SCHEMA_V1

# HORAR_ARCHIVE_REPAIR_V2
from .archive_repair_v2 import SCHEMA as _ARCHIVE_REPAIR_SCHEMA_V2
SCHEMA += _ARCHIVE_REPAIR_SCHEMA_V2

# HORAR_VOC_CLIENT_EXPLANATION_V1
from .voc_client_explanation_v1 import SCHEMA as _VOC_CLIENT_SCHEMA_V1
SCHEMA += _VOC_CLIENT_SCHEMA_V1
