import asyncio
import sys
from pathlib import Path

import httpx
import pytest

SERVER=Path(__file__).resolve().parents[1]/"server"
sys.path.insert(0,str(SERVER))
import mobile_reference_links_v1 as links
import mobile_video_standalone_v1 as mobile

OWNER="editor@example.test"
HOST="mac-pro.tailtest.ts.net"
AUTH={"Tailscale-User-Login":OWNER}
WRITE={**AUTH,"X-Mobile-Editor":"1","Origin":"https://"+HOST}

@pytest.mark.parametrize("raw,expected",[
    ("https://www.instagram.com/reel/ABC123/?igsh=abc","https://www.instagram.com/reel/ABC123/"),
    ("https://youtu.be/AbCdEf12345?si=123","https://www.youtube.com/watch?v=AbCdEf12345"),
    ("https://www.youtube.com/shorts/AbCdEf12345","https://www.youtube.com/watch?v=AbCdEf12345"),
    ("https://vm.tiktok.com/ABC123/","https://vm.tiktok.com/ABC123/"),
    ("https://www.facebook.com/reel/12345/?mibextid=x","https://www.facebook.com/reel/12345/"),
])
def test_normalize_supported_links(raw,expected):
    assert links.normalize_url(raw)==expected

@pytest.mark.parametrize("url",[
    "http://127.0.0.1:8000","file:///etc/passwd","https://example.test/a.mp4",
    "https://instagram.com.evil.test/reel/ABC/","https://www.instagram.com:443/reel/ABC/",
    "https://user@www.instagram.com/reel/ABC/","https://www.youtube.com/playlist?list=ABC",
    "https://www.instagram.com/someprofile/","https://www.youtube.com/redirect?q=http://localhost/",
])
def test_reject_unsupported_urls(url):
    with pytest.raises(ValueError):links.normalize_url(url)

def test_link_batch_results_survive_restart_and_support_style(tmp_path,monkeypatch):
    calls=[]
    def analyze(url,root,mode):
        calls.append(url)
        if "BAD" in url:raise RuntimeError("Unavailable")
        return "Example",dict(duration=12,detected_changes=4,median_scene_seconds=2.4,
            words_per_minute=170,speech_fraction=.9,lufs=-14.0,peak_dbtp=-1.2,
            vision={"status":"analyzed","design_version":4,"events":[{"technique":"ui_card","time":1,"evidence":"card","position":"center","appearance":"Wide light box over the darker background","typography":"unknown","motion":"static"}],"sampled_windows":3})
    monkeypatch.setattr(links,"analyze_link",analyze)
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=transport,base_url="https://"+HOST) as c:
            body={"urls":["https://www.instagram.com/reel/OK/","https://www.instagram.com/reel/OK/?igsh=123","https://www.instagram.com/reel/BAD/"]}
            assert (await c.post("/api/mobile/reference-links",headers=AUTH,json=body)).status_code==403
            assert (await c.post("/api/mobile/reference-links",headers=WRITE,json={"urls":["https://localhost/a"]})).status_code==422
            started=await c.post("/api/mobile/reference-links",headers=WRITE,json=body)
            assert started.status_code==200,started.text
            for _ in range(100):
                job=(await c.get("/api/mobile/reference-links",headers=AUTH)).json()
                if job["stage"]=="complete":break
                await asyncio.sleep(.02)
            assert job["stage"]=="complete"
            assert [i["status"] for i in job["items"]]==["done","error"]
            assert len(calls)==2
            refs=(await c.get("/api/mobile/references",headers=AUTH)).json()
            assert len(refs)==1 and refs[0]["source_url"].endswith("/OK/")
            style=await c.post("/api/mobile/reference-style",headers=WRITE,json={"name":"Link style","reference_ids":[refs[0]["id"]]})
            assert style.status_code==200,style.text
            assert style.json()["look"]["techniques"]==["ui_card"]
        again=mobile.create_app(OWNER,HOST,tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=again,client=("127.0.0.1",50000)),base_url="https://"+HOST) as c:
            assert (await c.get("/api/mobile/reference-links",headers=AUTH)).json()["stage"]=="complete"
            assert (await c.get("/api/mobile/references",headers=AUTH)).json()==refs
    asyncio.run(run())
