"""Structural serialization only: never derive or select engine decisions."""

from dataclasses import fields, is_dataclass
from datetime import datetime
from enum import Enum
import hashlib
import json
import math
from collections.abc import Mapping


def _immutable(*args, **kwargs):
    raise TypeError("Analysis snapshots are immutable")


class _FrozenDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _immutable


class _FrozenList(list):
    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = _immutable
    reverse = sort = __iadd__ = __imul__ = _immutable


def freeze_json(value):
    """Defensively copy JSON containers and block ordinary nested mutation."""
    if isinstance(value, dict):
        return _FrozenDict({key: freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return _FrozenList(freeze_json(item) for item in value)
    return value


def serialize_structure(value):
    """Preserve dataclass fields and sequence order; reject unsupported values.

    Enums use their declared value (including string/int enum subclasses).
    Properties are not dataclass fields; engine-computed summaries are supplied
    separately by the adapter. No fallback to str(), repr(), or to_dict().
    """
    if isinstance(value, Enum):
        return serialize_structure(value.value)
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: serialize_structure(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Cannot serialize a naive datetime")
        return value.isoformat()
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Non-finite numbers are not valid analysis data")
        return value
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise TypeError("JSON object keys must be strings")
        return {key: serialize_structure(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [serialize_structure(item) for item in value]
    raise TypeError(f"Unsupported analysis value type: {type(value).__name__}")


def canonical_json(value) -> str:
    """Version-1 canonical JSON: UTF-8, sorted keys, compact, no NaN/Infinity."""
    return json.dumps(
        serialize_structure(value), sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False,
    )


def analysis_sha256(payload) -> str:
    """Hash only a validated deterministic payload, never its result envelope."""
    # Local import avoids a models/serialization import cycle.
    from .models import HoraryAnalysisPayloadV1

    if not isinstance(payload, HoraryAnalysisPayloadV1):
        raise TypeError("Expected HoraryAnalysisPayloadV1")
    return hashlib.sha256(
        canonical_json(payload.model_dump(mode="python")).encode("utf-8")
    ).hexdigest()
