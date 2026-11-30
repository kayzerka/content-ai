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
