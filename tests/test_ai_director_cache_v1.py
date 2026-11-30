import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from marketing_director_cache_v1 import cached_analysis, validate_visual
from marketing_director_progress_v1 import track, report, status


def test_cache_hit_and_invalidation(tmp_path,monkeypatch):
    monkeypatch.setenv("AI_DIRECTOR_CACHE_DIR",str(tmp_path/"cache"))
    source=tmp_path/"source.mp4"
    source.write_bytes(b"source")
    calls=[]
    def compute():
        calls.append(1)
        return [{"word":"test","start":0,"end":1}]
    def get(config):
        return cached_analysis(source,"whisper",config,compute,lambda x:x)
    assert get({"model":1})[1] is False
    assert get({"model":1})[1] is True
    assert len(calls)==1
    assert get({"model":2})[1] is False
    source.write_bytes(b"changed")
    assert get({"model":1})[1] is False
    assert len(calls)==3
    assert source.read_bytes()==b"changed"


def test_corrupt_cache_recomputed_and_failure_not_cached(tmp_path,monkeypatch):
    monkeypatch.setenv("AI_DIRECTOR_CACHE_DIR",str(tmp_path/"cache"))
    source=tmp_path/"source.mp4";source.write_bytes(b"test")
    def bad():
        raise ValueError("failed")
    with pytest.raises(ValueError):
        cached_analysis(source,"whisper",{},bad,lambda x:x)
    assert not list((tmp_path/"cache").glob("*.json"))
    assert cached_analysis(source,"whisper",{},lambda:[1],lambda x:x)==([1],False)
    next((tmp_path/"cache").glob("*.json")).write_text("{broken")
    assert cached_analysis(source,"whisper",{},lambda:[2],lambda x:x)==([2],False)


def test_progress_scoped_to_material_and_operation():
    with track("c","t",0,"a"*32):
        report("rank_batch",provider="deepseek",batch=2,batches=3)
        p=status("c","t",0,"a"*32)
        assert p["stage"]=="rank_batch" and p["details"]["batch"]==2
        assert status("other","t",0,"a"*32)["stage"]=="pending"
        assert status("c","t",1,"a"*32)["stage"]=="pending"
    assert status("c","t",0,"a"*32)["stage"]=="done"
    with pytest.raises(ValueError):
        with track("c","t",0,"b"*32):
            raise ValueError("bad")
    assert status("c","t",0,"b"*32)["stage"]=="failed"


def test_visual_validation():
    good=[{"time":0,"brightness":120,"contrast":30,"edge_detail":10,"frame_change":None,"clipped_fraction":0}]
    assert validate_visual(good)==good
    with pytest.raises(ValueError):
        validate_visual([dict(good[0],brightness=400)])
