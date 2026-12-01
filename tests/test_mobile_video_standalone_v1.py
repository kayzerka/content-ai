import asyncio
import sys
import time
from pathlib import Path

import httpx
import pytest

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
import mobile_video_standalone_v1 as mobile

OWNER = "editor@example.test"
HOST = "mac-pro.tailtest.ts.net"
AUTH = {"Tailscale-User-Login": OWNER}
WRITE = {**AUTH, "X-Mobile-Editor": "1", "Origin": "https://" + HOST}


def test_standalone_has_no_crm_and_requires_private_identity(tmp_path, monkeypatch):
    def normalize(original, target):
        assert original.read_bytes() == b"original video"
        target.write_bytes(b"working video")
        return 12.0

    def analyze(folder, state, settings):
        assert settings.goal == "Make a video"
        assert (folder / "source.mp4").read_bytes() == b"working video"
        name = "cut-" + "a" * 32 + ".mp4"
        (folder / name).write_bytes(b"cut video")
        state.update(cut=name, duration=5.0, settings=settings.model_dump(),
                     passages=[], captions=[], time_map=[])

    def export(folder, state, body):
        assert body.look.brand == "Test brand"
        name = "export-" + "b" * 32 + ".mp4"
        (folder / name).write_bytes(b"export video")
        state.update(exported=name, look=body.look.model_dump())

    monkeypatch.setattr(mobile, "normalize_source", normalize)
    monkeypatch.setattr(mobile, "analyze_project", analyze)
    monkeypatch.setattr(mobile, "export_project", export)

    async def run():
        app = mobile.create_app(OWNER, HOST, tmp_path)
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="https://" + HOST) as c:
            assert (await c.get("/")).status_code == 403
            assert (await c.get("/", headers=AUTH)).status_code == 200
            html = (await c.get("/", headers=AUTH)).text
            assert 'data-mobile-video="1"' in html
            assert "marketing-publication-center-v1.js" not in html
            assert (await c.get("/api/crm/marketing/v1/campaigns", headers=AUTH)).status_code == 404
            assert (await c.get("/manifest.webmanifest", headers=AUTH)).json()["display"] == "standalone"
            assert (await c.post("/api/mobile/upload", headers=AUTH, content=b"original video")).status_code == 403
            assert (await c.post("/api/mobile/upload", headers={**WRITE,"Origin":"https://other.example"},content=b"original video")).status_code == 403
            assert (await c.get("/api/mobile/state", headers=AUTH)).json()["stage"] == "empty"

            async def ready():
                for _ in range(100):
                    data = (await c.get("/api/mobile/state",headers=AUTH)).json()
                    if data["stage"] == "ready":
                        return data
                    assert data["stage"] != "error", data
                    await asyncio.sleep(.02)
                pytest.fail("job did not complete")

            assert (await c.post("/api/mobile/upload",headers=WRITE,content=b"original video")).status_code == 200
            first = await ready()
            assert first["source_duration"] == 12
            assert (await c.post("/api/mobile/analyze",headers=WRITE,json={"goal":"Make a video"})).status_code == 200
            cut = await ready()
            assert cut["duration"] == 5
            assert (await c.post("/api/mobile/export",headers=WRITE,json={"look":{"brand":"Test brand"},"captions":[]})).status_code == 200
            final = await ready()
            url = "/media/" + final["id"] + "/" + final["exported"]
            assert (await c.get(url, headers=AUTH)).content == b"export video"
            assert (await c.get(url)).status_code == 403
            assert (await c.get(url+"?download=true", headers=AUTH)).headers["content-disposition"].startswith("attachment")
            assert (tmp_path / first["id"] / "original.video").read_bytes() == b"original video"
            restarted = mobile.create_app(OWNER, HOST, tmp_path)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted, client=("127.0.0.1", 50000)),base_url="https://" + HOST) as again:
                assert (await again.get("/api/mobile/state", headers=AUTH)).json()["exported"] == final["exported"]

    asyncio.run(run())


def test_settings_and_caption_style_use_existing_validation():
    assert mobile.Settings().asr_mode == "turbo"
    assert mobile.Look().captions.color == "#ffffff"
    with pytest.raises(ValueError):
        mobile.Settings(target_seconds=181)
    with pytest.raises(ValueError):
        mobile.Look(brand_background="bad")


def test_prompt_library_persists_without_video_project(tmp_path):
    async def run():
        app = mobile.create_app(OWNER, HOST, tmp_path)
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="https://" + HOST) as client:
            assert (await client.get("/api/mobile/prompts")).status_code == 403
            initial = (await client.get("/api/mobile/prompts", headers=AUTH)).json()
            assert len(initial) >= 4
            assert (await client.get("/api/mobile/state", headers=AUTH)).json()["stage"] == "empty"
            body = {"name":"Мій монтаж", "text":"Залиши основні аргументи."}
            assert (await client.post("/api/mobile/prompts", headers=AUTH, json=body)).status_code == 403
            assert (await client.post("/api/mobile/prompts", headers=WRITE, json={"name":" ", "text":"   "})).status_code == 422
            saved = await client.post("/api/mobile/prompts", headers=WRITE, json=body)
            assert saved.status_code == 200
            entry = saved.json()
            assert entry["text"] == body["text"]
            assert (await client.post("/api/mobile/prompts", headers=WRITE, json=body)).status_code == 409
        restarted = mobile.create_app(OWNER, HOST, tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted, client=("127.0.0.1", 50000)), base_url="https://" + HOST) as client:
            assert entry in (await client.get("/api/mobile/prompts", headers=AUTH)).json()
            html = (await client.get("/", headers=AUTH)).text
            assert 'id="promptSelect"' in html
            assert 'id="promptSave"' in html
    asyncio.run(run())


def test_method_and_style_library_are_independent_of_uploads(tmp_path):
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=transport,base_url="https://"+HOST) as client:
            defaults=(await client.get("/api/mobile/method",headers=AUTH)).json()
            assert defaults["word_pause"]==.16 and defaults["sentence_pause"]==.35
            method={"rules":"Не виривай слова з контексту.","word_pause":.20,"sentence_pause":.40}
            assert (await client.post("/api/mobile/method",headers=AUTH,json=method)).status_code==403
            assert (await client.post("/api/mobile/method",headers=WRITE,json=method)).json()==method
            body={"name":"Мій бренд","guidance":"Зберігай порядок реплік.","look":{"brand":"My brand","zoom":"dynamic","master":True,"captions":{"color":"#fefefe"}},"strongest_first":True}
            saved=await client.post("/api/mobile/styles",headers=WRITE,json=body)
            assert saved.status_code==200
            style=saved.json()
            assert style["look"]["zoom"]=="dynamic" and style["look"]["master"]
            assert style["look"]["captions"]["color"]=="#fefefe"
            assert (await client.post("/api/mobile/styles",headers=WRITE,json=body)).status_code==409
            assert (await client.get("/api/mobile/state",headers=AUTH)).json()["stage"]=="empty"
        again=mobile.create_app(OWNER,HOST,tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=again,client=("127.0.0.1",50000)),base_url="https://"+HOST) as client:
            assert (await client.get("/api/mobile/method",headers=AUTH)).json()==method
            assert style in (await client.get("/api/mobile/styles",headers=AUTH)).json()
    asyncio.run(run())


def test_method_and_style_change_real_ranking_and_cut_geometry():
    import json
    from marketing_ai_semantic_cut_v1 import PlanRequest, passage_ranges
    body=PlanRequest(asset_id="a"*32,revision=0,goal="Моє завдання",target_seconds=10,
                     words=[{"text":"Перша","start":.1,"end":1.6},
                            {"text":"репліка","start":2.1,"end":4.3}])
    seen=[]
    def ranker(provider,goal,batch):
        seen.append(goal)
        return json.dumps({"scores":[{"id":r["id"],"score":9} for r in batch]})
    method=mobile.Method(rules="Мої постійні правила",word_pause=.16,sentence_pause=.35)
    style={"guidance":"Мій стиль відбору"}
    plan=mobile.plan_with_rules(body,5,method,style,[],ranker)
    assert all(x in seen[0] for x in ("Мої постійні правила","Мій стиль відбору","Моє завдання"))
    assert len(plan["passages"][0]["ranges"])==2
    from marketing_ai_semantic_cut_v1 import candidates
    candidate=candidates(body.words,5)[0]
    assert len(passage_ranges(candidate,True))==1  # desktop legacy threshold remains intact
    assert len(passage_ranges(candidate,True,pause_targets=(.16,.35)))==2
