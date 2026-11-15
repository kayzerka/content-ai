from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum, IntEnum
import json

import pytest

from services.horary.serialization import canonical_json, serialize_structure


class Status(str, Enum):
    REJECTED = "rejected"


class Number(IntEnum):
    FIRST = 1


@dataclass(frozen=True)
class Terminal:
    status: Status
    verified: bool
    evidence: str
    optional: None = None

    def to_dict(self):
        # The structural serializer must not use a lossy custom serializer.
        return {"status": self.status.value}


@dataclass(frozen=True)
class Result:
    translations: tuple[Terminal, ...]
    collections: tuple[Terminal, ...]
    timestamp: datetime
    sequence: tuple[int, ...]


def test_lossless_dataclasses_all_terminals_order_null_and_enum_values():
    first = Terminal(Status.REJECTED, False, "first evidence")
    second = Terminal(Status.REJECTED, False, "second evidence")
    result = Result((second, first), (first, second), datetime(2026, 9, 22, tzinfo=timezone.utc), (3, 1, 2))
    data = serialize_structure(result)
    assert set(data) == {"translations", "collections", "timestamp", "sequence"}
    assert data["translations"] == [
        {"status": "rejected", "verified": False, "evidence": "second evidence", "optional": None},
        {"status": "rejected", "verified": False, "evidence": "first evidence", "optional": None},
    ]
    assert data["collections"] == list(reversed(data["translations"]))
    assert data["timestamp"] == "2026-09-22T00:00:00+00:00"
    assert data["sequence"] == [3, 1, 2]
    assert serialize_structure(Number.FIRST) == 1
    assert json.loads(canonical_json(result)) == data


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_numbers_are_rejected_at_any_depth(value):
    with pytest.raises(ValueError, match="Non-finite"):
        canonical_json({"terminals": [{"time": value}]})


@pytest.mark.parametrize("value", [object(), {1: "key"}, {1, 2}, datetime(2026, 9, 22)])
def test_unsupported_types_and_naive_dates_are_not_silently_stringified(value):
    with pytest.raises((TypeError, ValueError)):
        serialize_structure(value)


def test_canonical_json_key_order_is_stable_but_sequence_order_matters():
    assert canonical_json({"b": None, "a": [2, 1]}) == canonical_json({"a": [2, 1], "b": None})
    assert canonical_json({"a": [2, 1]}) != canonical_json({"a": [1, 2]})
    assert canonical_json({"question": "Питання"}) == '{"question":"Питання"}'
