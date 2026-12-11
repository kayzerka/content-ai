"""Reference bridge tests with a dummy executable; no real inference."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest

SCRIPT=Path(__file__).resolve().parents[1]/"scripts/horar_hybrid_v3_llama_bridge.py"
FLAGS="--json-schema-file --no-display-prompt --temp --seed --no-conversation --no-context-shift"

def setup(tmp_path,stdout='{"ok":true}',stderr="",flags=FLAGS):
    model=tmp_path/"model.gguf"
    model.write_bytes(b"GGUFdummy-test-data")
    binary=tmp_path/"llama-completion"
    binary.write_text("#!"+sys.executable+"\nimport sys\n"
        +"if '--help' in sys.argv:\n print("+repr(flags)+");sys.exit(0)\n"
        +"print("+repr(stdout)+")\nprint("+repr(stderr)+",file=sys.stderr)\n",encoding="utf-8")
    binary.chmod(0o700)
    env={**os.environ,"HORAR_HYBRID_V3_LLAMA_BIN":str(binary),
         "HORAR_HYBRID_V3_MODEL":str(model),"HORAR_HYBRID_V3_CONTEXT":"16384",
         "HORAR_HYBRID_V3_OUTPUT":"2048","HORAR_HYBRID_V3_GPU_LAYERS":"99"}
    return env

def invoke(env,*args):
    q={"protocol":"HORAR_HYBRID_V3_IPC_V1","request_id":"test-id","operation":"TEST",
       "system_prompt":"Return JSON","data":{"question":"test"},"response_schema":{"type":"object"}}
    return subprocess.run([sys.executable,str(SCRIPT),*args],input=json.dumps(q),
                          capture_output=True,text=True,env=env,timeout=10)

def test_bridge_preserves_request_identity(tmp_path):
    result=invoke(setup(tmp_path))
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)=={"protocol":"HORAR_HYBRID_V3_IPC_V1",
                                      "request_id":"test-id","result":{"ok":True}}

def test_bridge_preflight_fingerprints(tmp_path):
    result=invoke(setup(tmp_path),"--preflight","--hash-model")
    assert result.returncode==0,result.stderr
    data=json.loads(result.stdout)
    assert data["status"]=="PREFLIGHT_OK" and len(data["model_sha256"])==64
    assert data["production_ready"] is False

@pytest.mark.parametrize("raw",['{"x":1,"x":2}','{"x":NaN}','prefix {"ok":true}','[]'])
def test_bridge_rejects_bad_json(tmp_path,raw):
    result=invoke(setup(tmp_path,stdout=raw))
    assert result.returncode!=0

def test_bridge_rejects_context_exhaustion(tmp_path):
    result=invoke(setup(tmp_path,stderr="prompt is too long"))
    assert result.returncode!=0
    assert "CONTEXT_LIMIT" in result.stderr

def test_bridge_requires_context_shift_control(tmp_path):
    result=invoke(setup(tmp_path,flags=FLAGS.replace("--no-context-shift","")),"--preflight")
    assert result.returncode!=0
    assert "CONTEXT_SHIFT_CONTROL_MISSING" in result.stderr
