"""Regression for strict JSON snapshot transport; no provider calls."""
import json
import pytest
from pydantic import ValidationError
from scripts.horar_expert_snapshot_audit import load_snapshot


@pytest.mark.parametrize("wrapped",[True,False])
def test_load_snapshot_roundtrip(horary_completed,tmp_path,wrapped):
    original=horary_completed
    data=original.model_dump(mode="json")
    path=tmp_path/"engine_snapshot.json"
    path.write_text(json.dumps({"status":"SAVED_CALCULATION","analysis":data} if wrapped else data),encoding="utf-8")
    restored=load_snapshot(path)
    assert restored.analysis_sha256==original.analysis_sha256
    assert restored.analysis==original.analysis


def test_reject_modified_snapshot(horary_completed,tmp_path):
    data=horary_completed.model_dump(mode="json")
    data["analysis"]["question"]+=" modified"
    path=tmp_path/"engine_snapshot.json"
    path.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises(ValidationError,match="Analysis hash mismatch"):
        load_snapshot(path)
