import json
import os
from pathlib import Path
import shutil
import subprocess
import pytest

JS=Path(__file__).parents[1]/"static/js/horary-render.js"

def test_real_report_visible_manual_judgment():
    path=os.getenv("HORAR_REAL_REPORT")
    if not path:pytest.skip("Set HORAR_REAL_REPORT")
    node=shutil.which("node")
    if not node:pytest.skip("Node unavailable")
    source=JS.read_text(encoding="utf-8")
    def extract(a,b):
        return source[source.index("function "+a+"("):source.index(b,source.index("function "+a+"("))]
    funcs=extract("manualSymbolicContactV1","function manualSymbolicNotesV1")+extract("uvjEqualV1","function uvjGraphV1")
    report=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    modern=report["engine"]["analysis"]["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]
    harness=funcs+"""
const assert=require('node:assert/strict');
const fs=require('node:fs');
const m=JSON.parse(fs.readFileSync(0,'utf8'));
assert.equal(manualSymbolicContactV1(m).status,'CONDITIONAL');
assert.equal(manualSymbolicContactV1(m,'PLACIDUS').status,'INDETERMINATE');
assert.equal(manualSymbolicContactV1(m,'WHOLE_SIGN').status,'INDETERMINATE');
m.consultation_gate.blocked=true;
assert.equal(manualSymbolicContactV1(m),null);
"""
    subprocess.run([node,"-e",harness],input=json.dumps(modern),text=True,check=True)
    subprocess.run([node,"--input-type=module","--check"],input=source,text=True,check=True)
