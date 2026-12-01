import sys
import asyncio
from pathlib import Path

import httpx

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
from mobile_video_gateway_v1 import allowed, create_app


OWNER = "editor@example.test"
HOST = "mac-pro.tailtest.ts.net"
BASE = "/api/crm/marketing/v1"
TASK = BASE + "/campaigns/c1/content/t1"
AUTH = {"Tailscale-User-Login": OWNER}
WRITE_AUTH = {**AUTH, "X-CRM-Local-Session": "1", "Origin": "https://" + HOST}
TOKEN = "test-token-" + "x" * 40


def test_editor_allowlist():
    assert allowed("GET", BASE + "/campaigns")
    assert allowed("GET", BASE + "/campaigns/c1/content")
    assert allowed("GET", TASK + "/studio-assets/a1")
    assert allowed("GET", TASK + "/voice/a1/wav")
    assert allowed("POST", TASK + "/ai-director/semantic-cut")
    assert allowed("POST", TASK + "/voice/timeline-edit")
    assert allowed("POST", TASK + "/render-card")
    assert not allowed("POST", BASE + "/campaigns")
    assert not allowed("POST", TASK + "/approve")
    assert not allowed("POST", TASK + "/studio-assets/a1/select")
    assert not allowed("GET", BASE + "/integrations")
    assert not allowed("GET", "/api/crm/contacts")
    assert not allowed("POST", "/api/crm/local-session")
    assert not allowed("GET", TASK + "/studio-assets/../integrations")


def test_only_owner_and_editor_routes_are_exposed():
    async def run():
        app = create_app(OWNER, HOST, TOKEN)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://test") as client:
                assert (await client.get("/")).status_code == 403
                assert (await client.get("/", headers={"Tailscale-User-Login": "other@example.test"})).status_code == 403
                result = await client.get("/", headers=AUTH)
                assert result.status_code == 200
                assert 'data-editor-only="1"' in result.text
                assert TOKEN not in result.text
                assert (await client.get("/ui", headers=AUTH)).status_code == 404
                assert (await client.get("/api/crm/contacts", headers=AUTH)).status_code == 404
                assert (await client.post(TASK + "/approve", headers=WRITE_AUTH)).status_code == 404
                assert (await client.post(TASK + "/render-card", headers=AUTH)).status_code == 403
                assert (await client.post(TASK + "/render-card", headers={**WRITE_AUTH, "Origin": "https://other.example"})).status_code == 403
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 50000)), base_url="http://test") as client:
                assert (await client.get("/", headers=AUTH)).status_code == 403
    asyncio.run(run())


def test_gateway_streams_media_and_injects_token_only_upstream():
    class Body(httpx.AsyncByteStream):
        def __init__(self, value):
            self.value = value
        async def __aiter__(self):
            yield self.value

    async def run():
        app = create_app(OWNER, HOST, TOKEN)
        seen = []

        async def upstream(request):
            seen.append((request.method, request.url.path, dict(request.headers), await request.aread()))
            if request.url.path.endswith("/studio-assets/a1"):
                return httpx.Response(206, headers={"content-range":"bytes 1-3/10", "content-type":"video/mp4", "accept-ranges":"bytes", "content-length":"3"}, stream=Body(b"123"))
            return httpx.Response(200, headers={"content-type":"application/json"}, stream=Body(b'{"ok":true}'))

        async with app.router.lifespan_context(app):
            original = app.state.upstream
            async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", transport=httpx.MockTransport(upstream)) as mock:
                app.state.upstream = mock
                try:
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://test") as client:
                        assert (await client.get(BASE + "/campaigns", headers=AUTH)).json() == {"ok": True}
                        assert (await client.post(TASK + "/render-card", headers=WRITE_AUTH, content=b'{"revision":0}')).json() == {"ok": True}
                        video = await client.get(TASK + "/studio-assets/a1", headers={**AUTH, "Range": "bytes=1-3"})
                        assert video.status_code == 206 and video.content == b"123"
                        assert video.headers["content-range"] == "bytes 1-3/10"
                        assert seen[0][2]["authorization"] == "Bearer " + TOKEN
                        assert seen[1][3] == b'{"revision":0}'
                        assert seen[2][2]["range"] == "bytes=1-3"
                finally:
                    app.state.upstream = original
    asyncio.run(run())


def test_mobile_shell_uses_existing_editor_not_a_second_engine():
    html = (SERVER / "static/editor.html").read_text()
    js = (SERVER / "static/js/marketing-publication-center-v1.js").read_text()
    assert 'data-editor-only="1"' in html
    assert "marketing-publication-center-v1.js" in html
    assert "crm-native.js" not in html
    assert "let tab=editorOnly?3:0;" in js
    assert "allTasks.filter(t=>studioFormat(t).video)" in js
    assert 'if(!editorOnly&&active&&!active.selected' in js
    assert 'if(!editorOnly&&asset.status==="VERIFIED_PUBLIC"' in js
