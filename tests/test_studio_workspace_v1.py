"""Test the actual JS grouping and edit-state rules using Node, when installed."""
import json
import shutil
import subprocess
from pathlib import Path
import pytest

def test_studio_navigation_helpers():
    node=shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    path=Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js"
    source=path.read_text()
    subprocess.run([node,"--check",str(path)],check=True)
    helpers=source.split("// STUDIO_NAV_HELPERS_BEGIN",1)[1].split("// STUDIO_NAV_HELPERS_END",1)[0]
    code=helpers+'''
const assert=require("node:assert/strict");
const task=(id,date,format,status="REVIEW_REQUIRED",revision=1,platform="instagram")=>({id,revision,status,brief:{date,format,platform,topic:id}});
const tasks=[task("b","2026-12-02","reels"),task("a","2026-12-01","story"),task("c","2026-12-01","post"),task("d","2026-12-03","text")];
assert.deepEqual(studioGroups(tasks).map(([date,items])=>[date,items.length]),[["2026-12-01",2],["2026-12-02",1],["2026-12-03",1]]);
assert.equal(studioGroups(tasks,{kind:"video"})[0][1][0].id,"b");
assert.equal(studioGroups(tasks,{date:"2026-12-01",kind:"image"})[0][1][0].id,"c");
assert.equal(studioGroups(tasks,{search:"d"})[0][1][0].id,"d");
assert.equal(studioFormat(tasks[1]).video,true);
assert.equal(studioFormat(tasks[1]).image,true);
assert.equal(studioFormat(tasks[2]).video,false);
assert.equal(studioFormat(task("x","2026-12-01","reels","REVIEW_REQUIRED",1,"facebook")).video,false);
for(const c of ["DRAFT","PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"]){
 for(const status of ["PENDING","FAILED","REVIEW_REQUIRED","APPROVED"]){
  const expected=c==="REVIEW_REQUIRED"&&["REVIEW_REQUIRED","APPROVED"].includes(status)||["READY","SCHEDULED"].includes(c)&&status==="APPROVED";
  assert.equal(studioMediaAccess({status:c},task("x","2026-12-01","reels",status)).ok,expected);
 }
}
assert.equal(studioMediaAccess({status:"REVIEW_REQUIRED",product_stale:true},tasks[0]).ok,false);
assert.equal(studioMediaAccess({status:"REVIEW_REQUIRED"},task("x","2026-12-01","reels","REVIEW_REQUIRED",0)).ok,false);
for(const c of ["PLAN_READY","REVIEW_REQUIRED"]){
 const access=studioMediaAccess({status:c},task("x","2026-12-01","reels","DRAFT",0));
 assert.equal(access.ok,true);
 assert.equal(access.localOnly,true);
}
assert.equal(studioMediaAccess({status:"ACTIVE"},task("x","2026-12-01","reels","DRAFT",0)).ok,false);
'''
    subprocess.run([node,"-e",code],check=True)


def test_director_primary_action_is_analysis_not_navigation():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert "void action(runDirector,directorStart)" in source
    assert "montageSection.body.append(directorPanel)" in source
    workflow=source.split("runDirector=async()=>{",1)[1].split("directorStart.onclick=",1)[0]
    assert "await analyzeSourceVideo()" in workflow
    assert "await applyAnalyzedCaptions(false)" in workflow
    assert 'shownAsset.palette==="uploaded"' in workflow
    assert "не перезаписує її" in workflow
    assert "await backupSemanticDraft()" in workflow
    assert "window.confirm(" not in workflow
    assert 'sourceCaptionKey+":before-analysis"' in source


def test_studio_sections_keep_one_director_and_shared_editor():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert source.count('node("button","✨ AI Director · запустити аналіз")') == 1
    assert "AI Director · підібрати анімації" not in source
    assert 'btn("Проаналізувати відео · Whisper"' not in source
    for anchor in ("textSection.body.append(copy)", "textSection.body.append(layerPanel)",
                   "textSection.body.append(captionEditor)", "mediaSection.body.prepend(importer)",
                   "mediaSection.body.append(videoBackgroundPanel)", "montageSection.body.append(previewStage)",
                   "voiceEditorHost.append(voiceToolbar,panel,phonetics)", "exportSection.body.append(mediaList)"):
        assert anchor in source
    assert 'layerPanel.parentNode!==destination' not in source


def test_unified_media_import_routes():
    node=shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    helper=source.split("// STUDIO_MEDIA_IMPORT_BEGIN",1)[1].split("// STUDIO_MEDIA_IMPORT_END",1)[0]
    subprocess.run([node,"-e",helper+'''
const assert=require("node:assert/strict");
assert.deepEqual(mediaImportRoute("video/mp4","auto",true,false,"video"),{purpose:"background",mode:"video",source:true});
assert.deepEqual(mediaImportRoute("video/mp4","silent",true,false,"video"),{purpose:"background",mode:"video",source:false});
assert.deepEqual(mediaImportRoute("video/mp4","finished",true,false,"video"),{purpose:"publication",mode:"video",source:false});
assert.deepEqual(mediaImportRoute("image/jpeg","auto",true,false,"video"),{purpose:"background",mode:"video",source:false});
assert.deepEqual(mediaImportRoute("image/png","auto",false,true,"image"),{purpose:"publication",mode:"image",source:false});
assert.deepEqual(mediaImportRoute("image/webp","auto",true,true,"image"),{purpose:"publication",mode:"image",source:false});
assert.throws(()=>mediaImportRoute("video/mp4","auto",false,true,"image"));
assert.throws(()=>mediaImportRoute("image/jpeg","finished",true,false,"video"));
'''],check=True)
    assert source.count('node("button","📎 Завантажити файл")')==1
    assert 'node("button","📎 Завантажити фон (фото / MP4)")' not in source
    assert 'node("button","📎 Імпортувати готовий файл")' not in source
    assert 'await installSourceAudio(plan)' in source


def test_full_source_duration_not_clamped_in_editor():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert "MAX_PROJECT_SECONDS=600" in source
    assert "Math.min(MAX_PROJECT_SECONDS,total-s" in source
    assert "Math.min(MAX_PROJECT_SECONDS,sourceDuration)" in source
    assert 'duration.value=String(plan.duration);saveProjectDuration();duration.dispatchEvent(new Event("input",{bubbles:true}))' in source
    assert "bytes.length>MAX_SOURCE_WAV_BYTES" in source
    assert "await installSourceAudio(plan)" in source
    assert 'await loadMediaAssets(null,asset)' in source


def test_director_model_selection_is_shared_and_used_for_video():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert "directorPanel.append(directorLabel,directorModelInfo)" in source
    assert "directorInfo,selectedModelInfo,btn" in source
    assert "directorInfo,directorMode,btn" not in source
    assert "const chosenMode=directorMode.value" in source
    assert "await planDirectorEffects(chosenMode,targets,speechContext,existingLayers.length>0,false)" in source
    assert "mode,layers:input,speech_context:speechContext" in source
    node=shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    helper=source.split("// STUDIO_DIRECTOR_MODEL_HELPERS_BEGIN",1)[1].split("// STUDIO_DIRECTOR_MODEL_HELPERS_END",1)[0]
    subprocess.run([node,"-e",helper+'''
const assert=require("node:assert/strict");
assert.deepEqual(directorSpeechSample([]),[]);
assert.equal(directorSpeechSample([{text:"a",start:0}]).length,1);
assert.deepEqual(directorSpeechSample(Array.from({length:9},(_,i)=>({text:String(i),start:i}))).map(x=>x.index),[0,4,8]);
assert.equal(directorSpeechSample([{text:"x".repeat(900)}])[0].text.length,300);
'''],check=True)


def test_caption_style_shared_preview_export_and_saved_preferences():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert 'caption_style:captionStyle' in source
    assert 'paintSourceCaption(ctx,w,h,cue.text,captionStyle)' in source
    assert 'localStorage.setItem(captionStyleKey,JSON.stringify(captionStyle))' in source
    assert 'captionEditor.replaceChildren(stylePanel)' in source
    node=shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    helper=source.split("// STUDIO_CAPTION_STYLE_BEGIN",1)[1].split("// STUDIO_CAPTION_STYLE_END",1)[0]
    subprocess.run([node,"-e",helper+'''
const assert=require("node:assert/strict");
assert.equal(normalizeCaptionStyle(null).size,24);
assert.equal(normalizeCaptionStyle({size:100}).size,50);
assert.equal(normalizeCaptionStyle({position:0}).position,.12);
assert.equal(normalizeCaptionStyle({enabled:false}).enabled,false);
assert.equal(normalizeCaptionStyle({color:"bad"}).color,"#ffffff");
assert.equal(normalizeCaptionStyle(captionStylePresets.accent).uppercase,true);
'''],check=True)


def test_semantic_cut_wired_to_actual_editor():
    source=(Path(__file__).resolve().parents[1]/"server/static/js/marketing-publication-center-v1.js").read_text()
    assert 'await buildSemanticPlan(sourcePlan,chosenMode)' in source
    assert '"/ai-director/semantic-plan"' in source
    assert '"/ai-director/semantic-cut"' in source
    assert 'await installSourceAudio(r,old)' in source
    assert 'manualVoiceScope+":director-backup:"' in source
