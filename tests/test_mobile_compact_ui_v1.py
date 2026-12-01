from pathlib import Path
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[1]/"server"/"static"

class Layout(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.ids={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        hidden="advanced-only" in a.get("class","").split() or any(x[1] for x in self.stack)
        if "id" in a:
            assert a["id"] not in self.ids
            self.ids[a["id"]]=(tag,hidden)
        if tag not in {"meta","link","img","input","br","hr","source","area","base","col","embed","param","track","wbr"}:
            self.stack.append((tag,hidden))
    def handle_endtag(self,tag):
        if tag in [x[0] for x in self.stack]:
            while self.stack.pop()[0]!=tag:pass

def test_compact_mode_keeps_only_core_workflow_and_style_topic():
    p=Layout()
    p.feed((ROOT/"mobile-video.html").read_text())
    for key in ("upload","analyze","renderPreview","export","download","styleSelect","quickTopic","directorProgress","renderedPreview"):
        assert not p.ids[key][1],key
    for key in ("quickPalette","goal","promptSelect","saveStyle","scanReferenceFolder","preview","storyPanel","planPanel","subtitlePanel","qaReport","creditsLink","directorStages","trackingMode","brandEnabled"):
        assert p.ids[key][1],key

def test_compact_ui_preserves_editor_handlers_and_cache_version():
    html=(ROOT/"mobile-video.html").read_text()
    js=(ROOT/"js"/"mobile-video-v1.js").read_text()
    assert "20261201-compact-16" in html
    assert 'operation("auto-analyze"' in js
    assert 'operation("auto-preview"' in js
    assert 'operation("export"' in js
    assert 'function undoDelete(' in js
    assert 'function applyPlan(' in js
    assert 'chatgpt_manual' in js
