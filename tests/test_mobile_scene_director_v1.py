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


def test_v6_does_not_reuse_old_duplicate_text_plan(tmp_path):
    import json
    from mobile_video_standalone_v1 import Export, Look
    state={"cut":"cut-original.mp4","duration":5.0,"words":[],"time_map":[]}
    original=Export(look=Look(graphics=True),captions=[])
    previous=original.model_dump()
    old_key=d.snapshot_key(d.snapshot(state,original,request=previous,version=5))
    old=tmp_path/"director"/old_key
    (old/"scenes").mkdir(parents=True)
    (old/"scenes"/"scene-0000.jsx").write_text("<div>{text}</div>")
    (old/"storyboard.json").write_text(json.dumps({"key":old_key,"events":[]}))
    state.update(preview_request=previous,director_plan_key=old_key,director_preview_key=old_key)
    changed=original.model_copy(deep=True)
    changed.look.captions.x=.70
    changed.look.captions.position=.32
    changed.look.captions.color="#ffcc00"
    changed.look.word_highlight=True
    assert d.plan_key(state,original)==d.plan_key(state,changed)
    key,plan=d.prepare_storyboard(tmp_path,state,changed,
        ask=lambda *a,**k: pytest.fail("no words, no AI call"))
    assert key!=old_key
    assert not (tmp_path/"director"/key/"scenes"/"scene-0000.jsx").exists()
    assert (old/"scenes"/"scene-0000.jsx").is_file()
    assert plan["events"]==[]
    changed.scene_notes="Новий ефект"
    assert d.plan_key(state,changed)!=key


def test_remotion_measured_bounds_do_not_overlap_or_leave_frame():
    import shutil
    import subprocess
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    source=(d.HERE/"mobile_remotion"/"src"/"index.jsx").read_text()
    functions="const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));\nfunction captionLane"+source.split("function captionLane",1)[1].split("function paintedBounds(",1)[0]
    script=functions+r"""
const assert=require('node:assert/strict');
for(const y of [.12,.16,.50,.76,.86]){
 const lane=captionLane({captions:{enabled:true,position:y,size:50,outline:4}},[{}]);
 for(const bounds of [{x:-380,y:1580,w:1500,h:480},{x:950,y:1400,w:400,h:180},{x:0,y:-80,w:1080,h:2100}]){
  const fit=fitGraphicBounds(bounds,[lane],{x:930,y:1550});
  assert(fit&&fit.s>0&&fit.s<=1);
  assert(fit.x>=64&&fit.x+bounds.w*fit.s<=1016+1e-6);
  assert(fit.y>=84&&fit.y+bounds.h*fit.s<=1685+1e-6);
  assert(fit.y+bounds.h*fit.s<=lane.top-22+1e-6||fit.y>=lane.bottom+22-1e-6);
  assert(Math.abs(bounds.x*fit.s+fit.tx-fit.x)<1e-6);
 }
}
assert.equal(captionLane({captions:{enabled:false}},[{}]),null);
assert.equal(captionLane({captions:{enabled:true}},[]),null);
"""
    subprocess.run([node,"-e",script],check=True,capture_output=True,text=True)


def test_phrase_clock_and_kinetic_text_uses_independent_typography(tmp_path):
    words=[{"text":"Перше","start":.1,"end":.4},{"text":"слово","start":.4,"end":.6}]
    batch=d.windows_for(words,8,2)
    raw={"events":[{"window_id":0,"word_index":0,"end_word_index":1,"kind":"hook",
                  "technique":"kinetic_text","concept":"Emphasize the spoken phrase",
                  "sound":None,"sound_query":None,"transition":"hard_cut"}]}
    event=d.checked_events(raw,batch,words,["kinetic_text"],["hard_cut"],240)[0]
    assert event["start_frame"]==3 and event["spoken_end_frame"]==18 and event["end_frame"]==24
    assert event["text_mode"]=="kinetic_text"
    plan={"events":[event]}
    calls=[]
    source='<div style={{position:"absolute",left:180,top:460,fontSize:104,color:accent,opacity:enter,transform:"scale("+pop+")"}}>{text}</div>'
    def ask(provider,system,payload,**kwargs):
        assert "standalone animated typographic composition" in system
        assert "SPECIAL CAPTION ART CONTRACT" not in system
        calls.append(payload["event"]["scene_id"])
        return {"jsx":source}
    compiled=d.compile_scenes(tmp_path,plan,{},fixture(),allow_generate=True,ask=ask,
                              validator=lambda x:None)
    assert compiled==[{**event,"jsx":source}]
    assert d.compile_scenes(tmp_path,plan,{},fixture(),allow_generate=False,
       ask=lambda *a,**k:pytest.fail("unexpected regeneration"),validator=lambda x:None)==compiled
    assert len(calls)==1


def test_visual_only_validator_rejects_duplicate_transcript():
    import shutil
    if not shutil.which("node") or not (d.HERE/"mobile_remotion"/"node_modules"/"@babel/parser").is_dir():
        pytest.skip("local JSX validator unavailable")
    d.validate_jsx('<svg width={200} height={100}><rect width={100} height={50} fill={accent}/></svg>',visual_only=True)
    with pytest.raises(ValueError,match="visual-only"):
        d.validate_jsx('<div style={{color:accent}}>{text}</div>',visual_only=True)


def test_actual_style_motion_profiles_differ():
    from mobile_video_editorial_v1 import editorial_profile, rhythm_scenes
    mapping=[{"output_start_frame":0,"output_end_frame":240}]
    cinema=rhythm_scenes(mapping,"subtle",3,"cinematic-story")
    social=rhythm_scenes(mapping,"dynamic",1.5,"fast-social")
    assert len(cinema)==1 and len(social)>3
    assert cinema[0]["ramp_frames"]==240
    assert cinema[0]["scale_to"]>cinema[0]["scale_from"]
    assert social[0]["scale_to"]<social[0]["scale_from"]
    assert editorial_profile("cinematic-story")["sound_gap"]>editorial_profile("fast-social")["sound_gap"]


def test_shared_theme_is_render_only_and_compiler_remaps_paints():
    import json
    import shutil
    import subprocess
    from mobile_video_standalone_v1 import Export, Look
    state={"cut":"cut.mp4","duration":5.0,"words":[],"time_map":[]}
    original=Export(look=Look(graphics=True),captions=[])
    styled=original.model_copy(deep=True)
    styled.look.captions.color="#00ffcc"
    styled.look.captions.background="#152b49"
    styled.look.captions.font_family="serif"
    styled.look.captions.opacity=.8
    styled.look.captions.outline=2
    assert d.plan_key(state,original)==d.plan_key(state,styled)
    assert d.brand_tokens(styled.look)["accent"]=="#00ffcc"
    assert d.context(state,styled)["look"]["accent_background"]=="#152b49"
    if not shutil.which("node") or not (d.HERE/"mobile_remotion"/"node_modules"/"@babel/parser").is_dir():
        pytest.skip("local JSX compiler unavailable")
    uri=(d.HERE/"mobile_remotion"/"validate-generated.mjs").as_uri()
    script="import {themedSource,validate} from "+json.dumps(uri)+";"+r"""
import assert from 'node:assert/strict';
const source='<div style={{backgroundColor:"#ff0000",border:"2px solid red",fontFamily:"Comic Sans MS"}}><svg width={100} height={100}><rect width={100} height={100} fill="#ff00ff" stroke="#00ff00"/></svg></div>';
validate(source,true);
const normalized=themedSource(source);
assert(normalized.includes('themePaint(("#ff0000"),"backgroundColor")'));
assert(normalized.includes('themePaint(("#ff00ff"),"fill")'));
assert(normalized.includes('themePaint(("#00ff00"),"stroke")'));
assert(normalized.includes('fontFamily:font'));
assert(normalized.includes('themeBorder(("2px solid red"))'));
"""
    subprocess.run(["node","--input-type=module","-e",script],check=True,capture_output=True,text=True)


def test_all_builtin_styles_have_different_active_remotion_designs():
    import json
    import shutil
    import subprocess
    from mobile_video_standalone_v1 import default_styles
    from mobile_video_editorial_v1 import editorial_profile
    profiles={p["id"]:editorial_profile(p["id"]) for p in default_styles()}
    assert len(profiles)==8
    assert len({p["design"]["kind"] for p in profiles.values()})==8
    assert all(p["look"]["graphics"] for p in default_styles())
    assert all(p["design"]["rise"]>0 and p["design"]["scale"]>0 for p in profiles.values())
    if not shutil.which("node"):
        pytest.skip("node required for frame motion verification")
    source=(d.HERE/"mobile_remotion"/"src"/"index.jsx").read_text()
    helper="function styleDesignFrame"+source.split("function styleDesignFrame",1)[1].split("function StyleAccent",1)[0]
    script="const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));const ease=t=>t*t*(3-2*t);"+helper+"""
const assert=require('node:assert/strict');
const profiles="""+json.dumps(profiles)+""";
for(const p of Object.values(profiles)){
 const early=styleDesignFrame(p,3,3,36),late=styleDesignFrame(p,22,3,36);
 assert(early.kind===p.design.kind);
 assert(early.y>late.y&&early.scale<late.scale&&early.opacity<late.opacity);
 assert(late.scale<=1&&late.opacity<=1&&late.reveal<=1);
 assert(late.progress>early.progress);
}
"""
    subprocess.run(["node","-e",script],check=True,capture_output=True,text=True)


def animation_brief(w, *, end=None):
    selected=w["words"] if end is None else w["words"][:end]
    phrase=" ".join(x["text"] for x in selected)
    return {"source_phrase":phrase,
            "visual":"Large readable words in two levels of typographic hierarchy",
            "enter":"Reveal the selected words at their spoken anchor",
            "motion":"Move each selected word upward with a controlled scale",
            "exit":"Fade the composition at the end of the phrase",
            "reason":"The emphasis makes the selected important phrase memorable"}


def test_empty_ai_visual_plan_is_replanned_by_ai_not_generic_python():
    from marketing_ai_video_v1 import CaptionCue
    from mobile_video_standalone_v1 import Export, Look
    state={"cut":"cut.mp4","duration":3.0,"words":[{"text":"Важлива","start":.1,"end":.4},
           {"text":"фраза","start":.4,"end":.8}],"time_map":[{"output_start_frame":0,"output_end_frame":90}],
           "settings":{"style_id":"expert-natural"}}
    body=Export(look=Look(graphics=True,techniques=["kinetic_text"]),
        captions=[CaptionCue(start=.1,end=.8,text="Важлива фраза")])
    calls=[]
    def plan(provider,system,payload,**kwargs):
        calls.append(payload)
        assert payload["full_transcript"]=="Важлива фраза"
        if len(calls)==1:
            technique="none"
        else:
            assert payload["allowed_graphics"]==["kinetic_text"]
            technique="kinetic_text"
        return {"events":[{"window_id":w["window_id"],"word_index":w["words"][0]["id"],
            "end_word_index":w["words"][-1]["id"],"kind":"hook" if w["is_hook"] else "accent",
            "technique":technique,"concept":"Specific readable animated phrase",
            "animation_plan":animation_brief(w) if technique!="none" else None,
            "sound":None,"sound_query":None,"transition":"hard_cut"} for w in payload["windows"]]}
    events=d.generate_plan(state,body,ask=plan)
    assert len(calls)==2 and len(events)==1
    assert events[0]["text"]=="Важлива фраза" and events[0]["text_mode"]=="kinetic_text"
    assert events[0]["animation_plan"]["source_phrase"]=="Важлива фраза"
    assert events[0].get("design_origin") is None


@pytest.mark.parametrize("style_id",["gladkova-reels-v1","reels-dynamic","fast-social","cinematic-story",
    "expert-natural","expert-visual","premium-minimal","calm-emotional"])
def test_named_style_does_not_reduce_ai_to_caption_art(style_id):
    from marketing_ai_video_v1 import CaptionCue
    from mobile_video_standalone_v1 import Export,Look,default_styles
    preset=next(p for p in default_styles() if p["id"]==style_id)
    body=Export(look=Look.model_validate(preset["look"]),
        captions=[CaptionCue(start=.1,end=.9,text="Важлива фраза")])
    body.look.sound_effects=False
    state={"cut":"cut.mp4","duration":3.0,"words":[{"text":"Важлива","start":.1,"end":.4},
           {"text":"фраза","start":.4,"end":.8}],"time_map":[{"output_start_frame":0,"output_end_frame":90}],
           "settings":{"style_id":style_id}}
    def plan(provider,system,payload,**kwargs):
        return {"events":[{"window_id":w["window_id"],"word_index":w["words"][0]["id"],
            "end_word_index":w["words"][-1]["id"],"kind":"hook" if w["is_hook"] else "accent",
            "technique":"kinetic_text","concept":"Reveal the important phrase as animated readable text",
            "animation_plan":animation_brief(w),
            "sound":None,"sound_query":None,"transition":"hard_cut"} for w in payload["windows"]]}
    events=d.generate_plan(state,body,ask=plan)
    assert any(e.get("text_mode")=="kinetic_text" for e in events)
    assert all(e.get("text")=="Важлива фраза" for e in events if e["kind"]!="cut")


def test_animation_brief_rejects_invented_phrase_and_missing_direction():
    words=[{"text":"Фінансовий","start":.1,"end":.4},{"text":"ресурс","start":.4,"end":.8}]
    batch=d.windows_for(words,3,2)
    row={"window_id":0,"word_index":0,"end_word_index":1,"kind":"hook",
         "technique":"kinetic_text","concept":"Reveal the financial resource phrase",
         "sound":None,"sound_query":None,"transition":"hard_cut"}
    with pytest.raises(ValueError,match="animation_plan"):
        d.checked_events({"events":[row]},batch,words,["kinetic_text"],["hard_cut"],90,require_direction=True)
    row["animation_plan"]=animation_brief(batch[0])
    row["animation_plan"]["source_phrase"]="Мільйон євро"
    with pytest.raises(ValueError,match="exactly match"):
        d.checked_events({"events":[row]},batch,words,["kinetic_text"],["hard_cut"],90,require_direction=True)
    row["animation_plan"]=animation_brief(batch[0])
    e=d.checked_events({"events":[row]},batch,words,["kinetic_text"],["hard_cut"],90,require_direction=True)[0]
    assert e["animation_plan"]["source_phrase"]=="Фінансовий ресурс"


def test_kinetic_validator_requires_actual_words_and_animated_attributes():
    import shutil
    root=d.HERE/"mobile_remotion"
    if not shutil.which("node") or not (root/"node_modules/@babel/parser").is_dir():
        pytest.skip("local JSX validator unavailable")
    d.validate_jsx('<div style={{fontSize:90,opacity:enter}}>{word1}</div>',text_required=True,animated=True,word_count=2)
    with pytest.raises(ValueError,match="display actual"):
        d.validate_jsx('<svg width={500} height={300}><rect width={400*progress} height={200} fill={accent}/></svg>',text_required=True,animated=True)
    with pytest.raises(ValueError,match="frame-driven"):
        d.validate_jsx('<div style={{fontSize:90}}>{word1}</div>',text_required=True,animated=True)
    with pytest.raises(ValueError,match="outside selected"):
        d.validate_jsx('<div style={{opacity:enter}}>{word8}</div>',text_required=True,animated=True,word_count=2)


def test_face_only_blocks_its_rectangle_not_whole_frame():
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    source=(d.HERE/"mobile_remotion"/"src"/"index.jsx").read_text()
    helper="function fitSceneBounds"+source.split("function fitSceneBounds",1)[1].split("function paintedBounds",1)[0]
    script="const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));"+helper+"""
const assert=require('node:assert/strict');
const face=[.25,.04,.5,.80],lane={top:1560,bottom:1685};
const fit=fitSceneBounds({x:0,y:0,w:360,h:400},[lane],face,{x:150,y:800},500);
assert(fit&&fit.w>=64&&fit.h>=28);
assert(fit.x+fit.w<=.25*1080-24+1e-6||fit.x>=(.25+.5)*1080+24-1e-6);
assert(fit.y+fit.h<=lane.top-22+1e-6);
"""
    subprocess.run(["node","-e",script],check=True,capture_output=True,text=True)


def test_scene_instance_edits_are_render_only_and_keep_original_plan():
    from mobile_video_standalone_v1 import Export, Look, SceneEdit, SignatureLayout
    from copy import deepcopy
    state={"cut":"cut.mp4","duration":5.0,"words":[],"time_map":[]}
    original=Export(look=Look(graphics=True),captions=[])
    key=d.plan_key(state,original)
    edited=original.model_copy(deep=True)
    edited.scene_edit_plan=key
    edited.signature_layout=SignatureLayout(x=.72,y=.64,size=30)
    edited.scene_edits={"scene-0000":SceneEdit(x=.3,y=.25,scale=.65,opacity=.8,start_frame=10,end_frame=50,enter_frames=8,exit_frames=12),
                        "scene-0002":SceneEdit(enabled=False)}
    assert d.plan_key(state,edited)==key
    events=[{"kind":"hook","scene_id":"scene-0000","text_mode":"visual_only","start_frame":0,"end_frame":40,
             "sound":"hit","sound_query":"hit","jsx":"original"},
            {"kind":"accent","scene_id":"scene-0001","text_mode":"caption_accent","start_frame":30,"end_frame":60},
            {"kind":"accent","scene_id":"scene-0002","text_mode":"visual_only","start_frame":60,"end_frame":90}]
    before=deepcopy(events)
    result=d.apply_scene_edits(events,edited.scene_edits,150)
    assert events==before
    assert [r["scene_id"] for r in result]==["scene-0000","scene-0001"]
    assert result[0]["jsx"]=="original" and result[0]["sound"] is None
    assert result[0]["scene_edit"]["x"]==.3 and result[0]["start_frame"]==10
    assert result[0]["scene_edit"]["enter_frames"]==8 and result[0]["scene_edit"]["exit_frames"]==12
    with pytest.raises(ValueError,match="Тривалість появи"):
        d.apply_scene_edits(events,{"scene-0000":SceneEdit(enter_frames=25,exit_frames=25)},150)
    assert len(d.apply_scene_edits(events,{},150))==3
    with pytest.raises(ValueError,match="перекриваються"):
        d.apply_scene_edits(events,{"scene-0000":SceneEdit(end_frame=80)},150)
    with pytest.raises(ValueError,match="Некоректний час"):
        d.apply_scene_edits(events,{"scene-0000":SceneEdit(start_frame=60,end_frame=50)},150)
    with pytest.raises(ValueError,match="субтитр"):
        d.apply_scene_edits(events,{"scene-0001":SceneEdit(x=.3)},150)


def test_remotion_scene_envelope_respects_manual_frame_timing():
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    source=(d.HERE/"mobile_remotion"/"src"/"index.jsx").read_text()
    helper="function sceneEnvelope"+source.split("function sceneEnvelope",1)[1].split("function CaptionArt",1)[0]
    script="const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));const ease=t=>t*t*(3-2*t);"+helper+"""
const assert=require('node:assert/strict');
const motion={enter_frames:7,exit_frames:6};
const event={start_frame:10,end_frame:70,scene_edit:{enter_frames:15,exit_frames:12}};
const first=sceneEnvelope(event,10,motion),middle=sceneEnvelope(event,40,motion),last=sceneEnvelope(event,69,motion);
assert(first.alpha<.1&&middle.alpha===1&&last.alpha<.1);
assert(sceneEnvelope(event,24,motion).enter===1);
assert(sceneEnvelope(event,58,motion).exit===1);
assert(sceneEnvelope(event,59,motion).exit<1);
assert(first.enterFrames===15&&last.exitFrames===12);
const instant={...event,scene_edit:{enter_frames:0,exit_frames:0}};
assert(sceneEnvelope(instant,10,motion).alpha===1&&sceneEnvelope(instant,69,motion).alpha===1);
for(let len=1;len<=90;len++){
 const e={start_frame:0,end_frame:len,scene_edit:{enter_frames:90,exit_frames:90}};
 for(let f=0;f<len;f++){
  const p=sceneEnvelope(e,f,motion);
  assert(p.enterFrames+p.exitFrames<=len&&Number.isFinite(p.alpha)&&p.alpha>=0&&p.alpha<=1);
 }
}
"""
    subprocess.run(["node","-e",script],check=True,capture_output=True,text=True)
