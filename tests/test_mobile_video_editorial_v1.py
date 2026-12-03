import asyncio
import sys
import shutil
import subprocess
import wave
from array import array
from pathlib import Path

import httpx
import pytest

SERVER=Path(__file__).resolve().parents[1]/"server"
sys.path.insert(0,str(SERVER))
import mobile_video_standalone_v1 as mobile
import mobile_video_editorial_v1 as editorial
from marketing_ai_video_v1 import CaptionCue

OWNER="editor@example.test"
HOST="mac-pro.tailtest.ts.net"
AUTH={"Tailscale-User-Login":OWNER}
WRITE={**AUTH,"X-Mobile-Editor":"1","Origin":"https://"+HOST}


def test_reference_profile_and_feedback_survive_restart(tmp_path,monkeypatch):
    def measure(path,mode):
        assert path.read_bytes()==b"reference"
        return dict(duration=30,detected_changes=10,median_scene_seconds=2.4,
                    words_per_minute=170,speech_fraction=.93,lufs=-14.2,peak_dbtp=-1.3)
    monkeypatch.setattr(editorial,"reference_metrics",measure)
    async def run():
        app=mobile.create_app(OWNER,HOST,tmp_path)
        tr=httpx.ASGITransport(app=app,client=("127.0.0.1",50000))
        async with httpx.AsyncClient(transport=tr,base_url="https://"+HOST) as c:
            assert (await c.get("/api/mobile/references")).status_code==403
            r=await c.post("/api/mobile/references?name=example",headers=WRITE,content=b"reference")
            assert r.status_code==200,r.text
            ref=r.json()
            body={"name":"Measured style","reference_ids":[ref["id"]],"look":{"brand":"My brand","brand_background":"#681f39"}}
            r=await c.post("/api/mobile/reference-style",headers=WRITE,json=body)
            assert r.status_code==200,r.text
            style=r.json()
            assert style["measurements"]["words_per_minute"]==170
            assert style["look"]["brand_background"]=="#681f39"
            assert style["look"]["rhythm_seconds"]==2.4
            assert style["look"]["word_highlight"] is True
            r=await c.post("/api/mobile/styles/"+style["id"],headers=WRITE,json={"name":"Measured style","look":{"brand":"Updated"}})
            assert r.status_code==200,r.text
            assert r.json()["reference_ids"]==[ref["id"]]
            assert (await c.post("/api/mobile/method/remember",headers=WRITE,json={"rule":"Keep the context"})).status_code==200
        again=mobile.create_app(OWNER,HOST,tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=again,client=("127.0.0.1",50000)),base_url="https://"+HOST) as c:
            assert "Keep the context" in (await c.get("/api/mobile/method",headers=AUTH)).json()["rules"]
            styles=(await c.get("/api/mobile/styles",headers=AUTH)).json()
            assert next(p for p in styles if p["id"]==style["id"])["look"]["brand"]=="Updated"
    asyncio.run(run())


def test_storyboard_uses_observed_words_and_rhythm():
    words=[{"text":"Початок","start":.1,"end":.5},
           {"text":"123","start":3.4,"end":3.8},
           {"text":"результат","start":6.2,"end":6.7}]
    cues=[CaptionCue(**w) for w in words]
    mapping=[{"output_start_frame":0,"output_end_frame":240}]
    events=editorial.storyboard(words,cues,mapping,8,2.5)
    assert [e["kind"] for e in events]==["hook","card","accent"]
    assert events[1]["start_frame"]==102
    assert all(0<=e["start_frame"]<e["end_frame"]<=240 for e in events)
    scenes=editorial.rhythm_scenes(mapping,"dynamic",2.0)
    assert len(scenes)==4 and scenes[-1]["end_frame"]==240
    assert all(a["end_frame"]==b["start_frame"] for a,b in zip(scenes,scenes[1:]))
    edited=[CaptionCue(start=.1,end=.5,text="Початок"),CaptionCue(start=3.4,end=3.8,text="інше")]
    assert not any(e["text"]=="123" for e in editorial.storyboard(words,edited,mapping,8))


def test_sound_selection_has_real_file_credits_and_peak_alignment(tmp_path):
    key="a"*32
    (tmp_path/(key+".wav")).write_bytes(b"recording")
    s={"id":key,"kind":"whoosh","name":"Real recording","license":"CC BY","author":"Artist",
       "url":"https://example.test/recording","duration":.8,"peak_time":.3,"peak":.7}
    events=[{"sound":"whoosh","start_frame":60},{"sound":"pop","start_frame":120}]
    tracks,credits,missing=editorial.sound_tracks(events,[s],tmp_path,5)
    assert len(tracks)==1 and credits==[s] and missing==["pop"]
    assert tracks[0]["offset"]==pytest.approx(1.7)
    assert tracks[0]["path"].is_file()


def _backplate_bands(frame):
    """Recover backplate row extents despite foreground glyphs and H.264 noise.

    Text removes background-coloured pixels in the middle of a row, not
    the left/right padding. Count the horizontal span rather than requiring
    a large number of blue pixels in every row. Do not join distant runs:
    two overlapping/touching backplates must still fail the separation check.
    """
    import numpy as np
    bg=(frame[:,:,0]>8)&(frame[:,:,0]<40)&(frame[:,:,1]>24)&(frame[:,:,1]<65)&(frame[:,:,2]>48)&(frame[:,:,2]<100)
    rows=[]
    for y,row in enumerate(bg):
        xs=np.flatnonzero(row)
        if len(xs)>=4 and xs[-1]-xs[0]>=35:
            rows.append(y)
    rows=np.asarray(rows,dtype=int)
    if not len(rows):
        return []
    # Tolerate a single missing scanline from antialiasing/codec rounding,
    # never bridge the actual minimum clearance between text blocks.
    bands=np.split(rows,np.flatnonzero(np.diff(rows)>2)+1)
    return [(int(b[0]),int(b[-1])) for b in bands if len(b)>=8]


def _assert_separate_backplates(frame, caption_center):
    bands=_backplate_bands(frame)
    assert len(bands)==2, f"expected two independent text backplates, found {bands}"
    assert bands[0][1]+5<bands[1][0], f"text backplates too close: {bands}"
    assert sum(a<=caption_center<=b for a,b in bands)==1, f"subtitle not at selected position: {bands}"
    return bands


def test_backplate_detection_handles_text_holes_without_accepting_overlap():
    import numpy as np
    frame=np.zeros((160,240,3),dtype=np.uint8)
    blue=(21,43,73)
    frame[20:53,60:180]=blue
    frame[80:113,60:180]=blue
    # Foreground glyphs remove most blue pixels, but not side padding.
    frame[29:44,65:175]=(0,255,204)
    frame[89:104,65:175]=(0,255,204)
    assert _assert_separate_backplates(frame,96)==[(20,52),(80,112)]
    # Genuine collision/occlusion produces one band and must fail.
    frame[52:81,60:180]=blue
    with pytest.raises(AssertionError,match="two independent"):
        _assert_separate_backplates(frame,96)
    # Adjacent blocks without adequate clearance also fail.
    frame[:]=0
    frame[20:53,60:180]=blue
    frame[56:89,60:180]=blue
    with pytest.raises(AssertionError,match="too close"):
        _assert_separate_backplates(frame,72)


def test_real_mp4_preview_and_export_with_graphics(tmp_path,monkeypatch):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg and ffprobe required")
    source=tmp_path/"cut.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=180x320:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","1.2",
                    "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    state={"cut":source.name,"duration":1.2,"words":[{"text":"Тест","start":.1,"end":.5},{"text":"відео","start":.5,"end":.9}],
           "time_map":[{"output_start_frame":0,"output_end_frame":36}]}
    body=mobile.Export(look=mobile.Look(graphics=True,word_highlight=True,brand="Brand",
                       captions=mobile.CaptionStyle(color="#00ffcc",background="#152b49",opacity=1)),
                       captions=[CaptionCue(start=.1,end=.9,text="Тест відео")],
                       manual_text=mobile.ManualText(text="Заголовок",x=.5,y=.76,size=22))
    from mobile_scene_director_v1 import prepare_storyboard
    import mobile_scene_director_v1 as director
    state["provider"]="local"
    def mock_llm(provider,system,payload,**kwargs):
        if "windows" in payload:
            return {"events":[{"window_id":w["window_id"],"word_index":w["words"][0]["id"],
                "end_word_index":w["words"][-1]["id"],"kind":"hook" if w["is_hook"] else "accent",
                "technique":"ui_card","concept":"A labelled explanatory graphic revealing the first word",
                "animation_plan":{"source_phrase":" ".join(x["text"] for x in w["words"]),
                    "visual":"A contrasting panel with the selected first word as a label",
                    "enter":"Reveal the panel at the first spoken word","motion":"Animate panel opacity with the entry clock",
                    "exit":"Fade out the graphic as the phrase ends","reason":"Make the test video phrase explicit with its spoken keyword"},
                "sound":None,"sound_query":None,"transition":"hard_cut"} for w in payload["windows"]]}
        return {"jsx":'<svg width={400} height={180} style={{position:"absolute",left:950,top:1500,opacity:enter}}><rect x={0} y={0} width={400} height={180} fill="#ff00ff"/><text x={200} y={105} textAnchor="middle" fontSize={42} fill={background}>{word1}</text></svg>'}
    monkeypatch.setattr(director,"ask_json",mock_llm)
    key,plan=prepare_storyboard(tmp_path,state,body)
    state["director_plan_key"]=key
    mobile.export_project(tmp_path,state,body,preview=True)
    assert state["preview_qa"]["generated_scenes"]==1
    assert state["preview_qa"]["infographic_scenes"]==1
    assert state["preview_qa"]["scene_layout"]["placed_scenes"]==1
    assert (tmp_path/"director"/key/"scenes"/"scene-0000.jsx").is_file()
    assert (tmp_path/state["preview"]).is_file()
    assert state["preview_qa"]["engine"]=="remotion"
    assert (state["preview_qa"]["width"],state["preview_qa"]["height"])==(540,960)
    # Check an actual encoded frame: the deliberately off-screen graphic
    # must be visible, uncut, and outside the subtitle band.
    import numpy as np
    raw=subprocess.check_output(["ffmpeg","-v","error","-ss","0.4","-i",
        str(tmp_path/state["preview"]),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
    frame=np.frombuffer(raw,dtype=np.uint8).reshape((960,540,3))
    # The AI requested magenta, but the shared theme requires cyan.
    magenta=(frame[:,:,0]>150)&(frame[:,:,2]>150)&(frame[:,:,1]<80)
    assert magenta.sum()<10, "a competing AI palette leaked through"
    cyan=(frame[:,:,0]<65)&(frame[:,:,1]>150)&(frame[:,:,2]>120)
    wide_rows=cyan.sum(axis=1)>145
    ys,xs=np.where(cyan&wide_rows[:,None])
    assert len(xs)>2000, "AI graphic was not actually painted in the shared palette"
    assert xs.min()>=30 and xs.max()<510 and ys.min()>=40 and ys.max()<843
    assert ys.max()<680 or ys.min()>780, "AI graphic overlaps captions"
    assert (xs.max()-xs.min())/(ys.max()-ys.min())==pytest.approx(400/180,rel=.15)
    inside=frame[ys.min()+5:ys.max()-5,xs.min()+5:xs.max()-5]
    label_pixels=(inside[:,:,0]<65)&(inside[:,:,1]<100)&(inside[:,:,2]>35)&(inside[:,:,2]<130)
    assert label_pixels.sum()>20, "Verbatim infographic label missing inside the rendered card"
    # The title was intentionally placed directly on the caption. In the
    # encoded frame their common blue backplates must occupy separate bands.
    bands=_assert_separate_backplates(frame,round(body.look.captions.position*960))
    for top,bottom in bands:
        assert ys.max()<top-5 or ys.min()>bottom+5, f"AI graphic overlaps text band {(top,bottom)}"
    assert state["preview_qa"]["design_system"]=="unified_subtitle_theme_v11"
    # A real transparent editing asset, not a crop containing the video.
    from PIL import Image
    row=state["scene_edit_catalog"][0]
    assert row.get("thumbnail"), f"Scene capture failed: {row.get('thumbnail_warning', 'no warning')}; report: {(tmp_path/state['preview']).with_suffix('.capture.json')}"
    assert row["thumbnail_box"]["w"]>100
    layout=state["preview_qa"]["scene_layout"]["scenes"][0]
    assert layout["thumbnail_method"]=="dual_matte"
    for axis in ("x","y","w","h"):
        assert abs(row["thumbnail_box"][axis]-layout["sample_box"][axis])<20
    with Image.open(tmp_path/row["thumbnail"]) as art:
        assert art.mode=="RGBA"
        assert art.getchannel("A").getextrema()[1]>100
    original_box=state["preview_qa"]["scene_layout"]["scenes"][0]["sample_box"]
    original_source=(tmp_path/"director"/key/"scenes"/"scene-0000.jsx").read_text()
    edited=body.model_copy(deep=True)
    edited.scene_edit_plan=key
    edited.scene_edits={"scene-0000":mobile.SceneEdit(x=.30,y=.24,scale=.65,opacity=.90)}
    assert director.plan_key(state,edited)==key
    monkeypatch.setattr(director,"ask_json",lambda *a,**k:pytest.fail("editing an existing scene must not call AI"))
    mobile.export_project(tmp_path,state,edited,preview=True)
    moved=state["preview_qa"]["scene_layout"]["scenes"][0]["sample_box"]
    assert abs(moved["x"]+moved["w"]/2-.30*1080)<35
    assert abs(moved["y"]+moved["h"]/2-.24*1920)<35
    assert moved["w"]<original_box["w"]*.8
    raw=subprocess.check_output(["ffmpeg","-v","error","-ss","0.4","-i",
        str(tmp_path/state["preview"]),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
    frame=np.frombuffer(raw,dtype=np.uint8).reshape((960,540,3))
    # Assert colour pixels actually exist at the user's new location.
    top=int(moved["y"]/2);left=int(moved["x"]/2)
    region=frame[top:top+int(moved["h"]/2),left:left+int(moved["w"]/2)]
    assert ((region[:,:,0]<65)&(region[:,:,1]>150)&(region[:,:,2]>120)).sum()>1000
    assert (tmp_path/"director"/key/"scenes"/"scene-0000.jsx").read_text()==original_source
    assert state["preview_request"]["scene_edits"]["scene-0000"]["x"]==.30
    mobile.export_project(tmp_path,state,edited)
    assert (tmp_path/state["exported"]).is_file()
    assert state["qa"]["validated"] and state["qa"]["frames"]==36
    assert state["qa"]["engine"]=="remotion"
    assert state["qa"]["graphic_events"]>=1
    assert state["storyboard"][0]["kind"]=="hook"
    assert state["storyboard"][0]["scene_edit"]["x"]==.30
    assert state["qa"]["scene_layout"]["placed_scenes"]==1

def test_folder_reference_evidence_is_style_specific_and_read_only(tmp_path):
    from mobile_reference_library_v1 import inbox_files,file_identity,design_context
    root=tmp_path/"reference-inbox"
    assert inbox_files(root,["common","fast-social"])==[]
    path=root/"fast-social"/"example.mp4"
    path.write_bytes(b"reference video")
    (root/"common"/"note.txt").write_text("not a video")
    assert inbox_files(root,["common","fast-social"])==[("fast-social",path)]
    key=file_identity(path,"fast-social")
    rows=[{"id":key,"group":"fast-social","vision":{"status":"analyzed","design_version":4,
           "events":[{"technique":"ui_card","time":1,"evidence":"Layered comparison with animated divider",
                      "position":"center","appearance":"Layered comparison with two offset panels",
                      "typography":"unknown","motion":"divider moves between samples"}]}}]
    assert not design_context(rows,{"id":"premium-minimal"})
    assert design_context(rows,{"id":"fast-social"})[0]["techniques"][0]["evidence"].startswith("Layered")
    assert path.read_bytes()==b"reference video"
    from mobile_scene_director_v1 import context
    body=mobile.Export(look=mobile.Look(graphics=True),captions=[])
    assert context({"reference_design":design_context(rows,{"id":"fast-social"})},body)["reference_design"][0]["reference_id"]==key


def test_kinetic_text_render_and_hidden_manual_title(tmp_path,monkeypatch):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg and ffprobe required")
    import numpy as np
    import mobile_scene_director_v1 as director
    source=tmp_path/"cut.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=180x320:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","1.2",
                    "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    state={"cut":source.name,"duration":1.2,"words":[{"text":"Тест","start":.1,"end":.5},
           {"text":"відео","start":.5,"end":.9}],"time_map":[{"output_start_frame":0,"output_end_frame":36}]}
    body=mobile.Export(look=mobile.Look(graphics=True,word_highlight=False,techniques=["kinetic_text"],
                       captions=mobile.CaptionStyle(color="#00ffcc",background="#152b49",opacity=1,size=32)),
                       captions=[CaptionCue(start=.1,end=.9,text="Тест відео")],
                       manual_text=mobile.ManualText(text="Зайвий заголовок",enabled=False))
    calls=[]
    def mock_llm(provider,system,payload,**kwargs):
        calls.append("plan" if "windows" in payload else "jsx")
        if "windows" in payload:
            return {"events":[{"window_id":w["window_id"],"word_index":w["words"][0]["id"],
                "end_word_index":w["words"][-1]["id"],"kind":"hook" if w["is_hook"] else "accent",
                "technique":"kinetic_text","concept":"Two large words enter separately and form the spoken phrase",
                "animation_plan":{"source_phrase":" ".join(x["text"] for x in w["words"]),
                    "visual":"Large standalone readable typography without a filled card",
                    "enter":"Reveal the words by movement from below","motion":"Lift the text during the first spoken phrase",
                    "exit":"Fade the phrase before its scene ends","reason":"Emphasize the exact words without inventing a headline"},
                "sound":None,"sound_query":None,"transition":"hard_cut"} for w in payload["windows"]]}
        assert "SPECIAL CAPTION ART CONTRACT" not in system
        assert payload["full_transcript"]=="Тест відео"
        assert payload["event"]["animation_plan"]["source_phrase"]=="Тест відео"
        return {"jsx":'<div style={{position:"absolute",left:180,top:490,fontSize:104,fontWeight:700,color:accent,opacity:enter,transform:"translateY("+((1-enter)*40)+"px)"}}>{text}</div>'}
    monkeypatch.setattr(director,"ask_json",mock_llm)
    key,plan=director.prepare_storyboard(tmp_path,state,body)
    state["director_plan_key"]=key
    shown=body.model_copy(deep=True)
    shown.manual_text.enabled=True
    assert director.plan_key(state,shown)==key
    mobile.export_project(tmp_path,state,body,preview=True)
    assert calls==["plan","jsx"]
    assert state["preview_qa"]["caption_art_scenes"]==0
    assert state["preview_qa"]["kinetic_text_scenes"]==1
    assert state["preview_qa"]["scene_layout"]["placed_scenes"]==1
    assert state["scene_edit_catalog"][0]["thumbnail"]
    assert state["preview_request"]["manual_text"]["enabled"] is False
    raw=subprocess.check_output(["ffmpeg","-v","error","-ss","0.4","-i",
        str(tmp_path/state["preview"]),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
    frame=np.frombuffer(raw,dtype=np.uint8).reshape((960,540,3))
    # Separate actual typography must exist outside the caption lane.
    # No colored box or underline: the mock JSX draws only glyphs.
    center=round(body.look.captions.position*960)
    accent=(frame[:,:,0]<65)&(frame[:,:,1]>100)&(frame[:,:,2]>90)
    graphic=state["preview_qa"]["scene_layout"]["scenes"][0]["sample_box"]
    x,y,w,h=[int(graphic[k]/2) for k in ("x","y","w","h")]
    assert y+h<center-50 or y>center+50
    assert accent[y:y+h,x:x+w].sum()>200
    assert accent[center-50:center+50].sum()>100
    # The same selected kinetic effect is visible with captions turned off.
    hidden=body.model_copy(deep=True)
    hidden.look.captions.enabled=False
    assert director.plan_key(state,hidden)==key
    mobile.export_project(tmp_path,state,hidden,preview=True)
    assert calls==["plan","jsx"]
    assert state["preview_qa"]["kinetic_text_scenes"]==1
    assert state["preview_qa"]["scene_layout"]["placed_scenes"]==1


@pytest.mark.parametrize("style_id",[p["id"] for p in mobile.default_styles()])
def test_each_style_renders_visible_design_even_without_ai_scenes(tmp_path,monkeypatch,style_id):
    """Check pixels, not just style metadata or a generated scene count."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg and ffprobe required")
    import numpy as np
    import mobile_scene_director_v1 as director
    source=tmp_path/"cut.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=180x320:r=30",
        "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","1.2",
        "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    state={"cut":source.name,"duration":1.2,"words":[],
        "time_map":[{"output_start_frame":0,"output_end_frame":36}],
        "settings":{"style_id":style_id}}
    # An explicit opt-out from extra AI graphics must NOT disable core Remotion.
    body=mobile.Export(look=mobile.Look(graphics=False,sound_effects=False,zoom="none",
        captions=mobile.CaptionStyle(color="#00ffcc",background="#152b49",opacity=1,size=32)),
        captions=[CaptionCue(start=.1,end=1.1,text="Тест дизайну")])
    monkeypatch.setattr(director,"ask_json",lambda *a,**k:pytest.fail("core style must not call AI"))
    mobile.export_project(tmp_path,state,body,preview=True)
    qa=state["preview_qa"]
    assert qa["generated_scenes"]==0 and qa["style_caption_cues"]==1
    assert qa["style_design"]==editorial.editorial_profile(style_id)["design"]["kind"]
    assert qa["engine"]=="remotion" and qa["design_system"]=="unified_subtitle_theme_v11"
    def frame_at(t):
        raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(t),"-i",str(tmp_path/state["preview"]),
            "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
        return np.frombuffer(raw,dtype=np.uint8).reshape((960,540,3))
    early,late=frame_at(.1),frame_at(.6)
    center=round(body.look.captions.position*960)
    a=early[center-70:center+70].astype(np.int16)
    b=late[center-70:center+70].astype(np.int16)
    assert np.abs(a-b).sum()>1500, "core animation not visible in encoded frames"
    color=(late[:,:,0]<85)&(late[:,:,1]>100)&(late[:,:,2]>90)
    ys,xs=np.where(color)
    assert len(ys)>100 and ys.min()>center-70 and ys.max()<center+70


def test_dual_matte_recovers_actual_rgba_and_rejects_empty_artwork():
    from PIL import Image
    import numpy as np
    from mobile_remotion_v1 import recover_artwork_alpha
    original=Image.new("RGBA",(64,64))
    original.paste((12,200,80,255),(8,8,24,24))
    original.paste((200,50,100,128),(28,8,48,24))
    original.paste((0,0,0,255),(8,28,24,48))
    original.paste((255,255,255,255),(28,28,48,48))
    black=Image.alpha_composite(Image.new("RGBA",original.size,"black"),original)
    white=Image.alpha_composite(Image.new("RGBA",original.size,"white"),original)
    result=recover_artwork_alpha(black,white)
    assert result.getchannel("A").getextrema()==(0,255)
    assert result.getbbox()==original.getbbox()
    expected=np.asarray(original,dtype=np.int16)
    actual=np.asarray(result,dtype=np.int16)
    assert np.abs(expected-actual).max()<=2
    with pytest.raises(ValueError,match="absent"):
        recover_artwork_alpha(Image.new("RGBA",(64,64),"black"),Image.new("RGBA",(64,64),"white"))
    with pytest.raises(ValueError,match="not opaque"):
        recover_artwork_alpha(Image.new("RGBA",(64,64)),white)
    with pytest.raises(ValueError,match="backgrounds"):
        recover_artwork_alpha(white,black)
