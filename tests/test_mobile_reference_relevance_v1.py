import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_competitor_research_v1 as r
import mobile_video_vision_v1 as v

def test_relevance_precedes_popularity():
    rows=[{"media_type":"VIDEO","likes":9000,"comments":40,"timestamp":"1","caption":"Цей тренд присвячую собі"},
          {"media_type":"VIDEO","likes":563,"comments":232,"timestamp":"2","caption":"Пиши в коментарях скрипт і забирай безкоштовний доступ"}]
    assert r.ranked({"media":rows},2,"sales")[0]["public_interactions"]==795
    assert len(r.ranked({"media":rows},2,"sales"))==1
    assert not r.ranked({"media":rows},2,"niche")

def test_caption_can_support_cta_without_audio():
    caption="Пиши в коментарях скрипт"
    raw={"observations":[{"category":"cta","source":"caption","evidence":"Пиши в коментарях скрипт","principle":"Use a specific keyword to trigger an offer."}]}
    assert r.checked_observations(raw,"",caption)[0]["source"]=="caption"
    assert not r.checked_observations(raw,"","")

def test_service_timecode_is_not_design():
    event={"technique":"other","position":"top","appearance":"Timecode label in a black bar at the top","typography":"white","motion":"static"}
    assert not v.valid_design_event(event)
