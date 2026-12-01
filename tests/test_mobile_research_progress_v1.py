import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_video_vision_v1 as vision

def test_full_vision_checkpoint_resumes_without_reclassifying(monkeypatch):
    monkeypatch.setattr(vision,"vision_status",lambda:{"available":True})
    monkeypatch.setattr(vision,"contact_sheets",lambda path,duration:iter([([0,1,2],b"a"),([2,3,4],b"b"),([4,5,6],b"c")]))
    calls=[]
    def classify(jpeg,times):
        calls.append(jpeg)
        return [{"technique":"ui_card","time":times[1],"evidence":"card"}]
    monkeypatch.setattr(vision,"classify_sheet",classify)
    saved={"design_version":vision.DESIGN_VERSION,"total":3,"duration":6,"sampled_windows":1,
           "events":[{"technique":"ui_card","time":1,"evidence":"first card"}]}
    updates=[]
    result=vision.analyze_reference("sample",6,checkpoint=saved,progress=lambda stage,**fields:updates.append((stage,fields)))
    assert calls==[b"b",b"c"]
    assert result["sampled_windows"]==3 and len(result["events"])==3
    assert updates[-1][1]["checkpoint"]["sampled_windows"]==3
