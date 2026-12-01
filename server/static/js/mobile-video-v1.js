(()=>{
"use strict";
const $=id=>document.getElementById(id);
let state={},draftPassages=[],draftCues=[],active=false,polling=false,dirtyPlan=false,videoKey="",seen="",localBusy=false;
const running=s=>["normalize","analyze","cut","export"].includes(s);
const labels={normalize:"Підготовка відео…",analyze:"Whisper + AI Director · аналіз і монтаж…",cut:"Оновлення монтажу…",export:"Рендеринг MP4 на Mac…"};
const status=(text,error=false)=>{$("status").textContent=text;$("status").classList.toggle("error",error);};
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const value=id=>$(id).value,num=id=>Number(value(id)),checked=id=>$(id).checked;
const media=(name,download=false)=>"/media/"+state.id+"/"+name+(download?"?download=true":"");
const settingIds=["goal","target","model","asr","tighten","strongest"];
let selectedStyle="",styles=[],styleLoading=false,styleSaving=false,methodSaving=false;
const lookIds=["enabled","color","background","size","position","opacity","font","outline","uppercase","brand","brandColor","brandBg","brandSize","brandPos","brandOpacity","zoom","master"];
function settings(){return {goal:value("goal").trim(),target_seconds:num("target"),mode:value("model"),asr_mode:value("asr"),tighten:checked("tighten"),strongest_first:checked("strongest"),style_id:selectedStyle};}
function look(){return {captions:{enabled:checked("enabled"),color:value("color"),background:value("background"),size:num("size"),position:num("position"),opacity:num("opacity"),font_family:value("font"),outline:num("outline"),uppercase:checked("uppercase")},brand:value("brand"),brand_color:value("brandColor"),brand_background:value("brandBg"),brand_size:num("brandSize"),brand_position:num("brandPos"),brand_opacity:num("brandOpacity"),zoom:value("zoom"),master:checked("master")};}
function set(id,v){if(v===undefined)return;const n=$(id);if(n.type==="checkbox")n.checked=!!v;else n.value=v;}
function restoreSettings(s){for(const [id,k] of [["goal","goal"],["target","target_seconds"],["model","mode"],["asr","asr_mode"],["tighten","tighten"],["strongest","strongest_first"]])set(id,s?.[k]);}
function restoreLook(v){for(const k of ["enabled","color","background","size","position","opacity","outline","uppercase"])set(k,v?.captions?.[k]);set("font",v?.captions?.font_family);for(const [id,k] of [["brand","brand"],["brandColor","brand_color"],["brandBg","brand_background"],["brandSize","brand_size"],["brandPos","brand_position"],["brandOpacity","brand_opacity"],["zoom","zoom"],["master","master"]])set(id,v?.[k]);}
function store(){try{localStorage.setItem("mobile-video-last-style",JSON.stringify({id:selectedStyle,tighten:checked("tighten"),strongest_first:checked("strongest")}));localStorage.setItem("mobile-video-last-goal",value("goal"));localStorage.setItem("mobile-video-look",JSON.stringify(look()));if(state.id)localStorage.setItem("mobile-video-draft:"+state.id,JSON.stringify({settings:settings(),look:look(),cut:state.cut||null,passages:draftPassages,cues:draftCues,dirtyPlan}));}catch{}}
function savedLook(){try{return JSON.parse(localStorage.getItem("mobile-video-look")||"null");}catch{return null;}}
function lastGoal(){try{return localStorage.getItem("mobile-video-last-goal");}catch{return null;}}
function readDraft(){try{return JSON.parse(localStorage.getItem("mobile-video-draft:"+state.id)||"null");}catch{return null;}}
function invalidate(){ $("download").hidden=true; }
function controls(){
 const busy=active||localBusy||running(state.stage);
 $("upload").disabled=busy;$("analyze").disabled=busy||!state.source_duration;
 $("applyCut").disabled=busy||!draftPassages.length||!dirtyPlan;
 $("export").disabled=busy||!state.cut||dirtyPlan;
 for(const n of document.querySelectorAll("#passages input,#passages textarea,#passages button,#cues input"))n.disabled=busy;
 $("progress").hidden=!busy;
 if(running(state.stage))$("progress").removeAttribute("value");
}
async function request(path,body){
 const opts={cache:"no-store",credentials:"same-origin",headers:{"X-Mobile-Editor":"1"}};
 if(body!==undefined){opts.method="POST";opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
 const r=await fetch("/api/mobile/"+path,opts);let data;
 try{data=await r.json();}catch{throw Error("HTTP "+r.status);}
 if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data));
 return data;
}
let prompts=[],promptSaving=false,promptLoading=false;
function promptMessage(message){$("promptStatus").textContent=message;}
function renderPrompts(){
 const picker=$("promptSelect");
 picker.replaceChildren();
 const empty=el("option","Вибрати промпт…");empty.value="";picker.append(empty);
 for(const p of prompts){const option=el("option",p.name);option.value=p.id;picker.append(option);}
 picker.disabled=promptLoading||!prompts.length;
}
async function loadPrompts(){
 if(promptLoading)return;
 promptLoading=true;
 try{const items=await request("prompts");if(!Array.isArray(items))throw Error("Некоректний список промптів");prompts=items;promptMessage("");}
 catch(e){promptMessage("Не вдалося завантажити промпти. "+e.message);}
 finally{promptLoading=false;renderPrompts();}
}
$("promptSelect").onchange=()=>{
 const p=prompts.find(p=>p.id===value("promptSelect"));
 if(p){$("goal").value=p.text;store();promptMessage("Вибрано: "+p.name);}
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
 for(const p of styles){const option=el("option",p.name);option.value=p.id;picker.append(option);}
 picker.value=styles.some(p=>p.id===selectedStyle)?selectedStyle:"";
 picker.disabled=styleLoading;
 const profile=styles.find(p=>p.id===selectedStyle);
 if(profile)$("styleGuidance").value=profile.guidance;
}
async function loadStyles(){
 if(styleLoading)return;styleLoading=true;
 try{
   const [items,method]=await Promise.all([request("styles"),request("method")]);
   styles=items;set("methodRules",method.rules);set("wordPause",method.word_pause);set("sentencePause",method.sentence_pause);
 }catch(e){styleMessage("Не вдалося завантажити стилі: "+e.message);}
 finally{styleLoading=false;renderStyles();}
}
$("styleSelect").onchange=()=>{
 selectedStyle=value("styleSelect");
 const p=styles.find(p=>p.id===selectedStyle);
 $("styleGuidance").value=p?.guidance||"";
 if(p){restoreLook(p.look);set("tighten",p.tighten);set("strongest",p.strongest_first);}
 store();invalidate();paintOverlay();styleMessage(p?"Застосовано: "+p.name:"Власні поточні налаштування.");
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
$("saveMethod").onclick=async()=>{
 if(methodSaving)return;methodSaving=true;$("saveMethod").disabled=true;
 try{await request("method",{rules:value("methodRules").trim(),word_pause:num("wordPause"),sentence_pause:num("sentencePause")});styleMessage("Постійні правила збережено. Діють при наступному аналізі.");}
 catch(e){styleMessage(e.message);}
 finally{methodSaving=false;$("saveMethod").disabled=false;}
};
function paintOverlay(){
 const v=$("video"),l=look(),c=l.captions,scale=$("preview").clientWidth/540;
 const cue=draftCues.find(x=>x.start<=v.currentTime&&v.currentTime<x.end);
 const cap=$("caption");cap.hidden=!state.cut||!c.enabled||!cue;
 function paint(n,text,color,bg,alpha,pos,size,family,outline){
   n.textContent=text;n.style.color=color;n.style.background=bg+Math.round(alpha*255).toString(16).padStart(2,"0");n.style.top=100*pos+"%";n.style.fontFamily=family;n.style.fontSize=Math.max(9,size*scale)+"px";n.style.webkitTextStroke=outline?outline*scale+"px "+bg:"0";
   const max=$("preview").clientWidth*.84;let px=size*scale;while(n.scrollWidth>max&&px>8){px-=.5;n.style.fontSize=px+"px";}
 }
 if(!cap.hidden)paint(cap,c.uppercase?cue.text.toUpperCase():cue.text,c.color,c.background,c.opacity,c.position,c.size,c.font_family==="serif"?"Georgia,serif":"Arial,sans-serif",c.outline);
 const brand=$("brandPreview");brand.hidden=!l.brand.trim();
 if(!brand.hidden)paint(brand,l.brand,l.brand_color,l.brand_background,l.brand_opacity,l.brand_position,l.brand_size,"Arial,sans-serif",0);
}
function planChanged(){dirtyPlan=true;store();invalidate();controls();}
function renderPlan(){
 const host=$("passages");host.replaceChildren();
 $("planPanel").hidden=!draftPassages.length;
 draftPassages.forEach((p,i)=>{
   const row=el("div");row.className="passage";
   const label=el("label"," Фрагмент "+(i+1));label.className="check";
   const keep=el("input");keep.type="checkbox";keep.checked=p.keep!==false;keep.onchange=()=>{p.keep=keep.checked;planChanged();};label.prepend(keep);
   const text=el("textarea");text.value=p.text;text.rows=3;text.maxLength=6000;text.lang="uk";text.spellcheck=true;
   text.oninput=()=>{p.text=text.value;planChanged();};
   const actions=el("div");actions.className="actions";
   const proof=el("button","Правопис"),up=el("button","↑"),down=el("button","↓");
   up.disabled=i===0;down.disabled=i===draftPassages.length-1;
   function move(to){if(to<0||to>=draftPassages.length)return;[draftPassages[i],draftPassages[to]]=[draftPassages[to],draftPassages[i]];planChanged();renderPlan();}
   up.onclick=()=>move(i-1);down.onclick=()=>move(i+1);
   const suggestion=el("div");suggestion.className="proof";
   proof.onclick=async()=>{if(localBusy||running(state.stage))return;const before=text.value.trim();if(!before)return;localBusy=true;controls();suggestion.textContent="Перевірка…";try{
     const r=await request("proofread",{text:before,provider:value("model")==="deepseek"?"deepseek":"local"});
     suggestion.replaceChildren(el("p",r.text));if(r.text!==before){const accept=el("button","Прийняти виправлення");accept.onclick=()=>{p.text=r.text;text.value=r.text;suggestion.replaceChildren();planChanged();};suggestion.append(accept);}
   }catch(e){suggestion.textContent=e.message;}finally{localBusy=false;controls();}};
   actions.append(proof,up,down);row.append(label,text,actions,suggestion);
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
   const d=readDraft(),rememberedGoal=lastGoal(),remembered=rememberedStyle();restoreSettings(d?.settings||s.settings);if(!d&&rememberedGoal!==null)set("goal",rememberedGoal);restoreLook(d?.look||savedLook()||s.look);
   const chosen=d?.settings?.style_id ?? (s.cut?s.settings?.style_id:remembered?.id) ?? "";
   selectedStyle=chosen;if(!d&&!s.cut&&remembered){set("tighten",remembered.tighten);set("strongest",remembered.strongest_first);}renderStyles();
   if(d&&d.cut===(s.cut||null)){draftPassages=d.passages||s.passages||[];draftCues=d.cues||s.captions||[];dirtyPlan=!!d.dirtyPlan;}
   else{draftPassages=structuredClone(s.passages||[]);draftCues=structuredClone(s.captions||[]);dirtyPlan=false;}
   renderPlan();renderCues();
 }else if(newCut){
   draftPassages=structuredClone(s.passages||[]);draftCues=structuredClone(s.captions||[]);dirtyPlan=false;renderPlan();renderCues();store();
 }
 if(first||transition||newCut||s.exported!==previous.exported){
   $("sourceInfo").textContent=s.source_duration?"Відео завантажено · "+s.source_duration.toFixed(1)+" с":"Вибери відео з галереї iPhone.";
   $("previewSection").hidden=!s.source_duration;
   const name=s.cut||"source.mp4",key=s.id+":"+name;
   if(s.source_duration&&key!==videoKey){videoKey=key;$("video").src=media(name);}
   $("resultInfo").textContent=s.cut?"Монтаж · "+s.duration.toFixed(1)+" с"+(s.correction_report?.skipped?.length?" · окремі виправлення потребують перевірки субтитрів":""):"Оригінальне відео";
   if(s.exported&&s.exported!==previous.exported){$("download").href=media(s.exported,true);$("download").hidden=false;}
   else if(!s.exported||newCut)$("download").hidden=true;
 }
 seen=s.id||"empty";
 if(running(s.stage))status(labels[s.stage]);else if(first||transition||newCut||s.error!==previous.error||s.exported!==previous.exported||$("status").textContent.startsWith("Немає зв’язку")){if(s.error)status(s.error,true);else if(s.stage==="ready")status(s.exported?"Готовий MP4 збережено.":s.cut?"Монтаж готовий. Перевір титри та натисни експорт.":"Відео готове до аналізу.");else status("");}
 controls();paintOverlay();
}
async function refresh(){if(polling)return;polling=true;try{adopt(await request("state"));}catch(e){status("Немає зв’язку з Mac. "+e.message,true);}finally{polling=false;}}
async function operation(path,body){if(active||localBusy||running(state.stage))return;active=true;controls();store();try{await request(path,body);await refresh();}catch(e){status(e.message,true);}finally{active=false;controls();}}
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
$("analyze").onclick=()=>{if(settings().goal.length<3){status("Впиши завдання для AI Director.",true);return;}void operation("analyze",settings());};
$("applyCut").onclick=()=>void operation("cut",{passages:draftPassages});
$("export").onclick=()=>void operation("export",{look:look(),captions:draftCues});
for(const id of settingIds)$(id).addEventListener("input",store);
for(const id of lookIds)$(id).addEventListener("input",()=>{store();invalidate();paintOverlay();});
for(const event of ["timeupdate","seeked","loadeddata"])$("video").addEventListener(event,paintOverlay);
window.addEventListener("resize",paintOverlay);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)void refresh();});
window.addEventListener("online",()=>{void refresh();void loadPrompts();void loadStyles();});
restoreSettings({goal:"Вибери найсильніші фрагменти, прибери повтори та довгі паузи."});
if(lastGoal()!==null)set("goal",lastGoal());selectedStyle=rememberedStyle()?.id||"";void loadStyles();void loadPrompts();void refresh();setInterval(()=>{if(!active&&!localBusy)void refresh();},2500);
})();
