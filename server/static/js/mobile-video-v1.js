(()=>{
"use strict";
const $=id=>document.getElementById(id);
let state={},draftPassages=[],draftCues=[],removedPassages=[],active=false,polling=false,dirtyPlan=false,videoKey="",seen="",localBusy=false;
let manualDraft={text:"",enabled:true,x:.5,y:.28,size:38},reviewPrompted="";
let sceneDraft={},sceneEditPlan=null,signatureDraft=null;
const running=s=>["normalize","analyze","cut","storyboard","export","preview"].includes(s);
const labels={normalize:"Підготовка відео…",analyze:"Whisper + AI Director · аналіз і монтаж…",cut:"Оновлення монтажу…",storyboard:"DeepSeek · розкадровка та звук…",export:"Рендеринг MP4 на Mac…",preview:"Рендеринг тестового відео…"};
const status=(text,error=false)=>{$("status").textContent=text;$("status").classList.toggle("error",error);};
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const value=id=>$(id).value,num=id=>Number(value(id)),checked=id=>$(id).checked;
const media=(name,download=false)=>"/media/"+state.id+"/"+name+(download?"?download=true":"");
const techniqueNames={kinetic_text:"Кінетичний текст · окремий напис",ui_card:"Інфографіка · UI-картка",split_screen:"Split screen",zoom_blur:"Перехід із розмиттям",background_blur:"Розмитий фон + відеовставка",progress_check:"Галочка / прогрес",cta_pill:"Пілюля",whip_pan:"Whip-pan",text_behind_person:"Текст за людиною",collage:"Колаж",hand_attached_graphic:"Графіка на руці"};
const renderable=["kinetic_text","ui_card","split_screen","zoom_blur","background_blur","progress_check","cta_pill","whip_pan","collage","text_behind_person","hand_attached_graphic"];
const techniqueInputs=new Map();
for(const k of renderable){const l=el("label");l.className="check";const box=el("input");box.type="checkbox";l.append(box,el("span",techniqueNames[k]));$("techniqueControls").append(l);techniqueInputs.set(k,box);box.onchange=()=>{if(box.checked)set("graphics",true);store();invalidate();};}
let trackingBox=null,trackingStart=0,trackingAvailable=null,drag=null;
function tracking(){return {mode:value("trackingMode"),box:value("trackingMode")==="object"?trackingBox:null,start_frame:trackingStart,label:value("trackLabel").trim(),placement:value("trackingMode")==="object"?value("trackPlacement"):"adjacent"};}
function restoreTracking(t){set("trackingMode",t?.mode||"none");set("trackLabel",t?.label||"");set("trackPlacement",t?.placement||"adjacent");$("trackPlacementRow").hidden=value("trackingMode")!=="object";trackingBox=t?.box||null;trackingStart=t?.start_frame||0;$("trackPicker").hidden=true;$("selectTrack").hidden=value("trackingMode")!=="object";$("trackingStatus").textContent=trackingBox?"Об’єкт вибрано · "+(trackingStart/30).toFixed(2)+" с":"";}
function validTracking(){return value("trackingMode")==="none"||(trackingAvailable!==false&&(value("trackingMode")!=="object"||!!trackingBox));}
function trackingChanged(){store();invalidate();controls();}
const settingIds=["goal","target","model","asr","tighten","strongest"];
let builtinPresets={prompts:[],styles:[]};
try{builtinPresets=JSON.parse($("builtinPresets").textContent);}catch{}
const mergePresets=(builtins,items)=>[...new Map([...builtins,...items].map(p=>[p.id,p])).values()];
const isBuiltin=p=>!(/^[a-f0-9]{32}$/.test(p.id));
let presetErrors={};
function presetStatus(key,error){
 if(error)presetErrors[key]=error;else delete presetErrors[key];
 $("presetStatus").textContent=Object.values(presetErrors).join(" · ");
}
const AUTO_STYLE="gladkova-reels-v1";
const quickTopics=builtinPresets.topics||[],quickPalettes=builtinPresets.palettes||[];
function topicGoal(p){return p.id==="auto"?p.text:p.text+" "+defaultGoal();}
function syncQuick(){
 const t=$("quickTopic");t.replaceChildren();
 for(const p of quickTopics){const o=el("option",p.name);o.value=p.id;t.append(o);}
 const custom=el("option","Власне завдання");custom.value="custom";t.append(custom);
 t.value=quickTopics.find(p=>topicGoal(p)===value("goal"))?.id||"custom";
 const picker=$("quickPalette");picker.replaceChildren();
 const own=el("option","Мої кольори");own.value="custom";picker.append(own);
 for(const p of quickPalettes){const o=el("option",p.name);o.value=p.id;picker.append(o);}
 const l=look(),eq=(a,b)=>String(a).toLowerCase()===String(b).toLowerCase();
 picker.value=quickPalettes.find(p=>eq(p.caption,l.captions.color)&&eq(p.caption_bg,l.captions.background)&&p.font===l.captions.font_family)?.id||"custom";
}
function needsAnalysis(){
 if(!state.cut||!state.settings)return false;
 const s=settings();return Object.keys(s).some(k=>k!=="mode"&&s[k]!==state.settings[k]);
}
$("quickTopic").onchange=()=>{
 const p=quickTopics.find(p=>p.id===value("quickTopic"));
 if(p){set("goal",topicGoal(p));store();invalidate();if(state.cut)status("Тему змінено. Змонтуй відео знову.");}
 else{$("advancedMode").checked=true;$("advancedMode").onchange();$("goal").focus();}
};
$("quickPalette").onchange=()=>{
 const p=quickPalettes.find(p=>p.id===value("quickPalette"));
 if(p){for(const [id,key] of [["color","caption"],["background","caption_bg"],["font","font"]])set(id,p[key]);store();invalidate();paintOverlay();}
 else{$("advancedMode").checked=true;$("advancedMode").onchange();$("accentColor").focus();}
};

function defaultGoal(){return builtinPresets.prompts.find(p=>p.id==="gladkova-reels")?.text||"Змонтуй Reels: сильний хук, логічні аргументи, графіка і звук; прибери повтори, збережи справжній CTA.";}
function applyAutoDefaults(){
 const remembered=rememberedStyle(),saved=savedLook();
 selectedStyle=remembered?.id||AUTO_STYLE;
 const p=styles.find(p=>p.id===selectedStyle)||builtinPresets.styles.find(p=>p.id===AUTO_STYLE);
 restoreSettings({goal:lastGoal()||defaultGoal(),target_seconds:45,mode:"deepseek",asr_mode:"turbo",tighten:remembered?.tighten??p?.tighten??true,strongest_first:remembered?.strongest_first??p?.strongest_first??true});
 if(p){
  const next=structuredClone(p.look);
  // Preserve user-selected colors and typography, never implicitly enable a signature.
  if(saved){
   for(const k of ["accent_color","accent_background","accent_opacity","accent_font_family","accent_outline_color"])if(saved[k]!==undefined)next[k]=saved[k];
   for(const k of ["color","background","font_family"])if(saved.captions?.[k]!==undefined)next.captions[k]=saved.captions[k];
  }
  restoreLook(next);
 }
 if(remembered?.id&&saved)restoreLook(saved);
 set("sceneNotes","");
}
$("advancedMode").onchange=()=>{document.body.classList.toggle("advanced-mode",checked("advancedMode"));paintOverlay();paintDirectorProgress(state);};
let selectedStyle="",styles=[...builtinPresets.styles],styleLoading=false,styleSaving=false,methodSaving=false;
const lookIds=["enabled","color","background","size","captionX","position","opacity","font","outline","uppercase","brandEnabled","brand","brandColor","brandBg","brandSize","brandPos","brandOpacity","zoom","master","graphics","accentColor","accentBg","accentOpacity","accentFont","accentOutlineColor","accentSize","accentInterval","soundEffects","wordHighlight","rhythmSeconds"];
function settings(){return {goal:value("goal").trim(),target_seconds:num("target"),mode:"deepseek",asr_mode:value("asr"),tighten:checked("tighten"),strongest_first:checked("strongest"),style_id:selectedStyle};}
function look(){return {captions:{enabled:checked("enabled"),color:value("color"),background:value("background"),size:num("size"),x:num("captionX"),position:num("position"),opacity:num("opacity"),font_family:value("font"),outline:num("outline"),uppercase:checked("uppercase")},brand_enabled:checked("brandEnabled"),brand:value("brand"),brand_color:value("brandColor"),brand_background:value("brandBg"),brand_size:num("brandSize"),brand_position:num("brandPos"),brand_opacity:num("brandOpacity"),zoom:value("zoom"),master:checked("master"),graphics:checked("graphics"),accent_color:value("accentColor"),accent_background:value("accentBg"),accent_opacity:num("accentOpacity"),accent_font_family:value("accentFont"),accent_outline_color:value("accentOutlineColor"),accent_size:num("accentSize"),accent_interval:num("accentInterval"),sound_effects:checked("soundEffects"),word_highlight:checked("wordHighlight"),rhythm_seconds:num("rhythmSeconds"),techniques:[...techniqueInputs].filter(([k,n])=>n.checked).map(([k])=>k)};}
function set(id,v){if(v===undefined)return;const n=$(id);if(n.type==="checkbox")n.checked=!!v;else n.value=v;}
function restoreSettings(s){for(const [id,k] of [["goal","goal"],["target","target_seconds"],["model","mode"],["asr","asr_mode"],["tighten","tighten"],["strongest","strongest_first"]])set(id,k==="mode"?"deepseek":s?.[k]);}
function restoreLook(v){if(v){set("captionX",v.captions?.x??.5);set("brandEnabled",v.brand_enabled??false);set("accentBg",v.accent_background??v.brand_background??"#681f39");set("accentOpacity",v.accent_opacity??220/255);set("accentFont",v.accent_font_family??v.captions?.font_family??"sans");set("accentOutlineColor",v.accent_outline_color??"#000000");}if(v)for(const [k,n] of techniqueInputs)n.checked=(v.techniques||[]).includes(k);for(const k of ["enabled","color","background","size","position","opacity","outline","uppercase"])set(k,v?.captions?.[k]);set("font",v?.captions?.font_family);for(const [id,k] of [["brand","brand"],["brandColor","brand_color"],["brandBg","brand_background"],["brandSize","brand_size"],["brandPos","brand_position"],["brandOpacity","brand_opacity"],["zoom","zoom"],["master","master"],["graphics","graphics"],["accentColor","accent_color"],["accentSize","accent_size"],["accentInterval","accent_interval"],["soundEffects","sound_effects"],["wordHighlight","word_highlight"],["rhythmSeconds","rhythm_seconds"]])set(id,v?.[k]);}
function store(){try{localStorage.setItem("mobile-video-last-style",JSON.stringify({id:selectedStyle,tighten:checked("tighten"),strongest_first:checked("strongest")}));localStorage.setItem("mobile-video-last-goal",value("goal"));localStorage.setItem("mobile-video-look",JSON.stringify(look()));if(state.id)localStorage.setItem("mobile-video-draft:"+state.id,JSON.stringify({settings:settings(),look:look(),cut:state.cut||null,passages:draftPassages,cues:draftCues,removedPassages,dirtyPlan,tracking:tracking(),scene_notes:value("sceneNotes"),manual_text:manualDraft,scene_edits:sceneDraft,scene_edit_plan:sceneEditPlan,signature_layout:signatureDraft}));}catch{}}
function savedLook(){try{return JSON.parse(localStorage.getItem("mobile-video-look")||"null");}catch{return null;}}
function lastGoal(){try{return localStorage.getItem("mobile-video-last-goal");}catch{return null;}}
function readDraft(){try{return JSON.parse(localStorage.getItem("mobile-video-draft:"+state.id)||"null");}catch{return null;}}
function invalidate(){ $("export").hidden=false;$("download").hidden=true;resetGallery();$("renderedPreview").hidden=true;$("qaReport").hidden=true;$("qualityPanel").hidden=true;$("creditsLink").hidden=true;$("storyList").replaceChildren();controls(); }
const phaseNames={source_asr:"Whisper · розпізнавання мовлення",visual:"Аналіз кадрів",rank:"AI Director · відбір реплік",cut_video:"Нарізка відео",cut_audio:"Монтаж звуку",assemble:"Збірка відео та звуку",cut_asr:"Whisper · синхронізація субтитрів",corrections:"Застосування виправлень",scene_plan:"DeepSeek · індивідуальна розкадровка",scene_code:"DeepSeek · написання React-сцен",earshot_select:"Earshot · відбір записів",earshot_review:"Earshot · перевірка міксу",prepare_frames:"Підготовка кадрів",render_graphics:"Remotion · рендеринг сцен",encode:"Кодування MP4",master:"Фінальне зведення звуку",quality:"Контроль якості"};
const pipelines={analyze:["source_asr","visual","rank","cut_video","cut_audio","assemble","cut_asr","corrections"],cut:["cut_video","cut_audio","assemble","cut_asr","corrections"],storyboard:["scene_plan","earshot_select"],preview:["scene_code","prepare_frames","render_graphics","encode","quality"],export:["scene_code","prepare_frames","render_graphics","encode","master","quality","earshot_review"]};
let progressDisconnected=false;
function timeLabel(seconds){
 if(!Number.isFinite(seconds)||seconds<0)return "—";
 const s=Math.ceil(seconds),m=Math.floor(s/60);
 return m?m+" хв "+String(s%60).padStart(2,"0")+" с":s+" с";
}
function progressEstimate(s){
 const p=s.progress||{},operation=running(s.stage)?s.stage:s.last_operation;
 const sequence=s.auto_director&&operation==="analyze"?[...pipelines.analyze,...pipelines.storyboard,...pipelines.preview]:s.auto_director&&operation==="preview"?[...pipelines.storyboard,...pipelines.preview]:pipelines[operation]||[];
 const phases=sequence.filter(k=>k!=="master"||s.operation_master||p.phase==="master"||p.phase_durations?.master!==undefined);
 const completed=s.stage==="ready"&&p.stage==="done";
 const failed=s.stage==="error";
 const index=phases.indexOf(p.phase);
 const fraction=Number.isFinite(p.phase_fraction)?Math.max(0,Math.min(1,p.phase_fraction)):null;
 const overall=completed?100:index>=0?Math.min(99,Math.floor(100*(index+(fraction??0))/phases.length)):null;
 let remaining=null;
 const prior=s.progress_history?.[operation]?.phase_durations||{};
 if(!completed&&!failed&&index>=0){
  const later=phases.slice(index+1);
  const own=Number.isFinite(p.stage_eta_seconds)?p.stage_eta_seconds:Number.isFinite(prior[p.phase])?Math.max(0,prior[p.phase]-(p.phase_seconds||0)):null;
  if(own!==null&&later.every(k=>Number.isFinite(prior[k])))remaining=own+later.reduce((n,k)=>n+prior[k],0);
 }
 return {p,operation,phases,completed,failed,index,fraction,overall,remaining};
}
function paintDirectorProgress(s){
 const model=progressEstimate(s),{p,operation,phases,completed,failed,index,fraction,overall,remaining}=model;
 const host=$("directorProgress");
 host.hidden=!phases.length||(!running(s.stage)&&!failed&&(!completed||!checked("advancedMode")));
 if(host.hidden)return;
 $("directorConnection").hidden=!progressDisconnected;
 $("directorPhase").textContent=completed?"Операцію завершено":failed?"Операцію перервано":phaseNames[p.phase]||"Підготовка до обробки…";
 $("directorPercent").textContent=overall===null?"—":(completed?"100%":"≈ "+overall+"%");
 const bar=$("directorBar");if(overall===null)bar.removeAttribute("value");else bar.value=overall;
 $("directorStep").textContent=completed?"Усі етапи завершені":failed?"Перевір повідомлення про помилку":index>=0?"Етап "+(index+1)+" із "+phases.length+" · загальний прогрес за етапами":"Очікуємо відповідь двигуна";
 const current=$("directorPhaseBar");current.hidden=completed||failed||fraction===null;if(fraction!==null)current.value=Math.round(fraction*100);
 $("directorElapsed").textContent=timeLabel(p.elapsed_seconds);
 $("directorEta").textContent=completed?"Готово":failed?"—":Number.isFinite(p.stage_eta_seconds)?(p.stage_eta_seconds===0?"Завершення…":"≈ "+timeLabel(p.stage_eta_seconds)):"Ще невідомо";
 $("directorTotalEta").textContent=completed||failed?"":remaining!==null?"Орієнтовно до кінця всього процесу: "+timeLabel(remaining)+(index===phases.length-1?"":" (за попереднім запуском)"):"Загальний залишок часу поки невідомий — залежить від наступних етапів.";
 const d=p.details||{};
 let detail="";
 if(!completed&&!failed){
  if(p.stage==="whisper_percent")detail="Whisper: "+d.percent+"% аудіо оброблено";
  else if(p.stage==="whisper_cache")detail="Розшифровку отримано з кешу";
  else if(p.stage==="whisper")detail="Whisper завантажує модель / розпізнає аудіо";
  else if(p.stage==="deepseek_request"&&!d.batch)detail="DeepSeek · "+(d.model||"API")+" · очікуємо відповідь";
  else if(p.stage==="rank_batch"||p.stage==="rank_batch_done"||p.stage==="deepseek_request")detail="DeepSeek · "+(d.batch||"?")+" із "+(d.batches||"?")+" пакетів"+(p.stage==="rank_batch_done"?" завершено":"");
  else if(p.stage==="cut_video_progress")detail="Кадри відео: "+d.done+" / "+d.total;
  else if(p.stage==="cut_audio_progress")detail="Звукові фрагменти: "+d.done+" / "+d.total;
  else if(p.stage==="render_frames")detail="Кадри графіки: "+d.done+" / "+d.total;
  else if(p.stage==="provider_failed")detail="DeepSeek не відповів або повернув некоректний результат.";
 }
 $("directorDetail").textContent=detail;
 const stages=$("directorStages");stages.replaceChildren();
 phases.forEach((phase,i)=>{
  const done=completed||i<index,now=i===index&&!completed;
  const row=el("div",(done?"✓ ":now?"● ":"○ ")+phaseNames[phase]+(now&&fraction!==null?" · "+Math.round(fraction*100)+"%":""));
  row.className=done?"done":now?"current":"";stages.append(row);
 });
}
function controls(){
 const busy=active||localBusy||linkRunning||linkSubmitting||running(state.stage);
 const stale=needsAnalysis();
 for(const id of ["styleSelect","quickTopic","quickPalette"])$(id).disabled=busy;
 $("upload").disabled=busy;$("analyze").disabled=busy||!state.source_duration;
 $("refreshPage").disabled=active||localBusy||linkSubmitting;
 $("applyCut").disabled=busy||!draftPassages.length||!dirtyPlan;
 $("export").disabled=busy||stale||!state.cut||dirtyPlan||!validTracking()||!previewCurrent();
 $("trackingMode").disabled=busy;$("selectTrack").disabled=busy||!state.cut;$("trackLabel").disabled=busy;
 $("retryPreview").hidden=!state.cut;$("retryPreview").textContent=state.preview_render_version!==15?"↻ Перебудувати ефекти нового монтажу":"↻ Оновити лише прев’ю";$("retryPreview").disabled=busy||stale||dirtyPlan||!validTracking();
 $("removeTitle").hidden=!state.cut||!manualDraft.enabled||!manualDraft.text.trim();$("removeTitle").disabled=busy||stale||dirtyPlan||!validTracking();
 $("renderPreview").disabled=busy||!state.preview;$("editPreview").disabled=busy||!state.source_duration;$("editSubtitles").disabled=busy||!state.cut;$("editEffects").disabled=busy||stale||dirtyPlan||!state.preview;$("applyReview").disabled=busy;$("showStoryboard").disabled=busy||stale||!state.cut||dirtyPlan;
 for(const id of ["addRefs","saveRefStyle","addSound","findSounds","importRefUrls","scanReferenceFolder"])$(id).disabled=busy;
 // Reference imports block server work, not local draft editing.
 const editLocked=active||localBusy||running(state.stage);
 for(const n of document.querySelectorAll("#passages input,#passages textarea,#passages select,#passages button,#cues input")){
   const disabled=editLocked||n.dataset.boundary==="1"||(n.dataset.serverAction==="1"&&busy);
   if(n.disabled!==disabled)n.disabled=disabled;
 }
 $("undoDelete").hidden=!removedPassages.length;
 $("undoDelete").disabled=editLocked;
 updatePlanStatus();
 $("progress").hidden=!busy||["analyze","cut","storyboard","export","preview"].includes(state.stage);
 if(state.stage==="normalize")$("progress").removeAttribute("value");
}
async function request(path,body){
 const opts={cache:"no-store",credentials:"same-origin",headers:{"X-Mobile-Editor":"1"}};
 if(body!==undefined){opts.method="POST";opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
 const r=await fetch("/api/mobile/"+path,opts);let data;
 try{data=await r.json();}catch{throw Error("HTTP "+r.status);}
 if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data));
 return data;
}
async function checkRenderEngine(){
 try{const r=await request("render-engine");$("renderEngineStatus").textContent=r.verified?"Remotion 4 · встановлено, тестовий рендер пройдено":r.installed?"Remotion 4 · пакети встановлено, тест рендера ще не підтверджено":"Remotion 4 · не встановлено на Mac";if(r.earshot)$("renderEngineStatus").textContent+=" · Earshot: "+(r.earshot.verified?"моделі перевірено":"не перевірено");}
 catch(e){$("renderEngineStatus").textContent="Не вдалося перевірити рендерер: "+e.message;}
}
$("checkRenderEngine").onclick=()=>void checkRenderEngine();
async function checkVision(){
 try{
  const v=await request("vision/status");trackingAvailable=v.tracking_available;
  $("visionStatus").textContent=(v.available?"Vision-модель підключена":"Vision-сервер не запущено: графічний аналіз недоступний")+" · "+(v.tracking_available?"Трекінг готовий":"Потрібно встановити OpenCV");
 }catch(e){$("visionStatus").textContent=e.message;}finally{controls();}
}
$("checkVision").onclick=()=>void checkVision();
$("trackingMode").onchange=()=>{
 $("selectTrack").hidden=value("trackingMode")!=="object";$("trackPlacementRow").hidden=value("trackingMode")!=="object";$("trackPicker").hidden=true;
 $("trackingStatus").textContent=value("trackingMode")==="object"&&!trackingBox?"Вибери об’єкт рамкою.":"";
 trackingChanged();
};
$("trackLabel").oninput=trackingChanged;$("trackPlacement").onchange=trackingChanged;
$("selectTrack").onclick=()=>{
 const v=$("video");if(v.readyState<2||!state.cut)return;
 v.pause();trackingBox=null;trackingStart=Math.min(Math.max(0,Math.ceil(v.currentTime*30-1e-6)),Math.max(0,Math.ceil(state.duration*30)-1));
 $("trackPicker").hidden=false;$("trackBox").hidden=true;
 $("trackingStatus").textContent="Проведи пальцем по діагоналі навколо об’єкта.";trackingChanged();
};
const surface=$("trackPicker");
function coords(e){const r=surface.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];}
function rectangle(a,b){return [Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.abs(a[0]-b[0]),Math.abs(a[1]-b[1])];}
function showBox(b){const n=$("trackBox");n.hidden=false;for(const [i,k] of ["left","top","width","height"].entries())n.style[k]=(b[i]*100)+"%";}
surface.onpointerdown=e=>{if(drag)return;e.preventDefault();surface.setPointerCapture(e.pointerId);drag={id:e.pointerId,start:coords(e)};showBox(rectangle(drag.start,drag.start));};
surface.onpointermove=e=>{if(drag?.id===e.pointerId)showBox(rectangle(drag.start,coords(e)));};
surface.onpointerup=e=>{
 if(drag?.id!==e.pointerId)return;const b=rectangle(drag.start,coords(e));drag=null;
 if(b[2]<.025||b[3]<.025){$("trackingStatus").textContent="Рамка замала. Виділи об’єкт ще раз.";return;}
 trackingBox=b;surface.hidden=true;$("trackingStatus").textContent="Об’єкт вибрано · "+(trackingStart/30).toFixed(2)+" с. "+(trackingStart>=450?"Після 15 с: перевір у фінальному експорті.":"Перевір тестовим рендером.");trackingChanged();
};
surface.onpointercancel=()=>{drag=null;};
let prompts=[...builtinPresets.prompts],promptSaving=false,promptLoading=false;
function promptMessage(message){$("promptStatus").textContent=message;}
function renderPrompts(){
 const picker=$("promptSelect");
 picker.replaceChildren();
 const empty=el("option","Вибрати промпт…");empty.value="";picker.append(empty);
 for(const [name,items] of [["Готові промпти",prompts.filter(isBuiltin)],["Власні промпти",prompts.filter(p=>!isBuiltin(p))]]){
  if(!items.length)continue;const group=el("optgroup");group.label=name;
  for(const p of items){const option=el("option",p.id===AUTO_STYLE?"AI · адаптивний Reels":p.name);option.value=p.id;group.append(option);}picker.append(group);
 }
 picker.disabled=!prompts.length;
}
async function loadPrompts(){
 if(promptLoading)return;
 promptLoading=true;
 try{const items=await request("prompts");if(!Array.isArray(items))throw Error("Некоректний список промптів");prompts=mergePresets(builtinPresets.prompts,items);presetStatus("prompts","");}
 catch(e){presetStatus("prompts","Власні промпти не оновлено: "+e.message);}
 finally{promptLoading=false;renderPrompts();}
}
$("promptSelect").onchange=()=>{
 const p=prompts.find(p=>p.id===value("promptSelect"));
 if(p){$("goal").value=p.text;syncQuick();store();invalidate();promptMessage("Вибрано: "+p.name);}
 $("promptSelect").value="";
};
$("promptSaveToggle").onclick=()=>{$("promptSavePanel").hidden=false;$("promptName").focus();};
$("promptCancel").onclick=()=>{if(!promptSaving){$("promptSavePanel").hidden=true;$("promptName").value="";}};
$("promptSave").onclick=async()=>{
 if(promptSaving)return;
 const name=value("promptName").trim(),text=value("goal").trim();
 if(!name||text.length<3){promptMessage("Введіть назву і текст промпту.");return;}
 promptSaving=true;$("promptSave").disabled=true;
 try{const p=await request("prompts",{name,text});prompts.push(p);renderPrompts();$("promptName").value="";$("promptSavePanel").hidden=true;store();promptMessage("Збережено: "+p.name);}
 catch(e){promptMessage(e.message);}
 finally{promptSaving=false;$("promptSave").disabled=false;}
};
function styleMessage(message){$("styleStatus").textContent=message;}
function rememberedStyle(){try{return JSON.parse(localStorage.getItem("mobile-video-last-style")||"null");}catch{return null;}}
function renderStyles(){
 const picker=$("styleSelect");picker.replaceChildren();
 const empty=el("option","Мої поточні налаштування");empty.value="";picker.append(empty);
 for(const [name,items] of [["Готові стилі",styles.filter(isBuiltin)],["Власні стилі",styles.filter(p=>!isBuiltin(p))]]){
  if(!items.length)continue;const group=el("optgroup");group.label=name;
  for(const p of items){const option=el("option",p.id===AUTO_STYLE?"AI · адаптивний Reels":p.name);option.value=p.id;group.append(option);}picker.append(group);
 }
 picker.value=styles.some(p=>p.id===selectedStyle)?selectedStyle:"";
 picker.disabled=false;
 const profile=styles.find(p=>p.id===selectedStyle);
 $("updateStyle").hidden=!/^[a-f0-9]{32}$/.test(selectedStyle);
 if(profile)$("styleGuidance").value=profile.guidance;
 $("styleDescription").textContent=profile?.description||"";
 syncQuick();
}
async function loadStyles(){
 if(styleLoading)return;styleLoading=true;
 try{
   const [items,method]=await Promise.allSettled([request("styles"),request("method")]);
   if(items.status==="fulfilled"&&Array.isArray(items.value)){styles=mergePresets(builtinPresets.styles,items.value);presetStatus("styles","");}
   else presetStatus("styles","Власні стилі не оновлено. Готові стилі доступні.");
   if(method.status==="fulfilled"){set("methodRules",method.value.rules);set("wordPause",method.value.word_pause);set("sentencePause",method.value.sentence_pause);presetStatus("method","");}
   else presetStatus("method","Не вдалося отримати постійні правила.");
 }catch(e){presetStatus("styles",e.message);}
 finally{styleLoading=false;renderStyles();}
}
$("styleSelect").onchange=()=>{
 selectedStyle=value("styleSelect");
 const p=styles.find(p=>p.id===selectedStyle);
 $("updateStyle").hidden=!/^[a-f0-9]{32}$/.test(selectedStyle);
 $("styleGuidance").value=p?.guidance||"";
 if(p){
  const current=look();
  // Built-in editorial presets apply rhythm and effects, not someone else's brand.
  const next=isBuiltin(p)?{...p.look,brand_enabled:current.brand_enabled,brand:current.brand,brand_color:current.brand_color,brand_background:current.brand_background,brand_opacity:current.brand_opacity,brand_position:current.brand_position,brand_size:current.brand_size,accent_color:current.accent_color,accent_background:current.accent_background,accent_opacity:current.accent_opacity,accent_font_family:current.accent_font_family,accent_outline_color:current.accent_outline_color,captions:{...p.look.captions,color:current.captions.color,background:current.captions.background,font_family:current.captions.font_family}}:p.look;
  restoreLook({...next,graphics:true});set("tighten",p.tighten);set("strongest",p.strongest_first);
 }
 $("styleDescription").textContent=p?.description||"";
 syncQuick();store();invalidate();paintOverlay();if(state.cut)status("Стиль змінено. Змонтуй відео знову.");styleMessage(p?"Застосовано: "+p.name:"Власні поточні налаштування.");
};
$("saveStyle").onclick=async()=>{
 if(styleSaving)return;
 const name=value("styleName").trim();if(!name){styleMessage("Введіть назву стилю.");return;}
 styleSaving=true;$("saveStyle").disabled=true;
 try{
   const p=await request("styles",{name,guidance:value("styleGuidance").trim(),look:look(),tighten:checked("tighten"),strongest_first:checked("strongest")});
   styles.push(p);selectedStyle=p.id;renderStyles();$("styleName").value="";store();styleMessage("Стиль збережено: "+p.name);
 }catch(e){styleMessage(e.message);}
 finally{styleSaving=false;$("saveStyle").disabled=false;}
};
$("updateStyle").onclick=async()=>{
 if(styleSaving)return;const p=styles.find(p=>p.id===selectedStyle);if(!p||!/^[a-f0-9]{32}$/.test(p.id))return;
 styleSaving=true;$("updateStyle").disabled=true;
 try{
  const result=await request("styles/"+p.id,{name:value("styleName").trim()||p.name,guidance:value("styleGuidance").trim(),look:look(),tighten:checked("tighten"),strongest_first:checked("strongest")});
  styles=styles.map(s=>s.id===result.id?result:s);renderStyles();$("styleName").value="";store();styleMessage("Стиль оновлено: "+result.name);
 }catch(e){styleMessage(e.message);}
 finally{styleSaving=false;$("updateStyle").disabled=false;}
};
$("saveRule").onclick=async()=>{
 const rule=value("rememberRule").trim();if(rule.length<3){$("rememberStatus").textContent="Опиши правило.";return;}
 if(methodSaving)return;methodSaving=true;$("saveRule").disabled=true;
 try{const method=await request("method/remember",{rule});set("methodRules",method.rules);$("rememberRule").value="";$("rememberStatus").textContent="Правило збережено для наступних аналізів.";}
 catch(e){$("rememberStatus").textContent=e.message;}
 finally{methodSaving=false;$("saveRule").disabled=false;}
};
$("saveMethod").onclick=async()=>{
 if(methodSaving)return;methodSaving=true;$("saveMethod").disabled=true;
 try{await request("method",{rules:value("methodRules").trim(),word_pause:num("wordPause"),sentence_pause:num("sentencePause")});styleMessage("Постійні правила збережено. Діють при наступному аналізі.");}
 catch(e){styleMessage(e.message);}
 finally{methodSaving=false;$("saveMethod").disabled=false;}
};
let refs=[],sounds=[],selectedRefs=new Set(),linkRunning=false,linkPolling=false,linkSubmitting=false,linkJobKey="",linkSeenDone=new Set();
function renderRefs(){
 const host=$("refList");host.replaceChildren();
 for(const r of refs){
  const l=el("label");l.className="check";const box=el("input");box.type="checkbox";box.checked=selectedRefs.has(r.id);
  box.onchange=()=>{if(box.checked&&selectedRefs.size>=6){box.checked=false;styleMessage("Вибери до 6 референсів.");return;}if(box.checked)selectedRefs.add(r.id);else selectedRefs.delete(r.id);};
  const text=el("span",r.name+(r.vision?.provider==="chatgpt_manual"?" · перевірений референс":"")+(Number.isFinite(r.median_scene_seconds)?" · зміна кадру ≈ "+r.median_scene_seconds+" с":"")+(Number.isFinite(r.words_per_minute)?" · "+r.words_per_minute+" слів/хв":"")+(Number.isFinite(r.lufs)?" · "+r.lufs+" LUFS":""));l.append(box,text);host.append(l);
  if(r.source_url){const a=el("a","Відкрити оригінал");a.href=r.source_url;a.target="_blank";a.rel="noopener noreferrer";a.style.color="#c4b5fd";host.append(a);}
  const vision=r.vision;
  if(vision?.status==="analyzed"){
   const detail=el("details"),kinds=[...new Set(vision.events.map(e=>e.technique))];
   detail.append(el("summary","Графічні прийоми · "+vision.sampled_windows+" груп кадрів"));
   detail.append(el("p",kinds.length?kinds.map(k=>techniqueNames[k]||k).join(", "):"Не розпізнано впевнено."));
   for(const e of vision.events)detail.append(el("p",e.time.toFixed(2)+" с · "+(techniqueNames[e.technique]||e.technique)+" · "+e.evidence));
   host.append(detail);
  }else host.append(el("p",vision?.status==="error"?"Vision-помилка: "+vision.error:"Графічний аналіз відсутній. Підключи модель і повтори імпорт."));
 }
}
function renderSounds(){
 const host=$("soundList");host.replaceChildren();
 for(const s of sounds){const row=el("div");row.className="passage";const audio=el("audio");audio.controls=true;audio.preload="none";audio.src="/sound/"+s.id+".wav";audio.style.width="100%";row.append(el("p",s.kind+" · "+s.name+" · "+s.license),audio);host.append(row);}
}
async function loadLibraries(){
 try{const p=await request("reference-folder");$("referenceFolderPath").textContent="Mac: "+p.path+" · common або папка вибраного стилю";}catch(e){$("referenceFolderPath").textContent=e.message;}
 try{const [r,s]=await Promise.all([request("references"),request("sounds")]);refs=r;sounds=s;renderRefs();renderSounds();}
 catch(e){styleMessage("Бібліотеки: "+e.message);}
}
async function uploadMedia(path,file){
 const r=await fetch("/api/mobile/"+path,{method:"POST",headers:{"X-Mobile-Editor":"1","Content-Type":"application/octet-stream"},body:file,credentials:"same-origin"});
 let data;try{data=await r.json();}catch{throw Error("HTTP "+r.status);}
 if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data));
 return data;
}
function paintLinkJob(job){
 const host=$("refLinkStatus");host.replaceChildren();
 linkRunning=job.stage==="running";
 if(!job.id){controls();return;}
 if(linkJobKey!==job.id){linkJobKey=job.id;linkSeenDone=new Set();}
 const labels={queued:"У черзі",analyzing:"Отримання відео та AI-аналіз",done:"Готово",error:"Помилка"};
 host.append(el("p",linkRunning?"Аналіз на Mac триває…":job.stage==="interrupted"?"Аналіз перервано. Повтори імпорт незавершених посилань.":"Аналіз посилань завершено."));
 for(const item of job.items||[]){
  host.append(el("p",(labels[item.status]||item.status)+" · "+(item.name||item.url)+(item.error?" — "+item.error:item.vision_status&&item.vision_status!=="analyzed"?" — Vision: "+item.vision_status:"")));
 }
 controls();
}
async function refreshLinkJob(){
 if(linkPolling||linkSubmitting)return;linkPolling=true;
 try{
  const job=await request("reference-links");paintLinkJob(job);
  const completed=(job.items||[]).filter(i=>i.status==="done"&&!linkSeenDone.has(i.reference_id));
  if(completed.length){
   refs=await request("references");
   for(const i of completed){linkSeenDone.add(i.reference_id);if(selectedRefs.size<6)selectedRefs.add(i.reference_id);}
   renderRefs();
  }
 }catch(e){if(linkRunning)$("refLinkStatus").textContent="Зв’язок із Mac перервано. Стан буде відновлено після підключення.";}
 finally{linkPolling=false;}
}
$("scanReferenceFolder").onclick=async()=>{
 if(linkSubmitting||linkRunning||active||localBusy||running(state.stage))return;
 linkSubmitting=true;controls();
 try{paintLinkJob(await request("reference-folder",{}));}
 catch(e){$("refLinkStatus").textContent=e.message;}
 finally{linkSubmitting=false;controls();void refreshLinkJob();}
};
$("importRefUrls").onclick=async()=>{
 if(linkSubmitting||linkRunning||active||localBusy||running(state.stage))return;
 const urls=value("refUrls").split(/\s+/).filter(Boolean);
 if(!urls.length||urls.length>6){$("refLinkStatus").textContent="Встав від 1 до 6 посилань, кожне з нового рядка.";return;}
 linkSubmitting=true;controls();
 try{
  const job=await request("reference-links",{urls,asr_mode:value("asr")});
  paintLinkJob(job);
 }catch(e){$("refLinkStatus").textContent=e.message;}
 finally{linkSubmitting=false;controls();void refreshLinkJob();}
};
$("addRefs").onclick=()=>$("refFiles").click();
$("refFiles").onchange=async()=>{
 const files=[...$("refFiles").files].slice(0,6);$("refFiles").value="";if(!files.length||active||localBusy||running(state.stage))return;
 localBusy=true;controls();
 try{
  for(const [i,file] of files.entries()){
   styleMessage("Аналіз референса "+(i+1)+"/"+files.length+" · "+file.name);
   const p=await uploadMedia("references?"+new URLSearchParams({name:file.name,asr_mode:value("asr")}),file);
   refs.push(p);if(selectedRefs.size<6)selectedRefs.add(p.id);renderRefs();
  }
  styleMessage("Референси проаналізовано. Введи назву стилю та збережи.");
 }catch(e){styleMessage(e.message);}
 finally{localBusy=false;controls();}
};
$("saveRefStyle").onclick=async()=>{
 const name=value("styleName").trim();if(!name||!selectedRefs.size){styleMessage("Введи назву стилю та вибери референси.");return;}
 if(styleSaving)return;styleSaving=true;localBusy=true;controls();
 try{
  const p=await request("reference-style",{name,guidance:value("styleGuidance").trim(),look:look(),tighten:checked("tighten"),strongest_first:checked("strongest"),reference_ids:[...selectedRefs]});
  styles.push(p);selectedStyle=p.id;renderStyles();restoreLook(p.look);$("styleName").value="";store();invalidate();paintOverlay();
  const v=p.measurements.vision;styleMessage("Стиль створено · "+p.measurements.count+" референсів · зміна кадру ≈ "+p.measurements.scene_seconds+" с."+ (v?" Графіка: "+v.analyzed_references+" проаналізовано; "+(v.renderable.map(k=>techniqueNames[k]||k).join(", ")||"немає прийомів")+(v.unsupported.length?". Ще не відтворюються: "+v.unsupported.map(k=>techniqueNames[k]||k).join(", "):""):""));
 }catch(e){styleMessage(e.message);}
 finally{styleSaving=false;localBusy=false;controls();}
};
$("findSounds").onclick=async()=>{
 if(localBusy)return;localBusy=true;controls();const host=$("soundSearch");host.textContent="Пошук записів…";
 try{
  const rows=await request("openverse?"+new URLSearchParams({kind:value("soundKind")}));host.replaceChildren();
  if(!rows.length)host.textContent="Не знайдено записів із потрібними ліцензіями.";
  for(const row of rows){
   const entry=el("div");entry.className="passage";
   const a=el("a",row.name+" · "+row.license);a.href=row.url;a.target="_blank";a.rel="noopener noreferrer";a.style.color="#c4b5fd";
   const b=el("button","Вибрати дані запису");b.onclick=()=>{set("soundName",row.name);set("soundLicense",row.license);set("soundAuthor",row.author);set("soundUrl",row.url);$("soundStatus").textContent="Завантаж файл з джерела, перевір ліцензію та додай запис.";};
   entry.append(a,b);host.append(entry);
  }
 }catch(e){host.textContent=e.message;}finally{localBusy=false;controls();}
};
$("addSound").onclick=()=>{if(!value("soundName").trim()){$("soundStatus").textContent="Введи назву запису.";return;}$("soundFile").click();};
$("soundFile").onchange=async()=>{
 const file=$("soundFile").files[0];$("soundFile").value="";if(!file||localBusy||running(state.stage))return;
 localBusy=true;controls();$("soundStatus").textContent="Додавання запису…";
 try{const p=await uploadMedia("sounds?"+new URLSearchParams({kind:value("soundKind"),name:value("soundName"),license:value("soundLicense"),author:value("soundAuthor"),url:value("soundUrl")}),file);sounds.push(p);renderSounds();$("soundStatus").textContent="Збережено: "+p.name;}
 catch(e){$("soundStatus").textContent=e.message;}finally{localBusy=false;controls();}
};
function directorBody(){const edits=sceneEditPlan===state.director_plan_key?sceneDraft:{};return {look:look(),captions:draftCues,tracking:tracking(),scene_notes:value("sceneNotes"),manual_text:manualDraft,scene_edits:edits,scene_edit_plan:Object.keys(edits).length?sceneEditPlan:null,signature_layout:signatureDraft};}
function canonical(v){if(Array.isArray(v))return v.map(canonical);if(v&&typeof v==="object")return Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])]));return v;}
function previewCurrent(){return state.preview_render_version===15&&!!state.preview&&!!state.preview_request&&JSON.stringify(canonical(state.preview_request))===JSON.stringify(canonical(directorBody()));}
function copySelect(from,to){const target=$(to);target.replaceChildren(...Array.from($(from).children,n=>n.cloneNode(true)));target.value=value(from);}
function reviewText(){return {text:value("manualText").trim(),enabled:checked("manualEnabled"),x:num("manualX"),y:num("manualY"),size:num("manualSize")};}
function paintReviewTitle(){
 const title=reviewText(),n=$("reviewTitle"),c=reviewCaptionStyle(),canvas=$("reviewCanvas");
 n.hidden=!title.enabled||!title.text;if(n.hidden)return;
 n.textContent=c.uppercase?title.text.toUpperCase():title.text;
 const scale=canvas.clientWidth/1080;if(!scale)return;
 n.style.fontFamily=c.font_family==="serif"?"Georgia, Times New Roman, serif":"Arial, Helvetica, sans-serif";
 n.style.fontSize=title.size*2*scale+"px";n.style.maxWidth=880*scale+"px";n.style.boxSizing="border-box";n.style.fontWeight="700";
 n.style.padding=8*scale+"px "+18*scale+"px";n.style.borderRadius=13*scale+"px";
 n.style.color=c.color;n.style.background=c.background+Math.round(c.opacity*255).toString(16).padStart(2,"0");
 n.style.webkitTextStroke=c.outline*2*scale+"px "+c.background;
 n.style.transform="none";n.style.left="0";n.style.top="0";
 const w=n.offsetWidth/scale,h=n.offsetHeight/scale,preferred={x:title.x*1080,y:title.y*1920};
 const half=Math.ceil(c.size*2*1.15/2+8+2*c.outline+24),center=c.position*1920;
 const bands=c.enabled&&draftCues.length?[[84,Math.min(1685,center-half-22)],[Math.max(84,center+half+22),1685]]:[[84,1685]];
 const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
 const candidates=bands.filter(([a,b])=>b-a>=72).map(([a,b])=>{
  const s=Math.min(1,952/Math.max(1,w),(b-a)/Math.max(1,h),620/Math.max(1,h));
  const x=clamp(preferred.x-w*s/2,64,1016-w*s),y=clamp(preferred.y-h*s/2,a,b-h*s);
  return {s,x,y,score:s-Math.hypot(x+w*s/2-preferred.x,y+h*s/2-preferred.y)/3000};
 }).sort((a,b)=>b.score-a.score);
 const fit=candidates[0];
 n.hidden=!fit||fit.s<.12;if(n.hidden)return;
 n.style.left=fit.x*scale+"px";n.style.top=fit.y*scale+"px";n.style.transformOrigin="top left";n.style.transform="scale("+fit.s+")";
}
const reviewCaptionFields={reviewCapEnabled:"enabled",reviewCapColor:"color",reviewCapBg:"background",reviewCapSize:"size",reviewCapX:"captionX",reviewCapY:"position",reviewCapOpacity:"opacity",reviewCapFont:"font",reviewCapOutline:"outline",reviewCapUpper:"uppercase",reviewCapHighlight:"wordHighlight"};
function reviewCaptionStyle(){
 return {enabled:checked("reviewCapEnabled"),color:value("reviewCapColor"),background:value("reviewCapBg"),size:num("reviewCapSize"),x:num("reviewCapX"),position:num("reviewCapY"),opacity:num("reviewCapOpacity"),font_family:value("reviewCapFont"),outline:num("reviewCapOutline"),uppercase:checked("reviewCapUpper")};
}
function copyCaptionControls(){
 for(const [id,original] of Object.entries(reviewCaptionFields))set(id,$(original).type==="checkbox"?checked(original):value(original));
 set("reviewCapPreset","custom");
}
function applyCaptionControls(){
 for(const [id,original] of Object.entries(reviewCaptionFields))set(original,$(id).type==="checkbox"?checked(id):value(id));
}
function paintReviewCaption(){
 const c=reviewCaptionStyle(),v=$("reviewVideo"),n=$("reviewCaption"),zone=$("reviewCaptionZone");
 const activeCue=draftCues.find(x=>x.start<=v.currentTime&&v.currentTime<x.end),cue=activeCue||(v.paused?draftCues[0]:null);
 paintReviewTitle();
 zone.hidden=!c.enabled||!draftCues.length;
 const half=Math.ceil(c.size*2*1.15/2+8+2*c.outline+24);
 zone.style.top=Math.max(0,c.position*100-half/19.2)+"%";
 zone.style.height=(Math.min(100,c.position*100+half/19.2)-Math.max(0,c.position*100-half/19.2))+"%";
 n.hidden=!c.enabled||!cue;
 $("reviewCaptionHint").textContent=!draftCues.length?"У цьому відео немає розпізнаного мовлення. Для власного напису використай правки тексту.":activeCue?"Перетягни субтитри пальцем. Пунктир — зона без AI-графіки.":"На паузі показано зразок субтитрів. Пунктир — зона без AI-графіки.";
 if(n.hidden)return;
 const label=c.uppercase?cue.text.toUpperCase():cue.text;
 const scale=$("reviewCanvas").clientWidth/1080,max=Math.min(850,2*Math.min(c.x,1-c.x)*1080-48);
 n.style.left=c.x*100+"%";n.style.top=c.position*100+"%";
 n.style.fontFamily=c.font_family==="serif"?"Georgia, Times New Roman, serif":"Arial, Helvetica, sans-serif";
 n.style.fontSize=Math.min(c.size*2,max/Math.max(1,label.length*.56))*scale+"px";
 n.style.maxWidth=(max+36)*scale+"px";n.style.padding=(8*scale)+"px "+(18*scale)+"px";
 n.style.color=c.color;n.style.background=c.background+Math.round(c.opacity*255).toString(16).padStart(2,"0");
 n.style.webkitTextStroke=(c.outline*2*scale)+"px "+c.background;
 n.textContent=label;
 if(checked("reviewCapHighlight")&&activeCue){
  const words=(state.words||[]).filter(w=>cue.start<=w.start+1e-6&&w.end<=cue.end+1e-6);
  if(words.length&&words.map(w=>w.text).join(" ")===cue.text){
   n.replaceChildren();words.forEach((w,i)=>{if(i)n.append(document.createTextNode(" "));const span=el("span",c.uppercase?w.text.toUpperCase():w.text);span.style.opacity=v.currentTime>=w.start?"1":".45";n.append(span);});
  }
 }
}
function setReviewCaptionPosition(x,y){set("reviewCapX",x);set("reviewCapY",y);paintReviewCaption();}
$("reviewCapTop").onclick=()=>setReviewCaptionPosition(num("reviewCapX"),.16);
$("reviewCapMiddle").onclick=()=>setReviewCaptionPosition(num("reviewCapX"),.5);
$("reviewCapBottom").onclick=()=>setReviewCaptionPosition(num("reviewCapX"),.82);
$("reviewCapCenter").onclick=()=>setReviewCaptionPosition(.5,num("reviewCapY"));
$("reviewCapPreset").onchange=()=>{
 const preset=value("reviewCapPreset");
 const options={clean:{reviewCapOpacity:0,reviewCapOutline:0,reviewCapFont:"sans",reviewCapHighlight:false},solid:{reviewCapOpacity:.765,reviewCapOutline:0,reviewCapFont:"sans",reviewCapHighlight:false},outline:{reviewCapOpacity:0,reviewCapOutline:2,reviewCapFont:"sans",reviewCapHighlight:false},karaoke:{reviewCapOpacity:.65,reviewCapOutline:0,reviewCapFont:"sans",reviewCapHighlight:true},serif:{reviewCapOpacity:.3,reviewCapOutline:0,reviewCapFont:"serif",reviewCapHighlight:false}};
 for(const [id,v] of Object.entries(options[preset]||{}))set(id,v);
 paintReviewCaption();
};
for(const id of Object.keys(reviewCaptionFields))$(id).addEventListener("input",()=>{if(!["reviewCapX","reviewCapY","reviewCapEnabled"].includes(id))set("reviewCapPreset","custom");paintReviewCaption();});
for(const event of ["timeupdate","seeked","loadeddata","pause","play"])$("reviewVideo").addEventListener(event,paintReviewCaption);
let captionPointer=null;
$("reviewCaption").onpointerdown=e=>{e.preventDefault();captionPointer=e.pointerId;$("reviewCaption").setPointerCapture(e.pointerId);};
$("reviewCaption").onpointermove=e=>{if(captionPointer!==e.pointerId)return;const b=$("reviewCanvas").getBoundingClientRect();setReviewCaptionPosition(Math.max(.15,Math.min(.85,(e.clientX-b.left)/b.width)),Math.max(.12,Math.min(.86,(e.clientY-b.top)/b.height)));};
for(const event of ["pointerup","pointercancel","lostpointercapture"])$("reviewCaption").addEventListener(event,()=>{captionPointer=null;});
function openReview(subtitlesOnly=false){
 if(!state.source_duration||running(state.stage))return;
 $("reviewDialog").classList.toggle("subtitle-mode",subtitlesOnly===true);
 copyCaptionControls();
 copySelect("styleSelect","reviewStyle");copySelect("quickTopic","reviewTopic");copySelect("quickPalette","reviewPalette");
 set("reviewGoal",value("goal"));set("reviewNotes",value("sceneNotes"));
 for(const [id,key] of [["manualText","text"],["manualEnabled","enabled"],["manualX","x"],["manualY","y"],["manualSize","size"]])set(id,manualDraft[key]);
 $("reviewHeading").textContent=subtitlesOnly?"Єдиний стиль відео":state.needs_text?"Який текст додати до відео?":"Правки до відео";
 $("reviewHint").textContent=state.needs_text?"Whisper не знайшов мовлення. Введи власний напис; AI не вигадуватиме текст.":"Перемісти напис пальцем на вихідному кадрі. Ефекти перевір у готовому прев’ю після застосування.";
 $("reviewError").textContent="";
 const v=$("reviewVideo"),src=media(state.cut||"source.mp4");
 if(v.getAttribute("src")!==src)v.src=src;
 if(!$("reviewDialog").open)$("reviewDialog").showModal();
 $("reviewDialog").scrollTop=0;paintReviewTitle();paintReviewCaption();if(state.needs_text)$("manualText").focus();
}
$("editPreview").onclick=()=>openReview();
$("editSubtitles").onclick=()=>openReview(true);
$("retryPreview").onclick=()=>void operation("auto-preview",directorBody());
$("closeReview").onclick=()=>$("reviewDialog").close();
$("reviewDialog").addEventListener("close",()=>$("reviewVideo").pause());
$("reviewTopic").onchange=()=>{const p=quickTopics.find(p=>p.id===value("reviewTopic"));if(p)set("reviewGoal",topicGoal(p));};
$("reviewGoal").oninput=()=>{const p=quickTopics.find(p=>topicGoal(p)===value("reviewGoal"));set("reviewTopic",p?.id||"custom");};
for(const id of ["manualEnabled","manualX","manualY","manualSize"])$(id).addEventListener("input",paintReviewTitle);
$("manualText").addEventListener("input",()=>{if(value("manualText").trim())set("manualEnabled",true);paintReviewTitle();});
$("clearTitle").onclick=()=>{set("manualEnabled",false);paintReviewTitle();};
$("removeTitle").onclick=()=>{
 if(!state.cut||needsAnalysis()||dirtyPlan||running(state.stage))return;
 manualDraft={...manualDraft,enabled:false};store();invalidate();void operation("auto-preview",directorBody());
};
$("reviewPalette").onchange=()=>{
 const p=quickPalettes.find(p=>p.id===value("reviewPalette"));
 if(p){set("reviewCapColor",p.caption);set("reviewCapBg",p.caption_bg);set("reviewCapFont",p.font);set("reviewCapPreset","custom");}
 paintReviewCaption();
};
let titlePointer=null;
$("reviewTitle").onpointerdown=e=>{e.preventDefault();titlePointer=e.pointerId;$("reviewTitle").setPointerCapture(e.pointerId);};
$("reviewTitle").onpointermove=e=>{if(titlePointer!==e.pointerId)return;const b=$("reviewCanvas").getBoundingClientRect();set("manualX",Math.max(.12,Math.min(.88,(e.clientX-b.left)/b.width)));set("manualY",Math.max(.08,Math.min(.86,(e.clientY-b.top)/b.height)));paintReviewTitle();};
for(const ev of ["pointerup","pointercancel","lostpointercapture"])$("reviewTitle").addEventListener(ev,()=>{titlePointer=null;});
function startMontage(){if(settings().goal.length<3)set("goal",defaultGoal());void operation("auto-analyze",{settings:settings(),look:look(),scene_notes:value("sceneNotes"),manual_text:manualDraft,signature_layout:signatureDraft});}
$("applyReview").onclick=()=>{
 if(dirtyPlan){$("reviewError").textContent="Спочатку застосуй правки до фрагментів у налаштуваннях.";return;}
 if($("reviewDialog").classList.contains("subtitle-mode")){
  // This action never launches auto-analyze. Pending editorial changes
  // are applied separately, so a caption edit cannot trigger a new AI cut.
  if(needsAnalysis()){$("reviewError").textContent="Є незастосовані зміни теми або стилю монтажу. Застосуй їх окремо або поверни попередній стиль.";return;}
  applyCaptionControls();syncQuick();store();$("reviewDialog").close();
  if(previewCurrent())return;
  invalidate();void operation("auto-preview",directorBody());return;
 }
 const title=reviewText();
 if(state.silent_source&&title.enabled&&!title.text){$("reviewError").textContent="Введи текст для відео без мовлення.";return;}
 if(value("reviewStyle")!==value("styleSelect")){set("styleSelect",value("reviewStyle"));$("styleSelect").onchange();}
 const goal=value("reviewGoal").trim();set("goal",goal.length>=3?goal:defaultGoal());set("sceneNotes",value("reviewNotes"));
 if(value("reviewPalette")!=="custom"&&value("reviewPalette")!==value("quickPalette")){set("quickPalette",value("reviewPalette"));$("quickPalette").onchange();}
 manualDraft=title;applyCaptionControls();syncQuick();store();$("reviewDialog").close();
 if(!needsAnalysis()&&previewCurrent())return;
 invalidate();
 if(!state.cut||needsAnalysis())startMontage();
 else void operation("auto-preview",directorBody());
};
$("showStoryboard").onclick=()=>{if(!state.cut)return;$("storyList").textContent="Мовна модель створює сцени й підбирає реальні звуки…";void operation("storyboard",directorBody());};
$("sceneNotes").oninput=()=>{store();invalidate();};
function effectCatalog(){
 const rows=state.scene_edit_catalog_plan&&state.scene_edit_catalog_plan===state.director_plan_key?state.scene_edit_catalog:state.director_storyboard;
 const layout=new Map((state.preview_qa?.scene_layout?.scenes||[]).map(r=>[r.scene_id,r]));
 return (rows||[]).filter(e=>e.kind!=="cut"&&/^scene-\d{4}$/.test(e.scene_id)).map(e=>({...layout.get(e.scene_id),...e}));
}
const sceneDefaults=()=>({enabled:true,x:null,y:null,scale:1,opacity:1,start_frame:null,end_frame:null,enter_frames:null,exit_frames:null});
const textLayerNames={caption:"Субтитри",title:"Заголовок",signature:"Підпис"};
const textLayerNodes={caption:"sceneCaptionExample",title:"sceneTitleExample",signature:"sceneSignatureExample"};
const cap=(n,min,max)=>Math.max(min,Math.min(max,n));
let sceneWorking={},sceneRows=[],sceneDialogPlan=null,sceneDialogPreview=null,scenePlayback=false,sceneSeek=0,sceneDrag=null,layerWorking=null,layerOriginal=null,sceneFrameIndex=0;
function layerId(){return value("sceneSelect");}
function isTextLayer(id=layerId()){return Object.hasOwn(textLayerNames,id);}
function selectedEffect(){return sceneRows.find(e=>e.scene_id===layerId());}
function effectEdit(e){return {...sceneDefaults(),...(sceneWorking[e.scene_id]||{})};}
function effectBox(e){return e.thumbnail_box||e.sample_box||{x:270,y:500,w:540,h:260};}
function effectInterval(e){const edit=effectEdit(e);return [edit.start_frame??e.start_frame,edit.end_frame??e.end_frame];}
function effectCenter(e){const edit=effectEdit(e),box=effectBox(e);return {x:edit.x??(box.x+box.w/2)/1080,y:edit.y??(box.y+box.h/2)/1920};}
function totalSceneFrames(){return Math.max(1,Math.round(state.duration*30));}
function sceneFrame(e){const [start,end]=effectInterval(e),sample=e.thumbnail_frame??e.sample_frame??Math.floor((start+end)/2);return cap(sample,start,Math.max(start,end-1));}
function canvasEffect(){
 const selected=selectedEffect();
 const active=sceneRows.filter(e=>e.text_mode!=="caption_accent"&&effectInterval(e)[0]<=sceneFrameIndex&&sceneFrameIndex<effectInterval(e)[1]);
 return active.find(e=>e.scene_id===selected?.scene_id)||active.find(e=>effectEdit(e).enabled)||active[0]||null;
}
function layerTextState(id){
 if(id==="caption")return {...layerWorking.captions,y:layerWorking.captions.position,text:draftCues.find(q=>q.start<=sceneFrameIndex/30&&sceneFrameIndex/30<q.end)?.text||""};
 if(id==="title")return layerWorking.manual;
 return {...layerWorking.signature,enabled:layerWorking.brand_enabled,text:layerWorking.brand};
}
function layerLimits(id){
 if(id==="caption")return {x:[.15,.85],y:[.12,.86],size:[14,50]};
 if(id==="title")return {x:[.12,.88],y:[.08,.86],size:[18,70]};
 return {x:[.12,.88],y:[.05,.88],size:[14,50]};
}
function patchText(id,patch){
 if(id==="caption"){const {y,...rest}=patch;Object.assign(layerWorking.captions,rest);if(y!==undefined)layerWorking.captions.position=y;}
 else if(id==="title")Object.assign(layerWorking.manual,patch);
 else{const {text,enabled,...rest}=patch;Object.assign(layerWorking.signature,rest);if(text!==undefined)layerWorking.brand=text;if(enabled!==undefined)layerWorking.brand_enabled=enabled;}
}
function seekSceneVideo(src,frame,play=false){
 const v=$("sceneVideo");sceneSeek=frame/30;v.pause();v.controls=play;
 if(v.getAttribute("src")!==src){v.src=src;v.load();}
 else if(v.readyState>=1){v.currentTime=Math.min(sceneSeek,Math.max(0,v.duration-.01));if(play)v.play().catch(()=>{});}
}
$("sceneVideo").addEventListener("loadedmetadata",()=>{const v=$("sceneVideo");if(!$("sceneDialog").open)return;v.currentTime=Math.min(sceneSeek,Math.max(0,v.duration-.01));if(scenePlayback)v.play().catch(()=>{});});
function showSceneCanvas(){
 $("scenePlay").textContent=scenePlayback?"✎ Повернутися до редагування кадру":"▶ Переглянути готову анімацію";
 $("scenePlayhead").disabled=scenePlayback;
 seekSceneVideo(media(scenePlayback?state.preview:state.cut),sceneFrameIndex,scenePlayback);
 paintEffect();
}
function updateSceneTiming(){
 const e=selectedEffect();if(!e)return;const edit=effectEdit(e),[start,end]=effectInterval(e),len=Math.max(1,end-start);
 const motion=state.preview_qa?.motion_profile||{},a=edit.enter_frames??Math.min(motion.enter_frames??7,Math.max(1,Math.floor(len/2))),b=edit.exit_frames??Math.min(motion.exit_frames??6,Math.max(1,Math.floor(len/2)));
 $("sceneStartSlider").max=Math.max(0,end-1);$("sceneEndSlider").min=start+1;$("sceneEndSlider").max=totalSceneFrames();
 set("sceneStartSlider",start);set("sceneEndSlider",end);set("sceneStart",(start/30).toFixed(2));set("sceneEnd",(end/30).toFixed(2));
 $("sceneStart").max=((end-1)/30).toFixed(2);$("sceneEnd").min=((start+1)/30).toFixed(2);$("sceneEnd").max=(totalSceneFrames()/30).toFixed(2);
 $("sceneEnter").max=len-Math.min(b,len);$("sceneExit").max=len-Math.min(a,len);
 set("sceneEnter",Math.min(a,Number($("sceneEnter").max)));set("sceneExit",Math.min(b,Number($("sceneExit").max)));
 for(const [id,n] of [["sceneStartLabel",start],["sceneEndLabel",end],["sceneEnterLabel",num("sceneEnter")],["sceneExitLabel",num("sceneExit")]])$(id).textContent=(n/30).toFixed(2)+" с";
}
function paintEffect(){
 if(!layerWorking)return;
 const e=canvasEffect(),edit=e&&effectEdit(e),box=e&&effectBox(e),n=$("sceneBox"),image=$("sceneArt"),selected=layerId();
 n.hidden=scenePlayback||!e;image.hidden=!e?.thumbnail;
 if(e){
  const center=effectCenter(e),ratio=edit.scale/(e.thumbnail_scale||1);
  n.style.left=center.x*100+"%";n.style.top=center.y*100+"%";n.style.width=Math.min(100,box.w/1080*ratio*100)+"%";n.style.height=Math.min(100,box.h/1920*ratio*100)+"%";
  n.classList.toggle("selected",selected===e.scene_id);n.classList.toggle("missing",!e.thumbnail||!edit.enabled);
  if(e.thumbnail){const src="/scene-image/"+state.id+"/"+e.thumbnail;if(image.getAttribute("src")!==src)image.src=src;}
  else image.removeAttribute("src");
  image.style.opacity=edit.enabled?String(Math.min(1,edit.opacity/Math.max(.05,e.thumbnail_opacity??1))):"0";
 }
 const selectedScene=selectedEffect();
 if(selectedScene){const v=effectEdit(selectedScene);$("sceneScaleLabel").textContent=Math.round(v.scale*100)+"%";$("sceneOpacityLabel").textContent=Math.round(v.opacity*100)+"%";}
 const c=layerWorking.captions,guide=$("sceneCaptionGuide"),half=Math.ceil(c.size*2*1.15/2+8+2*c.outline+24),center=c.position*1920;
 guide.hidden=scenePlayback||!c.enabled||!draftCues.length;
 guide.style.top=Math.max(0,(center-half)/19.2)+"%";guide.style.height=(Math.min(1920,center+half)-Math.max(0,center-half))/19.2+"%";
 const scale=$("sceneCanvas").clientWidth/1080;
 for(const [id,nodeId] of Object.entries(textLayerNodes)){
  const item=layerTextState(id),node=$(nodeId),label=c.uppercase?item.text.toUpperCase():item.text;
  node.hidden=scenePlayback||!item.enabled||!label;
  node.classList.toggle("selected",selected===id||(id==="caption"&&selectedScene?.text_mode==="caption_accent"));
  if(node.hidden)continue;
  const max=id==="caption"?Math.min(850,2*Math.min(item.x,1-item.x)*1080-48):880;
  node.textContent=label;node.style.top=item.y*100+"%";node.style.left=item.x*100+"%";
  node.style.fontSize=Math.min(item.size*2,max/Math.max(1,label.length*.56))*scale+"px";
  node.style.color=c.color;node.style.background=c.background+Math.round(c.opacity*255).toString(16).padStart(2,"0");
  node.style.fontFamily=c.font_family==="serif"?"Georgia,serif":"Arial,sans-serif";node.style.fontWeight=id==="title"?"700":"600";node.style.padding=8*scale+"px "+18*scale+"px";
 }
 $("scenePlayheadLabel").textContent=(sceneFrameIndex/30).toFixed(2)+" с";set("scenePlayhead",sceneFrameIndex);
 $("sceneMode").textContent=scenePlayback?"Готовий MP4 до застосування нових правок.":e&&!e.thumbnail?"Графічний шар показано рамкою: прозорий кадр ще недоступний.": "Перетягуй видимі шари. Графіка — збережений кадр фактичної сцени; після застосування перевір повну анімацію.";
}
function loadEffectControls(seek=true){
 if(!layerWorking)return;const id=layerId(),e=selectedEffect(),isText=isTextLayer(),caption=e?.text_mode==="caption_accent";
 $("sceneTextControls").hidden=!isText;$("sceneEffectControls").hidden=!e;$("scenePositionFields").hidden=false;$("sceneScaleField").hidden=!e||caption;$("sceneCaptionNotice").hidden=!caption;
 $("sceneReset").textContent=isText?"↶ Скинути правки цього тексту":"↶ Скинути правки цього ефекту";
 const target=isText?id:caption?"caption":null,limits=target?layerLimits(target):{x:[.06,.94],y:[.05,.88]};
 for(const [field,range] of [["sceneX",limits.x],["sceneY",limits.y]]){$(field).min=range[0];$(field).max=range[1];$(field).step=".001";}
 if(target){const item=layerTextState(target);set("sceneX",item.x);set("sceneY",item.y);}
 if(isText){
  const item=layerTextState(id),range=layerLimits(id).size;
  $("sceneTextSize").min=range[0];$("sceneTextSize").max=range[1];set("sceneTextSize",item.size);set("sceneTextFont",layerWorking.captions.font_family);
  set("sceneTextEnabled",item.enabled);set("sceneTextValue",id==="caption"?"":item.text);$("sceneTextValue").disabled=id==="caption";$("sceneTextValue").maxLength=id==="signature"?80:400;
  $("sceneConcept").textContent=id==="caption"?"Позиція всіх субтитрів. Текст реплік редагується окремо.":textLayerNames[id];
  if(seek&&id==="caption"&&draftCues.length&&!item.text)sceneFrameIndex=cap(Math.ceil(draftCues[0].start*30),0,totalSceneFrames()-1);
 }else if(e){
  const edit=effectEdit(e),center=effectCenter(e);if(!caption){set("sceneX",center.x);set("sceneY",center.y);}
  set("sceneEnabled",edit.enabled);set("sceneScale",edit.scale);set("sceneOpacity",edit.opacity);updateSceneTiming();
  $("sceneConcept").textContent=(techniqueNames[e.technique]||e.technique)+" · "+(e.text||"")+(e.concept?"\n"+e.concept:"")+(e.animation_plan?"\nКомпозиція: "+e.animation_plan.visual+"\nПоява: "+e.animation_plan.enter+"\nРух: "+e.animation_plan.motion+"\nЗникнення: "+e.animation_plan.exit+"\nСенс: "+e.animation_plan.reason:"");
  if(seek)sceneFrameIndex=cap(sceneFrame(e),0,totalSceneFrames()-1);
 }
 $("sceneError").textContent="";scenePlayback=false;if(seek)showSceneCanvas();else paintEffect();
}
function openEffects(id){
 if(!state.preview||running(state.stage)||needsAnalysis()||dirtyPlan)return;
 sceneRows=effectCatalog();sceneDialogPlan=state.director_plan_key;sceneDialogPreview=state.preview;
 sceneWorking=structuredClone(sceneEditPlan===sceneDialogPlan?sceneDraft:{});
 const l=look();layerWorking={captions:structuredClone(l.captions),manual:structuredClone(manualDraft),signature:structuredClone(signatureDraft||{x:.5,y:l.brand_position,size:l.brand_size}),brand:l.brand,brand_enabled:l.brand_enabled};
 layerOriginal=structuredClone(layerWorking);sceneFrameIndex=cap(Math.round(($("renderedPreview").currentTime||0)*30),0,totalSceneFrames()-1);
 const select=$("sceneSelect");select.replaceChildren();
 for(const [key,name] of Object.entries(textLayerNames)){const option=el("option",name);option.value=key;select.append(option);}
 for(const e of sceneRows){const [start,end]=effectInterval(e),option=el("option",(start/30).toFixed(2)+"–"+(end/30).toFixed(2)+" с · "+(techniqueNames[e.technique]||e.technique)+(effectEdit(e).enabled?"":" (вимкнено)"));option.value=e.scene_id;select.append(option);}
 if(id&&(sceneRows.some(e=>e.scene_id===id)||isTextLayer(id)))set("sceneSelect",id);
 else if(sceneRows.some(e=>e.text_mode!=="caption_accent"))set("sceneSelect",sceneRows.find(e=>e.text_mode!=="caption_accent").scene_id);
 else set("sceneSelect","caption");
 $("scenePlayhead").max=totalSceneFrames()-1;
 $("renderedPreview").pause();$("sceneDialog").showModal();$("sceneDialog").scrollTop=0;loadEffectControls();
}
function patchEffect(patch){const e=selectedEffect();if(!e)return;sceneWorking[e.scene_id]={...effectEdit(e),...patch};paintEffect();}
function patchPosition(x,y){
 const id=layerId(),e=selectedEffect(),target=isTextLayer()?id:e?.text_mode==="caption_accent"?"caption":null;
 if(target){const l=layerLimits(target);patchText(target,{x:cap(x,...l.x),y:cap(y,...l.y)});paintEffect();}
 else if(e)patchEffect({x:cap(x,.06,.94),y:cap(y,.05,.88)});
}
function changeInterval(key,n){
 const e=selectedEffect();if(!e)return;let [start,end]=effectInterval(e);
 if(key==="start_frame")start=cap(Math.round(n),0,end-1);else end=cap(Math.round(n),start+1,totalSceneFrames());
 const edit=effectEdit(e),len=end-start,a=edit.enter_frames,b=edit.exit_frames;
 const patch={start_frame:start,end_frame:end};
 if(a!==null&&b!==null&&a+b>len){patch.enter_frames=Math.min(a,len);patch.exit_frames=Math.min(b,len-patch.enter_frames);}
 else{if(a!==null&&a>len)patch.enter_frames=len;if(b!==null&&b>len)patch.exit_frames=len;}
 patchEffect(patch);updateSceneTiming();
 sceneFrameIndex=cap(sceneFrameIndex,start,end-1);showSceneCanvas();
}
$("editEffects").onclick=()=>openEffects();
$("sceneSelect").onchange=()=>loadEffectControls();
$("scenePlayhead").oninput=()=>{sceneFrameIndex=num("scenePlayhead");showSceneCanvas();};
$("sceneEnabled").onchange=()=>patchEffect({enabled:checked("sceneEnabled")});
$("sceneX").oninput=()=>patchPosition(num("sceneX"),num("sceneY"));
$("sceneY").oninput=()=>patchPosition(num("sceneX"),num("sceneY"));
$("sceneScale").oninput=()=>patchEffect({scale:num("sceneScale")});
$("sceneOpacity").oninput=()=>patchEffect({opacity:num("sceneOpacity")});
$("sceneTextSize").oninput=()=>{patchText(layerId(),{size:num("sceneTextSize")});paintEffect();};
$("sceneTextFont").onchange=()=>{layerWorking.captions.font_family=value("sceneTextFont");paintEffect();};
$("sceneTextEnabled").onchange=()=>{patchText(layerId(),{enabled:checked("sceneTextEnabled")});paintEffect();};
$("sceneTextValue").oninput=()=>{if(layerId()!=="caption"){patchText(layerId(),{text:value("sceneTextValue")});paintEffect();}};
$("sceneStartSlider").oninput=()=>changeInterval("start_frame",num("sceneStartSlider"));
$("sceneEndSlider").oninput=()=>changeInterval("end_frame",num("sceneEndSlider"));
$("sceneStart").onchange=()=>{if(value("sceneStart")!=="")changeInterval("start_frame",num("sceneStart")*30);};
$("sceneEnd").onchange=()=>{if(value("sceneEnd")!=="")changeInterval("end_frame",num("sceneEnd")*30);};
$("sceneEnter").oninput=()=>{patchEffect({enter_frames:num("sceneEnter")});updateSceneTiming();};
$("sceneExit").oninput=()=>{patchEffect({exit_frames:num("sceneExit")});updateSceneTiming();};
$("sceneAutoFades").onclick=()=>{patchEffect({enter_frames:null,exit_frames:null});updateSceneTiming();};
$("scenePlay").onclick=()=>{scenePlayback=!scenePlayback;showSceneCanvas();};
$("sceneReset").onclick=()=>{
 const id=layerId(),e=selectedEffect();
 if(id==="caption")layerWorking.captions=structuredClone(layerOriginal.captions);
 else if(id==="title")layerWorking.manual=structuredClone(layerOriginal.manual);
 else if(id==="signature"){layerWorking.signature=structuredClone(layerOriginal.signature);layerWorking.brand=layerOriginal.brand;layerWorking.brand_enabled=layerOriginal.brand_enabled;}
 else if(e)delete sceneWorking[e.scene_id];
 loadEffectControls();
};
function bindLayerDrag(nodeId,resolveId){
 const n=$(nodeId);
 n.onpointerdown=e=>{
  if(scenePlayback)return;const id=resolveId();if(!id)return;
  e.preventDefault();set("sceneSelect",id);loadEffectControls(false);
  const r=n.getBoundingClientRect();sceneDrag={id:e.pointerId,nodeId,dx:e.clientX-(r.left+r.width/2),dy:e.clientY-(r.top+r.height/2)};
  n.setPointerCapture(e.pointerId);
 };
 n.onpointermove=e=>{
  if(!sceneDrag||sceneDrag.id!==e.pointerId||sceneDrag.nodeId!==nodeId)return;
  const b=$("sceneCanvas").getBoundingClientRect(),x=(e.clientX-sceneDrag.dx-b.left)/b.width,y=(e.clientY-sceneDrag.dy-b.top)/b.height;
  patchPosition(x,y);const id=layerId(),selected=selectedEffect(),item=isTextLayer()?layerTextState(id):selected?.text_mode==="caption_accent"?layerTextState("caption"):selected?effectCenter(selected):null;
  if(item){set("sceneX",item.x);set("sceneY",item.y);}
 };
 for(const ev of ["pointerup","pointercancel","lostpointercapture"])n.addEventListener(ev,()=>{sceneDrag=null;});
}
bindLayerDrag("sceneBox",()=>canvasEffect()?.scene_id);
for(const [id,node] of Object.entries(textLayerNodes))bindLayerDrag(node,()=>id);
$("sceneArt").onerror=()=>{if(!$("sceneArt").hidden){$("sceneArt").hidden=true;$("sceneBox").classList.add("missing");$("sceneMode").textContent="Не вдалося завантажити прозорий кадр. Можна переміщати рамку.";}};
$("sceneClose").onclick=()=>$("sceneDialog").close();
$("sceneDialog").addEventListener("close",()=>{$("sceneVideo").pause();sceneDrag=null;layerWorking=null;});
function withoutSceneEdits(body){const {scene_edits,scene_edit_plan,signature_layout,...rest}=body||{};return rest;}
$("sceneApply").onclick=()=>{
 const err=$("sceneError");
 if(sceneDialogPlan!==state.director_plan_key||sceneDialogPreview!==state.preview||running(state.stage)||needsAnalysis()||dirtyPlan){err.textContent="Монтаж змінився. Закрий вікно й відкрий його знову.";return;}
 if(JSON.stringify(canonical(withoutSceneEdits(directorBody())))!==JSON.stringify(canonical(withoutSceneEdits(state.preview_request)))){err.textContent="Є незастосовані зміни субтитрів або режисури. Спочатку онови прев’ю.";return;}
 const total=totalSceneFrames();
 const active=sceneRows.map(e=>{const edit=effectEdit(e),[start,end]=effectInterval(e);return {...e,...edit,start_frame:start,end_frame:end};}).filter(e=>e.enabled);
 if(active.some(e=>e.start_frame<0||e.start_frame>=e.end_frame||e.end_frame>total||(e.enter_frames||0)+(e.exit_frames||0)>e.end_frame-e.start_frame)){err.textContent="Некоректний час ефекту або тривалість появи/зникнення.";return;}
 for(const mode of ["caption_accent","independent"]){const rows=active.filter(e=>(e.text_mode==="caption_accent"?"caption_accent":"independent")===mode).sort((a,b)=>a.start_frame-b.start_frame);for(let i=1;i<rows.length;i++)if(rows[i-1].end_frame>rows[i].start_frame){err.textContent="Два ефекти одного типу перекриваються. Зміни час або вимкни один.";return;}}
 const l=look();l.captions=structuredClone(layerWorking.captions);l.brand=layerWorking.brand.trim();l.brand_enabled=layerWorking.brand_enabled;restoreLook(l);
 manualDraft={...layerWorking.manual,text:layerWorking.manual.text.trim()};
 if(JSON.stringify(layerWorking.signature)!==JSON.stringify(layerOriginal.signature))signatureDraft=structuredClone(layerWorking.signature);
 sceneEditPlan=sceneDialogPlan;sceneDraft=structuredClone(sceneWorking);syncQuick();store();$("sceneDialog").close();
 if(previewCurrent())return;invalidate();void operation("auto-preview",directorBody());
};
function renderStoryboard(events){
 const host=$("storyList");host.replaceChildren();
 for(const e of events||[]){
  if(e.kind!=="cut"&&!look().graphics)continue;
  const item=el("div");item.className="passage";
  item.append(el("p",(e.start_frame/30).toFixed(2)+" с · "+(techniqueNames[e.technique]||e.technique||e.kind)+" · "+(e.text||"Склейка")));
  if(e.concept)item.append(el("p",e.concept));
  if(e.animation_plan){const p=e.animation_plan;for(const [key,label] of [["source_phrase","Фраза"],["visual","Композиція"],["enter","Поява"],["motion","Рух"],["exit","Зникнення"],["reason","Зв’язок із темою"]])if(p[key])item.append(el("p",label+": "+p[key]));}
  if(e.kind!=="cut"&&state.preview&&effectCatalog().some(row=>row.scene_id===e.scene_id)){const b=el("button","Редагувати цей ефект");b.type="button";b.onclick=()=>openEffects(e.scene_id);item.append(b);}
  if(e.sound&&look().sound_effects)item.append(el("small",e.selected_sound?"Earshot · "+e.selected_sound.name+" · "+e.selected_sound.license:"Звук не пройшов відбір: "+(e.sound_query||e.sound)));
  host.append(item);
 }
 if(!host.children.length)host.textContent="Немає запланованих ефектів.";
 else host.append(el("p","Це фактичні рішення AI для поточного монтажу. Для змін відкрий правки до відео."));
 for(const skipped of state.preview_qa?.skipped_scenes||[])host.append(el("p","Пропущено "+skipped.scene_id+": "+skipped.reason));
}
function renderQA(q){
 const host=$("qaReport");host.hidden=!q;host.replaceChildren();if(!q)return;
 host.append(el("p","Рендерер: "+(q.engine==="remotion"?"Remotion 4":"Попередня версія")));
 if(q.engine==="remotion")host.append(el("p","Графічні події: "+q.graphic_events+" · переходи: "+q.transition_events+" · індивідуальні React-сцени: "+(q.generated_scenes||0)));
 if(q.motion_profile)host.append(el("p","Профіль руху: "+q.motion_profile.motion+" · графіка: "+(q.generated_scenes||0)+" · анімовані дизайни субтитрів: "+(q.caption_art_scenes||0)+" / "+(q.caption_accents||0)+" · дизайн: "+(q.style_design||"—")+" · анімованих реплік: "+(q.style_caption_cues||0)+" · аналіз кадрів: "+(q.frame_layout_samples||0)));
 if(q.earshot?.summary)host.append(el("p","Earshot: "+q.earshot.summary));
 host.append(el("p","Перевірено: "+q.width+" × "+q.height+" · "+q.fps+" FPS · "+q.video_codec+" / "+q.audio_codec),
  el("p",q.lufs==null?"Гучність не виміряно":("Гучність "+q.lufs.toFixed(1)+" LUFS · пік "+q.peak_dbtp.toFixed(1)+" dBTP · "+(q.audio_target_met?"ціль досягнуто":"поза цільовим рівнем"))));
 if(q.tracking)host.append(el("p","Трекінг: "+q.tracking.tracked_frames+" кадрів відстежено, "+q.tracking.missing_frames+" без цілі. "+(q.tracking.masked_frames?"Маска: "+q.tracking.masked_frames+" кадрів; відхилено "+q.tracking.mask_failed_frames+".":"")));
 if(q.missing_sounds?.length)host.append(el("p","Пропущено звуки: "+q.missing_sounds.join(", ")));
}
function paintOverlay(){
 const v=$("video"),l=look(),c=l.captions,scale=$("preview").clientWidth/540;
 const cue=draftCues.find(x=>x.start<=v.currentTime&&v.currentTime<x.end);
 const cap=$("caption");cap.hidden=!state.cut||!c.enabled||!cue;
 function paint(n,text,color,bg,alpha,pos,size,family,outline){
   n.textContent=text;n.style.color=color;n.style.background=bg+Math.round(alpha*255).toString(16).padStart(2,"0");n.style.top=100*pos+"%";n.style.fontFamily=family;n.style.fontSize=Math.max(9,size*scale)+"px";n.style.webkitTextStroke=outline?outline*scale+"px "+bg:"0";
   const max=$("preview").clientWidth*.84;let px=size*scale;while(n.scrollWidth>max&&px>8){px-=.5;n.style.fontSize=px+"px";}
 }
 if(!cap.hidden){paint(cap,c.uppercase?cue.text.toUpperCase():cue.text,c.color,c.background,c.opacity,c.position,c.size,c.font_family==="serif"?"Georgia,serif":"Arial,sans-serif",c.outline);cap.style.left=c.x*100+"%";const max=Math.min(850,2*Math.min(c.x,1-c.x)*1080-48);cap.style.maxWidth=(max+36)*scale/2+"px";cap.style.fontSize=Math.min(c.size,max/2/Math.max(1,cue.text.length*.56))*scale+"px";}
 if(!cap.hidden&&l.word_highlight){const units=(state.words||[]).filter(w=>cue.start<=w.start+1e-6&&w.end<=cue.end+1e-6);if(units.map(w=>w.text).join(" ")===cue.text){cap.replaceChildren();units.forEach((unit,i)=>{if(i)cap.append(document.createTextNode(" "));const span=el("span",c.uppercase?unit.text.toUpperCase():unit.text);span.style.opacity=v.currentTime>=unit.start?"1":".45";cap.append(span);});}}
 $("signatureFields").hidden=!l.brand_enabled;
 const sample=$("accentSample");sample.style.color=c.color;sample.style.background=c.background+Math.round(c.opacity*255).toString(16).padStart(2,"0");sample.style.fontFamily=c.font_family==="serif"?"Georgia,serif":"Arial,sans-serif";sample.style.fontSize=Math.round(c.size*.72)+"px";sample.style.webkitTextStroke=c.outline+"px "+c.background;
 const brand=$("brandPreview");brand.hidden=!l.brand_enabled||!l.brand.trim();
 if(!brand.hidden)paint(brand,l.brand,c.color,c.background,c.opacity,l.brand_position,l.brand_size,c.font_family==="serif"?"Georgia,serif":"Arial,sans-serif",c.outline);
}
let planMessage="";
function updatePlanStatus(){
 const kept=draftPassages.filter(p=>p.keep!==false),frames=kept.reduce((total,p)=>total+p.ranges.reduce((n,r)=>n+Math.max(0,r.end_frame-r.start_frame),0),0);
 const parts=[kept.length+" із "+draftPassages.length+" фрагментів · "+(frames/30).toFixed(2)+" с"];
 if(dirtyPlan)parts.push("Правки збережено в чернетці. Застосуй їх до монтажу.");
 if(linkRunning&&dirtyPlan)parts.push("Застосування доступне після завершення аналізу референсів.");
 if(state.stage==="cut")parts.push("Оновлюємо відео, звук і субтитри…");
 const skipped=state.correction_report?.skipped||[];
 if(skipped.length&&!dirtyPlan)parts.push("Деякі виправлення потребують ручного уточнення в субтитрах ("+skipped.length+").");
 if(planMessage)parts.push(planMessage);
 $("planStatus").textContent=parts.join("\n");
}
function planChanged(){dirtyPlan=true;planMessage="";store();invalidate();controls();}
function movePassage(from,to){
 if(!Number.isInteger(from)||!Number.isInteger(to)||from<0||to<0||from>=draftPassages.length||to>=draftPassages.length||from===to)return;
 const [passage]=draftPassages.splice(from,1);draftPassages.splice(to,0,passage);
 planChanged();renderPlan();controls();
}
function removePassage(index){
 if(active||localBusy||running(state.stage)||!Number.isInteger(index)||index<0||index>=draftPassages.length||draftPassages.length<=1)return;
 const [passage]=draftPassages.splice(index,1);
 removedPassages.push({index,passage});
 planChanged();renderPlan();controls();
}
function undoDelete(){
 if(active||localBusy||running(state.stage)||!removedPassages.length)return;
 const {index,passage}=removedPassages.pop();
 draftPassages.splice(Math.min(index,draftPassages.length),0,passage);
 planChanged();renderPlan();controls();
}
function applyPlan(){
 if(!dirtyPlan)return;
 const fail=m=>{planMessage=m;updatePlanStatus();};
 const kept=draftPassages.filter(p=>p.keep!==false);
 if(!kept.length)return fail("Залиши хоча б один фрагмент.");
 if(draftPassages.some(p=>!p.text.trim()))return fail("Текст фрагмента не може бути порожнім. Непотрібний фрагмент можна вимкнути галочкою.");
 const limit=Math.floor(state.source_duration*30+1e-6);
 if(kept.some(p=>p.ranges.some(r=>!Number.isInteger(r.start_frame)||!Number.isInteger(r.end_frame)||r.start_frame<0||r.end_frame<=r.start_frame||r.end_frame>limit)))return fail("Перевір початок і кінець фрагментів.");
 const frames=kept.reduce((n,p)=>n+p.ranges.reduce((v,r)=>v+r.end_frame-r.start_frame,0),0);
 if(frames<90||frames>5400)return fail("Загальна тривалість монтажу має бути від 3 до 180 секунд.");
 planMessage="";
 void operation("cut",{passages:draftPassages,expected_cut:state.cut||null});
}
function renderPlan(){
 const host=$("passages");host.replaceChildren();
 $("planPanel").hidden=!draftPassages.length;
 draftPassages.forEach((p,i)=>{
   const row=el("div");row.className="passage";row.dataset.passageId=String(p.id);
   const label=el("label"," Фрагмент "+(i+1));label.className="check";
   const keep=el("input");keep.type="checkbox";keep.checked=p.keep!==false;keep.onchange=()=>{p.keep=keep.checked;planChanged();};label.prepend(keep);
   const text=el("textarea");text.value=p.text;text.rows=4;text.maxLength=6000;text.lang="uk";text.spellcheck=true;
   text.setAttribute("aria-label","Текст фрагмента "+(i+1));text.setAttribute("autocapitalize","sentences");
   text.oninput=()=>{p.text=text.value;planChanged();};
   const actions=el("div");actions.className="actions";
   const proof=el("button","Перевірити правопис"),up=el("button","↑ Вище"),down=el("button","↓ Нижче");
   proof.type=up.type=down.type="button";proof.dataset.serverAction="1";
   up.dataset.boundary=i===0?"1":"0";down.dataset.boundary=i===draftPassages.length-1?"1":"0";
   const order=el("div");order.className="fragment-order";
   const position=el("select");position.setAttribute("aria-label","Позиція фрагмента "+(i+1));
   for(let j=0;j<draftPassages.length;j++){const option=el("option","Позиція "+(j+1)+" із "+draftPassages.length);option.value=String(j);position.append(option);}
   position.value=String(i);
   up.onclick=()=>movePassage(i,i-1);down.onclick=()=>movePassage(i,i+1);position.onchange=()=>movePassage(i,Number(position.value));
   order.append(up,down,position);
   const suggestion=el("div");suggestion.className="proof";
   proof.onclick=async()=>{if(localBusy||running(state.stage))return;const before=text.value.trim();if(!before)return;localBusy=true;controls();suggestion.textContent="Перевірка…";try{
     const r=await request("proofread",{text:before,provider:"deepseek"});
     suggestion.replaceChildren(el("p",r.text));if(r.text!==before){const accept=el("button","Прийняти виправлення");accept.onclick=()=>{p.text=r.text;text.value=r.text;suggestion.replaceChildren();planChanged();};suggestion.append(accept);}
   }catch(e){suggestion.textContent=e.message;}finally{localBusy=false;controls();}};
   const remove=el("button","Видалити фрагмент");remove.type="button";remove.className="fragment-delete";
   remove.setAttribute("aria-label","Видалити фрагмент "+(i+1));
   remove.dataset.boundary=draftPassages.length<=1?"1":"0";
   remove.onclick=()=>removePassage(i);
   actions.append(proof,remove);row.append(label,text,order,actions,suggestion);
   for(const r of p.ranges){
     const fields=el("div");fields.className="range";
     for(const [key,name] of [["start_frame","Початок, с"],["end_frame","Кінець, с"]]){
       const l=el("label",name),n=el("input");n.type="number";n.min="0";n.max=String(state.source_duration);n.step="0.033333";n.value=(r[key]/30).toFixed(3);
       n.onchange=()=>{if(!Number.isFinite(Number(n.value)))return;r[key]=Math.round(Number(n.value)*30);planChanged();};l.append(n);fields.append(l);
     }row.append(fields);
   }host.append(row);
 });
}
function renderCues(){
 const host=$("cues");host.replaceChildren();$("subtitlePanel").hidden=!draftCues.length;
 draftCues.forEach(c=>{const row=el("div");row.className="cue";const n=el("input");n.value=c.text;n.maxLength=100;n.lang="uk";n.spellcheck=true;n.oninput=()=>{c.text=n.value;store();invalidate();paintOverlay();};row.append(el("small",c.start.toFixed(2)+" — "+c.end.toFixed(2)+" с"),n);host.append(row);});
}
function adopt(s){
 const previous=state,first=s.id!==previous.id,newCut=s.cut!==previous.cut,transition=s.stage!==previous.stage;
 state=s;
 if(first||!seen){
   const d=readDraft();
   manualDraft={text:"",enabled:true,x:.5,y:.28,size:38,...(d?.manual_text||s.manual_text||{})};
   signatureDraft=structuredClone(d?.signature_layout??s.preview_request?.signature_layout??null);
   sceneEditPlan=s.director_plan_key||null;
   sceneDraft=structuredClone(d?.scene_edit_plan===sceneEditPlan&&d?.cut===s.cut?d.scene_edits||{}:s.preview_request?.scene_edit_plan===sceneEditPlan?s.preview_request.scene_edits||{}:{});
   if(!d&&!s.cut){applyAutoDefaults();}
   else{
     restoreSettings(d?.settings||s.settings);
     restoreLook(d?.look||s.look||savedLook());
     set("sceneNotes",d?.scene_notes??s.director_scene_notes??"");
     selectedStyle=d?.settings?.style_id??s.settings?.style_id??AUTO_STYLE;
     if(selectedStyle&&(!s.preview_render_version||s.preview_render_version<10))set("graphics",true);
   }
   renderStyles();
   if(d&&d.cut===(s.cut||null)){draftPassages=d.passages||s.passages||[];draftCues=d.cues||s.captions||[];removedPassages=d.removedPassages||[];dirtyPlan=!!d.dirtyPlan;}
   else{draftPassages=structuredClone(s.passages||[]);draftCues=structuredClone(s.captions||[]);removedPassages=[];dirtyPlan=false;}
   restoreTracking(d&&d.cut===(s.cut||null)?d.tracking||s.tracking:s.preview_request?.tracking||s.tracking);renderPlan();renderCues();if(draftPassages.length)$("planPanel").open=checked("advancedMode");
 }else if(newCut){
   sceneDraft={};sceneEditPlan=null;
   draftPassages=structuredClone(s.passages||[]);draftCues=structuredClone(s.captions||[]);removedPassages=[];dirtyPlan=false;planMessage="";restoreTracking(null);renderPlan();renderCues();$("planPanel").open=checked("advancedMode");store();
 }
 if(!first&&!newCut&&s.stage==="ready"&&s.preview!==previous.preview){
   sceneEditPlan=s.director_plan_key||null;sceneDraft=structuredClone(s.preview_request?.scene_edit_plan===sceneEditPlan?s.preview_request.scene_edits||{}:{});signatureDraft=structuredClone(s.preview_request?.signature_layout??null);store();
 }else if(s.director_plan_key!==previous.director_plan_key&&!first&&!newCut){sceneDraft={};sceneEditPlan=s.director_plan_key||null;store();}
 if(first||transition||newCut||s.exported!==previous.exported){
   $("sourceInfo").textContent=s.source_duration?"Відео завантажено · "+s.source_duration.toFixed(1)+" с":"Вибери відео з галереї iPhone.";
   $("rawPreviewPanel").hidden=!s.source_duration;
   const name=s.cut||"source.mp4",key=s.id+":"+name;
   if(s.source_duration&&key!==videoKey){videoKey=key;$("video").src=media(name);}
   $("resultInfo").textContent=s.cut?"Монтаж · "+s.duration.toFixed(1)+" с"+(s.correction_report?.skipped?.length?" · перевір субтитри у налаштуваннях":""):"";
   if(s.exported&&s.exported!==previous.exported){$("download").href=media(s.exported,true);$("download").hidden=false;$("export").hidden=true;showGallery();}
   else if(!s.exported||newCut){$("download").hidden=true;$("export").hidden=false;resetGallery();}
 }
 if(s.director_storyboard&&(first||s.preview!==previous.preview||s.director_plan_key!==previous.director_plan_key||(transition&&s.stage==="ready"&&s.last_operation==="storyboard")))renderStoryboard(s.director_storyboard);
 $("trackingPanel").hidden=!s.cut;$("storyPanel").hidden=!s.cut;$("rememberPanel").hidden=!s.cut;
 if(!s.preview)$("renderedPreview").hidden=true;
 if(!s.exported){$("qaReport").hidden=true;$("creditsLink").hidden=true;$("qualityPanel").hidden=true;}
 if(s.preview&&s.preview_qa&&!s.exported){const q=s.preview_qa;$("resultInfo").textContent="Монтаж · "+s.duration.toFixed(1)+" с · Remotion: "+(q.generated_scenes||0)+" AI JSX-сцен · кінетичний текст: "+(q.kinetic_text_scenes||0)+" · інфографіка: "+(q.infographic_scenes||0)+" · розміщені сцени: "+(q.scene_layout?.placed_scenes??"—")+"/"+(q.scene_layout?.standalone_scenes??"—")+" · дизайн стилю: "+(q.style_design||"попередня версія")+" · анімованих реплік: "+(q.style_caption_cues||0)+(q.skipped_scenes?.length?" · пропущено "+q.skipped_scenes.length:"")+(q.graphics_warning?" · "+q.graphics_warning:"");}
 if(s.preview&&s.preview!==previous.preview){$("renderedPreview").src=media(s.preview);$("renderedPreview").hidden=false;if(s.preview_tracking)$("trackingStatus").textContent="Тест: "+s.preview_tracking.tracked_frames+" кадрів відстежено, "+s.preview_tracking.missing_frames+" без цілі.";if(s.preview_missing_sounds?.length)styleMessage("У тесті пропущено звуки: "+s.preview_missing_sounds.join(", "));}
 if(s.exported&&s.exported!==previous.exported){renderQA(s.qa);$("creditsLink").hidden=!s.credits?.length;$("qualityPanel").hidden=!s.qa&&!s.credits?.length;}
 seen=s.id||"empty";
 if(running(s.stage))status(labels[s.stage]);else if(first||transition||newCut||s.error!==previous.error||s.exported!==previous.exported||$("status").textContent.startsWith("Немає зв’язку")){if(s.error)status(s.error,true);else if(s.stage==="ready")status(s.exported?"Готовий MP4 збережено.":s.needs_text?"Мовлення не знайдено. Введи текст для відео.":s.cut?(s.director_warning?"Монтаж збережено, прев’ю не готове: "+s.director_warning+" · Повтори лише створення прев’ю.":s.preview?(s.preview_qa?.skipped_scenes?.length?"Прев’ю готове. Пропущено невалідних AI-сцен: "+s.preview_qa.skipped_scenes.length+". Відео збережено без цих ефектів.":"Монтаж і прев’ю готові."):"Монтаж готовий. Застосуй правки для створення прев’ю."):"Відео готове до аналізу.");else status("");}
 controls();paintOverlay();paintDirectorProgress(s);
 if(s.needs_text&&s.stage==="ready"&&reviewPrompted!==s.id){reviewPrompted=s.id;openReview();}
}
async function refresh(){if(polling)return;polling=true;try{const next=await request("state");progressDisconnected=false;adopt(next);}catch(e){progressDisconnected=true;paintDirectorProgress(state);status("Немає зв’язку з Mac. "+e.message,true);}finally{polling=false;}}
async function operation(path,body){if(active||localBusy||linkRunning||linkSubmitting||running(state.stage))return;active=true;controls();store();try{await request(path,body);await refresh();}catch(e){status(e.message,true);if(path==="cut")planMessage=e.message;}finally{active=false;controls();}}
$("refreshPage").onclick=()=>{
 if(active||localBusy||linkSubmitting)return;
 if(seen&&state.id)store();
 window.location.reload();
};
$("upload").onclick=()=>$("file").click();
$("file").onchange=()=>{
 const file=$("file").files[0];$("file").value="";if(!file)return;
 if(active||running(state.stage))return;
 active=true;controls();status("Завантаження відео…");
 const req=new XMLHttpRequest();req.open("POST","/api/mobile/upload");req.setRequestHeader("X-Mobile-Editor","1");req.setRequestHeader("Content-Type","application/octet-stream");
 req.upload.onprogress=e=>{if(e.lengthComputable){$("progress").max=e.total;$("progress").value=e.loaded;status("Завантаження · "+Math.round(e.loaded/e.total*100)+"%");}};
 req.onload=async()=>{active=false;if(req.status>=200&&req.status<300){await refresh();}else{try{status(JSON.parse(req.responseText).detail,true);}catch{status("HTTP "+req.status,true);}}controls();};
 req.onerror=()=>{active=false;status("Завантаження перервано. Перевір зв’язок і повтори.",true);controls();};
 req.send(file);
};
$("analyze").onclick=()=>{if(state.needs_text&&manualDraft.enabled&&!manualDraft.text){openReview();return;}startMontage();};
$("applyCut").onclick=applyPlan;
$("undoDelete").onclick=undoDelete;
// iOS Safari/PWA requires user activation for the native share sheet.
// Prepare the file first, then use a fresh tap to share it. No renderer call.
let galleryFile=null,galleryKey="",galleryGeneration=0,galleryBusy=false;
function galleryMessage(message){
 $("galleryStatus").textContent=message;
 $("galleryStatus").hidden=!message;
}
function resetGallery(){
 galleryGeneration++;galleryFile=null;galleryKey="";galleryBusy=false;
 $("saveGallery").hidden=true;$("saveGallery").disabled=false;
 $("saveGallery").textContent="↓ Зберегти відео у Фото";
 galleryMessage("");
}
function showGallery(){
 resetGallery();
 $("saveGallery").hidden=false;
 if(typeof navigator.share!=="function"||typeof navigator.canShare!=="function"){
   galleryMessage("У цьому браузері немає системного меню для відео. Завантаж MP4 у Файли, відкрий його та обери «Поділитися → Зберегти відео».");
   $("saveGallery").hidden=true;
 }
}
$("saveGallery").onclick=async()=>{
 if(!state.exported||$("saveGallery").hidden||galleryBusy||running(state.stage))return;
 const key=state.id+":"+state.exported;
 if(galleryFile&&galleryKey===key){
   try{
     if(!navigator.canShare({files:[galleryFile]}))throw Error("sharing unavailable");
     // Invoke immediately during the tap; do not await fetch first.
     await navigator.share({files:[galleryFile]});
     if(galleryKey===key)galleryMessage("У системному меню обери «Зберегти відео», якщо ще не зробив цього.");
   }catch(e){
     if(e.name!=="AbortError"&&galleryKey===key)galleryMessage("Не вдалося відкрити меню Фото. Скористайся завантаженням MP4 у Файли.");
   }
   return;
 }
 const generation=galleryGeneration;
 galleryBusy=true;$("saveGallery").disabled=true;
 galleryMessage("Підготовка готового MP4 для галереї…");
 try{
   const response=await fetch(media(state.exported),{credentials:"same-origin",cache:"no-store"});
   if(!response.ok)throw Error("HTTP "+response.status);
   const blob=await response.blob();
   if(generation!==galleryGeneration)return;
   if(!blob.size||!blob.type.startsWith("video/"))throw Error("Некоректний MP4");
   const file=new File([blob],"AI-video.mp4",{type:"video/mp4"});
   if(!navigator.canShare({files:[file]}))throw Error("sharing unavailable");
   galleryFile=file;galleryKey=key;
   $("saveGallery").textContent="↓ Відкрити меню збереження у Фото";
   galleryMessage("MP4 готовий. Натисни кнопку ще раз і вибери «Зберегти відео».");
 }catch(e){
   if(generation===galleryGeneration)galleryMessage("Не вдалося підготувати відео для Фото. Завантаж готовий MP4 у Файли.");
 }finally{
   if(generation===galleryGeneration){galleryBusy=false;$("saveGallery").disabled=false;}
 }
};
$("export").onclick=()=>void operation("export",directorBody());
$("renderPreview").onclick=()=>{
 if(!state.preview)return;
 const v=$("renderedPreview"),src=media(state.preview);
 if(v.getAttribute("src")!==src)v.src=src;
 v.hidden=false;v.scrollIntoView({block:"center",behavior:"smooth"});v.play().catch(()=>{});
};
for(const id of settingIds)$(id).addEventListener("input",()=>{syncQuick();store();if(state.cut)invalidate();else controls();});
for(const id of lookIds)$(id).addEventListener("input",()=>{syncQuick();store();invalidate();paintOverlay();});
for(const event of ["timeupdate","seeked","loadeddata"])$("video").addEventListener(event,paintOverlay);
// Expand the existing editor instead of the video element. Native video
// fullscreen on iPhone would hide the draggable HTML artwork and text.
function installExpandedPreview(dialog,button,canvas,repaint){
 let savedScroll=0;
 function refreshLayout(){
  if(!dialog.open)return;
  requestAnimationFrame(()=>{if(dialog.open)repaint();});
 }
 function setExpanded(expanded,restoreFocus=true){
  if(expanded&&!dialog.open)return;
  const wasExpanded=dialog.classList.contains("editor-expanded");
  if(expanded===wasExpanded)return;
  if(expanded)savedScroll=dialog.scrollTop;
  dialog.classList.toggle("editor-expanded",expanded);
  button.setAttribute("aria-pressed",String(expanded));
  button.textContent=expanded?"⤡ Згорнути прев’ю":"⛶ На весь екран";
  if(expanded)dialog.scrollTop=0;
  else if(dialog.open)dialog.scrollTop=savedScroll;
  if(restoreFocus&&dialog.open)button.focus({preventScroll:true});
  refreshLayout();
 }
 button.addEventListener("click",()=>setExpanded(!dialog.classList.contains("editor-expanded")));
 dialog.addEventListener("cancel",event=>{
  if(dialog.classList.contains("editor-expanded")){event.preventDefault();setExpanded(false);}
 });
 dialog.addEventListener("close",()=>setExpanded(false,false));
 if(typeof ResizeObserver==="function"){
  const observer=new ResizeObserver(()=>refreshLayout());
  observer.observe(canvas);
 }
 window.addEventListener("resize",refreshLayout);
 window.visualViewport?.addEventListener("resize",refreshLayout);
}
installExpandedPreview($("sceneDialog"),$("sceneFullscreen"),$("sceneCanvas"),paintEffect);
installExpandedPreview($("reviewDialog"),$("reviewFullscreen"),$("reviewCanvas"),paintReviewCaption);
window.addEventListener("resize",paintOverlay);
document.addEventListener("visibilitychange",()=>{if(!document.hidden){void refresh();void refreshLinkJob();}});
window.addEventListener("online",()=>{void refresh();void loadPrompts();void loadStyles();});
applyAutoDefaults();renderStyles();renderPrompts();
$("reloadPresets").onclick=()=>{void loadStyles();void loadPrompts();};
void loadStyles();void loadPrompts();void loadLibraries();void checkVision();void checkRenderEngine();void refreshLinkJob();setInterval(()=>void refreshLinkJob(),3000);void refresh();setInterval(()=>{if(!active&&!localBusy)void refresh();},2500);
})();
