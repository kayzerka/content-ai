import json
import shutil
import subprocess
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from marketing_ai_semantic_cut_v1 import Word, Range, PlanRequest, make_semantic_plan, validate_ranges, cut_file

def test_full_transcript_ranked_and_budgeted():
    words=[Word(text=f"Репліка{i}.",start=i*3+.2,end=i*3+2.2) for i in range(20)]
    body=PlanRequest(revision=0,asset_id="a"*32,goal="Вибрати сильні аргументи",target_seconds=9,words=words,mode="local")
    seen=[]
    def rank(provider,goal,batch):
        assert provider=="local"
        seen.extend(x["id"] for x in batch)
        return json.dumps({"scores":[{"id":x["id"],"score":9 if x["id"] in (3,12,19) else 0} for x in batch]})
    result=make_semantic_plan(body,60,ranker=rank)
    assert seen==list(range(20))
    assert [p["id"] for p in result["passages"]]==[3,12,19]
    assert 3<=result["duration"]<=9
    assert result["external_ai_used"] is False

def test_invalid_or_overlapping_ranges():
    with pytest.raises(ValueError):
        validate_ranges([Range(start_frame=0,end_frame=100),Range(start_frame=90,end_frame=200)],10)
    with pytest.raises(ValueError):
        validate_ranges([Range(start_frame=0,end_frame=301)],10)

def test_real_av_cut_reordered_and_original_unchanged(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    source=tmp_path/"source.mp4";out=tmp_path/"cut.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x240:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=44100",
                    "-t","8","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    before=source.read_bytes()
    mapping=cut_file(source,out,[Range(start_frame=150,end_frame=210),Range(start_frame=0,end_frame=60)],8)
    assert mapping[0]["output_end_frame"]==60
    assert mapping[1]["source_start_frame"]==0
    assert mapping[1]["output_end_frame"]==120
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out)]))
    assert float(info["format"]["duration"])==pytest.approx(4,abs=.12)
    assert {s["codec_type"] for s in info["streams"]}=={"video","audio"}
    assert source.read_bytes()==before


def test_audio_edit_ranges_and_sample_exact_fades():
    from marketing_ai_semantic_cut_v1 import AudioRange, default_audio_ranges, validate_audio_ranges, audio_filter
    video=[Range(start_frame=150,end_frame=210),Range(start_frame=0,end_frame=60)]
    audio=default_audio_ranges(video)
    assert [(a.start_frame,a.end_frame,a.position_frame) for a in audio]==[(150,210,0),(0,60,60)]
    assert all(a.fade_in_ms==a.fade_out_ms==12 for a in audio)
    assert audio_filter(audio[0]).endswith("afade=t=in:ss=0:ns=529,afade=t=out:ss=87671:ns=529")
    edited=[AudioRange(start_frame=140,end_frame=200,position_frame=10,gain_db=-3),
            AudioRange(start_frame=0,end_frame=40,position_frame=80)]
    assert validate_audio_ranges(edited[::-1],8,120)==edited
    overlap=[AudioRange(start_frame=0,end_frame=60,position_frame=0),AudioRange(start_frame=100,end_frame=140,position_frame=59)]
    assert validate_audio_ranges(overlap,8,120)==overlap
    for bad in [
        [AudioRange(start_frame=0,end_frame=60,position_frame=70)],
        [AudioRange(start_frame=235,end_frame=241,position_frame=0)],
        [AudioRange(start_frame=100,end_frame=100,position_frame=0)]
    ]:
        with pytest.raises(ValueError,match="director_audio_overlap_or_out_of_bounds"):
            validate_audio_ranges(bad,8,120)


def test_real_independent_audio_trim_fades_and_silence(tmp_path):
    import array
    from marketing_ai_semantic_cut_v1 import AudioRange
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    source=tmp_path/"source.mp4";out=tmp_path/"cut.mp4"
    # Distinct source-time tone frequencies prove audio is read from the
    # original source handles and not stretched or copied from cut video.
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x240:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=4",
                    "-f","lavfi","-i","sine=frequency=880:sample_rate=44100:duration=4",
                    "-filter_complex","[1:a][2:a]concat=n=2:v=0:a=1[a]",
                    "-map","0:v","-map","[a]","-t","8","-c:v","libx264","-pix_fmt","yuv420p",
                    "-c:a","aac",str(source)],check=True)
    before=source.read_bytes()
    video=[Range(start_frame=0,end_frame=60),Range(start_frame=150,end_frame=210)]
    audio=[AudioRange(start_frame=135,end_frame=180,position_frame=15,fade_in_ms=12,fade_out_ms=12),
           AudioRange(start_frame=0,end_frame=45,position_frame=75,fade_in_ms=12,fade_out_ms=12),
           AudioRange(start_frame=0,end_frame=10,position_frame=40)]
    mapping=cut_file(source,out,video,8,audio)
    assert mapping[0]["source_start_frame"]==0 and mapping[-1]["output_end_frame"]==120
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(out),"-map","0:a:0","-f","s16le","-ac","1","-ar","44100","-"])
    pcm=array.array("h");pcm.frombytes(raw)
    if sys.byteorder!="little":pcm.byteswap()
    assert abs(len(pcm)-4*44100)<=2048
    def peak(a,b):
        return max(abs(v) for v in pcm[round(a*44100):round(b*44100)])
    def crossings(a,b):
        segment=pcm[round(a*44100):round(b*44100)]
        return sum(x<=0<y for x,y in zip(segment,segment[1:]))/(b-a)
    assert peak(.1,.3)<100 and peak(2.1,2.3)<100
    assert crossings(.75,1.25)==pytest.approx(880,abs=15)
    assert crossings(2.75,3.25)==pytest.approx(440,abs=15)
    import math
    def tone(a,b,hz):
        samples=pcm[round(a*44100):round(b*44100)]
        real=sum(s*math.cos(2*math.pi*hz*i/44100) for i,s in enumerate(samples))
        imag=sum(s*math.sin(2*math.pi*hz*i/44100) for i,s in enumerate(samples))
        return math.hypot(real,imag)/len(samples)
    assert tone(1.40,1.60,440)>600 and tone(1.40,1.60,880)>600
    # AAC can smear a short fade across samples. Use averages within the
    # attack/release instead of requiring a particular encoded sample.
    def rms(a,b):
        s=pcm[round(a*44100):round(b*44100)]
        return (sum(x*x for x in s)/len(s))**.5
    assert rms(.5,.503)<rms(.53,.56)*.65
    assert rms(1.997,2)<rms(1.94,1.97)*.65
    assert source.read_bytes()==before



def test_original_source_waveform_peaks_and_cache(tmp_path,monkeypatch):
    from marketing_ai_semantic_cut_v1 import source_waveform
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")
    monkeypatch.setenv("AI_DIRECTOR_CACHE_DIR",str(tmp_path/"cache"))
    source=tmp_path/"waveform.wav"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:sample_rate=16000:duration=1",
                    "-f","lavfi","-i","anullsrc=r=16000:cl=mono:d=1",
                    "-filter_complex","[0:a][1:a]concat=n=2:v=0:a=1[a]","-map","[a]",
                    "-c:a","pcm_s16le",str(source)],check=True)
    before=source.read_bytes()
    result=source_waveform(source,2)
    assert result["step"]==.02
    assert len(result["peaks"])==100
    assert min(result["peaks"][5:45])>.08
    assert max(result["peaks"][55:95])<.001
    assert source_waveform(source,2)==result
    assert source.read_bytes()==before

def test_director_browser_edit_geometry():
    if not shutil.which("node"):
        pytest.skip("node unavailable")
    js=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    geometry=js.split("// DIRECTOR_EDIT_GEOMETRY_BEGIN",1)[1].split("// DIRECTOR_EDIT_GEOMETRY_END",1)[0]
    code=geometry+"""
const assert=require("node:assert/strict");
assert.equal(directorTimelineScale(null,null,"8"),8);
assert.equal(directorTimelineScale(undefined,undefined,44.2),44.2);
assert.equal(directorTimelineScale({asset_id:"a",video:[{start_frame:0,end_frame:90}]},{asset_id:"a"},8),3);
assert.equal(directorTimelineScale({asset_id:"a",video:[]},{asset_id:"a"},8),8);
const video=[{start_frame:30,end_frame:90},{start_frame:150,end_frame:240},{start_frame:300,end_frame:360}];
let at=0;
const audio=video.map(r=>{const a={...r,position_frame:at,gain_db:0,fade_in_ms:12,fade_out_ms:12};at+=r.end_frame-r.start_frame;return a;});
const d={video,audio,linked:true};
assert.ok(directorValidEdit(d,450));
let n=directorTrimEdit(d,"video",1,"left",-30,450);
assert.equal(n.video[1].start_frame,120);assert.equal(n.audio[1].start_frame,120);
assert.equal(n.audio[2].position_frame,180);assert.equal(directorVideoFrames(n.video),240);
n=directorTrimEdit(d,"audio",1,"right",20,450);
assert.equal(n.video[1].end_frame,260);assert.equal(n.audio[1].end_frame,260);assert.equal(n.audio[2].position_frame,170);
const u={...d,linked:false};
n=directorTrimEdit(u,"audio",1,"left",-15,450);
assert.equal(n.audio[1].start_frame,135);assert.equal(n.audio[1].position_frame,45);
assert.deepEqual(n.video,d.video);assert.ok(directorValidEdit(n,450));assert.ok(!directorLinked(n.video,n.audio));
n=directorTrimEdit(u,"audio",0,"right",30,450);
assert.equal(n.audio[0].end_frame,120);assert.deepEqual(n.video,d.video);
n=directorTrimEdit(u,"audio",0,"move",15,450);
assert.equal(n.audio[0].position_frame,15);assert.equal(n.audio[0].start_frame,30);
n=directorTrimEdit(d,"video",1,"right",500,450);
assert.equal(n.video[1].end_frame,450);
assert.equal(n.video[2].start_frame,300);
assert.equal(n.audio[2].position_frame,360);
assert.equal(d.video[1].start_frame,150);assert.equal(d.audio[1].position_frame,60);
const adjacent={video:[{start_frame:0,end_frame:60},{start_frame:60,end_frame:150}],audio:[{start_frame:0,end_frame:60,position_frame:0,gain_db:0,fade_in_ms:12,fade_out_ms:12},{start_frame:60,end_frame:150,position_frame:60,gain_db:0,fade_in_ms:12,fade_out_ms:12}],linked:true};
const extended=directorTrimEdit(adjacent,"video",0,"right",30,300);
assert.equal(directorVideoFrames(extended.video),180);
assert.equal(extended.video[1].start_frame,60);
assert.equal(extended.audio[1].position_frame,90);
assert.equal(directorSourceAt(extended.video,2.5).time,2.5);
assert.equal(directorSourceAt(extended.video,3).time,2);
const fade=directorFadeEdit(extended,0,"fade-in",3);
assert.equal(fade.audio[0].fade_in_ms,112);
assert.equal(fade.audio[1].fade_in_ms,12);
assert.deepEqual(fade.video,extended.video);
const split=directorSplitEdit(adjacent,"audio",1,90,300);
assert.equal(split.video.length,3);assert.equal(split.audio.length,3);
assert.ok(directorLinked(split.video,split.audio));
const glued=directorGlueEdit(split,"audio",1,300);
assert.deepEqual(glued.video,adjacent.video);
assert.ok(directorLinked(glued.video,glued.audio));
"""
    subprocess.run(["node","-e",code],check=True)


def test_manual_trim_source_overlap_is_explicit():
    ranges=[Range(start_frame=0,end_frame=90),Range(start_frame=60,end_frame=150)]
    with pytest.raises(ValueError):
        validate_ranges(ranges,10)
    assert validate_ranges(ranges,10,allow_source_overlap=True)==180


def test_manual_overlap_render_reads_extended_original(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    source=tmp_path/"source.mp4";out=tmp_path/"cut.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x240:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=44100",
                    "-t","8","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    before=source.read_bytes()
    ranges=[Range(start_frame=0,end_frame=90),Range(start_frame=60,end_frame=150)]
    mapping=cut_file(source,out,ranges,8,allow_source_overlap=True)
    assert mapping==[
        {"source_start_frame":0,"source_end_frame":90,"output_start_frame":0,"output_end_frame":90},
        {"source_start_frame":60,"source_end_frame":150,"output_start_frame":90,"output_end_frame":180}]
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-of","json",str(out)]))
    assert float(info["format"]["duration"])==pytest.approx(6,abs=.12)
    assert source.read_bytes()==before


def test_director_live_preview_reads_source_clips_not_flattened_wav():
    if not shutil.which("node"):
        pytest.skip("node unavailable")
    js=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    helper=js.split("function scheduleDirectorAudio(",1)[1].split("function previewMessage(",1)[0]
    code="function scheduleDirectorAudio("+helper+"""
const assert=require("node:assert/strict");
const calls=[],ramps=[];
const param=()=>({value:0,setValueAtTime:(v,t)=>ramps.push(["set",v,t]),linearRampToValueAtTime:(v,t)=>ramps.push(["ramp",v,t]),setValueCurveAtTime(){}});
const previewContext={createGain:()=>({gain:param(),connect(){},disconnect(){}}),createBufferSource:()=>({connect(){},disconnect(){},start:(t,a,b)=>calls.push([t,a,b]),stop(){}}),destination:{}};
const directorNodes=new Set();
const trackParams=()=>({volume:1,fade_in:0,fade_out:0});
const directorVideoFrames=v=>v.reduce((n,r)=>n+r.end_frame-r.start_frame,0);
const d={video:[{start_frame:30,end_frame:120},{start_frame:90,end_frame:180}],audio:[
{start_frame:30,end_frame:120,position_frame:0,fade_in_ms:12,fade_out_ms:12,gain_db:0},
{start_frame:90,end_frame:180,position_frame:90,fade_in_ms:12,fade_out_ms:12,gain_db:0}]};
scheduleDirectorAudio(d,{duration:10},0,6,10,{});
assert.deepEqual(calls,[[10,1,3],[13,3,3]]);
assert.ok(ramps.some(r=>r[0]==="ramp"&&Math.abs(r[2]-10.012)<1e-8&&r[1]===1));
assert.ok(ramps.some(r=>r[0]==="ramp"&&Math.abs(r[2]-13)<1e-8&&r[1]===0));
"""
    subprocess.run(["node","-e",code],check=True)
    assert "e.metaKey||e.ctrlKey" in js
    assert "clip.oncontextmenu=e=>openDirectorMenu" in js
    assert "redrawDirectorRows(cut,next)" in js
    assert "directorPicture(time,playing)" in js


def test_manual_transcript_correction_keeps_observed_timing():
    from marketing_director_text_v1 import plan_corrections, apply_corrections
    from marketing_ai_semantic_cut_v1 import AudioRange
    from marketing_ai_video_v1 import words_to_plan
    ranges=[{"start_frame":60,"end_frame":150}]
    corrections=plan_corrections([{"id":7,"text":"У своє коло.","original_text":"У своє коло",
                                  "text_ranges":ranges,"ranges":ranges,"keep":True}])
    observed=[{"word":"У","start":.1,"end":.3},{"word":"свае","start":.3,"end":.7},
              {"word":"коло","start":.7,"end":1.1}]
    result=dict(words_to_plan(observed,3),duration=3)
    audio=[AudioRange(start_frame=60,end_frame=150,position_frame=0)]
    edited=apply_corrections(result,corrections,audio)
    assert edited["transcript"]=="У своє коло."
    assert [(w["start"],w["end"]) for w in edited["words"]]==[(.1,.3),(.3,.7),(.7,1.1)]
    assert edited["correction_report"]=={"applied":[7],"skipped":[]}
    assert result["transcript"]=="У свае коло"
    shortened=[AudioRange(start_frame=90,end_frame=150,position_frame=0)]
    skipped=apply_corrections(result,corrections,shortened)
    assert skipped["transcript"]==result["transcript"]
    assert skipped["correction_report"]["skipped"][0]["id"]==7


def test_proofreading_response_validation():
    from marketing_ai_semantic_cut_v1 import checked_proofread
    assert checked_proofread('{"text":"Ми в своє коло."}',"Ми в свае коло")=="Ми в своє коло."
    for raw in ['{"text":""}','{"text":12}','{"text":"слово","extra":1}']:
        with pytest.raises(ValueError,match="director_invalid_proofreading"):
            checked_proofread(raw,"Ми в своє коло")


def test_semantic_model_cannot_invent_ids_or_scores():
    body=PlanRequest(revision=0,asset_id="a"*32,goal="test",target_seconds=5,
        words=[Word(text="test.",start=0,end=3)],mode="local")
    with pytest.raises(ValueError,match="director_semantic_plan_failed"):
        make_semantic_plan(body,5,ranker=lambda *_:'{"scores":[{"id":99,"score":9}]}')


def test_project_versions_and_cues():
    import sqlite3
    from fastapi import HTTPException
    import marketing_director_project_v1 as project
    db=sqlite3.connect(":memory:")
    project.schema(db)
    payload={"goal":"keep useful passages","passages":[{"id":1,"keep":True,"ranges":[{"start_frame":90,"end_frame":210}]}]}
    assert project.save_plan(db,"c","t",0,"a"*32,payload,0)==1
    assert project.save_plan(db,"c","t",0,"a"*32,payload,1)==1
    with pytest.raises(HTTPException) as exc:
        project.save_plan(db,"c","t",0,"a"*32,payload,0)
    assert exc.value.status_code==409
    updated=dict(payload,goal="new goal")
    assert project.save_plan(db,"c","t",0,"a"*32,updated,1)==2
    assert project.read_plan(db,"c","t",0,1)["plan"]["goal"]==payload["goal"]
    assert project.read_plan(db,"c","t",0)["latest_version"]==2
    mapping=[{"source_start_frame":90,"source_end_frame":210,"output_start_frame":0,"output_end_frame":120}]
    words=[{"text":"слово","start":.1,"end":.4}]
    cues=project.make_cues(mapping,words,words,4)
    assert cues["duration_frames"]==120
    assert {e["kind"] for e in cues["events"]}=={"cut","word","caption"}
    project.save_cut(db,"c","t",0,"b"*32,"a"*32,1,{"cues":cues,"time_map":mapping,"duration":4})
    project.carry_first_revision(db,"c","t")
    assert project.read_plan(db,"c","t",1,1)["plan"]["goal"]==payload["goal"]
    assert project.list_cuts(db,"c","t",1)[0]["cues"]==cues
    assert project.read_plan(db,"other","t",1)["plan"] is None


def test_visual_metrics_and_sampling(tmp_path):
    from marketing_director_visual_v1 import frame_metrics, sample_frames, summarize_interval, PIXELS
    black=bytes(PIXELS)
    white=bytes([255])*PIXELS
    assert frame_metrics(black)["brightness"]==0
    assert frame_metrics(white,black)["frame_change"]==255
    assert frame_metrics(white)["clipped_fraction"]==1
    assert summarize_interval([],0,1) is None
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    path=tmp_path/"video.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x240:r=30",
                    "-t","6","-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)
    before=path.read_bytes()
    samples=sample_frames(path,6)
    assert [s["time"] for s in samples]==[0,2,4]
    assert all(0<=s["brightness"]<=255 and s["edge_detail"]>0 for s in samples)
    assert summarize_interval(samples,1,5)["samples"]==2
    assert path.read_bytes()==before

def test_visual_hints_and_duplicate_rejection():
    from marketing_ai_semantic_cut_v1 import select_passages
    words=[Word(text="Це справді важливий аргумент для клієнта.",start=0,end=3)]
    visual={"samples":1,"brightness":120,"contrast":30,"edge_detail":15,"frame_change":None,"clipped_fraction":0}
    rows=[{"id":i,"text":"Це справді важливий аргумент для клієнта.",
           "words":words,"start_frame":i*120,"end_frame":i*120+90,"visual":visual} for i in range(2)]
    result=select_passages(rows,{0:9,1:8},10,False,False)
    assert len(result)==1
    assert result[0]["visual"]==visual


def test_scene_presets_shared_frame_clock():
    from marketing_director_storyboard_v1 import scene_presets, zoom_at, zoom_background
    from PIL import Image
    mapping=[{"output_start_frame":0,"output_end_frame":90},{"output_start_frame":90,"output_end_frame":180}]
    presets=scene_presets(mapping)
    assert zoom_at(presets["dynamic"],0)==1
    assert zoom_at(presets["dynamic"],1)==pytest.approx(1.08)
    assert zoom_at(presets["dynamic"],3)==1
    assert zoom_at(presets["subtle"],1)==pytest.approx(1.04)
    assert zoom_at(presets["none"],1)==1
    image=Image.new("RGB",(108,192),"red")
    assert zoom_background(image,1.08).size==image.size

def test_real_audio_mastering(tmp_path):
    from marketing_director_storyboard_v1 import master_audio
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    source=tmp_path/"source.mp4";out=tmp_path/"master.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x240:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000",
                    "-t","8","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    before=source.read_bytes()
    result=master_audio(source,out,8)
    assert abs(result["integrated_lufs"]+14)<=1
    assert result["true_peak_dbtp"]<=-1
    assert source.read_bytes()==before


def test_director_export_qa_actual_streams(tmp_path):
    from marketing_director_storyboard_v1 import verify_export
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg unavailable")
    source=tmp_path/"vertical.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=gray:s=1080x1920:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000",
                    "-t","3","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac",str(source)],check=True)
    qa=verify_export(source,3)
    assert qa["validated"] and qa["frames"]==90
    with pytest.raises(ValueError):
        verify_export(source,4)
