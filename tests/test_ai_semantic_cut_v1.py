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
