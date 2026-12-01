import sys
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
import install_mobile_video_gateway_v1 as installer


def test_registration_waits_for_old_agent_and_retries_bootstrap(monkeypatch, tmp_path):
    calls = []
    state = {"loaded": True, "unloading": False, "checks": 0, "attempts": 0}
    service = "gui/501/" + installer.LABEL
    def run(argv, **kwargs):
        cmd = argv[1]
        calls.append(cmd)
        rc = 0
        if cmd == "print":
            if state["unloading"]:
                state["checks"] += 1
                if state["checks"] >= 3:
                    state["loaded"] = False
            rc = 0 if state["loaded"] else 1
        elif cmd == "bootout":
            state["unloading"] = True
        elif cmd == "bootstrap":
            assert not state["loaded"]
            state["attempts"] += 1
            if state["attempts"] == 1:
                rc = 5
            else:
                state["loaded"] = True
                state["unloading"] = False
        return SimpleNamespace(returncode=rc, stdout="", stderr="Bootstrap failed: 5" if rc == 5 else "")
    monkeypatch.setattr(installer.subprocess, "run", run)
    monkeypatch.setattr(installer.time, "sleep", lambda _: None)
    installer.register_agent(tmp_path/"agent.plist", "gui/501", service)
    assert state["attempts"] == 2
    assert state["loaded"]
    assert calls.index("enable") < calls.index("bootstrap")
    assert calls.count("bootout") == 1
