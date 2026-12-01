import base64
import io
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

SERVER=Path(__file__).resolve().parents[1]/"server"
sys.path.insert(0,str(SERVER))
import mobile_video_vision_v1 as vision
import mobile_video_editorial_v1 as editorial
from marketing_ai_video_v1 import CaptionCue


def test_recognizer_validates_technique_and_observed_time():
    base={"position":"center","appearance":"Wide light box over the darker background","typography":"unknown","motion":"static"}
    events=vision.validate_events({"events":[
        dict(base,technique="ui_card",frame=1),
        dict(base,technique="ui_card",frame=1),
        dict(base,technique="text_behind_person",frame=2),
    ]},[.1,.7,1.3])
    assert [e["time"] for e in events]==[.7,1.3]
    assert [e["technique"] for e in events]==["ui_card","text_behind_person"]
    result=vision.reference_techniques([{"vision":{"status":"analyzed","design_version":vision.DESIGN_VERSION,"events":events}},
                                        {"vision":{"status":"unavailable","events":[]}}])
    assert result["analyzed_references"]==1
    assert set(result["renderable"])=={"ui_card","text_behind_person"}
    assert result["unsupported"]==[]
    with pytest.raises(ValueError):
        vision.validate_events({"events":[dict(base,technique="kinetic_text",frame=True)]},[0,1,2])


def test_echo_and_unsupported_motion_are_not_accepted():
    base={"position":"center","appearance":"visible rectangular overlay","typography":"unknown","motion":"static"}
    with pytest.raises(ValueError,match="lacks_specific_evidence"):
        vision.validate_events({"events":[dict(base,technique="ui_card",frame=1)]},[0,1,2])
    with pytest.raises(ValueError):
        vision.validate_events({"events":[dict(base,technique="zoom_blur",frame=1,appearance="Wide box layered behind a narrow column")]},[0,1,2])
    assert vision.validate_events({"events":[]},[0,1,2])==[]
    old={"status":"analyzed","design_version":2,"events":[{"technique":"ui_card","time":1,"evidence":"visible rectangular overlay"}]}
    assert not vision.usable_design(old)
    assert vision.reference_techniques([{"vision":old}])["analyzed_references"]==0


def test_vision_uses_image_payload_and_local_endpoint(monkeypatch):
    import requests
    seen={}
    class Response:
        def raise_for_status(self):pass
        def json(self):
            return {"choices":[{"message":{"content":'{"events":[{"technique":"split_screen","frame":0,"position":"full_frame","appearance":"Two equally wide vertical panels separated by a narrow line","typography":"unknown","motion":"static"}]}'}}]}
    def post(session,url,**kwargs):
        seen.update(url=url,**kwargs)
        assert session.trust_env is False
        return Response()
    monkeypatch.setattr(requests.Session,"post",post)
    monkeypatch.delenv("AI_DIRECTOR_VISION_URL",raising=False)
    events=vision.classify_sheet(b"jpeg",[1.,1.6,2.2])
    assert events[0]["time"]==1.
    assert seen["url"]=="http://127.0.0.1:8089/v1/chat/completions"
    image=seen["json"]["messages"][0]["content"][1]["image_url"]["url"]
    assert base64.b64decode(image.split(",",1)[1])==b"jpeg"
    assert seen["allow_redirects"] is False
    assert "visible rectangular overlay" not in seen["json"]["messages"][0]["content"][0]["text"]
    monkeypatch.setenv("AI_DIRECTOR_VISION_URL","https://external.example/v1/chat/completions")
    with pytest.raises(ValueError):vision.endpoint()


def test_reference_techniques_affect_real_storyboard_and_composition():
    words=[{"text":"Початок","start":.1,"end":.5},
           {"text":"результат","start":3.4,"end":3.8}]
    cues=[CaptionCue(**w) for w in words]
    mapping=[{"output_start_frame":0,"output_end_frame":150}]
    events=editorial.storyboard(words,cues,mapping,5,techniques=["split_screen"])
    assert events and all(e["technique"]=="split_screen" for e in events)
    from mobile_video_standalone_v1 import Look
    image=Image.new("RGB",(270,480),"#226644")
    result=editorial.draw_event(image,events[0],.2,Look(graphics=True,accent_background="#681f39",brand_background="#00ff00"))
    assert result.size==image.size
    assert result.getpixel((5,465))==(104,31,57)


def test_tracking_rejects_bad_geometry_and_maps_zoom():
    with pytest.raises(ValueError):vision.Tracking(mode="object")
    with pytest.raises(ValueError):vision.Tracking(mode="object",box=[.8,.2,.3,.2])
    with pytest.raises(ValueError):vision.Tracking(mode="face",placement="behind")
    assert vision.zoom_box((.25,.25,.2,.2),1.2)==pytest.approx((.2,.2,.24,.24))


def test_real_csrt_follows_moving_object_and_stops_at_cut():
    pytest.importorskip("cv2")
    try:vision.cv_module()
    except RuntimeError:pytest.skip("OpenCV contrib CSRT not installed")
    import numpy as np
    rng=np.random.default_rng(42)
    texture=Image.fromarray(rng.integers(0,255,(48,48,3),dtype=np.uint8))
    def frame(i):
        image=Image.new("RGB",(240,320),"#282828")
        image.paste(texture,(30+3*i,100))
        return image
    config=vision.Tracking(mode="object",box=[30/240,100/320,48/240,48/320])
    tracker=vision.FrameTracker(config,[{"output_start_frame":0},{"output_start_frame":8}])
    boxes=[tracker.update(frame(i),i) for i in range(8)]
    assert boxes[0] is not None
    assert boxes[-1] is not None
    assert boxes[-1][0]>boxes[0][0]+.03
    assert tracker.update(frame(8),8) is None
    assert tracker.report()["tracked_frames"]==8
    assert tracker.report()["missing_frames"]==1


def test_mask_rejects_uniform_foreground():
    pytest.importorskip("cv2")
    try:vision.cv_module()
    except RuntimeError:pytest.skip("OpenCV contrib CSRT not installed")
    from mobile_video_standalone_v1 import Look
    image=Image.new("RGB",(270,480),"#555555")
    result,ok=vision.draw_behind_object(image,(.25,.25,.4,.4),"TEST",Look())
    assert ok is False
    assert result is image
