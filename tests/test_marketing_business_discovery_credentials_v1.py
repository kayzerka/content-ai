"""Isolated tests for the cloud adapter's credential-selection contract."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import marketing_business_discovery_v1 as d

@pytest.fixture(autouse=True)
def config(monkeypatch):
    for name in ("IG_DISCOVERY_ACCESS_TOKEN","IG_ACCESS_TOKEN","FB_PAGE_ACCESS_TOKEN","META_USER_ACCESS_TOKEN"):
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv("IG_USER_ID","123")

class Response:
    def __init__(self,status,body):
        self.status_code=status
        self.ok=status==200
        self.body=body
    def json(self):
        return self.body

def expired():
    return Response(401,{"error":{"code":190,"error_subcode":460,"message":"secret"}})

def valid():
    return Response(200,{"business_discovery":{"followers_count":3,"media":{"data":[]}}})

def test_read_only_fallback(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN","expired")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN","valid")
    monkeypatch.setenv("META_USER_ACCESS_TOKEN","expired")
    calls=[]
    def get(url,**kw):
        assert url==d.GRAPH_BASE+"123"
        assert not kw["allow_redirects"]
        token=kw["headers"]["Authorization"]
        calls.append(token)
        return expired() if token=="Bearer expired" else valid()
    result=d.discover("example",get=get)
    assert calls==["Bearer expired","Bearer valid"]
    assert result["credential_source"]=="FB_PAGE_ACCESS_TOKEN"

def test_explicit_credential_is_authoritative(monkeypatch):
    monkeypatch.setenv("IG_DISCOVERY_ACCESS_TOKEN","old-secret")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN","valid")
    calls=[]
    def get(url,**kw):
        calls.append(kw["headers"]["Authorization"])
        return expired()
    with pytest.raises(d.DiscoveryError,match=r"IG_DISCOVERY_ACCESS_TOKEN=190/460") as error:
        d.discover("example",get=get)
    assert calls==["Bearer old-secret"]
    assert "old-secret" not in str(error.value)

def test_permission_failure_not_retried(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN","one")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN","two")
    calls=[]
    def get(url,**kw):
        calls.append(kw["headers"]["Authorization"])
        return Response(403,{"error":{"code":200}})
    with pytest.raises(d.DiscoveryError,match="code=200"):
        d.discover("example",get=get)
    assert len(calls)==1

def test_duplicate_expired_tokens_not_retried(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN","one")
    monkeypatch.setenv("META_USER_ACCESS_TOKEN","one")
    calls=[]
    def get(url,**kw):
        calls.append(1)
        return expired()
    with pytest.raises(d.DiscoveryError,match=r"IG_ACCESS_TOKEN=190/460"):
        d.discover("example",get=get)
    assert len(calls)==1
