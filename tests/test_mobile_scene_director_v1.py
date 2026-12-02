import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_scene_director_v1 as d

def test_anchor_is_recalculated_from_cut_words_and_not_model_seconds():
    words=[{"text":"Точний","start":.11},{"text":"тригер","start":.6}]
    batch=d.windows_for(words,3,2)
    raw={"events":[{"window_id":0,"word_index":0,"end_word_index":1,"kind":"hook",
        "technique":"kinetic_text","concept":"specific animated comparison","sound":None,
        "sound_query":None,"transition":"hard_cut"}]}
    event=d.checked_events(raw,batch,words,["kinetic_text"],["hard_cut"],90)[0]
    assert event["start_frame"]==4 and event["text"]=="Точний тригер"
    raw["events"][0]["word_index"]=1
    with pytest.raises(ValueError):d.checked_events(raw,batch,words,["kinetic_text"],["hard_cut"],90)

def fixture():
    class Dump:
        def model_dump(self):return {}
    look=SimpleNamespace(accent_color="#ffffff",accent_background="#111111",accent_font_family="sans",accent_size=38,accent_opacity=.8,model_dump=lambda:{})
    return SimpleNamespace(look=look,tracking=Dump(),scene_notes="")

def test_preview_and_final_reuse_actual_source(tmp_path):
    state={"provider":"local","settings":{}}
    event={"kind":"hook","scene_id":"scene-0000","text":"Тест","start_frame":0,"end_frame":90}
    plan={"events":[event]};body=fixture();calls=[]
    def ask(*a,**k):
        assert a[0]=="deepseek"  # old local project must use the cloud provider
        calls.append(1)
        return {"jsx":"<div style={{color:accent}}>{text}</div>"}
    first=d.compile_scenes(tmp_path,plan,state,body,allow_generate=True,ask=ask,validator=lambda x:None)
    second=d.compile_scenes(tmp_path,plan,state,body,allow_generate=False,ask=ask,validator=lambda x:None)
    assert first==second and len(calls)==1
    assert (tmp_path/"scenes"/"scene-0000.jsx").read_text()==first[0]["jsx"]

def test_no_fallback_to_preset_when_llm_does_not_write_code(tmp_path):
    plan={"events":[{"kind":"hook","scene_id":"scene-0000","text":"Тест"}]}
    with pytest.raises(ValueError,match="React-сцену"):
        d.compile_scenes(tmp_path,plan,{"provider":"local"},fixture(),allow_generate=True,
            ask=lambda *a,**k:{"template":"ui_card"},validator=lambda x:None)


def test_semantic_graphics_can_be_omitted_and_reticle_rejected():
    words=[{"text":"Достаток","start":0.0}]
    batch=d.windows_for(words,3,2)
    row={"window_id":0,"word_index":0,"end_word_index":0,"kind":"hook",
         "technique":"none","concept":"Clean footage is clearer",
         "sound":None,"sound_query":None,"transition":"hard_cut"}
    assert d.checked_events({"events":[row]},batch,words,["kinetic_text","none"],["hard_cut"],90)==[]
    row.update(technique="kinetic_text",concept="A crosshair targeting HUD")
    with pytest.raises(ValueError,match="targeting"):
        d.checked_events({"events":[row]},batch,words,["kinetic_text","none"],["hard_cut"],90)


def test_exact_ai_payload_is_retained_locally(tmp_path):
    import json
    call=d.audited_ask(tmp_path,"plan",lambda provider,system,payload,**opts:{"events":[]})
    assert call("deepseek","system",{"goal":"Тема"},tokens=20)=={"events":[]}
    entry=json.loads(next((tmp_path/"ai-requests").glob("plan-*.json")).read_text())
    assert entry["payload"]=={"goal":"Тема"} and entry["response"]=={"events":[]}
    assert entry["provider"]=="deepseek" and entry["options"]["tokens"]==20


def test_invalid_jsx_retry_receives_original_source_and_validation_error(tmp_path):
    plan={"events":[{"kind":"hook","scene_id":"scene-0000","text":"Тест"}]}
    bad="<div style={{top:interpolate(frame)}}>{text}</div>"
    good="<div style={{top:Math.round(600+40*(1-enter))}}>{text}</div>"
    calls=[]
    def ask(provider,system,payload,**kwargs):
        calls.append(payload)
        if len(calls)==1:return {"jsx":bad}
        assert payload["previous_jsx"]==bad
        assert "interpolate" in payload["previous_error"]
        return {"jsx":good}
    def validator(source):
        if source==bad:raise ValueError("call not allowed: interpolate")
    result=d.compile_scenes(tmp_path,plan,{"provider":"deepseek"},fixture(),allow_generate=True,ask=ask,validator=validator)
    assert result[0]["jsx"]==good and len(calls)==2


def test_validator_allows_pure_calls_but_not_arbitrary_javascript():
    import shutil
    root=d.HERE/"mobile_remotion"
    if not shutil.which("node") or not (root/"node_modules/@babel/parser").is_dir():
        pytest.skip("local Remotion Node dependencies not installed")
    d.validate_jsx("<div style={{top:Math.round(600+40*(1-enter)),opacity:Math.min(1,enter)}}>{text.toUpperCase()}</div>")
    for expression in ("fetch(text)","Math.random()","Math['round'](frame)",
                       "text.constructor(text)","Math.max(...text)","Math.round(fetch(text))"):
        with pytest.raises(ValueError):
            d.validate_jsx("<div style={{top:"+expression+"}}>{text}</div>")
    with pytest.raises(ValueError):
        d.validate_jsx("<div>{Math.round(frame)}</div>")


def test_invalid_scene_is_omitted_from_preview_and_final_without_new_ai_calls(tmp_path):
    plan={"events":[{"kind":"hook","scene_id":"scene-0000","text":"Тест","start_frame":0},
                    {"kind":"accent","scene_id":"scene-0001","text":"Зміст","start_frame":90}]}
    bad="<div>{fetch(text)}</div>"
    good="<div style={{color:accent}}>{text}</div>"
    calls=[];skipped=[]
    def ask(provider,system,payload,**kwargs):
        sid=payload["event"]["scene_id"]
        calls.append(sid)
        return {"jsx":bad if sid=="scene-0000" else good}
    def validator(source):
        if source==bad:raise ValueError("call not allowed: fetch")
    first=d.compile_scenes(tmp_path,plan,{},fixture(),allow_generate=True,ask=ask,
                           validator=validator,skipped=skipped)
    assert calls==["scene-0000"]*3+["scene-0001"]
    assert [e["scene_id"] for e in first]==["scene-0001"]
    assert skipped==[{"scene_id":"scene-0000","start_frame":0,"reason":"call not allowed: fetch"}]
    second=d.compile_scenes(tmp_path,plan,{},fixture(),allow_generate=False,ask=ask,
                            validator=validator,skipped=skipped)
    assert first==second and len(calls)==4


def test_old_caption_style_cache_migrates_without_new_ai_calls(tmp_path):
    import json
    from mobile_video_standalone_v1 import Export, Look
    state={"cut":"cut-original.mp4","duration":5.0,"words":[],"time_map":[]}
    original=Export(look=Look(graphics=True),captions=[])
    previous=original.model_dump()
    previous["look"]["captions"].pop("x")
    old_key=d.snapshot_key(d.snapshot(state,original,request=previous,version=4))
    old=tmp_path/"director"/old_key
    (old/"scenes").mkdir(parents=True)
    (old/"scenes"/"scene-0000.jsx").write_text("<div>{text}</div>")
    (old/"storyboard.json").write_text(json.dumps({"key":old_key,"events":[]}))
    skipped=[{"scene_id":"scene-0001","reason":"invalid JSX"}]
    state.update(preview_request=previous,director_plan_key=old_key,
                 director_preview_key=old_key,preview_qa={"skipped_scenes":skipped})
    changed=original.model_copy(deep=True)
    changed.look.captions.x=.70
    changed.look.captions.position=.32
    changed.look.captions.color="#ffcc00"
    changed.look.word_highlight=True
    assert d.plan_key(state,original)==d.plan_key(state,changed)
    key,plan=d.prepare_storyboard(tmp_path,state,changed,
        ask=lambda *a,**k: pytest.fail("unexpected paid AI call"))
    assert key!=old_key
    assert plan["migrated_preview_skipped_scenes"]==skipped
    assert (tmp_path/"director"/key/"scenes"/"scene-0000.jsx").read_text()=="<div>{text}</div>"
    changed.scene_notes="Новий ефект"
    assert d.plan_key(state,changed)!=key


def test_remotion_protected_caption_lane_geometry():
    import shutil
    import subprocess
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    source=(d.HERE/"mobile_remotion"/"src"/"index.jsx").read_text()
    functions="function captionLane"+source.split("function captionLane",1)[1].split("function Caption(",1)[0]
    script=functions+r"""
const assert=require('node:assert/strict');
for(const y of [.12,.16,.50,.76,.86]){
 const look={captions:{enabled:true,position:y,size:50,outline:4}};
 const lane=captionLane(look,[{text:'test'}]);
 const style=graphicLayout(lane,false);
 const match=style.transform.match(/translate\(([^p]+)px,([^p]+)px\) scale\(([^)]+)\)/);
 const top=Number(match[2]),scale=Number(match[3]),bottom=top+1685*scale;
 assert(bottom<=lane.top+1e-6||top>=lane.bottom-1e-6);
 assert(scale>0&&scale<=1);
 assert(graphicLayout(lane,true).maskImage.includes('transparent'));
}
assert.equal(captionLane({captions:{enabled:false}},[{}]),null);
assert.equal(captionLane({captions:{enabled:true}},[]),null);
assert.deepEqual(graphicLayout(null,false),{});
"""
    subprocess.run([node,"-e",script],check=True,capture_output=True,text=True)
