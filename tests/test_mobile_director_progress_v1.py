import sys
from pathlib import Path

import pytest

SERVER=Path(__file__).resolve().parents[1]/"server"
sys.path.insert(0,str(SERVER))
import marketing_director_progress_v1 as progress
from marketing_director_cpp_v1 import run_with_progress


def test_mobile_reports_actual_phase_progress_and_eta(monkeypatch):
    clock=[100.]
    monkeypatch.setattr(progress.time,"monotonic",lambda:clock[0])
    with progress.track("mobile","test",0,"analysis"):
        progress.report("mobile_phase",phase="source_asr")
        p=progress.status("mobile","test",0,"analysis")
        assert p["phase_fraction"] is None
        clock[0]=110.
        progress.report("whisper_percent",percent=25)
        p=progress.status("mobile","test",0,"analysis")
        assert p["phase_fraction"]==.25
        assert p["stage_eta_seconds"]==30
        clock[0]=120.
        progress.report("whisper_percent",percent=50)
        assert progress.status("mobile","test",0,"analysis")["stage_eta_seconds"]==20
        clock[0]=140.
        progress.report("mobile_phase",phase="rank")
        p=progress.status("mobile","test",0,"analysis")
        assert p["phase_durations"]["source_asr"]==40
        assert p["phase_fraction"] is None
        clock[0]=150.
        progress.report("rank_batch_done",batch=1,batches=3)
        progress.report("rank_batch",batch=2,batches=3)
        p=progress.status("mobile","test",0,"analysis")
        assert p["phase_fraction"]==pytest.approx(1/3)
        assert p["stage_eta_seconds"]==pytest.approx(20)
        clock[0]=170.
    clock[0]=200.
    p=progress.status("mobile","test",0,"analysis")
    assert p["stage"]=="done"
    assert p["elapsed_seconds"]==70
    assert p["phase_durations"]["rank"]==30


def test_desktop_not_affected_by_mobile_instrumentation():
    with progress.track("desktop","test",0,"progress"):
        progress.report("whisper")
        progress.report("mobile_phase",phase="source_asr")
        progress.report("whisper_percent",percent=40)
        assert progress.status("desktop","test",0,"progress")["stage"]=="whisper"


def test_whisper_stdout_progress_real_subprocess(tmp_path):
    seen=[]
    code='import sys,time; print("progress =  20%",flush=True); time.sleep(.6); print("progress =  70%",flush=True); print("progress = 100%",flush=True)'
    result=run_with_progress([sys.executable,"-c",code],tmp_path,10,
                             lambda stage,**fields:seen.append((stage,fields["percent"])))
    assert result.returncode==0
    assert seen==[("whisper_percent",20),("whisper_percent",70),("whisper_percent",100)]
