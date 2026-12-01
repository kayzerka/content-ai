import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from mobile_deepseek_research_v1 import DeepSeekResearch,ResearchBudgetError
import mobile_video_vision_v1 as vision

class Response:
    ok=True
    status_code=200
    def json(self):
        return {"usage":{"prompt_tokens":392,"completion_tokens":141},
                "choices":[{"message":{"content":'{"events":[]}'}}]}

def test_research_usage_and_cache(tmp_path,monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY","private-test")
    calls=[]
    def post(url,**kw):
        assert url=="https://api.deepseek.com/chat/completions"
        assert not kw["allow_redirects"]
        assert kw["json"]["thinking"]=={"type":"disabled"}
        calls.append(kw["json"]);return Response()
    c=DeepSeekResearch(tmp_path,tmp_path/"usage.json",post=post)
    for _ in range(2):
        assert c.vision(b"image",[0,1,2],"prompt",vision.validate_events)==[]
    assert len(calls)==1 and c.stats()["total_tokens"]==533 and c.stats()["cache_hits"]==1
    assert "private-test" not in (tmp_path/"usage.json").read_text()

def test_budget_blocks_before_request(tmp_path,monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY","test")
    def post(*a,**kw):pytest.fail("budget must block request")
    c=DeepSeekResearch(tmp_path,tmp_path/"usage.json",budget=.000001,post=post)
    with pytest.raises(ResearchBudgetError):c.vision(b"image",[0,1,2],"prompt",vision.validate_events)
    assert c.blocked and c.stats()["requests"]==0

def test_dense_cloud_sampling_preserves_local_default(monkeypatch):
    calls=[]
    def sheets(path,duration,*,max_windows=12):
        calls.append(max_windows)
        for i in range(min(max_windows,51)):yield [i,i+.1,i+.2],b"image"
    monkeypatch.setattr(vision,"contact_sheets",sheets)
    monkeypatch.setattr(vision,"classify_sheet",lambda *a,**k:[])
    monkeypatch.setattr(vision,"vision_status",lambda:{"available":True})
    a=vision.analyze_reference("sample",101.2,research_client=object())
    b=vision.analyze_reference("sample",101.2)
    assert calls==[90,12] and a["sampled_windows"]==51 and b["sampled_windows"]==12
    assert a["sampling_interval_seconds"]<=2
