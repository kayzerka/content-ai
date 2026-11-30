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
