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
    assert mobile.Settings().mode == "deepseek"
    assert mobile.auto_settings().mode == "deepseek"
    for legacy in ("local", "hybrid", "deepseek"):
        assert mobile.Settings(mode=legacy).mode == "deepseek"
    assert mobile.Proofread(text="Текст",provider="local").provider == "deepseek"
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


def test_mobile_fragment_reorder_and_text_correction_reach_new_cut(tmp_path, monkeypatch):
    from fastapi import HTTPException
    import marketing_ai_semantic_cut_v1 as semantic
    import marketing_ai_video_v1 as video
    first={"id":1,"text":"помилка","score":8,"keep":True,
           "ranges":[{"start_frame":0,"end_frame":60}],
           "original_text":"помилка","text_ranges":[{"start_frame":0,"end_frame":60}]}
    second={"id":2,"text":"друга репліка","score":7,"keep":True,
            "ranges":[{"start_frame":90,"end_frame":150}],
            "original_text":"друга репліка","text_ranges":[{"start_frame":90,"end_frame":150}]}
    state={"source_duration":5.0,"cut":"cut-"+"a"*32+".mp4",
           "passages":[first,second],"settings":{"asr_mode":"turbo"}}
    body=mobile.Edit(passages=[second,dict(first,text="правильне слово",original_text="wrong anchor")],
                     expected_cut=state["cut"])
    edited=mobile.edited_passages(body,state)
    assert [p["id"] for p in edited]==[2,1]
    assert edited[1]["original_text"]=="помилка"
    def cut(source,target,ranges,duration,audio,**kwargs):
        assert [(r.start_frame,r.end_frame) for r in ranges]==[(90,150),(0,60)]
        assert [(a.start_frame,a.position_frame) for a in audio]==[(90,0),(0,60)]
        target.write_bytes(b"new cut")
        return [{"source_start_frame":90,"source_end_frame":150,"output_start_frame":0,"output_end_frame":60},
                {"source_start_frame":0,"source_end_frame":60,"output_start_frame":60,"output_end_frame":120}]
    def transcribe(path, mode):
        return dict(duration=4.0,**video.words_to_plan([
            {"word":"друга репліка","start":.2,"end":.9,"probability":.9},
            {"word":"помилка","start":2.2,"end":2.8,"probability":.9}],4.0))
    monkeypatch.setattr(semantic,"cut_file",cut)
    monkeypatch.setattr(video,"analyze_file",transcribe)
    mobile.make_cut(tmp_path,state,edited)
    assert [p["id"] for p in state["passages"]]==[2,1]
    assert state["correction_report"]["applied"]==[1]
    assert "правильне слово" in " ".join(c["text"] for c in state["captions"])
    assert state["time_map"][0]["source_start_frame"]==90
    with pytest.raises(HTTPException) as stale:
        mobile.edited_passages(body,state)
    assert stale.value.status_code==409
    with pytest.raises(HTTPException) as duplicate:
        mobile.edited_passages(mobile.Edit(passages=[first,first]),state)
    assert duplicate.value.status_code==422


def test_state_rechecks_after_worker_completion_between_read_and_lock(tmp_path, monkeypatch):
    import json
    key="a"*32
    folder=tmp_path/key
    folder.mkdir()
    (tmp_path/"current.json").write_text(json.dumps({"id":key}))
    state_path=folder/"state.json"
    ready={"id":key,"stage":"ready","source_duration":12.0}
    state_path.write_text(json.dumps(ready))
    app=mobile.create_app(OWNER,HOST,tmp_path)
    original=Path.read_text
    reads=[]
    def stale_once(path,*args,**kwargs):
        if path==state_path:
            reads.append(path)
            if len(reads)==1:
                return json.dumps({"id":key,"stage":"normalize"})
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,"read_text",stale_once)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000)),base_url="https://"+HOST) as client:
            response=await client.get("/api/mobile/state",headers=AUTH)
            assert response.json()==ready
            assert len(reads)==2
            state_path.write_text(json.dumps({"id":key,"stage":"normalize"}))
            interrupted=await client.get("/api/mobile/state",headers=AUTH)
            assert interrupted.json()["stage"]=="error"
    asyncio.run(run())


def test_builtin_presets_are_embedded_and_custom_presets_survive(tmp_path):
    import json
    import re
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=transport,base_url="https://"+HOST) as client:
            page=(await client.get("/",headers=AUTH)).text
            match=re.search(r'<script id="builtinPresets" type="application/json">(.*?)</script>',page,re.S)
            assert match
            builtins=json.loads(match[1])
            assert {p["id"] for p in builtins["prompts"]}>={"reels","expert","sales","natural","gladkova-reels"}
            assert {s["id"] for s in builtins["styles"]}>={"reels-dynamic","expert-natural","gladkova-reels-v1"}
            guide=next(s for s in builtins["styles"] if s["id"]=="gladkova-reels-v1")
            assert guide["look"]["word_highlight"] and guide["look"]["graphics"]
            assert guide["look"]["master"] and guide["look"]["sound_effects"]
            assert guide["look"]["rhythm_seconds"]==2
            assert guide["strongest_first"] and guide["tighten"]
            assert "split_screen" in guide["look"]["techniques"]
            prompt=await client.post("/api/mobile/prompts",headers=WRITE,json={"name":"My own prompt","text":"Keep the context."})
            style=await client.post("/api/mobile/styles",headers=WRITE,json={"name":"My own style","look":{"brand":"My brand"}})
            assert prompt.status_code==200,prompt.text
            assert style.status_code==200,style.text
        again=mobile.create_app(OWNER,HOST,tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=again,client=("127.0.0.1",50000)),base_url="https://"+HOST) as client:
            assert (await client.get("/api/mobile/prompts",headers=AUTH)).json()==builtins["prompts"]+[prompt.json()]
            assert (await client.get("/api/mobile/styles",headers=AUTH)).json()==builtins["styles"]+[style.json()]
    asyncio.run(run())


def test_deleted_fragment_removed_from_video_audio_and_subtitles(tmp_path, monkeypatch):
    import marketing_ai_semantic_cut_v1 as semantic
    import marketing_ai_video_v1 as video
    source=tmp_path/"source.mp4"
    source.write_bytes(b"immutable source")
    first={"id":1,"text":"залишити","score":8,"keep":True,
           "ranges":[{"start_frame":0,"end_frame":120}]}
    second={"id":2,"text":"видалити","score":7,"keep":True,
            "ranges":[{"start_frame":120,"end_frame":240}]}
    state={"source_duration":8.0,"cut":"cut-"+"a"*32+".mp4",
           "passages":[first,second],"settings":{"asr_mode":"turbo"}}
    body=mobile.Edit(passages=[first],expected_cut=state["cut"])
    edited=mobile.edited_passages(body,state)
    assert [p["id"] for p in edited]==[1]
    def cut(source,target,ranges,duration,audio,**kwargs):
        assert [(r.start_frame,r.end_frame) for r in ranges]==[(0,120)]
        assert [(r.start_frame,r.end_frame,r.position_frame) for r in audio]==[(0,120,0)]
        target.write_bytes(b"new cut")
        return [{"source_start_frame":0,"source_end_frame":120,
                 "output_start_frame":0,"output_end_frame":120}]
    def transcribe(path, mode):
        return dict(duration=4.0,**video.words_to_plan([
            {"word":"залишити","start":.2,"end":.9,"probability":.9}],4.0))
    monkeypatch.setattr(semantic,"cut_file",cut)
    monkeypatch.setattr(video,"analyze_file",transcribe)
    mobile.make_cut(tmp_path,state,edited)
    assert [p["id"] for p in state["passages"]]==[1]
    assert state["duration"]==4.0
    assert all("видалити" not in cue["text"] for cue in state["captions"])
    assert source.read_bytes()==b"immutable source"


def test_signature_is_opt_in_and_graphic_palette_is_independent():
    from PIL import Image
    from mobile_video_editorial_v1 import draw_event
    from mobile_video_vision_v1 import draw_tracking_label
    image=Image.new("RGB",(540,960),"#404040")
    off=mobile.Look(brand="Account",brand_background="#ff0000",
                    accent_background="#0000ff",accent_color="#ffffff",accent_opacity=1)
    assert mobile.draw_optional_signature(image,off) is image
    on=off.model_copy(update={"brand_enabled":True})
    signature=mobile.draw_optional_signature(image,on)
    assert signature.getpixel((10,500))==image.getpixel((10,500))
    assert signature.tobytes()!=image.tobytes()
    event={"kind":"hook","text":"TEST","start_frame":0,"end_frame":90,"technique":"ui_card"}
    other=off.model_copy(update={"brand_background":"#00ff00","brand_enabled":True,
                                 "brand_color":"#ffff00"})
    assert draw_event(image,event,.5,off).tobytes()==draw_event(image,event,.5,other).tobytes()
    assert draw_tracking_label(image,(.25,.25,.25,.25),"TEST",off).tobytes()==draw_tracking_label(image,(.25,.25,.25,.25),"TEST",other).tobytes()
    assert draw_event(image,None,.5,on) is image
    changed=off.model_copy(update={"accent_background":"#00ff00"})
    assert draw_event(image,event,.5,off).tobytes()!=draw_event(image,event,.5,changed).tobytes()


def test_legacy_style_palette_migrates_without_enabling_signature(tmp_path):
    import json
    from pathlib import Path
    app=mobile.create_app(OWNER,HOST,tmp_path)
    path=tmp_path/"styles.json"
    old=[{"id":"a"*32,"name":"Old style","guidance":"","tighten":True,
          "strongest_first":False,"look":{"brand":"Old label","brand_background":"#123456",
                                              "captions":{"font_family":"serif"}}}]
    path.write_text(json.dumps(old))
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000)),base_url="https://"+HOST) as client:
            response=await client.get("/api/mobile/styles",headers=AUTH)
            assert response.status_code==200,response.text
            restored=next(p["look"] for p in response.json() if p["id"]=="a"*32)
            assert restored["accent_background"]=="#123456"
            assert restored["accent_font_family"]=="serif"
            assert restored["brand"]=="Old label"
            assert restored["brand_enabled"] is False
    asyncio.run(run())
    assert json.loads(path.read_text())==old

def test_automatic_mobile_director_defaults_and_pipeline(tmp_path,monkeypatch):
    import mobile_scene_director_v1 as scenes
    calls=[]
    def normalize(original,target):
        target.write_bytes(b"source")
        return 12.
    def analyze(folder,state,settings):
        calls.append("cut")
        assert settings.mode=="deepseek"
        assert settings.style_id==mobile.AUTO_STYLE_ID
        assert settings.goal==mobile.DEFAULT_PROMPTS[0]["text"]
        assert settings.strongest_first and settings.tighten
        state.update(cut="cut.mp4",duration=5.,settings=settings.model_dump(),
                     passages=[],captions=[],words=[],time_map=[],provider="local")
    def prepare(folder,state,body,**kwargs):
        calls.append("storyboard")
        assert body.look.graphics and body.look.sound_effects and body.look.master
        assert body.look.word_highlight and not body.look.brand_enabled
        return scenes.plan_key(state,body),{"events":[{"kind":"hook"}]}
    def render(folder,state,body,preview=False,**kwargs):
        calls.append("preview" if preview else "export")
        assert state["director_plan_key"]==scenes.plan_key(state,body)
        if preview:
            (folder/"preview.mp4").write_bytes(b"preview")
            state.update(preview="preview.mp4",director_preview_key=state["director_plan_key"])
        else:
            state.update(exported="export.mp4")
    monkeypatch.setattr(mobile,"normalize_source",normalize)
    monkeypatch.setattr(mobile,"analyze_project",analyze)
    monkeypatch.setattr(scenes,"prepare_storyboard",prepare)
    monkeypatch.setattr(mobile,"export_project",render)
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=transport,base_url="https://"+HOST) as c:
            async def ready():
                for _ in range(100):
                    data=(await c.get("/api/mobile/state",headers=AUTH)).json()
                    if data["stage"]=="ready":return data
                    assert data["stage"]!="error",data
                    await asyncio.sleep(.02)
                pytest.fail("job did not complete")
            assert (await c.post("/api/mobile/upload",headers=WRITE,content=b"video")).status_code==200
            await ready()
            assert (await c.post("/api/mobile/auto-analyze",headers=WRITE,json={})).status_code==200
            cut=await ready()
            assert calls==["cut","storyboard","preview"] and cut["director_plan_key"] and cut["preview"]
            body=cut["preview_request"]
            response=await c.post("/api/mobile/auto-preview",headers=WRITE,json=body)
            assert response.status_code==200 and response.json()["reused"]
            assert calls==["cut","storyboard","preview"]
            moved={**body,"manual_text":{**body["manual_text"],"x":.7}}
            assert (await c.post("/api/mobile/export",headers=WRITE,json=moved)).status_code==422
            assert (await c.post("/api/mobile/auto-preview",headers=WRITE,json=moved)).status_code==200
            await ready()
            assert calls==["cut","storyboard","preview","preview"]
            styled={**moved,"look":{**moved["look"],"word_highlight":False,
                    "captions":{**moved["look"]["captions"],"x":.65,"position":.40,
                                "color":"#f8e71c","font_family":"serif","size":36}}}
            assert (await c.post("/api/mobile/auto-preview",headers=WRITE,json=styled)).status_code==200
            current=await ready()
            assert calls==["cut","storyboard","preview","preview","preview"]
            assert current["preview_request"]["look"]["captions"]["x"]==.65
            hidden={**styled,"manual_text":{**styled["manual_text"],"enabled":False}}
            assert (await c.post("/api/mobile/auto-preview",headers=WRITE,json=hidden)).status_code==200
            current=await ready()
            assert current["preview_request"]["manual_text"]["enabled"] is False
            assert calls==["cut","storyboard","preview","preview","preview","preview"]
            assert (await c.post("/api/mobile/export",headers=WRITE,json=moved)).status_code==422
            changed=dict(body,scene_notes="Уточнення сцени")
            assert (await c.post("/api/mobile/auto-preview",headers=WRITE,json=changed)).status_code==200
            await ready()
            assert calls[-2:]==["storyboard","preview"]
            assert (await c.post("/api/mobile/export",headers=WRITE,json=changed)).status_code==200
            await ready()
            assert calls[-1]=="export"
    asyncio.run(run())

def test_quick_profiles_have_real_look_parameters():
    styles={p["id"]:p for p in mobile.default_styles()}
    assert len(styles)>=8
    for key in ("cinematic-story","expert-visual","premium-minimal","fast-social","calm-emotional"):
        look=mobile.Look.model_validate(styles[key]["look"])
        assert look.graphics and look.master and look.techniques
        assert not look.brand_enabled
    assert styles["fast-social"]["look"]["rhythm_seconds"]<styles["cinematic-story"]["look"]["rhythm_seconds"]
    assert styles["calm-emotional"]["tighten"] is False
    assert len(mobile.QUICK_TOPICS)==8
    assert all(len(p["text"]+" "+mobile.DEFAULT_PROMPTS[0]["text"])<=1200 for p in mobile.QUICK_TOPICS)
    for p in mobile.QUICK_PALETTES:
        mobile.Look(accent_color=p["text"],accent_background=p["bg"],accent_outline_color=p["outline"],
                    accent_font_family=p["font"],captions=mobile.CaptionStyle(color=p["caption"],background=p["caption_bg"],font_family=p["font"]))


def test_silent_video_requests_title_without_repeating_whisper(tmp_path,monkeypatch):
    import marketing_ai_video_v1 as asr
    calls=[]
    def silent(*args):
        calls.append("whisper")
        raise ValueError("no_spoken_words")
    monkeypatch.setattr(asr,"analyze_file",silent)
    (tmp_path/"source.mp4").write_bytes(b"original")
    state={"source_duration":7.7}
    mobile.analyze_project(tmp_path,state,mobile.Settings())
    assert state["needs_text"] and state["silent_source"] and not state.get("cut")
    state["manual_text"]=mobile.ManualText(text="Власний заголовок",x=.7,y=.4).model_dump()
    mobile.analyze_project(tmp_path,state,mobile.Settings())
    assert not state["needs_text"] and not state["words"] and not state["captions"]
    assert calls==["whisper"] and state["duration"]==7.7
    assert (tmp_path/state["cut"]).read_bytes()==b"original"
    assert state["time_map"][0]["output_end_frame"]==231


def test_preview_button_does_not_call_backend_and_review_fields_exist():
    js=(SERVER/"static/js/mobile-video-v1.js").read_text()
    html=(SERVER/"static/mobile-video.html").read_text()
    playback=js.split('$("renderPreview").onclick=()=>{',1)[1].split("\n};",1)[0]
    assert "v.play()" in playback and "operation(" not in playback and "fetch(" not in playback
    for field in ("reviewDialog","manualText","manualEnabled","removeTitle","clearTitle","manualX","manualY","reviewNotes","reviewStyle","reviewTopic"):
        assert 'id="'+field+'"' in html


def test_gallery_save_uses_native_share_and_keeps_download():
    js=(SERVER/"static/js/mobile-video-v1.js").read_text()
    html=(SERVER/"static/mobile-video.html").read_text()
    assert 'id="saveGallery"' in html and 'id="download"' in html
    handler=js.split('$("saveGallery").onclick=async()=>{',1)[1].split('\n};',1)[0]
    assert "navigator.share({files:[galleryFile]})" in handler
    assert "navigator.canShare({files:[file]})" in handler
    assert "fetch(media(state.exported)" in handler
    assert "operation(" not in handler


def test_subtitle_preview_controls_are_independent():
    js=(SERVER/"static/js/mobile-video-v1.js").read_text()
    html=(SERVER/"static/mobile-video.html").read_text()
    for field in ("editSubtitles","reviewCaption","reviewCaptionZone","reviewCapPreset",
                  "reviewCapColor","reviewCapBg","reviewCapX","reviewCapY","reviewCapSize"):
        assert 'id="'+field+'"' in html
    assert '$("editSubtitles").onclick=()=>openReview(true)' in js
    branch=js.split('classList.contains("subtitle-mode")',1)[1].split("const title=reviewText()",1)[0]
    assert 'operation("auto-preview",directorBody())' in branch
    assert "startMontage()" not in branch


def test_mobile_scene_editor_controls_and_private_artwork(tmp_path):
    js=(SERVER/"static/js/mobile-video-v1.js").read_text()
    html=(SERVER/"static/mobile-video.html").read_text()
    for field in ("editEffects","sceneDialog","sceneSelect","sceneCanvas","sceneArt",
                  "sceneBox","sceneX","sceneY","sceneScale","sceneOpacity","sceneStart",
                  "sceneEnd","sceneEnabled","sceneApply","sceneReset",
                  "sceneTitleExample","sceneCaptionExample","sceneSignatureExample",
                  "scenePlayhead","sceneStartSlider","sceneEndSlider","sceneEnter","sceneExit",
                  "sceneTextSize","sceneTextFont"):
        assert 'id="'+field+'"' in html
    assert 'bindLayerDrag("sceneBox"' in js
    assert 'Object.entries(textLayerNodes))bindLayerDrag(node,()=>id)' in js
    assert "n.setPointerCapture(e.pointerId)" in js
    assert '$("sceneEnter").oninput' in js and '$("sceneExit").oninput' in js
    handler=js.split('$("sceneApply").onclick=()=>{',1)[1].split("\n};",1)[0]
    assert 'operation("auto-preview",directorBody())' in handler and "startMontage()" not in handler
    project="a"*32
    name="preview-"+"b"*32+"-scene-0000.png"
    (tmp_path/project).mkdir()
    (tmp_path/project/name).write_bytes(b"test-artwork")
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=transport,base_url="https://"+HOST) as c:
            url="/scene-image/"+project+"/"+name
            assert (await c.get(url)).status_code==403
            response=await c.get(url,headers=AUTH)
            assert response.status_code==200 and response.content==b"test-artwork"
            assert response.headers["content-type"]=="image/png"
            assert (await c.get("/scene-image/"+project+"/state.json",headers=AUTH)).status_code==404
    asyncio.run(run())


def test_fullscreen_editor_keeps_live_layers_and_restores_dialog():
    import shutil
    import subprocess
    js=(SERVER/"static/js/mobile-video-v1.js").read_text()
    html=(SERVER/"static/mobile-video.html").read_text()
    for prefix in ("scene","review"):
        for suffix in ("Fullscreen","PreviewStage","Canvas"):
            assert 'id="'+prefix+suffix+'"' in html
        assert 'installExpandedPreview($("'+prefix+'Dialog")' in js
    assert "height:100dvh" in html and "56.25cqh" in html
    assert "env(safe-area-inset-bottom)" in html
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    helper="function installExpandedPreview"+js.split("function installExpandedPreview",1)[1].split('installExpandedPreview($("sceneDialog")',1)[0]
    script="""
const assert=require('node:assert/strict');
const window={addEventListener(){},visualViewport:{addEventListener(){}}};
const requestAnimationFrame=f=>f();
let repaintCount=0,focusCount=0;
function element(){
 const listeners={},classes=new Set();
 return {open:true,scrollTop:213,listeners,
 classList:{contains:k=>classes.has(k),toggle:(k,v)=>v?classes.add(k):classes.delete(k)},
 addEventListener:(k,f)=>listeners[k]=f,
 setAttribute(k,v){this[k]=v;},focus(){focusCount++;}};
}
"""+helper+"""
const dialog=element(),button=element(),canvas=element();
const draft={x:.25,y:.75,frame:98};canvas.draft=draft;
installExpandedPreview(dialog,button,canvas,()=>repaintCount++);
button.listeners.click();
assert(dialog.classList.contains('editor-expanded')&&dialog.scrollTop===0);
assert(button['aria-pressed']==='true'&&canvas.draft===draft);
button.listeners.click();
assert(!dialog.classList.contains('editor-expanded')&&dialog.scrollTop===213);
assert(button['aria-pressed']==='false'&&canvas.draft===draft);
button.listeners.click();
let prevented=false;
dialog.listeners.cancel({preventDefault(){prevented=true;}});
assert(prevented&&dialog.open&&!dialog.classList.contains('editor-expanded'));
button.listeners.click();dialog.open=false;dialog.listeners.close();
assert(!dialog.classList.contains('editor-expanded')&&button['aria-pressed']==='false');
assert(repaintCount>=5&&focusCount>=5);
"""
    subprocess.run(["node","-e",script],check=True,capture_output=True,text=True)
