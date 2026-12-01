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
