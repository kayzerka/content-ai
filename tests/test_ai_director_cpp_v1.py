import json
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from marketing_director_cpp_v1 import parse_json, configuration, cache_config


def seg(text,a,b,p=.8):
    return {"text":text,"offsets":{"from":a,"to":b},"tokens":[{"text":text,"p":p},{"text":"[_TT_10]","p":.1}]}


def test_parse_offsets_and_probabilities():
    result=parse_json({"transcription":[seg(" ",0,10),seg("своє",10,670),seg("коло",670,1190),seg("два слова",1190,1990)]},15)
    assert result[0]=={"word":"своє","start":.01,"end":.67,"probability":.8}
    assert result[-1]["word"]=="два слова" and result[-1]["end"]==1.99
    from marketing_ai_video_v1 import words_to_plan
    assert words_to_plan(result,15)["transcript"]=="своє коло два слова"


@pytest.mark.parametrize("rows",[[seg("слово",-10,100)],[seg("слово",100,100)],
                                 [seg("один",100,100),seg("два",300,300)],
                                 [seg("один",1000,1200),seg("два",500,600)],
                                 [seg("слово",200,100)],[seg("слово",15100,16000)],
                                 [seg("слово",0,float("nan"))]])
def test_invalid_timing_rejected(rows):
    with pytest.raises(ValueError,match="director_whisper_cpp_invalid_timing"):
        parse_json({"transcription":rows},15)


def test_zero_duration_words_preserved_with_observed_group():
    rows=[seg("На",0,0,.7),seg("початку",0,500,.9),seg(",",500,500,.8),
          seg("слово",800,1200,.9),seg("!",1200,1200,.6)]
    result=parse_json({"transcription":rows},15)
    assert result==[
        {"word":"На початку ,","start":0.,"end":.5,"probability":.7},
        {"word":"слово !","start":.8,"end":1.2,"probability":.6}]
    from marketing_ai_video_v1 import words_to_plan
    assert words_to_plan(result,15)["transcript"]=="На початку , слово !"


def test_overlapping_intervals_preserve_text_and_observed_union():
    rows=[seg("один",0,1000),seg("два",500,1200,.6),seg("три",1200,1500)]
    result=parse_json({"transcription":rows},15)
    assert result==[
        {"word":"один два","start":0.,"end":1.2,"probability":.6},
        {"word":"три","start":1.2,"end":1.5,"probability":.8}]


def test_small_overlaps_preserve_individual_word_timing():
    rows=[seg("один",0,500),seg("два",460,1000),seg("три",950,1500)]
    result=parse_json({"transcription":rows},15)
    assert [(w["word"],w["start"],w["end"]) for w in result]==[
        ("один",0.,.5),("два",.5,1.),("три",1.,1.5)]


def test_final_interval_clipped_to_media_and_boundary_punctuation_retained():
    rows=[seg("кінець",14000,16000),seg(".",15000,15000)]
    result=parse_json({"transcription":rows},15)
    assert result==[{"word":"кінець .","start":14.,"end":15.,"probability":.8}]


def test_missing_models_and_separate_cache(tmp_path,monkeypatch):
    monkeypatch.setenv("AI_DIRECTOR_CPP_ROOT",str(tmp_path))
    with pytest.raises(ValueError,match="director_whisper_cpp_missing"):
        configuration("small")
    cli=tmp_path/"build/bin/whisper-cli"
    cli.parent.mkdir(parents=True)
    cli.write_text("fixture");cli.chmod(0o700)
    (tmp_path/"models").mkdir()
    with pytest.raises(ValueError,match="director_whisper_cpp_model_missing"):
        configuration("small")
    for filename in ["ggml-small.bin","ggml-large-v3-turbo-q5_0.bin"]:
        (tmp_path/"models"/filename).write_bytes(b"fixture")
    assert configuration("small")[2]==4
    assert configuration("turbo")[2]==8
    assert cache_config("small",15)!=cache_config("turbo",15)


def test_cpp_runner_uses_tested_cpu_parameters(tmp_path,monkeypatch):
    import marketing_director_cpp_v1 as cpp
    from types import SimpleNamespace
    import marketing_video_renderer_v1 as renderer
    cli=tmp_path/"whisper-cli";model=tmp_path/"model.bin"
    monkeypatch.setattr(cpp,"configuration",lambda mode:(cli,model,8))
    monkeypatch.setattr(renderer,"binary",lambda name:name)
    calls=[]
    def run(cmd,**kwargs):
        calls.append(cmd)
        if cmd[0]==str(cli):
            Path(cmd[-1]+".json").write_text(json.dumps({"transcription":[seg("тест",0,500)]}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(cpp.subprocess,"run",run)
    assert cpp.recognize(tmp_path/"voice.wav","turbo",15)[0]["word"]=="тест"
    assert "-ng" in calls[1] and calls[1][calls[1].index("-t")+1]=="8"
    assert calls[1][calls[1].index("-ac")+1]=="1500"
    assert "-ojf" in calls[1] and "-sow" in calls[1]


def test_old_plan_defaults_and_new_plan_profile():
    from marketing_ai_semantic_cut_v1 import SaveProject,CutRequest
    from marketing_ai_video_v1 import AnalyzeVideo
    common={"revision":0,"asset_id":"a"*32}
    assert AnalyzeVideo(**common).asr_mode=="legacy"
    assert AnalyzeVideo(**common,asr_mode="turbo").asr_mode=="turbo"
    assert CutRequest(**common,ranges=[{"start_frame":0,"end_frame":90}]).asr_mode=="legacy"
    plan=SaveProject(**common,asr_mode="turbo",expected_version=0,provider="deepseek",
                     goal="тест",analyzed_words=1,analyzed_passages=1,
                     passages=[{"id":0,"text":"тест","score":9,"ranges":[{"start_frame":0,"end_frame":90}]}])
    assert plan.model_dump()["asr_mode"]=="turbo"
