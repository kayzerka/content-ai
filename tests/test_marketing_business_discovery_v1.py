import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import marketing_business_discovery_v1 as d
import mobile_competitor_research_v1 as research

def test_discovery_only_reads_public_metadata(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN","test-secret")
    monkeypatch.delenv("IG_DISCOVERY_ACCESS_TOKEN",raising=False)
    monkeypatch.setenv("IG_USER_ID","123")
    class Response:
        ok=True
        status_code=200
        def json(self):
            return {"business_discovery":{"followers_count":100,"media_count":4,"media":{"data":[
                {"id":"1","permalink":"https://www.instagram.com/reel/ABC/","media_type":"VIDEO","like_count":4,"comments_count":3},
                {"id":"2","permalink":"https://www.instagram.com/reel/DEF/","media_type":"VIDEO","like_count":90},
                {"id":"3","permalink":"https://evil.test/reel/ABC/","media_type":"VIDEO","like_count":999,"comments_count":999}
            ],"paging":{"next":"secret paging URL"}}}}
    def get(url,**kw):
        assert url==d.GRAPH_BASE+"123"
        assert kw["headers"]=={"Authorization":"Bearer test-secret"}
        assert "business_discovery.username(example)" in kw["params"]["fields"]
        assert kw["allow_redirects"] is False
        return Response()
    result=d.discover("example",get=get)
    assert len(result["media"])==2 and result["has_more"]
    assert "secret" not in repr(result)
    assert result["media"][1]["comments"] is None
    assert research.ranked(result)[0]["public_interactions"]==7
    assert len(research.ranked(result))==1
    with pytest.raises(d.DiscoveryError):d.discover("x){access_token}",get=get)

def test_graph_failure_does_not_expose_secret(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN","test-secret")
    monkeypatch.setenv("IG_USER_ID","123")
    class Response:
        ok=False
        status_code=400
        def json(self):return {"error":{"code":190,"message":"test-secret"}}
    with pytest.raises(d.DiscoveryError,match="code=190") as exc:
        d.discover("example",get=lambda *a,**k:Response())
    assert "test-secret" not in str(exc.value)

def test_bridge_reuses_sync_authorization(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from meta_queue_sync_api_v1 import router
    monkeypatch.setenv("META_QUEUE_SYNC_TOKEN","existing-sync")
    monkeypatch.setattr(d,"discover",lambda username,limit:{"username":username,"limit":limit})
    app=FastAPI();app.include_router(router);c=TestClient(app)
    url="/api/meta-queue/business-discovery"
    assert c.post(url,json={"username":"example"}).status_code==401
    auth={"Authorization":"Bearer existing-sync"}
    assert c.post(url,headers=auth,json={"username":"example","limit":25}).json()=={"username":"example","limit":25}
    assert c.post(url,headers=auth,json={"username":"x){bad}"}).status_code==422

def test_content_observations_require_real_transcript_evidence():
    raw={"observations":[
        {"category":"hook","evidence":"перша фраза","principle":"Почати з конкретної проблеми глядача."},
        {"category":"proof","evidence":"вигаданий результат","principle":"Обіцяти продажі."},
    ]}
    rows=research.checked_observations(raw,"Це перша фраза відео.")
    assert len(rows)==1 and rows[0]["category"]=="hook"
    from mobile_reference_library_v1 import research_context
    context=research_context([{"id":"abc","research_status":"analyzed","research_source":{"group":"sales"},"research_observations":rows}])
    assert len(context)==1 and "evidence" not in context[0]
