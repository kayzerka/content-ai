from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_earshot_v1 as e

def test_realness_gate_and_semantic_rank(tmp_path):
    a,b="a"*32,"b"*32
    for key in (a,b):(tmp_path/(key+".wav")).write_bytes(b"fixture")
    rows=[dict(id=k,license="CC0") for k in (a,b)]
    def runner(job):
        assert job["groups"]["event"]["query"]=="airy whoosh"
        return {"event":{"results":[
            {"path":str(tmp_path/(a+".wav")),"verdict":"strong","realness":{"verdict":"likely code-synthesized"}},
            {"path":str(tmp_path/(b+".wav")),"verdict":"plausible","realness":{"verdict":"real or pro-produced"}}]}}
    selected,_=e.choose("airy whoosh",rows,tmp_path,runner=runner)
    assert selected["id"]==b

def test_no_duration_only_fallback(tmp_path):
    key="a"*32
    (tmp_path/(key+".wav")).write_bytes(b"fixture")
    selected,_=e.choose("hit",[dict(id=key,license="CC0")],tmp_path,
        runner=lambda job:{"event":{"results":[{"path":str(tmp_path/(key+".wav")),"verdict":"weak"}]}})
    assert selected is None

def test_download_hosts_are_restricted():
    assert e.download_url("https://cdn.freesound.org/preview.ogg")
    assert not e.download_url("https://127.0.0.1/a")
    assert not e.download_url("https://cdn.freesound.org.evil.test/a")
    assert not e.download_url("http://cdn.freesound.org/a")

def test_fft_numerical_contract_and_json_guard():
    import os
    import subprocess
    import pytest
    from mobile_earshot_numerics_v1 import require_finite_json

    # JSON checks belong to the editor, and do not require SciPy.
    require_finite_json({"rank":{"results":[{"z":4.47}]}})
    with pytest.raises(RuntimeError,match=r"rank\.results\[0\]\.z"):
        require_finite_json({"rank":{"results":[{"z":float("nan")}]}})

    # FFT belongs to the isolated Earshot environment, not the editor venv.
    py=e.runtime_python()
    if not py.is_file():
        if os.environ.get("MOBILE_EARSHOT_REQUIRE_RUNTIME") == "1":
            pytest.fail("Earshot runtime missing; run server/setup_mobile_earshot_v1.sh")
        pytest.skip("Optional Earshot runtime is not installed")
    assert e.status()["verified"], "Earshot runtime exists but setup verification is missing"
    script = """
import sys
sys.path.insert(0, sys.argv[1])
from mobile_earshot_worker_v1 import configure_runtime
info = configure_runtime()
import numpy as np
from scipy import fft
from mobile_earshot_numerics_v1 import verify_fft, _adapter
assert info["fft"] in ("numpy", "scipy")
verify_fft(np.fft)
verify_fft(fft)
output = np.empty(5, dtype=complex)
assert _adapter(fft.rfft)(np.ones(8), out=output) is output
np.testing.assert_allclose(output, [8,0,0,0,0])
print("Earshot isolated FFT contract passed")
"""
    env={**os.environ,"MOBILE_EARSHOT_HOME":str(e.RUNTIME),"EARSHOT_THREADS":"3","CUDA_VISIBLE_DEVICES":""}
    proc=subprocess.run([str(py),"-c",script,str(e.HERE)],
                        env=env,capture_output=True,text=True,timeout=180)
    assert proc.returncode==0, proc.stdout+"\n"+proc.stderr
    assert "Earshot isolated FFT contract passed" in proc.stdout
