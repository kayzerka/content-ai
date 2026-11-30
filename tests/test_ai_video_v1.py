import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from marketing_ai_video_v1 import CaptionCue, words_to_plan, validate_captions

def test_real_word_groups_and_gap_candidates():
    result=words_to_plan([
        {"word":"Вітаю","start":.1,"end":.4},
        {"word":"вас!","start":.45,"end":.7},
        {"word":"Почнемо","start":1.5,"end":2.1},
    ],3)
    assert result["transcript"]=="Вітаю вас! Почнемо"
    assert result["captions"]==[{"start":.1,"end":.7,"text":"Вітаю вас!"},
                                {"start":1.5,"end":2.1,"text":"Почнемо"}]
    assert result["pause_candidates"]==[{"start":.7,"end":1.5}]

def test_no_speech_rejected():
    with pytest.raises(ValueError,match="no_spoken_words"):
        words_to_plan([],10)

def test_overlap_rejected():
    with pytest.raises(ValueError,match="invalid_caption_timing"):
        validate_captions([CaptionCue(start=0,end=2,text="a"),
                           CaptionCue(start=1,end=3,text="b")],3)

def test_out_of_duration_rejected():
    with pytest.raises(ValueError,match="invalid_caption_timing"):
        validate_captions([CaptionCue(start=1,end=4,text="a")],3)

def test_word_overlap_normalized():
    result=words_to_plan([{"word":"один","start":0,"end":1},
                          {"word":"два","start":.8,"end":1.5}],3)
    assert result["words"][1]["start"]==1

def test_caption_overlay_only_in_active_interval():
    from PIL import Image
    from marketing_ai_video_v1 import draw_caption
    image=Image.new("RGB",(1080,1920),"white")
    cues=[CaptionCue(start=1,end=2,text="Вітаю")]
    assert draw_caption(image,cues,0) is image
    assert draw_caption(image,cues,2) is image
    assert draw_caption(image,cues,1.5).tobytes()!=image.tobytes()


def test_extract_source_without_whisper(tmp_path):
    import base64
    import shutil
    import subprocess
    import wave
    import io
    from marketing_ai_video_v1 import extract_file
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("local ffmpeg/ffprobe unavailable")
    path=tmp_path/"source.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=64x64:r=25",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=44100",
                    "-t","4","-c:v","mpeg4","-c:a","aac",str(path)],check=True)
    before=path.read_bytes()
    result=extract_file(path)
    assert result["source"]=="source_audio"
    assert result["duration"]==pytest.approx(4,abs=.03)
    assert "captions" not in result
    raw=base64.b64decode(result["audio_b64"])
    assert len(raw)==result["audio_bytes"]
    with wave.open(io.BytesIO(raw),"rb") as wav:
        assert wav.getnchannels()==1
        assert wav.getframerate()==44100
        assert wav.getnframes()/44100==pytest.approx(4,abs=.03)
        assert any(wav.readframes(44100))
    assert path.read_bytes()==before


def test_source_without_audio_rejected(tmp_path):
    import shutil
    import subprocess
    from marketing_ai_video_v1 import extract_file
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("local ffmpeg/ffprobe unavailable")
    path=tmp_path/"silent.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=64x64:r=25",
                    "-t","4","-c:v","mpeg4",str(path)],check=True)
    with pytest.raises(ValueError,match="source_video_has_no_audio"):
        extract_file(path)


@pytest.mark.parametrize("seconds",[.5,65,125])
def test_source_duration_and_full_pcm_beyond_old_limit(tmp_path,seconds):
    import base64
    import io
    import shutil
    import subprocess
    import wave
    from marketing_ai_video_v1 import extract_file
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("local ffmpeg/ffprobe unavailable")
    path=tmp_path/"long.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=64x64:r=10",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=44100",
                    "-t",str(seconds),"-c:v","mpeg4","-c:a","aac",str(path)],check=True)
    before=path.read_bytes()
    result=extract_file(path)
    assert result["duration"]==pytest.approx(seconds,abs=.1)
    raw=base64.b64decode(result["audio_b64"])
    with wave.open(io.BytesIO(raw),"rb") as wav:
        assert wav.getnframes()/44100==pytest.approx(result["duration"],abs=.03)
        wav.setpos(max(0,wav.getnframes()-2205))
        assert any(wav.readframes(2205))
    assert path.read_bytes()==before

def test_long_captions_and_export_model():
    from marketing_studio_cards_v1 import CardInput, AudioTrack, TextLayer
    plan=words_to_plan([{"word":"Слово","start":90.1,"end":90.6}],125)
    assert plan["captions"][0]["start"]==90.1
    cues=[CaptionCue(start=i,end=i+.5,text="тест") for i in range(220)]
    validate_captions(cues,240)
    body=CardInput(revision=0,kind="video",duration=240,captions=cues,
                   audio=[AudioTrack(data="AA==",offset=90,length=150)])
    assert body.duration==240
    assert body.audio[0].length==150
    with pytest.raises(ValueError):
        CardInput(revision=0,kind="video",duration=601)


def test_caption_style_controls_export_and_can_hide():
    from PIL import Image
    from marketing_ai_video_v1 import CaptionStyle, draw_caption
    image=Image.new("RGB",(1080,1920),"#334155")
    cues=[CaptionCue(start=0,end=2,text="Вітаю")]
    classic=draw_caption(image,cues,1)
    accent=draw_caption(image,cues,1,CaptionStyle(size=34,color="#f5d28d",position=.4,uppercase=True))
    assert classic.tobytes()!=accent.tobytes()
    assert draw_caption(image,cues,1,CaptionStyle(enabled=False)) is image
    with pytest.raises(ValueError):
        CaptionStyle(position=1.2)
    with pytest.raises(ValueError):
        CaptionStyle(color="red")
    from marketing_studio_cards_v1 import CardInput
    body=CardInput(revision=0,kind="video",caption_style={"size":30,"font_family":"serif"})
    assert body.caption_style.size==30
    assert body.caption_style.font_family=="serif"
