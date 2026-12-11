"""Local IPC tests without a model, Engine, or network."""
import json
import sys
import pytest
from services.horary.hybrid_v3_transport import LocalTransport, HybridTransportError, PROTOCOL, strict_json

def worker(body):
    return [sys.executable,"-c",body]

ECHO = """import json,sys
q=json.load(sys.stdin)
print(json.dumps({"protocol":q["protocol"],"request_id":q["request_id"],"result":{"ok":True}}))
"""

def test_local_ipc_identity():
    transport=LocalTransport(worker(ECHO),timeout=10)
    assert transport.complete("TEST","prompt",{},{"type":"object"})=={"ok":True}

def test_reject_wrong_request_identity():
    with pytest.raises(HybridTransportError):
        LocalTransport(worker(ECHO.replace('q["request_id"]','"wrong"')),timeout=10).complete("TEST","",{},{})

@pytest.mark.parametrize("data",['{"x":1,"x":2}','{"x":NaN}'])
def test_invalid_json_rejected(data):
    with pytest.raises(ValueError):
        strict_json(data)

def test_unknown_mode_is_disabled(monkeypatch):
    from services.horary.hybrid_v3_transport import provider_mode
    monkeypatch.setenv("HORAR_AI_PROVIDER","unknown")
    assert provider_mode()=="disabled"

def test_context_budget_fails_before_launch():
    t=LocalTransport(worker("raise SystemExit(99)"),timeout=10,max_request_bytes=4096)
    with pytest.raises(HybridTransportError,match="CONTEXT_BUDGET"):
        t.complete("TEST","x"*5000,{},{})

def test_timeout_no_retry():
    t=LocalTransport(worker("import time; time.sleep(20)"),timeout=1)
    with pytest.raises(HybridTransportError,match="TIMEOUT"):
        t.complete("TEST","",{},{})

def test_failed_worker_rejected():
    with pytest.raises(HybridTransportError,match="WORKER_EXIT_7"):
        LocalTransport(worker("raise SystemExit(7)"),timeout=10).complete("TEST","",{},{})

def test_cloud_disabled_mode(monkeypatch):
    from services.horary.house_semantics_v2 import configured_semantic_provider
    from services.horary.explanation import configured_explanation_provider
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-key-not-used")
    monkeypatch.setenv("HORAR_AI_PROVIDER","disabled")
    assert configured_semantic_provider() is None
    assert configured_explanation_provider() is None

def test_local_mode_never_uses_cloud(monkeypatch):
    from services.horary.house_semantics_v2 import configured_semantic_provider
    from services.horary.explanation import configured_explanation_provider
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-key-not-used")
    monkeypatch.setenv("HORAR_AI_PROVIDER","hybrid_v3_trial")
    monkeypatch.setenv("HORAR_HYBRID_V3_COMMAND_JSON",json.dumps(worker(ECHO)))
    assert configured_semantic_provider().provider_kind=="HYBRID_V3_TRIAL"
    assert configured_explanation_provider().provider_kind=="HYBRID_V3_TRIAL"
    monkeypatch.setenv("HORAR_HYBRID_V3_COMMAND_JSON",'["relative-command"]')
    assert configured_semantic_provider() is None
    assert configured_explanation_provider() is None
