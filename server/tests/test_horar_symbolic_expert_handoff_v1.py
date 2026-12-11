import copy
import json
import os
from pathlib import Path
import pytest
from services.horary import manual_symbolic_handoff_v1 as handoff

def test_other_routes_unchanged():
    p={"primary_status":"INDETERMINATE"}
    assert handoff.apply_packet(p,{}) is p
    assert handoff.projection_rows({},{"judgment_kind":"ADVISABILITY"})=={}

def test_saved_report_symbolic_handoff():
    path=os.getenv("HORAR_REAL_REPORT")
    if not path:pytest.skip("Set HORAR_REAL_REPORT to original JSON technical report")
    report=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    a=report["engine"]["analysis"];before=copy.deepcopy(a)
    rows=handoff.projection_rows(a,report["engine"]["primary_result"])
    j=rows["REGIOMONTANUS"]["assessment"]
    assert j["status"]=="CONDITIONAL"
    assert any(x["aspect"]=="TRINE" and set(x["bodies"])=={"Moon","Mars"} for x in j["support"])
    assert "Місяць" in handoff.answer(j) and "Марс" in handoff.answer(j)
    assert a==before
    from services.horary import modern_completion_v1 as completion
    from services.horary.modern_evidence_core_bridge_v3 import implementation_limit_text_v81
    from services.horary.modern_unified_expert_v1 import fixed_rows
    packet=completion.scoped_packet(a,completion.build(a))
    assert packet["primary_status"]=="CONDITIONAL"
    assert implementation_limit_text_v81(packet) is None
    assert fixed_rows(packet)["ANSWER"]==packet["answer"]
    assert a==before
