import json
import sys
import zipfile
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_reference_review_import_v1 as imp
from mobile_reference_library_v1 import design_context,research_context
from mobile_video_vision_v1 import valid_design_event

def test_curated_data_contract():
    d=json.loads(imp.REVIEW.read_text())
    assert len(d["videos"])==4
    assert sum(r["windows"] for r in d["videos"])==117
    assert all(valid_design_event(e) for r in d["videos"] for e in r["events"])
    assert all(r["observations"] for r in d["videos"])

def test_import_matches_source_and_feeds_director(tmp_path,monkeypatch):
    d=json.loads(imp.REVIEW.read_text())
    r=d["videos"][0]
    review=tmp_path/"review.json"
    r=dict(r,windows=1,events=[r["events"][0]])
    review.write_text(json.dumps(dict(d,videos=[r])))
    inbox=tmp_path/"reference-inbox"/"common";inbox.mkdir(parents=True)
    (inbox/r["file"]).write_bytes(b"sample video")
    bundle=tmp_path/"bundle.zip"
    source={"file":r["file"],"duration":r["duration"],"has_audio":False,
            "sheets":[{"times":[[0,r["events"][0]["time"],1.5]]}]}
    with zipfile.ZipFile(bundle,"w") as z:z.writestr("manifest.json",json.dumps({"videos":[source]}))
    monkeypatch.setattr(imp,"inspect_reference",lambda path:(r["duration"],False))
    assert imp.import_review(tmp_path,bundle,review)==1
    rows=[json.loads(p.read_text()) for p in (tmp_path/"references").glob("*.json")]
    assert design_context(rows,{"id":"expert-visual"})[0]["techniques"][0]["asset_requirement"]=="overlay"
    assert not design_context(rows,{"id":"calm-emotional"})
    assert research_context(rows)
    assert imp.import_review(tmp_path,bundle,review)==1
    monkeypatch.setattr(imp,"inspect_reference",lambda path:(1,False))
    with pytest.raises(ValueError):imp.import_review(tmp_path,bundle,review)
