(() => {
"use strict";
const root = document.getElementById("marketing-publication-root");
if (!root) return;
const editorOnly=root.dataset.editorOnly==="1";
const base = "/api/crm/marketing/v1";
const MAX_PROJECT_SECONDS=600,MIN_PROJECT_SECONDS=.1,MAX_SOURCE_WAV_BYTES=55000000,MAX_EXPORT_AUDIO_BYTES=110000000,MAX_CAPTIONS=2000;
let current = null, products = [], campaigns = [], busy = false;
let salesOptions={algorithms:[],targets:[]};
const STORIES_METHOD='stories_first_sale_4d_v1';
let musicStorageConnection=null;
function openMusicStorage(){
  if(!musicStorageConnection){
    musicStorageConnection=new Promise((resolve,reject)=>{
      if(!window.indexedDB){reject(Error("IndexedDB недоступна"));return;}
      const request=window.indexedDB.open("crm-studio-music-v1",1);
      request.onupgradeneeded=()=>{if(!request.result.objectStoreNames.contains("montage"))request.result.createObjectStore("montage");};
      request.onsuccess=()=>{const db=request.result;db.onversionchange=()=>{db.close();musicStorageConnection=null;};resolve(db);};
      request.onerror=()=>reject(request.error||Error("Не вдалося відкрити сховище музики"));
      request.onblocked=()=>reject(Error("Сховище музики заблоковано іншою вкладкою"));
    }).catch(err=>{musicStorageConnection=null;throw err;});
  }
  return musicStorageConnection;
}
async function musicStorage(scope,operation,audio=null,settings=null){
  const db=await openMusicStorage();
  return new Promise((resolve,reject)=>{
    const tx=db.transaction("montage",operation==="read"?"readonly":"readwrite"),store=tx.objectStore("montage");
    let a,b;
    tx.oncomplete=()=>resolve(operation==="read"?{audio:a.result,settings:b.result}:null);
    tx.onabort=tx.onerror=()=>reject(tx.error||Error("Не вдалося зберегти музичну доріжку"));
    try{
      if(operation==="read"){a=store.get([scope,"audio"]);b=store.get([scope,"settings"]);}
      else if(operation==="clear"){store.delete([scope,"audio"]);store.delete([scope,"settings"]);}
      else{
        if(operation==="full")store.put(audio,[scope,"audio"]);
        store.put(settings,[scope,"settings"]);
      }
    }catch(err){try{tx.abort();}catch{}reject(err);}
  });
}
function musicStorageAudio(state){
  return {version:1,name:state.name,sourceFile:state.sourceFile,original:state.original,
    clips:state.clips,baseGain:state.baseGain,extent:state.extent||0};
}
function musicStorageValid(record){
  if(!record||record.version!==1||!record.sourceFile||typeof record.sourceFile.arrayBuffer!=="function"||
     !Array.isArray(record.original)||record.original.length<1||record.original.length>2||
     !record.original.every(x=>x instanceof Int16Array&&x.length===record.original[0].length&&x.length>0&&x.length<=600*44100)||
     !Array.isArray(record.clips)||record.clips.length>100||!Number.isFinite(record.baseGain)||record.baseGain< -24||record.baseGain>12||
     !Number.isInteger(record.extent)||record.extent<0||record.extent>660*44100)return false;
  return record.clips.every(c=>typeof c.id==="string"&&Array.isArray(c.samples)&&c.samples.length===record.original.length&&c.samples.every(x=>x instanceof Int16Array&&x.length>=c.source_count));
}
const el = (id) => root.querySelector("#" + id);
const node = (tag, text) => { const n = document.createElement(tag); n.textContent = text; return n; };
async function api(path, method="GET", body) {
  const options = {method, credentials:"same-origin", headers:{"Content-Type":"application/json","X-CRM-Local-Session":"1"}, cache:"no-store"};
  if (body !== undefined) options.body = JSON.stringify(body);
  let response = await fetch(base+path, options);
  if (response.status === 401) {
    const session = await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});
    if (session.ok) response = await fetch(base+path,options);
  }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : Array.isArray(data.detail) ? data.detail.map(e=>({title:"Назва кампанії",audience:"Аудиторія",goal:"Мета",days:"Тривалість",start_date:"Дата початку",platforms:"Платформи",task:"Додаткове завдання"}[e.loc?.at(-1)]||"Поле")+" — "+e.msg).join("; ") : "Не вдалося виконати запит (HTTP "+response.status+")");
  return data;
}
async function crmStageCandidate(candidate) {
  const url="/api/crm/marketing-wizard/v3/drafts/"+encodeURIComponent(candidate.crm_campaign_id)+"/stage-funnel";
  const options={method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json","X-CRM-Local-Session":"1"},
    body:JSON.stringify({channel:"instagram",contact_ids:[candidate.contact_id],
      expected_updated_at:candidate.expected_updated_at,confirm:true,
      ...(candidate.stories_test_campaign_id?{stories_test_campaign_id:candidate.stories_test_campaign_id,stories_test_actor_id:candidate.actor_id,stories_test_media_id:candidate.media_id}:{})})};
  let response=await fetch(url,options);
  if(response.status===401){
    const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});
    if(session.ok)response=await fetch(url,options);
  }
  const result=await response.json();
  if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:JSON.stringify(result.detail||result));
  return result;
}
function status(s) { el("mp-status").textContent = s; }
let activeProgressButton=null;
function startGenerationProgress(button){
 const original=Array.from(button.childNodes), started=Date.now();
 const spinner=node("span","");spinner.setAttribute("aria-hidden","true");
 spinner.style.cssText="display:inline-block;width:14px;height:14px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;vertical-align:middle;margin-right:8px;animation:mp-generation-spin .8s linear infinite";
 const css=node("style","@keyframes mp-generation-spin{to{transform:rotate(360deg)}} @media(prefers-reduced-motion:reduce){[aria-busy=true] span{animation:none!important}}");
 const progress=node("span","");
 const operation=button.textContent.startsWith("Рендеринг")?"Рендеринг… ":"AI працює… ";
 const tick=()=>{progress.textContent=operation+Math.floor((Date.now()-started)/1000)+" с";};
 activeProgressButton=button;button.disabled=true;button.setAttribute("aria-busy","true");button.replaceChildren(spinner,progress,css);tick();
 const timer=setInterval(tick,1000);
 return ()=>{clearInterval(timer);button.removeAttribute("aria-busy");button.replaceChildren(...original);activeProgressButton=null;};
}
async function action(fn,progressButton=null,localVoice=false) {
  if (busy || (!localVoice&&autosaveRunning)) {status("Триває попередня операція. Дочекайтеся завершення.");return;}
  if(!localVoice&&current&&current.status!=="DRAFT"){clearTimeout(autosaveTimer);autosavePending=false;}
  if(!localVoice&&autosavePending){await flushAutosave();if(autosavePending){try{validateDraft(draft());}catch(e){status(e.message);}return;}}
  if(busy||(!localVoice&&autosaveRunning))return;
  busy=true; const stopProgress=progressButton?startGenerationProgress(progressButton):null; root.querySelectorAll("button:not([data-mp-navigation])").forEach(b=>b.disabled=true);
  try { await fn(); } catch(e) { status("Помилка: "+e.message); }
  finally { if(stopProgress)stopProgress(); busy=false; root.querySelectorAll("button:not([data-mp-navigation])").forEach(b=>b.disabled=b.dataset.mpWordTake==="pending"); syncCampaignActions(); }
}
function options() {
  const select=el("mp-products"); select.replaceChildren();
  products.forEach(p=>{const o=node("option",p.name);o.value=p.id;select.append(o);});
}
function syncCampaignActions(){
 const state=current?.status;
 el("mp-save").disabled=busy||!!current&&state!=="DRAFT";
 if(activeProgressButton!==el("mp-strategy"))el("mp-strategy").textContent=state&&state!=="DRAFT"?"Переглянути / перегенерувати стратегію":"Створити AI-стратегію";
 if(activeProgressButton!==el("mp-plan"))el("mp-plan").textContent=state==="PLAN_READY"||state&& !["DRAFT","STRATEGY_READY"].includes(state)?"Переглянути контент-план":"Створити контент-план";
}
function fill(c) {
  current=c; syncCampaignActions(); const d=c?.draft;
  el("mp-title").value=d?.title||"";
  el("mp-audience").value=d?.audience||"";
  el("mp-goal").value=d?.goal||"";
  if(typeof restoreGoals==="function")restoreGoals();
  el("mp-date").value=d?.start_date||new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Berlin",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  el("mp-days").value=d?.days||7;
  el("mp-sales-algorithm").value=d?.sales_algorithm||"";
  syncSalesTargets(d?.crm_campaign_id||"");
  for(let i=1;i<=3;i++)el("mp-story-count-"+i).value=d?.story_counts?.[i]??"";
  syncSalesFields(false);
  el("mp-task").value=d?.task||"";
  restoreTasks();
  el("mp-all").checked=!!d?.all_products;
  Array.from(el("mp-products").options).forEach(o=>o.selected=!!d?.product_ids.includes(o.value));
  root.querySelectorAll("[name=mp-platform]").forEach(o=>o.checked=d?d.platforms.includes(o.value):o.value==="instagram");
  el("mp-output").replaceChildren();
  status(c ? c.status+" · версія "+c.revision+(c.product_stale?" · Дані продукту змінилися":"") : "Нова кампанія");
}
function draft() {
  return {title:el("mp-title").value.trim(),audience:el("mp-audience").value.trim(),goal:collectGoals(),
    start_date:el("mp-date").value,days:Number(el("mp-days").value),timezone:"Europe/Berlin",task:collectTasks(),
    all_products:el("mp-all").checked,product_ids:el("mp-all").checked?[]:Array.from(el("mp-products").selectedOptions,o=>o.value),
    platforms:Array.from(root.querySelectorAll("[name=mp-platform]:checked"),o=>o.value),
    sales_algorithm:el("mp-sales-algorithm").value||null,
    crm_campaign_id:el("mp-sales-algorithm").value?el("mp-sales-funnel").value||null:null,
    story_counts:el("mp-sales-algorithm").value?[1,...[1,2,3].map(i=>Number(el("mp-story-count-"+i).value))]:null};
}
async function list() {
  campaigns=await api("/campaigns");const s=el("mp-list");s.replaceChildren();
  const empty=node("option",editorOnly?"Оберіть проєкт":"Нова кампанія");empty.value="";s.append(empty);
  campaigns.forEach(c=>{const o=node("option",c.draft.title+" — "+c.status);o.value=c.id;s.append(o);});
  s.value=current?.id||"";
}
async function artifacts() {
  const out=el("mp-output");out.replaceChildren();if(!current)return;
  const items=await api("/campaigns/"+current.id+"/artifacts");
  for(const a of items) {
    out.append(node("h3",a.kind==="strategy"?"AI-стратегія":"Контент-план"));
    if(a.kind==="strategy") {
      const labels={positioning:"Позиціонування",audience:"Аудиторія",goal:"Мета",pillars:"Теми",approach:"Підхід",metrics:"Метрики"};
      for(const [k,v] of Object.entries(a.payload)){out.append(node("h4",labels[k]||k),node("p",v));}
    } else {
      const table=node("table","");const head=node("tr","");
      ["Дата","Платформа","Продукт","Формат","Тема","Хук","CTA"].forEach(v=>head.append(node("th",v)));table.append(head);
      for(const item of a.payload){const tr=node("tr","");["date","platform","product_id","format","topic","hook","cta"].forEach(k=>tr.append(node("td",item[k])));table.append(tr);}out.append(table);
    }
  }
}
function validateDraft(d){
 if(d.sales_algorithm===STORIES_METHOD){if(!d.crm_campaign_id)throw Error("Оберіть CRM-воронку.");if(d.story_counts.slice(1).some(n=>!Number.isInteger(n)||n<1))throw Error("Вкажіть кількість Stories для днів 1–3.");}
 const checks=[
 [!d.title||d.title.length>200,"mp-title","Введіть назву кампанії (1–200 символів)."],
 [!d.all_products&&!d.product_ids.length,"mp-products","Оберіть хоча б один продукт."],
 [!d.audience||d.audience.length>2000,"mp-audience","Оберіть аудиторію або введіть власний опис (до 2000 символів)."],
 [!d.goal||d.goal.length>1000,"mp-goal-options","Оберіть мету кампанії або введіть власну (до 1000 символів)."],
 [!d.start_date,"mp-date","Оберіть дату початку."],
 [!Number.isInteger(d.days)||d.days<1||d.days>365,"mp-days","Вкажіть тривалість від 1 до 365 днів."],
 [!d.platforms.length,"mp-date","Оберіть хоча б одну платформу."],
 [d.task.length>10000,"mp-task","Додаткове завдання має містити до 10000 символів."]
 ];
 const issue=checks.find(c=>c[0]);if(!issue)return;
 let field=el(issue[1]);if(issue[1]==="mp-audience"&&audienceSelect.value!=="custom")field=audienceSelect;
 if(issue[1]==="mp-goal-options")field=field.querySelector("button");
 if(!d.platforms.length&&issue[2]==="Оберіть хоча б одну платформу.")field=root.querySelector("[name=mp-platform]");
 field.scrollIntoView({block:"center"});field.focus();throw Error(issue[2]);
}
async function save() {
  const d=draft();validateDraft(d);
  current=current?await api("/campaigns/"+current.id,"PUT",{revision:current.revision,draft:d}):await api("/campaigns","POST",d);
  fill(current);await list();updateSelection();syncAudience();
}
root.innerHTML=`<h3>Маркетингові кампанії · AI</h3>
<p>Продукти CRM → стратегія → контент-план. Публікації не запускаються автоматично.</p>
<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="mp-refresh">Завантажити кампанії</button><button class="btn" id="mp-new">Нова кампанія</button></div>
<label>Кампанія</label><select id="mp-list"><option value="">Нова кампанія</option></select>
<label>Назва</label><input id="mp-title">
<label>Продукти (можна вибрати декілька)</label><select id="mp-products" multiple size="5"></select>
<label><input type="checkbox" id="mp-all" style="width:auto"> Усі активні продукти</label>
<label>Алгоритм продажів</label><select id="mp-sales-algorithm"><option value="">Без підсценарію</option><option value="stories_first_sale_4d_v1">Продаж через Stories — 4 дні</option></select>
<div id="mp-sales-fields" hidden><label>Прив’язана CRM-воронка</label><select id="mp-sales-funnel"></select><p id="mp-sales-offer"></p><label>Кількість Stories на день (день 0: одна)</label><div style="display:flex;gap:12px;flex-wrap:wrap">${[1,2,3].map(i=>`<label>День ${i}<input id="mp-story-count-${i}" type="number" min="1" step="1" placeholder="Вкажіть"></label>`).join("")}</div></div>
<label>Аудиторія</label><textarea id="mp-audience" rows="2"></textarea>
<label>Мета</label><textarea id="mp-goal" rows="2"></textarea>
<div style="display:flex;gap:12px;flex-wrap:wrap"><div><label>Початок</label><input type="date" id="mp-date"></div><div><label>Тривалість (днів)</label><input type="number" id="mp-days" min="1" max="365" value="7"></div></div>
<label>Платформи</label><div style="display:flex;gap:12px;flex-wrap:wrap">${["instagram","facebook","telegram","youtube","tiktok"].map(p=>'<label><input style="width:auto" type="checkbox" name="mp-platform" value="'+p+'"> '+p+'</label>').join("")}</div>
<label>Додаткове завдання для AI</label><textarea id="mp-task" rows="3"></textarea>
<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn primary" id="mp-save">Зберегти кампанію</button><button class="btn" id="mp-strategy">Створити AI-стратегію</button><button class="btn" id="mp-plan">Створити контент-план</button></div>
<p id="mp-status" role="status"></p><div id="mp-output" style="overflow-x:auto"></div>`;
function syncSalesTargets(id=el("mp-sales-funnel").value){
 const s=el("mp-sales-funnel");s.replaceChildren();const blank=node("option","Оберіть CRM-воронку");blank.value="";s.append(blank);
 for(const t of salesOptions.targets){const o=node("option",t.title);o.value=t.id;s.append(o);}s.value=id;
}
function syncSalesFields(applyTarget){
 const selected=el("mp-sales-algorithm").value===STORIES_METHOD,t=salesOptions.targets.find(x=>x.id===el("mp-sales-funnel").value);
 el("mp-sales-fields").hidden=!selected;
 el("mp-days").disabled=selected;
 el("mp-sales-funnel").disabled=!selected||!!current&&current.status!=="DRAFT";
 el("mp-sales-algorithm").disabled=!!current&&current.status!=="DRAFT";
 for(let i=1;i<=3;i++)el("mp-story-count-"+i).disabled=!!current&&current.status!=="DRAFT";
 el("mp-sales-offer").textContent=t?.offer||"";
 if(selected){el("mp-days").value=4;if(applyTarget){el("mp-all").checked=false;
 root.querySelectorAll("[name=mp-platform]").forEach(o=>o.checked=o.value==="instagram");
 if(t){Array.from(el("mp-products").options).forEach(o=>o.selected=o.value===t.product_id);updateSelection();}
 }}
}
async function loadSalesOptions(){const old=el("mp-sales-funnel").value; salesOptions=await api("/sales-algorithms");syncSalesTargets(old);syncSalesFields(false);}
el("mp-sales-algorithm").addEventListener("change",()=>{syncSalesFields(true);queueAutosave();});
el("mp-sales-funnel").addEventListener("change",()=>{syncSalesFields(true);queueAutosave();});
el("mp-refresh").onclick=()=>action(async()=>{if(!editorOnly){products=await api("/products");options();await loadSalesOptions();}await list();fill(campaigns.find(c=>c.id===current?.id)||null);await renderTab();});
el("mp-new").onclick=()=>action(async()=>{fill(null);el("mp-list").value="";tab=0;await renderTab();});
el("mp-list").onchange=()=>action(async()=>{fill(campaigns.find(c=>c.id===el("mp-list").value)||null);if(editorOnly){tab=3;try{localStorage.setItem("mp-editor-only-project",current?.id||"");}catch{}}await renderTab();});
el("mp-save").onclick=()=>action(save);
for(const kind of ["strategy","plan"])el("mp-"+kind).onclick=()=>action(async()=>{
  if(!current)throw new Error("Спочатку збережіть кампанію");
  await refreshCurrent();
  if(!current)throw Error("Кампанію не знайдено.");
  if(current.product_stale)throw Error("Дані продукту змінилися. Потрібно узгодити кампанію з актуальним каталогом.");
  if(kind==="strategy"&&current.status!=="DRAFT" || kind==="plan"&&current.status!=="STRATEGY_READY"){
    if(kind==="plan"&&current.status==="DRAFT")throw Error("Спочатку створіть AI-стратегію.");
    tab=kind==="strategy"?1:2;await renderTab();return;
  }
  status("AI працює…");const result=await api("/campaigns/"+current.id+"/"+kind,"POST",{revision:current.revision});
  fill(result.campaign);await list();tab=kind==="strategy"?1:2;await renderTab();
},el("mp-"+kind));
fill(null);

let autosaveTimer=null, autosaveRunning=false, autosavePending=false;
let editSequence=0;
const draftFields=["mp-title","mp-audience","mp-goal","mp-date","mp-days","mp-task","mp-all","mp-products","mp-story-count-1","mp-story-count-2","mp-story-count-3"];
function queueAutosave(){
 editSequence++;
 clearTimeout(autosaveTimer);
 if(!current||current.status!=="DRAFT")return;
 autosavePending=true;
 status("Незбережені зміни…");
 autosaveTimer=setTimeout(flushAutosave,1000);
}
async function flushAutosave(){
 if(!autosavePending||autosaveRunning)return;
 if(busy){autosaveTimer=setTimeout(flushAutosave,250);return}
 if(!current||current.status!=="DRAFT"){autosavePending=false;return}
 const snapshot=draft(), id=current.id, revision=current.revision, sequence=editSequence;
 if(!snapshot.title||!snapshot.audience||!snapshot.goal||!snapshot.start_date||!snapshot.platforms.length||(!snapshot.all_products&&!snapshot.product_ids.length)){
 status("Автозбереження: заповніть обов’язкові поля");return;
 }
 autosaveRunning=true;autosavePending=false;
 const controls=root.querySelectorAll("button:not([data-mp-navigation]):not([data-mp-local-voice]), #mp-list");
 controls.forEach(b=>b.disabled=true);
 try{
 const saved=await api("/campaigns/"+id,"PUT",{revision,draft:snapshot});
 if(current?.id===id){current=saved;campaigns=campaigns.map(c=>c.id===id?saved:c);const option=Array.from(el("mp-list").options).find(o=>o.value===id);if(option)option.textContent=saved.draft.title+" — "+saved.status;status("Автозбережено · версія "+saved.revision);}
 }catch(e){status("Автозбереження не виконано: "+e.message+"; введені дані залишено у формі.");}
 finally{autosaveRunning=false;controls.forEach(b=>b.disabled=busy||b.dataset.mpWordTake==="pending");if(editSequence!==sequence&&autosavePending){clearTimeout(autosaveTimer);autosaveTimer=setTimeout(flushAutosave,1000)}}
}
draftFields.forEach(id=>el(id).addEventListener("input",queueAutosave));
root.querySelectorAll("[name=mp-platform],#mp-products,#mp-all").forEach(n=>n.addEventListener("change",queueAutosave));

const tabs=node("div","");tabs.style.cssText="display:flex;gap:8px;flex-wrap:wrap;margin:12px 0";
const panel=node("div","");panel.style.cssText="padding:12px;border:1px solid #cbd5e1;border-radius:10px";
root.prepend(tabs);root.append(panel);
const original=Array.from(root.children).filter(n=>n!==tabs&&n!==panel&&n.id!=="mp-status");
const style=node("style",`
#marketing-publication-root [hidden]{display:none!important}
#marketing-publication-root input:not([type=checkbox]):not([type=radio]):not([hidden]),
#marketing-publication-root textarea:not([hidden]),
#marketing-publication-root select:not([hidden]){display:block!important;visibility:visible!important;opacity:1!important;width:100%;max-width:760px;min-height:38px;padding:8px;border:1px solid #aab2bf;border-radius:6px;box-sizing:border-box;background:#fff;color:#17202c}
#marketing-publication-root select[multiple]{min-height:130px}
#marketing-publication-root input[type=date],#marketing-publication-root input[type=number]{width:auto}
#marketing-publication-root button[aria-pressed=true]{background:#17202c;color:white;border-color:#17202c}
`);
root.prepend(style);
const campaignPicker=node("div","");
campaignPicker.style.cssText="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:10px 0";
const listLabel=el("mp-list").previousElementSibling;
const refreshBar=el("mp-refresh").parentElement;
campaignPicker.append(refreshBar,listLabel,el("mp-list"));
root.insertBefore(campaignPicker,tabs.nextSibling);
const formNodes=original.filter(n=>n!==refreshBar&&n!==listLabel&&n!==el("mp-list"));
function formHint(id,placeholder,description){
 const field=el(id);field.placeholder=placeholder;
 const hint=node("p",description);hint.style.cssText="font-size:13px;color:#526174;margin:4px 0 12px";
 field.after(hint);formNodes.push(hint);
}
formHint("mp-title","Наприклад: Хорар — холодний старт","Внутрішня назва кампанії, щоб знайти її у списку.");
const audienceField=el("mp-audience");
const audienceSelect=node("select","");
const audienceNote=node("p","Оберіть готовий сегмент. Це аудиторія для AI-стратегії, а не дозвіл на розсилку.");
const audienceValues=new Map();
function addAudience(key,label,value){
 const option=node("option",label);option.value=key;audienceSelect.append(option);audienceValues.set(key,value);
}
addAudience("","Оберіть аудиторію","");
addAudience("cold","Холодна аудиторія","Холодна аудиторія");
addAudience("warm","Тепла аудиторія","Тепла аудиторія");
addAudience("both","Холодна + тепла","Холодна та тепла аудиторія");
addAudience("custom","Інша / власний опис","");
audienceField.before(audienceSelect);audienceField.after(audienceNote);
formNodes.push(audienceSelect,audienceNote);
function syncAudience(){
 const value=audienceField.value;
 const match=[...audienceValues].find(([key,v])=>key!=="custom"&&v===value);
 audienceSelect.value=match?match[0]:"custom";
 audienceField.style.setProperty("display",audienceSelect.value==="custom"?"block":"none","important");
}
audienceSelect.onchange=()=>{
 if(audienceSelect.value!=="custom")audienceField.value=audienceValues.get(audienceSelect.value)||"";
 if(audienceSelect.value==="custom"){audienceField.style.setProperty("display","block","important");audienceField.focus();}else syncAudience();
 queueAutosave();
};
async function loadAudienceGroups(){
 try{
   const url="/api/crm/interest-groups/v18";
   const opts={credentials:"same-origin",cache:"no-store"};
   let response=await fetch(url,opts);
   if(response.status===401){
     const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});
     if(session.ok)response=await fetch(url,opts);
   }
   if(!response.ok)throw Error("HTTP "+response.status);
   const data=await response.json();
   if(!Array.isArray(data.groups))throw Error("Некоректний формат груп");
   for(const g of data.groups){
     const key="crm:"+JSON.stringify([g.lifecycle,g.category,g.key]);
     if(audienceValues.has(key))continue;
     const life=g.lifecycle==="cold"?"Холодна":g.lifecycle==="warm"?"Тепла":String(g.lifecycle);
     addAudience(key,"CRM · "+life+" · "+g.label+" ("+g.count+")","CRM · "+life+" · "+g.label+" [група: "+JSON.stringify([g.lifecycle,g.category,g.key])+"]");
   }
   audienceNote.textContent="Оберіть готовий сегмент або групу CRM. Кількість контактів — довідкова; розсилки не запускаються.";
   syncAudience();
 }catch(e){audienceNote.textContent="Групи CRM недоступні: "+e.message+". Базові сегменти залишаються доступними.";}
}

const goalBox=node("div","");
goalBox.id="mp-goal-options";
goalBox.style.cssText="position:relative;width:100%;max-width:760px;margin:8px 0";
const goalToggle=node("button","Оберіть цілі");goalToggle.type="button";
goalToggle.style.cssText="display:flex;width:100%;justify-content:space-between;text-align:left;padding:9px;border:1px solid #aab2bf;border-radius:6px;background:white;color:#17202c";
goalToggle.setAttribute("aria-expanded","false");
const goalMenu=node("div","");
goalMenu.style.cssText="position:absolute;top:100%;left:0;right:0;z-index:30;background:white;color:#17202c;border:1px solid #aab2bf;border-radius:6px;box-shadow:0 6px 18px #0002;max-height:260px;overflow:auto;padding:6px";
goalMenu.hidden=true;
function closeGoalMenu(){goalMenu.hidden=true;goalToggle.setAttribute("aria-expanded","false");}
function refreshGoalToggle(){
 const values=Array.from(goalMenu.querySelectorAll("input:checked"),c=>c.value);
 goalToggle.textContent=(values.length?values.join(", "):"Оберіть цілі")+" ▾";
}
goalToggle.onclick=()=>{goalMenu.hidden=!goalMenu.hidden;goalToggle.setAttribute("aria-expanded",String(!goalMenu.hidden));};
document.addEventListener("click",e=>{if(!goalBox.contains(e.target))closeGoalMenu();});
goalBox.addEventListener("keydown",e=>{if(e.key==="Escape"){closeGoalMenu();goalToggle.focus();}});
for(const value of ["Інтрига та формування цікавості до продукту","Продаж продукту","Прогрів аудиторії","Залучення нових клієнтів","Звернення в Direct","Збільшення охоплення","Знайомство з продуктом","Формування довіри","Повторні продажі","Повернення неактивних клієнтів","Збір заявок на консультацію"]){
 const label=node("label","");label.style.cssText="display:flex!important;align-items:center;justify-content:flex-start!important;gap:9px;width:100%;padding:6px;box-sizing:border-box;cursor:pointer";
 const check=node("input","");check.type="checkbox";check.value=value;check.name="mp-goal-preset";
 check.style.cssText="width:16px!important;min-width:16px!important;max-width:16px!important;flex:0 0 16px!important;margin:0!important";
 check.addEventListener("change",()=>{refreshGoalToggle();queueAutosave();});label.append(check,node("span",value));goalMenu.append(label);
}
goalBox.append(goalToggle,goalMenu);
el("mp-goal").before(goalBox);formNodes.push(goalBox);
formHint("mp-goal","Додаткова або специфічна мета (необов’язково)","Оберіть одну чи кілька цілей галочками. Власний текст можна додати або залишити порожнім.");
function collectGoals(){
 const selected=Array.from(root.querySelectorAll("[name=mp-goal-preset]:checked"),n=>n.value);
 const custom=el("mp-goal").value.trim();
 return [...selected,...(custom?[custom]:[])].join("\n");
}
function restoreGoals(){
 const field=el("mp-goal"),checks=Array.from(root.querySelectorAll("[name=mp-goal-preset]"));
 if(!checks.length)return;
 const lines=field.value.split("\n");
 checks.forEach(c=>c.checked=lines.includes(c.value));
 refreshGoalToggle();
 field.value=lines.filter(line=>!checks.some(c=>c.value===line)).join("\n");
}
restoreGoals();
const taskBox=node("div","");
taskBox.id="mp-task-options";
taskBox.style.cssText="position:relative;width:100%;max-width:760px;margin:8px 0";
const taskToggle=node("button","Оберіть додаткові завдання");taskToggle.type="button";
taskToggle.style.cssText="display:flex;width:100%;justify-content:space-between;text-align:left;padding:9px;border:1px solid #aab2bf;border-radius:6px;background:white;color:#17202c";
taskToggle.setAttribute("aria-expanded","false");
const taskMenu=node("div","");
taskMenu.style.cssText="position:absolute;top:100%;left:0;right:0;z-index:30;background:white;color:#17202c;border:1px solid #aab2bf;border-radius:6px;box-shadow:0 6px 18px #0002;max-height:260px;overflow:auto;padding:6px";
taskMenu.hidden=true;
function closeTaskMenu(){taskMenu.hidden=true;taskToggle.setAttribute("aria-expanded","false");}
function refreshTaskToggle(){
 const values=Array.from(taskMenu.querySelectorAll("input:checked"),c=>c.value);
 taskToggle.textContent=(values.length?values.join(", "):"Оберіть додаткові завдання")+" ▾";
}
taskToggle.onclick=()=>{taskMenu.hidden=!taskMenu.hidden;taskToggle.setAttribute("aria-expanded",String(!taskMenu.hidden));};
document.addEventListener("click",e=>{if(!taskBox.contains(e.target))closeTaskMenu();});
taskBox.addEventListener("keydown",e=>{if(e.key==="Escape"){closeTaskMenu();taskToggle.focus();}});
for(const value of ["Акцент на проблемах клієнта","Опрацювання заперечень","Демонстрація експертності","Освітній контент","Історії та відгуки клієнтів (лише реальні)","Емоційне залучення","М’які продажі","Прямі продажі","Інтригуючі заголовки","Посилена інтрига","Стимулювання коментарів та звернень у Direct"]){
 const label=node("label","");label.style.cssText="display:flex!important;align-items:center;justify-content:flex-start!important;gap:9px;width:100%;padding:6px;box-sizing:border-box;cursor:pointer";
 const check=node("input","");check.type="checkbox";check.value=value;check.name="mp-task-preset";
 check.style.cssText="width:16px!important;min-width:16px!important;max-width:16px!important;flex:0 0 16px!important;margin:0!important";
 check.addEventListener("change",()=>{refreshTaskToggle();queueAutosave();});label.append(check,node("span",value));taskMenu.append(label);
}
taskBox.append(taskToggle,taskMenu);
el("mp-task").before(taskBox);formNodes.push(taskBox);
formHint("mp-task","Специфічне завдання для AI (необов’язково)","Оберіть потрібні завдання галочками або залиште порожнім.");
function collectTasks(){
 const selected=Array.from(root.querySelectorAll("[name=mp-task-preset]:checked"),n=>n.value);
 const custom=el("mp-task").value.trim();
 return [...selected,...(custom?[custom]:[])].join("\n");
}
function restoreTasks(){
 const field=el("mp-task"),checks=Array.from(root.querySelectorAll("[name=mp-task-preset]"));
 if(!checks.length)return;
 const lines=field.value.split("\n");
 checks.forEach(c=>c.checked=lines.includes(c.value));
 refreshTaskToggle();
 field.value=lines.filter(line=>!checks.some(c=>c.value===line)).join("\n");
}
restoreTasks();

const selection=node("div","");
selection.style.cssText="padding:10px;margin:8px 0;border:1px solid #aab2bf;border-radius:8px";
el("mp-products").after(selection);formNodes.push(selection);
function updateSelection(){
 selection.replaceChildren();
 const chosen=el("mp-all").checked?products:products.filter(p=>Array.from(el("mp-products").selectedOptions).some(o=>o.value===String(p.id)));
 selection.append(node("strong","Обрано продуктів: "+chosen.length));
 for(const p of chosen){
   const chip=node("span",p.name);chip.style.cssText="display:inline-block;background:#e7efff;color:#173b78;border:1px solid #a6bde9;border-radius:6px;padding:5px 9px;margin:5px";
   selection.append(chip);
 }
 if(!chosen.length)selection.append(node("p","Оберіть продукт зі списку. Для кількох продуктів утримуйте Cmd (Mac) або Ctrl (Windows)."));
 el("mp-products").disabled=el("mp-all").checked;
}
el("mp-products").addEventListener("change",updateSelection);
el("mp-all").addEventListener("change",updateSelection);
const example=node("button","Заповнити приклад холодної кампанії");example.type="button";example.className="btn";
example.onclick=()=>{
 const chosen=el("mp-all").checked?products:products.filter(p=>Array.from(el("mp-products").selectedOptions).some(o=>o.value===String(p.id)));
 if(!chosen.length){status("Спочатку оберіть продукт.");return;}
 const names=chosen.map(p=>p.name).join(", ");
 const horary=chosen.length===1&&/хорар/i.test(names);
 const values={"mp-title":names+" — холодний старт","mp-audience":horary?"Холодна аудиторія Instagram, яка шукає ясності у питаннях стосунків, роботи, фінансів та життєвих рішень.":"Холодна аудиторія, яка ще не знайома зі спеціалістом і цікавиться продуктом: "+names+".","mp-goal":"Познайомити аудиторію з продуктом, сформувати довіру, отримати цільові звернення в Direct та продажі.","mp-task":"Побудувати послідовний прогрів через Reels, Stories та пости. Пояснити продукт, показати приклади, опрацювати заперечення. "+(horary?"CTA: напишіть ХОРАР у Direct. ":"")+"Без гарантій результату та агресивних продажів."};
 for(const [id,value] of Object.entries(values)){if(id==="mp-goal"? !collectGoals():id==="mp-task"? !collectTasks():!el(id).value.trim())el(id).value=value;}
 syncAudience();queueAutosave();status("Приклад заповнено лише у порожніх полях. Перевірте та збережіть кампанію.");
};
el("mp-title").before(example);formNodes.push(example);
const guide=node("p","1. Оберіть продукт → 2. Заповніть аудиторію та мету → 3. Збережіть кампанію → 4. Створіть AI-стратегію → 5. Створіть контент-план → 6. AI Studio.");
guide.style.cssText="padding:10px;background:#eef3fa;color:#173b78;border-radius:8px";
el("mp-title").before(guide);formNodes.push(guide);


const sections=["Кампанії","AI-стратегія","Контент-план","AI Studio","Бібліотека","Календар","Реакції та воронки","Аналітика","Інтеграції","Фірмовий стиль"];
let tab=editorOnly?3:0;
const studioSelections=new Map(),studioFilters=new Map(),studioTextDrafts=new Map();
// STUDIO_NAV_HELPERS_BEGIN
function studioFormat(t){
 const fmt=String(t.brief?.format||"").trim().toLowerCase();
 const platform=String(t.brief?.platform||"");
 const reel=["reel","reels","рілс"].includes(fmt),story=["story","stories","сторіс"].includes(fmt);
 const image=["image","image_post","photo","фото","зображення","фотопост","пост","post"].includes(fmt);
 const kind=reel?"video":story?"story":image?"image":"text";
 return {kind,label:reel?"Reels · відео":story?"Stories · фото / відео":image?"Пост · зображення":(fmt||"Текст / інший формат"),video:platform==="instagram"&&(reel||story),image:platform==="instagram"&&(image||story)};
}
function studioStatus(status){
 return ({PENDING:"Очікує тексту",DRAFT:"Чернетка",GENERATING:"Генерується",FAILED:"Помилка генерації",REVIEW_REQUIRED:"На перевірці",APPROVED:"Погоджено",PLAN_READY:"План готовий",READY:"Готова",SCHEDULED:"Заплановано",ACTIVE:"Активна",PAUSED:"Призупинена",COMPLETED:"Завершено",CANCELLED:"Скасовано"})[status]||String(status||"—");
}
function studioMediaAccess(c,t){
 if(t.existing_story)return {ok:false,reason:"Stories вже опублікована."};
 if(c.draft?.sales_algorithm===STORIES_METHOD&&["SCHEDULED","ACTIVE","PAUSED"].includes(c.status)&&!t.publication_locked&&t.revision>0&&["REVIEW_REQUIRED","APPROVED"].includes(t.status)&&!c.product_stale)return {ok:true,reason:""};
 if(c.product_stale)return {ok:false,reason:"Дані продукту змінилися. Оновіть кампанію перед монтажем."};
 if(t.revision===0&&t.status==="DRAFT"&&["PLAN_READY","REVIEW_REQUIRED"].includes(c.status))return {ok:true,localOnly:true,reason:"Локальний монтаж доступний без тексту. Для публікації збережіть текст, погодьте матеріал і створіть фінальний файл."};
 if(!(t.revision>0))return {ok:false,reason:"Редагування цієї чернетки недоступне в поточному статусі кампанії."};
 if(c.status==="REVIEW_REQUIRED"&&["REVIEW_REQUIRED","APPROVED"].includes(t.status))return {ok:true,reason:""};
 if(["READY","SCHEDULED"].includes(c.status)&&t.status==="APPROVED")return {ok:true,reason:""};
 return {ok:false,reason:"Монтаж заблоковано: кампанія — "+studioStatus(c.status)+", матеріал — "+studioStatus(t.status)+". Потрібна актуальна збережена версія до активації."};
}
function studioGroups(tasks,filter={}){
 const q=String(filter.search||"").trim().toLocaleLowerCase("uk");
 const list=tasks.filter(t=>(!filter.date||t.brief.date===filter.date)&&(!filter.kind||studioFormat(t).kind===filter.kind)&&(!q||[t.brief.topic,t.brief.hook,t.brief.platform,studioFormat(t).label].join(" ").toLocaleLowerCase("uk").includes(q)));
 const groups=new Map();
 for(const t of list.slice().sort((a,b)=>String(a.brief.date).localeCompare(String(b.brief.date))||String(a.existing_story?.published_at||"9999").localeCompare(String(b.existing_story?.published_at||"9999"))||Number(a.item_index??0)-Number(b.item_index??0)||String(a.id).localeCompare(String(b.id)))){
   const key=String(t.brief.date||"Без дати");if(!groups.has(key))groups.set(key,[]);groups.get(key).push(t);
 }
 return [...groups.entries()];
}
// STUDIO_NAV_HELPERS_END
async function carryDraftBrowserState(endpoint,revision){
 if(revision!==1)return;
 const marker="mp-studio-draft-carried:"+endpoint;
 if(localStorage.getItem(marker)==="1")return;
 // Copy only known studio keys; never replace existing revision-one work.
 const prefixes=["mp-studio-video-background:","mp-director-captions-v1:","mp-director-caption-style-v1:","mp-director-scene-style-v1:","mp-studio-output-mode:","mp-project-duration:","mp-studio-layout-v2:","mp-studio-voice-config-v1:","mp-studio-word-options-v1:","mp-studio-voice-track-v1:","mp-voice-project-placement-v1:","mp-jpeg-ratio:","mp-active-media-preview:"];
 const pairs=prefixes.map(prefix=>[prefix+endpoint+":0",prefix+endpoint+":1"]);
 for(const suffix of ["",":manual-v1",":auto-v1",":effects-v1",":text-drafts-v1"])pairs.push(["mp-word-animation:"+endpoint+":0"+suffix,"mp-word-animation:"+endpoint+":1"+suffix]);
 const existing=pairs.some(([old])=>localStorage.getItem(old)!==null);
 if(existing){
   for(const suffix of ["",":manual-voice"]){
     const oldScope=endpoint+"?revision=0"+suffix,newScope=endpoint+"?revision=1"+suffix;
     const before=await musicStorage(oldScope,"read"),after=await musicStorage(newScope,"read");
     if(after.audio==null&&after.settings==null&&(before.audio!=null||before.settings!=null)){
       if(before.audio!=null)await musicStorage(newScope,"full",before.audio,before.settings??null);
       else await musicStorage(newScope,"settings",null,before.settings);
     }
   }
   for(const [old,next] of pairs){const value=localStorage.getItem(old);if(value!==null&&localStorage.getItem(next)===null)localStorage.setItem(next,value);}
 }
 localStorage.setItem(marker,"1");
}
function studioDateLabel(date){
 const parts=String(date).match(/^(\d{4})-(\d{2})-(\d{2})$/);
 if(!parts)return String(date);
 const d=new Date(date+"T12:00:00Z");
 return Number.isNaN(d.getTime())?date:new Intl.DateTimeFormat("uk-UA",{weekday:"long",day:"numeric",month:"long",year:"numeric",timeZone:"UTC"}).format(d);
}

const pathFor=()=>{if(!current)throw Error("Оберіть кампанію");return "/campaigns/"+current.id};
const btn=(label,fn)=>{const b=node("button",label);b.type="button";b.className="btn";const generation=/^(Рендеринг|Перегенерувати|Згенерувати|AI-генерація|Створити (AI-стратегію|контент-план|завдання з плану|JPEG|MP4))/.test(label);b.onclick=()=>action(fn,generation?b:null);return b};
const refreshCurrent=async()=>{await list();current=campaigns.find(c=>c.id===current?.id)||null;if(current)status(current.status+" · версія "+current.revision)};
const showRecords=(records,fields)=>{const table=node("table","");const h=node("tr","");fields.forEach(k=>h.append(node("th",k)));table.append(h);for(const r of records){const tr=node("tr","");fields.forEach(k=>tr.append(node("td",String(r[k]??"—"))));table.append(tr)}panel.append(table)};
async function renderTab(){syncCampaignActions();
 updateSelection();
 formNodes.forEach(n=>{n.hidden=tab!==0;if(tab!==0)n.style.setProperty("display","none","important");else n.style.removeProperty("display");});panel.hidden=tab===0;if(tab===0)panel.style.setProperty("display","none","important");else panel.style.setProperty("display","block","important");panel.replaceChildren();
 if(tab===0)syncAudience();
 tabs.querySelectorAll("button").forEach((b,i)=>b.setAttribute("aria-pressed",String(i===tab)));
 if(!tab)return;
 if(!editorOnly)panel.append(node("h3",sections[tab]));
 if(tab===9){
   const data=await api("/brand-kit");const fields={};
   for(const [key,label] of [["background","Початок градієнта"],["middle","Середина градієнта"],["end","Кінець градієнта"],["accent","Акцент"],["foreground","Текст"],["style","Правила фірмового стилю"]]){
     const input=node(key==="style"?"textarea":"input","");if(key!=="style")input.type="color";else input.rows=5;
     input.value=data.kit[key];fields[key]=input;panel.append(node("p",label),input);
   }
   panel.append(btn("Зберегти фірмовий стиль",async()=>{await api("/brand-kit","PUT",Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value])));status("Фірмовий стиль збережено.");}));
   return;
 }
 if(tab===8){
   const readiness=await api("/integrations");
   panel.append(node("p","Показана лише наявність налаштувань і прапорців. Токени, права API та успішні публікації тут не перевіряються."));
   const config=readiness.settings||{};
   panel.append(node("h4","Керування інтеграціями"));
   panel.append(node("p","Прапорці застосовуються після перезапуску сервера 8000. Зміни не запускають публікацію самі по собі."));
   const controls=[
     ["MARKETING_WORKER_ENABLED","Фоновий воркер"],
     ["MARKETING_INSTAGRAM_ENABLED","Instagram: транспорт"],
     ["MARKETING_FACEBOOK_ENABLED","Facebook: транспорт"],
     ["MARKETING_TELEGRAM_ENABLED","Telegram: транспорт"],
     ["MARKETING_META_BRIDGE_ENABLED","Meta: обробка подій"],
     ["MARKETING_INSTAGRAM_INSIGHTS_ENABLED","Instagram: статистика"],
     ["MARKETING_FUNNEL_AUTO_PREPARE_ENABLED","CRM: автоматично готувати кандидатів"],
     ["MARKETING_STUDIO_PUBLIC_ENABLED","AI Studio: публічні медіафайли"],
     ["MARKETING_PUBLICATION_LIVE_ENABLED","ДОЗВІЛ НА ЗОВНІШНЮ ПУБЛІКАЦІЮ"]
   ];
   const switches={};
   for(const [key,label] of controls){
     const line=node("label","");line.style.cssText="display:flex;align-items:center;gap:10px;margin:9px 0";
     const checkbox=node("input","");checkbox.type="checkbox";checkbox.checked=!!config[key];checkbox.style.width="auto";
     switches[key]=checkbox;line.append(checkbox,node("span",label));panel.append(line);
   }
   const state=node("p","Поточні значення отримані від запущеного сервера. Після збереження потрібен перезапуск порту 8000.");
   panel.append(btn("Зберегти налаштування інтеграцій",async()=>{
     const flags=Object.fromEntries(Object.entries(switches).map(([k,c])=>[k,c.checked]));
     const live=flags.MARKETING_PUBLICATION_LIVE_ENABLED;
     if(live&&!config.MARKETING_PUBLICATION_LIVE_ENABLED){
       if(!window.confirm("УВАГА! Після перезапуску це може дозволити реальні публікації в Instagram, Facebook або Telegram. Підтвердити?"))return;
       const phrase=window.prompt("Щоб дозволити реальні публікації, введіть точно: LIVE");
       if(phrase!=="LIVE")return;
     }
     const result=await api("/integrations","PUT",{flags,confirm_live:live});
     state.textContent=result.restart_required?"Збережено. Перезапустіть тільки сервер 8000, після чого оновіть сторінку.":"Збережено.";
     status("Налаштування збережено. Сервер 8000 потребує перезапуску.");
   }),state);
   const simple=[
     ["Фоновий воркер",readiness.worker.enabled],
     ["Дозвіл на зовнішні публікації",readiness.worker.publishing_master_switch],
     ["Instagram: облікові дані",readiness.platforms.instagram.credentials_present],
     ["Instagram: публікація зображень",readiness.platforms.instagram.ready_to_attempt],
     ["Facebook: текстові пости",readiness.platforms.facebook.ready_to_attempt],
     ["Telegram: текстові пости",readiness.platforms.telegram.ready_to_attempt],
     ["Meta Webhook: конфігурація",readiness.instagram_events.signed_webhook_configuration_present],
     ["Meta: обробка коментарів",readiness.instagram_events.marketing_bridge_enabled],
     ["Instagram: статистика",readiness.instagram_events.insights_collection_enabled],
     ["CRM: автопідготовка кандидатів",readiness.instagram_events.automated_candidate_preparation_enabled],
     ["AI Studio: встановлено Pillow",readiness.creative_studio.pillow_available],
     ["AI Studio: HTTPS-конфігурація коректна",readiness.creative_studio.public_media_config_valid],
   ];
   showRecords(simple.map(([component,flag])=>({component,status:flag?"Налаштовано / увімкнено":"Не налаштовано / вимкнено"})),["component","status"]);
   panel.append(node("h4","Обмеження"));
   for(const note of readiness.notes)panel.append(node("p",note));
   return;
 }
 if(!current){panel.append(node("p",editorOnly?"Оберіть проєкт у списку вище.":"Оберіть кампанію у першій вкладці."));return}
 const p=pathFor();
 if(tab===1||tab===2){
 const kind=tab===1?"strategy":"plan";
 const versions=(await api(p+"/artifacts")).filter(x=>x.kind===kind);
 const latest=versions.at(-1);
 if(kind==="strategy"&&latest&&["STRATEGY_READY","PLAN_READY"].includes(current.status)){
   const clarification=node("textarea","");clarification.rows=3;clarification.placeholder="Що змінити у стратегії? (необов’язково)";
   panel.append(node("h4","Уточнення до стратегії"),clarification,node("p","Попередні версії збережуться. Якщо контент-план вже існує, він буде оновлений разом зі стратегією."));
   const regen=btn("Перегенерувати стратегію",async()=>{
     clarification.disabled=true;
     try{
       status("AI генерує та перевіряє стратегію…");
       const r=await api(p+"/strategy/regenerate","POST",{revision:current.revision,clarification:clarification.value.trim()});
       current=r.campaign;await refreshCurrent();await renderTab();status(r.plan?"Стратегію та контент-план оновлено.":"Стратегію оновлено.");
     }finally{
       clarification.disabled=false;
     }
   });regen.id="mp-regenerate-strategy";panel.append(regen);
 }else if(!latest&&((kind==="strategy"&&current.status==="DRAFT")||(kind==="plan"&&current.status==="STRATEGY_READY"))){
   panel.append(btn(kind==="strategy"?"Створити AI-стратегію":"Створити контент-план",async()=>{const r=await api(p+"/"+kind,"POST",{revision:current.revision});current=r.campaign;await refreshCurrent();await renderTab()}));
 }else if(kind==="strategy"&&latest){panel.append(node("p","Перегенерація недоступна після створення матеріалів або активації."));}
 if(latest){
   const history=node("select","");for(const v of versions.slice().reverse()){const o=node("option","Версія "+v.revision+(v===latest?" · актуальна":" · архів"));o.value=String(v.revision);history.append(o);}
   const detail=node("div","");panel.append(node("h4","Історія версій"),history,detail);
   function rewriteButton(field,index,input){
     const b=node("button","Переробити AI");b.type="button";b.className="btn";
     b.onclick=()=>{
       if(busy)return;
       const dialog=node("dialog","");dialog.style.cssText="width:min(620px,90vw);padding:20px;border-radius:12px";
       const original=node("textarea","");original.rows=5;original.value=input.value;original.readOnly=true;
       const notes=node("textarea","");notes.rows=4;notes.placeholder="Що саме переробити?";
       const result=node("textarea","");result.rows=5;result.hidden=true;
       const apply=node("button","Застосувати до поля");apply.type="button";apply.disabled=true;
       const close=node("button","Закрити");close.type="button";close.onclick=()=>dialog.close();
       const run=node("button","Перегенерувати текст");run.type="button";run.className="btn";
       const message=node("p","");
       run.onclick=async()=>{
         if(busy||!notes.value.trim()){message.textContent="Введіть уточнення.";return;}
         await action(async()=>{
           close.disabled=true;notes.disabled=true;apply.disabled=true;
           try{
             const r=await api(p+"/field/rewrite","POST",{revision:current.revision,kind,field,index,text:original.value,clarification:notes.value.trim()});
             result.value=r.text;result.hidden=false;message.textContent="Перевірте результат перед застосуванням.";
           }finally{close.disabled=false;notes.disabled=false;apply.disabled=result.hidden;}
         },run);
       };
       apply.onclick=()=>{if(busy||!result.value.trim())return;input.value=result.value;input.dispatchEvent(new Event("input"));dialog.close();};
       dialog.addEventListener("cancel",e=>{if(busy)e.preventDefault();});
       dialog.addEventListener("close",()=>dialog.remove());
       dialog.append(node("h3","Переробити окремий текст"),node("p",field),original,node("h4","Уточнення"),notes,run,message,result,apply,close);
       document.body.append(dialog);dialog.showModal();
     };return b;
   }
   function displayVersion(){
     const v=versions.find(x=>String(x.revision)===history.value)||latest;detail.replaceChildren();
     if(kind==="plan"){
       const table=node("table","");const keys=[...(current.draft.sales_algorithm?["campaign_day","story_index"]:[]),"date","platform","product_id","format","topic","hook","cta"];const head=node("tr","");keys.forEach(k=>head.append(node("th",k)));table.append(head);
       const editable=v===latest&&current.status==="PLAN_READY";
       const edited=v.payload.map(item=>({...item}));
       if(editable){
         const notes=node("textarea","");notes.rows=4;notes.placeholder="Зауваження до плану: що саме AI має переробити?";
         detail.append(node("h4","Зауваження до контент-плану"),notes,btn("Перегенерувати план",async()=>{
           if(JSON.stringify(edited)!==JSON.stringify(v.payload)&&!confirm("Незбережені ручні зміни буде втрачено. Продовжити?"))return;
           const r=await api(p+"/plan/regenerate","POST",{revision:current.revision,clarification:notes.value.trim()});
           current=r.campaign;await refreshCurrent();await renderTab();status("Контент-план перегенеровано.");
         }),btn("Зберегти зміни плану",async()=>{
           const r=await api(p+"/plan","PUT",{revision:current.revision,items:edited});
           current=r.campaign;await refreshCurrent();await renderTab();status("Зміни плану збережено.");
         }));
       }
       const dateInputs=[];
       const minDate=current.draft.start_date;
       const shiftDate=(value,delta)=>{const d=new Date(value+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+delta);return d.toISOString().slice(0,10);};
       const maxDate=shiftDate(minDate,current.draft.days-1);
       function changeDate(index,value){
         if(!value||value<minDate||value>maxDate){dateInputs[index].value=edited[index].date;status("Дата має бути в межах кампанії.");return;}
         edited[index].date=value;dateInputs[index].value=value;
       }
       for(const [index,item] of v.payload.entries()){
         const tr=node("tr","");
         keys.forEach(k=>{
           const td=node("td","");
           if(editable&&k==="date"&&!current.draft.sales_algorithm){
             const input=node("input","");input.type="date";input.min=minDate;input.max=maxDate;input.value=item.date;dateInputs[index]=input;
             input.onchange=()=>changeDate(index,input.value);
             const arrow=(label,delta)=>{const b=node("button",label);b.type="button";b.title=delta<0?"Попередній день":"Наступний день";b.onclick=()=>changeDate(index,shiftDate(edited[index].date,delta));return b;};
             const swap=node("select","");const placeholder=node("option","Поміняти місцями…");placeholder.value="";swap.append(placeholder);
             v.payload.forEach((other,j)=>{if(j!==index){const o=node("option",(j+1)+" · "+other.date+" · "+other.format+" · "+other.topic);o.value=String(j);swap.append(o);}});
             swap.onchange=()=>{if(swap.value==="")return;const j=Number(swap.value),old=edited[index].date;changeDate(index,edited[j].date);changeDate(j,old);swap.value="";};
             td.append(input,arrow("←",-1),arrow("→",1),swap);
           }else if(editable&&["topic","hook","cta"].includes(k)){
             const input=node("textarea","");input.rows=4;input.value=item[k];input.style.minWidth="150px";input.oninput=()=>{edited[index][k]=input.value;};td.append(input,rewriteButton(k,index,input));
           }else td.textContent=String(item[k]??"");
           tr.append(td);
         });table.append(tr);
       }detail.append(table);
     }else{
       for(const [k,value] of Object.entries(v.payload)){
         if(k==="editorial_audit"){detail.append(node("h4","Незалежний аудит"));for(const r of value)detail.append(node("p",(r.passed?"✓ ":"✗ ")+r.requirement+" — "+r.reason+" · "+(r.evidence||""))); }
         else detail.append(node("h4",k==="clarification"?"Уточнення оператора":k),node("p",String(value)));
       }
     }
   }
   history.onchange=displayVersion;displayVersion();
 }
 }else if(tab===3||tab===4){
 if(tab===3&&!editorOnly)panel.append(btn("Створити завдання з плану",async()=>{await api(p+"/content","POST",{revision:current.revision});await refreshCurrent();await renderTab();const created=await api(p+"/content");if(!created.length)throw Error("Сервер не повернув жодного завдання після створення.");status("Завдань у AI Studio: "+created.length)}),btn("Згенерувати наступні 5 матеріалів",async()=>{const r=await api(p+"/content/generate-batch","POST");await refreshCurrent();await renderTab();status("Залишилось: "+r.remaining+"; помилок: "+r.results.filter(x=>x.status==="FAILED").length)}));
 const lecture=current.draft.sales_algorithm===STORIES_METHOD;
 const allTasks=await api(p+"/content");
 const tasks=editorOnly?allTasks.filter(t=>studioFormat(t).video):allTasks;
 const brand=tab===3?await api("/brand-kit"):null;
 const cards=node("div","");cards.style.cssText="display:block!important;visibility:visible!important;width:100%;min-width:0";
 let visibleTasks=tasks;
 async function publishedStorytellingView(day,host){
   const key=p+"/published-storytelling?"+new URLSearchParams({day});
   const heading=node("h3","Опублікований сторітейл · "+studioDateLabel(day));
   const progress=node("p",""), list=node("div","");
   list.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:12px 0";
   let cursor={after:"",offset:0};
   const controls=node("div","");controls.style.cssText="display:flex;flex-wrap:wrap;gap:8px";
   host.append(heading,controls,progress,list);
   const labels={WAITING_FOR_REQUEST:"У воронці · очікує заявки",REQUEST_READY:"Кандидат на погодження",NOT_ENROLLED:"Ще не зараховано",IDENTITY_REVIEW_REQUIRED:"Потрібне зіставлення CRM"};
   function media(frame,item){
     frame.replaceChildren();
     const missing=()=>frame.replaceChildren(node("p","Оригінальне медіа недоступне. Можна перевірити через Render."));
     const url=item.thumbnail_url||item.media_url;
     if(!url){missing();return;}
     const video=()=>{const v=node("video","");v.controls=true;v.playsInline=true;v.preload="metadata";v.referrerPolicy="no-referrer";v.style.cssText="max-width:100%;max-height:300px";v.onerror=missing;frame.replaceChildren(v);v.src=item.media_url||url;};
     if(item.media_type==="VIDEO"&&!item.thumbnail_url){video();return;}
     const img=node("img","");img.alt="Опублікована Stories";img.loading="lazy";img.referrerPolicy="no-referrer";img.style.cssText="width:100%;max-height:300px;object-fit:contain;display:block";img.onerror=()=>{if(item.media_type==="IMAGE"||item.thumbnail_url)missing();else video();};frame.append(img);img.src=url;
     if(item.media_type==="VIDEO"&&item.media_url){const play=node("button","Відтворити відео");play.type="button";play.onclick=video;frame.append(play);}
   }
   function renderLink(host,item){
     host.replaceChildren();
     if(!item.permalink){host.append(node("small","Meta не надала точного посилання"));return;}
     const a=node("a","Відкрити оригінал в Instagram");a.href=item.permalink;a.target="_blank";a.rel="noopener noreferrer";host.append(a);
   }
   async function load(){
     const data=await api(key);
     list.replaceChildren();
     heading.textContent="Опублікований сторітейл · "+studioDateLabel(day)+" · "+data.items.length+" кадрів";
     if(data.warning)list.append(node("p",data.warning));
     if(!data.items.length){list.append(node("p","На цю дату немає прив’язаних Stories."));return;}
     for(const item of data.items){
       const card=node("div","");card.style.cssText="border:1px solid #cbd5e1;border-radius:10px;padding:10px;min-width:0;overflow-wrap:anywhere";
       const frame=node("div",""), link=node("div",""), message=node("p","");
       card.append(node("strong","Кадр "+item.index+" із "+data.items.length),node("p",new Date(item.published_at).toLocaleString("uk-UA",{timeZone:current.draft.timezone})),frame,link);
       media(frame,item);renderLink(link,item);
       card.append(btn("Перевірити оригінал через Render",async()=>{const result=await api(p+"/existing-stories/"+encodeURIComponent(item.media_id)+"/resolve");if(!result.ok){message.textContent="Оригінал: "+result.reason;return;}for(const field of ["media_url","thumbnail_url","media_type","permalink"])if(result[field])item[field]=result[field];media(frame,item);renderLink(link,item);message.textContent="";}),message,node("p","🔥 "+item.fire_count+" людей · "+item.total_replies+" відповідей"));
       if(lecture&&[1,2,3].includes(item.campaign_day)){
         const settings=node("details","");settings.append(node("summary","➕ Тригер реферального посилання"));
         const code=node("input","");code.type="text";code.placeholder="Код ref";code.value=item.referral?.ref||"";
         const expires=node("input","");expires.type="date";if(item.referral?.expires_utc){const d=new Date(item.referral.expires_utc);d.setMilliseconds(d.getMilliseconds()-1);const parts=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:current.draft.timezone,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(d).map(x=>[x.type,x.value]));expires.value=parts.year+"-"+parts.month+"-"+parts.day;}
         code.readOnly=!!item.referral;
         const msg=node("p",item.referral?"Прив’язано: "+item.referral.ref:"Вкажіть ref з посилання ig.me, яке використовується в стікері «Посилання».");
         settings.append(node("p","Код реферальної заявки"),code,node("p","Офер діє до (включно)"),expires,btn("Зберегти тригер ➕",async()=>{if(!/^[A-Za-z0-9_-]{1,100}$/.test(code.value)||!expires.value){msg.textContent="Вкажіть коректний код і дату завершення.";return;}const result=await api(p+"/existing-stories/"+encodeURIComponent(item.media_id)+"/referral","PUT",{ref:code.value,expires_on:expires.value});msg.textContent="Прив’язано: "+result.ref+" · синхронізуйте реакції.";await load();}),msg);
         card.append(settings);
       }
       if(lecture&&[1,2,3].includes(item.campaign_day)){
         const manual=node("details","");manual.append(node("summary","➕ Реакції на наліпку · "+(item.manual_stickers||[]).length));
         const input=node("textarea","");input.rows=4;input.style.width="100%";input.placeholder="@username — кожен з нового рядка";
         const confirm=node("input","");confirm.type="checkbox";
         const label=node("label"," Це саме люди з розділу «Реакції на наліпку ➕» в Instagram.");label.prepend(confirm);
         const info=node("p","Вручну внесені заявки не є повідомленнями Direct. Для початку діалогу використовуйте Instagram; бот продовжить після підтвердженої відповіді та чинних дозволів.");
         manual.append(input,label,btn("Зарахувати у воронку",async()=>{if(!confirm.checked){info.textContent="Підтвердьте джерело заявок.";return;}const usernames=input.value.split(/[\s,;]+/).filter(Boolean);if(!usernames.length){info.textContent="Вкажіть usernames.";return;}const result=await api(p+"/existing-stories/"+encodeURIComponent(item.media_id)+"/manual-stickers","POST",{usernames,confirm:true});progress.textContent="Наліпка ➕: нових записів "+result.added+" · усього "+result.items.length+" · повідомлення не надсилалися.";await load();}),info);
         for(const lead of item.manual_stickers||[]){
           const row=node("div","");row.style.cssText="border-top:1px solid #ddd;padding:8px 0";
           const a=node("a","@"+lead.username);a.href="https://www.instagram.com/"+encodeURIComponent(lead.username)+"/";a.target="_blank";a.rel="noopener noreferrer";
           row.append(a,node("p",lead.stage==="REQUEST_READY"?"Є підтверджена заявка Direct · кандидат на погодження":lead.contact_id?"Можливий збіг CRM · почати діалог вручну":"Потрібне зіставлення CRM · почати діалог вручну"));
           manual.append(row);
         }
         if((item.manual_stickers||[]).length)manual.open=true;
         card.append(manual);
       }
       const people=node("details","");people.append(node("summary","Реакції та статуси контактів ("+item.people_count+")"));
       if(!item.responders.length)people.append(node("p","Підтверджених реакцій ще немає."));
       for(const person of item.responders){
         const row=node("div","");row.style.cssText="padding:6px 0;border-top:1px solid #ddd";
         row.append(node("strong",person.display_name||"Instagram ID "+person.actor_id),node("p",labels[person.funnel_stage]||person.funnel_stage),node("small",person.contact_id?"CRM: "+person.contact_id:"CRM не зіставлено"));
         for(const reaction of person.replies)row.append(node("div",(reaction.text||"Без тексту")+(reaction.received_at?" · "+new Date(reaction.received_at).toLocaleString("uk-UA",{timeZone:current.draft.timezone}):"")));
         if(lecture&&[1,2,3].includes(item.campaign_day)&&person.replies.some(r=>["+","➕"].includes(String(r.text||"").trim()))){
           row.append(btn("Тест AI-воронки · тільки цей контакт",async()=>{
             if(!window.confirm("Створити погодження тестового діалогу тільки для "+(person.display_name||person.actor_id)+"? Інші клієнти та розклад не запускаються."))return;
             const candidate=await api(p+"/funnel-test-recipient","POST",{actor_id:String(person.actor_id),media_id:String(item.media_id),confirm:true});
             await crmStageCandidate(candidate);
             progress.textContent="Запит на запуск одного тестового контакту передано на погодження в Telegram. Кампанію публікацій не активовано.";
           }));
         }
         people.append(row);
       }
       if(item.truncated)people.append(node("p","Показано останні 200 відповідей; загальні лічильники враховують весь локальний архів."));
       card.append(people);list.append(card);
     }
   }
   controls.append(btn("Оновити прев’ю та реакції",load));
   if(lecture){
     controls.append(btn("Синхронізувати реакції з воронкою",async()=>{
       let last,added=0,reconciled=0;
       for(let i=0;i<10;i++){last=await api(p+"/funnel-interest/sync","POST");added+=last.enrolled||0;reconciled+=last.reconciled||0;if(!last.archive?.has_more)break;}
       progress.textContent="Уся кампанія: нових зараховано "+added+" · очікують заявки "+(last?.waiting??0)+" · без CRM "+(last?.unresolved??0)+" · зіставлено реакцій "+reconciled+(last?.archive?.has_more?" · повторіть для решти архіву":"")+" · повідомлення не надсилалися.";
       await load();
     }),btn("Відновити реакції з Direct",async()=>{
       let last,scanned=0,matched=0,added=0;
       for(let i=0;i<10;i++){last=await api(p+"/funnel-interest/direct?"+new URLSearchParams({after:cursor.after,offset:String(cursor.offset)}),"POST");scanned+=last.scanned||0;matched+=last.matched||0;added+=last.enrolled||0;cursor={after:last.next_after,offset:last.next_offset};progress.textContent="Direct: перевірено "+scanned+" · збігів "+matched;if(!last.has_more){cursor={after:"",offset:0};break;}}
       progress.textContent="Уся кампанія · Direct: перевірено "+scanned+" · збігів "+matched+" · нових зараховано "+added+" · очікують заявки "+(last?.waiting??0)+(last?.has_more?" · натисніть ще раз для продовження":"");
       await load();
     }));
     if(current.status!=="ACTIVE")host.append(node("p","Вогники зараховуються як інтерес. Підготовка заявок до погодження потребує активної кампанії. Автоматичної розсилки немає."));
   }
   try{await load();}catch(e){progress.textContent="Не вдалося завантажити сторітейл: "+e.message;}
 }
 async function openStoryImport(t,batchMode=false){
   let data=await api(p+"/existing-stories");const dlg=node("dialog","");dlg.style.cssText="width:min(92vw,850px);max-height:88vh;overflow:auto;padding:20px;box-sizing:border-box";
   const zone=current.draft.timezone, dayOf=stamp=>{if(!stamp||!Number.isFinite(Date.parse(stamp)))return "";const parts=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(stamp)).map(p=>[p.type,p.value]));return parts.year+"-"+parts.month+"-"+parts.day;};
   const nextDay=day=>{const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+1);return d.toISOString().slice(0,10)};
   const fmt=stamp=>stamp?new Date(stamp).toLocaleString("uk-UA",{timeZone:zone}):"невідомо";
   const dateFilter=node("input","");dateFilter.type="date";dateFilter.value=t.brief.date;dateFilter.disabled=batchMode;
   const all=node("input","");all.type="checkbox";const allLabel=node("label"," Показати всі дати");allLabel.prepend(all);
   const fire=node("input","");fire.type="checkbox";const fireLabel=node("label"," Тільки з 🔥");fireLabel.prepend(fire);
   const filters=node("div","");filters.style.cssText="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:10px 0";filters.append(node("span","Дата публікації / можливий день"),dateFilter,allLabel,fireLabel);
   const summary=node("p",""), items=node("select","");items.hidden=true;items.style.display="none";const blank=node("option","Оберіть фактичну Stories");blank.value="";
   const gallery=node("div","");gallery.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:12px 0";
   const cardButtons=new Map(), resolvedStories=new Map(), batchControls=new Map();
   let galleryVersion=0;
   function storyLink(url,label){const a=node("a",label);a.href=url;a.target="_blank";a.rel="noopener noreferrer";a.style.cssText="display:block;margin-top:8px;color:#1d4ed8;text-decoration:underline";return a;}
   function exactLink(value){try{const u=new URL(value);const parts=u.pathname.split("/").filter(Boolean);return u.protocol==="https:"&&["instagram.com","www.instagram.com"].includes(u.hostname)&&!u.username&&!u.password&&parts.length===3&&parts[0]==="stories"&&/^[A-Za-z0-9._]+$/.test(parts[1])&&/^[0-9]+$/.test(parts[2])?u.href:null;}catch{return null;}}
   const preview=node("div",""), replies=node("div",""), info=node("p","");preview.style.cssText="margin:10px 0";replies.style.cssText="max-height:260px;overflow:auto";
   const local=node("input","");local.type="datetime-local";local.value="";const actual=node("textarea","");actual.placeholder="Фактичний текст опублікованої Stories (не вигадувати)";actual.style.cssText="width:100%;min-height:75px";
   const verified=node("input","");verified.type="checkbox";const verifiedLabel=node("label"," Я перевірив(ла), що це саме потрібна Stories.");verifiedLabel.prepend(verified);
   const err=node("p",""), warning=node("p",data.warning||"");
   const picked=new Map();
   const pickedSummary=node("p","Обрано: 0");pickedSummary.style.cssText="font-weight:700;margin:4px 0";
   const batchHelp=node("p","⌘ Command + клік (або Ctrl + клік) по кадрах: додати / зняти вибір. Звичайний клік також перемикає вибір. Послідовність визначається фактичним часом публікації, а не порядком кліків. Призначення планових карток можна змінити. Посилання Instagram відкриває оригінал окремо.");
   const planTargets=allTasks.filter(q=>q.brief.date===t.brief.date&&q.brief.platform==="instagram"&&["story","stories","сторіс"].includes(String(q.brief.format||"").trim().toLowerCase())&&!q.existing_story&&!q.publication_locked&&!q.brief.actual_only).sort((a,b)=>a.brief.story_index-b.brief.story_index);
   function localOrder(stamp){if(!stamp||!Number.isFinite(Date.parse(stamp)))return "";const p=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).formatToParts(new Date(stamp)).map(x=>[x.type,x.value]));return p.year+"-"+p.month+"-"+p.day+"T"+p.hour+":"+p.minute+":"+p.second;}
   const timeKey=q=>q.timestamp?localOrder(q.timestamp):(q.local_time||"");
   const chronological=(a,b)=>(timeKey(a)||"9999").localeCompare(timeKey(b)||"9999")||String(a.media_id).localeCompare(String(b.media_id));
   function orderPicked(){const rows=[...picked.values()].sort(chronological);const used=new Set(rows.filter(q=>q.manual_target&&q.content_id).map(q=>q.content_id));for(const q of rows){if(q.manual_target)continue;const free=planTargets.find(z=>!used.has(z.id));q.content_id=free?.id||null;q.revision=free?.revision??null;if(free)used.add(free.id);}return rows;}
   const batchConfirm=node("input","");batchConfirm.type="checkbox";
   const batchLabel=node("label"," Підтверджую всі обрані кадри та їхню дату.");batchLabel.prepend(batchConfirm);
   let request=0, syncing=false, selectedMedia="";
   const submit=node("button",batchMode?"Імпортувати вибраний сторітейл":"Підтвердити прив’язку");submit.type="button";submit.disabled=true;
   const updateSubmit=()=>{
     if(batchMode){
       const rows=orderPicked();
       const sequence=new Map(rows.map((q,i)=>[q.media_id,i+1]));
       const targets=rows.filter(q=>q.content_id).map(q=>q.content_id);
       const valid=rows.every(q=>q.timestamp?dayOf(q.timestamp)===t.brief.date:q.local_time&&q.local_time.slice(0,10)===t.brief.date);
       for(const [id,card] of cardButtons){const active=picked.has(id);card.style.border=active?"2px solid #2563eb":"1px solid #d1d5db";card.style.background=active?"#eff6ff":"#fff";card.dataset.selected=String(active);const controls=batchControls.get(id);if(controls){controls.choose.textContent=active?"✓ Обрано №"+sequence.get(id)+" — зняти":"Обрати Stories";controls.choose.setAttribute("aria-pressed",String(active));if(active)controls.target.value=picked.get(id).content_id||"";}}
       pickedSummary.textContent="Обрано: "+rows.length+" · планових карток: "+targets.length+" · додаткових фактичних кадрів: "+(rows.length-targets.length)+(targets.length!==new Set(targets).size?" · одна планова картка обрана двічі":"");
       submit.disabled=syncing||!rows.length||!batchConfirm.checked||!valid||targets.length!==new Set(targets).size;
     }else submit.disabled=syncing||!items.value||!verified.checked;
   };
   batchConfirm.onchange=updateSubmit;
   function batchFields(x){
     const wrap=node("div","");
     wrap.style.cssText="border-top:1px solid #ddd;margin-top:8px;padding-top:8px";
     const toggle=node("input","");toggle.type="checkbox";toggle.checked=picked.has(x.media_id);
     const label=node("label"," Включити до сторітейлу");label.prepend(toggle);
     const fields=node("div","");fields.hidden=!toggle.checked;
     const target=node("select","");target.style.width="100%";
     const extra=node("option","Додатковий опублікований кадр");extra.value="";target.append(extra);
     for(const q of planTargets){const o=node("option","Планова Stories "+q.brief.story_index+" · "+q.brief.topic);o.value=q.id;target.append(o);}
     const dt=node("input","");dt.type="datetime-local";dt.min=t.brief.date+"T00:00";dt.max=t.brief.date+"T23:59";dt.disabled=!!x.timestamp;dt.style.width="100%";
     const copy=node("textarea","");copy.placeholder="Фактичний текст (необов’язково)";copy.style.width="100%";
     const saved=picked.get(x.media_id);
     target.value=saved?.content_id||"";dt.value=saved?.local_time||"";copy.value=saved?.actual_text??x.original_text??"";
     function save(manual=false){
       if(toggle.checked){
         const q=planTargets.find(z=>z.id===target.value);
         picked.set(x.media_id,{media_id:x.media_id,content_id:q?.id||null,revision:q?.revision??null,
             local_time:x.timestamp?null:(dt.value||null),actual_text:copy.value,timestamp:x.timestamp||null,manual_target:manual||!!picked.get(x.media_id)?.manual_target});
       }else picked.delete(x.media_id);
       fields.hidden=!toggle.checked;batchConfirm.checked=false;updateSubmit();
     }
     target.onchange=()=>save(true);dt.onchange=copy.oninput=()=>save();
     function flip(){if(syncing)return;toggle.checked=!picked.has(x.media_id);save();}
     toggle.onchange=()=>{if(syncing){toggle.checked=picked.has(x.media_id);return;}save();};
     fields.append(node("label","Призначення"),target,node("label",x.timestamp?"Час підтверджено Meta":"Фактичний час публікації"),dt,copy);
     wrap.append(label,fields);return {wrap,flip,target};
   }
   function loadItems(){
     const selected=items.value, d=dateFilter.value;
     items.replaceChildren(blank);
     const filtered=data.items.filter(x=>!x.already_linked&&(!fire.checked||x.fire_count>0)&&(all.checked||!d||(x.timestamp?dayOf(x.timestamp)===d:!x.first_reply_at||[d,nextDay(d)].includes(dayOf(x.first_reply_at))))).sort((a,b)=>chronological(a,b)||String(a.first_reply_at||"9999").localeCompare(String(b.first_reply_at||"9999")));
     const generation=++galleryVersion;
     gallery.replaceChildren();cardButtons.clear();batchControls.clear();
     const jobs=[];
     for(const x of filtered){
       const when=x.timestamp?"Опубліковано "+fmt(x.timestamp):"Перша реакція "+fmt(x.first_reply_at);
       const o=node("option",when);o.value=x.media_id;items.append(o);
       const card=node("div","");card.style.cssText="display:block;text-align:left;background:#fff;color:#111827;border:1px solid #d1d5db;border-radius:12px;padding:10px;overflow:hidden";
       const frame=node("div","");frame.style.cssText="height:180px;background:#f3f4f6;display:flex;align-items:center;justify-content:center;overflow:hidden;border-radius:8px;margin-bottom:8px;cursor:pointer";
       const links=node("div","");const choose=node("button","Обрати Stories");choose.type="button";choose.style.cssText="margin-top:8px;width:100%";
       const select=()=>{items.value=x.media_id;void showSelected();};choose.onclick=select;
       const batch=batchMode?batchFields(x):null;
       if(batch){choose.onclick=batch.flip;card.style.userSelect="none";card.style.cursor="pointer";card.onclick=e=>{if(e.target.closest("a,button,input,textarea,select,label"))return;batch.flip();};}
       const hint=node("p","");
       function draw(){
         const original=exactLink(x.permalink);
         links.replaceChildren();
         if(original)links.append(storyLink(original,"↗ Відкрити саме цю Stories в Instagram"));
         else links.append(node("small","Meta не надала точного посилання."),storyLink("https://www.instagram.com/direct/inbox/","↗ Instagram Direct (звірити вручну)"));
         frame.onclick=e=>{if(batchMode){e.preventDefault();e.stopPropagation();batch.flip();}else if(original)window.open(original,"_blank","noopener,noreferrer");else select();};
         frame.title=batchMode?"Клік / ⌘ + клік — додати або зняти вибір":original?"Відкрити оригінал в Instagram":"Обрати Stories";
         frame.replaceChildren();
         const unavailable=()=>frame.replaceChildren(node("span","Оригінальне прев’ю недоступне"));
         const url=x.thumbnail_url||x.media_url||x.archive_preview_url;
         if(!url){unavailable();return;}
         const video=()=>{const v=node("video","");v.muted=true;v.playsInline=true;v.preload="metadata";v.referrerPolicy="no-referrer";v.style.cssText="width:100%;height:100%;object-fit:contain;pointer-events:none";v.onerror=unavailable;frame.replaceChildren(v);v.src=url+"#t=0.1";};
         if(x.media_type==="VIDEO"&&!x.thumbnail_url)video();else{const img=node("img","");img.alt="Оригінальна Stories";img.loading="lazy";img.referrerPolicy="no-referrer";img.style.cssText="width:100%;height:100%;object-fit:contain";img.onerror=()=>{if(x.media_type==="IMAGE"||x.thumbnail_url)unavailable();else video()};frame.append(img);img.src=url;}
       }
       async function resolve(force=false){
         if(!force&&resolvedStories.has(x.media_id)){Object.assign(x,resolvedStories.get(x.media_id));draw();return;}
         hint.textContent="Render: перевірка оригіналу…";
         try{
           const result=await api(p+"/existing-stories/"+encodeURIComponent(x.media_id)+"/resolve");
           if(result.ok){const changes=Object.fromEntries(Object.entries(result).filter(([k,v])=>v!==null&&v!==undefined&&!["ok","timestamp"].includes(k)));Object.assign(x,changes);resolvedStories.set(x.media_id,changes);hint.textContent="";}
           else hint.textContent="Оригінал: "+(result.reason||"недоступний");
         }catch(e){hint.textContent="Render: "+e.message;}
         if(generation===galleryVersion){draw();if(items.value===x.media_id&&(x.media_url||x.thumbnail_url))renderPreview(x.media_url||x.thumbnail_url,x.media_url?x.media_type:"IMAGE");}
       }
       const refresh=node("button","Перевірити оригінал через Render");refresh.type="button";refresh.onclick=()=>void resolve(true);
       card.append(frame,node("strong","🔥 "+(x.fire_count??0)+" людей · "+(x.event_count??0)+" відповідей"),node("p",when));
       const id=node("small","ID "+x.media_id);id.style.cssText="color:#64748b;font-size:11px;overflow-wrap:anywhere";card.append(id,links,hint,choose,refresh);if(batch){const inspect=node("button","Переглянути реакції");inspect.type="button";inspect.onclick=select;card.append(inspect,batch.wrap);batchControls.set(x.media_id,{choose,target:batch.target});}
       cardButtons.set(x.media_id,card);gallery.append(card);draw();
       if((!x.media_url&&!x.thumbnail_url)||!x.permalink)jobs.push(resolve);
     }
     if(!filtered.length)gallery.append(node("p","Немає Stories за цим фільтром."));
     void (async()=>{for(const job of jobs.slice(0,12)){if(generation!==galleryVersion||!dlg.isConnected)break;await job();}})();
     if(filtered.some(x=>x.media_id===selected))items.value=selected;
     summary.textContent="Знайдено "+filtered.length+" Stories. Архів: дата реакції не дорівнює даті публікації; також враховано наступний день.";
     void showSelected();updateSubmit();
   }
   function renderPreview(url,type){
     preview.replaceChildren();
     const unavailable=()=>preview.replaceChildren(node("p","Оригінальне фото/відео недоступне або посилання Meta прострочене. Звірте Stories за архівом Instagram та відповідями нижче."));
     if(!url){unavailable();return;}
     const style="max-height:320px;max-width:100%;display:block";
     const video=()=>{const v=node("video","");v.controls=true;v.preload="metadata";v.referrerPolicy="no-referrer";v.style.cssText=style;v.onerror=()=>{if(v.isConnected)unavailable()};preview.replaceChildren(v);v.src=url;};
     if(type==="VIDEO"){video();return;}
     const img=node("img","");img.alt="Оригінальна Stories";img.referrerPolicy="no-referrer";img.style.cssText=style;img.onerror=()=>{if(img.isConnected){if(type==="IMAGE")unavailable();else video();}};preview.append(img);img.src=url;
   }
   async function showSelected(){
     const seq=++request,x=data.items.find(y=>y.media_id===items.value);
     if(!batchMode)for(const [id,card] of cardButtons){card.style.border=id===items.value?"2px solid #2563eb":"1px solid #d1d5db";card.setAttribute("aria-pressed",String(id===items.value));}
     if(selectedMedia!==(x?.media_id||"")){selectedMedia=x?.media_id||"";actual.value="";local.value="";}
     verified.checked=false;updateSubmit();local.disabled=!!x?.timestamp;
     preview.replaceChildren();replies.replaceChildren();info.textContent="";
     if(!x)return;
     info.textContent="Media ID: "+x.media_id+" · публікація: "+fmt(x.timestamp)+" · перша реакція: "+fmt(x.first_reply_at)+" · остання: "+fmt(x.last_reply_at);
     if(x.media_url||x.thumbnail_url||x.archive_preview_url)renderPreview(x.media_url||x.thumbnail_url||x.archive_preview_url,x.media_url?x.media_type:"IMAGE");
     else preview.append(node("p","Шукаю оригінал у підтвердженому архіві…"));
     replies.append(node("p","Завантажую реакції…"));
     try{
       const detail=await api(p+"/existing-stories/"+encodeURIComponent(x.media_id)+"/details");
       if(seq!==request)return;
       if(!x.media_url&&!x.thumbnail_url&&!x.archive_preview_url)renderPreview(detail.preview_url,null);
       replies.replaceChildren(node("h4","Фактичні відповіді: "+detail.total_replies));
       if(x.original_text||detail.original_text)replies.append(node("p","Оригінальний текст: "+(x.original_text||detail.original_text)));
       else replies.append(node("p","Оригінальний текст Meta не надала. Повідомлення нижче — відповіді клієнтів, а не текст Stories."));
       if(!detail.replies.length)replies.append(node("p","Підтверджених відповідей немає."));
       const people=detail.responders||[];
       const firePeople=people.filter(person=>person.fire_count>0);
       replies.append(node("h4","🔥 Зацікавлені: "+firePeople.length+" унікальних людей серед показаних відповідей"));
       function personRow(person){
         const row=node("div","");row.style.cssText="border-top:1px solid #ddd;padding:7px 0;overflow-wrap:anywhere";
         row.append(node("strong",(person.display_name||("Instagram ID "+person.actor_id))+(person.fire_count?" · 🔥 "+person.fire_count:"")));
         for(const reaction of person.replies)row.append(node("div",fmt(reaction.received_at)+" · "+(reaction.text||"Без тексту")));
         replies.append(row);
       }
       for(const person of firePeople)personRow(person);
       replies.append(node("h4","Інші відповіді"));
       for(const person of people.filter(person=>!person.fire_count))personRow(person);
       if(detail.truncated)replies.append(node("p","Показано останні "+detail.replies.length+" відповідей."));
     }catch(e){if(seq===request){if(!x.media_url&&!x.thumbnail_url&&!x.archive_preview_url)renderPreview(null);replies.replaceChildren(node("p","Не вдалося завантажити відповіді: "+e.message));}}
   }
   items.onchange=showSelected;dateFilter.onchange=loadItems;all.onchange=loadItems;fire.onchange=loadItems;verified.onchange=updateSubmit;
   submit.onclick=async()=>{if(batchMode){if(submit.disabled)return;syncing=true;updateSubmit();try{const rows=orderPicked().map(({timestamp,manual_target,...row})=>row);const result=await api(p+"/existing-stories/attach-day","POST",{date:t.brief.date,items:rows,confirm:true});dlg.close();await refreshCurrent();await renderTab();status("Сторітейл: імпортовано "+result.imported+" · вже прив’язано "+result.already_linked+" · нових реакцій "+result.reconciled_events+" · очікують заявки "+(result.interest?.waiting??0));}catch(e){err.textContent=e.message;}finally{syncing=false;updateSubmit();}return;}if(!items.value||!verified.checked)return;if(!local.disabled&&!local.value){err.textContent="Вкажіть фактичний час архівної Stories.";return;}submit.disabled=true;try{const result=await api(p+"/content/"+t.id+"/attach-existing-story","POST",{media_id:items.value,revision:t.revision,local_time:local.disabled?null:local.value,actual_text:actual.value,confirm:true});dlg.close();await refreshCurrent();await renderTab();status("Прив’язано. Нових реакцій зіставлено: "+result.reconciled_events+" · очікують заявки: "+(result.interest?.waiting??0)+" · потребують CRM: "+(result.interest?.unresolved??0));}catch(e){err.textContent=e.message;}finally{updateSubmit();}};
   const sync=node("button","Синхронізувати архів Render");sync.type="button";sync.onclick=async()=>{sync.disabled=true;syncing=true;updateSubmit();try{let scanned=0,reactions=0,result;for(let i=0;i<10;i++){result=await api(p+"/existing-stories/sync","POST");scanned+=result.scanned||0;reactions+=result.story_replies||0;err.textContent="Render: переглянуто "+scanned+" · відповідей на Stories "+reactions;if(!result.has_more)break;}data=await api(p+"/existing-stories");warning.textContent=data.warning||"";loadItems();err.textContent+=" · доступно Stories: "+data.items.filter(x=>!x.already_linked).length+(result?.has_more?" · залишилися сторінки, повторіть синхронізацію":"");}catch(e){err.textContent=e.message;}finally{sync.disabled=false;syncing=false;updateSubmit();}};
   const close=node("button","Закрити");close.type="button";close.onclick=()=>dlg.close();dlg.addEventListener("close",()=>{request++;dlg.remove()});
   dlg.append(node("h3",batchMode?"Синхронізація сторітейлу за дату":"Імпорт Stories — без повторної публікації"),node("p",batchMode?"Дата кампанії: "+t.brief.date+" · оберіть тільки кадри цього сторітейлу. Додаткові кадри не змінюють план і не публікуються повторно.":"Картка кампанії: "+t.brief.date+" · "+t.brief.topic),warning,sync,filters,summary,items,gallery,info,preview,replies);if(batchMode){dlg.insertBefore(batchHelp,filters);const footer=node("div","");footer.style.cssText="position:sticky;bottom:0;background:#fff;border-top:1px solid #cbd5e1;padding:10px 0;z-index:5;box-shadow:0 -4px 12px #0001";footer.append(pickedSummary,batchLabel,err,submit,close);dlg.append(footer);}else{dlg.append(node("p","Фактичний час для архівної Stories"),local,actual,verifiedLabel,err,submit,close);}document.body.append(dlg);dlg.showModal();loadItems();
 }
 if(tab===3){
   const cid=current.id,filter=studioFilters.get(cid)||{date:"",kind:"",search:""};
   const css=node("style","");
   css.textContent=".mp-studio-workspace{display:grid;grid-template-columns:minmax(230px,300px) minmax(0,1fr);gap:14px;align-items:start}.mp-studio-nav{border:1px solid #cbd5e1;border-radius:10px;padding:12px;min-width:0}.mp-studio-nav button.mp-studio-item{width:100%;text-align:left;white-space:normal;display:block;padding:9px;margin:5px 0;border:1px solid #cbd5e1;border-radius:7px;background:#fff;color:#172033}.mp-studio-nav button.mp-studio-item[aria-pressed=true]{border:2px solid #315d91;background:#edf4ff}.mp-studio-nav label{display:block;font-size:12px;font-weight:600;margin:8px 0 3px}.mp-studio-nav input,.mp-studio-nav select{width:100%!important;max-width:100%;box-sizing:border-box}.mp-studio-date{font-size:13px;font-weight:700;margin:14px 0 5px;color:#334155}.mp-studio-item small{display:block;font-size:12px;margin:4px 0;color:#475569}.mp-studio-item strong{display:block;overflow-wrap:anywhere}.mp-studio-task-card{box-sizing:border-box}.mp-studio-workspace .mp-studio-task-card{margin-top:0!important}.mp-studio-copy>summary{cursor:pointer;font-weight:700;padding:8px 0}.mp-studio-nav-list{max-height:68vh;overflow:auto;overscroll-behavior:contain}.mp-studio-nav-list:focus-within{scrollbar-color:#94a3b8 transparent}@media(max-width:1050px){.mp-studio-workspace{grid-template-columns:minmax(0,1fr)}.mp-studio-nav-list{max-height:280px}}";
   // Build only one editor; the other dates are lightweight navigation.
   const nav=node(editorOnly?"details":"aside","");nav.className="mp-studio-nav";
   if(editorOnly){nav.append(node("summary","Вибрати відеопроєкт"));nav.open=!studioSelections.has(current.id);}
   const workspace=node("div","");workspace.className="mp-studio-workspace";
   const groups=studioGroups(tasks,filter),matched=groups.flatMap(([,items])=>items);
   let selected=studioSelections.get(cid);
   if(!selected){try{selected=sessionStorage.getItem("mp-studio-selected:"+cid);}catch{}}
   let chosen=matched.find(t=>t.id===selected)||matched[0];
   if(chosen){studioSelections.set(cid,chosen.id);try{sessionStorage.setItem("mp-studio-selected:"+cid,chosen.id);}catch{}}
   visibleTasks=chosen?[chosen]:[];
   const dateSelect=node("select",""),kindSelect=node("select",""),search=node("input","");
   function option(select,value,label){const o=node("option",label);o.value=value;select.append(o);}
   option(dateSelect,"","Усі дати");for(const [date,items] of studioGroups(tasks))option(dateSelect,date,(lecture?"День "+items[0].brief.campaign_day+" · ":"")+studioDateLabel(date)+" · "+items.length);
   for(const [key,label] of [["",editorOnly?"Усі відео":"Усі формати"],["video","Reels · відео"],["story","Stories"],...(editorOnly?[]:[["image","Зображення / пост"],["text","Інші / текст"]])])option(kindSelect,key,label);
   dateSelect.value=filter.date;kindSelect.value=filter.kind;search.type="search";search.placeholder="Знайти матеріал…";search.value=filter.search;search.setAttribute("aria-label","Пошук матеріалу");
   dateSelect.setAttribute("aria-label","Дата матеріалу");kindSelect.setAttribute("aria-label","Формат матеріалу");
   const applyFilter=async()=>{if(busy||navigationPending){dateSelect.value=filter.date;kindSelect.value=filter.kind;search.value=filter.search;status("Дочекайтеся завершення операції.");return;}studioFilters.set(cid,{date:dateSelect.value,kind:kindSelect.value,search:search.value});await action(renderTab);};
   dateSelect.onchange=kindSelect.onchange=()=>void applyFilter();
   search.onchange=()=>void applyFilter();search.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();search.blur();}};
   const navList=node("div","");navList.className="mp-studio-nav-list";
   nav.append(node("strong",editorOnly?"Відео за датами":"Матеріали за датами"),node("p",matched.length+" із "+tasks.length+" матеріалів"),node("label","Дата"),dateSelect,node("label","Формат"),kindSelect,node("label","Пошук"),search,navList);
   for(const [date,items] of groups){
     const day=node("div",studioDateLabel(date)+" · "+items.length);day.className="mp-studio-date";navList.append(day);
     if(lecture&&!editorOnly&&["PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"].includes(current.status))navList.append(btn("Синхронізувати сторітейл за дату",()=>openStoryImport(items[0],true)));
     for(const t of items){
       const f=studioFormat(t),access=studioMediaAccess(current,t),b=node("button","");
       b.type="button";b.className="mp-studio-item";b.setAttribute("aria-pressed",String(t.id===chosen?.id));
       b.append(node("small",(t.existing_story?.storytelling_index?"Кадр "+t.existing_story.storytelling_index+"/"+t.existing_story.storytelling_count+" · ":"")+f.label+" · "+t.brief.platform),node("strong",t.brief.topic||"Без назви"),node("small",studioStatus(t.status)+" · "+((f.video||f.image)?access.ok?(access.localOnly?"Локальний монтаж · без тексту":"Монтаж доступний"):"Монтаж заблоковано":"Текстовий матеріал")));
       b.onclick=()=>{if(busy||navigationPending)return;if(t.id===chosen?.id)return;studioSelections.set(cid,t.id);void action(renderTab);};
       navList.append(b);
     }
   }
   if(!matched.length)navList.append(node("p",tasks.length?"За фільтрами нічого не знайдено.":editorOnly?"У цьому проєкті немає відеоматеріалів. Оберіть інший проєкт.":"Створіть завдання з контент-плану."));
   if(editorOnly)panel.append(css,workspace);else panel.append(css,node("p","Кампанія: "+current.draft.title+" · "+studioStatus(current.status)),workspace);
   workspace.append(nav,cards);
   if(!chosen)cards.append(node("p","Оберіть матеріал для роботи."));
 }else panel.append(cards);
 for(const t of visibleTasks){
 const box=node("div","");box.className="mp-studio-task-card";box.style.cssText="display:block!important;visibility:visible!important;opacity:1!important;padding:16px;margin:12px 0;border:1px solid #b3b7c7;border-radius:8px;min-width:0";
 const f=studioFormat(t),access=studioMediaAccess(current,t);
 box.append(node("h4",tab===3?studioDateLabel(t.brief.date)+" · "+t.brief.topic:t.brief.date+" · "+t.brief.topic),node("p",tab===3?f.label+" · "+t.brief.platform+" · "+studioStatus(t.status)+" · версія "+t.revision:t.status+" · "+t.brief.platform+" · "+t.brief.format+" · версія "+t.revision));
 if(lecture)box.prepend(node("p","День "+t.brief.campaign_day+" · "+(t.existing_story?.storytelling_index?"Кадр "+t.existing_story.storytelling_index+" із "+t.existing_story.storytelling_count:"Планова Stories "+t.brief.story_index)));
 if(t.existing_story){box.append(node("p","✓ Вже опубліковано · Instagram media ID "+t.existing_story.media_id),node("p",(t.brief.actual_only?"Додатковий фактичний кадр (поза затвердженим планом)":"Планова картка")+" · "+({VIDEO:"Відео",IMAGE:"Фото"}[t.brief.imported_media_type]||"Тип медіа не підтверджено")+(t.existing_story.published_at?" · "+new Date(t.existing_story.published_at).toLocaleString("uk-UA",{timeZone:current.draft.timezone}):"")),node("p",t.text||""));cards.append(box);if(tab===3&&!editorOnly)await publishedStorytellingView(t.brief.date,box);continue;}
 if(t.brief.platform==="instagram"&&["story","stories","сторіс"].includes(String(t.brief.format||"").trim().toLowerCase())&&["PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"].includes(current.status)){
  box.append(btn(lecture?"Прив’язати Stories / сторітейл за дату":"Прив’язати вже опубліковану Stories",()=>openStoryImport(t,lecture)));
 }
 if(lecture&&t.publication_locked){box.append(node("p","Матеріал уже в розкладі або опублікований."),node("p",t.text||""));cards.append(box);continue;}
 const endpoint=p+"/content/"+t.id,draftKey=endpoint+":"+t.revision;
 if(tab===3&&t.revision===1){try{await carryDraftBrowserState(endpoint,t.revision);}catch(e){status("Не вдалося перенести локальний монтаж чернетки: "+e.message);box.append(node("p","Попередній монтаж збережено. Відкрийте матеріал повторно для відновлення."));cards.append(box);continue;}}
 const input=node("textarea","");input.rows=5;input.style.width="100%";input.value=tab===3?(studioTextDrafts.get(draftKey)??t.text??""):(t.text||"");
 const copy=tab===3?node("details",""):box;
 if(tab===3){
   copy.className="mp-studio-copy";if(editorOnly)copy.hidden=true;copy.open=!access.ok||input.value!==(t.text||"")||!(f.video||f.image);
   const summary=node("summary","Текст публікації · "+(input.value===(t.text||"")?"збережена версія":"є незбережені зміни"));
   copy.append(summary);box.append(copy);
   input.addEventListener("input",()=>{if(input.value===(t.text||""))studioTextDrafts.delete(draftKey);else studioTextDrafts.set(draftKey,input.value);summary.textContent="Текст публікації · "+(input.value===(t.text||"")?"збережена версія":"є незбережені зміни");});
   if((!access.ok||access.localOnly)&&(f.video||f.image)){const note=node("p",access.reason);note.style.cssText="padding:10px;background:#fff7e6;border:1px solid #e4ce9b;border-radius:8px";box.append(note);}
 }
 copy.append(input);
 copy.append(btn("AI-генерація тексту",async()=>{if(tab===3&&input.value!==(t.text||"")&&!window.confirm("Замінити незбережений текст?"))return;await api(endpoint+"/generate","POST",{revision:t.revision});studioTextDrafts.delete(draftKey);await refreshCurrent();await renderTab()}),btn("Зберегти версію",async()=>{if(input.value===(t.text||"")){status("Текст не змінено. Поточна версія та монтаж збережені.");return;}await api(endpoint,"PUT",{revision:t.revision+1,text:input.value});studioTextDrafts.delete(draftKey);await refreshCurrent();await renderTab()}),btn("Погодити",async()=>{if(input.value!==(t.text||""))throw Error("Спочатку збережіть зміни");await api(endpoint+"/approve","POST",{revision:t.revision});await refreshCurrent();await renderTab()}));
 if(tab===3){
   const studio=node("div","");let backgroundAsset=null,backgroundImage=null;
   let jpegCanvas=null,videoCanvas=null,showEditablePreview=()=>{},ensureVideoReady=async()=>{};
   function drawBackground(ctx,w,h,source=backgroundImage,zoom=1){
     const sw=source?.videoWidth||source?.naturalWidth,sh=source?.videoHeight||source?.naturalHeight;
     if(!sw||!sh||source.tagName==="VIDEO"&&source.readyState<2)return;
     const scale=Math.max(w/sw,h/sh)*zoom,dw=sw*scale,dh=sh*scale;
     ctx.drawImage(source,(w-dw)/2,(h-dh)/2,dw,dh);
   }studio.style.cssText="margin:12px 0;padding:12px;border:1px solid #b3b7c7;border-radius:8px";
   const fmt=String(t.brief.format||"").trim().toLowerCase();
   const reel=["reel","reels","рілс"].includes(fmt);
   const story=["story","stories","сторіс"].includes(fmt);
   const image=["image","image_post","photo","фото","зображення","фотопост","пост","post"].includes(fmt);
   const supported=t.brief.platform==="instagram"&&(reel||story||image);
   const supportsImage=supported&&(image||story),supportsVideo=supported&&(reel||story);
   const videoBackgroundKey="mp-studio-video-background:"+endpoint+":"+t.revision;
   let videoBackgroundChoice=null,videoBackgroundAsset=null,videoBackgroundSource=null,videoBackgroundReady=false,videoBackgroundCatalogReady=false,videoBackgroundError="",videoBackgroundEpoch=0,repaintVideoBackground=()=>{};
   let directorCuts=new Map(),paintDirectorClips=()=>{},restoreDirectorProject=async()=>{},updateDirectorStyleInfo=()=>{};
   let hasPendingDirectorEdit=()=>false,directorDraft=null,directorLiveDraft=null,applyDirectorTimeline=async()=>{throw Error("Монтажний редактор недоступний");};
   const directorEditKey=id=>"mp-director-timeline-v2:"+endpoint+":"+t.revision+":"+id;
   // DIRECTOR_EDIT_GEOMETRY_BEGIN
   function directorVideoFrames(video){return video.reduce((s,r)=>s+r.end_frame-r.start_frame,0);}
   function directorTimelineScale(draft,asset,fallback){
     return draft&&asset&&draft.asset_id===asset.asset_id&&Array.isArray(draft.video)&&draft.video.length?directorVideoFrames(draft.video)/30:Number(fallback);
   }
   function directorSourceAt(video,time){
     const count=directorVideoFrames(video),frame=Math.max(0,Math.min(count-1,Math.floor(time*30+1e-6)));
     let at=0;
     for(const r of video){const len=r.end_frame-r.start_frame;if(frame<at+len)return {time:(r.start_frame+Math.max(0,Math.min(len-1,time*30-at)))/30,index:at};at+=len;}
     return null;
   }
   function directorFadeEdit(d,i,edge,delta){
     const r=d.audio[i];if(!r||!Number.isFinite(delta))return d;
     const key=edge==="fade-in"?"fade_in_ms":"fade_out_ms";
     const value=Math.round(Math.max(0,Math.min(1000,(r.end_frame-r.start_frame)/60*1000,r[key]+delta*(edge==="fade-in"?1:-1)*1000/30)));
     return {...d,audio:d.audio.map((a,j)=>j===i?{...a,[key]:value}:a)};
   }
   function directorSplitEdit(d,track,i,frame,limit){
     const linked=d.linked&&directorLinked(d.video,d.audio),r=(track==="video"?d.video:d.audio)[i];
     if(!r||frame<=r.start_frame||frame>=r.end_frame)return d;
     const offset=frame-r.start_frame;
     const video=d.video.map(v=>({...v})),audio=d.audio.map(a=>({...a}));
     if(track==="video"||linked){const v=video[i],at=v.start_frame+offset;video.splice(i,1,{...v,end_frame:at},{...v,start_frame:at});}
     if(track==="audio"||linked){const a=audio[i],at=a.start_frame+offset;audio.splice(i,1,{...a,end_frame:at,fade_out_ms:12},{...a,start_frame:at,position_frame:a.position_frame+offset,fade_in_ms:12});}
     const next={...d,video,audio};return directorValidEdit(next,limit)?next:d;
   }
   function directorGlueEdit(d,track,i,limit){
     const linked=d.linked&&directorLinked(d.video,d.audio),video=d.video.map(v=>({...v})),audio=d.audio.map(a=>({...a}));
     if(track==="video"||linked){const a=video[i],b=video[i+1];if(!a||!b||a.end_frame!==b.start_frame)return d;video.splice(i,2,{...a,end_frame:b.end_frame});}
     if(track==="audio"||linked){const a=audio[i],b=audio[i+1];if(!a||!b||a.end_frame!==b.start_frame||a.position_frame+a.end_frame-a.start_frame!==b.position_frame||a.gain_db!==b.gain_db||!!a.muted!==!!b.muted)return d;audio.splice(i,2,{...a,end_frame:b.end_frame,fade_out_ms:b.fade_out_ms});}
     const next={...d,video,audio};return directorValidEdit(next,limit)?next:d;
   }
   function directorLinked(video,audio){
     let at=0;
     return video.length===audio.length&&video.every((v,i)=>{
       const a=audio[i],ok=a.start_frame===v.start_frame&&a.end_frame===v.end_frame&&a.position_frame===at;
       at+=v.end_frame-v.start_frame;return ok;
     });
   }
   function directorValidEdit(d,limit){
     if(!d||!Array.isArray(d.video)||!Array.isArray(d.audio)||!d.video.length||!d.audio.length||d.video.length>80||d.audio.length>80)return false;
     const frames=directorVideoFrames(d.video);
     const valid=r=>Number.isInteger(r.start_frame)&&Number.isInteger(r.end_frame)&&r.start_frame>=0&&r.end_frame>r.start_frame&&r.end_frame<=limit;
     if(!Number.isInteger(frames)||frames<90||frames>5400||!d.video.every(valid)||!d.audio.every(valid))return false;
     let audioFrames=0;
     for(const a of d.audio){
       if(!Number.isInteger(a.position_frame)||a.position_frame<0||a.position_frame+a.end_frame-a.start_frame>frames||!Number.isFinite(a.gain_db)||a.gain_db< -24||a.gain_db>12||![a.fade_in_ms,a.fade_out_ms].every(v=>Number.isInteger(v)&&v>=0&&v<=1000))return false;
       audioFrames+=a.end_frame-a.start_frame;
     }
     if(audioFrames>18000)return false;
     return !d.linked||directorLinked(d.video,d.audio);
   }
   function directorTrimEdit(d,track,i,edge,delta,limit){
     const result={...d,video:d.video.map(r=>({...r})),audio:d.audio.map(r=>({...r}))};
     const linked=d.linked&&directorLinked(d.video,d.audio);
     const isVideo=track==="video"||linked;
     const r=(isVideo?result.video:result.audio)[i];
     if(!r||!Number.isFinite(delta))return d;
     delta=Math.round(delta);
     const len=r.end_frame-r.start_frame,frames=directorVideoFrames(d.video);
     const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
     if(isVideo){
       const lo=0,hi=limit;
       const audioEnd=linked?0:Math.max(0,...d.audio.map(a=>a.position_frame+a.end_frame-a.start_frame));
       const minChange=Math.max(1-len,90-frames,audioEnd-frames),maxChange=5400-frames;
       if(edge==="left")r.start_frame-=clamp(-delta,Math.max(minChange,r.start_frame-hi+1),Math.min(maxChange,r.start_frame-lo));
       else if(edge==="right")r.end_frame+=clamp(delta,Math.max(minChange,r.start_frame+1-r.end_frame),Math.min(maxChange,hi-r.end_frame));
       else return d;
       if(linked){let at=0;result.audio=result.video.map((v,j)=>{const a={...d.audio[j],...v,position_frame:at};at+=v.end_frame-v.start_frame;return a;});}
     }else{
       const p=r.position_frame,end=p+len;
       if(edge==="left"){const n=clamp(delta,Math.max(-r.start_frame,-p),len-1);r.start_frame+=n;r.position_frame+=n;}
       else if(edge==="right")r.end_frame+=clamp(delta,1-len,Math.min(limit-r.end_frame,frames-end));
       else if(edge==="move")r.position_frame=clamp(p+delta,0,frames-len);
     }
     return directorValidEdit(result,limit)?result:d;
   }
   // DIRECTOR_EDIT_GEOMETRY_END
   const directorStyleKey="mp-director-scene-style-v1:"+endpoint+":"+t.revision;
   let directorStyle="subtle",directorMaster=true;
   try{const saved=JSON.parse(localStorage.getItem(directorStyleKey)||"null");if(saved&&["none","subtle","dynamic"].includes(saved.style)){directorStyle=saved.style;directorMaster=saved.master!==false;}}catch{}
   function saveDirectorStyle(){try{localStorage.setItem(directorStyleKey,JSON.stringify({style:directorStyle,master:directorMaster}));}catch{}}
   function activeDirectorCut(){const cut=directorCuts.get(videoBackgroundAsset?.asset_id);return cut&&Math.abs(cut.duration-Number(duration.value))<.12?cut:null;}
   // STUDIO_DIRECTOR_ZOOM_BEGIN
   function directorZoomAt(scenes,time){
     const frame=Math.floor(Math.max(0,time)*30+1e-6);
     const scene=scenes.find(s=>s.start_frame<=frame&&frame<s.end_frame);
     if(!scene)return 1;
     let t=Math.min(1,(frame-scene.start_frame)/scene.ramp_frames);t=t*t*(3-2*t);
     return scene.scale_from+(scene.scale_to-scene.scale_from)*t;
   }
   // STUDIO_DIRECTOR_ZOOM_END
   function directorZoom(time){return directorZoomAt(activeDirectorCut()?.scene_presets?.[directorStyle]||[],time);}
   const sourceCaptionKey="mp-director-captions-v1:"+endpoint+":"+t.revision;
   // STUDIO_CAPTION_STYLE_BEGIN
   const captionStylePresets={
     classic:{enabled:true,size:24,color:"#ffffff",background:"#000000",opacity:.765,position:.76,font_family:"sans",uppercase:false,outline:0},
     clean:{enabled:true,size:28,color:"#ffffff",background:"#000000",opacity:0,position:.76,font_family:"sans",uppercase:false,outline:2},
     accent:{enabled:true,size:34,color:"#f5d28d",background:"#201629",opacity:.85,position:.74,font_family:"sans",uppercase:true,outline:0},
     elegant:{enabled:true,size:30,color:"#ffffff",background:"#342344",opacity:.55,position:.74,font_family:"serif",uppercase:false,outline:0}
   };
   function normalizeCaptionStyle(raw){
     const result={...captionStylePresets.classic};
     if(!raw||typeof raw!=="object")return result;
     for(const key of ["enabled","uppercase"])if(typeof raw[key]==="boolean")result[key]=raw[key];
     for(const key of ["color","background"])if(typeof raw[key]==="string"&&/^#[0-9a-f]{6}$/i.test(raw[key]))result[key]=raw[key];
     for(const [key,min,max,integer] of [["size",14,50,true],["opacity",0,1,false],["position",.12,.86,false],["outline",0,4,true]])if(typeof raw[key]==="number"&&Number.isFinite(raw[key]))result[key]=Math.max(min,Math.min(max,integer?Math.round(raw[key]):raw[key]));
     if(["sans","serif"].includes(raw.font_family))result.font_family=raw.font_family;
     return result;
   }
   // STUDIO_CAPTION_STYLE_END
   const captionStyleKey="mp-director-caption-style-v1:"+endpoint+":"+t.revision;
   let captionStyle={...captionStylePresets.classic};
   try{captionStyle=normalizeCaptionStyle(JSON.parse(localStorage.getItem(captionStyleKey)||"null"));}catch{}
   function saveCaptionStyle(){try{localStorage.setItem(captionStyleKey,JSON.stringify(captionStyle));}catch(e){status("Не вдалося зберегти стиль субтитрів: "+e.message);}}
   function paintSourceCaption(ctx,w,h,raw,style){
     if(!style.enabled||!raw)return;
     ctx.save();
     const scale=w/540,text=style.uppercase?raw.toUpperCase():raw;
     const family=style.font_family==="serif"?"Georgia, serif":"Arial, sans-serif";
     let size=style.size;ctx.font=(size*scale)+"px "+family;
     while(ctx.measureText(text).width>w*.84&&size>11){size--;ctx.font=(size*scale)+"px "+family;}
     const actual=Math.min(ctx.measureText(text).width,w*.84),x=w/2,y=h*style.position,half=(size*.5+7)*scale;
     if(style.opacity>0){ctx.globalAlpha=style.opacity;ctx.fillStyle=style.background;ctx.beginPath();
       if(ctx.roundRect)ctx.roundRect(x-actual/2-12*scale,y-half,actual+24*scale,half*2,8*scale);
       else ctx.rect(x-actual/2-12*scale,y-half,actual+24*scale,half*2);
       ctx.fill();ctx.globalAlpha=1;
     }
     ctx.textAlign="center";ctx.textBaseline="middle";ctx.lineJoin="round";
     if(style.outline){ctx.strokeStyle=style.background;ctx.lineWidth=2*style.outline*scale;ctx.strokeText(text,x,y,w*.84);}
     ctx.fillStyle=style.color;ctx.fillText(text,x,y,w*.84);ctx.restore();
   }
   let sourceCaption=null;
   try{sourceCaption=JSON.parse(localStorage.getItem(sourceCaptionKey)||"null");}catch{}
   function saveSourceCaptions(){try{if(sourceCaption)localStorage.setItem(sourceCaptionKey,JSON.stringify(sourceCaption));else localStorage.removeItem(sourceCaptionKey);}catch(e){status("Не вдалося зберегти субтитри: "+e.message);}}
   function validSourceCues(cues,seconds){
     if(!Array.isArray(cues)||cues.length>MAX_CAPTIONS)return false;
     let last=0;
     return cues.every(c=>{const ok=typeof c.text==="string"&&c.text.trim()&&c.text.length<=100&&!/[\r\n]/.test(c.text)&&Number.isFinite(c.start)&&Number.isFinite(c.end)&&last<=c.start&&c.start<c.end&&c.end<=seconds+1e-6;last=c.end;return ok;});
   }
   function sourceCaptionReady(){
     const c=audioControls[0],file=c?.file.files[0],state=sourceCaption;
     if(!state||!Array.isArray(state.captions)||!state.captions.length)return false;
     if(state.asset_id!==videoBackgroundAsset?.asset_id||!voiceManual||!file||file.name!==state.audioName||file.size!==state.audioBytes)return false;
     const p=trackParams(c),seconds=Number(duration.value);
     return Math.abs(seconds-state.duration)<.005&&Math.abs(p.start)<.005&&Math.abs(p.offset)<.005&&Math.abs(p.rate-1)<.0001&&Math.abs(p.length-seconds)<.03&&validSourceCues(state.captions,seconds);
   }
   try{videoBackgroundChoice=localStorage.getItem(videoBackgroundKey);}catch{}
   function backgroundTime(time,seconds){return Number.isFinite(seconds)&&seconds>0?Math.max(0,Number(time)||0)%seconds:0;}
   function pauseVideoBackground(){if(videoBackgroundSource?.tagName==="VIDEO")videoBackgroundSource.pause();}
   function syncVideoBackground(time,playing){
     const v=videoBackgroundSource;
     if(v?.tagName!=="VIDEO"||!videoBackgroundReady||!Number.isFinite(v.duration)||v.duration<=0)return;
     const target=backgroundTime(time,v.duration);
     if(!v.seeking&&Math.abs(v.currentTime-target)>(playing?.20:.045))v.currentTime=target;
     if(playing&&v.paused&&!videoBackgroundError)void v.play().catch(e=>{if(v!==videoBackgroundSource||e.name==="AbortError")return;videoBackgroundError="Не вдалося відтворити відеофон: "+e.message;stopTimelinePreview();status(videoBackgroundError);});
     else if(!playing&&!v.paused)v.pause();
   }
   const outputModeKey="mp-studio-output-mode:"+endpoint+":"+t.revision;
   let outputMode=editorOnly?"video":supportsImage?"image":"video";
   if(!editorOnly)try{const saved=localStorage.getItem(outputModeKey);if(saved==="image"&&supportsImage||saved==="video"&&supportsVideo)outputMode=saved;}catch{}
   const imageEditorPanel=node("div",""),videoEditorPanel=node("div",""),renderedFilePanel=node("div",""),modeBar=node("div","");
   let sharedLayoutEdited=false,layoutReady=false;
   for(const panel of [imageEditorPanel,videoEditorPanel,renderedFilePanel])panel.style.cssText="min-width:0;margin:12px 0";
   modeBar.style.cssText="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:12px 0";
   studio.append(node("h4",reel?"Відеоредактор · Reels":story?"Редактор · Stories":"Редактор зображень"));
   const sectionStyle=node("style","");
   sectionStyle.textContent=".mp-edit-section{border:1px solid #cbd5e1;border-radius:10px;margin:12px 0;background:#fff;min-width:0;scroll-margin-top:95px}.mp-edit-section>summary{cursor:pointer;padding:12px 14px;font-weight:700;color:#172033;background:#f3f6fa;border-radius:9px;overflow-wrap:anywhere}.mp-edit-section[open]>summary{border-bottom:1px solid #cbd5e1;border-radius:9px 9px 0 0}.mp-edit-body{padding:12px;min-width:0}.mp-edit-body>p{margin:8px 0}.mp-edit-body input:not([type=checkbox]):not([type=range]):not([type=color]),.mp-edit-body select,.mp-edit-body textarea{max-width:100%;box-sizing:border-box}.mp-edit-main{background:#172231!important;color:#fff!important;padding:12px 16px!important;font-weight:700}.mp-edit-jumpbar{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}.mp-edit-jumpbar button{font-size:13px}.mp-edit-section[hidden],.mp-edit-body>div[hidden]{display:none!important}";
   studio.append(sectionStyle);
   function makeStudioSection(key,label,open=false){
     const details=node("details",""),body=node("div","");
     details.className="mp-edit-section";details.dataset.studioSection=key;details.open=open;
     body.className="mp-edit-body";details.append(node("summary",label),body);
     return {details,body};
   }
   const mediaSection=makeStudioSection("media","1 · Медіа — вихідні файли та фон",true);
   const montageSection=makeStudioSection("montage",supportsVideo?"2 · Монтаж — прев’ю і таймлайн":"2 · Макет — прев’ю",true);
   const textSection=makeStudioSection("text","3 · Текст — заголовки, шари, анімації та субтитри",!supported||copy.open);
   const voiceSection=makeStudioSection("voice","4 · Озвучення — ZONOS3 та вимова");
   const exportSection=makeStudioSection("export",supportsVideo?"5 · Експорт — готові файли":"4 · Експорт — готові файли");
   const navSections=[mediaSection,montageSection,textSection,...(supportsVideo?[voiceSection]:[]),exportSection];
   const jumpbar=node("div","");jumpbar.className="mp-edit-jumpbar";
   let voiceJump=null,textEffectsPanel=null;
   for(const [section,label] of [[mediaSection,"Медіа"],[montageSection,supportsVideo?"Монтаж":"Макет"],[textSection,"Текст"],...(supportsVideo?[[voiceSection,"Озвучення"]]:[]),[exportSection,"Експорт"]]){
     const b=node("button",label);b.type="button";b.className="btn";b.onclick=()=>{section.details.open=true;section.details.scrollIntoView({block:"start"});};jumpbar.append(b);if(section===voiceSection)voiceJump=b;
   }
   studio.append(jumpbar,...navSections.map(x=>x.details));
   textSection.body.append(copy);
   montageSection.body.append(modeBar);
   mediaSection.body.append(node("p","Вихідні файли та оформлення фону. Готові файли для публікації — у розділі «Експорт»."));
   const textAnimationPanel=node("div","");
   // Public copy must never be seeded from the editorial topic or campaign name.
   const normalizePromoText=value=>String(value||"").trim().replace(/\s+/gu," ").toLowerCase();
   const internalPromoValues=new Set([current?.draft?.title,t.brief.topic].map(normalizePromoText).filter(Boolean));
   function cleanPromoText(value){
     const format=/^\s*(?:[-*#>]+\s*)?\**(?:серія|серия|сері[яї]|формат)\s+(?:stories|story|reels?|стор[іи]с|р[іи]лс|пост[іо]в|публікацій)(?![\p{L}\p{N}])/iu;
     const label=/^\s*(?:[-*#>]+\s*)?\**(?:заголовок|підзаголовок|хук|hook|cta|заклик до дії|headline|subtitle|текст (?:посту|публікації|на екрані)|опис (?:посту|публікації))\s*\**\s*[:：]\s*\**\s*/iu;
     const internal=/^\s*(?:[-*#>]+\s*)?\**(?:назва кампанії|назва матеріалу|назва заголовка|тема(?: матеріалу| публікації| посту)?|topic|campaign title|internal notes?|службов[аі] (?:інформація|примітки)|внутрішн[яі] (?:інформація|примітки)|ціль кампанії|мета кампанії|цільова аудиторія|етап воронки|сценарій|кадр\s*\d+|слайд\s*\d+|день\s*\d+)\s*\**\s*(?:[:：]|$)/iu;
     const heading=/^\s*(?:[-*#>]+\s*)?\**(?:заголовок|підзаголовок|хук|hook|cta|headline|subtitle|заклик до дії)\**\s*$/iu;
     return String(value||"").split(/\r?\n/u).filter(line=>!format.test(line)&&!internal.test(line)&&!heading.test(line)).map(line=>line.replace(label,"")).filter(line=>!format.test(line)&&!internal.test(line)&&!internalPromoValues.has(normalizePromoText(line))).join("\n").trim();
   }
   const headline=node("input","");headline.placeholder="Рекламний заголовок без службової мітки";headline.maxLength=150;headline.value=cleanPromoText(t.brief.hook);
   const subtitle=node("textarea","");subtitle.rows=2;subtitle.maxLength=350;subtitle.placeholder="Необов’язковий клієнтський підзаголовок";subtitle.value="";
   const palette=node("select","");
   for(const [v,label] of [["burgundy","Фірмовий оригінал"],["navy","Синій → винний"],["ivory","Світлий лавандовий"],["wine","Винний"],["violet","Фіолетовий"],["night","Нічний синій"],["corporate_wine","Корпоративний · бордовий"],["corporate_ivory","Корпоративний · кремовий"],["corporate_navy","Корпоративний · темно-синій"],["custom","Власний градієнт"]]){const opt=node("option",label);opt.value=v;palette.append(opt)}
   const textSaveStatus=node("small","Текст зберігається автоматично");textSaveStatus.setAttribute("role","status");textSaveStatus.style.cssText="display:block;margin:5px 0;color:#64748b";
   textSection.body.append(node("p","Заголовок"),headline,node("p","Підзаголовок"),subtitle,textSaveStatus);
   mediaSection.body.append(node("p","Палітра фону"),palette);
   const baseGradient=[brand?.kit.background||"#650D39",brand?.kit.middle||"#310B49",brand?.kit.end||"#17296B"];
   const presets={corporate_wine:["#401326","#401326","#401326"],corporate_ivory:["#F3EBDF","#F3EBDF","#F3EBDF"],corporate_navy:["#14243D","#14243D","#14243D"],burgundy:baseGradient,navy:["#17296B","#310B49","#650D39"],ivory:["#EEE5D4","#D8C3E5","#B9BCE1"],wine:["#801A45","#510D39","#310B49"],violet:["#59236E","#310B49","#17296B"],night:["#310B49","#20245C","#101B45"]};
   const gradientInputs=["Початок","Середина","Кінець"].map((label,i)=>{const input=node("input","");input.type="color";input.value=baseGradient[i];input.style.cssText="width:54px;height:36px;padding:2px";const wrap=node("label",label+" ");wrap.style.cssText="display:inline-flex;align-items:center;gap:6px;margin:6px";wrap.append(input);mediaSection.body.append(wrap);return input;});
   const gradient=()=>Object.fromEntries(["background","middle","end"].map((k,i)=>[k,gradientInputs[i].value]));
   palette.addEventListener("input",()=>{if(presets[palette.value])gradientInputs.forEach((input,i)=>input.value=presets[palette.value][i]);const old=layers._defaultInk||brand?.kit.foreground||"#FFF5E9",ink=palette.value==="corporate_ivory"?"#401326":palette.value.startsWith("corporate_")?"#FFF5E6":palette.value==="ivory"?"#310B49":brand?.kit.foreground||"#FFF5E9";layers.forEach(l=>{if(l.color.toLowerCase()===old.toLowerCase())l.color=ink;});layers._defaultInk=ink;saveLayout();editLayer();redraw();});
   gradientInputs.forEach(input=>input.addEventListener("input",()=>{palette.value="custom";saveLayout();redraw();}));
   mediaSection.body.append(node("p","Кольори лише цього матеріалу; фірмовий стиль не змінюється."));
   const mediaEditable=access.ok;
   const duration=node("input","");
   duration.type="number";duration.min=String(MIN_PROJECT_SECONDS);duration.max=String(MAX_PROJECT_SECONDS);duration.step="any";duration.value="8";
   const projectDurationKey="mp-project-duration:"+endpoint+":"+t.revision;
   let savedProjectDuration=null;
   try{const value=Number(localStorage.getItem(projectDurationKey));if(value>=MIN_PROJECT_SECONDS&&value<=MAX_PROJECT_SECONDS){savedProjectDuration=value;duration.value=String(value);}}catch{}
   function saveProjectDuration(){const value=Number(duration.value);if(Number.isFinite(value)&&value>=MIN_PROJECT_SECONDS&&value<=MAX_PROJECT_SECONDS){savedProjectDuration=value;try{localStorage.setItem(projectDurationKey,String(value));}catch{}}}
   duration.addEventListener("input",saveProjectDuration);
   duration.addEventListener("change",saveProjectDuration);
   if(supportsVideo)montageSection.body.append(node("p","Тривалість монтажу, секунд"),duration);
   const animation=node("select","");
   for(const [value,label] of [["word","Поява по словах"],["zoom","Зум слів"],["left","Виїзд зліва"],["right","Виїзд справа"],["bottom","Виїзд знизу"],["fade","Плавна поява"],["typing","Друкарська машинка"],["none","Без анімації"]]){const o=node("option",label);o.value=value;animation.append(o);}
   const subtitleAnimation=animation.cloneNode(true),ctaAnimation=animation.cloneNode(true);
   const layers=[{text:"",x:.5,y:.09,size:18,animation:"none",start:0},{text:headline.value,x:.5,y:.255,size:34,animation:animation.value,start:0},{text:subtitle.value,x:.5,y:.59,size:23,animation:subtitleAnimation.value,start:.8},{text:cleanPromoText(t.brief.cta),x:.5,y:.84,size:20,animation:ctaAnimation.value,start:1.5}].map(l=>({...l,color:brand?.kit.foreground||"#FFF5E9",serif:true,align:"center",speed:1.2}));
   const originalLayers=layers.slice();
   const syncStorageKey="mp-word-animation:"+endpoint+":"+t.revision;
   let syncPrefs={};try{syncPrefs=JSON.parse(localStorage.getItem(syncStorageKey)||"{}")||{};}catch{}
   const manualSyncKey=syncStorageKey+":manual-v1";
   let manualSync={};try{manualSync=JSON.parse(localStorage.getItem(manualSyncKey)||"{}")||{};}catch{}
   const autoSyncKey=syncStorageKey+":auto-v1",animationPrefsKey=syncStorageKey+":effects-v1";
   function loadSyncObject(key){try{const value=JSON.parse(localStorage.getItem(key)||"{}");return value&&typeof value==="object"&&!Array.isArray(value)?value:{};}catch{return {};}}
   let savedAutoSync=loadSyncObject(autoSyncKey),savedEffects=loadSyncObject(animationPrefsKey);
   const textDraftKey=syncStorageKey+":text-drafts-v1";
   const savedTextDrafts=loadSyncObject(textDraftKey);
   const layoutKey="mp-studio-layout-v2:"+endpoint+":"+t.revision;
   const savedLayout=loadSyncObject(layoutKey);
   const deletedLayerKeys=new Set(Array.isArray(savedLayout.deleted)?savedLayout.deleted:[]);
   const voiceConfigKey="mp-studio-voice-config-v1:"+endpoint+":"+t.revision;
   const savedVoiceConfigs=loadSyncObject(voiceConfigKey);
   const wordOptionsKey="mp-studio-word-options-v1:"+endpoint+":"+t.revision;
   const savedWordOptions=loadSyncObject(wordOptionsKey);
   function saveWordOptions(l,values){savedWordOptions[voiceKey(l)]={...savedWordOptions[voiceKey(l)],...values};try{localStorage.setItem(wordOptionsKey,JSON.stringify(savedWordOptions));}catch(e){status("Не вдалося зберегти параметри слова: "+e.message);}}
   const voiceTrackKey="mp-studio-voice-track-v1:"+endpoint+":"+t.revision;
   let savedVoiceTrack=loadSyncObject(voiceTrackKey);
   const manualVoiceScope=endpoint+"?revision="+t.revision+":manual-voice";
   const hasSavedLayout=savedLayout.version===2&&Array.isArray(savedLayout.layers)&&savedLayout.layers.length<=12&&savedLayout.layers.every(x=>x&&typeof x.key==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(x.key)&&x.layer&&typeof x.layer.text==="string")&&new Set(savedLayout.layers.map(x=>x.key)).size===savedLayout.layers.length;
   function saveLayout(){
     if(!layoutReady)return;
     sharedLayoutEdited=true;
     try{
       const snapshot={version:2,layers:layers.map(l=>({key:voiceKey(l),layer:{...l}})),deleted:[...deletedLayerKeys],palette:palette.value,gradient:gradient()};
       localStorage.setItem(layoutKey,JSON.stringify(snapshot));
     }catch(e){status("Не вдалося зберегти макет: "+e.message);}
   }
   function restoreLayout(){
     if(!hasSavedLayout)return;
     const defaults=new Map(originalLayers.map(l=>[voiceKey(l),l]));
     const restored=[];
     for(const entry of savedLayout.layers){
       const l=defaults.get(entry.key)||{};
       const value=entry.layer;
       Object.assign(l,{text:typeof value.text==="string"?value.text.slice(0,500):"",x:Math.max(0,Math.min(1,Number(value.x)||0)),y:Math.max(0,Math.min(1,Number(value.y)||0)),size:Math.max(10,Math.min(100,Math.round(Number(value.size)||28))),color:/^#[0-9a-f]{6}$/i.test(value.color)?value.color:"#FFF5E9",serif:value.serif!==false,align:["left","center","right"].includes(value.align)?value.align:"center",animation:["none","word","zoom","left","right","bottom","fade","typing"].includes(value.animation)?value.animation:"none",start:Math.max(0,Math.min(MAX_PROJECT_SECONDS,Number(value.start)||0)),speed:Math.max(.1,Math.min(60,Number(value.speed)||1.2))});
       voiceKeys.set(l,entry.key);restored.push(l);
     }
     layers.splice(0,layers.length,...restored);
     if(Array.from(palette.options).some(o=>o.value===savedLayout.palette))palette.value=savedLayout.palette;
     for(const [i,k] of ["background","middle","end"].entries()){const value=savedLayout.gradient?.[k];if(/^#[0-9a-f]{6}$/i.test(value))gradientInputs[i].value=value;}
   }
   function saveVoiceConfig(l,config){
     savedVoiceConfigs[voiceKey(l)]={...config};
     try{localStorage.setItem(voiceConfigKey,JSON.stringify(savedVoiceConfigs));}catch(e){status("Не вдалося зберегти параметри голосу: "+e.message);}
   }
   function restoreTextDrafts(){
     let restored=false;
     for(const l of layers){
       const text=savedTextDrafts[voiceKey(l)];
       if(!hasSavedLayout&&typeof text==="string"&&text.length<=500){l.text=text;restored=true;}
       const cleaned=cleanPromoText(l.text);if(cleaned!==l.text.trim())l.text=cleaned;
     }
     reflectTextFields();
     if(restored){textSaveStatus.textContent="✓ Текст відновлено з автозбереження";textSaveStatus.style.color="#16803d";}
   }
   function reflectTextFields(){
     headline.value=layers.includes(originalLayers[1])?originalLayers[1].text:"";
     subtitle.value=layers.includes(originalLayers[2])?originalLayers[2].text:"";
   }
   function saveTextDraft(l){
     savedTextDrafts[voiceKey(l)]=l.text;
     reflectTextFields();saveLayout();
     const m=voiceRecords.get(voiceKey(l));
     try{
       localStorage.setItem(textDraftKey,JSON.stringify(savedTextDrafts));
       textSaveStatus.textContent="✓ Текст автоматично збережено"+(m&&m.text!==l.text?" · озвучення попереднього тексту потребує оновлення":"");
       textSaveStatus.style.color="#16803d";
     }catch{
       textSaveStatus.textContent="⚠ Не вдалося зберегти текст у браузері";
       textSaveStatus.style.color="#b91c1c";
     }
   }
   function onLayerTextEdited(l,previous){
     saveTextDraft(l);
     if(previous===l.text)return;
     // Keep the persistent timings for an unchanged recording; invalidate only
     // the active preview plan so edited words never use stale timestamps.
     layerAlignmentMemory.delete(l);layerSyncErrors.delete(l);renderSyncProgress();
     drawVoicePanel();
   }
   let syncSaveWarning="";
   function saveEffect(l){saveLayout();savedEffects[voiceKey(l)]=l.animation;try{localStorage.setItem(animationPrefsKey,JSON.stringify(savedEffects));}catch{status("Не вдалося зберегти ефект анімації");}}
   function restoreEffects(){if(hasSavedLayout)return;for(const l of layers){const effect=savedEffects[voiceKey(l)];if(["none","word","zoom","left","right","bottom","fade","typing"].includes(effect))l.animation=effect;}}
   const uploadedManualSync=new WeakMap();
   const syncBoxes=new Map();
   function manualScope(l){
     const key=voiceKey(l),text=l.text;
     if(voiceMixActive&&!voiceManual){
       const r=voiceAlignmentRanges.find(x=>x.layerKey===key&&x.asset===matchingVoice(l)?.asset_id);
       if(!r)return null;
       return {store:manualSync,key:JSON.stringify(r.geometry?[key,r.asset,text,r.geometry]:[key,r.asset,text]),start:r.start,end:r.end,persistent:true};
     }
     const file=audioControls[0]?.file.files[0];if(!file)return null;
     if(!uploadedManualSync.has(file))uploadedManualSync.set(file,{});
     return {store:uploadedManualSync.get(file),key:JSON.stringify([key,text]),start:0,end:Infinity,persistent:false};
   }
   // A rendered WAV is immutable, but gain/fade and exact region partition
   // create new asset IDs without changing the source-time geometry.
   const timingAssetRoots=new Map();
   function timingAssetRoot(asset){return timingAssetRoots.get(asset)||asset;}
   function voiceTimingGeometry(meta,wordsOnly=false){
     const montage=meta.montage;
     const clips=(montage?.clips||[]).filter(c=>!wordsOnly||c.kind!=="region").map(c=>[
       c.kind||"word",c.id,c.source_id,c.position,c.length,c.source_start,c.source_end,c.cut_start,c.cut_end,!!c.muted
     ]).sort((a,b)=>String(a[1]).localeCompare(String(b[1])));
     return JSON.stringify([montage?.base_asset_id||meta.asset_id,clips]);
   }
   function sameVoiceTiming(old,next,operation){
     if(!old?.asset_id||!next?.asset_id||old.layer_key!==next.layer_key||old.text!==next.text||
        !Number.isFinite(old.duration)||!Number.isFinite(next.duration)||Math.round(old.duration*44100)!==Math.round(next.duration*44100))return false;
     if(old.asset_id===next.asset_id)return true;
     if(next.previous_asset_id!==old.asset_id)return false;
     if(operation==="gain"||operation==="fade")return voiceTimingGeometry(old)===voiceTimingGeometry(next);
     if(["isolate","split","glue"].includes(operation)){
       // The server partitions exact samples from the previous immutable mix.
       // No word, cut or playback rate may change; only region boundaries do.
       const ids=next.created_clip_ids||[];
       return voiceTimingGeometry(old,true)===voiceTimingGeometry(next,true)&&ids.length>0&&ids.every(id=>{
         const c=next.montage?.clips.find(c=>c.id===id);
         return c?.kind==="region"&&!c.muted&&c.source_id===old.asset_id&&c.position===c.source_start&&c.position+c.length===c.source_end&&c.position===c.cut_start&&c.position+c.length===c.cut_end;
       });
     }
     return false;
   }
   function carryVoiceTiming(old,next,operation){
     if(!sameVoiceTiming(old,next,operation))return false;
     if(old.asset_id===next.asset_id)return true;
     timingAssetRoots.set(next.asset_id,timingAssetRoot(old.asset_id));
     const before=JSON.stringify([old.layer_key,old.asset_id,old.text]),after=JSON.stringify([next.layer_key,next.asset_id,next.text]);
     const manual=manualSync[before],saved=savedAutoSync[before];
     if(manual)manualSync[after]={...manual};else delete manualSync[after];
     // Keep the manual fingerprint coherent; never promote stale bounds.
     if(saved&&saved.manual===manualFingerprint({store:manualSync,key:before})&&Math.abs(saved.length-next.duration)<.001){
       savedAutoSync[after]={...saved};
       delete savedAutoSync[before];
     }
     if(manual){
       try{localStorage.setItem(manualSyncKey,JSON.stringify(manualSync));}
       catch{syncSaveWarning=" · не вдалося зберегти ручні таймкоди";status("Не вдалося зберегти ручні таймкоди в браузері");}
     }
     persistAutoSync();
     return true;
   }
   function clipTimingSignature(c){
     return JSON.stringify([c.kind||"word",c.source_id,c.position,c.length,c.source_start,c.source_end,c.cut_start,c.cut_end,c.word_start,c.word_end,!!c.muted]);
   }
   function clipWordIndex(text,clip){
     if(!clip||clip.kind==="region"||clip.muted||!Number.isInteger(clip.word_start)||!Number.isInteger(clip.word_end))return -1;
     const tokens=Array.from(text.matchAll(/\S+/gu));
     const i=tokens.findIndex(m=>{
       const a=Array.from(text.slice(0,m.index)).length,b=a+Array.from(m[0]).length;
       return a<=clip.word_start&&clip.word_end<=b&&clip.word_end>clip.word_start;
     });
     return i>=0&&normalizedManualWord(tokens[i][0])===normalizedManualWord(clip.word)?i:-1;
   }
   function incrementalWordTiming(old,next,previous,manual){
     const n=old.text.trim().split(/\s+/).length,limit=next.duration;
     const valid=v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)&&v[0]>=0&&v[1]<=limit+.001&&v[1]>v[0];
     const bounds=Array.from({length:n},(_,i)=>valid(previous?.[i])?[...previous[i]]:null);
     const entries=Object.fromEntries(Object.entries(manual||{}).filter(([k,v])=>Number(k)>=0&&Number(k)<n&&valid(v)).map(([k,v])=>[k,[...v]]));
     const prior=new Map((old.montage?.clips||[]).map(c=>[c.id,c])),after=new Map((next.montage?.clips||[]).map(c=>[c.id,c]));
     const changedOld=[...prior.values()].filter(c=>!after.has(c.id)||clipTimingSignature(c)!==clipTimingSignature(after.get(c.id)));
     const changedNew=[...after.values()].filter(c=>!prior.has(c.id)||clipTimingSignature(c)!==clipTimingSignature(prior.get(c.id)));
     const intervals=[];
     for(const c of [...changedOld,...changedNew]){
       for(const [a,b] of [[c.position,c.position+c.length],[c.cut_start,c.cut_end]])if(Number.isFinite(a)&&Number.isFinite(b)&&b>a)intervals.push([a/44100,b/44100]);
     }
     // Region leftovers are exact PCM snapshots of the old mix. Their
     // partition boundaries do not represent changes to neighboring words.
     const overwrite=next.overwrite_word_interval||next.fixed_word_region_interval;
     if(Array.isArray(overwrite)&&overwrite.length===2){
       const [a,b]=overwrite;
       if(Number.isInteger(a)&&Number.isInteger(b)&&a>=0&&b>a&&b/44100<=limit+.001)intervals.splice(0,intervals.length,[a/44100,b/44100]);
     }
     const edited=next.edited_clip_intervals;
     if(Array.isArray(edited)&&edited.length===2&&edited.every(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isInteger)&&v[0]>=0&&v[1]>v[0]&&v[1]/44100<=limit+.001)){
       intervals.splice(0,intervals.length,...edited.map(v=>v.map(x=>x/44100)));
     }
     const overlaps=(a,b)=>a[0]<b[1]-1e-6&&a[1]>b[0]+1e-6;
     const tokens=old.text.trim().split(/\s+/);
     // Keep every unchanged word and manual mark. Words intersecting changed
     // audio are unknown unless a replacement clip supplies exact coordinates.
     for(let i=0;i<n;i++){
       const v=entries[i]||bounds[i];
       if(v&&intervals.some(r=>overlaps(v,r))){bounds[i]=null;delete entries[i];}
     }
     const direct=[];
     for(const c of changedNew){
       const i=clipWordIndex(next.text,c);
       const v=[c.position/44100,(c.position+c.length)/44100];
       if(i<0||!valid(v)||[...after.values()].some(r=>r.kind==="region"&&overlaps(v,[r.position/44100,(r.position+r.length)/44100])))continue;
       direct.push({i,v});
     }
     for(const {i,v} of direct){
       // A clip has known placement, but a neighbor might have a stale onset
       // or manual mark crossing it. Do not invent a new time for that neighbor.
       for(let j=0;j<n;j++){
         if(j===i||!spokenToken(tokens[j]))continue;
         const w=entries[j]||bounds[j];
         if(w&&(j<i?w[1]>v[0]+1e-6:w[0]<v[1]-1e-6)){delete entries[j];bounds[j]=null;}
       }
       bounds[i]=v;entries[i]=v;
     }
     const merged=mergeManualTimes(tokens,bounds,tokens.map((_,i)=>entries[i]||null));
     return {bounds:merged,manual:entries,direct:direct.length};
   }
   function carryEditedVoiceTiming(old,next){
     if(!old?.asset_id||!next?.asset_id||old.layer_key!==next.layer_key||old.text!==next.text||next.previous_asset_id!==old.asset_id||!Number.isFinite(old.duration)||!Number.isFinite(next.duration)||Math.round(old.duration*44100)!==Math.round(next.duration*44100))return false;
     const l=layers.find(l=>voiceKey(l)===old.layer_key);
     if(!l)return false;
     const before=JSON.stringify([old.layer_key,old.asset_id,old.text]),after=JSON.stringify([next.layer_key,next.asset_id,next.text]);
     const scope=manualScope(l),saved=savedAutoSync[before],manual=manualSync[before]||{};
     const current=scope?.persistent&&scope.key===before?cachedLayerBounds(l):null;
     const relative=current?relativeWordBounds(current,scope.start,scope.end,l.text.trim().split(/\s+/).length):saved&&saved.manual===manualFingerprint({store:manualSync,key:before})?saved.bounds:null;
     if(!relative&&!Object.keys(manual).length&&!activeVoiceSync(l))return false;
     const result=incrementalWordTiming(old,next,relative,manual);
     if(Object.keys(result.manual).length)manualSync[after]=result.manual;else delete manualSync[after];
     try{localStorage.setItem(manualSyncKey,JSON.stringify(manualSync));}catch{status("Не вдалося зберегти ручні таймкоди");}
     savedAutoSync[after]={length:next.duration,manual:manualFingerprint({store:manualSync,key:after}),bounds:result.bounds};
     persistAutoSync();
     layerAlignmentMemory.delete(l);layerSyncErrors.delete(l);
     // Any in-flight analysis refers to the previous immutable WAV. Detach
     // its indicator and ignore its response. The server may finish that job.
     layerSyncJobs.delete(l);
     return true;
   }
   function manualFingerprint(scope){
     return JSON.stringify(Object.entries(scope.store[scope.key]||{}).sort((a,b)=>Number(a[0])-Number(b[0])));
   }
   function relativeWordBounds(bounds,start,end,count){
     if(!Array.isArray(bounds)||bounds.length!==count)return null;
     const length=end-start,epsilon=.001;
     const result=[];
     for(const pair of bounds){
       if(pair===null){result.push(null);continue;}
       if(!Array.isArray(pair)||pair.length!==2||!pair.every(Number.isFinite)||pair[0]<start-epsilon||pair[1]>end+epsilon||pair[1]<=pair[0])return null;
       const a=Math.max(0,pair[0]-start),b=Math.min(length,pair[1]-start);
       if(b<=a)return null;
       result.push([a,b]);
     }
     return result;
   }
   function persistAutoSync(){
     try{localStorage.setItem(autoSyncKey,JSON.stringify(savedAutoSync));syncSaveWarning="";}
     catch{syncSaveWarning=" · не вдалося зберегти таймкоди в браузері";}
   }
   function readSavedLayer(l){
     const scope=manualScope(l);
     if(!scope?.persistent)return null;
     const entry=savedAutoSync[scope.key],count=l.text.trim().split(/\s+/).length;
     if(!entry||entry.manual!==manualFingerprint(scope)||Math.abs(entry.length-(scope.end-scope.start))>.001)return null;
     const bounds=relativeWordBounds(entry.bounds,0,scope.end-scope.start,count);
     return bounds&&bounds.map(pair=>pair===null?null:pair.map(v=>v+scope.start));
   }
   function saveLayerAlignment(l,bounds){
     const scope=manualScope(l);
     if(!scope?.persistent)return;
     const relative=relativeWordBounds(bounds,scope.start,scope.end,l.text.trim().split(/\s+/).length);
     if(!relative)return;
     // Keep the most recent asset for this layer only; other layers are retained.
     for(const key of Object.keys(savedAutoSync)){
       try{if(key!==scope.key&&JSON.parse(key)[0]===voiceKey(l))delete savedAutoSync[key];}catch{delete savedAutoSync[key];}
     }
     savedAutoSync[scope.key]={length:scope.end-scope.start,manual:manualFingerprint(scope),bounds:relative};
     persistAutoSync();
   }
   function invalidateSavedLayer(l){
     const scope=manualScope(l);if(scope?.persistent){delete savedAutoSync[scope.key];persistAutoSync();}
   }
   function restoreVoiceAlignment(){renderSyncProgress();}
   function layerPlan(l){try{return alignmentPlan([l]);}catch{return null;}}
   function sameLayerPlan(a,b){return !!a&&!!b&&a.signature===b.signature&&(a.file===b.file||a.generated&&b.generated);}
   function cachedLayerBounds(l,plan=layerPlan(l)){
     if(!plan)return null;
     const memory=layerAlignmentMemory.get(l);
     if(memory&&sameLayerPlan(memory.plan,plan))return memory.bounds;
     const saved=readSavedLayer(l);
     if(saved){layerAlignmentMemory.set(l,{plan,bounds:saved});return saved;}
     return null;
   }
   function rememberLayerBounds(l,plan,bounds){layerAlignmentMemory.set(l,{plan,bounds});saveLayerAlignment(l,bounds);}
   function forgetLayerBounds(l){layerAlignmentMemory.delete(l);layerSyncErrors.delete(l);invalidateSavedLayer(l);}
   function spokenToken(s){return /[\p{L}\p{N}]/u.test(s);}
   function manualTimes(l){
     const scope=manualScope(l),tokens=l.text.trim().split(/\s+/);
     return tokens.map((_,i)=>{const v=scope?.store[scope.key]?.[i];return Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)&&v[0]>=0&&v[1]>v[0]&&scope.start+v[1]<=scope.end+1e-6?v.map(x=>x+scope.start):null;});
   }
   function mergeManualTimes(tokens,automatic,manual){
     const result=tokens.map((_,i)=>manual[i]||automatic?.[i]||null);
     for(let i=0;i<tokens.length;i++){
       if(manual[i]||!result[i]||!spokenToken(tokens[i]))continue;
       let [a,b]=result[i];
       for(let j=i-1;j>=0;j--)if(manual[j]){a=Math.max(a,manual[j][1]);break;}
       for(let j=i+1;j<tokens.length;j++)if(manual[j]){b=Math.min(b,manual[j][0]);break;}
       result[i]=b-a>=.001?[a,b]:null;
     }
     for(let i=0;i<tokens.length;i++)if(!spokenToken(tokens[i])){
       result[i]=null;
       for(let j=i-1;j>=0;j--)if(spokenToken(tokens[j])&&result[j]){result[i]=result[j];break;}
       if(!result[i])for(let j=i+1;j<tokens.length;j++)if(spokenToken(tokens[j])&&result[j]){result[i]=result[j];break;}
     }
     return result;
   }
   function mergedLayerTimes(l){return mergeManualTimes(l.text.trim().split(/\s+/),cachedLayerBounds(l),manualTimes(l));}
   function layerReady(l){return !!layerPlan(l)&&(!!cachedLayerBounds(l)||mergedLayerTimes(l).every(Boolean));}
   function saveManualScope(scope,entries){
     const previous=scope.store[scope.key];
     if(Object.keys(entries).length)scope.store[scope.key]=entries;else delete scope.store[scope.key];
     if(scope.persistent)try{localStorage.setItem(manualSyncKey,JSON.stringify(manualSync));}catch(e){if(previous)scope.store[scope.key]=previous;else delete scope.store[scope.key];throw Error("Не вдалося зберегти ручну прив’язку");}
   }
   function clipAtContextPoint(ranges,point,visibleStart,visibleEnd){
     if(!Number.isFinite(point)||point<visibleStart||point>=visibleEnd)return null;
     const hits=ranges.filter(r=>r.clip&&r.start<=point&&point<r.end&&r.end>visibleStart&&r.start<visibleEnd);
     // Region overlays are rendered last and may cover a word underneath.
     return hits.reverse().sort((a,b)=>Number(!!b.projectMoved)-Number(!!a.projectMoved)||Number(b.clip.kind==="region")-Number(a.clip.kind==="region"))[0]||null;
   }
   function contextManualInterval(hit,selection,point,preferSelection=false){
     const inside=selection&&selection.end-selection.start>=.025&&point>=selection.start&&point<selection.end;
     if(inside&&(preferSelection||!hit))return {...selection};
     if(hit&&!hit.clip.muted)return {start:hit.start,end:hit.end,layerKey:hit.layerKey,asset:hit.asset,clipWord:hit.clip.word};
     return null;
   }
   function normalizedManualWord(s){return String(s||"").normalize("NFC").toLocaleLowerCase("uk").replace(/\u0301/g,"").replace(/[^\p{L}\p{N}]/gu,"");}
   function manualChoices(selection){
     if(!selection||!Number.isFinite(selection.start)||!Number.isFinite(selection.end)||selection.end-selection.start<.025)return [];
     const choices=[],clipWord=normalizedManualWord(selection.clipWord);
     for(const l of layers){
       if(!l.text.trim()||l.animation==="none"||selection.layerKey&&voiceKey(l)!==selection.layerKey)continue;
       const scope=manualScope(l);
       if(!scope||selection.start<scope.start-1e-6||selection.end>scope.end+1e-6)continue;
       if(selection.asset&&matchingVoice(l)?.asset_id!==selection.asset)continue;
       const manual=manualTimes(l),bounds=mergedLayerTimes(l);
       l.text.trim().split(/\s+/).forEach((word,index)=>{
         if(spokenToken(word))choices.push({l,word,index,missing:!bounds[index],manual:!!manual[index],exact:!!clipWord&&normalizedManualWord(word)===clipWord});
       });
     }
     return choices.sort((a,b)=>Number(b.exact)-Number(a.exact)||Number(b.missing)-Number(a.missing)||Number(b.manual)-Number(a.manual));
   }
   function manualBindingConflicts(entries,index,a,b){
     return Object.entries(entries).filter(([k,v])=>{
       const j=Number(k);
       return j!==index&&Array.isArray(v)&&(j<index&&v[1]>a+1e-6||j>index&&v[0]<b-1e-6);
     }).map(([k,v])=>({index:Number(k),bounds:[...v]})).sort((x,y)=>x.index-y.index);
   }
   function prepareManualBinding(choice,selection){
     const {l,index,word}=choice;
     if(l.animation==="none"||l.text.trim().split(/\s+/)[index]!==word)throw Error("Текст або анімація змінилися; виберіть слово знову");
     if(!manualChoices(selection).some(c=>c.l===l&&c.index===index))throw Error("Кліп або текст змінився; виберіть ділянку знову");
     const scope=manualScope(l),entries={...scope.store[scope.key]};
     const a=Math.max(0,selection.start-scope.start),b=Math.min(scope.end-scope.start,selection.end-scope.start);
     const conflicts=manualBindingConflicts(entries,index,a,b);
     return {scope,entries,a,b,conflicts};
   }
   function removeConflictingManualBounds(bounds,conflicts){
     if(!bounds)return null;
     const removed=new Set(conflicts.map(c=>c.index));
     return bounds.map((v,i)=>removed.has(i)?null:v);
   }
   function applyManualWord(choice,selection,approvedConflicts=null){
     const {l,index}=choice;
     const {scope,entries,a,b,conflicts}=prepareManualBinding(choice,selection);
     // A second explicit action may remove precisely the conflicting old
     // manual marks; never silently delete other confirmed words.
     if(conflicts.length&&JSON.stringify(conflicts)!==approvedConflicts)return {conflicts};
     for(const conflict of conflicts)delete entries[conflict.index];
     // Manual binding is also an explicit opt-in to synchronization, without
     // launching ASR. A pending ASR response must respect the new manual bound.
     if(!wantsVoiceSync(l)){
       syncPrefs[voiceKey(l)]=true;try{localStorage.setItem(syncStorageKey,JSON.stringify(syncPrefs));}catch{}
       for(const [box,layer] of syncBoxes)if(layer===l)box.checked=true;
     }
     const plan=layerPlan(l),previous=cachedLayerBounds(l,plan);
     entries[index]=[a,b];saveManualScope(scope,entries);
     const clean=removeConflictingManualBounds(previous,conflicts);
     if(clean&&plan)rememberLayerBounds(l,plan,mergeManualTimes(l.text.trim().split(/\s+/),clean,manualTimes(l)));
     else if(conflicts.length){layerAlignmentMemory.delete(l);invalidateSavedLayer(l);}
     layerSyncErrors.delete(l);renderSyncProgress();redraw();
     return {applied:true,removed:conflicts};
   }
   function clearManualLayer(l){
     if(layerSyncJobs.has(l))return;
     const scope=manualScope(l);if(!scope)return;
     saveManualScope(scope,{});forgetLayerBounds(l);
     void ensureWordAlignment(l).then(()=>refreshAlignedPreview()).catch(reportSyncError);
   }
   const layerAlignmentMemory=new WeakMap(),layerSyncJobs=new Map(),layerSyncErrors=new WeakMap();
   let alignmentQueue=Promise.resolve(),syncTimer=null;
   let refreshAlignedPreview=()=>redraw();
   function renderSyncProgress(){
     for(const [box,l] of syncBoxes){
       const ui=box.syncUI;if(!ui)continue;
       const enabled=wantsVoiceSync(l),active=activeVoiceSync(l),job=layerSyncJobs.get(l);
       const running=active&&!!job,elapsed=job?.started?" · "+Math.floor((performance.now()-job.started)/1000)+" с":"";
       ui.bar.style.display=running&&job.started?"block":"none";
       ui.line.style.display=enabled?"flex":"none";
       ui.line.setAttribute("aria-busy",String(running));
       let bounds=null,manualCount=0;
       if(active&&!running){try{const cached=cachedLayerBounds(l),manual=manualTimes(l);manualCount=manual.filter(Boolean).length;if(cached||manualCount)bounds=mergedLayerTimes(l);}catch{}}
       const missing=bounds?l.text.trim().split(/\s+/).filter((_,i)=>bounds[i]===null):[];
       const count=bounds?bounds.length-missing.length:0,error=layerSyncErrors.get(l);
       ui.line.style.color=active&&error&&!running?"#b91c1c":bounds?(missing.length?"#a16207":"#16803d"):"inherit";
       ui.label.textContent=!enabled?"":!active?(l.animation==="none"?"Оберіть тип анімації":"Додайте текст"):running?(job.started?job.message+elapsed:"У черзі на аналіз цього блока"):error?"⚠ "+error:bounds?(missing.length?"⚠ Зіставлено "+count+"/"+bounds.length+" · не знайдено: "+missing.join(", "):"✓ Синхронізовано "+count+"/"+bounds.length+" слів"+syncSaveWarning):"Очікує аналізу цього блока";
       if(manualCount)ui.label.textContent+=" · вручну: "+manualCount;
       ui.retry.style.display=active&&!running&&((bounds&&missing.length)||error)?"inline-block":"none";
       ui.manual.style.display=active&&!running?"inline-block":"none";
       ui.clear.style.display=active&&!running&&manualCount?"inline-block":"none";
     }
     if(layerSyncJobs.size&&syncTimer===null)syncTimer=setInterval(()=>{if(!studio.isConnected){clearInterval(syncTimer);syncTimer=null;return;}renderSyncProgress();},250);
     if(!layerSyncJobs.size&&syncTimer!==null){clearInterval(syncTimer);syncTimer=null;}
   }
   function syncError(e){const code=e?.message||String(e);return ({word_alignment_transcript_mismatch:"Текст не збігається з вимовленими словами",word_alignment_uncertain:"Whisper не зміг надійно визначити межі слів",local_whisper_alignment_not_configured:"Локальний Whisper не налаштовано",voice_engine_busy:"Голосовий двигун зайнятий. Повторіть аналіз",word_alignment_timeout:"Перевищено час аналізу",voice_generation_failed:"Сервер не завершив аналіз голосу",local_voice_command_failed:"Помилка локального аналізу аудіо"})[code]||code;}
   function reportSyncError(e){status("Синхронізація: "+syncError(e));renderSyncProgress();}
   function wantsVoiceSync(l){return !!syncPrefs[voiceKey(l)];}
   function activeVoiceSync(l){return supportsVideo&&outputMode==="video"&&wantsVoiceSync(l)&&l.animation!=="none"&&!!l.text.trim();}
   function setVoiceSync(l,value){
     syncPrefs[voiceKey(l)]=value;try{localStorage.setItem(syncStorageKey,JSON.stringify(syncPrefs));}catch{}
     for(const [box,layer] of syncBoxes)if(layer===l)box.checked=value;
     if(value&&activeVoiceSync(l)){
       layerSyncErrors.delete(l);redraw();void ensureWordAlignment(l).then(()=>refreshAlignedPreview()).catch(reportSyncError);
     }else{renderSyncProgress();redraw();}
   }
   function syncCheckbox(l){
     const group=node("div","");group.style.cssText="margin:5px 0 10px";
     const wrap=node("label","");wrap.style.cssText="display:flex;align-items:center;gap:7px;cursor:pointer";
     const box=node("input","");box.type="checkbox";box.style.cssText="appearance:auto!important;-webkit-appearance:checkbox!important;display:inline-block!important;width:18px!important;height:18px!important;flex:0 0 18px;margin:0;cursor:pointer";
     box.checked=wantsVoiceSync(l);box.onchange=()=>setVoiceSync(l,box.checked);
     wrap.append(box,node("span","Синхронізувати анімацію з голосом (по словах)"));
     const line=node("div","");line.style.cssText="display:none;flex-direction:column;gap:5px;padding:6px 0 3px 25px;font-size:12px;overflow-wrap:anywhere";
     const label=node("span","");label.setAttribute("aria-live","polite");
     const bar=node("progress","");bar.removeAttribute("value");bar.setAttribute("aria-label","Аналіз голосової доріжки");bar.style.cssText="display:none;width:min(240px,100%);height:8px;accent-color:#9271c8";
     const retry=node("button","↻ Повторити аналіз");retry.type="button";retry.style.cssText="display:none;align-self:flex-start";
     retry.onclick=()=>{if(layerSyncJobs.has(l))return;forgetLayerBounds(l);void ensureWordAlignment(l).then(()=>refreshAlignedPreview()).catch(reportSyncError);};
     const manual=node("button","Прив’язати вручну");manual.type="button";manual.style.cssText="display:none;align-self:flex-start";
     manual.onclick=()=>{status("Правий клік по вставленому кліпу → Синхронізувати з анімацією. Для довільної ділянки: Shift + виділення.");};
     const clear=node("button","Очистити ручні прив’язки");clear.type="button";clear.style.cssText="display:none;align-self:flex-start";
     clear.onclick=()=>{try{clearManualLayer(l);}catch(e){reportSyncError(e);}};
     line.append(label,bar,retry,manual,clear);group.append(wrap,line);box.syncUI={line,label,bar,retry,manual,clear};syncBoxes.set(box,l);renderSyncProgress();return group;
   }
   function alignmentPlan(targets=null){
     const selected=(targets||layers).filter(activeVoiceSync);if(!selected.length)return null;
     const c=audioControls[0],file=c?.file.files[0];if(!file)throw Error("Додайте голосову доріжку");
     const generated=voiceMixActive&&!voiceManual;
     const spoken=selected.slice().sort((a,b)=>a.start-b.start);
     let ranges=null;
     if(generated){
       if(voiceMixSignature!==currentVoiceSignature())throw Error("Голосовий монтаж ще оновлюється");
       ranges=spoken.map(l=>{const r=voiceAlignmentRanges.find(x=>x.layerKey===voiceKey(l)&&x.asset===matchingVoice(l)?.asset_id);return r?[r.start,r.end]:null;});
       if(targets&&ranges.some(r=>!r))throw Error("Для вибраного тексту немає відповідного озвучення");
     }
     return {file,spoken,ranges,generated,signature:JSON.stringify([spoken.map(l=>[voiceKey(l),l.text,generated?timingAssetRoot(matchingVoice(l)?.asset_id):null,generated?voiceAlignmentRanges.find(r=>r.layerKey===voiceKey(l))?.geometry:null]),ranges])};
   }
   function fileBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=reject;reader.readAsDataURL(file);});}
   function ensureLayerAlignment(l){
     if(!activeVoiceSync(l))return Promise.resolve();
     if(layerSyncJobs.has(l))return layerSyncJobs.get(l).promise;
     if(layerReady(l))return Promise.resolve();
     const job={started:0,message:"Підготовка голосового блока…",promise:null};
     layerSyncJobs.set(l,job);layerSyncErrors.delete(l);
     const run=async()=>{
       if(layerSyncJobs.get(l)!==job||!studio.isConnected||!activeVoiceSync(l))return;
       const plan=alignmentPlan([l]);
       if(!plan||layerReady(l))return;
       if(plan.file.size>11000000)throw Error("Голосовий файл має бути до 11 МБ");
       job.started=performance.now()||1;renderSyncProgress();
       const data=await fileBase64(plan.file);
       if(layerSyncJobs.get(l)!==job)return;
       job.message="Аналіз голосу цього блока";renderSyncProgress();
       const submittedManual=manualTimes(l);
       const result=await api(endpoint+"/voice/timeline-word-bounds","POST",{revision:t.revision,data,texts:[l.text],ranges:plan.ranges,manual_bounds:[submittedManual]});
       if(layerSyncJobs.get(l)!==job)return;
       const bounds=result.bounds?.[0];
       if(result.bounds?.length!==1||!Array.isArray(bounds)||bounds.length!==l.text.trim().split(/\s+/).length||bounds.some(x=>x!==null&&(!Array.isArray(x)||x.length!==2||!x.every(Number.isFinite)||x[0]<0||x[1]<=x[0])))throw Error("Некоректні межі слів");
       if(!activeVoiceSync(l)||!studio.isConnected)return;
       if(!sameLayerPlan(plan,layerPlan(l)))throw Error("Голос або текст цього блока змінено; повторіть синхронізацію");
       // The user may bind a word while Whisper is running. Manual
       // timestamps always win, including when its response arrives later.
       const currentManual=manualTimes(l);
       const clean=bounds.map((v,i)=>submittedManual[i]&&!currentManual[i]?null:v);
       rememberLayerBounds(l,layerPlan(l),mergeManualTimes(l.text.trim().split(/\s+/),clean,currentManual));
     };
     job.promise=alignmentQueue.then(run).catch(e=>{if(layerSyncJobs.get(l)!==job)return;if(activeVoiceSync(l))layerSyncErrors.set(l,syncError(e));throw e;}).finally(()=>{if(layerSyncJobs.get(l)===job)layerSyncJobs.delete(l);renderSyncProgress();});
     alignmentQueue=job.promise.catch(()=>{});
     renderSyncProgress();
     return job.promise;
   }
   async function ensureWordAlignment(target=null){
     const selected=target?[target]:layers.filter(activeVoiceSync);
     const results=await Promise.allSettled(selected.map(ensureLayerAlignment));
     const failed=results.find(r=>r.status==="rejected");if(failed)throw failed.reason;
   }
   function projectWordTimes(l){
     if(!activeVoiceSync(l))return null;
     const plan=layerPlan(l);if(!plan)return [];
     const times=mergedLayerTimes(l),c=audioControls[0];if(!times||!c)return [];
     const p=trackParams(c),end=Number(duration.value);
     return times.map(bound=>{if(bound===null)return null;let [a,b]=bound;a=Math.max(a,p.start);b=Math.min(b,p.start+p.length);const x=Math.max(0,p.offset+(a-p.start)/p.rate),y=Math.min(end,p.offset+(b-p.start)/p.rate);return Number.isFinite(x)&&Number.isFinite(y)&&b>a&&y>x?[x,y]:null;});
   }
   // Visual-only recovery: an unresolved word is revealed with the next
   // confirmed word (or at the phrase end). Never write this to word_times.
   // A confirmed word clipped out of the visible track is NOT unresolved.
   function previewMissingReveal(source,project,phraseEnd){
     const result=source.map(()=>null);
     if(!project.some(Boolean))return result;
     let next=null;
     const lastEnd=Math.max(...project.filter(Boolean).map(v=>v[1]));
     const end=Number.isFinite(phraseEnd)?Math.max(lastEnd,phraseEnd):lastEnd;
     for(let i=source.length-1;i>=0;i--){
       if(project[i])next=project[i][0];
       else if(source[i]==null)result[i]=next??end;
     }
     return result;
   }
   function previewPhraseEnd(l){
     const plan=layerPlan(l),c=audioControls[0],range=plan?.ranges?.[0];
     if(!range||!c)return null;
     const p=trackParams(c),end=Math.min(range[1],p.start+p.length);
     return Math.max(0,Math.min(Number(duration.value),p.offset+(end-p.start)/p.rate));
   }
   function studioFontAscent(ctx,size){
     const m=ctx.measureText("Hg");
     return Number.isFinite(m.fontBoundingBoxAscent)&&m.fontBoundingBoxAscent>0?m.fontBoundingBoxAscent:size*.95;
   }
   function zoomScale(p){p=Math.max(0,Math.min(1,p));return p<.65?.55+.75*(p/.65):1.30-.30*((p-.65)/.35);}
   function zoomProgress(time,a,b,synced){return Math.max(0,Math.min(1,(time-a)/Math.max(synced?.24:.32,b-a)));}
   // Effect selection is presentation-only. Preview the actual cached word
   // intervals; never request alignment merely to demonstrate a new effect.
   function animationPreviewWindow(layer,times,seconds){
     if(!Number.isFinite(seconds)||seconds<=0||layer.animation==="none")return null;
     if(times!==null){
       const visible=times.filter(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)&&v[1]>v[0]);
       if(!visible.length)return null;
       const a=Math.min(...visible.map(v=>v[0])),b=Math.max(...visible.map(v=>v[1]));
       const from=Math.max(0,a-.12),until=Math.min(seconds,b+.3);
       return until>from?{from,until}:null;
     }
     const start=Math.max(0,Number(layer.start)||0),speed=Math.max(.1,Number(layer.speed)||1.2);
     const from=Math.max(0,start-.12),until=Math.min(seconds,start+speed+.5);
     return start<seconds&&until>from?{from,until}:null;
   }
   // Local voice clips, scoped to this task revision. JPEG preview uses an adjacent player.
   const voiceDefaults={similarity:2.4,speed:1,expression:0,energy:0,loudness:0,dynamics:0,emotion:"neutral",seed:42};
   const voiceRecords=new Map(), voiceSettings=new WeakMap(), voiceKeys=new WeakMap(), voiceSettingsTouched=new WeakSet(),voiceWordCounters=new Map(),contextStressPlans=new WeakMap();
   layers.forEach((l,i)=>voiceKeys.set(l,"layer-"+i));
   restoreLayout();restoreTextDrafts();layoutReady=true;
   let voiceMixActive=false, voiceLoading=false, voiceManual=false, voiceMixSignature="", voiceMixEpoch=0, voiceAlignmentRanges=[];
   // MP4 montage positions are on the project sample axis, not the
   // individual phrase WAV. Source recordings stay immutable during moves.
   const projectVoiceTimeline=supportsVideo;
   const voicePlacementKey="mp-voice-project-placement-v1:"+endpoint+":"+t.revision;
   const rawPlacement=projectVoiceTimeline?loadSyncObject(voicePlacementKey):{};
   let voicePlacement={starts:{...(rawPlacement.starts||{})},moves:{...(rawPlacement.moves||{})}};
   let voiceAppendEnd=0;
   function saveVoicePlacement(next){
     if(!projectVoiceTimeline)return;
     localStorage.setItem(voicePlacementKey,JSON.stringify(next));voicePlacement=next;
   }
   function placementSample(v){return Number.isInteger(v)&&v>=0&&v<2646000?v:null;}
   function voiceClipPlacementKey(layerKey,id){return layerKey+":"+id;}
   function displayedVoiceRange(hit,clip,displayStart){
     hit.clip=clip;hit.start=displayStart/44100;hit.end=(displayStart+clip.length)/44100;
   }
   function globalVoiceMove(start,length,delta,trackStart,trackOffset,rate,seconds){
     const left=Math.max(0,Math.ceil((trackStart-trackOffset*rate)*44100-1e-6));
     const right=Math.min(2646000,Math.floor((trackStart+(seconds-trackOffset)*rate)*44100+1e-6));
     if(right-left<length)return start;
     return Math.max(left,Math.min(right-length,Math.round(start+delta)));
   }
   let playTimelinePreview=()=>{},stopTimelinePreview=()=>{},getPlaybackCursor=()=>0;
   const voicePanel=node("div",""), voiceInfo=node("p","");
   voicePanel.style.cssText="margin:8px 0;padding:8px;border:1px solid #aab4c3;border-radius:6px";
   const fullVoiceButton=node("button","Показати всю голосову доріжку");fullVoiceButton.type="button";fullVoiceButton.hidden=true;
   fullVoiceButton.onclick=()=>void action(async()=>{
     const c=audioControls[0],file=c?.file.files[0];if(!voiceMixActive||!file)return;
     const end=(file.size-44)/88200;
     const required=voiceProjectDuration(Number(duration.value),end,0,Number(c.rate.value),Number(c.offset.value),0);
     duration.value=String(required);duration.dispatchEvent(new Event("input"));
     c.start.value="0";c.length.value=String(end);c.clampRange();saveVoiceTrack(c,"generated",end);
     fullVoiceButton.hidden=true;voiceInfo.textContent="Повна голосова доріжка · "+end.toFixed(3)+" с";redraw();
   });
   voicePanel.append(node("strong","Озвучення текстових шарів · Dasha"),voiceInfo,fullVoiceButton);
   function voiceKey(l){if(!voiceKeys.has(l))voiceKeys.set(l,"layer-"+crypto.randomUUID());return voiceKeys.get(l);}
   function voiceConfig(l){if(!voiceSettings.has(l))voiceSettings.set(l,{...voiceDefaults,...voiceRecords.get(voiceKey(l))?.settings,...savedVoiceConfigs[voiceKey(l)]});return voiceSettings.get(l);}
   function voiceUrl(m){return base+endpoint+"/voice/"+m.asset_id+"/wav?revision="+t.revision;}
   function matchingVoice(l){const m=voiceRecords.get(voiceKey(l));return m?.text===l.text?m:null;}
   function drawVoicePanel(){
     voicePanel.replaceChildren(node("strong","Озвучення текстових шарів · Dasha"),voiceInfo,fullVoiceButton);
     for(const l of layers){const m=voiceRecords.get(voiceKey(l));if(!m)continue;
       const item=node("div",l.text.slice(0,90)+(m.text!==l.text?" · текст змінено, потрібна нова генерація":""));
       if(m.text===l.text)item.append(node("small"," · У монтажі; прослуховування через таймлайн"));
       voicePanel.append(item);
     }
   }
   function voicePCM(ab){
     const d=new DataView(ab),ascii=(i,n)=>String.fromCharCode(...new Uint8Array(ab,i,n));
     if(ab.byteLength<44||ascii(0,4)!=="RIFF"||ascii(8,4)!=="WAVE")throw Error("Некоректний WAV голосу");
     let fmt=false,pcm=null;
     for(let i=12;i+8<=ab.byteLength;){
       const tag=ascii(i,4),n=d.getUint32(i+4,true),at=i+8;
       if(at+n>ab.byteLength)throw Error("Пошкоджений WAV голосу");
       if(tag==="fmt "){fmt=n>=16&&d.getUint16(at,true)===1&&d.getUint16(at+2,true)===1&&d.getUint32(at+4,true)===44100&&d.getUint16(at+12,true)===2&&d.getUint16(at+14,true)===16;}
       if(tag==="data")pcm=new Uint8Array(ab,at,n);
       i=at+n+(n%2);
     }
     if(!fmt||!pcm||!pcm.length||pcm.length%2)throw Error("Очікується mono PCM16 44100 Гц");
     return pcm;
   }
   function voiceWavBytes(pcm){
     const ab=new ArrayBuffer(44+pcm.length),d=new DataView(ab),bytes=new Uint8Array(ab);
     const str=(at,s)=>{for(let i=0;i<s.length;i++)d.setUint8(at+i,s.charCodeAt(i));};
     str(0,"RIFF");d.setUint32(4,36+pcm.length,true);str(8,"WAVE");str(12,"fmt ");d.setUint32(16,16,true);
     d.setUint16(20,1,true);d.setUint16(22,1,true);d.setUint32(24,44100,true);d.setUint32(28,88200,true);
     d.setUint16(32,2,true);d.setUint16(34,16,true);str(36,"data");d.setUint32(40,pcm.length,true);
     bytes.set(pcm,44);return ab;
   }
   function joinVoicePCM(clips,layout=null){
     let end=0;const placements=[],ranges=[],baseRanges=[],starts={},shifted=[];
     // Original phrase WAVs must never overwrite one another silently.
     // Only explicitly moved clips use the overwrite edit policy.
     const orderedClips=layout?clips.slice().sort((a,b)=>(placementSample(layout.starts[a.layerKey])??Math.round((Number(a.start)||0)*44100))-(placementSample(layout.starts[b.layerKey])??Math.round((Number(b.start)||0)*44100))):clips;
     for(const {pcm,start,asset,patch,montage,layerKey} of orderedClips){
       const requested=(layout?placementSample(layout.starts[layerKey]):null)??Math.round((Number(start)||0)*44100);
       const at=Math.max(end,requested);
       if(layout&&at>requested)shifted.push({layerKey,from:requested,to:at});
       if(at<0||at+pcm.length/2>60*44100)throw Error("Озвучення перевищує 60 секунд");
       placements.push({pcm,at,layerKey});starts[layerKey]=at;end=Math.max(end,at+pcm.length/2);
       baseRanges.push({start:at/44100,end:(at+pcm.length/2)/44100,asset,layerKey,gain_db:montage?.base_gain_db??0});
       if(montage){for(const clip of [...montage.clips].sort((a,b)=>Number(a.kind==="region")-Number(b.kind==="region")))ranges.push({start:(at+clip.position)/44100,end:(at+clip.position+clip.length)/44100,asset,layerKey,clip,layerAt:at,layerCount:pcm.length/2});}
       else if(patch?.sample_start>=0&&patch.sample_end>patch.sample_start&&patch.sample_end<=pcm.length/2)
         ranges.push({start:(at+patch.sample_start)/44100,end:(at+patch.sample_end)/44100,asset});
     }
     const moves=[];
     if(layout){
       for(const range of ranges){
         if(!range.clip||range.clip.muted)continue;
         const key=voiceClipPlacementKey(range.layerKey,range.clip.id),move=layout.moves[key];
         const target=placementSample(move?.position);
         if(target===null||target+range.clip.length>2646000)continue;
         const source=placements.find(p=>p.layerKey===range.layerKey);
         if(!source)continue;
         const from=range.clip.position,n=range.clip.length;
         if(from<0||from+n>source.pcm.length/2)continue;
         moves.push({range,target,from:source.at+from,pcm:source.pcm.slice(from*2,(from+n)*2),order:Number(move.order)||0});
         end=Math.max(end,target+n);
       }
     }
     const combined=new Uint8Array(end*2);
     for(const {pcm,at} of placements)combined.set(pcm,at*2);
     // Copy from each original source first. All vacated intervals are cut,
     // then destinations overwrite the montage in edit order (never mixed).
     for(const m of moves)combined.fill(0,m.from*2,m.from*2+m.pcm.length);
     moves.sort((a,b)=>a.order-b.order);
     for(const m of moves){
       combined.set(m.pcm,m.target*2);m.range.projectMoved=true;
       displayedVoiceRange(m.range,m.range.clip,m.target);
     }
     // Alignment cache must depend on audible placement, including moves
     // into a different phrase. Keep immutable source ranges for editing.
     const alignmentRanges=baseRanges.map(base=>{
       let start=base.start,end=base.end;
       for(const m of moves)if(m.range.layerKey===base.layerKey){start=Math.min(start,m.target/44100);end=Math.max(end,(m.target+m.pcm.length/2)/44100);}
       const relevant=moves.filter(m=>m.range.layerKey===base.layerKey||m.target/44100<end&&(m.target+m.pcm.length/2)/44100>start||m.from/44100<end&&(m.from+m.pcm.length/2)/44100>start);
       const geometry=relevant.map(m=>[m.range.layerKey,m.range.clip.id,m.from,m.target,m.pcm.length/2]).sort((a,b)=>String(a[0]+":"+a[1]).localeCompare(String(b[0]+":"+b[1])));
       return {...base,start,end,geometry:geometry.length?JSON.stringify(geometry):null};
     });
     const moved=new Set(moves.map(m=>m.range));
     const ordered=ranges.filter(r=>!moved.has(r)).concat(moves.map(m=>m.range));
     const wholeMoved=new Set(moves.filter(m=>m.range.clip.position===0&&m.range.clip.length===m.range.layerCount).map(m=>m.range.layerKey));
     const appendEnd=Math.max(0,...baseRanges.filter(r=>!wholeMoved.has(r.layerKey)).map(r=>r.end),...moves.map(m=>m.range.end));
     return {combined,end:end/44100,ranges:ordered,baseRanges,alignmentRanges,starts,appendEnd,shifted};
   }
   function voiceAppendStart(matches){
     let end=0;
     for(const {l,m} of matches){const seconds=Number(m.duration);if(!Number.isFinite(seconds)||seconds<=0)throw Error("Невідома тривалість попередньої фрази");end=Math.max(end,Math.round((Number(l.start)||0)*44100))+Math.round(seconds*44100);}
     return end/44100;
   }
   function voiceProjectDuration(previous,sourceEnd,added,rate,offset,sourceStart){
     const required=offset+Math.max(0,sourceEnd-sourceStart)/rate;
     const target=Math.max(3,previous+added/rate,required);
     if(!Number.isFinite(target)||target>60+1e-8)throw Error("Новий голос перевищує ліміт ролика 60 секунд");
     return Math.min(60,Math.ceil(target*1000-1e-7)/1000);
   }
   function currentVoiceMatches(){return layers.map(l=>({l,m:matchingVoice(l)})).filter(x=>x.m).sort((a,b)=>a.l.start-b.l.start);}
   function currentVoiceTracks(){
     // Caption editing must not silently erase the existing recording.
     // Strict text matching is still required for word alignment.
     return layers.map(l=>({l,m:voiceRecords.get(voiceKey(l))})).filter(({l,m})=>m&&cleanPromoText(m.text)===m.text.trim()&&m.text.trim()).sort((a,b)=>a.l.start-b.l.start);
   }
   function currentVoiceSignature(){return JSON.stringify(currentVoiceTracks().map(({l,m})=>[m.asset_id,l.start]));}
   function saveVoiceTrack(c,source=voiceManual?"manual":"generated",sourceDuration=null){
     if(!c?.file.files[0])return;
     const values=Object.fromEntries(["start","length","offset","rate","volume","fade_in","fade_out"].map(k=>[k,c[k].value]));
     if(!Object.values(values).every(v=>v!==""&&Number.isFinite(Number(v))))return;
     const previousDuration=Number(savedVoiceTrack.sourceDuration)||0;
     const fullDuration=sourceDuration===null?(source==="generated"?Math.max(0,(c.file.files[0].size-44)/88200):previousDuration):sourceDuration;
     savedVoiceTrack={version:1,source,values,sourceDuration:fullDuration,full:Number(values.start)===0&&Math.abs(Number(values.length)-fullDuration)<.005};
     try{localStorage.setItem(voiceTrackKey,JSON.stringify(savedVoiceTrack));}catch(e){status("Не вдалося зберегти параметри голосової доріжки: "+e.message);}
   }
   function restoreVoiceTrack(c,source,sourceDuration){
     if(savedVoiceTrack.version!==1||savedVoiceTrack.source!==source||!savedVoiceTrack.values)return false;
     for(const k of ["start","length","offset","rate","volume","fade_in","fade_out"]){
       const value=savedVoiceTrack.values?.[k];if(value===undefined||!Number.isFinite(Number(value)))continue;
       const old=c[k].value;c[k].value=String(value);if(!c[k].checkValidity())c[k].value=old;
     }
     if(savedVoiceTrack.full){c.start.value="0";c.length.value=String(Math.min(MAX_PROJECT_SECONDS,sourceDuration));}
     c.clampRange();return true;
   }
   async function refreshVoiceMix(revealClipId=null,appendKey=null,movedInterval=null,generatedKey=null){
     drawVoicePanel();
     if(outputMode!=="video"||!audioControls.length||voiceManual)return;
     const c=audioControls[0], matches=currentVoiceTracks(), signature=currentVoiceSignature();
     const epoch=++voiceMixEpoch;
     if(!matches.length){if(voiceMixActive){c.preview.pause();c.file.value="";await c.clearGenerated();voiceMixActive=false;voiceMixSignature="";}return;}
     if(voiceMixActive&&signature===voiceMixSignature&&c.file.files[0]&&!revealClipId)return;
     const clips=[];
     for(const {l,m} of matches){
       const opts={credentials:"same-origin",cache:"no-store",headers:{"X-CRM-Local-Session":"1"}};
       let res=await fetch(voiceUrl(m),opts);
       if(res.status===401){const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});if(session.ok)res=await fetch(voiceUrl(m),opts);}
       if(!res.ok)throw Error("Не вдалося завантажити голос: HTTP "+res.status);
       clips.push({pcm:voicePCM(await res.arrayBuffer()),start:l.start,asset:m.asset_id,patch:m.patch,montage:m.montage,layerKey:voiceKey(l)});
     }
     const {combined,end,ranges,baseRanges,alignmentRanges,starts,appendEnd,shifted}=joinVoicePCM(clips,projectVoiceTimeline?voicePlacement:null);
     const generatedRange=generatedKey?baseRanges.find(r=>r.layerKey===generatedKey):null;
     if(generatedRange)movedInterval=[generatedRange.start,Math.max(generatedRange.end,...baseRanges.filter(r=>shifted.some(s=>s.layerKey===r.layerKey)).map(r=>r.end))];
     const file=new File([voiceWavBytes(combined)],"Dasha_generated_voice.wav",{type:"audio/wav"});
     if(epoch!==voiceMixEpoch||voiceManual||signature!==currentVoiceSignature())return;
     const wasGenerated=voiceMixActive, previous=Object.fromEntries(["start","length","offset","rate","volume","fade_in","fade_out"].map(k=>[k,c[k].value]));
     const oldSourceDuration=wasGenerated?Math.max(0,(c.file.files[0]?.size-44)/88200):0;
     const wasFull=wasGenerated&&Number(previous.start)===0&&Math.abs(Number(previous.length)-oldSourceDuration)<.005;
     const appended=appendKey&&wasGenerated?baseRanges.find(r=>r.layerKey===appendKey):null;
     const appendedSeconds=appended?appended.end-appended.start:0;
     const restored=!wasGenerated&&savedVoiceTrack.source==="generated"&&savedVoiceTrack.values?savedVoiceTrack:null;
     const params=wasGenerated?previous:restored?.values||{};
     const rate=Number(params.rate)||1,offset=Number(params.offset)||0,sourceStart=Number(params.start)||0;
          const previousEnd=appended||wasFull||!wasGenerated&&(!restored||restored.full)?end:Math.min(end,sourceStart+Number(params.length||end));
     const nextStart=movedInterval?Math.min(sourceStart,movedInterval[0]):sourceStart;
     const nextOffset=movedInterval?Math.max(0,offset+(nextStart-sourceStart)/rate):offset;
     const visibleEnd=movedInterval?Math.max(previousEnd,movedInterval[1]):previousEnd;
     const nextDuration=voiceProjectDuration(Number(duration.value),visibleEnd,projectVoiceTimeline?0:appendedSeconds,rate,nextOffset,nextStart);
     if(nextDuration>Number(duration.value)){duration.value=String(nextDuration);duration.dispatchEvent(new Event("input"));}
     stopTimelinePreview();
     const dt=new DataTransfer();dt.items.add(file);c.file.files=dt.files;
     voiceMixActive=true;voiceMixSignature="";await c.file.onchange(undefined,true);
     if(epoch!==voiceMixEpoch||voiceManual||signature!==currentVoiceSignature())return;
     if(wasGenerated){for(const k of ["offset","rate","volume","fade_in","fade_out"])c[k].value=previous[k];c.start.value=previous.start;c.length.value=appended?String(Math.max(.1,end-Number(previous.start))):wasFull?String(end):previous.length;c.clampRange();}
     else if(!restoreVoiceTrack(c,"generated",end)){c.fade_in.value="0";c.fade_out.value="0";c.offset.value="0";c.rate.value="1";c.length.value=String(Math.min(end,60));c.clampRange();}
     if(movedInterval){c.start.value=String(nextStart);c.offset.value=String(nextOffset);c.length.value=String(Math.max(.1,visibleEnd-nextStart));c.clampRange();}
     saveVoiceTrack(c,"generated",end);
     const inserted=revealClipId?ranges.find(r=>r.clip?.source_id===revealClipId):null;
      if(revealClipId&&!inserted)throw Error("Збережений кліп не знайдено у монтажній доріжці");
      // Keep user track trim, offset and rate unchanged when inserting a word.
      const hiddenInsert=inserted&&(inserted.start<Number(c.start.value)||inserted.end>Number(c.start.value)+Number(c.length.value)||Number(c.offset.value)+(inserted.end-Number(c.start.value))/Number(c.rate.value)>Number(duration.value));
      c.setSpliceRanges(ranges,baseRanges);
     voiceAlignmentRanges=alignmentRanges;voiceAppendEnd=appendEnd;voiceMixSignature=signature;
     if(projectVoiceTimeline){
       const liveMoves=Object.fromEntries(ranges.filter(r=>r.projectMoved).map(r=>{const key=voiceClipPlacementKey(r.layerKey,r.clip.id);return [key,voicePlacement.moves[key]];}));
       try{saveVoicePlacement({starts,moves:liveMoves});}catch(e){status("Не вдалося зберегти розташування голосу: "+e.message);}
     }
     for(const change of shifted){const layer=layers.find(l=>voiceKey(l)===change.layerKey);if(layer)layer.start=change.to/44100;}
     if(shifted.length){voiceMixSignature=currentVoiceSignature();saveLayout();}
     restoreVoiceAlignment();
     voiceInfo.textContent=matches.length+" фраз · "+end.toFixed(3)+" с · один WAV · "+(ranges.length?ranges.length+" виправлених фрагментів":"без виправлених фрагментів");
     redraw();
     if(shifted.length)voiceInfo.textContent+=" · "+shifted.length+" наступних фраз зміщено лише настільки, щоб WAV не перекривали одне одного.";
     if(hiddenInsert)voiceInfo.textContent+=" · Новий кліп поза видимим діапазоном доріжки; змініть її межі за потреби.";
     if(appended)voiceInfo.textContent+=" · Додано в кінець +"+(appendedSeconds/rate).toFixed(3)+" с · ролик "+Number(duration.value).toFixed(3)+" с";
     if(matches.some(({l,m})=>m.text!==l.text))voiceInfo.textContent+=" · Збережений голос залишено; змінений текст потребує нової генерації перед експортом.";
     updateVoiceCoverage(c,end);
   }
   function voiceCoverage(end,start,length,offset,rate,seconds){
     const visibleEnd=Math.min(end,start+length,start+Math.max(0,seconds-offset)*rate);
     return {head:Math.max(0,start),tail:Math.max(0,end-visibleEnd)};
   }
   function updateVoiceCoverage(c,end){
     if(!c||!voiceMixActive||!c.file.files[0]){fullVoiceButton.hidden=true;return;}
     const result=voiceCoverage(end,Number(c.start.value),Number(c.length.value),Number(c.offset.value),Number(c.rate.value),Number(duration.value));
     fullVoiceButton.hidden=result.head<.005&&result.tail<.005;
     fullVoiceButton.title="Повний WAV: "+end.toFixed(3)+" с; обрізано на початку: "+result.head.toFixed(3)+" с; у кінці: "+result.tail.toFixed(3)+" с. Відновити весь запис без зміни швидкості та гучності.";
   }
   function wordSelection(input){
     const text=input.value,a=input.selectionStart,b=input.selectionEnd;
     if(!Number.isInteger(a)||!Number.isInteger(b)||a<0||b<a||b>text.length)return null;
     // Match the server WORD pattern and return Python code-point offsets.
     // A selection may include spaces/punctuation or only part of one word.
     // Never guess if the selection spans two distinct words.
     const tokens=Array.from(text.matchAll(/[\p{L}\p{N}]+(?:[’'\u02bc-][\p{L}\p{N}]+)*/gu));
     const hits=tokens.filter(m=>a===b?m.index<=a&&a<=m.index+m[0].length:m.index<b&&m.index+m[0].length>a);
     if(hits.length!==1)return null;
     const hit=hits[0],left=hit.index,right=left+hit[0].length;
     return {start:Array.from(text.slice(0,left)).length,end:Array.from(text.slice(0,right)).length,word:hit[0]};
   }
   function createWordSelectionKeeper(input){
     let snapshot=null;
     function capture(){
       const picked=wordSelection(input);
       snapshot=picked?{text:input.value,picked}:null;
       return picked;
     }
     function current(){
       // When focus leaves the textarea, use its last user selection.
       // Never reuse a snapshot for a changed string.
       if(snapshot&&snapshot.text===input.value)return snapshot.picked;
       return wordSelection(input);
     }
     return {capture,current,clear:()=>{snapshot=null;}};
   }
   let disposeVoiceAudition=()=>{},stopStandalonePhrase=()=>{};
   function createPhraseAudition({player,button,note,getRecord,fetchWav,isConnected,stopOthers,makeUrl,revokeUrl,watchDetach}){
     let epoch=0,controller=null,url=null,active=false,unwatch=null;
     function refresh(){
       const ready=!!getRecord()?.asset_id;
       button.dataset.mpWordTake=ready?"ready":"pending";button.disabled=busy||!ready;
       button.title=ready?"Прослухати лише WAV вибраного текстового блока":"Спочатку згенеруйте актуальний текст цього блока";
     }
     function stop(){
       ++epoch;active=false;controller?.abort();controller=null;
       unwatch?.();unwatch=null;
       player.pause();player.removeAttribute("src");player.load();
       if(url){revokeUrl(url);url=null;}
       button.textContent="▶ Прослухати фразу";note.textContent="";refresh();
     }
     async function toggle(){
       if(active){stop();return;}
       const m=getRecord();if(!m?.asset_id){refresh();note.textContent="Спочатку згенеруйте фразу для поточного тексту.";return;}
       stopOthers();
       const token=++epoch;controller=new AbortController();active=true;
       button.textContent="■ Зупинити фразу";note.textContent="Завантаження фрази…";
       unwatch=watchDetach(stop);
       try{
         const blob=await fetchWav(m,controller.signal);
         if(token!==epoch)return;
         if(!isConnected()||getRecord()?.asset_id!==m.asset_id){stop();return;}
         url=makeUrl(blob);player.src=url;
         await player.play();
         if(token!==epoch)return;
         note.textContent="Окрема фраза"+(Number.isFinite(m.duration)?" · "+m.duration.toFixed(2)+" с":"");
       }catch(e){if(token!==epoch)return;stop();note.textContent="Не вдалося прослухати фразу: "+e.message;}
     }
     player.onended=stop;
     player.onerror=()=>{if(active&&url){stop();note.textContent="Не вдалося відкрити WAV цієї фрази.";}};
     return {refresh,stop,toggle};
   }
   async function fetchPhraseWav(m,signal){
     const opts={credentials:"same-origin",cache:"no-store",headers:{"X-CRM-Local-Session":"1"},signal};
     let response=await fetch(voiceUrl(m),opts);
     if(response.status===401){
       const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"},signal});
       if(session.ok)response=await fetch(voiceUrl(m),opts);
     }
     if(!response.ok)throw Error("HTTP "+response.status);
     return response.blob();
   }
   function voiceEditor(l,input){
     // Voice is a private preview, independent of publishing/review status.
     const row=node("div",""), panel=node("div",""), msg=node("span","");
     row.style.cssText="display:flex!important;visibility:visible!important;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0";
     panel.hidden=true;panel.style.cssText="padding:8px;border:1px solid #aab4c3;margin:6px 0";
     const config=voiceConfig(l), settingsState=node("p",""), deliveryReport=node("pre","");
     deliveryReport.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;margin:6px 0";
     function appliedInfo(){
       const m=matchingVoice(l), applied=m?.settings;
       const dirty=!applied||Object.keys(voiceDefaults).some(k=>config[k]!==applied[k]);
       settingsState.textContent=dirty?"Параметри змінено. Натисніть «Застосувати й озвучити».":"Поточна фраза відповідає параметрам генерації.";
       const e=m?.engine;
       deliveryReport.textContent=e?JSON.stringify({version:e.version,model:e.model,settings:e.settings,spoken_text:e.spoken_text,phrase_phonetics:e.phrase_phonetics,automatic_ipa_uk:e.automatic_ipa_uk,contextual_ipa:e.contextual_ipa,controls:e.controls,filters:e.filters,duration:m.duration,rms:m.pcm?.rms,asset:m.asset_id},null,2):"Звіт рушія з’явиться після нової генерації.";
     }
     function touched(){voiceSettingsTouched.add(l);saveVoiceConfig(l,config);appliedInfo();}
     const generate=node("button","🔊 Генерувати фразу"), settings=node("button","⚙ Параметри"), replace=node("button","Наголос / перегенерація слова");
     generate.type=settings.type=replace.type="button";
     for(const b of [generate,settings,replace]){b.className="btn";b.style.cssText="display:inline-flex!important;visibility:visible!important;align-items:center;min-height:32px;padding:6px 10px";}
     settings.onclick=()=>{panel.hidden=!panel.hidden;};
     const sliderSync=[];
     for(const [key,label,min,max,step] of [["similarity","Схожість CFG",1.8,2.4,.1],["speed","Швидкість ×",.75,1.3,.05],["expression","Експресія",-2,2,.1],["energy","Енергійність",-1.5,1.5,.1],["loudness","Гучність (±6 дБ)",-1,1,.1],["dynamics","Компресія %",0,100,5]]){
       const wrap=node("label",label+" "), val=node("span",String(config[key])), slider=node("input","");
       slider.type="range";slider.min=min;slider.max=max;slider.step=step;slider.value=config[key];slider.oninput=()=>{config[key]=Number(slider.value);val.textContent=slider.value;touched();};sliderSync.push(()=>{slider.value=config[key];val.textContent=String(config[key]);});
       wrap.style.cssText="display:flex;align-items:center;gap:8px;margin:6px 0";wrap.append(slider,val);panel.append(wrap);
     }
     const emotion=node("select","");for(const [v,label] of [["neutral","Природна"],["serene","Спокійна"]]){const opt=node("option",label);opt.value=v;emotion.append(opt);}
     emotion.value=config.emotion;emotion.onchange=()=>{config.emotion=emotion.value;touched();};panel.append(node("span","Емоція "),emotion);
     const generalSeed=node("input",""),applySettings=node("button","🔊 Застосувати й озвучити"),resetSettings=node("button","Скинути параметри");
     generalSeed.type="number";generalSeed.min="0";generalSeed.max="2147483647";generalSeed.step="1";generalSeed.value=String(config.seed);
     generalSeed.oninput=()=>{if(generalSeed.value!==""&&generalSeed.checkValidity()){config.seed=Number(generalSeed.value);touched();}};
     applySettings.type=resetSettings.type="button";
     resetSettings.onclick=()=>{Object.assign(config,voiceDefaults);sliderSync.forEach(f=>f());emotion.value=config.emotion;generalSeed.value=String(config.seed);touched();};
     const generalSeedLabel=node("label","Seed ");generalSeedLabel.append(generalSeed);
     const reportDetails=node("details","");reportDetails.append(node("summary","Що отримав голосовий рушій"),deliveryReport);
     panel.append(generalSeedLabel,applySettings,resetSettings,settingsState,reportDetails);
     appliedInfo();
     let selection=null,stressVowel=null,requestEpoch=0;
     const selectionKeeper=createWordSelectionKeeper(input);
     for(const event of ["select","pointerup","keyup","focus"])input.addEventListener(event,()=>selectionKeeper.capture());
     input.addEventListener("selectionchange",()=>{if(document.activeElement===input)selectionKeeper.capture();});
     input.addEventListener("input",()=>selectionKeeper.clear());
     // Capture before the button moves focus away from the textarea.
     replace.addEventListener("pointerdown",e=>{if(e.button!==0)return;if(document.activeElement===input)selectionKeeper.capture();e.preventDefault();});
     replace.title="Виділіть одне слово або поставте курсор всередині нього";
      const takeCounter=voiceWordCounters.get(voiceKey(l))||{seed:Number(config.seed??42),count:0};voiceWordCounters.set(voiceKey(l),takeCounter);
     const wordState={originalAssetId:null,take:null};
     const contextPanel=node("div",""),contextList=node("div",""),contextRun=node("button","🔊 Генерувати фразу з IPA-UK"),contextNote=node("p","");
     contextPanel.style.cssText="margin:8px 0;padding:8px;border:1px solid #aab4c3;border-radius:6px";
     contextRun.type="button";
     const storedContext=matchingVoice(l)?.pronunciations?.filter(r=>Number.isInteger(r.ipa_uk_vowel)).map(r=>({start:r.start,end:r.end,vowel:r.ipa_uk_vowel,method:"acoustic"}))||[];
     let contextPlan=contextStressPlans.get(l);
     if(!contextPlan||contextPlan.text!==input.value){contextPlan={text:input.value,items:storedContext};contextStressPlans.set(l,contextPlan);}
     function drawContextPlan(){
       contextList.replaceChildren();
       for(const entry of contextPlan.items){
         const word=input.value.slice(entry.start,entry.end),marked=word.slice(0,entry.vowel+1)+"\u0301"+word.slice(entry.vowel+1);
         const line=node("div",""),remove=node("button","×");remove.type="button";remove.title="Прибрати "+word;
         remove.onclick=()=>{contextPlan.items=contextPlan.items.filter(x=>x!==entry);drawContextPlan();};
         line.style.cssText="display:flex;align-items:center;gap:8px";line.append(node("strong",marked),remove);contextList.append(line);
       }
       contextNote.textContent=contextPlan.items.length?"Вибрано "+contextPlan.items.length+" / 3. Решта слів залишиться кирилицею.":"Виберіть проблемне слово в тексті, голосну і натисніть «Додати наголос до фрази».";
       contextRun.dataset.mpWordTake=contextPlan.items.length?"ready":"pending";contextRun.disabled=busy||!contextPlan.items.length;
     }
     contextPanel.append(node("strong","Ручні винятки IPA-UK (необов’язково)"),contextNote,contextList);
     drawContextPlan();
     const takeHistory=[];
     function stopAudition(){stopStandalonePhrase();stopTimelinePreview();}
     disposeVoiceAudition=stopAudition;
     const toolbarAudition=node("div",""),phraseListen=node("button","▶ Прослухати монтаж"),phraseNote=node("span","");
     const singleListen=node("button","▶ Прослухати фразу"),singleNote=node("span",""),singlePlayer=node("audio","");
     toolbarAudition.style.cssText="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0";
     singlePlayer.hidden=true;singlePlayer.preload="none";singlePlayer.style.cssText="display:none!important";
     singleListen.type=phraseListen.type="button";singleNote.setAttribute("role","status");
     const singleAudition=createPhraseAudition({
       player:singlePlayer,button:singleListen,note:singleNote,
       getRecord:()=>matchingVoice(l),fetchWav:fetchPhraseWav,isConnected:()=>singleListen.isConnected,
       stopOthers:()=>{stopTimelinePreview();dubPlayer.pause();},
       makeUrl:blob=>URL.createObjectURL(blob),revokeUrl:url=>URL.revokeObjectURL(url),
       watchDetach:stop=>{const observer=new MutationObserver(()=>{if(!singleListen.isConnected)stop();});observer.observe(document.body,{childList:true,subtree:true});return ()=>observer.disconnect();}
     });
     stopStandalonePhrase=singleAudition.stop;
     singleAudition.refresh();singleListen.onclick=()=>void singleAudition.toggle();
     input.addEventListener("input",()=>{singleAudition.stop();singleAudition.refresh();});
     phraseListen.onclick=()=>{singleAudition.stop();dubPlayer.pause();void playTimelinePreview(null,getPlaybackCursor(),phraseNote);};
     toolbarAudition.append(singleListen,singleNote,phraseListen,phraseNote,singlePlayer);
     panel.append(node("p","Звичайна кирилична генерація. IPA-UK застосовується лише до явно вибраних слів; автоматичну масову конвертацію вимкнено через погіршення звучання."));
     const useSaved=node("input","");useSaved.type="checkbox";useSaved.checked=savedWordOptions[voiceKey(l)]?.useSaved===true;useSaved.onchange=()=>saveWordOptions(l,{useSaved:useSaved.checked});
     const useSavedLabel=node("label"," Експериментально застосувати збережені підказки вимови (IPA може змінити мову)");useSavedLabel.prepend(useSaved);panel.append(useSavedLabel);
     const phonetics=node("div","");phonetics.hidden=true;phonetics.style.cssText="margin:8px 0;padding:10px;border:1px solid #aab4c3;border-radius:6px";
     const wordLabel=node("strong",""),mode=node("select",""),pron=node("input",""),help=node("p","");
     for(const [v,label] of [["stress","Вибір наголошеної голосної"],["natural","Новий природний дубль"],["text","Ручна вимова"],["ipa","IPA (без знаків наголосу)"]]){const opt=node("option",label);opt.value=v;mode.append(opt);}
     pron.type="text";pron.maxLength=100;pron.hidden=true;pron.style.width="100%";
     const stressPanel=node("div",""),vowels=node("div",""),stressPreview=node("strong",""),method=node("select",""),takeLabel=node("span","");
     stressPanel.style.cssText="margin:8px 0;padding:8px;border:1px solid #aab4c3;border-radius:6px";
     vowels.style.cssText="display:flex;gap:4px;flex-wrap:wrap;margin:8px 0";
     for(const [v,label] of [["original","Оригінальний голос · акустичний наголос"],["acoustic","IPA-UK · аналіз + природний голос"],["acute","Знак наголосу (текстова підказка)"]]){const opt=node("option",label);opt.value=v;method.append(opt);}
     const isVowel=c=>/[аеєиіїоуюя]/iu.test(c);
     function stressValue(){
       if(!selection||stressVowel===null)return "";
       const chars=Array.from(selection.word),i=stressVowel;
       chars[i]+="\u0301";
       return chars.join("");
     }
     function drawVowels(){
       vowels.replaceChildren();
       if(!selection)return;
       Array.from(selection.word).forEach((c,i)=>{
         if(!isVowel(c)){const span=node("span",c);span.style.cssText="padding:8px 4px;align-self:center";vowels.append(span);return;}
         const b=node("button",c+(stressVowel===i?"́":""));b.type="button";b.setAttribute("aria-pressed",String(stressVowel===i));
         b.title="Поставити наголос на "+c;
         b.style.cssText="min-width:36px;padding:8px;border:1px solid #8997aa;border-radius:5px;"+(stressVowel===i?"background:#23563d;color:white;font-weight:bold;":"");
         b.onclick=()=>{stressVowel=i;resetCandidate();drawVowels();};vowels.append(b);
       });
       vowelDurationTitle.textContent="Тривалість вибраної голосної"+(stressVowel===null?"":" «"+Array.from(selection.word)[stressVowel]+"»");
       stressPreview.textContent=method.value==="original"?(stressVowel===null?"Виберіть голосну":"Оригінальний голос: "+stressValue()):method.value==="acoustic"?(stressVowel===null?"Виберіть голосну":"Озвучення: "+stressValue()+" · IPA-UK"):"Підказка моделі: "+(stressValue()||"виберіть голосну");
     }
     const seedRow=node("div","");takeLabel.textContent="Дубль № "+takeCounter.count;seedRow.append(takeLabel);
     const historySelect=node("select","");historySelect.hidden=true;historySelect.title="Вибрати попередній дубль цього слова";
     stressPanel.append(node("p","Натисніть голосну, на яку падає наголос"),vowels,stressPreview,node("p","Спосіб передачі наголосу"),method,seedRow);
     method.onchange=()=>{resetCandidate();drawVowels();syncStressMode();};
     mode.onchange=()=>{
       pron.hidden=!["text","ipa"].includes(mode.value);stressPanel.hidden=mode.value!=="stress";
       help.textContent=mode.value==="stress"?"Українська фонетика подається до моделі EDIT; текстова підказка працює через звичайний TTS.":mode.value==="ipa"?"IPA не гарантує наголосу.":mode.value==="text"?"Введіть бажаний варіант вимови.":"Кожен природний дубль отримує новий seed.";
       resetCandidate();drawVowels();syncStressMode();
     };
     pron.addEventListener("input",()=>resetCandidate());
     const tryWord=node("button","▶ Створити дубль слова"),fullPhrase=node("button","🔊 Згенерувати всю фразу з наголосом"),remember=node("input",""),rememberLabel=node("label"," Запам’ятати підтверджену вимову для цієї фрази");
     remember.type="checkbox";rememberLabel.prepend(remember);tryWord.type=fullPhrase.type="button";
     const candidateInfo=node("p",""),trace=node("pre",""),wordPanel=node("div",""),insertStatus=node("p","");
     wordPanel.hidden=false;
     const dubPlayer=node("audio",""),dubInfo=node("span","");
     dubPlayer.hidden=true;dubPlayer.controls=false;dubPlayer.preload="metadata";dubPlayer.style.cssText="display:none!important";
     const dubListen=node("button","▶ Прослухати дубль"),insert=node("button","➕ Вставити у проєкт"),wordActions=node("div","");
     dubListen.type=insert.type="button";
      wordActions.style.cssText="display:flex!important;visibility:visible!important;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0";
      for(const b of [tryWord,dubListen,insert]){b.dataset.mpLocalVoice="1";b.hidden=false;b.style.cssText="display:inline-flex!important;visibility:visible!important;align-items:center;white-space:normal;min-height:32px";}
      function wordTakeCapabilities(take){
        const scope=take?.patch?.take_scope;
        return {listen:!!take?.asset_id&&["word","context_preview"].includes(scope),insert:!!take?.asset_id&&scope==="word"};
      }
      function syncWordActions(){
        const capabilities=wordTakeCapabilities(wordState.take);
        for(const [b,ready] of [[dubListen,capabilities.listen],[insert,capabilities.insert]]){
          b.dataset.mpWordTake=ready?"ready":"pending";b.disabled=busy||!ready;
        }
        dubListen.textContent=wordState.take?.patch?.take_scope==="context_preview"?"▶ Прослухати дубль (контекст)":"▶ Прослухати дубль";
        insert.title=capabilities.listen&&!capabilities.insert?"Не підтверджено межі окремого слова: контекст не можна вставити":"Вставити окреме слово у проєкт";
      }
      wordActions.append(tryWord,dubListen,insert);
      syncWordActions();
     dubListen.onclick=()=>{if(!wordState.take){insertStatus.textContent="Спочатку згенеруйте слово. Дубль поки відсутній.";return;}stopAudition();if(!dubPlayer.paused){dubPlayer.pause();return;}if(dubPlayer.ended)dubPlayer.currentTime=0;void dubPlayer.play().catch(e=>candidateInfo.textContent=e.message);};
     
     const acousticValues={duration_factor:1,gain_db:0,pitch_semitones:0,vowel_duration_factor:1};
     for(const [key,min,max] of [["duration_factor",.65,1.8],["gain_db",-6,6],["pitch_semitones",-3,3],["vowel_duration_factor",.65,1.8]]){const value=savedWordOptions[voiceKey(l)]?.[key];if(Number.isFinite(value)&&value>=min&&value<=max)acousticValues[key]=value;}
     const acousticControls=node("div",""),acousticNote=node("p",""),vowelDurationTitle=node("strong","Тривалість вибраної голосної");
     acousticControls.style.cssText="padding:8px;margin:8px 0;border:1px solid #aab4c3;border-radius:6px;max-width:760px";
     function acousticSlider(key,label,min,max,step,suffix){
       const wrap=node("label",label+" "),slider=node("input",""),value=node("span","");
       slider.type="range";slider.min=min;slider.max=max;slider.step=step;slider.value=acousticValues[key];
       const update=()=>{acousticValues[key]=Number(slider.value);value.textContent=(key.endsWith("duration_factor")?Math.round(acousticValues[key]*100):acousticValues[key])+suffix;};
       slider.oninput=()=>{update();saveWordOptions(l,acousticValues);resetCandidate();acousticNote.textContent="Параметри змінено. Згенеруйте новий дубль для застосування.";};update();
       slider.style.cssText="flex:1;min-width:80px;width:auto!important;max-width:400px";value.style.cssText="min-width:78px;text-align:right;font-variant-numeric:tabular-nums";
       wrap.style.cssText="display:flex;gap:8px;align-items:center;margin:5px 0;flex-wrap:wrap";wrap.append(slider,value);return wrap;
     }
     acousticControls.append(node("strong","Обробка всього дубля слова"),acousticSlider("duration_factor","Тривалість слова",.65,1.8,.05,"%"),acousticSlider("gain_db","Гучність слова",-6,6,.5," дБ"),acousticSlider("pitch_semitones","Висота тону слова",-3,3,.25," півт."),vowelDurationTitle,acousticSlider("vowel_duration_factor","Протяжність голосної",.65,1.8,.05,"%"),acousticNote);
     stressPanel.insertBefore(acousticControls,seedRow);
     wordPanel.append(historySelect,dubInfo,insertStatus);
     function syncStressMode(){
       const acoustic=mode.value==="stress"&&["original","acoustic"].includes(method.value);
       fullPhrase.hidden=true;remember.disabled=false;acousticControls.hidden=!acoustic;seedRow.hidden=false;
       tryWord.textContent=mode.value==="stress"&&method.value==="original"?"▶ Виправити оригінал":"▶ Згенерувати слово";
       if(mode.value==="stress"&&method.value==="original"){help.textContent="Обробляється вже записане слово без TTS: голос не синтезується повторно. Використовуються збережені межі слова; якщо їх немає, шукається вибране слово в записі. При 100% тривалість підтвердженого кліпу зберігається.";}else if(acoustic){help.textContent="IPA-UK аналізує вимову. Звичайна модель озвучує лише вибране слово, а наголос коригується акустично. EDIT не використовується.";}
       else if(mode.value==="stress")help.textContent="Знак наголосу — текстова підказка; модель може її ігнорувати.";
     }
     trace.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px";
     const traceDetails=node("details","");traceDetails.append(node("summary","Технічна діагностика (JSON)"),trace);
     phonetics.append(wordLabel,mode,pron,stressPanel,help,wordActions,candidateInfo,wordPanel,rememberLabel,traceDetails);
     function resetCandidate(){
       stopAudition();++requestEpoch;dubPlayer.pause();dubPlayer.removeAttribute("src");dubPlayer.load();
       Object.assign(wordState,{originalAssetId:null,take:null});syncWordActions();
       wordPanel.hidden=false;dubPlayer.hidden=true;traceDetails.open=false;acousticNote.textContent="";
       syncTakeHistory();
       insertStatus.textContent=candidateInfo.textContent=trace.textContent=dubInfo.textContent="";
     }
     disposeVoiceAudition=()=>resetCandidate();
     function matchingTakes(){const old=matchingVoice(l);return selection&&old?takeHistory.filter(x=>x.old===old.asset_id&&x.take.patch?.start===selection.start&&x.take.patch?.end===selection.end):[];}
     function syncTakeHistory(){const items=matchingTakes();historySelect.replaceChildren();const blank=node("option","Попередні дублі");blank.value="";historySelect.append(blank);for(const x of items){const opt=node("option","Дубль № "+x.number+" · "+(x.take.engine?.native_phonetics?.ipa||x.take.patch?.source_word||"")+(x.take.patch?.take_scope==="context_preview"?" · контекст":"")+" · "+x.take.duration.toFixed(2)+" с");opt.value=x.take.asset_id;historySelect.append(opt);}historySelect.hidden=!items.length;historySelect.value=wordState.take?.asset_id||"";}
     historySelect.onchange=()=>{const x=matchingTakes().find(x=>x.take.asset_id===historySelect.value);if(x){dubPlayer.pause();showCandidate(x.take,matchingVoice(l));}};
     function showCandidate(m,old){
       const engine=m.engine||{},p=m.patch||{};
       trace.textContent=JSON.stringify({version:engine.version,text_sent_to_model:engine.spoken_text,scope:p.take_scope,word_effects:engine.word_effects,word_effect_filters:engine.word_effect_filters,vowel_duration:engine.vowel_duration,vowel_duration_warning:engine.vowel_duration_warning,native_phonetics:engine.native_phonetics,word_decode:engine.word_decode,word_cleanup:engine.word_cleanup,seed:engine.settings?.seed??p.settings?.seed,insert_bounds:engine.insert_bounds,insert_bounds_error:engine.insert_bounds_error,asset:m.asset_id,duration:m.duration},null,2);
       if(p.kind!=="take"||!["word","context_preview"].includes(p.take_scope)||engine.scope!==p.take_scope)throw Error("Сервер не повернув придатний аудіодубль");
       wordState.originalAssetId=old.asset_id;wordState.take=m;syncWordActions();syncTakeHistory();dubPlayer.src=voiceUrl(m);
       dubInfo.textContent=" · "+m.duration.toFixed(3)+" с";wordPanel.hidden=false;
       if(p.take_scope==="context_preview"){candidateInfo.textContent="Дубль згенеровано. Не вдалося точно відокремити потрібне слово. Можна прослухати весь короткий контекст, але не вставити його у проєкт. Оригінал не змінено; повзунки до цього дубля не застосовано. "+(engine.word_cleanup?.reason==="word_generation_no_eos"?"Генерація не підтвердила завершення.":"Whisper не підтвердив межі слова.");insertStatus.textContent="";return;}
       const warning=engine.vowel_duration_warning,native=engine.native_phonetics;
       candidateInfo.textContent=warning?"Дубль готовий, але акустичну корекцію голосної «"+warning.letter+"» НЕ виконано. "+(warning.code==="vowel_alignment_uncertain"?"Не вдалося надійно визначити межі голосної.":"Помилка акустичної обробки: "+warning.code+".")+" Можна прослухати та вставити фонетично згенерований дубль.":"Окремий дубль готовий. "+(engine.vowel_duration?"Голосна «"+engine.vowel_duration.letter+"»: "+Math.round(engine.vowel_duration.actual_duration_factor*100)+"%. ":"")+(native?"IPA: "+native.ipa+" · перевірте наголос на слух. ":"")+"Прослухайте та вставте у проєкт.";
       const cleanup=engine.word_cleanup;
       if(engine.source==="original_pcm")candidateInfo.textContent=engine.acoustic_stress?.applied?"Оригінальний голос · акустичне виправлення без синтезу. Прослухайте результат перед вставкою.":"Оригінальне слово доступне для прослуховування; межі голосної не вдалося визначити, наголос не змінено.";
       if(engine.word_effect_warning)candidateInfo.textContent+=" · Не всі акустичні параметри застосовано: "+engine.word_effect_warning;
       if(cleanup?.requires_confirmation)candidateInfo.textContent+=" · Перед вставкою потрібне підтвердження на слух.";
       if(engine.source==="isolated_tts")candidateInfo.textContent+=" · Моделі передано лише вибране слово.";
       if(native?.analysis_only)candidateInfo.textContent+=" · IPA-UK лише аналіз; озвучення звичайною моделлю."+(native.analysis_error?" Фонетичний аналіз недоступний: "+native.analysis_error:engine.acoustic_stress?.applied?" Наголос акустично скориговано.":"");
       if(engine.acoustic_stress?.applied===false)candidateInfo.textContent+=" · Корекцію наголосу не виконано: "+engine.acoustic_stress.code+".";
       if(cleanup?.status==="verified_context")candidateInfo.textContent+=" · Слово вирізано з перевіреного контексту.";
       if(cleanup?.status==="trimmed")candidateInfo.textContent+=" Зайвий хвіст обрізано за розпізнаним словом: "+cleanup.removed_seconds.toFixed(2)+" с.";
       if(cleanup?.status==="unverified")candidateInfo.textContent+=" Не вдалося підтвердити чистоту слова ("+cleanup.reason+"). Прослухайте перед вставкою.";
       if(engine.word_decode?.complete===false&&cleanup?.status!=="trimmed"&&cleanup?.status!=="verified")candidateInfo.textContent+=" EOS не підтверджено; можливий обрізаний кінець або зайвий звук.";
       if(engine.word_effect_filters?.some(f=>f.startsWith("asetrate=")))candidateInfo.textContent+=" Тон змінено резервним FFmpeg DSP (можлива зміна формант).";
       insertStatus.textContent="";
     }
     insert.onclick=()=>void action(async()=>{
       try{
         const old=matchingVoice(l),take=wordState.take;
         if(!old||!take||wordState.originalAssetId!==old.asset_id||!selection||input.value!==old.text)throw Error("Спочатку створіть актуальний дубль слова.");
         if(!wordTakeCapabilities(take).insert)throw Error("Контекстний дубль доступний лише для прослуховування.");
         if(!audioControls.length)throw Error("Для цього матеріалу монтажна доріжка недоступна.");
          if(voiceManual)throw Error("Для заміни слова спочатку виберіть згенеровану голосову доріжку.");
         dubPlayer.pause();stopAudition();insertStatus.textContent="Вставляємо аудіокліп за семпловими координатами…";
         const needsReview=!!take.engine?.word_cleanup?.requires_confirmation;
         if(needsReview&&!window.confirm("Автоматична перевірка не підтвердила дубль. Ви прослухали його та підтверджуєте, що він містить лише потрібне слово, без сторонніх звуків?")){insertStatus.textContent="Вставку скасовано. Оригінал не змінено.";return;}
         const m=await api(endpoint+"/voice/timeline-insert-auto","POST",{revision:t.revision,layer_key:voiceKey(l),asset_id:old.asset_id,take_id:take.asset_id,remember:remember.checked,confirm_unverified:needsReview});
         const inserted=m.montage?.clips?.find(c=>c.source_id===take.asset_id&&c.cut_follows_clip);
         if(!inserted)throw Error("Бекенд прямого монтажу не підтвердив кліп");
         carryEditedVoiceTiming(old,m);
         voiceRecords.set(voiceKey(l),m);voiceManual=false;voiceMixSignature="";
         resetCandidate();appliedInfo();
         try{await refreshVoiceMix(take.asset_id);if(voiceManual||voiceMixSignature!==currentVoiceSignature()||!audioControls[0].file.files[0])throw Error("Монтажний WAV ще не оновлено");}
         catch(e){candidateInfo.textContent="Кліп збережено, але preview не оновлено: "+e.message;insertStatus.textContent="Оновіть сторінку, щоб відновити збережений кліп.";status(candidateInfo.textContent);return;}
         candidateInfo.textContent=inserted.placement?.estimated?"Жовтий кліп вставлено в оцінену позицію ("+(inserted.position/44100).toFixed(3)+" с). Перевірте на слух і перетягніть за потреби.":"Жовтий кліп замінив аудіо на своїй ділянці без зміни початкової позиції.";if(inserted.placement?.extended_samples>0)candidateInfo.textContent+=" · Кінець фрази подовжено на "+(inserted.placement.extended_samples/44100).toFixed(3)+" с; перевірте положення наступних фраз.";status(candidateInfo.textContent);
       }catch(e){
         const errors={local_whisper_alignment_not_configured:"Whisper не налаштовано на Mac",word_alignment_transcript_mismatch:"Текст і розпізнаний запис не збігаються",word_acoustic_alignment_uncertain:"Акустичний збіг слова неоднозначний. Згенеруйте інший дубль.",acoustic_audio_too_short:"Аудіо занадто коротке для акустичного зіставлення.",word_alignment_uncertain:"Не вдалося надійно визначити слово",word_alignment_timeout:"Whisper не завершив аналіз",word_clip_outside_timeline:"Некоректна початкова позиція або тривалість дубля (допустимо 0.045–5 с). Перевірте межі слова.",word_clip_project_limit:"Дубль перевищує максимальну тривалість фрази 60 секунд.",word_clip_no_free_interval:"Немає вільного місця для всього дубля без перекриття інших кліпів. Скоротіть дубль.",word_region_overlap:"Слово перекрите монтажною ділянкою. Для заміни використайте режим «Оригінальний голос» із тривалістю 100%.",word_region_requires_fixed_duration:"Для безпечної заміни всередині монтажної ділянки потрібна початкова тривалість слова (100%) і незмінна позиція.",word_original_bounds_overlap:"Слово перетинає інше слово або вирізану ділянку.",clip_source_out_of_range:"Довжина кліпу перевищує фактичний WAV.",voice_clips_overlap:"Дубль перекриває інший кліп. Скоротіть його тривалість.",voice_cuts_overlap:"Дубль перекриває інший виправлений фрагмент.",local_voice_command_failed:"Помилка локального Whisper. Перевірте журнал сервера."};
         insertStatus.textContent="Вставка не завершена: "+(errors[e.message]||e.message)+" ["+e.message+"]";console.error("ZONOS3 timeline insert",e);throw e;
       }
     },insert,true);
     function openPhonetics(picked){
       if(!picked){msg.textContent=" Виділіть одне слово або поставте курсор всередині нього (не кілька слів).";return;}
       if(Array.from(input.value).slice(picked.start,picked.end).join("")!==picked.word){msg.textContent=" Текст змінився. Виберіть слово повторно.";return;}
       selection=picked;resetCandidate();phonetics.hidden=false;wordLabel.textContent="Вимова: "+picked.word;
       msg.textContent=" Вибрано слово: «"+picked.word+"»";
       const chars=Array.from(input.value),left=chars.slice(0,picked.start).join("").length,right=chars.slice(0,picked.end).join("").length;
       input.setSelectionRange(left,right);selectionKeeper.capture();
       const rule=matchingVoice(l)?.pronunciations?.find(r=>r.start===picked.start&&r.end===picked.end);
       mode.value=rule?.stress?"stress":rule?.pronunciation?.mode||"stress";pron.value=rule?.pronunciation?.value||picked.word;remember.checked=false;
       const queued=contextPlan.items.find(x=>x.start===picked.start&&x.end===picked.end);
       if(queued||Number.isInteger(rule?.ipa_uk_vowel))mode.value="stress";
       const vowelIndices=Array.from(picked.word).map((ch,i)=>isVowel(ch)?i:-1).filter(i=>i>=0);
       stressVowel=queued?.vowel??rule?.ipa_uk_vowel??rule?.stress?.vowel??(vowelIndices.length===1?vowelIndices[0]:null);method.value=rule?.stress?.method==="acute"?"acute":"original";if(!vowelIndices.length&&mode.value==="stress")mode.value="natural";mode.onchange();
     }
     input.addEventListener("input",()=>{selection=null;phonetics.hidden=true;resetCandidate();contextPlan={text:input.value,items:[]};contextStressPlans.set(l,contextPlan);drawContextPlan();});
     mode.onchange();
     const execute=async(edit,wholeStress=false,generateAcoustic=false,phrasePhonetics=false,contextual=false)=>{
       if(voiceLoading)throw Error("Голосовий редактор зайнятий попередньою операцією.");
       stopStandalonePhrase();
       const text=input.value;
       if(!edit&&(!generalSeed.checkValidity()||generalSeed.value===""))throw Error("Некоректний seed");
       if(!text.trim())throw Error("Немає тексту для озвучення");
       // Identical text is another take of the existing phrase, not a new
       // montage item. This also handles generation from another text layer.
       const duplicate=!edit&&projectVoiceTimeline?currentVoiceMatches().find(x=>x.l!==l&&x.m.text===text):null;
       const targetLayer=duplicate?.l||l,key=voiceKey(targetLayer), old=matchingVoice(targetLayer), existing=voiceRecords.get(key);
       const prior=currentVoiceTracks().filter(x=>x.l!==targetLayer);
       const appendPhrase=!edit&&!existing&&prior.length>0;
       const previousStart=projectVoiceTimeline?placementSample(voicePlacement.starts[key]):null;
       const wholeMove=projectVoiceTimeline&&existing?.montage?.clips?.find(clip=>!clip.muted&&clip.position===0&&clip.length===Math.round(existing.duration*44100)&&placementSample(voicePlacement.moves[voiceClipPlacementKey(key,clip.id)]?.position)!==null);
       const replacementStart=wholeMove?voicePlacement.moves[voiceClipPlacementKey(key,wholeMove.id)].position/44100:previousStart===null?targetLayer.start:previousStart/44100;
       const autoStart=appendPhrase?(projectVoiceTimeline?Math.max(voiceAppendEnd,0):Math.max(voiceAppendStart(prior),...voiceAlignmentRanges.map(r=>r.end))):replacementStart;
       if(appendPhrase&&autoStart>=60)throw Error("Голосова доріжка вже досягла 60 секунд");
       const inheritSync=appendPhrase&&prior.some(x=>activeVoiceSync(x.l))&&l.animation!=="none";
       const body={revision:t.revision,layer_key:key,text,layer:{...targetLayer,start:autoStart},settings:{...config},use_saved_pronunciations:useSaved.checked,phrase_phonetics:!edit&&phrasePhonetics,auto_ipa_uk:false};
       if(!edit&&contextPlan.text===text&&contextPlan.items.length){body.phrase_stress_overrides=contextPlan.items.map(x=>({...x}));}
       if(contextual&&!body.phrase_stress_overrides?.length)throw Error("Виберіть проблемні слова для IPA-UK");
       if((edit||wholeStress)&&mode.value==="stress"){
         if(!selection||stressVowel===null)throw Error("Виберіть наголошену голосну");
         body.stress_override={start:selection.start,end:selection.end,vowel:stressVowel,method:method.value==="original"?"acoustic":method.value};
       }
       if(wholeStress){if(mode.value!=="stress"||!selection||method.value!=="acute")throw Error("Акустична корекція виконується лише для слова");
         // Whole-phrase stress runs do not silently reuse other experimental rules.
         body.use_saved_pronunciations=false;
         body.remember_stress=remember.checked;
       }
       if(edit){if(!old||!selection||l.text!==text)throw Error("Спочатку згенеруйте фразу й виділіть одне слово");
         body.asset_id=old.asset_id;body.start=selection.start;body.end=selection.end;
         body.preview_only=true;
         if(mode.value==="stress"&&["original","acoustic"].includes(method.value)){body.generate_acoustic_take=true;body.original_pcm_take=method.value==="original";const {vowel_duration_factor,...wordEffects}=acousticValues;body.word_effects=wordEffects;body.vowel_duration_factor=vowel_duration_factor;}
         const cacheKey=JSON.stringify([voiceKey(l),old.asset_id,text]);
         const tokens=Array.from(text.matchAll(/\S+/gu));
         const index=tokens.findIndex(m=>Array.from(text.slice(0,m.index)).length<=selection.start&&Array.from(text.slice(0,m.index+m[0].length)).length>=selection.end);
         const entry=savedAutoSync[cacheKey],manual=manualSync[cacheKey]||{};
         const auto=entry&&Math.abs(entry.length-old.duration)<.001&&entry.manual===manualFingerprint({store:manualSync,key:cacheKey})?entry.bounds?.[index]:null;
         const bound=index>=0?(manual[index]||auto):null;
         if(Array.isArray(bound)&&bound.length===2&&bound.every(Number.isFinite)&&0<=bound[0]&&bound[1]>bound[0]&&bound[1]<=old.duration+.001)body.original_word_bounds=[bound[0],Math.min(old.duration,bound[1])];
         body.use_saved_pronunciations=false;
         if(["text","ipa"].includes(mode.value)){if(!pron.value.trim())throw Error("Введіть вимову");if(/\s/u.test(pron.value.trim()))throw Error("Введіть вимову лише одного слова без пробілів");body.pronunciation={mode:mode.value,value:pron.value.trim()};}
         takeCounter.seed=(takeCounter.seed+1)%2147483648;takeCounter.count++;body.settings.seed=takeCounter.seed;takeLabel.textContent="Дубль № "+takeCounter.count;
         resetCandidate();candidateInfo.textContent="Генеруємо лише слово «"+selection.word+"» · дубль № "+takeCounter.count+"…";
       }
       if(!edit && audioControls[0]?.file.files[0]&&!voiceMixActive&&!window.confirm("Замінити завантажену голосову доріжку згенерованою? Музика залишиться."))return;
       const epoch=requestEpoch;voiceLoading=true;msg.textContent=edit?(body.original_pcm_take?" Акустичне виправлення наголосу…":" Генерація окремого слова…"):" Генерація голосу…";
       if(body.original_pcm_take)candidateInfo.textContent=body.original_word_bounds?"Обробляємо оригінальне слово за готовими таймкодами…":"Шукаємо межі вибраного слова в оригінальному аудіо…";
       try{
         const m=await api(endpoint+"/voice/"+(edit?"replace-word":"generate"),"POST",body);
         if(edit){if(epoch!==requestEpoch||!phonetics.isConnected)return;if(body.original_pcm_take&&m.engine?.source!=="original_pcm")throw Error("vowel_duration_backend_not_updated");if(body.generate_acoustic_take&&!body.original_pcm_take&&!m.engine?.native_phonetics)throw Error("vowel_duration_backend_not_updated");takeHistory.push({old:old.asset_id,take:m,number:takeCounter.count});showCandidate(m,old);msg.textContent=m.patch?.take_scope==="context_preview"?" Дубль доступний для прослуховування; межі слова не підтверджено.":m.engine?.word_decode?.complete===false?" Дубль доступний для перевірки; EOS не підтверджено.":m.engine?.vowel_duration_warning?" Дубль готовий без корекції голосної.":" Дубль готовий; вставте його.";}
         else{resetCandidate();voiceManual=false;if(appendPhrase)targetLayer.start=autoStart;saveTextDraft(targetLayer);saveVoiceConfig(targetLayer,config);
           if(savedVoiceTrack.source==="manual"){savedVoiceTrack={version:1,source:"generated"};try{localStorage.setItem(voiceTrackKey,JSON.stringify(savedVoiceTrack));}catch{}}
           if(projectVoiceTimeline){
             const next={starts:{...voicePlacement.starts,[key]:Math.round(autoStart*44100)},moves:Object.fromEntries(Object.entries(voicePlacement.moves).filter(([id])=>!id.startsWith(key+":")))};
             try{saveVoicePlacement(next);}catch(e){status("Голос збережено, але локальне розташування не записано: "+e.message);voicePlacement=next;}
           }
           voiceRecords.set(key,m);voiceMixSignature="";singleAudition.refresh();await refreshVoiceMix(null,appendPhrase?key:null,null,key);
           if(appendPhrase){
             // The server snapshot preserves the appended start on page reload.
             if(inheritSync){syncPrefs[key]=true;try{localStorage.setItem(syncStorageKey,JSON.stringify(syncPrefs));}catch{};for(const [box,layer] of syncBoxes)if(layer===l)box.checked=true;}
             if(layers.some(activeVoiceSync))void ensureWordAlignment().then(()=>refreshAlignedPreview()).catch(reportSyncError);
             reflectAnimationSelectors();
             // Update just the start field: rebuilding the editor would detach
             // the active generation status and its audio controls.
             if(layers[selected]===l)for(const field of editor.querySelectorAll("input[data-voice-layer-start]"))field.value=String(l.start);
           }
           const same=old?.pcm?.pcm_sha256&&old.pcm.pcm_sha256===m.pcm?.pcm_sha256;
           msg.textContent=m.engine?.version==="delivery-v6"?(same?" Модель повернула ідентичний звук.":" Голос оновлено · "+m.duration.toFixed(2)+" с · "+m.asset_id.slice(0,8)):" Голос збережено, але бекенд v6 не підтверджено.";
           const coverage=m.engine?.phrase_coverage;
           if(coverage?.status==="matched")msg.textContent+=" · Whisper зіставив "+coverage.matched+"/"+coverage.total+" слів.";
           else msg.textContent+=" · Повноту вимови не підтверджено"+(coverage?.missing?.length?": "+coverage.missing.join(", "):"")+"; перевірте на слух.";
           if(m.engine?.phrase_attempts?.length>1)msg.textContent+=" · Виконано повторну генерацію (seed "+m.engine.settings.seed+").";
           if(!fullVoiceButton.hidden)msg.textContent+=" · Частина WAV поза межами монтажу. Натисніть «Показати всю голосову доріжку»." ;
           if(phrasePhonetics){const report=m.engine?.phrase_phonetics;if(!report)throw Error("Сервер не підтвердив фонетичну підготовку фрази");msg.textContent=" Фонетична фраза · "+report.dictionary_applied+" слів зі словника · "+report.skipped.length+" неоднозначних/непідтримуваних залишено текстом. "+m.duration.toFixed(2)+" с. Перевірте на слух.";panel.hidden=false;reportDetails.open=true;}
           if(body.phrase_stress_overrides?.length){const report=m.engine?.contextual_ipa;if(!report)throw Error("Сервер не підтвердив IPA-UK");msg.textContent=" Фраза IPA-UK · "+report.words.map(x=>x.marked_word+" → "+x.ipa).join(" · ")+" · "+m.duration.toFixed(2)+" с. Перевірте на слух.";}
           appliedInfo();if(wholeStress){trace.textContent=JSON.stringify({version:m.engine?.version,text_sent_to_model:m.engine?.spoken_text,settings:m.engine?.settings,pcm:m.pcm?.pcm_sha256,identical:same||false},null,2);candidateInfo.textContent=msg.textContent;}}
       }catch(e){if(edit)candidateInfo.textContent="Не вдалося створити дубль: "+({word_pronunciation_requires_single_word:"Вимова повинна містити лише одне слово.",word_original_bounds_required:"Не вдалося визначити межі оригінального слова. Прив’яжіть його вручну або оберіть нейронний дубль.",word_original_bounds_overlap:"Слово перетинає інше слово або вирізану (беззвучну) ділянку. Уточніть його межі.",voice_engine_busy:"Сервер зараз аналізує чи генерує інший запис. Спробуйте повторно після завершення цієї операції.",word_alignment_timeout:"Whisper не визначив межі слова за 45 секунд. Прив’яжіть слово вручну.",word_context_verification_failed:"Не вдалося підтвердити чисте слово в контексті. Дубль відхилено, оригінал збережено.",word_generation_timeout:"ZONOS3 перевищив ліміт генерації. Спробуйте інший seed.",word_generation_no_eos:"Модель не завершила слово до ліміту.",word_empty_audio:"Модель не створила придатного звуку. Згенеруйте новий дубль.",word_pitch_processing_failed:"Не вдалося змінити висоту тону. Перевірте FFmpeg rubberband або встановіть тон 0.",word_dsp_processing_failed:"Помилка обробки тривалості чи гучності FFmpeg.",local_voice_command_failed:"Помилка локальної команди; дивіться ZONOS3 studio command failed у журналі сервера.",vowel_alignment_uncertain:"Не вдалося надійно відокремити вибрану голосну. Створіть новий дубль або встановіть 100%.",ipa_uk_python_missing:"Не знайдено Python середовище HolosTTS.",ipa_uk_phonemizer_failed:"Помилка IPA-UK; перевірте середовище HolosTTS.",ukrainian_phonemizer_missing:"Не знайдено локальний espeak-ng.",ukrainian_phonemizer_failed:"Помилка української фонетизації.",ukrainian_ipa_unsupported:"Фонетизатор повернув символи, яких немає у моделі EDIT.",ukrainian_vowel_mapping_uncertain:"Не вдалося зіставити українські літери з фонемами. Використайте ручний IPA.",prosody_rubberband_failed:"FFmpeg не підтримує або не виконав rubberband.",prosody_duration_mismatch:"Не вдалося розтягнути голосну до заданої тривалості.",vowel_duration_backend_not_updated:"Перезапустіть сервер з оновленим голосовим модулем.",word_engine_command_failed:"ZONOS3 CLI завершився з помилкою. Перевірте stderr/stdout у журналі сервера.",word_delivery_command_failed:"FFmpeg не зміг обробити дубль. Перевірте журнал сервера."}[e.message]||e.message);msg.textContent=" Помилка: "+({phrase_generation_missing_tail:"Whisper двічі не підтвердив кінець фрази. Попередній WAV збережено. Спробуйте інший seed або коротші фрази.",phrase_generation_no_eos:"ZONOS3 не завершив фразу навіть після повторної спроби. Попередній WAV не замінено.",ukrainian_stress_dictionary_missing:"Не встановлено локальний словник наголосів.",ukrainian_stress_dictionary_failed:"Словник наголосів не запустився. Перевірте локальне встановлення.",ukrainian_stress_dictionary_text_changed:"Словник змінив вихідний текст; синтез зупинено.",phrase_phonetics_plain_text_required:"Для автоматичної фонетики потрібен звичайний текст без ручних знаків наголосу.",ukrainian_phonemizer_missing:"Не знайдено espeak-ng."}[e.message]||e.message);throw e;}finally{voiceLoading=false;}
     };
     generate.onclick=()=>void action(()=>execute(false),generate);
     contextRun.onclick=()=>void action(()=>execute(false,false,false,false,true),contextRun);
     applySettings.onclick=()=>void action(()=>execute(false),applySettings);
     replace.onclick=()=>openPhonetics(selectionKeeper.current());
     tryWord.onclick=()=>{
       if(busy||voiceLoading){candidateInfo.textContent="Попередня голосова операція ще виконується.";return;}
       if(!selection){candidateInfo.textContent="Виберіть одне слово у тексті.";return;}
       if(mode.value==="stress"&&stressVowel===null){candidateInfo.textContent="Натисніть голосну, на яку має падати наголос.";return;}
       if(!matchingVoice(l)){candidateInfo.textContent="Немає запису поточного тексту. Спочатку згенеруйте фразу.";return;}
       void action(async()=>{try{await execute(true);}catch(e){if(!candidateInfo.textContent.startsWith("Не вдалося створити дубль:"))candidateInfo.textContent="Не вдалося створити дубль: "+e.message;throw e;}},tryWord,true);
     };
     input.addEventListener("contextmenu",e=>{
       const picked=selectionKeeper.capture();
       if(!picked)return;
       e.preventDefault();selection=picked;
       document.getElementById("mp-voice-word-menu")?.remove();
       const menu=node("button","Наголос / вимова «"+picked.word+"»");menu.id="mp-voice-word-menu";menu.type="button";
       menu.style.cssText="position:fixed;z-index:99999;background:#fff;color:#152238;border:1px solid #aab4c3;padding:10px;box-shadow:0 3px 12px #0003";
       menu.style.left=Math.max(0,Math.min(e.clientX,window.innerWidth-260))+"px";menu.style.top=Math.max(0,Math.min(e.clientY,window.innerHeight-60))+"px";
       menu.onclick=()=>{menu.remove();openPhonetics(picked);};document.body.append(menu);
       setTimeout(()=>document.addEventListener("pointerdown",ev=>{if(ev.target!==menu)menu.remove();},{once:true}),0);
     });
     row.append(generate,settings,replace,msg);voiceToolbar.append(row,toolbarAudition);voiceEditorHost.append(voiceToolbar,panel,phonetics);panel.append(contextPanel);
   }

   let selected=Math.min(1,layers.length-1), redraw=()=>{}, previewAnimationChange=()=>redraw(), hits=[];
   const layerPanel=node("div","");layerPanel.style.cssText="padding:10px;border:1px solid #aab4c3;border-radius:8px;margin:8px 0";
   const layerSelect=node("select",""),editor=node("div",""),voiceToolbar=node("div",""),voiceEditorHost=node("div",""),voiceLayerSelect=node("select","");
   if(supportsVideo)voiceSection.body.append(node("p","Текстовий шар для озвучення"),voiceLayerSelect,voiceEditorHost);
   voiceToolbar.className="mp-zonos3-toolbar";voiceToolbar.style.cssText="display:block!important;visibility:visible!important;margin:8px 0";
   function editLayer(){
     layerSelect.replaceChildren();layers.forEach((l,i)=>{const o=node("option",(i+1)+" · "+(l.text.slice(0,35)||"Текст"));o.value=i;layerSelect.append(o);});layerSelect.value=selected;
     voiceLayerSelect.replaceChildren(...Array.from(layerSelect.options,o=>o.cloneNode(true)));voiceLayerSelect.value=selected;
     disposeVoiceAudition();editor.replaceChildren();voiceEditorHost.replaceChildren();voiceToolbar.replaceChildren();const l=layers[selected];if(!l){if(supportsVideo&&outputMode==="video"){voiceToolbar.append(node("p","ZONOS3 · виберіть текстовий шар для озвучення"));voiceEditorHost.append(voiceToolbar);}return;}
     const field=(label,key,type,options)=>{const wrap=node("label",label+" ");wrap.style.cssText="display:inline-flex;align-items:center;gap:5px;margin:4px;flex-wrap:wrap";const el=node(type==="select"?"select":type==="textarea"?"textarea":"input","");if(type==="select"){for(const [v,n] of options){const o=node("option",n);o.value=v;el.append(o);}}else if(type!=="textarea")el.type=type;el.value=String(l[key]);if(key==="start")el.dataset.voiceLayerStart="1";if(key==="animation")el.dataset.voiceLayerAnimation="1";if(type==="number"){el.min=key==="size"?10:key==="speed"?.1:0;el.max=key==="size"?100:key==="start"?MAX_PROJECT_SECONDS:60;el.step=key==="size"?1:key==="start"?"any":.1;}if(type==="textarea"){el.rows=3;el.maxLength=500;el.style.width="100%";wrap.style.display="block";}else el.style.width="auto";el.oninput=()=>{if(!el.checkValidity())return;const previous=l[key];l[key]=type==="number"?Number(el.value):key==="serif"?el.value==="true":el.value;if(key==="text"){onLayerTextEdited(l,previous);const option=layerSelect.options[selected];if(option)option.textContent=(selected+1)+" · "+(l.text.slice(0,35)||"Текст");}if(key==="animation"){if(previous!==l.animation)applyAnimationEffect(l);return;}saveLayout();redraw();};wrap.append(el);editor.append(wrap);if(key==="text"&&supportsVideo&&outputMode==="video"){voiceEditor(l,el);el.addEventListener("change",()=>{if(voiceMixActive)void refreshVoiceMix().catch(e=>status(e.message));});}if(key==="start")el.addEventListener("change",()=>{if(projectVoiceTimeline&&voiceRecords.has(voiceKey(l))){const key=voiceKey(l);try{saveVoicePlacement({starts:{...voicePlacement.starts,[key]:Math.round(l.start*44100)},moves:{...voicePlacement.moves}});}catch(e){status(e.message);return;}}if(voiceMixActive){voiceMixSignature="";void refreshVoiceMix().catch(e=>status(e.message));}});};
     for(const [box] of syncBoxes)if(!box.isConnected&&studio.isConnected)syncBoxes.delete(box);
     field("Текст","text","textarea");field("Розмір","size","number");field("Колір","color","color");field("Шрифт","serif","select",[["true","Georgia"],["false","Arial"]]);field("Вирівнювання","align","select",[["left","Ліворуч"],["center","Центр"],["right","Праворуч"]]);if(supportsVideo&&outputMode==="video"){field("Ефект","animation","select",Array.from(animation.options).map(o=>[o.value,o.textContent]));field("Початок, с","start","number");field("Анімація, с","speed","number");}
     if(supportsVideo&&outputMode==="video"&&!originalLayers.slice(1,4).includes(l))editor.append(syncCheckbox(l)); // single sync control per layer
   }
   function reflectAnimationSelectors(){
     for(const [input,index] of [[animation,1],[subtitleAnimation,2],[ctaAnimation,3]])if(layers.includes(originalLayers[index]))input.value=originalLayers[index].animation;
     const field=editor.querySelector("[data-voice-layer-animation]");
     if(field&&layers[selected])field.value=layers[selected].animation;
   }
   function applyAnimationEffect(l){
     saveEffect(l);reflectAnimationSelectors();renderSyncProgress();
     // Do not rebuild the voice editor (its disposal stops playback), reset
     // a cursor, mutate the voice asset, or invalidate an alignment cache.
     previewAnimationChange(l);
   }
   layerSelect.onchange=()=>{selected=Number(layerSelect.value);editLayer();redraw();};
   voiceLayerSelect.onchange=()=>{selected=Number(voiceLayerSelect.value);editLayer();redraw();};
   const addLayer=node("button","+ Текст"),removeLayer=node("button","Видалити шар");addLayer.type=removeLayer.type="button";addLayer.onclick=()=>{if(layers.length>=12)return;layers.push({text:"Новий текст",x:.5,y:.5,size:28,color:brand?.kit.foreground||"#FFF5E9",serif:true,align:"center",animation:"none",start:0,speed:1.2});selected=layers.length-1;saveLayout();editLayer();redraw();};function deleteSelectedLayer(){if(!layers[selected])return;const l=layers[selected],key=voiceKey(l),saved=voiceRecords.has(key);layers.splice(selected,1);deletedLayerKeys.add(key);selected=-1;reflectTextFields();saveLayout();editLayer();redraw();voiceRecords.delete(key);if(saved)void api(endpoint+"/voice/layers/"+encodeURIComponent(key)+"?revision="+t.revision,"DELETE").catch(e=>status("Не вдалося видалити зв’язок голосу: "+e.message));if(voiceMixActive)void refreshVoiceMix().catch(e=>status(e.message));}
   removeLayer.onclick=deleteSelectedLayer;
   function bindCanvasDelete(canvas){canvas.tabIndex=0;canvas.addEventListener("keydown",e=>{if(e.key==="Delete"||e.key==="Backspace"){e.preventDefault();e.stopPropagation();deleteSelectedLayer();}});}
   layerPanel.append(node("strong","Текстові шари · натисніть текст у прев’ю, перетягніть або видаліть клавішею Delete"),layerSelect,addLayer,removeLayer,editor);editLayer();textSection.body.append(layerPanel);
   for(const [input,index,key] of [[headline,1,"text"],[subtitle,2,"text"],[animation,1,"animation"],[subtitleAnimation,2,"animation"],[ctaAnimation,3,"animation"]])input.addEventListener("input",()=>{if(layers.includes(originalLayers[index])){const l=originalLayers[index],previous=l[key];l[key]=input.value;if(key==="animation"){if(previous!==l.animation)applyAnimationEffect(l);return;}if(key==="text")onLayerTextEdited(l,previous);editLayer();redraw();}});
   const audioControls=[];
   const timelineParamKeys=["start","length","offset","rate","volume","fade_in","fade_out"];
   function trackDbToGain(db){return Number.isFinite(db)?10**(db/20):NaN;}
   // Piecewise scale: physical midpoint = unity (0 dB), with the
   // full existing attenuation and amplification ranges on either side.
   function trackVolumePosition(db){
     return db<0?Math.max(-120,db*2):Math.min(120,db*20);
   }
   function trackVolumeDb(position){
     const p=Math.max(-120,Math.min(120,position));
     return p<0?p/2:p/20;
   }
   function trackParams(c){
     const params=Object.fromEntries(timelineParamKeys.map(k=>[k,c[k].value===""?NaN:Number(c[k].value)]));
     // The UI stores dB; preview and the existing render API receive linear amplitude.
     params.volume=trackDbToGain(params.volume);
     return params;
   }
   function timelineTrackAt(params,time) {
  const {start,length,offset,rate,volume,fade_in,fade_out}=params;
  if(![start,length,offset,rate,volume,fade_in,fade_out,time].every(Number.isFinite)||start<0||length<=0||offset<0||rate<.5||rate>2||volume<0||volume>2||fade_in<0||fade_out<0)return null;
  const span=length/rate,local=time-offset;
  if(local<0||local>=span)return null;
  const fi=Math.min(span,fade_in),fo=Math.min(span,fade_out);
  const envelope=(fi?Math.min(1,local/fi):1)*(fo?Math.min(1,(span-local)/fo):1);
  return {sourceTime:start+local*rate,rate,level:volume,envelope,gain:volume*envelope};
}
   function trackState(c,time){return timelineTrackAt(trackParams(c),time);}
   // Local PCM montage for uploaded music. Independent stereo channels,
   // immutable decoded source, fixed-time non-destructive region overlays.
   // One geometry resolver drives both the cursor and the actual gesture.
   // Coordinates use CSS pixels horizontally and normalized canvas height.
   function musicEdgeGesture(x,y,track,regions,selectedId=null){
     if(![x,y,track.left,track.right].every(Number.isFinite)||y<0||y>1||track.right<=track.left)return null;
     const near=(edge,left,right)=>Math.abs(x-edge)<=Math.min(14,Math.max(4,(right-left)/3));
     const close=(r,side)=>near(r[side],r.left,r.right);
     const visible=regions.filter(r=>!r.muted&&r.right>r.left);
     if(y<=.24)return close(track,"right")?{mode:"loop-right",id:null}:null;
     if(y<=.40){
       const candidates=visible.filter(r=>r.rightVisible&&close(r,"right")).sort((a,b)=>Math.abs(x-a.right)-Math.abs(x-b.right));
       return candidates.length?{mode:"loop-right",id:candidates[0].id}:null;
     }
     if(y>.90)return null;
     const edges=[];
     for(const r of visible){
       if(r.leftVisible&&close(r,"left"))edges.push({mode:"fade-in",id:r.id,distance:Math.abs(x-r.left)});
       if(r.rightVisible&&close(r,"right"))edges.push({mode:"fade-out",id:r.id,distance:Math.abs(x-r.right)});
     }
     if(close(track,"left"))edges.push({mode:"fade-in",id:null,distance:Math.abs(x-track.left)});
     if(close(track,"right"))edges.push({mode:"fade-out",id:null,distance:Math.abs(x-track.right)});
     edges.sort((a,b)=>a.distance-b.distance||Number(b.id===selectedId)-Number(a.id===selectedId)||Number(a.id!==null)-Number(b.id!==null));
     return edges.length?{mode:edges[0].mode,id:edges[0].id}:null;
   }
   function musicLoopLimit(start,offset,rate,clipStart=start){
     return Math.min(start+60,start+Math.max(0,60-offset)*rate,clipStart+60);
   }
   function musicLoopDragEnd(begin,end,delta,limit){
     return Math.max(end,Math.min(limit,end+Math.max(0,delta)));
   }
   function musicTrackFade(base,delta,span,mode){
     return Math.round(Math.max(0,Math.min(10,span,base+(mode==="fade-in"?delta:-delta)))*100)/100;
   }
   function musicGainSample(sample,db){
     return Math.max(-32768,Math.min(32767,Math.round(sample*10**(db/20))));
   }
   function musicRender(state){
     const n=Math.max(state.original[0].length,state.extent||0),clips=[...state.clips].sort((a,b)=>a.position-b.position);
     let end=0;
     for(const c of clips){
       if(!Number.isInteger(c.position)||!Number.isInteger(c.length)||!Number.isInteger(c.source_start)||!Number.isInteger(c.source_end)||c.position<end||c.length<1||c.position+c.length>n||c.source_start<0||c.source_end>c.source_count||c.source_end-c.source_start!==c.length||!Number.isFinite(c.gain_db)||c.gain_db< -24||c.gain_db>12)throw Error("Ділянки музики перекриваються або виходять за межі джерела");
       end=c.position+c.length;
     }
     return state.original.map((source,ch)=>{
       const out=new Int16Array(n),gain=10**(state.baseGain/20);
       for(let i=0;i<source.length;i++)out[i]=Math.max(-32768,Math.min(32767,Math.round(source[i]*gain)));
       for(const c of clips){
         let fi=c.fade_in_samples||0,fo=c.fade_out_samples||0;
         if(fi+fo>c.length){fi=Math.round(c.length*fi/(fi+fo));fo=c.length-fi;}
         const raw=c.samples[ch],g=10**(c.gain_db/20);
         for(let i=0;i<c.length;i++){
           const envelope=i<fi?(i+1)/(fi+1):i>=c.length-fo?(c.length-i)/(fo+1):1;
           const value=c.muted?0:Math.max(-32768,Math.min(32767,Math.round(raw[c.source_start+i]*g)));
           out[c.position+i]=Math.round(value*envelope);
         }
       }
       return out;
     });
   }
   function musicPartition(state,start,end,split,muted,makeId){
     const n=state.rendered[0].length;
     if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>n||end-start<1985||split!==null&&(!Number.isInteger(split)||split-start<1985||end-split<1985))throw Error("Виділіть щонайменше 45 мс з кожного боку розрізу");
     const make=(a,b,mute=false)=>({id:makeId(),kind:"region",word:mute?"Вирізано":"Ділянка",position:a,length:b-a,source_start:0,source_end:b-a,source_count:b-a,source_min:0,source_max:b-a,gain_db:0,fade_in_samples:0,fade_out_samples:0,muted:mute,samples:state.rendered.map(x=>x.slice(a,b))});
     const clips=[];
     for(const c of state.clips){
       const a=c.position,b=a+c.length;
       if(b<=start||a>=end)clips.push(c);
       else {if(a<start)clips.push(make(a,start));if(b>end)clips.push(make(end,b));}
     }
     const created=split===null?[make(start,end,muted)]:[make(start,split),make(split,end)];
     clips.push(...created);
     if(clips.length>100)throw Error("Максимум 100 ділянок на доріжці");
     return {clips,ids:created.map(c=>c.id)};
   }
   function musicLoop(state,a,b,end,makeId){
     const n=state.rendered[0].length;
     if(![a,b,end].every(Number.isInteger)||a<0||b>n||b-a<1985||end<=b||end-a>60*44100)throw Error("Некоректна довжина Loop");
     if(state.clips.some(c=>c.position<b+(end-b)&&c.position+c.length>b&&c.position>=b))throw Error("Loop перекриває іншу ділянку; звільніть місце");
     if(state.clips.some(c=>c.position<b&&c.position+c.length>b))throw Error("Loop перетинає межу іншого кліпу");
     const previous=state.clips.find(c=>c.position===a&&c.position+c.length===b&&c.loop_period);
     const period=previous?Math.min(previous.loop_period,b-a):b-a;
     const samples=state.rendered.map(x=>{
       const out=new Int16Array(end-a);out.set(x.subarray(a,b));
       for(let i=b-a;i<out.length;i++)out[i]=x[a+i%period];
       return out;
     });
     const makePiece=(x,y)=>({id:makeId(),kind:"region",word:"Ділянка",position:x,length:y-x,source_start:0,source_end:y-x,source_count:y-x,source_min:0,source_max:y-x,gain_db:0,fade_in_samples:0,fade_out_samples:0,samples:state.rendered.map(z=>z.slice(x,y))});
     const clips=[];
     for(const c of state.clips){
       const x=c.position,y=x+c.length;
       if(y<=a||x>=end)clips.push(c);
       else {if(x<a)clips.push(makePiece(x,a));if(y>end)clips.push(makePiece(end,y));}
     }
     const id=makeId(),length=end-a;
     clips.push({id,kind:"region",word:"Loop",position:a,length,source_start:0,source_end:length,source_count:length,source_min:0,source_max:length,gain_db:0,fade_in_samples:0,fade_out_samples:0,loop_period:period,samples});
     if(clips.length>100)throw Error("Максимум 100 ділянок на доріжці");
     return {state:{...state,extent:Math.max(n,end),clips},id};
   }
   function musicWav(channels,first=0,last=channels[0].length){
     const n=last-first,ch=channels.length,bytes=n*ch*2;
     if(!n||n<0||ch<1||ch>2||first<0||last>channels[0].length)throw Error("Некоректний аудіоінтервал");
     const ab=new ArrayBuffer(44+bytes),v=new DataView(ab),ascii=(at,s)=>{for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i));};
     ascii(0,"RIFF");v.setUint32(4,36+bytes,true);ascii(8,"WAVE");ascii(12,"fmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,ch,true);v.setUint32(24,44100,true);v.setUint32(28,44100*ch*2,true);v.setUint16(32,ch*2,true);v.setUint16(34,16,true);ascii(36,"data");v.setUint32(40,bytes,true);
     for(let i=0;i<n;i++)for(let k=0;k<ch;k++)v.setInt16(44+(i*ch+k)*2,channels[k][first+i],true);
     return ab;
   }
   function musicPeaks(channels){
     const n=channels[0].length;
     return Array.from({length:500},(_,i)=>{let p=0;const a=Math.floor(i*n/500),b=Math.floor((i+1)*n/500);for(const data of channels)for(let k=a;k<b;k++)p=Math.max(p,Math.abs(data[k])/32768);return p;});
   }
   function selectedPlaybackBounds(params,selection,projectDuration){
     if(!selection||![params.start,params.length,params.offset,params.rate,selection.start,selection.end,projectDuration].every(Number.isFinite)||params.rate<=0)return null;
     const a=Math.max(params.start,selection.start),b=Math.min(params.start+params.length,selection.end);
     const from=Math.max(0,params.offset+(a-params.start)/params.rate);
     const until=Math.min(projectDuration,params.offset+(b-params.start)/params.rate);
     return b>a&&until>from?{from,until}:null;
   }
   function voiceClipHit(x,regions,selectedId=null){
     if(!Number.isFinite(x))return null;
     const visible=regions.filter(r=>r.right>r.left),epsilon=.25;
     function ownerAt(point){
       const inside=visible.filter(r=>point>=r.left&&point<r.right);
       return inside.slice().reverse().find(r=>r.hit.projectMoved)||inside.slice().reverse().find(r=>r.hit.clip.kind==="region")||inside[inside.length-1];
     }
     function edge(r){
       if(r.hit.clip.muted)return null;
       const inset=Math.min(.1,(r.right-r.left)/4);
       const left=r.leftVisible&&ownerAt(r.left+inset)===r?Math.abs(x-r.left):Infinity;
       const right=r.rightVisible&&ownerAt(r.right-inset)===r?Math.abs(x-r.right):Infinity;
       const grip=Math.min(10,(r.right-r.left)/3);
       if(Math.min(left,right)>grip+epsilon)return null;
       return {hit:r.hit,mode:left<=right?"left":"right",distance:Math.min(left,right)};
     }
     const owner=ownerAt(x),selected=visible.find(r=>r.hit.clip.id===selectedId),chosen=selected&&edge(selected);
     if(chosen&&chosen.distance<=epsilon&&(!owner||owner.hit.clip.muted||owner.left>=x-epsilon||owner.right<=x+epsilon||owner===selected))return chosen;
     if(owner&&!owner.hit.clip.muted)return edge(owner)||{hit:owner.hit,mode:"move",distance:100};
     return visible.map(edge).filter(Boolean).sort((a,b)=>a.distance-b.distance||Number(b.hit.clip.id===selectedId)-Number(a.hit.clip.id===selectedId))[0]||null;
   }
   function voiceClipDragGeometry(c,mode,delta,count){
     if(!Number.isFinite(delta)||!Number.isInteger(count)||count<=0)return {...c};
     const n={...c},sourceLength=c.source_end-c.source_start,ratio=sourceLength/c.length;
     if(!(ratio>0))return n;
     delta=Math.round(delta);
     const min=Math.min(c.length,c.kind==="region"?441:1985);
     const sourceMin=c.source_min??0,sourceMax=c.source_max??c.source_count;
     const clampInt=(v,lo,hi)=>Math.max(lo,Math.min(hi,Math.round(v)));
     if(mode==="move"){
       n.position=clampInt(c.position+delta,0,Math.max(0,count-c.length));
     }else if(mode==="left"){
       const lower=Math.max(-c.position,Math.ceil((sourceMin-c.source_start)/ratio));
       const upper=Math.min(c.length-min,Math.floor((sourceLength-Math.min(sourceLength,c.kind==="region"?1:1985))/ratio));
       const d=clampInt(delta,lower,upper);
       n.position=c.position+d;n.length=c.length-d;
       n.source_start=clampInt(c.source_start+Math.round(d*ratio),sourceMin,c.source_end-1);
     }else if(mode==="right"){
       const lower=Math.max(min-c.length,Math.ceil((Math.min(sourceLength,c.kind==="region"?1:1985)-sourceLength)/ratio));
       const upper=Math.min(count-c.position-c.length,Math.floor((sourceMax-c.source_end)/ratio),(c.kind==="region"?count:220500)-c.length);
       const d=clampInt(delta,lower,upper);
       n.length=c.length+d;n.source_end=clampInt(c.source_end+Math.round(d*ratio),c.source_start+1,sourceMax);
     }
     return n;
   }
   function trackEdgeMode(x,left,right){
     if(![x,left,right].every(Number.isFinite)||right<=left)return null;
     const grip=Math.min(12,Math.max(4,(right-left)/3));
     const a=Math.abs(x-left),b=Math.abs(x-right);
     return Math.min(a,b)<=grip?(a<=b?"left":"right"):null;
   }
   function trackTrimGeometry(s,len,o,speed,total,delta,mode){
     const min=Math.min(.1,total),ds=delta*speed;
     if(mode==="left"){
       const change=Math.max(-s,-o*speed,len-600,Math.min(len-min,ds));
       return {s:Math.max(0,s+change),len:Math.max(min,len-change),o:Math.max(0,o+change/speed)};
     }
     if(mode==="right")return {s,len:Math.max(min,Math.min(total-s,600,len+ds)),o};
     return {s,len,o};
   }
   function timelineClickTime(clientX,rect,seconds){
     if(!Number.isFinite(seconds)||seconds<=0||!Number.isFinite(rect.width)||rect.width<=0)return 0;
     return Math.max(0,Math.min(seconds,(clientX-rect.left)/rect.width*seconds));
   }
   function timelineGestureMoved(gesture,event){return Math.hypot(event.clientX-gesture.x,event.clientY-gesture.y)>=4;}
   function playbackSpaceAllowed(e){
     if(!(e.code==="Space"||e.key===" ")||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||e.isComposing||e.defaultPrevented)return false;
     return !e.target?.closest?.("input,textarea,select,[contenteditable]:not([contenteditable='false']),[role='textbox']");
   }
   function trackPlaybackFrom(bounds,cursor){
     if(!bounds||!Number.isFinite(cursor)||cursor>=bounds.until)return null;
     return {from:Math.max(bounds.from,cursor),until:bounds.until};
   }
   for(const field of [headline,subtitle])field.addEventListener("change",()=>{if(voiceMixActive)void refreshVoiceMix().catch(e=>status(e.message));});
   if(supportsVideo){
      textAnimationPanel.append(node("p","Анімація заголовка"),animation,syncCheckbox(originalLayers[1]),node("p","Анімація підзаголовка"),subtitleAnimation,syncCheckbox(originalLayers[2]),node("p","Анімація CTA"),ctaAnimation,syncCheckbox(originalLayers[3]));
      textSection.body.append(textAnimationPanel);
     const timeline=node("div","");timeline.style.cssText="background:#18212e;color:#e7edf5;padding:12px;border-radius:10px;margin:12px 0;max-width:900px";
     let projectCursor=0,cursorExplicit=false;
     getPlaybackCursor=()=>projectCursor;
     const trackViewport=node("div",""),trackContent=node("div","");
     trackViewport.style.cssText="overflow-x:auto;min-width:0;width:100%;margin:4px 0";trackContent.style.cssText="width:100%;box-sizing:border-box";trackViewport.append(trackContent);
     let directorPixelScale=null,directorScaleAsset=null;
     function liveDirectorEdit(){return directorLiveDraft&&videoBackgroundAsset?.asset_id===directorLiveDraft.asset_id?directorLiveDraft:null;}
     function timelineSeconds(){const d=liveDirectorEdit();return d?directorVideoFrames(d.video)/30:Number(duration.value);}
     function directorTimingChanged(){const d=liveDirectorEdit();if(!d)return false;const cut=directorCuts.get(d.asset_id);if(!cut)return true;const base=baseDirectorEdit(cut),geometry=a=>a.map(r=>[r.start_frame,r.end_frame,r.position_frame,!!r.muted]);return JSON.stringify(base.video)!==JSON.stringify(d.video)||JSON.stringify(geometry(base.audio))!==JSON.stringify(geometry(d.audio));}
     function sizeDirectorTimeline(cut,d){
       if(!cut||!d){trackContent.style.width="100%";return;}
       if(directorScaleAsset!==cut.source_asset_id||!directorPixelScale){directorScaleAsset=cut.source_asset_id;directorPixelScale=Math.max(1,(trackViewport.clientWidth||760)-16)/Math.max(1,Math.round(cut.duration*30));}
       trackContent.style.width=Math.max(100,16+directorPixelScale*directorVideoFrames(d.video))+"px";
     }
     const ruler=node("div","");ruler.style.cssText="display:flex;justify-content:space-between;font:12px monospace;padding:8px 0;cursor:crosshair";ruler.title="Клік — позиція відтворення · Пробіл — Play / Stop";
     const updateRuler=()=>{ruler.replaceChildren();for(let i=0;i<=4;i++)ruler.append(node("span",(timelineSeconds()*i/4).toFixed(1)+" с"));};updateRuler();duration.addEventListener("input",()=>{updateRuler();paintDirectorClips();});
     timeline.tabIndex=0;
     timeline.append(node("strong","Монтажна шкала"),node("small"," · Клік по верхній смузі — курсор · Пробіл — Play / Stop"),trackViewport);ruler.style.margin="0 8px";trackContent.append(ruler);
     const videoLane=node("div","");const videoLabel=node("span","");videoLane.append(videoLabel);videoLane.style.cssText="background:#394b68;border-radius:5px;padding:8px;position:relative;overflow:hidden";
     const clipStrip=node("div","");clipStrip.style.cssText="position:relative;height:28px;display:none;margin-top:5px";
     videoLane.append(clipStrip);
     let directorSelected=null,directorDrag=null,directorVoiceUI=null,directorMenu=null,directorTool="pointer",directorSelection=null;
     const directorRows={video:null,audio:null};
     const directorWaveforms=new Map();
     let directorAudioHead=null,directorVideoHead=null;
     const directorEditPanel=node("div","");
     directorEditPanel.style.cssText="margin:6px 0;display:none";
     clipStrip.style.height="auto";
     function loadDirectorWaveform(cut){
       const id=cut.source_asset_id;
       if(directorWaveforms.has(id))return;
       directorWaveforms.set(id,{loading:true});
       void api(endpoint+"/ai-director/source-waveform/"+id+"?revision="+t.revision).then(w=>{
         if(w.asset_id!==id||w.revision!==t.revision||!Number.isFinite(w.step)||w.step<=0||!Array.isArray(w.peaks)||!w.peaks.length||!w.peaks.every(p=>Number.isFinite(p)&&p>=0&&p<=1))throw Error("Некоректна хвильова форма");
         directorWaveforms.set(id,w);
       }).catch(e=>{directorWaveforms.set(id,{error:e.message});}).finally(()=>{
         if(studio.isConnected&&directorCuts.get(videoBackgroundAsset?.asset_id)?.source_asset_id===id&&!directorDrag)paintDirectorClips();
       });
     }
     function drawDirectorWaveform(canvas,w,r){
       const ctx=canvas.getContext("2d"),width=canvas.width,height=canvas.height,len=r.end_frame-r.start_frame;
       ctx.clearRect(0,0,width,height);
       if(!w?.peaks)return;
       ctx.fillStyle="#91e4d3";
       const seconds=len/30,fi=Math.min(seconds/2,r.fade_in_ms/1000),fo=Math.min(seconds/2,r.fade_out_ms/1000),gain=r.muted?0:10**(r.gain_db/20);
       for(let x=0;x<width;x+=2){
         const a=(r.start_frame/30+seconds*x/width)/w.step,b=(r.start_frame/30+seconds*(x+2)/width)/w.step;
         let peak=0;for(let i=Math.floor(a);i<Math.ceil(b);i++)peak=Math.max(peak,w.peaks[i]||0);
         const time=seconds*(x+1)/width,env=Math.min(1,fi?time/fi:1,fo?(seconds-time)/fo:1),h=Math.min(1,peak*gain*env)*height*.46;
         ctx.fillRect(x,height/2-h,1,2*h);
       }
       ctx.strokeStyle="#f8df91";ctx.lineWidth=1.5;
       if(fi){ctx.beginPath();ctx.moveTo(0,height);ctx.lineTo(fi/seconds*width,0);ctx.stroke();}
       if(fo){ctx.beginPath();ctx.moveTo(width-fo/seconds*width,0);ctx.lineTo(width,height);ctx.stroke();}
     }
     function baseDirectorEdit(cut){
       const video=cut.time_map.map(r=>({start_frame:r.source_start_frame,end_frame:r.source_end_frame}));
       const audio=(cut.audio_ranges||cut.time_map.map(r=>({start_frame:r.source_start_frame,end_frame:r.source_end_frame,position_frame:r.output_start_frame}))).map(r=>({gain_db:0,muted:false,fade_in_ms:12,fade_out_ms:12,...r}));
       return {asset_id:cut.asset_id,video,audio,linked:directorLinked(video,audio)};
     }
     function directorEditLimit(cut){
       return Math.floor(Number(cut.source_duration||directorWaveforms.get(cut.source_asset_id)?.duration)*30+1e-6)||Math.max(...cut.time_map.map(r=>r.source_end_frame));
     }
     function dirtyDirectorEdit(cut,d){
       const base=baseDirectorEdit(cut);
       return !Array.isArray(cut.audio_ranges)||JSON.stringify([base.video,base.audio])!==JSON.stringify([d.video,d.audio]);
     }
     function storeDirectorEdit(cut,d){
       directorDraft=d;
       try{localStorage.setItem(directorEditKey(cut.asset_id),JSON.stringify(d));}
       catch(e){status("Не вдалося зберегти чернетку монтажу: "+e.message);}
     }
     function closeDirectorMenu(){directorMenu?.remove();directorMenu=null;}
     function commitDirectorEdit(cut,next){
       stopTimelinePreview();storeDirectorEdit(cut,next);paintDirectorClips();paint(Math.min(projectCursor,timelineSeconds()),true,false);
     }
     function directorAudioLayout(audio){
       const ends=[],rows=new Map();
       for(const [i,r] of audio.map((r,i)=>[i,r]).sort((a,b)=>a[1].position_frame-b[1].position_frame)){
         let row=ends.findIndex(end=>end<=r.position_frame);if(row<0)row=ends.length;
         ends[row]=r.position_frame+r.end_frame-r.start_frame;rows.set(i,row);
       }
       return {ends,rows};
     }
     function redrawDirectorRows(cut,d){
       const frames=directorVideoFrames(d.video);
       sizeDirectorTimeline(cut,d);updateRuler();
       for(const track of ["video","audio"]){
         const lane=directorRows[track];if(!lane)continue;
         const rows=track==="video"?d.video:d.audio,layout=directorAudioLayout(d.audio);let at=0;
         if(track==="audio")lane.style.height=(Math.max(1,layout.ends.length)*78)+"px";
         [...lane.querySelectorAll("[data-director-clip]")].forEach((el,j)=>{
           const r=rows[j];if(!r)return;
           const len=r.end_frame-r.start_frame,pos=track==="video"?at:r.position_frame;at+=len;
           el.style.left=pos/frames*100+"%";el.style.width=len/frames*100+"%";
           if(track==="audio")el.style.top=(2+78*(layout.rows.get(j)||0))+"px";
           const wave=el.querySelector("canvas");if(wave)drawDirectorWaveform(wave,directorWaveforms.get(cut.source_asset_id),r);
           el.title=(track==="video"?"Відео ":"Голос ")+(j+1)+" · "+(r.start_frame/30).toFixed(3)+"–"+(r.end_frame/30).toFixed(3)+" с";
         });
       }
       paintTransport();
     }
     function directorPartitionSelection(cut,d,i,sel,mute){
       const r=d.audio[i];if(!r||!sel||sel.i!==i)return d;
       const a=Math.max(r.position_frame,sel.start),b=Math.min(r.position_frame+r.end_frame-r.start_frame,sel.end);
       if(b<=a)return d;
       const parts=[],start=r.start_frame+a-r.position_frame,end=r.start_frame+b-r.position_frame;
       if(start>r.start_frame)parts.push({...r,end_frame:start,fade_out_ms:12});
       parts.push({...r,start_frame:start,end_frame:end,position_frame:a,fade_in_ms:start===r.start_frame?r.fade_in_ms:12,fade_out_ms:end===r.end_frame?r.fade_out_ms:12,muted:mute||!!r.muted});
       if(end<r.end_frame)parts.push({...r,start_frame:end,position_frame:b,fade_in_ms:12});
       const next={...d,linked:parts.length===1?d.linked:false,audio:d.audio.flatMap((x,j)=>j===i?parts:[x])};
       return directorValidEdit(next,directorEditLimit(cut))?next:d;
     }
     function openDirectorMenu(e,cut,d,track,i,frame){
       e.preventDefault();e.stopPropagation();if(busy||!mediaEditable)return;
       closeDirectorMenu();directorSelected={track,i};paintDirectorClips();
       const menu=node("div","");directorMenu=menu;
       menu.style.cssText="position:fixed;z-index:10000;min-width:200px;max-width:340px;max-height:80vh;overflow:auto;background:#253244;color:#fff;border:1px solid #718096;border-radius:6px;padding:6px;display:grid;gap:4px";
       function add(name,fn,disabled=false){const b=node("button",name);b.type="button";b.disabled=disabled;b.onclick=()=>{closeDirectorMenu();fn();};menu.append(b);}
       for(const [key,name] of [["pointer","Курсор"],["range","Виділення"],["scissors","Ножиці"],["glue","Склеїти"]])add((directorTool===key?"✓ ":"")+name,()=>{directorTool=key;directorSelection=null;paintDirectorClips();});
       const r=(track==="video"?d.video:d.audio)[i],limit=directorEditLimit(cut);
       if(r){
         const split=directorSplitEdit(d,track,i,frame,limit),glue=directorGlueEdit(d,track,i,limit);
         add("Розрізати тут",()=>commitDirectorEdit(cut,split),split===d);
         add("Склеїти з наступним",()=>commitDirectorEdit(cut,glue),glue===d);
         if(track==="audio"){
           const change=changes=>commitDirectorEdit(cut,{...d,audio:d.audio.map((a,j)=>j===i?{...a,...changes}:a)});
           add(r.muted?"Увімкнути звук кліпу":"Вирізати кліп (тиша)",()=>change({muted:!r.muted}));
           add("Скинути фейди до 12 мс",()=>change({fade_in_ms:12,fade_out_ms:12}));
           add("Гучність і фейди кліпу",()=>{directorSelected={track,i};paintDirectorClips();directorEditPanel.querySelector("[data-director-gain]")?.focus();});
           add("Прослухати кліп",()=>void playTimelinePreview(audioControls[0].preview,r.position_frame/30,null,(r.position_frame+r.end_frame-r.start_frame)/30));
           const sel=directorSelection?.i===i?directorSelection:null;
           if(sel&&sel.end>sel.start){
             const a=Math.max(r.position_frame,sel.start),b=Math.min(r.position_frame+r.end_frame-r.start_frame,sel.end);
             if(b>a)for(const [name,mute] of [["Створити кліп із виділення",false],["Вирізати виділення (тиша)",true]])add(name,()=>{
               const next=directorPartitionSelection(cut,d,i,sel,mute);
               if(next!==d){directorSelection=null;directorSelected=null;commitDirectorEdit(cut,next);}else status("Не вдалося створити ділянку");
             });
           }
           const interval=sel?{start:sel.start/30,end:sel.end/30}:{start:r.position_frame/30,end:(r.position_frame+r.end_frame-r.start_frame)/30};
           add("Синхронізувати з анімацією",()=>{
             if(hasPendingDirectorEdit()){status("Спочатку застосуйте зміни кліпів для точної прив’язки слова.");return;}
             const choices=manualChoices(interval);if(!choices.length){status("Немає відповідних слів текстових шарів");return;}
             const picker=node("select",""),panel=node("div","");directorMenu=panel;panel.style.cssText="position:fixed;z-index:10000;background:#253244;color:#fff;padding:8px;display:grid;gap:6px;left:"+Math.max(8,Math.min(e.clientX,window.innerWidth-320))+"px;top:"+Math.max(8,Math.min(e.clientY,window.innerHeight-180))+"px";
             choices.forEach((v,j)=>{const o=node("option",v.word+" · шар "+(layers.indexOf(v.l)+1));o.value=String(j);picker.append(o);});
             const bind=node("button","Прив’язати"),hint=node("small","");let approved=null;bind.type="button";picker.onchange=()=>{approved=null;bind.textContent="Прив’язати";hint.textContent="";};
             bind.onclick=()=>{try{const result=applyManualWord(choices[Number(picker.value)],interval,approved);if(result.conflicts){approved=JSON.stringify(result.conflicts);hint.textContent="Є конфлікт старих прив’язок";bind.textContent="Замінити конфліктні прив’язки";return;}closeDirectorMenu();status("Слово прив’язано");}catch(err){hint.textContent=err.message;}};
             const cancel=node("button","Закрити");cancel.type="button";cancel.onclick=closeDirectorMenu;panel.append(picker,bind,hint,cancel);document.body.append(panel);
           },!!r.muted||hasPendingDirectorEdit());
         }
       }
       add("Закрити",()=>{});document.body.append(menu);
       const rect=menu.getBoundingClientRect();menu.style.left=Math.max(8,Math.min(e.clientX,window.innerWidth-rect.width-8))+"px";menu.style.top=Math.max(8,Math.min(e.clientY,window.innerHeight-rect.height-8))+"px";
       menu.onkeydown=ev=>{if(ev.key==="Escape")closeDirectorMenu();};
       document.addEventListener("pointerdown",ev=>{if(directorMenu===menu&&!menu.contains(ev.target))closeDirectorMenu();},{once:true,capture:true});
     }
     function directorClipRow(parent,cut,d,track,scale){
       const lane=node("div","");lane.style.cssText="position:relative;height:34px;background:#111b2b;border-radius:5px;margin:4px 0;touch-action:none;overflow:hidden";
       directorRows[track]=lane;
       const lanes=[],rowByIndex=new Map();
       if(track==="audio"){
         for(const [i,r] of d.audio.map((r,i)=>[i,r]).sort((a,b)=>a[1].position_frame-b[1].position_frame)){
           let row=lanes.findIndex(end=>end<=r.position_frame);if(row<0)row=lanes.length;
           lanes[row]=r.position_frame+r.end_frame-r.start_frame;rowByIndex.set(i,row);
         }
         lane.style.height=(Math.max(1,lanes.length)*78)+"px";
       }
       let at=0;
       for(const [i,r] of (track==="video"?d.video:d.audio).entries()){
         const len=r.end_frame-r.start_frame,pos=track==="video"?at:r.position_frame;
         at+=len;
         const clip=node("div","");clip.style.cssText="position:absolute;top:2px;bottom:2px;border:1px solid #b6d2fb;border-radius:4px;box-sizing:border-box;overflow:hidden;white-space:nowrap;display:flex;align-items:center;color:#fff;background:"+(track==="video"?"#335a84":"#216b62");
         clip.style.left=(pos/scale*100)+"%";clip.style.width=(len/scale*100)+"%";
         if(track==="audio"){clip.style.top=(2+78*(rowByIndex.get(i)||0))+"px";clip.style.bottom="auto";clip.style.height="74px";}
         if(directorSelected?.track===track&&directorSelected.i===i)clip.style.outline="2px solid #facc15";
         clip.title=(track==="video"?"Відео ":"Голос ")+(i+1)+" · оригінал "+(r.start_frame/30).toFixed(2)+"–"+(r.end_frame/30).toFixed(2)+" с";
         const label=node("span",(track==="video"?"V":"A")+(i+1));label.style.cssText="flex:1;overflow:hidden;text-align:center;cursor:"+(track==="audio"&&!d.linked?"grab":"pointer");
         if(track==="audio"){
           label.style.cssText+=";position:relative;height:100%;display:flex;align-items:flex-start;justify-content:center";
           if(r.muted)label.style.opacity=".55";
           const wave=node("canvas","");wave.width=500;wave.height=48;wave.style.cssText="position:absolute;left:0;right:0;bottom:2px;width:100%;height:48px;pointer-events:none";
           label.append(wave);drawDirectorWaveform(wave,directorWaveforms.get(cut.source_asset_id),r);
         }
         function begin(e,edge){
           if(busy||!mediaEditable||e.button!==0)return;
           if(track==="audio"&&(e.metaKey||e.ctrlKey)&&["left","right"].includes(edge))edge=edge==="left"?"fade-in":"fade-out";
           e.preventDefault();e.stopPropagation();
           directorSelected={track,i};timeline.focus({preventScroll:true});
           const width=lane.getBoundingClientRect().width;if(width<=0)return;
           stopTimelinePreview();
           directorDrag={track,i,edge,x:e.clientX,scale,width,base:d,cut,pointer:e.pointerId};
           directorSelection=null;closeDirectorMenu();
           lane.setPointerCapture(e.pointerId);
         }
         if(track==="audio")for(const [edge,side] of [["fade-in","left"],["fade-out","right"]]){
           const handle=node("span","");handle.title="Fade · перетягніть або ⌘ + край";handle.style.cssText="position:absolute;"+side+":9px;top:24px;width:10px;height:10px;border-radius:50%;background:#f8df91;cursor:ew-resize;z-index:3;touch-action:none";handle.onpointerdown=e=>begin(e,edge);label.append(handle);
         }
         for(const edge of ["left","right"]){
           const grip=node("span","");grip.title=edge==="left"?"Повернути / обрізати початок":"Повернути / обрізати кінець";
           grip.style.cssText="width:7px;min-width:3px;height:100%;background:#ffffff55;cursor:ew-resize;touch-action:none";
           if(track==="audio")grip.title+=" · ⌘/Ctrl — Fade";grip.onpointerdown=e=>begin(e,edge);
           if(edge==="left")clip.append(grip,label);else clip.append(grip);
         }
         const hitFrame=e=>r.start_frame+Math.max(0,Math.min(len,Math.round((e.clientX-clip.getBoundingClientRect().left)/Math.max(1,clip.getBoundingClientRect().width)*len)));
         clip.oncontextmenu=e=>openDirectorMenu(e,cut,d,track,i,hitFrame(e));
         label.onpointerdown=e=>{
           if(busy||e.button!==0)return;e.stopPropagation();
           if(track==="audio"&&(e.metaKey||e.ctrlKey)){
             const box=clip.getBoundingClientRect();begin(e,e.clientX-box.left<box.width/2?"fade-in":"fade-out");return;
           }
           if(directorTool==="scissors"){e.preventDefault();const next=directorSplitEdit(d,track,i,hitFrame(e),directorEditLimit(cut));if(next!==d)commitDirectorEdit(cut,next);return;}
           if(directorTool==="glue"){e.preventDefault();const next=directorGlueEdit(d,track,i,directorEditLimit(cut));if(next!==d)commitDirectorEdit(cut,next);else status("Склеїти можна суміжні ділянки одного джерела без різних налаштувань");return;}
           if(track==="audio"&&(e.shiftKey||directorTool==="range")){begin(e,"range");if(directorDrag)directorDrag.anchor=r.position_frame+hitFrame(e)-r.start_frame;return;}
           if(track==="audio"&&!d.linked)begin(e,"move");else{directorSelected={track,i};timeline.focus({preventScroll:true});paintDirectorClips();}
         };
         if(track==="audio"&&directorSelection?.i===i){
           const sel=directorSelection,mark=node("span","");mark.style.cssText="position:absolute;top:24px;bottom:0;background:#a78bfa77;pointer-events:none;left:"+((sel.start-pos)/len*100)+"%;width:"+((sel.end-sel.start)/len*100)+"%";clip.append(mark);
         }
         clip.dataset.directorClip="1";lane.append(clip);
       }
       const head=node("div","");head.style.cssText="position:absolute;top:0;bottom:0;width:2px;background:#fff;pointer-events:none;z-index:5;left:"+(100*projectCursor/Math.max(1,scale/30))+"%";lane.append(head);
       if(track==="audio")directorAudioHead=head;else directorVideoHead=head;
       lane.onpointermove=e=>{
         const drag=directorDrag;if(!drag||drag.pointer!==e.pointerId||drag.track!==track)return;
         const rawDelta=(e.clientX-drag.x)*drag.scale/drag.width,delta=Math.round(rawDelta);
         if(drag.edge==="range"){
           const r=drag.base.audio[drag.i],p=Math.max(r.position_frame,Math.min(r.position_frame+r.end_frame-r.start_frame,drag.anchor+delta));
           directorSelection={i:drag.i,start:Math.min(p,drag.anchor),end:Math.max(p,drag.anchor)};
           const el=lane.querySelectorAll("[data-director-clip]")[drag.i];if(el){let mark=el.querySelector("[data-director-selection]");if(!mark){mark=node("span","");mark.dataset.directorSelection="1";el.append(mark);}mark.style.cssText="position:absolute;top:24px;bottom:0;background:#a78bfa77;pointer-events:none;left:"+((directorSelection.start-r.position_frame)/(r.end_frame-r.start_frame)*100)+"%;width:"+((directorSelection.end-directorSelection.start)/(r.end_frame-r.start_frame)*100)+"%";}
           return;
         }
         const next=drag.edge.startsWith("fade-")?directorFadeEdit(drag.base,drag.i,drag.edge,rawDelta):directorTrimEdit(drag.base,track,drag.i,drag.edge,delta,directorEditLimit(cut));
         drag.next=next;directorLiveDraft=next;redrawDirectorRows(cut,next);
       };
       lane.onpointerup=e=>{
         const drag=directorDrag;if(!drag||drag.pointer!==e.pointerId||drag.track!==track)return;
         lane.onpointermove(e);directorDrag=null;
         if(drag.edge==="range"){paintDirectorClips();return;}
         const next=drag.next||drag.base,r=(track==="video"?next.video:next.audio)[drag.i];
         if(r&&["left","right"].includes(drag.edge)){
           const pos=track==="video"?next.video.slice(0,drag.i).reduce((a,v)=>a+v.end_frame-v.start_frame,0):r.position_frame;
           projectCursor=(pos+(drag.edge==="right"?Math.max(0,r.end_frame-r.start_frame-1):0))/30;
         }
         commitDirectorEdit(cut,next);
       };
       lane.onpointercancel=()=>{directorDrag=null;paintDirectorClips();paint(projectCursor,false,false);};
       lane.oncontextmenu=e=>{e.preventDefault();if(e.target===lane)openDirectorMenu(e,cut,d,track,-1,0);};
       lane.onclick=e=>{e.stopPropagation();if(e.target!==lane||busy)return;const rect=lane.getBoundingClientRect();seekTimelineAt(timelineClickTime(e.clientX,rect,scale/30));};
       parent.append(lane);
     }
     paintDirectorClips=()=>{
       const cut=directorCuts.get(videoBackgroundAsset?.asset_id),seconds=Number(duration.value);
       clipStrip.replaceChildren();clipStrip.style.display="none";directorEditPanel.replaceChildren();directorEditPanel.style.display="none";directorAudioHead=directorVideoHead=null;directorRows.video=directorRows.audio=null;directorLiveDraft=null;updateDirectorStyleInfo();
       const voiceFile=audioControls[0]?.file.files[0];
       const bound=!!cut&&Math.abs(cut.duration-seconds)<.12&&voiceManual&&voiceFile?.name==="source-"+cut.asset_id+".wav";
       directorVoiceUI?.(bound);
       if(!bound){sizeDirectorTimeline(null,null);updateRuler();}
       if(!cut||Math.abs(cut.duration-seconds)>=.12)return;
       if(!bound){if(voiceFile)clipStrip.append(node("small","Відео AI Director: для редагування кліпів потрібен відповідний оригінальний голос."));clipStrip.style.display=voiceFile?"block":"none";return;}
       const limit=directorEditLimit(cut);
       if(directorDraft?.asset_id!==cut.asset_id){
         directorSelected=null;directorSelection=null;directorDraft=baseDirectorEdit(cut);
         try{const saved=JSON.parse(localStorage.getItem(directorEditKey(cut.asset_id))||"null");if(saved?.asset_id===cut.asset_id&&directorValidEdit(saved,limit))directorDraft=saved;}catch{}
       }
       const d=directorDraft,frames=directorVideoFrames(d.video),dirty=dirtyDirectorEdit(cut,d);
       directorLiveDraft=dirty?d:null;sizeDirectorTimeline(cut,d);updateRuler();
       directorEditPanel.style.display="block";
       directorEditPanel.append(node("strong","Голос · кліпи з оригіналу"));
       clipStrip.style.display="block";
       directorClipRow(clipStrip,cut,d,"video",frames);
       directorClipRow(directorEditPanel,cut,d,"audio",frames);
       loadDirectorWaveform(cut);
       const waveform=directorWaveforms.get(cut.source_asset_id);
       if(waveform?.loading)directorEditPanel.append(node("small","Завантаження хвильової форми оригіналу…"));
       if(waveform?.error){const retry=node("button","Повторити завантаження хвильової форми");retry.type="button";retry.onclick=()=>{directorWaveforms.delete(cut.source_asset_id);paintDirectorClips();};directorEditPanel.append(node("small",waveform.error),retry);}
       directorEditPanel.append(node("small","Краї — trim · ⌘/Ctrl + край — Fade · права кнопка — інструменти · Shift — виділення · "+({pointer:"Курсор",range:"Виділення",scissors:"Ножиці",glue:"Склеїти"}[directorTool])));
       const link=node("input","");link.type="checkbox";link.checked=d.linked;link.disabled=!mediaEditable;
       link.onchange=()=>{if(busy){link.checked=d.linked;return;}if(link.checked&&!directorLinked(d.video,d.audio)){status("Для зв’язування межі й позиції аудіо мають збігатися з відео.");link.checked=false;return;}storeDirectorEdit(cut,{...d,linked:link.checked});paintDirectorClips();};
       const linkLabel=node("label"," Зв’язати відео і звук");linkLabel.style.cssText="display:flex;gap:6px;align-items:center;margin:5px 0";link.style.cssText="width:auto;margin:0";linkLabel.prepend(link);directorEditPanel.append(linkLabel);
       directorEditPanel.append(node("small","Тривалість монтажу: "+(frames/30).toFixed(2)+" с"));
       const sel=directorSelected;
       if(sel){
         const r=(sel.track==="video"?d.video:d.audio)[sel.i];
         if(r){
           const controls=node("div","");controls.style.cssText="display:flex;gap:6px;flex-wrap:wrap;align-items:center";
           controls.append(node("small",(sel.track==="video"?"V":"A")+(sel.i+1)+" · джерело "+(r.start_frame/30).toFixed(3)+"–"+(r.end_frame/30).toFixed(3)+" с"));
           if(sel.track==="audio"){
             for(const [key,name,min,max,step] of [["gain_db","dB",-24,12,.5],["fade_in_ms","Fade In, мс",0,1000,1],["fade_out_ms","Fade Out, мс",0,1000,1]]){
               const input=node("input","");input.type="number";input.min=String(min);input.max=String(max);input.step=String(step);input.value=String(r[key]);input.style.width="75px";input.disabled=!mediaEditable;
               if(key==="gain_db")input.dataset.directorGain="1";
               input.onchange=()=>{if(busy){input.value=String(r[key]);return;}if(!input.checkValidity()||input.value===""){input.value=String(r[key]);return;}const next={...d,audio:d.audio.map((a,j)=>j===sel.i?{...a,[key]:Number(input.value)}:a)};commitDirectorEdit(cut,next);};
               controls.append(node("label",name),input);
             }
           }
           directorEditPanel.append(controls);
         }
       }
       const note=node("p",dirty?(!Array.isArray(cut.audio_ranges)?"Старий монтаж: застосуйте нові мікрофейди та редагування.":"Чернетка змін · Live Preview читає оригінал; застосування оновить субтитри та готовий MP4."):"Монтаж синхронізовано з MP4.");
       const apply=node("button","Застосувати зміни кліпів");apply.type="button";apply.dataset.mpWordTake=dirty&&mediaEditable?"ready":"pending";apply.disabled=!dirty||busy||!mediaEditable;
       apply.onclick=()=>void action(async()=>{await applyDirectorTimeline();});
       const reset=node("button","Скасувати незастосовані зміни");reset.type="button";reset.dataset.mpWordTake=dirty&&mediaEditable?"ready":"pending";reset.disabled=!dirty||busy||!mediaEditable;
       reset.onclick=()=>{if(busy)return;commitDirectorEdit(cut,baseDirectorEdit(cut));};
       const listen=node("button","▶ Голос з курсора");listen.type="button";listen.dataset.mpWordTake="ready";listen.disabled=busy;
       listen.title="Відтворити тільки голосову доріжку";
       listen.onclick=()=>{if(busy)return;const c=audioControls[0],end=timelineSeconds();if(c&&projectCursor<end)void playTimelinePreview(c.preview,projectCursor,note,end);};
       directorEditPanel.append(note,apply,reset,listen);
       if(dirty)paintTransport();
     };
     hasPendingDirectorEdit=()=>{
       const cut=directorCuts.get(videoBackgroundAsset?.asset_id);
       return !!cut&&directorDraft?.asset_id===cut.asset_id&&dirtyDirectorEdit(cut,directorDraft);
     };
     const playhead=node("div","");playhead.style.cssText="position:absolute;top:0;bottom:0;width:2px;background:#fff;left:0;pointer-events:none";videoLane.append(playhead);trackContent.append(videoLane);
     for(const [label,vol] of [["Голос",1],["Музика",0.25]]){
       const area=node("div","");area.style.cssText="margin-top:10px;padding:8px;background:#253244;border-radius:6px";
       const file=node("input","");file.type="file";file.accept="audio/*,.m4a";file.style.cssText="display:none";
       const upload=node("button","+ "+label);upload.type="button";upload.onclick=()=>file.click();
       const info=node("span"," Аудіо не вибрано");const preview=node("audio","");preview.preload="metadata";
       const number=(value,min,max,step)=>{const i=node("input","");i.type="number";i.value=String(value);i.min=String(min);i.max=String(max);i.step=String(step);i.style.cssText="width:64px!important;padding:3px";return i;};
       const start=number(0,0,36000,"any"),length=number(8,0.1,MAX_PROJECT_SECONDS,"any"),volume=number(vol,0,2,0.05),fade_in=number(0.5,0,10,0.1),fade_out=number(1,0,10,0.1);
       const offset=number(0,0,MAX_PROJECT_SECONDS,"any"),rate=number(1,.5,2,.05);
       const initialDb=Math.round(20*Math.log10(vol)*2)/2;
       // The canonical value remains signed dB for preview and export.
       volume.type="range";volume.min="-60";volume.max="6";volume.step=".05";volume.value=String(initialDb);
       const volumeSlider=node("input","");
       volumeSlider.type="range";volumeSlider.min="-120";volumeSlider.max="120";volumeSlider.step="1";
       volumeSlider.style.cssText="width:100%!important;min-width:100px;margin:0;accent-color:#5eead4";
       volumeSlider.setAttribute("aria-label",label+" — гучність усієї доріжки; нуль посередині");
       const volumeScale=node("div","");
       volumeScale.style.cssText="display:flex;flex-direction:column;gap:3px;flex:1;min-width:150px;max-width:360px";
       const volumeTicks=node("div","");
       volumeTicks.style.cssText="display:grid;grid-template-columns:repeat(3,1fr);font-size:11px;opacity:.85";
       for(const [title,align] of [["−60 дБ","left"],["0 дБ","center"],["+6 дБ","right"]]){
         const tick=node("span",title);tick.style.textAlign=align;volumeTicks.append(tick);
       }
       volumeScale.append(volumeSlider,volumeTicks);
       const volumeReadout=node("strong",""),volumeReset=node("button","0 дБ");
       volumeReset.type="button";volumeReset.title="Відновити початкову гучність";
       volumeReadout.style.cssText="min-width:76px;text-align:right;font-variant-numeric:tabular-nums";
       function syncVolumeReadout(){
         const db=Number(volume.value);
         volumeSlider.value=String(trackVolumePosition(db));
         const formatted=db.toFixed(2).replace(/(\.\d)0$/,"$1");
         volumeReadout.textContent=(db>0?"+":"")+formatted+" дБ";
         volumeSlider.setAttribute("aria-valuetext",volumeReadout.textContent);
       }
       function updateTrackVolume(){
         syncVolumeReadout();
         const c=audioControls.find(c=>c.preview===preview);
         if(c?.previewGain)c.previewGain.gain.value=trackDbToGain(Number(volume.value));
         drawLane();
       }
       const lane=node("canvas","");lane.width=1000;lane.height=100;lane.style.cssText="width:100%;height:88px;display:block;touch-action:none;cursor:grab;background:#111827;border-radius:4px;margin:6px 0";
       let total=0,peaks=[],url,clipDrag=null,spliceRanges=[],wordDrag=null,laneTime=0,selectedClipId=null,baseRanges=[],selectedBaseKey=null,headerGesture=null;
       let editTool="pointer",rangeDrag=null,rangeSelection=null,glueFirst=null,contextMenu=null;
       const isMusic=label==="Музика";
       let musicState=null,musicEpoch=0,musicSerial=0,musicLoading=false;
       if(isMusic){fade_in.step="0.01";fade_out.step="0.01";}
       const musicScope=endpoint+"?revision="+t.revision;
       const musicSaveInfo=node("small","");
       musicSaveInfo.style.cssText="display:block;color:#a7f3d0;margin:3px 0";
       let musicSaveSequence=0;
       function musicSettings(){
         const controls={start,length,offset,rate,volume,fade_in,fade_out};
         if(!Object.values(controls).every(x=>x.value!==""&&x.checkValidity()))return null;
         return {version:1,values:Object.fromEntries(Object.entries(controls).map(([k,x])=>[k,x.value])),
                 projectDuration:duration.checkValidity()?duration.value:null};
       }
       function musicSave(full=false){
         if(!isMusic||!musicState||musicLoading)return Promise.resolve();
         const settings=musicSettings();
         if(!settings)return Promise.resolve();
         const sequence=++musicSaveSequence;
         musicSaveInfo.textContent="Збереження музики…";
         const audio=full?musicStorageAudio(musicState):null;
         return musicStorage(musicScope,full?"full":"settings",audio,settings).then(()=>{
           if(sequence===musicSaveSequence)musicSaveInfo.textContent="Музика та монтаж збережені в цьому браузері";
         }).catch(err=>{
           if(sequence===musicSaveSequence)musicSaveInfo.textContent="Не вдалося зберегти музику: "+err.message+" · не оновлюйте сторінку";
           console.error("Music autosave",err);
         });
       }
       async function restoreMusic(){
         if(!isMusic)return;
         const epoch=musicEpoch;
         musicSaveInfo.textContent="Перевірка збереженої музики…";
         try{
           const record=await musicStorage(musicScope,"read");
           if(epoch!==musicEpoch||!studio.isConnected)return;
           if(!record.audio){musicSaveInfo.textContent="Музика ще не завантажена";return;}
           if(!musicStorageValid(record.audio))throw Error("Збережений музичний монтаж пошкоджений");
           const settings=record.settings;
           if(savedProjectDuration===null&&settings?.version===1&&settings.projectDuration!==null){
             const old=duration.value;duration.value=String(settings.projectDuration);
             if(!duration.checkValidity())duration.value=old;
           }
           const dt=new DataTransfer();dt.items.add(record.audio.sourceFile);file.files=dt.files;
           musicSerial=record.audio.clips.reduce((max,c)=>Math.max(max,Number(/^music-(\d+)$/.exec(c.id)?.[1])||0),0);
           installMusic(record.audio,false);
           const controls={start,length,offset,rate,volume,fade_in,fade_out};
           if(settings?.version===1){
             for(const [key,input] of Object.entries(controls)){
               const value=settings.values?.[key];
               if(value===undefined||!Number.isFinite(Number(value)))continue;
               const old=input.value;input.value=String(value);if(!input.checkValidity())input.value=old;
             }
           }else{
             start.value="0";length.value=String(Math.min(total,Number(duration.value)));
           }
           clamp();musicSaveInfo.textContent="Музику та монтаж відновлено";
           redraw();
         }catch(err){
           if(epoch===musicEpoch){musicSaveInfo.textContent="Не вдалося відновити музику: "+err.message;console.error("Music restore",err);}
         }
       }
       function musicLoopEndLimit(a=Number(start.value)){
         return musicLoopLimit(Number(start.value),Number(offset.value),Number(rate.value),a);
       }
       function commitMusicLoop(a,b,end){
         const first=Math.round(a*44100),last=Math.round(b*44100);
         const target=Math.min(Math.round(end*44100),Math.floor(musicLoopEndLimit(a)*44100));
         if(target<=last){clipInfo.textContent="Loop: межа проєкту 60 с; немає місця для повторення";return;}
         const loop=musicLoop(musicState,first,last,target,musicId);
         selectedClipId=loop.id;rangeSelection=null;glueFirst=null;
         installMusic(loop.state,false);
         const nextLength=Math.max(Number(length.value),target/44100-Number(start.value));
         length.value=String(Math.min(60,nextLength));
         const required=Math.min(60,Math.ceil(Number(offset.value)+Number(length.value)/Number(rate.value)-1e-8));
         if(required>Number(duration.value)){duration.value=String(required);duration.dispatchEvent(new Event("input"));}
         selectClip(loop.id);clipInfo.textContent="Loop · "+((target-first)/44100).toFixed(3)+" с";drawLane();void musicSave(true);
       }
       const canEditRegions=()=>isMusic?!!musicState&&!musicLoading:!voiceManual;
       function musicId(){return "music-"+(++musicSerial);}
       function installMusic(next,save=true){
         const rendered=musicRender(next),wav=musicWav(rendered),nextPeaks=musicPeaks(rendered);
         const nextUrl=URL.createObjectURL(new Blob([wav],{type:"audio/wav"}));
         stopTimelinePreview();preview.pause();const previousUrl=url;
         musicState={...next,rendered};url=nextUrl;preview.src=url;
         if(previousUrl)URL.revokeObjectURL(previousUrl);
         total=rendered[0].length/44100;peaks=nextPeaks;
         baseRanges=[{start:0,end:total,asset:"music",layerKey:"music",gain_db:next.baseGain}];
         spliceRanges=next.clips.map(c=>({start:c.position/44100,end:(c.position+c.length)/44100,asset:"music",layerKey:"music",clip:c,layerAt:0,layerCount:rendered[0].length}));
         info.textContent=" "+next.name+" · "+total.toFixed(1)+" с · "+(rendered.length===2?"стерео":"моно")+" · "+next.clips.length+" ділянок";
         syncClipSelection();drawLane();if(save)void musicSave(true);
       }
       function musicUpdateClip(id,changes){
         if(!musicState||!musicState.clips.some(c=>c.id===id))throw Error("Кліп музики застарів");
         const clips=musicState.clips.map(c=>c.id===id?{...c,...changes}:c);
         installMusic({...musicState,clips});
       }
       function musicExport(){
         if(!musicState||musicLoading)throw Error("Дочекайтеся декодування музики");
         const a=Math.max(0,Math.round(Number(start.value)*44100));
         const b=Math.min(musicState.rendered[0].length,a+Math.round(Number(length.value)*44100));
         if(b<=a)throw Error("Некоректні межі музики");
         return {file:new File([musicWav(musicState.rendered,a,b)],"music_montage.wav",{type:"audio/wav"}),start:0,length:(b-a)/44100};
       }
       const regionTools=node("span","");
       regionTools.style.cssText="font-size:12px;color:#a7f3d0";
       const toolNames={pointer:"Курсор",range:"Виділення",scissors:"Ножиці",glue:"Склеїти"};
       function updateToolLabel(){regionTools.textContent="Інструмент: "+toolNames[editTool]+" · права кнопка миші";}
       function chooseTool(tool){stopTimelinePreview();editTool=tool;glueFirst=null;updateToolLabel();drawLane();}
       function rangeBase(){
         if(!rangeSelection||rangeSelection.end-rangeSelection.start<1985/44100||!canEditRegions())return null;
         if(spliceRanges.some(r=>r.projectMoved&&r.start<rangeSelection.end&&r.end>rangeSelection.start))return null;
         return baseRanges.find(r=>rangeSelection.start>=r.start-1e-8&&rangeSelection.end<=r.end+1e-8)||null;
       }
       function playbackBounds(){return selectedPlaybackBounds({start:Number(start.value),length:Number(length.value),offset:Number(offset.value),rate:Number(rate.value)},rangeSelection,timelineSeconds());}
       updateToolLabel();
       function sourceAt(e){
         const s=Number(start.value),len=Number(length.value),r=Number(rate.value),o=Number(offset.value);
         return Math.max(s,Math.min(s+len,s+(lanePoint(e)-o)*r));
       }
       function regionLayerAt(source){
         return baseRanges.find(r=>source>=r.start&&source<r.end)||baseRanges.find(r=>Math.abs(source-r.end)<1/44100);
       }
       function regionBounds(base,a,b){
         const at=Math.round(base.start*44100),total=Math.round((base.end-base.start)*44100);
         return {start:Math.max(0,Math.min(total,Math.round(a*44100)-at)),end:Math.max(0,Math.min(total,Math.round(b*44100)-at))};
       }
       function visibleSegment(source,base){
         const cuts=[base.start,base.end];
         for(const r of spliceRanges){if(r.layerKey===base.layerKey&&r.clip){cuts.push(r.start,r.end);}}
         const sorted=[...new Set(cuts)].sort((a,b)=>a-b);
         for(let i=0;i<sorted.length-1;i++)if(source>=sorted[i]&&source<sorted[i+1])return {start:sorted[i],end:sorted[i+1],base};
         return null;
       }
       async function createRegion(base,a,b,operation="isolate",split=null){
         if(!base||!canEditRegions())throw Error("Спочатку додайте редаговане аудіо");
         const bounds=regionBounds(base,a,b);
         if(bounds.end-bounds.start<1985)throw Error("Виділіть щонайменше 45 мс");
         if(isMusic){
           const splitAt=split===null?null:regionBounds(base,split,split).start;
           const result=musicPartition(musicState,bounds.start,bounds.end,splitAt,operation==="cut",musicId);
           selectedClipId=result.ids[0];selectedBaseKey="music";rangeSelection=null;glueFirst=null;
           installMusic({...musicState,clips:result.clips});
           selectClip(result.ids[0]);gainPanel.hidden=false;syncGainPanel();
           if(operation!=="split")rangeSelection={start:bounds.start/44100,end:bounds.end/44100};
           clipInfo.textContent=operation==="cut"?"Ділянку вирізано; на її місці тиша":operation==="split"?"Ділянку розділено":operation==="glue"?"Ділянки склеєно":"Створено кліп музики";
           drawLane();return {clipId:result.ids[0]};
         }
         const old=voiceRecords.get(base.layerKey);
         if(!old||old.asset_id!==base.asset)throw Error("Аудіофрагмент застарів");
         const request={revision:t.revision,layer_key:base.layerKey,asset_id:old.asset_id,...bounds,operation};
         if(split!==null)request.split_at=regionBounds(base,split,split).start;
         const m=await api(endpoint+"/voice/timeline-region","POST",request);
         const ids=m.created_clip_ids||[];
         if(!ids.length||!ids.every(id=>m.montage?.clips.some(c=>c.id===id)))throw Error("Сервер не підтвердив створення ділянки");
         if(!carryVoiceTiming(old,m,operation))carryEditedVoiceTiming(old,m);
         voiceRecords.set(base.layerKey,m);voiceMixSignature="";
         rangeSelection=null;glueFirst=null;selectedClipId=ids[0];selectedBaseKey=base.layerKey;
         disposeVoiceAudition();await refreshVoiceMix();
         if(voiceMixSignature!==currentVoiceSignature())throw Error("Монтаж збережено, але WAV ще не оновлено");
         selectClip(ids[0]);gainPanel.hidden=false;syncGainPanel();
         const created=m.montage.clips.find(c=>c.id===ids[0]);
         // Reuse the selected interval after converting it into a clip.
         if(operation==="isolate"||operation==="glue"||operation==="cut"){
           rangeSelection={start:base.start+created.position/44100,end:base.start+(created.position+created.length)/44100};
           drawLane();
         }
         clipInfo.textContent=operation==="cut"?"Ділянку вирізано; на її місці тиша":operation==="split"?"Ділянку розділено на два кліпи":operation==="glue"?"Ділянки склеєно в один кліп":"Виділену ділянку перетворено на кліп";
         return {meta:m,clipId:ids[0]};
       }
       function closeToolMenu(){if(contextMenu){contextMenu.remove();contextMenu=null;}}
       lane.oncontextmenu=e=>{
         e.preventDefault();e.stopPropagation();closeToolMenu();
         const menu=node("div","");contextMenu=menu;
         menu.style.cssText="position:fixed;z-index:10000;min-width:190px;max-width:min(420px,calc(100vw - 16px));max-height:calc(100vh - 16px);overflow:auto;box-sizing:border-box;overflow-wrap:anywhere;background:#253244;color:#fff;border:1px solid #718096;border-radius:6px;padding:5px;box-shadow:0 6px 20px #0006;display:grid;gap:3px";
         menu.style.left=Math.max(0,Math.min(e.clientX,window.innerWidth-220))+"px";
         menu.style.top=Math.max(0,Math.min(e.clientY,window.innerHeight-275))+"px";
         function fitMenu(){const rect=menu.getBoundingClientRect();menu.style.left=Math.max(8,Math.min(e.clientX,window.innerWidth-rect.width-8))+"px";menu.style.top=Math.max(8,Math.min(e.clientY,window.innerHeight-rect.height-8))+"px";}
         for(const [key,name] of Object.entries(toolNames)){
           if(!canEditRegions()&&!["pointer","range"].includes(key))continue;
           const btn=node("button",(editTool===key?"✓ ":"")+name);btn.type="button";btn.style.cssText="text-align:left;padding:7px";
           btn.onclick=()=>{chooseTool(key);closeToolMenu();};menu.append(btn);
         }
         const rect=lane.getBoundingClientRect(),p=lanePoint(e),s=Number(start.value),len=Number(length.value),speed=Number(rate.value),o=Number(offset.value);
         const source=s+(p-o)*speed,body=(e.clientY-rect.top)/Math.max(1,rect.height)>=.24;
         const clicked=body?clipAtContextPoint(spliceRanges,source,s,s+len):null;
         const interval=contextManualInterval(clicked,body?rangeSelection:null,source,e.shiftKey);
         // Resolve the actual right-click target, not a stale selectedClipId.
         if(clicked&&interval?.layerKey){rangeSelection=null;selectedBaseKey=clicked.layerKey;selectClip(clicked.clip.id);}
         const hit=clicked||spliceRanges.find(r=>r.clip?.id===selectedClipId),selection=rangeSelection&&{...rangeSelection},selectedBase=rangeBase();
         if(canEditRegions()){
           const isolate=node("button","Створити кліп із виділення");isolate.type="button";isolate.disabled=busy||!selectedBase||!selection;
           isolate.onclick=()=>{closeToolMenu();if(selectedBase&&selection)void action(()=>createRegion(selectedBase,selection.start,selection.end));};menu.append(isolate);
           const cut=node("button","Вирізати вибране (тиша)");cut.type="button";cut.disabled=busy||!(selectedBase&&selection)&&!hit;
           cut.onclick=()=>{closeToolMenu();if(selectedBase&&selection){void action(()=>createRegion(selectedBase,selection.start,selection.end,"cut"));return;}const base=baseRanges.find(r=>r.layerKey===hit?.layerKey);if(base&&hit){const a=hit.projectMoved?(hit.layerAt+hit.clip.position)/44100:hit.start;void action(()=>createRegion(base,a,a+hit.clip.length/44100,"cut"));}};menu.append(cut);
         }
         if(!isMusic){
           const choices=manualChoices(interval);
           const bind=node("button","Синхронізувати з анімацією");bind.type="button";bind.disabled=busy||!choices.length;
           bind.onclick=()=>{
             const picker=node("select","");picker.style.cssText="width:100%;min-width:0;max-width:100%;color:#18212e";
             choices.forEach((choice,i)=>{const layer=layers.indexOf(choice.l)+1;const option=node("option",(choice.missing?"⚠ ":choice.manual?"✋ ":"")+"«"+choice.word+"» · слово "+(choice.index+1)+" · шар "+layer);option.value=String(i);picker.append(option);});
             const p=trackParams(audioControls[0]),projectA=p.offset+(interval.start-p.start)/p.rate,projectB=p.offset+(interval.end-p.start)/p.rate;
             const title=node("small",(interval.clipWord?"Кліп «"+interval.clipWord+"»":"Виділення")+": "+projectA.toFixed(3)+"–"+projectB.toFixed(3)+" с · виберіть слово");
             const confirm=node("button","Прив’язати");confirm.type="button";
             const cancel=node("button","Назад");cancel.type="button";cancel.onclick=closeToolMenu;
             const conflictInfo=node("small","");conflictInfo.style.cssText="color:#f5b942;white-space:normal;overflow-wrap:anywhere;display:none";
             let approved=null;
             function resetConflict(){approved=null;conflictInfo.textContent="";conflictInfo.style.display="none";confirm.textContent="Прив’язати";fitMenu();}
             picker.onchange=resetConflict;
             confirm.onclick=()=>{
               try{
                 const choice=choices[Number(picker.value)],result=applyManualWord(choice,interval,approved);
                 if(result.conflicts){
                   const scope=manualScope(choice.l),words=choice.l.text.trim().split(/\s+/);
                   const describe=result.conflicts.map(c=>{
                     const a=p.offset+(scope.start+c.bounds[0]-p.start)/p.rate,b=p.offset+(scope.start+c.bounds[1]-p.start)/p.rate;
                     return "«"+words[c.index]+"» ("+a.toFixed(3)+"–"+b.toFixed(3)+" с)";
                   });
                   conflictInfo.textContent="Конфлікт із ручними мітками: "+describe.join(", ")+". Якщо підтвердите заміну, ці слова знову потребуватимуть прив’язки. Інші мітки залишаться.";
                   conflictInfo.style.display="block";approved=JSON.stringify(result.conflicts);
                   confirm.textContent="Замінити конфліктні прив’язки";fitMenu();return;
                 }
                 clipInfo.textContent="✓ «"+choice.word+"» прив’язано вручну · "+projectA.toFixed(3)+"–"+projectB.toFixed(3)+" с"+(result.removed.length?" · скинуто конфліктних міток: "+result.removed.length:"");
                 closeToolMenu();drawLane();
               }catch(err){resetConflict();conflictInfo.textContent=err.message;conflictInfo.style.display="block";fitMenu();}
             };
             menu.replaceChildren(title,picker,conflictInfo,confirm,cancel);fitMenu();picker.focus();
           };
           if(!choices.length){
             const reason=clicked?.clip.muted?"Ця ділянка вирізана (тиша)":interval?"Не знайдено відповідного текстового блока з анімацією. Перевірте озвучення та ефект.":"Натисніть правою кнопкою на кліп або виділіть слово через Shift";
             bind.title=reason;const hint=node("small",reason);hint.style.cssText="max-width:250px;white-space:normal;color:#f5b942";menu.append(bind,hint);
           }else menu.append(bind);
         }
         const dismiss=node("button","Закрити");dismiss.type="button";dismiss.onclick=closeToolMenu;menu.append(dismiss);
         document.body.append(menu);fitMenu();menu.onkeydown=ev=>{if(ev.key==="Escape"){closeToolMenu();lane.focus();}};
         menu.querySelector("button")?.focus();
         document.addEventListener("pointerdown",ev=>{if(contextMenu===menu&&!menu.contains(ev.target))closeToolMenu();},{once:true,capture:true});
       };
       const clipInfo=node("span","");clipInfo.style.cssText="display:block;color:#f5b942;font-size:12px";
       const deleteClipButton=node("button","Видалити кліп");deleteClipButton.type="button";deleteClipButton.disabled=true;deleteClipButton.dataset.mpWordTake="pending";
       const gainButton=node("button","Гучність основного аудіо"),gainPanel=node("div",""),gainTitle=node("strong",""),gainSlider=node("input",""),gainValue=node("span",""),gainApply=node("button","Застосувати"),gainReset=node("button","0 дБ");
       gainButton.type=gainApply.type=gainReset.type="button";gainPanel.hidden=true;
       gainPanel.style.cssText="margin:5px 0;padding:8px;border:1px solid #aab4c3;border-radius:6px";
       gainSlider.type="range";gainSlider.min="-24";gainSlider.max="12";gainSlider.step="0.5";gainSlider.value="0";
       gainSlider.style.cssText="flex:1;min-width:100px;max-width:320px";
       const gainRow=node("div","");gainRow.style.cssText="display:flex;align-items:center;gap:8px;flex-wrap:wrap";
       gainRow.append(gainSlider,gainValue,gainReset,gainApply);gainPanel.append(gainTitle,gainRow,node("small","Незалежна гучність. 0 дБ — оригінал; надмірне підсилення може спричинити кліпінг."));
       function gainTarget(){
         const hit=spliceRanges.find(r=>r.clip?.id===selectedClipId);
         if(hit)return {...hit,clipId:hit.clip.id,gain:hit.clip.gain_db??0,name:"Кліп «"+hit.clip.word+"»"};
         if(rangeSelection&&rangeSelection.end>rangeSelection.start){
           const base=rangeBase();
           return base?{...base,clipId:null,gain:0,name:"Виділена ділянка",selection:{...rangeSelection}}:null;
         }
         const base=baseRanges.find(r=>r.layerKey===selectedBaseKey)||baseRanges[0];
         return base?{...base,clipId:null,gain:base.gain_db??0,name:"Основне аудіо"+(baseRanges.length>1?" · фрагмент "+(baseRanges.indexOf(base)+1):"")}:null;
       }
       function updateGainValue(){const n=Number(gainSlider.value);gainValue.textContent=(n>0?"+":"")+n.toFixed(1)+" дБ";}
       gainSlider.oninput=updateGainValue;gainReset.onclick=()=>{gainSlider.value="0";updateGainValue();};
       function syncGainPanel(){
         const target=canEditRegions()?gainTarget():null;
         gainButton.dataset.mpWordTake=target?"ready":"pending";gainButton.disabled=busy||!target;
         gainApply.dataset.mpWordTake=target?"ready":"pending";gainApply.disabled=busy||!target;
         gainButton.textContent=target?.selection?"Гучність виділення":target?.clipId?"Гучність кліпу":"Гучність основного аудіо";
         if(!target){gainPanel.hidden=true;return;}
         const muted=!!target.clip?.muted;
         gainTitle.textContent=target.name+(muted?" · вирізано (тиша)":"");
         gainApply.disabled=busy||muted;gainApply.dataset.mpWordTake=muted?"pending":"ready";
         gainSlider.disabled=muted;gainReset.disabled=muted;
         gainSlider.value=String(target.gain);updateGainValue();
       }
       gainButton.onclick=()=>{if(!gainTarget()||busy)return;gainPanel.hidden=!gainPanel.hidden;syncGainPanel();};
       gainApply.onclick=()=>{const target=gainTarget(),db=Number(gainSlider.value);
         if(!target||target.clip?.muted||busy||!canEditRegions()||!gainSlider.checkValidity()||db===target.gain)return;
         void action(async()=>{
           if(isMusic){
             let clipId=target.clipId;
             if(target.selection)clipId=(await createRegion(target,target.selection.start,target.selection.end)).clipId;
             if(clipId)musicUpdateClip(clipId,{gain_db:db});
             else installMusic({...musicState,baseGain:db});
             clipInfo.textContent=target.name+" · "+(db>0?"+":"")+db+" дБ";return;
           }
           let old=voiceRecords.get(target.layerKey),clipId=target.clipId;
           if(!old||old.asset_id!==target.asset)throw Error("Аудіофрагмент застарів");
           if(target.selection){
             const created=await createRegion(target,target.selection.start,target.selection.end);
             old=created.meta;clipId=created.clipId;
           }
           const m=await api(endpoint+"/voice/timeline-gain","POST",{revision:t.revision,layer_key:target.layerKey,asset_id:old.asset_id,clip_id:clipId,gain_db:db});
           const confirmed=clipId?m.montage?.clips.find(c=>c.id===clipId)?.gain_db:m.montage?.base_gain_db;
           if(confirmed!==db)throw Error("Сервер не підтвердив гучність");
           const unchanged=carryVoiceTiming(old,m,"gain")||carryEditedVoiceTiming(old,m);
           voiceRecords.set(target.layerKey,m);voiceMixSignature="";disposeVoiceAudition();
           await refreshVoiceMix();if(voiceManual||voiceMixSignature!==currentVoiceSignature())throw Error("Гучність збережено, але WAV ще не оновлено");
           clipInfo.textContent=target.name+" · "+(db>0?"+":"")+db+" дБ"+(unchanged?" · таймкоди збережено":"");status(clipInfo.textContent);
         },gainApply);
       };
       lane.tabIndex=0;lane.setAttribute("aria-label",label+" — монтажна доріжка");
       function deletionTarget(){
         if(rangeSelection&&rangeSelection.end>rangeSelection.start){
           const base=rangeBase();
           return base?{base,start:rangeSelection.start,end:rangeSelection.end}:null;
         }
         const hit=spliceRanges.find(r=>r.clip?.id===selectedClipId&&!r.clip.muted);
         const base=baseRanges.find(r=>r.layerKey===hit?.layerKey);
         return hit&&base?{base,start:hit.projectMoved?(hit.layerAt+hit.clip.position)/44100:hit.start,end:hit.projectMoved?(hit.layerAt+hit.clip.position+hit.clip.length)/44100:hit.end}:null;
       }
       function syncClipSelection(){
         const hit=spliceRanges.find(r=>r.clip?.id===selectedClipId);
         if(!hit)selectedClipId=null;
         const target=canEditRegions()&&deletionTarget();
         deleteClipButton.disabled=busy||!target;
         deleteClipButton.dataset.mpWordTake=target?"ready":"pending";
         deleteClipButton.textContent=rangeSelection?"Видалити виділення":hit&&!hit.clip.muted?"Видалити «"+hit.clip.word+"»":"Видалити кліп";
         syncGainPanel();
       }
       function selectClip(id){selectedClipId=id;syncClipSelection();drawLane();}
       function deleteSelectedClip(){
         if(busy||!canEditRegions()||wordDrag||clipDrag||rangeDrag)return;
         const target=deletionTarget();if(!target)return;
         void action(async()=>{
           await createRegion(target.base,target.start,target.end,"cut");
           rangeSelection=null;selectedClipId=null;glueFirst=null;syncClipSelection();gainPanel.hidden=true;drawLane();
           clipInfo.textContent="Ділянку видалено · на її місці тиша";status(clipInfo.textContent);
         });
       }
       deleteClipButton.onclick=deleteSelectedClip;
       lane.onkeydown=e=>{if((e.key==="Delete"||e.key==="Backspace")&&!busy&&deletionTarget()){e.preventDefault();e.stopPropagation();deleteSelectedClip();}};
       function clipFades(c){
         const def=Math.min(Math.round(44100*.004),Math.floor(c.length/4));
         let a=c.fade_in_samples??def,b=c.fade_out_samples??def;
         if(a+b>c.length){a=Math.round(c.length*a/(a+b));b=c.length-a;}
         return [a,b];
       }
       const drawLane=(time=laneTime)=>{
         laneTime=time;syncVolumeReadout();
         syncFragmentButton();
         const ctx=lane.getContext("2d"),w=lane.width,h=lane.height,d=timelineSeconds()||8,s=Number(start.value),len=Number(length.value),speed=Number(rate.value),o=Number(offset.value),x=o/d*w,cw=len/speed/d*w,header=24,body=h-header;
         const grip=Math.min(10*w/Math.max(1,lane.getBoundingClientRect().width),cw/3);
         ctx.fillStyle="#111827";ctx.fillRect(0,0,w,h);
         if(total&&cw>0){
           ctx.save();ctx.beginPath();ctx.rect(x,0,cw,h);ctx.clip();
           ctx.fillStyle="#24545c";ctx.fillRect(x,header,cw,body);
           ctx.fillStyle="#86d5cd";
           for(let i=0;i<500;i++){
             const source=s+i/500*len,gain=timelineTrackAt({start:s,length:len,offset:o,rate:speed,volume:trackDbToGain(Number(volume.value)),fade_in:Number(fade_in.value),fade_out:Number(fade_out.value)},o+i/500*len/speed)?.gain??0,p=Math.min(1,(peaks[Math.max(0,Math.min(499,Math.floor(source/total*500)))]||0)*gain);
             ctx.fillRect(x+i*cw/500,header+body/2-p*body*.4,Math.max(1,cw/500-1),p*body*.8);
           }
           for(const r of spliceRanges){
             const left=Math.max(s,r.start),right=Math.min(s+len,r.end);
             if(right<=left)continue;
             const px=x+(left-s)/speed/d*w,pw=(right-left)/speed/d*w;
             ctx.fillStyle=r.clip?.muted?"#111827":r.clip?.kind==="region"?"#60a5fa":r.clip?"#f5b942":"#f5b94266";ctx.fillRect(px,header,pw,body);
             if(r.clip?.muted){ctx.fillStyle="#94a3b8";ctx.font="11px sans-serif";if(pw>32)ctx.fillText("Тиша",px+4,h-7,pw-8);continue;}
             if(r.clip){
               const g=Math.min(10*w/Math.max(1,lane.getBoundingClientRect().width),pw/3);
               ctx.fillStyle="#ffe0a1";if(left===r.start)ctx.fillRect(px,header,g,body);if(right===r.end)ctx.fillRect(px+pw-g,header,g,body);
               ctx.fillStyle="#805415";
               if(g>3){if(left===r.start)ctx.fillRect(px+g/2,header+body/2-9,1.5,18);if(right===r.end)ctx.fillRect(px+pw-g/2,header+body/2-9,1.5,18);}
               for(let i=0;i<Math.max(1,Math.floor(pw/2));i++){
                 const src=left+(right-left)*i/Math.max(1,Math.floor(pw/2)),gain=timelineTrackAt({start:s,length:len,offset:o,rate:speed,volume:trackDbToGain(Number(volume.value)),fade_in:Number(fade_in.value),fade_out:Number(fade_out.value)},o+(src-s)/speed)?.gain??0,p=Math.min(1,(peaks[Math.max(0,Math.min(499,Math.floor(src/total*500)))]||0)*gain);
                 ctx.fillRect(px+i*2,header+body/2-p*body*.34,1,p*body*.68);
               }
               const [fi,fo]=clipFades(r.clip),fullWidth=r.clip.length/44100/speed/d*w,fullX=x+(r.start-s)/speed/d*w;
               ctx.save();ctx.beginPath();ctx.rect(px,header,pw,body);ctx.clip();
               ctx.fillStyle="#11182755";ctx.strokeStyle="#fff";ctx.lineWidth=1.5;
               for(const [a,b] of [[fullX,fullX+fi/r.clip.length*fullWidth],[fullX+fullWidth,fullX+fullWidth-fo/r.clip.length*fullWidth]]){
                 if(Math.abs(b-a)<.1)continue;
                 ctx.beginPath();ctx.moveTo(a,header);ctx.lineTo(b,header);ctx.lineTo(a,h);ctx.closePath();ctx.fill();
                 ctx.beginPath();ctx.moveTo(a,h);ctx.lineTo(b,header);ctx.stroke();
               }
               if(r.clip.loop_period){ctx.strokeStyle="#fff";ctx.setLineDash([4,3]);for(let k=r.clip.loop_period;k<r.clip.length;k+=r.clip.loop_period){const xx=fullX+k/r.clip.length*fullWidth;ctx.beginPath();ctx.moveTo(xx,header);ctx.lineTo(xx,h);ctx.stroke();}ctx.setLineDash([]);}
               ctx.restore();
               if(isMusic&&right===r.end&&pw>12){
                 ctx.fillStyle="#1e3a8a";ctx.fillRect(px+pw-10,header,10,14);
                 ctx.fillStyle="#fff";ctx.font="12px sans-serif";ctx.fillText("↻",px+pw-10,header+11,10);
               }
               ctx.fillStyle="#111827";ctx.font="12px sans-serif";if(pw>22)ctx.fillText(r.clip.word+(r.clip.gain_db?" · "+(r.clip.gain_db>0?"+":"")+r.clip.gain_db+" дБ":""),px+6,h-7,pw-10);
               ctx.strokeStyle=r.clip.id===selectedClipId?"#ffffff":"#fff0b8";ctx.lineWidth=r.clip.id===selectedClipId?3:1;ctx.strokeRect(px+1.5,header+1.5,Math.max(0,pw-3),body-3);ctx.lineWidth=1;
             }
           }
           const mark=rangeSelection||glueFirst;
           if(mark){const a=Math.max(s,mark.start),b=Math.min(s+len,mark.end);if(b>a){const px=x+(a-s)/speed/d*w,pw=(b-a)/speed/d*w;ctx.fillStyle="#a78bfa99";ctx.fillRect(px,header,pw,body);ctx.strokeStyle="#ddd6fe";ctx.lineWidth=2;ctx.strokeRect(px,header,pw,body);ctx.lineWidth=1;}}
           if(isMusic){
             // Draw explicit track fade envelopes over the complete montage.
             const span=len/speed,fi=Math.min(span,Number(fade_in.value)||0),fo=Math.min(span,Number(fade_out.value)||0);
             ctx.fillStyle="#0f172a77";ctx.strokeStyle="#5eead4";ctx.lineWidth=2;
             for(const [a,b] of [[x,x+fi/d*w],[x+cw,x+cw-fo/d*w]]){
               if(Math.abs(b-a)<.1)continue;
               ctx.beginPath();ctx.moveTo(a,header);ctx.lineTo(b,header);ctx.lineTo(a,h);ctx.closePath();ctx.fill();
               ctx.beginPath();ctx.moveTo(a,h);ctx.lineTo(b,header);ctx.stroke();
             }
             ctx.lineWidth=1;
             for(const xx of [x+3,x+cw-3]){ctx.beginPath();ctx.arc(xx,header+body*.5,4,0,Math.PI*2);ctx.fillStyle="#5eead4";ctx.fill();}
           }
           // Track trim handles and source-slip grip share this canvas, not another waveform.
           ctx.fillStyle="#366b74";ctx.fillRect(x,0,cw,header);
           ctx.fillStyle="#5eead4";ctx.fillRect(x,0,grip,header);ctx.fillRect(x+cw-grip,0,grip,header);
           // Thin full-height markers match the actual edge hit area.
           ctx.fillRect(x,header,Math.min(3,grip),body);ctx.fillRect(x+cw-Math.min(3,grip),header,Math.min(3,grip),body);
           ctx.fillStyle="#fff";ctx.font="12px sans-serif";
           if(cw>grip*2+12)ctx.fillText((isMusic?"↔ ":"")+s.toFixed(2)+" – "+(s+len).toFixed(2)+" с · "+speed.toFixed(2)+"×",x+grip+4,16,cw-grip*2-8);
           if(isMusic&&cw>20){ctx.fillStyle="#0f766e";ctx.fillRect(x+cw-Math.max(13,grip),0,Math.max(13,grip),header);ctx.fillStyle="#fff";ctx.font="14px sans-serif";ctx.fillText("↻",x+cw-12,16,12);}
           ctx.restore();
         }
         // Draw the moving clip outside the original track crop as a ghost.
         if(!isMusic&&wordDrag?.mode==="move"&&wordDrag.projectTarget!==undefined){
           const r=wordDrag.hit,px=x+(r.start-s)/speed/d*w,pw=(r.end-r.start)/speed/d*w;
           ctx.save();ctx.globalAlpha=.88;ctx.fillStyle=r.clip.kind==="region"?"#60a5fa":"#f5b942";ctx.fillRect(px,header,pw,body);
           ctx.strokeStyle="#fff";ctx.lineWidth=2;ctx.strokeRect(px+1,header+1,Math.max(0,pw-2),body-2);
           ctx.fillStyle="#111827";ctx.font="12px sans-serif";if(pw>22)ctx.fillText(r.clip.word,px+5,h-7,pw-10);ctx.restore();
         }
         const looping=wordDrag?.mode==="loop-right"?{end:wordDrag.loopEnd,b:(wordDrag.original.position+wordDrag.original.length)/44100,a:wordDrag.original.position/44100}:clipDrag?.mode==="loop-right"?{end:clipDrag.loopEnd,b:clipDrag.s+clipDrag.len,a:clipDrag.s}:null;
         if(looping&&looping.end>looping.b){
           const from=x+(looping.b-s)/speed/d*w,to=x+(looping.end-s)/speed/d*w;
           ctx.fillStyle="#38bdf877";ctx.fillRect(Math.max(0,from),header,Math.max(0,Math.min(w,to)-Math.max(0,from)),body);
           ctx.fillStyle="#fff";ctx.font="12px sans-serif";
           ctx.fillText("↻ Loop +"+(looping.end-looping.b).toFixed(2)+" с",Math.max(3,Math.min(w-140,from+4)),header+14,136);
         }
         ctx.fillStyle="#fff";ctx.fillRect(time/d*w,0,2,h);
       };
       function lanePoint(e){const rect=lane.getBoundingClientRect();return (e.clientX-rect.left)/rect.width*timelineSeconds();}
       function wordHandle(e){
         const rect=lane.getBoundingClientRect(),d=timelineSeconds(),speed=Number(rate.value),o=Number(offset.value),start=Number(startFieldValue()),end=start+Number(length.value);
         if((e.clientY-rect.top)/Math.max(1,rect.height)<.24)return null;
         if(!rect.width||!d||!speed)return null;
         const x=e.clientX-rect.left;
         if(!isMusic){
           const toX=source=>(o+(source-start)/speed)/d*rect.width;
           const visible=spliceRanges.filter(r=>r.clip&&r.end>start&&r.start<end).map(r=>({
             hit:r,left:Math.max(0,toX(Math.max(start,r.start))),right:Math.min(rect.width,toX(Math.min(end,r.end))),
             leftVisible:r.start>=start-1e-8&&toX(r.start)>=-.25,
             rightVisible:r.end<=end+1e-8&&toX(r.end)<=rect.width+.25
           }));
           return voiceClipHit(x,visible,selectedClipId);
         }
         const hits=[];
         for(const r of spliceRanges){
           if(!r.clip||r.end<=start||r.start>=end)continue;
           const left=(o+(r.start-start)/speed)/d*rect.width,right=(o+(r.end-start)/speed)/d*rect.width;
           const grip=Math.min(12,Math.max(4,(right-left)/3));
           if(r.start>=start&&Math.abs(x-left)<=grip)hits.push({hit:r,mode:"left",distance:Math.abs(x-left)});
           if(r.end<=end&&Math.abs(x-right)<=grip)hits.push({hit:r,mode:"right",distance:Math.abs(x-right)});
           if(x>=Math.max(0,left,(o/d)*rect.width)&&x<=Math.min(rect.width,right,(o+Number(length.value)/speed)/d*rect.width))hits.push({hit:r,mode:"move",distance:100});
         }
         const point=sourceAt(e),overlay=spliceRanges.find(r=>r.clip?.kind==="region"&&point>=r.start&&point<r.end);
         if(overlay?.clip.muted)return null;
         const visible=(overlay?hits.filter(x=>x.hit.clip?.kind==="region"):hits).filter(x=>!x.hit.clip.muted);
         return visible.sort((a,b)=>Number(b.hit.clip?.kind==="region")-Number(a.hit.clip?.kind==="region")||a.distance-b.distance)[0]||null;
       }
       function startFieldValue(){return start.value;}
       function musicCommandTarget(e){
         if(!isMusic||!e.metaKey||!canEditRegions())return null;
         const rect=lane.getBoundingClientRect(),d=timelineSeconds(),speed=Number(rate.value),o=Number(offset.value),s=Number(start.value),end=s+Number(length.value);
         if(!rect.width||!rect.height||!d||!speed)return null;
         const toX=source=>(o+(source-s)/speed)/d*rect.width;
         const regions=spliceRanges.filter(r=>r.clip&&r.end>s&&r.start<end).map(r=>({
           id:r.clip.id,muted:r.clip.muted,left:toX(Math.max(s,r.start)),right:toX(Math.min(end,r.end)),
           leftVisible:r.start>=s-1e-8,rightVisible:r.end<=end+1e-8
         }));
         const command=musicEdgeGesture(e.clientX-rect.left,(e.clientY-rect.top)/rect.height,{left:toX(s),right:toX(end)},regions,selectedClipId);
         if(!command)return null;
         return {...command,hit:command.id===null?null:spliceRanges.find(r=>r.clip?.id===command.id)};
       }
       // A full-width loop/region must not swallow the whole-track drag.
       // Option retains access to its independent clip movement.
       function timelinePointerTarget(e){
         const target=wordHandle(e);
         // A visible region edge keeps priority. A track edge must not become
         // a region move when the pointer lies over the region body.
         if(isMusic&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!e.shiftKey&&target?.mode==="move"&&["left","right"].includes(trackHandle(e)))return null;
         if(!isMusic||e.metaKey||e.altKey||target?.mode!=="move")return target;
         const a=Number(start.value),b=a+Number(length.value),r=target.hit;
         return r.start<=a+1/44100&&r.end>=b-1/44100?null:target;
       }
       function trackHandle(e){
         const rect=lane.getBoundingClientRect(),d=timelineSeconds()||8,speed=Number(rate.value),o=Number(offset.value),len=Number(length.value);
         if(!total||!rect.width||!speed)return null;
         const x=e.clientX-rect.left,left=o/d*rect.width,right=(o+len/speed)/d*rect.width,header=(e.clientY-rect.top)/Math.max(1,rect.height)<.24;
         const edge=trackEdgeMode(x,left,right);
         if(edge)return edge;
         if(x<left||x>right)return null;
         return header&&(!isMusic||e.altKey)?"slip":"move";
       }
       function restoreTrack(c){
         start.value=String(c.s);length.value=String(c.len);offset.value=String(c.o);
         if(c.fi!==undefined)fade_in.value=String(c.fi);if(c.fo!==undefined)fade_out.value=String(c.fo);
         drawLane();
       }
       lane.onpointerdown=e=>{
         if(busy||e.button!==0)return;
         closeToolMenu();
         const rect=lane.getBoundingClientRect(),bodyHit=(e.clientY-rect.top)/Math.max(1,rect.height)>=.24;
         if(!bodyHit&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!e.shiftKey){
           // A short click seeks; a deliberate drag retains the original
           // trim, source slip or whole-track move behavior.
           const mode=trackHandle(e);
           headerGesture={x:e.clientX,y:e.clientY,id:e.pointerId,mode,drag:{p:lanePoint(e),mode,s:Number(start.value),len:Number(length.value),o:Number(offset.value),speed:Number(rate.value),fi:Number(fade_in.value),fo:Number(fade_out.value)}};
           lane.focus({preventScroll:true});e.preventDefault();lane.setPointerCapture(e.pointerId);return;
         }
         if(!total)return;
         const p=lanePoint(e),target=timelinePointerTarget(e);
         if(isMusic&&e.metaKey){
           const command=musicCommandTarget(e);
           if(!command)return;
           stopTimelinePreview();rangeSelection=null;glueFirst=null;
           const mode=command.mode,hit=command.hit;
           if(hit){
             selectClip(hit.clip.id);
             wordDrag={hit,p,original:{...hit.clip},mode,loopEnd:hit.end};
           }else{
             selectClip(null);
             const s=Number(start.value),len=Number(length.value);
             clipDrag={p,mode,s,len,o:Number(offset.value),speed:Number(rate.value),fi:Number(fade_in.value),fo:Number(fade_out.value),loopEnd:s+len};
           }
           lane.focus({preventScroll:true});lane.style.cursor="ew-resize";
           clipInfo.textContent=mode==="loop-right"?"⌘ Loop · тягніть праворуч":mode==="fade-in"?"⌘ Fade In · тягніть праворуч":"⌘ Fade Out · тягніть ліворуч";
           e.preventDefault();lane.setPointerCapture(e.pointerId);drawLane();return;
         }
         if(bodyHit&&(editTool==="range"||e.shiftKey)&&!e.metaKey){
           stopTimelinePreview();
           const source=sourceAt(e);
           e.preventDefault();lane.focus({preventScroll:true});
           selectedClipId=null;glueFirst=null;rangeDrag={anchor:source};
           rangeSelection={start:source,end:source};syncClipSelection();lane.setPointerCapture(e.pointerId);drawLane();return;
         }
         if(canEditRegions()&&bodyHit&&editTool!=="pointer"&&!e.metaKey){
           const source=sourceAt(e),base=regionLayerAt(source);
           if(target?.hit?.projectMoved){clipInfo.textContent="Для переміщеного кліпу використовуйте краї, гучність або Delete.";return;}
           if(!base)return;
           e.preventDefault();lane.focus({preventScroll:true});
           const segment=target?.hit?.clip?.kind==="region"?{start:target.hit.start,end:target.hit.end,base}:visibleSegment(source,base);
           if(!segment)return;
           if(editTool==="scissors"){void action(()=>createRegion(base,segment.start,segment.end,"split",source));return;}
           if(editTool==="glue"){
             if(!glueFirst){glueFirst=segment;clipInfo.textContent="Виберіть другу ділянку для склеювання";drawLane();return;}
             const first=glueFirst;
             if(first.base.layerKey!==base.layerKey){clipInfo.textContent="Склеювання можливе в межах одного голосового фрагмента";glueFirst=null;drawLane();return;}
             if(first.start===segment.start&&first.end===segment.end){glueFirst=null;drawLane();return;}
             void action(()=>createRegion(base,Math.min(first.start,segment.start),Math.max(first.end,segment.end),"glue"));return;
           }
         }
         stopTimelinePreview();rangeSelection=null;
         if(target){
           const {hit}=target;
           const mode=e.metaKey&&target.mode==="left"?"fade-in":e.metaKey&&target.mode==="right"?"fade-out":target.mode;
           if(e.metaKey&&mode==="move"){selectClip(hit.clip.id);lane.focus({preventScroll:true});return;}
           if(mode==="loop-right"&&hit.clip.muted)return;
           selectClip(hit.clip.id);lane.focus({preventScroll:true});
           wordDrag={hit,p,original:{...hit.clip},mode,displayStart:Math.round(hit.start*44100),displayEnd:Math.round(hit.end*44100)};
           lane.style.cursor=mode==="move"?"grabbing":"ew-resize";
           clipInfo.textContent="Кліп «"+hit.clip.word+"» · "+(mode==="loop-right"?"Loop":mode==="fade-in"?"Fade In":mode==="fade-out"?"Fade Out":mode==="move"?"переміщення":mode==="left"?"обрізка зліва":"обрізка справа");
         }else{
           const source=Number(start.value)+(p-Number(offset.value))*Number(rate.value);
           const base=baseRanges.find(r=>source>=r.start&&source<r.end);
           if(base)selectedBaseKey=base.layerKey;
           selectClip(null);
           const handle=trackHandle(e);
           if(!handle)return;
           const mode=handle;
           clipDrag={p,mode,s:Number(start.value),len:Number(length.value),o:Number(offset.value),speed:Number(rate.value),fi:Number(fade_in.value),fo:Number(fade_out.value)};
           lane.style.cursor=mode==="left"||mode==="right"?"ew-resize":"grabbing";
           if(isMusic&&mode==="move")clipInfo.textContent="Переміщення всієї музичної доріжки";
           lane.focus({preventScroll:true});
         }
         e.preventDefault();lane.setPointerCapture(e.pointerId);
       };
       lane.onpointermove=e=>{
         if(headerGesture){
           if(e.pointerId!==headerGesture.id||!timelineGestureMoved(headerGesture,e))return;
           if(!headerGesture.mode){seekTimelineAt(lanePoint(e));return;}
           const gesture=headerGesture;headerGesture=null;
           stopTimelinePreview();rangeSelection=null;selectClip(null);clipDrag=gesture.drag;
           lane.style.cursor=clipDrag.mode==="left"||clipDrag.mode==="right"?"ew-resize":"grabbing";
         }
         if(rangeDrag){
           const v=sourceAt(e);
           rangeSelection={start:Math.min(rangeDrag.anchor,v),end:Math.max(rangeDrag.anchor,v)};
           clipInfo.textContent="Виділення: "+(rangeSelection.end-rangeSelection.start).toFixed(3)+" с";drawLane();return;
         }
         if(wordDrag){
           const {hit,p,original:c,mode}=wordDrag,delta=Math.round((lanePoint(e)-p)*Number(rate.value)*44100),min=Math.min(2205,c.length,c.source_end-c.source_start);
           const n={...c},ratio=(c.source_end-c.source_start)/c.length;
           if(!isMusic&&projectVoiceTimeline&&mode==="move"){
             const target=globalVoiceMove(wordDrag.displayStart,c.length,delta,Number(start.value),Number(offset.value),Number(rate.value),timelineSeconds());
             wordDrag.projectTarget=target;displayedVoiceRange(hit,c,target);
             clipInfo.textContent="«"+c.word+"» · "+hit.start.toFixed(3)+" – "+hit.end.toFixed(3)+" с";drawLane();return;
           }
           if(mode==="loop-right"){
             const a=c.position/44100,b=(c.position+c.length)/44100;
             wordDrag.loopEnd=musicLoopDragEnd(a,b,delta/44100,musicLoopEndLimit(a));
             clipInfo.textContent="Loop · "+(wordDrag.loopEnd-a).toFixed(3)+" с"+(wordDrag.loopEnd===b&&delta>0?" · межа 60 с":"");drawLane();return;
           }
           if(mode==="fade-in"||mode==="fade-out"){
             const [a,b]=clipFades(c);
             n.fade_in_samples=mode==="fade-in"?Math.max(0,Math.min(c.length-b,a+delta)):a;
             n.fade_out_samples=mode==="fade-out"?Math.max(0,Math.min(c.length-a,b-delta)):b;
             hit.clip=n;
             clipInfo.textContent="«"+n.word+"» · Fade In "+Math.round(n.fade_in_samples/44.1)+" мс · Fade Out "+Math.round(n.fade_out_samples/44.1)+" мс";drawLane();return;
           }
           if(!isMusic){
             Object.assign(n,voiceClipDragGeometry(c,mode,delta,hit.layerCount));
           }else{
           if(mode==="move")n.position=Math.max(0,Math.min(hit.layerCount-c.length,c.position+delta));
           if(mode==="left"){
             const d=Math.round(Math.max(-c.position,-(c.source_start-(c.source_min??0))/ratio,Math.min(c.length-min,(c.source_end-c.source_start-min)/ratio,delta)));
             n.position=c.position+d;n.length=c.length-d;n.source_start=Math.max(c.source_min??0,Math.min(c.source_end-min,c.source_start+Math.round(d*ratio)));
           }
           if(mode==="right"){
             const d=Math.round(Math.max(min-c.length,(min-(c.source_end-c.source_start))/ratio,Math.min(hit.layerCount-c.position-c.length,((c.source_max??c.source_count)-c.source_end)/ratio,(isMusic?hit.layerCount:c.kind==="region"?2646000:220500)-c.length,delta)));
             n.length=c.length+d;n.source_end=Math.min(c.source_max??c.source_count,Math.max(c.source_start+min,c.source_end+Math.round(d*ratio)));
           }
           }
           if(!isMusic&&projectVoiceTimeline&&hit.projectMoved)displayedVoiceRange(hit,n,wordDrag.displayStart+n.position-c.position);
           else displayedVoiceRange(hit,n,hit.layerAt+n.position);
           clipInfo.textContent="«"+n.word+"» · "+hit.start.toFixed(3)+" – "+hit.end.toFixed(3)+" с · "+(n.length/44100).toFixed(3)+" с"+(!isMusic&&mode==="move"&&n.position===0&&hit.layerAt>0?" · початок цього голосового блока":"");drawLane();return;
         }
         if(!clipDrag){
           if(isMusic&&e.metaKey){
             const cmd=musicCommandTarget(e);
             lane.style.cursor=cmd?"ew-resize":"default";
             lane.title=cmd?(cmd.mode==="loop-right"?"⌘ Loop · праворуч":cmd.mode==="fade-in"?"⌘ Fade In · праворуч":"⌘ Fade Out · ліворуч"):"⌘: верхній правий кут — Loop; середина краю — Fade";
             return;
           }
           const rect=lane.getBoundingClientRect(),bodyHit=(e.clientY-rect.top)/Math.max(1,rect.height)>=.24;
           if(bodyHit&&(editTool==="range"||e.shiftKey||canEditRegions()&&editTool!=="pointer")&&!e.metaKey){lane.style.cursor=editTool==="glue"&&!e.shiftKey?"cell":"crosshair";lane.title=e.shiftKey?"Виділення":toolNames[editTool];return;}
           const target=timelinePointerTarget(e),mode=target?.mode||trackHandle(e);
           if(!bodyHit&&!e.metaKey&&!e.altKey&&!e.ctrlKey&&!e.shiftKey){lane.style.cursor=mode==="left"||mode==="right"?"ew-resize":"crosshair";lane.title="Клік — курсор відтворення; перетягування — монтаж";return;}
           lane.style.cursor=mode==="left"||mode==="right"?"ew-resize":mode?"grab":"default";
           lane.title=target?(mode==="move"?"Перетягнути слово":mode==="left"?(e.metaKey?"⌘ Fade In":"Обрізати слово зліва · ⌘ для Fade In"):(e.metaKey?"⌘ Fade Out":"Обрізати кліп справа")):mode==="left"?"Обрізати початок доріжки":mode==="right"?"Обрізати кінець доріжки":mode==="slip"?"Зсунути фрагмент у джерелі":mode==="move"?(isMusic?"Перемістити всю музичну доріжку":"Перемістити доріжку"):"";
           return;
         }
         const {p,mode,s,len,o,speed,fi,fo}=clipDrag,d=timelineSeconds()||8,delta=lanePoint(e)-p,ds=delta*speed,min=Math.min(.1,total);
         if(mode==="fade-in"||mode==="fade-out"){
           const field=mode==="fade-in"?fade_in:fade_out,base=mode==="fade-in"?fi:fo;
           field.value=String(musicTrackFade(base,delta,len/speed,mode));
           clipInfo.textContent=(mode==="fade-in"?"Fade In ":"Fade Out ")+Number(field.value).toFixed(2)+" с";
           drawLane();return;
         }
         if(mode==="loop-right"){
           clipDrag.loopEnd=musicLoopDragEnd(s,s+len,ds,musicLoopEndLimit(s));
           clipInfo.textContent="Loop · "+(clipDrag.loopEnd-s).toFixed(3)+" с"+(clipDrag.loopEnd===s+len&&ds>0?" · межа 60 с":"");drawLane();return;
         }
         let nextS=s,nextLen=len,nextO=o;
         if(mode==="move")nextO=Math.max(0,Math.min(Math.max(0,d-.1),o+delta));
         if(mode==="slip")nextS=Math.max(0,Math.min(Math.max(0,total-len),s+ds));
         if(mode==="left"||mode==="right"){
           const next=trackTrimGeometry(s,len,o,speed,total,delta,mode);
           nextS=next.s;nextLen=next.len;nextO=next.o;
           clipInfo.textContent=(mode==="left"?"Лівий край":"Правий край")+" · "+nextLen.toFixed(3)+" с";
         }
         start.value=String(nextS);length.value=String(nextLen);offset.value=String(nextO);
         if(isMusic&&mode==="move")clipInfo.textContent="Уся доріжка · позиція "+nextO.toFixed(3)+" с";
         drawLane();

       };
       lane.onpointerup=e=>{
         if(headerGesture){
           if(e.pointerId!==headerGesture.id)return;
           if(headerGesture.mode&&timelineGestureMoved(headerGesture,e))lane.onpointermove(e);
           if(headerGesture){headerGesture=null;seekTimelineAt(lanePoint(e));lane.style.cursor="crosshair";return;}
         }
         if(rangeDrag){
           const v=sourceAt(e),anchor=rangeDrag.anchor;rangeDrag=null;
           rangeSelection={start:Math.min(anchor,v),end:Math.max(anchor,v)};
           if(rangeSelection.end-rangeSelection.start<.005)rangeSelection=null;
           syncClipSelection();if(rangeBase())gainPanel.hidden=false;
           clipInfo.textContent=rangeSelection?"Виділено "+(rangeSelection.end-rangeSelection.start).toFixed(3)+" с":"Виділення знято";
           drawLane();return;
         }
         if(clipDrag||wordDrag)lane.onpointermove(e);
         const trackDrag=clipDrag;clipDrag=null;lane.style.cursor="grab";
         if(trackDrag?.mode==="loop-right"){
           const end=trackDrag.loopEnd,b=trackDrag.s+trackDrag.len;drawLane();
           if(end-b>=1/44100)void action(()=>commitMusicLoop(trackDrag.s,b,end));
           return;
         }
         if(!wordDrag){if(trackDrag){if(isMusic)void musicSave();else{saveVoiceTrack(audioControls[0],voiceManual?"manual":"generated",total);updateVoiceCoverage(audioControls[0],total);}}return;}
         const {hit,original,mode,loopEnd,displayStart,projectTarget}=wordDrag;wordDrag=null;const n={...hit.clip};
         if(!isMusic&&projectVoiceTimeline&&mode==="move"){
           displayedVoiceRange(hit,original,displayStart);drawLane();
           if(projectTarget===undefined||projectTarget===displayStart)return;
           void action(async()=>{
             const key=voiceClipPlacementKey(hit.layerKey,original.id),previous=voicePlacement;
             const next={starts:{...previous.starts},moves:{...previous.moves,[key]:{position:projectTarget,order:Date.now()}}};
             try{
               saveVoicePlacement(next);voiceMixSignature="";await refreshVoiceMix(null,null,[projectTarget/44100,(projectTarget+original.length)/44100]);
               if(voiceMixSignature!==currentVoiceSignature())throw Error("Монтажний WAV ще не оновлено");
               const position=Number(offset.value)+(projectTarget/44100-Number(start.value))/Number(rate.value);
               clipInfo.textContent="Кліп переміщено · "+position.toFixed(3)+" с на таймлайні"+(layers.some(activeVoiceSync)?" · Перевірте синхронізацію змінених слів":"");
             }catch(e){saveVoicePlacement(previous);voiceMixSignature="";await refreshVoiceMix();throw e;}
           },null,false);
           return;
         }
         if(mode==="loop-right"){
           drawLane();
           const a=original.position/44100,b=(original.position+original.length)/44100;
           if(loopEnd-b>=1/44100)void action(()=>commitMusicLoop(a,b,loopEnd));
           return;
         }
         const fadeMode=mode==="fade-in"||mode==="fade-out";
         if(fadeMode){
           const a=clipFades(original),b=clipFades(n);
           if(a[0]===b[0]&&a[1]===b[1]){hit.clip=original;drawLane();return;}
         }else if(["position","length","source_start","source_end"].every(k=>n[k]===original[k]))return;
         displayedVoiceRange(hit,original,hit.projectMoved?displayStart:hit.layerAt+original.position);drawLane();
         void action(async()=>{
           try{
             if(isMusic){
               const changes=Object.fromEntries(["position","length","source_start","source_end"].map(k=>[k,n[k]]));
               let [fi,fo]=clipFades(n);changes.fade_in_samples=fi;changes.fade_out_samples=fo;
               musicUpdateClip(n.id,changes);
               clipInfo.textContent="Кліп музики оновлено · "+(n.length/44100).toFixed(3)+" с";return;
             }
             const old=voiceRecords.get(hit.layerKey);if(!old||old.asset_id!==hit.asset)throw Error("Кліп застарів");
             const body={revision:t.revision,layer_key:hit.layerKey,asset_id:old.asset_id,clip_id:n.id};
             for(const k of ["position","length","source_start","source_end"])body[k]=n[k];
             if(fadeMode){body.fade_in_samples=n.fade_in_samples;body.fade_out_samples=n.fade_out_samples;}
             const m=await api(endpoint+"/voice/timeline-edit","POST",body);
             const confirmed=m.montage?.clips.find(c=>c.id===n.id);
             if(fadeMode&&(!confirmed||confirmed.fade_in_samples!==n.fade_in_samples||confirmed.fade_out_samples!==n.fade_out_samples))throw Error("Сервер не підтвердив фейди");
             if(!fadeMode&&(!confirmed||["position","length","source_start","source_end"].some(k=>confirmed[k]!==n[k])))throw Error("Сервер не підтвердив нову позицію кліпу");
             if(!(fadeMode&&carryVoiceTiming(old,m,"fade")))carryEditedVoiceTiming(old,m);
             if(projectVoiceTimeline&&hit.projectMoved&&!fadeMode){
               const key=voiceClipPlacementKey(hit.layerKey,n.id),previous=voicePlacement.moves[key];
               if(previous){const next={starts:{...voicePlacement.starts},moves:{...voicePlacement.moves,[key]:{...previous,position:Math.max(0,displayStart+n.position-original.position)}}};try{saveVoicePlacement(next);}catch(e){voicePlacement=next;status("Локальне розташування не збережено: "+e.message);}}
             }
             voiceRecords.set(hit.layerKey,m);voiceMixSignature="";await refreshVoiceMix();
             clipInfo.textContent=fadeMode?"«"+n.word+"» · Fade In "+Math.round(n.fade_in_samples/44.1)+" мс · Fade Out "+Math.round(n.fade_out_samples/44.1)+" мс":"Кліп «"+n.word+"» оновлено · Overwrite · "+(n.length/44100).toFixed(3)+" с";
           }catch(e){clipInfo.textContent="Не вдалося змінити кліп: "+e.message;throw e;}
         },null,!isMusic);
       };
       lane.onpointerleave=()=>{if(!wordDrag&&!clipDrag){lane.style.cursor="grab";lane.title="";}};
       lane.onpointercancel=()=>{headerGesture=null;rangeDrag=null;rangeSelection=null;drawLane();lane.style.cursor="grab";if(clipDrag)restoreTrack(clipDrag);clipDrag=null;if(wordDrag){const {hit,original,displayStart}=wordDrag;displayedVoiceRange(hit,original,displayStart??hit.layerAt+original.position);wordDrag=null;drawLane();}};
       for(const field of [offset,rate,fade_in,fade_out])field.oninput=()=>{stopTimelinePreview();drawLane();};
       volumeSlider.oninput=()=>{volume.value=String(trackVolumeDb(Number(volumeSlider.value)));updateTrackVolume();};
       volumeReset.onclick=()=>{volume.value="0";updateTrackVolume();};
       duration.addEventListener("input",()=>drawLane());
       const clamp=()=>{if(total){const min=Math.min(.1,total),s=Math.max(0,Math.min(Math.max(0,total-min),Number(start.value)||0));start.value=String(s);length.value=String(Math.max(min,Math.min(MAX_PROJECT_SECONDS,total-s,Number(length.value)||min)));}drawLane();};
       file.onchange=async(_event,strict=false)=>{const selected=file.files[0];if(!selected)return;
         if(isMusic){
           const epoch=++musicEpoch;musicLoading=true;musicState=null;rangeSelection=null;rangeDrag=null;selectedClipId=null;selectedBaseKey=null;glueFirst=null;spliceRanges=[];baseRanges=[];total=0;peaks=[];
           stopTimelinePreview();preview.pause();preview.removeAttribute("src");preview.load();if(url)URL.revokeObjectURL(url);url=null;
           info.textContent=" Декодування музики…";musicSaveInfo.textContent="Завантаження нового файлу…";syncClipSelection();drawLane();
           let ac;
           try{
             const Context=window.AudioContext||window.webkitAudioContext;
             ac=new Context({sampleRate:44100});
             const buffer=await ac.decodeAudioData(await selected.arrayBuffer());
             if(epoch!==musicEpoch)return;
             if(buffer.sampleRate!==44100||buffer.numberOfChannels>2||buffer.duration>600)throw Error("Потрібне моно або стерео до 10 хвилин із декодуванням 44,1 кГц");
             const original=Array.from({length:buffer.numberOfChannels},(_,ch)=>{
               const data=buffer.getChannelData(ch),pcm=new Int16Array(data.length);
               for(let i=0;i<data.length;i++)pcm[i]=Math.max(-32768,Math.min(32767,Math.round(data[i]*32768)));return pcm;
             });
             start.value="0";length.value=String(Math.min(buffer.duration,timelineSeconds()));musicLoading=false;
             installMusic({original,clips:[],baseGain:0,name:selected.name,sourceFile:selected},false);clamp();await musicSave(true);
           }catch(err){if(epoch===musicEpoch){musicState=null;file.value="";info.textContent=" Не вдалося декодувати музику: "+err.message;musicSaveInfo.textContent="Попередній збережений файл не змінено";syncClipSelection();drawLane();}}
           finally{if(ac)await ac.close();if(epoch===musicEpoch){musicLoading=false;syncClipSelection();drawLane();}}
           return;
         }
         stopTimelinePreview();preview.pause();if(!strict){rangeSelection=null;rangeDrag=null;}spliceRanges=[];baseRanges=[];if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(selected);preview.src=url;info.textContent=" "+selected.name+" · декодування…";try{const ac=new AudioContext();try{const buffer=await ac.decodeAudioData(await selected.arrayBuffer());total=buffer.duration;const data=buffer.getChannelData(0);peaks=Array.from({length:500},(_,i)=>{let p=0;const lo=Math.floor(i*data.length/500),hi=Math.floor((i+1)*data.length/500);for(let j=lo;j<hi;j++)p=Math.max(p,Math.abs(data[j]));return p;});start.value="0";length.value=String(Math.min(total,Number(duration.value)));info.textContent=" "+selected.name+" · "+total.toFixed(1)+" с";clamp();if(!strict){await musicStorage(manualVoiceScope,"full",selected,null);saveVoiceTrack(audioControls[0],"manual",total);info.textContent+=" · Збережено";}}finally{await ac.close();}}catch(e){info.textContent=" Не вдалося декодувати аудіо: "+e.message;if(strict)throw e;}};
       start.oninput=length.oninput=()=>{stopTimelinePreview();if(start.value!==""&&length.value!=="")drawLane();};
       start.onchange=length.onchange=clamp;
       const listen=node("button","▶ Фрагмент"),listenAll=node("button","▶ Доріжка з курсора");
       listen.type=listenAll.type="button";
       function fullTrackPlaybackBounds(){
         const params={start:Number(start.value),length:Number(length.value),offset:Number(offset.value),rate:Number(rate.value)};
         return selectedPlaybackBounds(params,{start:params.start,end:Math.min(total,params.start+params.length)},timelineSeconds());
       }
       function syncFragmentButton(){
         const allReady=!!file.files[0]&&!!fullTrackPlaybackBounds();
         listenAll.dataset.mpWordTake=allReady?"ready":"pending";listenAll.disabled=busy||!allReady;
         listenAll.title=allReady?"Прослухати лише цю доріжку від курсора до кінця, незалежно від виділення":"Спочатку додайте аудіо";
         const bounds=playbackBounds(),ready=!!file.files[0]&&!!bounds&&!rangeDrag;
         listen.dataset.mpWordTake=ready?"ready":"pending";listen.disabled=busy||!ready;
         listen.title=ready?"Прослухати лише виділену ділянку":"Виділіть ділянку мишею (інструмент Виділення або Shift + перетягування)";
       }
       listen.onclick=()=>{
         const bounds=playbackBounds();
         if(!file.files[0]||!bounds||rangeDrag)return;
         void playTimelinePreview(preview,bounds.from,clipInfo,bounds.until);
       };
       listenAll.onclick=()=>{
         const bounds=fullTrackPlaybackBounds();
         if(busy||!file.files[0]||!bounds)return;
         const selected=trackPlaybackFrom(bounds,projectCursor);
         if(!selected){clipInfo.textContent="Курсор після кінця цієї доріжки. Виберіть місце старту на шкалі.";return;}
         void playTimelinePreview(preview,selected.from,clipInfo,selected.until);
       };
       const controls=node("div","");controls.style.cssText="display:flex;flex-direction:column;gap:9px;font-size:12px";
       const volumeRow=node("div","");volumeRow.style.cssText="display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:6px 0";
       volumeRow.append(node("strong","Гучність усієї доріжки"),volumeScale,volumeReadout,volumeReset);
       const fields=node("div","");fields.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(106px,1fr));gap:8px";
       for(const [name,input] of [["Старт у файлі, с",start],["Довжина, с",length],["Позиція на відео, с",offset],["Швидкість ×",rate],["Fade In, с",fade_in],["Fade Out, с",fade_out]]){
         const field=node("label","");field.style.cssText="display:flex;flex-direction:column;gap:4px;min-width:0";
         input.style.cssText="width:100%!important;box-sizing:border-box;padding:5px";
         field.append(node("span",name),input);fields.append(field);
       }
       const buttons=node("div","");buttons.style.cssText="display:flex;align-items:center;gap:6px;flex-wrap:wrap";
       buttons.append(listen,listenAll,gainButton,deleteClipButton,regionTools);
       if(isMusic){
         buttons.append(node("small","⌘ верхній правий кут ↻ — Loop · середина лівого/правого краю — Fade"));
         const removeMusic=node("button","Прибрати музику");removeMusic.type="button";
         removeMusic.onclick=()=>void action(async()=>{
           ++musicEpoch;++musicSaveSequence;musicLoading=false;
           await musicStorage(musicScope,"clear");
           musicState=null;file.value="";clearGenerated();musicSaveInfo.textContent="Музику видалено зі збереженого монтажу";
         });
         buttons.append(removeMusic);
       }
       controls.append(volumeRow,fields,buttons);
       const legacyHelp=node("div",isMusic?"Клік по верхній смузі — курсор · перетягування ↔ — переміщення музики · краї — обрізання · Shift — виділення · ⌘ + правий верхній кут ↻ — Loop · ⌘ + середина краю — Fade":"Клік по верхній смузі — курсор · права кнопка — інструменти · Shift + перетягування — виділення · ⌘ + край — Fade In / Fade Out");
       area.append(upload,file,info,legacyHelp,lane,clipInfo,controls);area.append(gainPanel);trackContent.append(area);
       if(!isMusic){
         area.insertBefore(directorEditPanel,legacyHelp);
         directorVoiceUI=active=>{
           for(const element of [upload,file,info,legacyHelp,lane,clipInfo,fields,buttons,gainPanel])element.style.display=active?"none":"";
           if(active)gainPanel.hidden=true;
           // Volume stays shared with the one playback/render WAV. Its
           // per-clip geometry is owned exclusively by the source timeline.
           if(!active){file.style.display="none";lane.style.display="block";fields.style.display="grid";buttons.style.display="flex";}
         };
       }
       syncClipSelection();drawLane();
       const clearGenerated=()=>{stopTimelinePreview();preview.pause();preview.removeAttribute("src");preview.load();if(url)URL.revokeObjectURL(url);url=null;total=0;peaks=[];spliceRanges=[];baseRanges=[];selectedClipId=null;selectedBaseKey=null;rangeSelection=null;rangeDrag=null;syncClipSelection();info.textContent=" Аудіо не вибрано";drawLane();};
       if(label==="Голос")file.addEventListener("change",()=>{voiceManual=true;voiceMixActive=false;voiceMixSignature="";voiceAlignmentRanges=[];for(const l of layers){layerAlignmentMemory.delete(l);layerSyncErrors.delete(l);}renderSyncProgress();++voiceMixEpoch;selectedClipId=null;selectedBaseKey=null;baseRanges=[];syncClipSelection();paintDirectorClips();});
       if(isMusic){
         area.append(musicSaveInfo);
         for(const input of [start,length,offset,rate,fade_in,fade_out,volumeSlider,duration]){
           input.addEventListener("change",()=>{void musicSave();});
         }
         volumeReset.addEventListener("click",()=>{void musicSave();});
       }
       const control={file,start,length,volume,fade_in,fade_out,preview,offset,rate,drawLane,clampRange:clamp,clearGenerated,restoreAudio:isMusic?restoreMusic:restoreManualVoice,exportAudio:isMusic?musicExport:null,setSpliceRanges:(r,b=[])=>{spliceRanges=r;baseRanges=b;syncClipSelection();drawLane();}};
       audioControls.push(control);
       if(!isMusic){
         for(const input of [start,length,offset,rate,fade_in,fade_out,volumeSlider]){
           input.addEventListener("change",()=>{saveVoiceTrack(control,voiceManual?"manual":"generated",total);updateVoiceCoverage(control,total);});
           input.addEventListener("input",()=>saveVoiceTrack(control,voiceManual?"manual":"generated",total));
         }
         volumeReset.addEventListener("click",()=>saveVoiceTrack(control,voiceManual?"manual":"generated",total));
         duration.addEventListener("input",()=>updateVoiceCoverage(control,total));
       }
       async function restoreManualVoice(){
         if(savedVoiceTrack.source!=="manual")return;
         const record=await musicStorage(manualVoiceScope,"read");
         if(!studio.isConnected)return;
         if(!record.audio||typeof record.audio.arrayBuffer!=="function")throw Error("Збережений власний голосовий файл не знайдено. Завантажте його повторно.");
         const dt=new DataTransfer();dt.items.add(record.audio);file.files=dt.files;
         voiceManual=true;voiceMixActive=false;await file.onchange(undefined,true);
         restoreVoiceTrack(control,"manual",total);saveVoiceTrack(control,"manual",total);
         info.textContent+=" · Власний голос відновлено";paintDirectorClips();
       }
     }
     const live=node("canvas","");videoCanvas=live;live.width=540;live.height=960;live.style.cssText="display:block;width:100%;max-width:360px;height:auto;aspect-ratio:9/16;object-fit:contain;margin:12px auto;border-radius:6px";
     const transport=node("div","");transport.style.cssText="display:flex;align-items:center;gap:8px;margin:8px 0";
     const play=node("button","▶ Live preview");play.type="button";play.title="Відтворити анімацію з голосом і музикою у відеоканвасі над таймлайном";
     const seek=node("input","");seek.type="range";seek.min="0";seek.step="any";seek.value="0";seek.style.cssText="flex:1;min-width:0";
     const clock=node("span","0.0 с");transport.append(play,seek,clock);
     if(reel||story)timeline.prepend(node("strong","Керування відео та аудіо"),live,transport);else timeline.prepend(node("strong","Попередній перегляд аудіомонтажу"),transport);
     const playbackStatus=node("div","");playbackStatus.setAttribute("role","status");playbackStatus.style.cssText="font-size:12px;color:#cbd5e1;margin:4px 0";
     const textPreviewStatus=node("div","");textPreviewStatus.setAttribute("role","status");textPreviewStatus.style.cssText="font-size:12px;color:#f5b942;white-space:normal;margin:4px 0";
     transport.after(playbackStatus,textPreviewStatus);
     const layoutView=node("button","Макет тексту");layoutView.type="button";layoutView.title="Показати весь текст для редагування, незалежно від таймкодів і курсора";
     if(reel||story)transport.append(layoutView);
     let playing=false,starting=false,raf=0,soloPreview=null,previewContext=null,previewEpoch=0,previewNote=null,previewUntil=null,lastFrameTime=0,previewStartClock=0,previewStartTime=0,previewEndTime=0;
     const decodedPreviewFiles=new WeakMap();
     const directorAudioCache=new Map(),directorNodes=new Set();
     let directorOriginalVideo=null,directorOriginalId=null,directorOriginalReady=null,directorLastScene=null;
     function releaseDirectorVideo(){
       if(directorOriginalVideo){directorOriginalVideo.pause();directorOriginalVideo.removeAttribute("src");directorOriginalVideo.load();}
       directorOriginalVideo=null;directorOriginalId=null;directorOriginalReady=null;directorLastScene=null;
     }
     function ensureDirectorVideo(cut){
       if(directorOriginalId===cut.source_asset_id&&directorOriginalVideo)return directorOriginalReady;
       const asset=videoBackgroundOptions.find(a=>a.asset_id===cut.source_asset_id);
       if(!asset||asset.kind!=="video")return Promise.reject(Error("Оригінальний MP4 відсутній у медіатеці"));
       releaseDirectorVideo();
       const v=node("video","");directorOriginalVideo=v;directorOriginalId=cut.source_asset_id;
       v.muted=true;v.defaultMuted=true;v.playsInline=true;v.preload="auto";
       directorOriginalReady=new Promise((resolve,reject)=>{
         v.onloadeddata=()=>{resolve(v);if(studio.isConnected&&directorOriginalVideo===v&&!playing&&!starting)repaintVideoBackground();};
         v.onerror=()=>reject(Error("Не вдалося завантажити оригінальний MP4"));
       });
       v.onseeked=()=>{if(studio.isConnected&&directorOriginalVideo===v&&!playing&&!starting)repaintVideoBackground();};
       directorOriginalReady.catch(()=>{});
       v.src=asset.preview_url;
       return directorOriginalReady;
     }
     function directorPicture(time,isPlaying){
       const d=liveDirectorEdit();
       if(!d){directorOriginalVideo?.pause();directorLastScene=null;syncVideoBackground(time,isPlaying);return videoBackgroundSource;}
       pauseVideoBackground();
       const cut=directorCuts.get(d.asset_id);
       if(!cut)return null;
       if(directorOriginalId!==cut.source_asset_id||!directorOriginalVideo){
         void ensureDirectorVideo(cut).catch(e=>status(e.message));
         return null;
       }
       const v=directorOriginalVideo,loc=directorSourceAt(d.video,time);
       if(!loc||v.readyState<2||!Number.isFinite(v.duration))return null;
       const target=Math.max(0,Math.min(v.duration-.001,loc.time));
       const changed=directorLastScene!==loc.index;
       if(changed||!v.seeking&&Math.abs(v.currentTime-target)>(isPlaying?.09:.015)){v.currentTime=target;directorLastScene=loc.index;}
       if(isPlaying&&v.paused&&!v.seeking)void v.play().catch(e=>{if(e.name!=="AbortError"&&playing)previewFailure(e);});
       else if(!isPlaying&&!v.paused)v.pause();
       return v.seeking?null:v;
     }
     async function decodeDirectorAudio(cut){
       const id=cut.source_asset_id;
       if(!directorAudioCache.has(id)){
         // Keep only one immutable source decode per editor, not a new mix per drag.
         directorAudioCache.clear();
         const pending=api(endpoint+"/ai-director/extract-source-audio","POST",{revision:t.revision,asset_id:id}).then(async p=>{
           if(p.asset_id!==id||p.revision!==t.revision||typeof p.audio_b64!=="string")throw Error("Некоректне аудіо оригіналу");
           const raw=atob(p.audio_b64),bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
           return previewContext.decodeAudioData(bytes.buffer);
         });
         directorAudioCache.set(id,pending);pending.catch(()=>{if(directorAudioCache.get(id)===pending)directorAudioCache.delete(id);});
       }
       return previewDeadline(directorAudioCache.get(id),90000,"Не вдалося декодувати оригінальний звук");
     }
     function scheduleDirectorAudio(d,buffer,from,until,clock,c){
       const params=trackParams(c),group=previewContext.createGain(),globalEnvelope=previewContext.createGain();
       group.gain.value=params.volume;group.connect(globalEnvelope);globalEnvelope.connect(previewContext.destination);
       c.previewGain=group;directorNodes.add(group);directorNodes.add(globalEnvelope);
       const total=directorVideoFrames(d.video)/30,fi=Math.min(total,params.fade_in),fo=Math.min(total,params.fade_out);
       const env=t=>Math.max(0,Math.min(1,fi?t/fi:1))*Math.max(0,Math.min(1,fo?(total-t)/fo:1));
       const span=until-from,points=Math.max(2,Math.min(4096,Math.ceil(span*120)+1));
       const curve=new Float32Array(points);for(let j=0;j<points;j++)curve[j]=env(from+span*j/(points-1));
       if(span>.001)globalEnvelope.gain.setValueCurveAtTime(curve,clock,span);else globalEnvelope.gain.setValueAtTime(curve[0],clock);
       for(const a of d.audio){
         if(a.muted)continue;
         const start=a.start_frame/30,length=(a.end_frame-a.start_frame)/30,offset=a.position_frame/30;
         const left=Math.max(from,offset),right=Math.min(until,offset+length,offset+buffer.duration-start);
         if(right<=left)continue;
         const source=previewContext.createBufferSource(),gain=previewContext.createGain(),when=clock+left-from;
         const fi=Math.min(length/2,a.fade_in_ms/1000),fo=Math.min(length/2,a.fade_out_ms/1000),amp=10**(a.gain_db/20);
         const envelope=t=>amp*Math.max(0,Math.min(1,fi?(t-offset)/fi:1,fo?(offset+length-t)/fo:1));
         gain.gain.setValueAtTime(envelope(left),when);
         for(const t of [offset+fi,offset+length-fo,right].filter(t=>t>left&&t<=right).sort((a,b)=>a-b))gain.gain.linearRampToValueAtTime(envelope(t),clock+t-from);
         source.buffer=buffer;source.connect(gain);gain.connect(group);directorNodes.add(source);directorNodes.add(gain);
         source.onended=()=>{try{source.disconnect();gain.disconnect();}catch{}directorNodes.delete(source);directorNodes.delete(gain);};
         source.start(when,start+left-offset,right-left);source.stop(clock+right-from);
       }
     }
     function previewMessage(message,error=false){playbackStatus.textContent=message;playbackStatus.style.color=error?"#fca5a5":"#cbd5e1";}
     function previewDeadline(promise,ms,message){let timer;return Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(message)),ms);})]).finally(()=>clearTimeout(timer));}
     function projectPlaybackClock(clock,startClock,startTime,last){
       return Math.max(last,startTime+Math.max(0,clock-startClock));
     }
     refreshAlignedPreview=()=>{if(!playing&&!starting)paint(projectCursor,false,true);};
     async function ensurePreviewGraph(){
       if(!previewContext){
         const Context=window.AudioContext||window.webkitAudioContext;
         if(!Context)throw Error("Браузер не підтримує Web Audio");
         previewContext=new Context();
         const observer=new MutationObserver(()=>{if(!studio.isConnected){observer.disconnect();stop();releaseDirectorVideo();directorAudioCache.clear();void previewContext.close().catch(()=>{});}});
         observer.observe(document.body,{childList:true,subtree:true});
       }
       if(previewContext.state!=="running")await previewDeadline(previewContext.resume(),6000,"Браузер не активував звук. Натисніть Play повторно.");
       if(previewContext.state!=="running")throw Error("Не вдалося активувати аудіовихід");
     }
     function previewSlice(params,from,until,bufferDuration){
       const {start,length,offset,rate,volume,fade_in,fade_out}=params;
       if(![start,length,offset,rate,volume,fade_in,fade_out,from,until,bufferDuration].every(Number.isFinite)||start<0||length<=0||offset<0||rate<.5||rate>2||volume<0||volume>2||fade_in<0||fade_out<0)throw Error("Некоректні параметри аудіодоріжки");
       const left=Math.max(from,offset),right=Math.min(until,offset+length/rate,offset+(bufferDuration-start)/rate);
       if(right<=left)return null;
       return {left,right,sourceStart:start+(left-offset)*rate,sourceLength:(right-left)*rate,rate};
     }
     async function decodePreviewTrack(c){
       const source=c.file.files[0];if(!source)throw Error("Аудіофайл не вибрано");
       const edited=c.exportAudio?c.exportAudio():null;
       const file=edited?.file||source,params=trackParams(c);
       if(edited){params.start=edited.start;params.length=edited.length;}
       let pending=decodedPreviewFiles.get(file);
       if(!pending){
         pending=file.arrayBuffer().then(data=>previewContext.decodeAudioData(data));
         decodedPreviewFiles.set(file,pending);
         pending.catch(()=>decodedPreviewFiles.delete(file));
       }
       const buffer=await previewDeadline(pending,15000,"Не вдалося вчасно декодувати аудіодоріжку");
       if(c.file.files[0]!==source)throw Error("Аудіофайл змінився під час підготовки");
       return {c,params,buffer};
     }
     function schedulePreviewTrack(track,from,until,clock){
       const {c,params,buffer}=track,slice=previewSlice(params,from,until,buffer.duration);
       if(!slice)return;
       const source=previewContext.createBufferSource(),gain=previewContext.createGain(),envelope=previewContext.createGain();
       const when=clock+slice.left-from,span=slice.right-slice.left;
       source.buffer=buffer;source.playbackRate.value=slice.rate;
       gain.gain.value=params.volume;
       // The same whole-track fade function is used for preview and the
       // timeline waveform. Starting inside a fade retains its actual level.
       const points=Math.max(2,Math.min(4096,Math.ceil(span*120)+1));
       const curve=new Float32Array(points);
       for(let i=0;i<points;i++){
         const time=Math.min(params.offset+params.length/params.rate-1e-8,slice.left+span*i/(points-1));
         curve[i]=timelineTrackAt(params,time)?.envelope??0;
       }
       if(span>.001)envelope.gain.setValueCurveAtTime(curve,when,span);
       else envelope.gain.setValueAtTime(curve[0],when);
       source.connect(gain);gain.connect(envelope);envelope.connect(previewContext.destination);
       c.previewSource=source;c.previewGain=gain;c.previewEnvelope=envelope;
       source.onended=()=>{if(c.previewSource===source){c.previewSource=null;c.previewGain=null;c.previewEnvelope=null;}try{source.disconnect();gain.disconnect();envelope.disconnect();}catch{}};
       source.start(when,slice.sourceStart,slice.sourceLength);
       source.stop(when+span);
     }
     function paintTransport(){
       const scale=timelineSeconds();
       videoLabel.textContent=(reel||story?"Відео · ":"Аудіо · ")+scale.toFixed(2)+" с";seek.max=String(scale||8);seek.value=String(projectCursor);for(const c of audioControls)c.drawLane(projectCursor);clock.textContent=projectCursor.toFixed(2)+" с";playhead.style.left=(100*projectCursor/Math.max(1,scale))+"%";
       for(const head of [directorVideoHead,directorAudioHead])if(head)head.style.left=(100*projectCursor/Math.max(.1,scale))+"%";
       playhead.style.display=directorVideoHead?"none":"block";
     }
     let videoLayoutFrame=true;
     repaintVideoBackground=()=>{if(!playing&&!starting&&outputMode==="video"&&studio.isConnected)paint(projectCursor,false,videoLayoutFrame);};
     function paint(time,updateCursor=true,layout=false){
       videoLayoutFrame=layout;
       const end=Math.max(0,timelineSeconds()||0);
       if(updateCursor)projectCursor=Math.max(0,Math.min(end,Number(time)||0));
       else projectCursor=Math.max(0,Math.min(end,projectCursor));
       // JPEG has a separate static canvas; audio playback must not depend on word alignment or video painting.
       if(!reel&&!story){paintTransport();return;}
       const ctx=live.getContext("2d"),w=540,h=960;
       const colors=brand?.configured?[brand.kit.background,brand.kit.accent,brand.kit.foreground]:({burgundy:["#2B1029","#742544","#F5CFAB"],navy:["#14263e","#536b92","#f5e2c4"],ivory:["#eee5d4","#742544","#39222a"]}[palette.value]||["#401326","#C9A66B","#FFF5E6"]);
       const gradient=ctx.createLinearGradient(0,0,w,h);gradient.addColorStop(0,gradientInputs[0].value);gradient.addColorStop(.5,gradientInputs[1].value);gradient.addColorStop(1,gradientInputs[2].value);ctx.fillStyle=gradient;ctx.fillRect(0,0,w,h);const picture=directorPicture(time,playing);drawBackground(ctx,w,h,picture,directorTimingChanged()?1:directorZoom(time));
       hits=[];
       const previewWarnings=[];
       layers.forEach((l,index)=>{
         const {size,animation:mode}=l,p=mode==="none"?1:Math.max(0,Math.min(1,(time-l.start)/l.speed));ctx.save();ctx.fillStyle=l.color;ctx.font=size+"px "+(l.serif?"Georgia, serif":"Arial, sans-serif");ctx.textBaseline="alphabetic";const ascent=studioFontAscent(ctx,size);
         const lines=[];for(const para of l.text.split(/\r?\n/)){let line="";for(const word of para.trim().split(/\s+/)){if(!word)continue;const next=line?line+" "+word:word;if(line&&ctx.measureText(next).width>420){lines.push(line);line=word;}else line=next;}if(line)lines.push(line);}
         const factor={left:0,center:.5,right:1}[l.align],width=Math.max(30,...lines.map(line=>ctx.measureText(line).width)),x=l.x*w,y=l.y*h;hits.push({index,x:x-width*factor,y,width,height:Math.max(size,lines.length*size*1.25)});
         const times=projectWordTimes(l),synced=times!==null,total=lines.reduce((n,line)=>n+line.split(" ").length,0),chars=lines.reduce((n,line)=>n+line.length,0);
         const source=synced?mergedLayerTimes(l):[],missing=synced?l.text.trim().split(/\s+/).filter((word,i)=>word&&spokenToken(word)&&source[i]==null):[];
         const reveal=synced?previewMissingReveal(source,times,previewPhraseEnd(l)):[];
         if(missing.length)previewWarnings.push("Шар "+(index+1)+": "+missing.join(", "));
         if(layout){
           // Editing is a full typeset layout, never a partial animation frame.
           lines.forEach((line,i)=>ctx.fillText(line,x-ctx.measureText(line).width*factor,y+i*size*1.25+ascent));
           ctx.restore();return;
         }
         let idx=0,charIdx=0;
         if(synced||time>=l.start){
           if(!synced){if(mode==="left")ctx.translate(-w*(1-p),0);if(mode==="right")ctx.translate(w*(1-p),0);if(mode==="bottom")ctx.translate(h*(1-p),0);if(mode==="fade")ctx.globalAlpha=p;}
           lines.forEach((line,i)=>{
             const left=x-ctx.measureText(line).width*factor,yy=y+i*size*1.25+ascent;
             if(synced||mode==="word"||mode==="zoom"){
               let prefix="";
               for(const word of line.split(" ")){
                 const width=ctx.measureText(word).width,xx=left+ctx.measureText(prefix).width;
                 const timing=synced?times[idx]:[l.start+l.speed*idx/Math.max(1,total),l.start+l.speed*(idx+1)/Math.max(1,total)],fallback=reveal[idx];idx++;
                 if(!timing&&fallback!=null&&time>=fallback){
                   // Display-only fallback, no inferred onset is saved/exported.
                   ctx.fillText(word,xx,yy);
                 }else if(timing&&time>=timing[0]){
                   const q=Math.max(0,Math.min(1,(time-timing[0])/Math.max(.001,timing[1]-timing[0])));
                   ctx.save();ctx.translate(xx,yy);
                   if(mode==="zoom"){const z=zoomScale(zoomProgress(time,timing[0],timing[1],synced));ctx.translate(width*(1-z)/2,0);ctx.scale(z,z);}
                   if(synced){if(mode==="left")ctx.translate(-w*(1-q),0);if(mode==="right")ctx.translate(w*(1-q),0);if(mode==="bottom")ctx.translate(0,h*(1-q));if(mode==="fade")ctx.globalAlpha=q;}
                   ctx.fillText(mode==="typing"?word.slice(0,Math.floor(word.length*q)):word,0,0);ctx.restore();
                 }
                 prefix+=word+" ";
               }
             }else if(mode==="typing"){ctx.fillText(line.slice(0,Math.max(0,Math.min(line.length,Math.floor(chars*p)-charIdx))),left,yy);charIdx+=line.length;}
             else ctx.fillText(line,left,yy);
           });
         }ctx.restore();
       });
       if(captionStyle.enabled&&sourceCaptionReady()&&!layout&&!directorTimingChanged()){
         const cue=sourceCaption.captions.find(c=>c.start<=time&&time<c.end);
         if(cue)paintSourceCaption(ctx,w,h,cue.text,captionStyle);
       }else if(captionStyle.enabled&&sourceCaption?.captions?.length&&directorTimingChanged()){previewWarnings.push("Субтитри буде оновлено після застосування меж кліпів.");}else if(captionStyle.enabled&&sourceCaption?.captions?.length&&!sourceCaptionReady()){previewWarnings.push("Субтитри: джерело або параметри голосу змінено. Відновіть оригінальну доріжку або приберіть субтитри.");}
       const warning=previewWarnings.length?(layout?"Макет: показано весь текст. ":"Прев’ю: слова без точних міток можуть з’явитися разом із наступним словом або наприкінці фрази. ")+"Потрібна ручна прив’язка — "+previewWarnings.join(" · "):(layout?"Макет тексту · Play або клік по шкалі покаже анімацію.":"");
       if(textPreviewStatus.textContent!==warning)textPreviewStatus.textContent=warning;
       textPreviewStatus.style.color=previewWarnings.length?"#f5b942":"#cbd5e1";
       layoutView.setAttribute("aria-pressed",String(layout));
       if(!playing){const hit=hits.find(v=>v.index===selected);if(hit){ctx.strokeStyle="#E7BC70";ctx.setLineDash([5,4]);ctx.strokeRect(hit.x-5,hit.y-5,hit.width+10,hit.height+10);ctx.setLineDash([]);}}
       paintTransport();
     }
     function stop(){
       ++previewEpoch;playing=false;starting=false;pauseVideoBackground();directorOriginalVideo?.pause();directorLastScene=null;for(const n of directorNodes){try{n.onended=null;n.stop?.();}catch{}try{n.disconnect();}catch{}}directorNodes.clear();cancelAnimationFrame(raf);play.textContent="▶ Live preview";play.removeAttribute("aria-busy");
       for(const c of audioControls){
         c.preview?.pause();
         const source=c.previewSource,gain=c.previewGain,envelope=c.previewEnvelope;
         c.previewSource=null;c.previewGain=null;c.previewEnvelope=null;
         if(source){source.onended=null;try{source.stop();}catch{}try{source.disconnect();gain?.disconnect();envelope?.disconnect();}catch{}}
       }
       if(previewNote?.textContent===" · Відтворення з параметрами таймлайна")previewNote.textContent="";
       soloPreview=null;previewNote=null;previewUntil=null;
     }
     function previewFailure(err){const message="Помилка LIVE Preview: "+(err?.message||String(err));if(previewNote)previewNote.textContent=message;stop();previewMessage(message,true);status(message);console.error(message,err);}
     stopTimelinePreview=stop;
     function seekTimelineAt(time){
       showEditablePreview("video");stop();stopStandalonePhrase();cursorExplicit=true;paint(time);previewMessage("Старт відтворення: "+projectCursor.toFixed(2)+" с");
     }
     function tick(){
       if(!playing||!studio.isConnected){stop();return;}
       try{
         if(previewContext.state!=="running")throw Error("Аудіовихід призупинено браузером. Натисніть Play для продовження.");
         const time=projectPlaybackClock(previewContext.currentTime,previewStartClock,previewStartTime,lastFrameTime);
         lastFrameTime=Math.min(time,previewEndTime);
         if(time>=previewEndTime){paint(previewEndTime);stop();previewMessage("Перегляд завершено");return;}
         paint(time);
         if(playing)raf=requestAnimationFrame(tick);
       }catch(err){previewFailure(err);}
     }
     playTimelinePreview=async(solo=null,from=0,note=null,until=null,options={})=>{
       if(outputMode!=="video")return;
       if(!videoBackgroundCatalogReady||videoBackgroundAsset&&!videoBackgroundReady){status(videoBackgroundError||"Дочекайтеся завантаження фону відео.");return;}
       showEditablePreview("video");stopStandalonePhrase();
       if(playing||starting){stop();previewMessage("Перегляд зупинено");return;}
       const epoch=++previewEpoch;
       starting=true;play.textContent="■ Зупинити";play.setAttribute("aria-busy","true");previewMessage("Підготовка відтворення…");
       try{
         const draft=liveDirectorEdit(),directorVoice=!!draft&&(!solo||audioControls[0]?.preview===solo),cut=draft?directorCuts.get(draft.asset_id):null;
         const tracks=audioControls.filter(c=>c.file.files[0]&&(!solo||c.preview===solo)&&!(directorVoice&&c===audioControls[0]));
         if(solo&&Number(from)>=timelineSeconds())throw Error("Доріжка поза межами таймлайна");
         if((note||(!reel&&!story))&&!tracks.length&&!directorVoice)throw Error("Спочатку додайте аудіо до таймлайна");
         for(const c of tracks)c.clampRange();
         await ensurePreviewGraph();
         if(epoch!==previewEpoch||!studio.isConnected)return;
         if((reel||story)&&!solo&&!options.cachedOnly&&layers.some(activeVoiceSync)){
           const cached=layers.filter(activeVoiceSync).every(layerReady);
           if(!cached){previewMessage("Очікуємо часові мітки слів…");await ensureWordAlignment();}
         }
         if(epoch!==previewEpoch||!studio.isConnected)return;
         previewMessage("Підготовка аудіодоріжок…");
         const [prepared,directorBuffer]=await Promise.all([Promise.all(tracks.map(decodePreviewTrack)),directorVoice?decodeDirectorAudio(cut):Promise.resolve(null),draft&&(reel||story)?previewDeadline(ensureDirectorVideo(cut),20000,"Оригінальний MP4 ще не завантажено"):Promise.resolve(null)]);
         if(epoch!==previewEpoch||!studio.isConnected)return;
         soloPreview=solo;previewNote=note;
         let time=Math.max(0,Number(from)||0);
         if(until!==null&&(!Number.isFinite(until)||until<=time||time>=timelineSeconds()))throw Error("Виділення поза межами таймлайна");
         if(time>=timelineSeconds())time=0;
         cursorExplicit=true;
         previewUntil=until===null?null:Math.min(until,timelineSeconds());
         const soloTrack=prepared.find(v=>v.c.preview===solo);
         previewEndTime=Math.min(timelineSeconds(),previewUntil??Infinity,soloTrack?soloTrack.params.offset+soloTrack.params.length/soloTrack.params.rate:Infinity);
         if(previewEndTime<=time)throw Error("Немає аудіо в межах виділення");
         if(previewContext.state!=="running")throw Error("Аудіовихід призупинено браузером. Натисніть Play повторно.");
         // All tracks and the visual clock start on the same AudioContext time.
         previewStartClock=previewContext.currentTime+.08;previewStartTime=time;lastFrameTime=time;
         if(!reel&&!story&&!directorVoice&&!prepared.some(track=>previewSlice(track.params,time,previewEndTime,track.buffer.duration)))throw Error("Немає аудіо від курсора до кінця перегляду. Виберіть позицію на доріжці.");
         for(const track of prepared)schedulePreviewTrack(track,time,previewEndTime,previewStartClock);
         if(directorVoice)scheduleDirectorAudio(draft,directorBuffer,time,previewEndTime,previewStartClock,audioControls[0]);
         starting=false;playing=true;play.removeAttribute("aria-busy");play.textContent="Ⅱ Пауза";previewMessage("Відтворення");
         if(note)note.textContent=" · Відтворення з параметрами таймлайна";
         paint(time);raf=requestAnimationFrame(tick);
       }catch(err){if(epoch!==previewEpoch)return;if(note)note.textContent=err.message;previewFailure(err);}
     };
     previewAnimationChange=l=>{
       if(reel||story)showEditablePreview("video");
       if(!reel&&!story){paint(projectCursor,false,true);return;}
       if(playing||starting){
         // The frame loop reads l.animation on every frame; keep audio and
         // its current clock running, with no new decode or ASR request.
         if(playing)paint(projectCursor);
         return;
       }
       if(l.animation==="none"){paint(projectCursor,false,true);previewMessage("Анімацію цього блока вимкнено. Таймкоди збережені.");return;}
       const times=projectWordTimes(l);
       const window=animationPreviewWindow(l,times,Number(duration.value));
       if(!window){
         paint(projectCursor,false,true);
         previewMessage("Ефект збережено. Для перегляду синхронної анімації потрібні готові таймкоди цього блока.");
         return;
       }
       // Preview only this block's time interval, with the original montage
       // audio and the existing per-word clock. Other blocks are not analyzed.
       cursorExplicit=true;paint(window.from);
       void playTimelinePreview(null,window.from,null,window.until,{cachedOnly:true});
     };
     layoutView.onclick=()=>{showEditablePreview("video");stop();stopStandalonePhrase();paint(projectCursor,false,true);};
     play.onclick=()=>{void playTimelinePreview(null,projectCursor);};
     if(reel||story){const replay=node("button","↻ Переглянути анімацію з початку");replay.type="button";replay.onclick=()=>{stop();paint(0);void playTimelinePreview(null,0);};transport.append(replay);}
     seek.oninput=()=>seekTimelineAt(Number(seek.value));
     for(const rail of [ruler,videoLane]){
       rail.style.cursor="crosshair";
       rail.onclick=e=>{timeline.focus({preventScroll:true});seekTimelineAt(timelineClickTime(e.clientX,rail.getBoundingClientRect(),timelineSeconds()));};
     }
     timeline.addEventListener("keydown",e=>{
       if(!busy&&mediaEditable&&["Delete","Backspace"].includes(e.key)&&!e.target?.closest?.("input,textarea,select,[contenteditable]")&&directorRows.audio&&directorSelected?.track==="audio"){
         const cut=directorCuts.get(videoBackgroundAsset?.asset_id),d=directorDraft,i=directorSelected.i,r=d?.audio[i];
         if(cut&&d?.asset_id===cut.asset_id&&r){e.preventDefault();e.stopPropagation();const next=directorSelection?.i===i&&directorSelection.end>directorSelection.start?directorPartitionSelection(cut,d,i,directorSelection,true):{...d,audio:d.audio.map((a,j)=>j===i?{...a,muted:true}:a)};directorSelection=null;directorSelected=null;commitDirectorEdit(cut,next);return;}
       }
       if(!playbackSpaceAllowed(e)||busy)return;
       e.preventDefault();e.stopPropagation();
       if(e.repeat)return;
       if(playing||starting){stop();previewMessage("Перегляд зупинено · "+projectCursor.toFixed(2)+" с");}
       else void playTimelinePreview(null,projectCursor);
     });
     for(const input of [headline,subtitle,palette,duration])input.addEventListener("input",()=>{stop();paint(projectCursor,false,true);});
     redraw=()=>{if(reel||story)stop();paint(projectCursor,false,true);};
     live.style.touchAction="none";live.style.cursor="move";let dragLayer=null;
     const point=e=>{const r=live.getBoundingClientRect();return {x:(e.clientX-r.left)/r.width*540,y:(e.clientY-r.top)/r.height*960};};
     bindCanvasDelete(live);
     live.onpointerdown=e=>{live.focus({preventScroll:true});stop();paint(projectCursor,false,true);const p=point(e),hit=[...hits].reverse().find(v=>p.x>=v.x-8&&p.x<=v.x+v.width+8&&p.y>=v.y-8&&p.y<=v.y+v.height+8);if(!hit){selected=-1;editLayer();redraw();return;}selected=hit.index;editLayer();dragLayer={p,x:layers[selected].x,y:layers[selected].y};live.setPointerCapture(e.pointerId);redraw();};
     live.onpointermove=e=>{if(!dragLayer)return;const p=point(e),l=layers[selected];l.x=Math.max(0,Math.min(1,dragLayer.x+(p.x-dragLayer.p.x)/540));l.y=Math.max(0,Math.min(1,dragLayer.y+(p.y-dragLayer.p.y)/960));redraw();};
     live.onpointerup=live.onpointercancel=()=>{if(dragLayer)saveLayout();dragLayer=null;};
     paint(projectCursor,false,true);
     videoEditorPanel.append(timeline);
   }
   const jpegRatio=node("select","");
   for(const [v,label] of [["1:1","1:1 · 1080 × 1080"],["4:5","4:5 · 1080 × 1350"],["3:4","3:4 · 1080 × 1440"],["9:16","9:16 · 1080 × 1920"]]){const o=node("option",label);o.value=v;jpegRatio.append(o);}
   const jpegRatioKey="mp-jpeg-ratio:"+endpoint+":"+t.revision;
   const jpegRatios=new Set(["1:1","4:5","3:4","9:16"]);
   jpegRatio.value=story?"9:16":"4:5";
   try{const saved=localStorage.getItem(jpegRatioKey);if(jpegRatios.has(saved))jpegRatio.value=saved;}catch{}
   function saveJpegRatio(){try{localStorage.setItem(jpegRatioKey,jpegRatio.value);}catch(e){status("Не вдалося зберегти формат JPEG: "+e.message);}}
   if(supportsImage){
     const panel=imageEditorPanel;panel.style.cssText="padding:12px;margin:12px 0;border:1px solid #aab4c3;border-radius:8px";
     const live=node("canvas","");jpegCanvas=live;live.width=540;live.height=675;live.style.cssText="display:block;width:100%;max-width:400px;height:auto;margin:12px auto;border-radius:6px;touch-action:none;cursor:move";
     mediaSection.body.append(node("p","Формат JPEG"),jpegRatio);
     panel.append(node("strong","Макет JPEG"),node("p","Натисніть текст для вибору шару; редагування — у розділі «Текст»."),live);
     let imageHits=[],drag=null;
     const paintImage=()=>{
       live.height=({"1:1":540,"4:5":675,"3:4":720,"9:16":960})[jpegRatio.value];
       const ctx=live.getContext("2d"),w=live.width,h=live.height,g=ctx.createLinearGradient(0,0,w,h);
       gradientInputs.forEach((input,i)=>g.addColorStop(i/2,input.value));ctx.fillStyle=g;ctx.fillRect(0,0,w,h);drawBackground(ctx,w,h);imageHits=[];
       layers.forEach((l,index)=>{
         ctx.font=l.size+"px "+(l.serif?"Georgia, serif":"Arial, sans-serif");ctx.textBaseline="alphabetic";ctx.fillStyle=l.color;const ascent=studioFontAscent(ctx,l.size);
         const lines=[];for(const para of l.text.split("\n")){let line="";for(const word of para.split(/\s+/)){const next=line?line+" "+word:word;if(line&&ctx.measureText(next).width>420){lines.push(line);line=word;}else line=next;}if(line)lines.push(line);}
         const factor={left:0,center:.5,right:1}[l.align],x=l.x*w,y=l.y*h,width=Math.max(30,...lines.map(line=>ctx.measureText(line).width));
         lines.slice(0,20).forEach((line,i)=>ctx.fillText(line,x-ctx.measureText(line).width*factor,y+i*l.size*1.25+ascent));
         if(lines.length)imageHits.push({index,x:x-width*factor,y,width,height:Math.min(20,lines.length)*l.size*1.25});
       });
       const hit=imageHits.find(v=>v.index===selected);if(hit){ctx.strokeStyle="#E7BC70";ctx.setLineDash([5,4]);ctx.strokeRect(hit.x-5,hit.y-5,hit.width+10,hit.height+10);ctx.setLineDash([]);}
     };
     const previousRedraw=redraw;redraw=()=>{previousRedraw();paintImage();};
     const point=e=>{const r=live.getBoundingClientRect();return {x:(e.clientX-r.left)/r.width*live.width,y:(e.clientY-r.top)/r.height*live.height};};
     bindCanvasDelete(live);
     live.onpointerdown=e=>{live.focus({preventScroll:true});const p=point(e),hit=[...imageHits].reverse().find(v=>p.x>=v.x-8&&p.x<=v.x+v.width+8&&p.y>=v.y-8&&p.y<=v.y+v.height+8);if(!hit){selected=-1;editLayer();redraw();return;}selected=hit.index;editLayer();drag={p,x:layers[selected].x,y:layers[selected].y};live.setPointerCapture(e.pointerId);redraw();};
     live.onpointermove=e=>{if(!drag)return;const p=point(e),l=layers[selected];l.x=Math.max(0,Math.min(1,drag.x+(p.x-drag.p.x)/live.width));l.y=Math.max(0,Math.min(1,drag.y+(p.y-drag.p.y)/live.height));redraw();};
     live.onpointerup=live.onpointercancel=()=>{if(drag)saveLayout();drag=null;};
     jpegRatio.onchange=()=>{drag=null;saveJpegRatio();showEditablePreview("image");paintImage();};paintImage();
   }
   if(supportsVideo&&!voicePanel.parentNode)voiceSection.body.append(voicePanel);
   async function readTracks(){
     if(!voiceManual&&currentVoiceTracks().some(({l,m})=>m.text!==l.text))throw Error("Текст змінено після озвучення. Оновіть відповідну фразу перед експортом.");
     if(!voiceManual&&(voiceMixActive||currentVoiceTracks().length)){await refreshVoiceMix();if(currentVoiceTracks().length&&(voiceMixSignature!==currentVoiceSignature()||!audioControls[0]?.file.files[0]))throw Error("Оновлений голосовий WAV ще не готовий. Повторіть рендер.");}
     const tracks=[];
     for(const c of audioControls){const source=c.file.files[0];if(!source)continue;
       const params=trackParams(c);for(const key of timelineParamKeys){if(!c[key].checkValidity()||!Number.isFinite(params[key]))throw Error("Перевірте параметри аудіо");}
       const edited=c.exportAudio?c.exportAudio():null,file=edited?.file||source;
       if(file.size>MAX_EXPORT_AUDIO_BYTES)throw Error("Аудіофайл для експорту перевищує 110 МБ");
       const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=reject;reader.readAsDataURL(file);});
       const track={data,...params};if(edited){track.start=edited.start;track.length=edited.length;}tracks.push(track);
     }return tracks;
   }
   const renderMedia=async(kind)=>{
     if(kind!==outputMode)throw Error("Спочатку виберіть відповідний режим генерації.");
     if(kind==="video"){
       await ensureVideoReady();
       if(hasPendingDirectorEdit())await applyDirectorTimeline();
       if(!videoBackgroundCatalogReady||videoBackgroundAsset&&!videoBackgroundReady)throw Error(videoBackgroundError||"Дочекайтеся завантаження фону відео.");
       if(layers.some(l=>cleanPromoText(l.text)!==l.text.trim()))throw Error("Приберіть службові мітки з текстових шарів та оновіть озвучення перед рендерингом.");
     }
     if(kind==="video"&&captionStyle.enabled&&sourceCaption?.captions?.length&&!sourceCaptionReady())throw Error("Субтитри не відповідають поточному відео/голосу. Відновіть вихідні параметри або приберіть субтитри.");
     const tracks=kind==="video"?await readTracks():[];
     if(kind==="video"&&layers.some(activeVoiceSync))await ensureWordAlignment();
     const renderLayers=layers.filter(l=>cleanPromoText(l.text)).map(l=>{const out={...l,text:cleanPromoText(l.text)};if(kind==="image"){out.animation="none";delete out.word_times;return out;}if(kind==="video"&&activeVoiceSync(l)){if(out.text!==l.text)throw Error("Приберіть службові мітки з текстового шару та оновіть його озвучення.");const times=projectWordTimes(l);if(!times?.length)throw Error("Не готові часові мітки слів");if(mergedLayerTimes(l).some(x=>x===null))throw Error("Не всі слова зіставлено. Прив’яжіть пропущені слова вручну або вимкніть синхронізацію цього шару.");out.word_times=times;}return out;});
     const seconds=Number(duration.value);
     if(kind==="video"&&(!Number.isFinite(seconds)||seconds<MIN_PROJECT_SECONDS||seconds>MAX_PROJECT_SECONDS))throw Error("Тривалість проєкту: 0,1–600 секунд");
     const rendered=await api(endpoint+"/render-card","POST",{revision:t.revision,palette:["burgundy","navy","ivory"].includes(palette.value)?palette.value:"burgundy",gradient:gradient(),
       headline:cleanPromoText(headline.value),subtitle:cleanPromoText(subtitle.value),layers:renderLayers,kind,background_asset_id:(kind==="video"?videoBackgroundAsset:backgroundAsset)?.asset_id||null,aspect_ratio:kind==="image"?jpegRatio.value:null,duration:kind==="video"?seconds:8,animation:kind==="video"?animation.value:"none",headline_animation:kind==="video"?animation.value:null,subtitle_animation:kind==="video"?subtitleAnimation.value:null,cta_animation:kind==="video"?ctaAnimation.value:null,audio:tracks,captions:kind==="video"&&captionStyle.enabled&&sourceCaptionReady()?sourceCaption.captions:[],caption_style:captionStyle,director_export:kind==="video"&&!!activeDirectorCut(),director_style:kind==="video"&&activeDirectorCut()?directorStyle:"none",director_master_audio:kind==="video"&&!!activeDirectorCut()&&directorMaster&&tracks.length>0});
     await loadMediaAssets(rendered.asset_id);if(rendered.qa)status("MP4 перевірено: 1080×1920 · "+rendered.qa.fps.toFixed(0)+" FPS · "+rendered.qa.duration.toFixed(2)+" с"+(rendered.mastering?" · "+rendered.mastering.integrated_lufs+" LUFS · "+rendered.mastering.true_peak_dbtp+" dBTP":""));else status(kind==="video"&&(seconds<3||seconds>60)?"Довгий/короткий MP4 збережено як приватний експорт. Для публікації створіть окремий ролик 3–60 с.":"Рендеринг завершено. Показано новий готовий файл. Вибір для публікації не змінено, якщо вже був затверджений інший файл.");
   };
   let directorPanel=null,runDirector=null,renderImageButton=null,renderVideoButton=null,importSourceUpload=null,reconnectSourceAudio=null;
   if(mediaEditable&&supported){
     exportSection.body.append(node("p",access.localOnly?"Приватна чернетка. Публікація потребує збереження та погодження тексту.":"Експорт створює новий файл із поточного монтажу."));
     if(supportsImage&&!editorOnly){renderImageButton=btn("Рендеринг JPEG",async()=>{if(outputMode!=="image")setPreviewMode("image",true);await renderMedia("image");});exportSection.body.append(renderImageButton);}
     if(supportsVideo){renderVideoButton=btn("Рендеринг MP4",async()=>{if(outputMode!=="video")setPreviewMode("video",true);await renderMedia("video");});exportSection.body.append(renderVideoButton);}
     if(supportsVideo){
       directorPanel=node("div","");
       directorPanel.className="mp-ai-director-panel";
       directorPanel.style.cssText="padding:12px;margin:10px 0;border:1px solid #aab4c3;border-radius:8px";
       directorPanel.append(node("h4","AI Director · аналіз та підготовка монтажу"));
       const directorMode=node("select","");
       directorMode.setAttribute("aria-label","AI Director: модель");
       for(const [value,label] of [["local","Qwen · локально"],["hybrid","Гібрид · Qwen → DeepSeek"],["deepseek","DeepSeek API"]]){
         const option=node("option",label);option.value=value;directorMode.append(option);
       }
       const directorModelKey="mp-ai-director-mode-v1:"+endpoint;
       const directorModels={local:"Qwen · локально",deepseek:"DeepSeek API",hybrid:"Гібрид · Qwen → DeepSeek"};
       directorMode.value="local";
       try{const saved=localStorage.getItem(directorModelKey);if(Object.hasOwn(directorModels,saved))directorMode.value=saved;}catch{}
       const directorModelInfo=node("p","");
       const selectedModelInfo=node("p","");
       function reflectDirectorModel(){
         const mode=directorMode.value;
         directorModelInfo.textContent=mode==="local"?"Whisper і Qwen працюють локально. Текст не передається до API.":mode==="deepseek"?"Whisper працює локально. Текстові фрази та контекст передаються до DeepSeek API для вибору ефектів.":"Whisper працює локально; Qwen перший. Якщо Qwen не поверне валідний план, текст може передаватися до DeepSeek API.";
         selectedModelInfo.textContent="Модель: "+directorModels[mode]+" (змінюється в розділі «Монтаж»).";
       }
       directorMode.onchange=()=>{try{localStorage.setItem(directorModelKey,directorMode.value);}catch{}reflectDirectorModel();};
       reflectDirectorModel();
       const directorLabel=node("label","Модель AI Director");directorLabel.style.cssText="display:block;font-weight:600;margin:8px 0 4px";
       directorLabel.append(directorMode);directorPanel.append(directorLabel,directorModelInfo);
       const asrMode=node("select",""),asrInfo=node("p","");
       const asrLabels={small:"Whisper.cpp Small · швидкий · CPU 4",turbo:"Whisper.cpp Large V3 Turbo · точний · CPU 8",legacy:"PyTorch Whisper · резервний"};
       const asrKey="mp-director-asr-mode-v1:"+endpoint;
       for(const [value,label] of Object.entries(asrLabels)){const o=node("option",label);o.value=value;asrMode.append(o);}
       asrMode.value="small";
       try{const saved=localStorage.getItem(asrKey);if(Object.hasOwn(asrLabels,saved))asrMode.value=saved;}catch{}
       const asrLabel=node("label","Модель розпізнавання мовлення (окремо від AI монтажу)");
       asrLabel.style.cssText="display:block;font-weight:600;margin:8px 0 4px";
       asrMode.setAttribute("aria-label","Модель розпізнавання мовлення");
       asrLabel.append(asrMode);directorPanel.append(asrLabel,asrInfo);
       function reflectASR(){asrInfo.textContent=asrLabels[asrMode.value]+" · перший аналіз локально, повторний з кешу. Зміна моделі потребує нового розпізнавання.";}
       asrMode.onchange=()=>{try{localStorage.setItem(asrKey,asrMode.value);}catch{}reflectASR();};
       reflectASR();
       void api(endpoint+"/ai-director/asr-models").then(r=>{
         if(!studio.isConnected)return;
         for(const o of asrMode.options)o.disabled=r.available?.[o.value]!==true;
         if(asrMode.selectedOptions[0]?.disabled){
           asrInfo.textContent="Вибрана модель не встановлена на сервері. Виберіть доступний варіант.";
         }
       }).catch(()=>{if(studio.isConnected)asrInfo.textContent="Не вдалося перевірити наявність локальних моделей.";});
       const directorInfo=node("p","Підбір ефектів лише для наявних текстових шарів.");
       const textEffects=node("div","");textEffectsPanel=textEffects;textEffects.style.cssText="margin:12px 0;padding:10px;border:1px solid #cbd5e1;border-radius:8px";
       textEffects.append(node("strong","Ефекти текстових шарів"),directorInfo,selectedModelInfo,btn("Підібрати анімації тексту",async()=>{
         const input=directorTextLayers();
         if(!input.length)throw Error("Немає текстових шарів");
         await planDirectorEffects(directorMode.value,input,"",true,true);
       }));
       // STUDIO_DIRECTOR_MODEL_HELPERS_BEGIN
       function directorSpeechSample(cues){
         if(!Array.isArray(cues)||!cues.length)return [];
         const indexes=[...new Set([0,Math.floor((cues.length-1)/2),cues.length-1])];
         return indexes.map(index=>({index,text:String(cues[index].text||"").trim().slice(0,300),start:cues[index].start})).filter(c=>c.text);
       }
       // STUDIO_DIRECTOR_MODEL_HELPERS_END
       function directorTextLayers(){
         return layers.map((l,id)=>({id,text:l.text,animation:l.animation})).filter(l=>l.text.trim());
       }
       async function planDirectorEffects(mode,input,speechContext="",applyToLayers=true,confirmApply=false){
         const snapshot=JSON.stringify(layers);
         const result=await api(endpoint+"/ai-director/animation-plan","POST",{revision:t.revision,mode,layers:input,speech_context:speechContext});
         if(!studio.isConnected||snapshot!==JSON.stringify(layers)||result.revision!==t.revision)throw Error("Проєкт змінився; повторіть запит");
         const allowed=new Set(["word","zoom","left","right","bottom","fade","typing"]);
         const expected=new Set(input.map(l=>l.id));
         if(result.mode!==mode||!["local","deepseek"].includes(result.provider)||(mode!=="hybrid"&&result.provider!==mode)||!Array.isArray(result.choices)||result.choices.length!==expected.size||result.choices.some(c=>!expected.delete(c.id)||!allowed.has(c.animation)))throw Error("Некоректний план AI");
         const labels=new Map(Array.from(animation.options).map(o=>[o.value,o.textContent]));
         const provider=directorModels[result.provider]||result.provider;
         const summary=result.choices.map(c=>input.find(l=>l.id===c.id).text.slice(0,75)+" → "+(labels.get(c.animation)||c.animation)).join("\n");
         if(applyToLayers){
           for(const c of result.choices){const l=layers[c.id];if(l.animation!==c.animation){l.animation=c.animation;applyAnimationEffect(l);}}
           status("AI-ефекти застосовано · "+provider);
         }
         return {provider,summary,fallback:!!result.fallback,applied:applyToLayers};
       }
       textSection.body.append(textEffects);
       const sourcePanel=node("div","");
       sourcePanel.style.cssText="margin-top:12px;padding:10px;border-top:1px solid #aab4c3";
       const sourceInfo=node("p","Завдання монтажу → аналіз усіх реплік → редагований план → склеювання відео й звуку. Без завдання — тільки субтитри та ефекти.");
       const sourceReport=node("div",""),captionEditor=node("div","");
       const liveProgress=node("p","");
       liveProgress.setAttribute("role","status");liveProgress.setAttribute("aria-live","polite");
       liveProgress.style.cssText="font-weight:600;white-space:pre-wrap;overflow-wrap:anywhere";
       const stageLabels={pending:"Очікування сервера",checking:"Перевірка файлу",probe:"FFprobe · перевірка медіа",extract_audio:"FFmpeg · витягування звуку",whisper:"Whisper · локальне розпізнавання",whisper_cache:"Whisper · використано кеш",visual:"FFmpeg · аналіз кадрів",visual_cache:"Аналіз кадрів · використано кеш",rank_batch:"Оцінювання реплік",deepseek_request:"Запит до DeepSeek API",rank_batch_done:"Пакет оцінено",provider_failed:"Помилка моделі",select_passages:"Відбір фрагментів",cut:"FFmpeg · склеювання відео",done:"Етап завершено",failed:"Етап завершився помилкою"};
       async function trackedDirectorRequest(route,body){
         const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
         let stopped=false,timer=null;
         const started=Date.now();
         liveProgress.textContent="Очікування сервера…";
         async function poll(){
           if(stopped||!studio.isConnected)return;
           try{
             const p=await api(endpoint+"/ai-director/progress?revision="+t.revision+"&operation_id="+id);
             if(stopped||!studio.isConnected)return;
             const d=p.details||{};
             liveProgress.textContent=(stageLabels[p.stage]||p.stage)+(d.provider?" · "+d.provider:"")+(d.model?" · "+d.model:"")+(d.batch?" · пакет "+d.batch+"/"+d.batches:"")+
               " · "+Math.floor(p.elapsed_seconds??((Date.now()-started)/1000))+" с"+(p.stage_seconds===undefined?"":" (етап "+Math.floor(p.stage_seconds)+" с)");
           }catch(e){if(!stopped)liveProgress.textContent="Діагностика тимчасово недоступна · "+Math.floor((Date.now()-started)/1000)+" с";}
           if(!stopped)timer=setTimeout(poll,1200);
         }
         timer=setTimeout(poll,300);
         try{
           const result=await api(endpoint+route+"?operation_id="+id,"POST",body);
           liveProgress.textContent="Етап завершено · "+Math.floor((Date.now()-started)/1000)+" с";
           return result;
         }catch(e){liveProgress.textContent="Помилка: "+e.message;throw e;}
         finally{stopped=true;clearTimeout(timer);}
       }
       sourceReport.setAttribute("role","status");sourceReport.setAttribute("aria-live","polite");
       const importButton=node("button","Застосувати субтитри до оригінального голосу");
       importButton.type="button";importButton.className="btn";importButton.hidden=true;
       let analyzed=null,semanticPlan=null,semanticResult=null,latestPlanVersion=0,planHistory=[];
       const goalKey="mp-director-goal-v1:"+endpoint;
       const goal=node("textarea",""),target=node("input",""),tighten=node("input",""),strongest=node("input","");
       goal.rows=4;goal.maxLength=1200;goal.style.width="100%";goal.placeholder="Наприклад: вибери найсильніші аргументи, прибери повтори, зроби короткий Reels для запису на консультацію.";
       target.type="number";target.min="5";target.max="180";target.step="1";target.value="45";
       tighten.type=strongest.type="checkbox";tighten.checked=true;
       try{const saved=JSON.parse(localStorage.getItem(goalKey)||"null");if(saved){goal.value=String(saved.goal||"").slice(0,1200);if(Number.isInteger(saved.target)&&saved.target>=5&&saved.target<=180)target.value=String(saved.target);tighten.checked=saved.tighten!==false;strongest.checked=!!saved.strongest;}}catch{}
       function saveGoal(){try{localStorage.setItem(goalKey,JSON.stringify({goal:goal.value,target:Number(target.value),tighten:tighten.checked,strongest:strongest.checked}));}catch{}}
       for(const el of [goal,target,tighten,strongest])el.addEventListener("change",saveGoal);
       const goalBox=node("div","");goalBox.style.cssText="margin:10px 0;padding:10px;border:1px solid #cbd5e1;border-radius:8px";
       const tightLabel=node("label"," Скорочувати довгі паузи");tightLabel.prepend(tighten);
       const hookLabel=node("label"," Найсильніша репліка першою (можна змінити порядок)");hookLabel.prepend(strongest);
       goalBox.append(node("strong","Завдання монтажу"),goal,node("p","Максимальна тривалість ролика, секунд"),target,node("p",""),tightLabel,node("p",""),hookLabel);
       directorPanel.append(goalBox);
       const semanticPanel=node("div","");semanticPanel.style.cssText="margin:10px 0";
       const sceneBox=node("details",""),stylePick=node("select",""),masterCheck=node("input",""),sceneInfo=node("div","");
       sceneBox.open=true;sceneBox.style.cssText="padding:10px;border:1px solid #cbd5e1;border-radius:8px;margin:10px 0";
       for(const [value,name] of [["none","Без зуму"],["subtle","Спокійний · до 4%"],["dynamic","Динамічний · до 8%"]]){const opt=node("option",name);opt.value=value;stylePick.append(opt);}
       stylePick.value=directorStyle;stylePick.onchange=()=>{directorStyle=stylePick.value;saveDirectorStyle();updateDirectorStyleInfo();redraw();};
       masterCheck.type="checkbox";masterCheck.checked=directorMaster;masterCheck.onchange=()=>{directorMaster=masterCheck.checked;saveDirectorStyle();};
       const masterLabel=node("label"," Фінальне зведення: −14 LUFS, пік ≤ −1 dBTP");masterLabel.prepend(masterCheck);
       sceneBox.append(node("summary","Розкадровка та динаміка нарізки"),node("p","Стиль зуму в місцях склейки"),stylePick,masterLabel,sceneInfo);
       directorPanel.append(sceneBox);
       updateDirectorStyleInfo=()=>{
         sceneInfo.replaceChildren();
         const cut=activeDirectorCut();
         if(!cut){sceneInfo.append(node("p","Спочатку створіть нарізку і використайте її у редакторі."));return;}
         const scenes=cut.scene_presets?.[directorStyle]||[];
         sceneInfo.append(node("p",scenes.length+" сцен · "+scenes.filter(s=>s.kind==="zoom").length+" плавних акцентів. Зум відображається у прев’ю та фінальному MP4."));
         const detail=node("details","");detail.append(node("summary","Таймінги сцен"));
         for(const s of scenes)detail.append(node("p",(s.start_frame/30).toFixed(2)+"–"+(s.end_frame/30).toFixed(2)+" с · "+(s.kind==="zoom"?"Зум "+Math.round((s.scale_to-1)*100)+"%":"Прямий кадр")));
         sceneInfo.append(detail,btn("Завантажити cues.json",async()=>{
           const data=await api(endpoint+"/ai-director/cues/"+cut.asset_id+"?revision="+t.revision+"&style="+directorStyle);
           const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
           const a=node("a","");a.href=url;a.download="cues.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
         }));
       };
       updateDirectorStyleInfo();
       const stylePanel=node("details",""),styleSample=node("canvas","");
       stylePanel.open=true;stylePanel.style.cssText="margin:12px 0;padding:10px;border:1px solid #cbd5e1;border-radius:8px";
       stylePanel.append(node("summary","Оформлення субтитрів"));
       styleSample.width=270;styleSample.height=480;styleSample.style.cssText="display:block;width:135px;height:240px;background:#334155;border-radius:8px;margin:10px 0";
       const preset=node("select","");
       for(const [key,label] of [["custom","Власні налаштування"],["classic","Класичні · білий текст на темному"],["clean","Без підкладки · контур"],["accent","Акцент · золотий / великі літери"],["elegant","Елегантні · з засічками"]]){
         const option=node("option",label);option.value=key;preset.append(option);
       }
       const styleControls={};
       function drawCaptionSample(){
         const ctx=styleSample.getContext("2d");if(!ctx)return;
         ctx.fillStyle="#334155";ctx.fillRect(0,0,270,480);
         paintSourceCaption(ctx,270,480,sourceCaption?.captions?.[0]?.text||"Приклад субтитрів",captionStyle);
       }
       function updateCaptionStyle(){
         saveCaptionStyle();drawCaptionSample();redraw();
       }
       function syncCaptionControls(){
         for(const [key,el] of Object.entries(styleControls)){
           if(el.type==="checkbox")el.checked=captionStyle[key];else el.value=String(captionStyle[key]);
         }
         preset.value=Object.keys(captionStylePresets).find(key=>JSON.stringify(captionStylePresets[key])===JSON.stringify(captionStyle))||"custom";
       }
       preset.onchange=()=>{if(captionStylePresets[preset.value]){captionStyle={...captionStylePresets[preset.value],enabled:captionStyle.enabled};syncCaptionControls();updateCaptionStyle();}};
       stylePanel.append(node("p","Стиль (для всіх субтитрів)"),preset,styleSample);
       for(const [key,label,type,min,max,step] of [
         ["enabled","Показувати субтитри","checkbox"],["size","Розмір шрифту","number",14,50,1],
         ["color","Колір тексту","color"],["background","Колір фону / контуру","color"],
         ["opacity","Непрозорість підкладки (0–1)","number",0,1,.05],
         ["position","Вертикальна позиція (0,12–0,86)","range",.12,.86,.01],
         ["font_family","Шрифт","select"],["uppercase","Великі літери","checkbox"],
         ["outline","Товщина контуру","number",0,4,1]]){
         const row=node("label",label+" "),el=node(type==="select"?"select":"input","");
         row.style.cssText="display:flex;align-items:center;gap:8px;margin:8px 0;flex-wrap:wrap";
         if(type==="select"){
           for(const [value,name] of [["sans","Arial / без засічок"],["serif","Georgia / із засічками"]]){const opt=node("option",name);opt.value=value;el.append(opt);}
         }else el.type=type;
         if(min!==undefined){el.min=String(min);el.max=String(max);el.step=String(step);}
         if(type==="number")el.style.width="90px";
         styleControls[key]=el;
         el.oninput=()=>{const value=type==="checkbox"?el.checked:(type==="number"||type==="range")?Number(el.value):el.value;if(el.value===""&&type==="number")return;captionStyle=normalizeCaptionStyle({...captionStyle,[key]:value});preset.value="custom";updateCaptionStyle();};
         el.onchange=()=>syncCaptionControls();
         row.append(el);stylePanel.append(row);
       }
       syncCaptionControls();drawCaptionSample();
       function showCaptions(){
         captionEditor.replaceChildren(stylePanel);drawCaptionSample();
         if(!sourceCaption?.captions?.length)return;
         const detail=node("details",""),summary=node("summary","Доріжка субтитрів · "+sourceCaption.captions.length+" фрагментів");
         detail.append(summary);
         for(const cue of sourceCaption.captions){
           const row=node("div","");row.style.cssText="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:5px 0";
           const a=node("input",""),b=node("input",""),text=node("input","");
           for(const [el,key,label] of [[a,"start","Початок"],[b,"end","Кінець"]]){
             el.type="number";el.min="0";el.max=String(sourceCaption.duration);el.step="any";el.value=String(cue[key]);el.setAttribute("aria-label",label);el.style.cssText="width:90px";
             el.onchange=()=>{const old=cue[key];cue[key]=Number(el.value);if(!validSourceCues(sourceCaption.captions,sourceCaption.duration)){cue[key]=old;el.value=String(old);status("Некоректний таймінг субтитрів");return;}saveSourceCaptions();redraw();};
           }
           text.value=cue.text;text.maxLength=100;text.style.cssText="flex:1;min-width:160px";
           text.onchange=()=>{const old=cue.text;cue.text=text.value.trim();if(!validSourceCues(sourceCaption.captions,sourceCaption.duration)){cue.text=old;text.value=old;return;}saveSourceCaptions();redraw();};
           row.append(a,b,text);detail.append(row);
         }
         const clear=btn("Прибрати субтитри",async()=>{sourceCaption=null;saveSourceCaptions();showCaptions();redraw();status("Субтитри прибрано. Голос і відео збережено.");});
         captionEditor.append(detail,clear);
       }
       showCaptions();
       async function analyzeSourceVideo(){
         await ensureVideoReady();
         if(!videoBackgroundCatalogReady||videoBackgroundAsset?.kind!=="video")throw Error("Спочатку виберіть або завантажте вихідне MP4.");
         const asset=videoBackgroundAsset.asset_id;analyzed=null;importButton.hidden=true;sourceReport.textContent="Розпізнавання мовлення локально…";
         const selectedASR=asrMode.value;
         if(asrMode.selectedOptions[0]?.disabled)throw Error("Вибрана модель розпізнавання не встановлена.");
         const result=await trackedDirectorRequest("/ai-director/analyze-video",{revision:t.revision,asset_id:asset,asr_mode:selectedASR});
         if(result.asr_mode!==selectedASR)throw Error("Сервер повернув іншу модель розпізнавання.");
         if(!studio.isConnected||videoBackgroundAsset?.asset_id!==asset||result.asset_id!==asset||result.revision!==t.revision)throw Error("Вихідне відео змінилося.");
         if(!validSourceCues(result.captions,result.duration)||!result.captions.length||typeof result.audio_b64!=="string")throw Error("Некоректний план субтитрів");
         analyzed=result;sourceReport.replaceChildren(node("p",result.transcript_cache_hit?"Whisper: використано збережену розшифровку.":"Whisper: нове розпізнавання збережено."),node("p","Тривалість: "+result.duration.toFixed(2)+" с · субтитрів: "+result.captions.length+" · кандидатів на вирізання пауз: "+result.pause_candidates.length),node("p","Розпізнано: "+result.transcript));
         if(result.asr_model){
           sourceReport.prepend(node("p",(result.asr_engine||"Whisper")+": "+result.asr_model+" · "+(result.asr_profile==="accurate"?"точний профіль":"швидкий профіль")+(result.asr_threads?" · CPU "+result.asr_threads:"")));
           if(result.asr_grouped_units)sourceReport.append(node("p","Групи слів зі спільним виміряним таймінгом: "+result.asr_grouped_units+". Межі потребують перевірки."));
           const q=result.asr_confidence;
           if(q&&q.low_confidence_words){
             const review=node("details","");review.append(node("summary","Слова з низькою впевненістю Whisper: "+q.low_confidence_words+" / "+q.word_count));
             review.append(node("p","Це оцінка моделі, а не підтверджені помилки. Звірте з оригіналом перед монтажем."));
             for(const w of result.words.filter(w=>w.probability<q.threshold))review.append(node("p",w.start.toFixed(2)+"–"+w.end.toFixed(2)+" с · "+w.text));
             sourceReport.append(review);
           }
         }
         if(result.pause_candidates.length){const gaps=node("details","");gaps.append(node("summary","Паузи (лише пропозиції, відео не змінено)"));for(const gap of result.pause_candidates)gaps.append(node("p",gap.start.toFixed(2)+"–"+gap.end.toFixed(2)+" с"));sourceReport.append(gaps);}
         importButton.hidden=false;status("Аналіз завершено. Перевірте текст і застосуйте субтитри.");
         return result;
       }
       sourcePanel.append(sourceInfo,sourceReport,importButton,semanticPanel);
       textSection.body.append(captionEditor);
       function requireEmptyVoice(){
         const c=audioControls[0];
         if(!c||!studio.isConnected)throw Error("Голосова доріжка недоступна");
         if(c.file.files[0]||currentVoiceTracks().length||savedVoiceTrack.source==="manual")throw Error("У проєкті вже є голос. Імпорт не перезаписує наявний монтаж. Використайте матеріал без голосу.");
         return c;
       }
       function sourceFileFrom(plan){
         if(plan.revision!==t.revision||!Number.isFinite(plan.duration)||plan.duration<MIN_PROJECT_SECONDS||plan.duration>MAX_PROJECT_SECONDS||!/^[a-f0-9]{32}$/.test(plan.asset_id))throw Error("Некоректне джерело");
         const bytes=Uint8Array.from(atob(plan.audio_b64),ch=>ch.charCodeAt(0));
         if(bytes.length!==plan.audio_bytes||bytes.length<=44||bytes.length>MAX_SOURCE_WAV_BYTES)throw Error("Некоректний WAV");
         return new File([bytes],"source-"+plan.asset_id+".wav",{type:"audio/wav"});
       }
       async function installSourceAudio(plan,replacement=null){
         const c=replacement?audioControls[0]:requireEmptyVoice(),file=sourceFileFrom(plan);
         if(!c||replacement&&c.file.files[0]!==replacement)throw Error("Голосова доріжка змінилася");
         if(videoBackgroundAsset?.asset_id!==plan.asset_id)throw Error("Вихідне відео змінилося");
         const context=new AudioContext();
         try{const buffer=await context.decodeAudioData(await file.arrayBuffer());if(Math.abs(buffer.duration-plan.duration)>.03)throw Error("Тривалість оригінального голосу не збігається з відео");}finally{await context.close();}
         if(!studio.isConnected||videoBackgroundAsset?.asset_id!==plan.asset_id||(replacement?c.file.files[0]!==replacement:!!c.file.files[0]))throw Error("Проєкт змінився");
         await musicStorage(manualVoiceScope,"full",file,null);
         const dt=new DataTransfer();dt.items.add(file);c.file.files=dt.files;
         stopTimelinePreview();voiceManual=true;voiceMixActive=false;voiceMixSignature="";voiceAlignmentRanges=[];++voiceMixEpoch;
         for(const l of layers){layerAlignmentMemory.delete(l);layerSyncErrors.delete(l);}
         duration.value=String(plan.duration);saveProjectDuration();duration.dispatchEvent(new Event("input",{bubbles:true}));
         for(const [key,value] of [["start",0],["offset",0],["rate",1],["volume",0],["fade_in",0],["fade_out",0]])c[key].value=String(value);
         await c.file.onchange(undefined,true);c.length.value=String(plan.duration);c.clampRange();saveVoiceTrack(c,"manual",plan.duration);
         videoBackgroundStatus.textContent="Вихідне MP4 · "+plan.duration.toFixed(2)+" с · оригінальний звук на доріжці «Голос»";
         // Old captions cannot belong to a newly imported source.
         sourceCaption=null;saveSourceCaptions();showCaptions();renderSyncProgress();redraw();
         paintDirectorClips();return file;
       }
       applyDirectorTimeline=async()=>{
         const cut=directorCuts.get(videoBackgroundAsset?.asset_id),d=directorDraft;
         if(!cut||d?.asset_id!==cut.asset_id||!hasPendingDirectorEdit())return;
         await ensureVideoReady();
         if(Math.abs(Number(duration.value)-cut.duration)>=.12)throw Error("Поверніть тривалість проєкту до тривалості монтажу перед застосуванням кліпів.");
         const c=audioControls[0],old=c?.file.files[0],p=c?trackParams(c):null;
         if(!old||!voiceManual||old.name!=="source-"+cut.asset_id+".wav"||Math.abs(p.start)>.005||Math.abs(p.offset)>.005||Math.abs(p.rate-1)>.0001)throw Error("Голосова доріжка змінена окремо. Монтаж не перезаписано.");
         stopTimelinePreview();
         status("Застосування меж відео та аудіо з оригіналу…");
         const active=await api(endpoint+"/ai-director/extract-source-audio","POST",{revision:t.revision,asset_id:cut.asset_id});
         const expected=sourceFileFrom(active),a=new Uint8Array(await old.arrayBuffer()),b=new Uint8Array(await expected.arrayBuffer());
         if(a.length!==b.length||!a.every((v,i)=>v===b[i])||(Math.abs(p.length-cut.duration)>.03&&Math.abs(p.length-active.duration)>.03))throw Error("Голосова доріжка змінена вручну; монтаж не перезаписано.");
         const global=Object.fromEntries(["volume","fade_in","fade_out"].map(k=>[k,c[k].value]));
         const result=await trackedDirectorRequest("/ai-director/semantic-cut",{revision:t.revision,asset_id:cut.source_asset_id,asr_mode:cut.asr_mode||"legacy",ranges:d.video,audio_ranges:d.audio,parent_cut_asset_id:cut.asset_id});
         if(!studio.isConnected||videoBackgroundAsset?.asset_id!==cut.asset_id||c.file.files[0]!==old||result.source_asset_id!==cut.source_asset_id||!validSourceCues(result.captions,result.duration))throw Error("Проєкт змінився або результат монтажу некоректний.");
         await musicStorage(manualVoiceScope+":director-backup:"+cut.asset_id,"full",old,{duration:Number(duration.value),voice:savedVoiceTrack,captions:sourceCaption});
         directorCuts.set(result.asset_id,{asset_id:result.asset_id,source_asset_id:result.source_asset_id,plan_version:result.plan_version,duration:result.duration,time_map:result.time_map,scene_presets:result.scene_presets,source_duration:result.source_duration,audio_ranges:result.audio_ranges,asr_mode:result.asr_mode});
         await loadMediaAssets(null,result.asset_id);
         await installSourceAudio(result,old);
         for(const [key,value] of Object.entries(global)){c[key].value=value;c[key].dispatchEvent(new Event("input",{bubbles:true}));}
         saveVoiceTrack(c,"manual",result.duration);
         sourceCaption={asset_id:result.asset_id,duration:result.duration,audioName:"source-"+result.asset_id+".wav",audioBytes:result.audio_bytes,captions:result.captions};
         saveSourceCaptions();showCaptions();redraw();paintDirectorClips();
         try{localStorage.removeItem(directorEditKey(cut.asset_id));}catch{}
         status("Монтаж застосовано · "+result.duration.toFixed(2)+" с. "+correctionSummary(result)+" Текстові шари та музику перевірте перед експортом.");
         if(!videoBackgroundReady){
           const v=videoBackgroundSource;
           await new Promise((resolve,reject)=>{
             if(videoBackgroundReady){resolve();return;}
             if(!v||videoBackgroundError){reject(Error(videoBackgroundError||"Новий відеоряд недоступний"));return;}
             let timer;const cleanup=()=>{clearTimeout(timer);v.removeEventListener("loadeddata",ready);v.removeEventListener("error",failed);};
             const ready=()=>{cleanup();if(videoBackgroundSource===v&&videoBackgroundReady)resolve();else reject(Error("Відеоряд змінився"));};
             const failed=()=>{cleanup();reject(Error("Зміни збережено, але нове відео ще не завантажено. Повторіть експорт."));};
             timer=setTimeout(failed,15000);v.addEventListener("loadeddata",ready,{once:true});v.addEventListener("error",failed,{once:true});
           });
         }
       };
       async function importExistingSource(){
         await ensureVideoReady();requireEmptyVoice();
         if(!videoBackgroundCatalogReady||videoBackgroundAsset?.kind!=="video")throw Error("Виберіть MP4 у списку підкладок.");
         const asset=videoBackgroundAsset.asset_id;
         sourceReport.textContent="Витягування оригінального аудіо…";
         const plan=await api(endpoint+"/ai-director/extract-source-audio","POST",{revision:t.revision,asset_id:asset});
         if(plan.asset_id!==asset||videoBackgroundAsset?.asset_id!==asset)throw Error("Відео змінилося");
         await installSourceAudio(plan);
         sourceReport.textContent="Оригінальний голос додано · "+plan.duration.toFixed(2)+" с. Whisper ще не запускався.";
         status("Відео та оригінальний голос синхронізовано.");
       }
       importSourceUpload=async(file,upload,report)=>{
         setPreviewMode("video",true);
         await ensureVideoReady();requireEmptyVoice();
         report("Завантаження вихідного відео…");
         const uploaded=await upload(file,"video/mp4","background");
         const asset=uploaded.asset_id;
         report("Витягування оригінального звуку…");
         // The file is already saved privately. Keep it selectable even if
         // audio extraction rejects the duration, codec or absence of audio.
         let plan;
         try{
           plan=await api(endpoint+"/ai-director/extract-source-audio","POST",{revision:t.revision,asset_id:asset});
         }catch(e){
           await loadMediaAssets(null,asset);
           throw Error("MP4 збережено в медіатеці, але звук не імпортовано: "+e.message);
         }
         if(plan.asset_id!==asset||!studio.isConnected)throw Error("Джерело змінилося");
         await loadMediaAssets(null,asset);
         await installSourceAudio(plan);
         setPreviewMode("video",true);montageSection.details.open=true;
         report("Відео й оригінальна аудіодоріжка готові · "+plan.duration.toFixed(2)+" с. Наступний крок — AI Director.");
         status("Відео та звук імпортовано. Live Preview готовий.");
       };
       reconnectSourceAudio=async()=>{setPreviewMode("video",true);await importExistingSource();};
       async function applyAnalyzedCaptions(confirmApply=true){
         const plan=analyzed;if(!plan||videoBackgroundAsset?.asset_id!==plan.asset_id||plan.revision!==t.revision)throw Error("Повторіть аналіз актуального відео");
         await ensureVideoReady();
         const c=audioControls[0],expected=sourceFileFrom(plan);
         if(!c||!studio.isConnected)throw Error("Голосова доріжка недоступна");
         const existing=c.file.files[0];
         if(existing){
           const p=trackParams(c);
           if(!voiceManual||existing.name!==expected.name||existing.size!==expected.size||Math.abs(Number(duration.value)-plan.duration)>.005||Math.abs(p.start)>.005||Math.abs(p.offset)>.005||Math.abs(p.rate-1)>.0001||Math.abs(p.length-plan.duration)>.03)throw Error("Поточний голос або таймінги не відповідають вихідному MP4. Субтитри не застосовано.");
           const a=new Uint8Array(await existing.arrayBuffer()),b=new Uint8Array(await expected.arrayBuffer());
           if(!a.every((v,i)=>v===b[i]))throw Error("Голосова доріжка змінена. Субтитри не застосовано.");
         }else{
           requireEmptyVoice();
           await installSourceAudio(plan);
         }
         if(sourceCaption?.captions?.length)try{localStorage.setItem(sourceCaptionKey+":before-analysis",JSON.stringify(sourceCaption));}catch(e){throw Error("Не вдалося зберегти попередні субтитри: "+e.message);}
         sourceCaption={asset_id:plan.asset_id,duration:plan.duration,audioName:expected.name,audioBytes:expected.size,captions:plan.captions};
         saveSourceCaptions();showCaptions();renderSyncProgress();redraw();importButton.hidden=true;analyzed=null;status("Субтитри додано до оригінального голосу. Перевірте Live Preview.");
         return true;
       }
       importButton.onclick=()=>void action(async()=>{try{await applyAnalyzedCaptions();}catch(e){sourceReport.append(node("p","Не застосовано: "+e.message));throw e;}});
       async function backupSemanticDraft(){
         if(!semanticPlan)return;
         try{localStorage.setItem("mp-director-before-action:"+endpoint+":"+t.revision,JSON.stringify(semanticPlan));}
         catch(e){throw Error("Не вдалося зберегти резервну копію плану: "+e.message);}
       }
       function correctionSummary(result){const r=result.correction_report;return r?"Виправлені фрагменти: "+(r.applied?.length||0)+(r.skipped?.length?" · потребують ручної перевірки субтитрів: "+r.skipped.length:"")+".":"";}
       async function saveSemanticPlan(){
         const plan=semanticPlan;if(!plan)throw Error("Немає монтажного плану");
         if(plan.passages.some(p=>!p.text.trim()||p.text.length>6000))throw Error("Текст фрагмента не може бути порожнім або довшим за 6000 символів.");
         const payload={revision:t.revision,asset_id:plan.asset_id,expected_version:latestPlanVersion,provider:plan.provider,goal:plan.goal,asr_mode:plan.asr_mode||"legacy",
           analyzed_words:plan.analyzed_words,analyzed_passages:plan.analyzed_passages,visual_sample_count:plan.visual_sample_count||0,passages:plan.passages.map(p=>({id:p.id,text:p.text.trim(),original_text:p.original_text||null,text_ranges:p.text_ranges||null,score:p.score,keep:p.keep,ranges:p.ranges,visual:p.visual||null}))};
         const saved=await api(endpoint+"/ai-director/project","POST",payload);
         if(!studio.isConnected||saved.asset_id!==plan.asset_id||saved.revision!==t.revision)throw Error("Проєкт змінився");
         latestPlanVersion=saved.version;plan.version=saved.version;plan.source_duration=saved.source_duration;
         return saved;
       }
       restoreDirectorProject=async(version=null)=>{
         const result=await api(endpoint+"/ai-director/project?revision="+t.revision+(version===null?"":"&version="+version));
         if(!studio.isConnected)return;
         latestPlanVersion=result.latest_version;planHistory=result.history;
         directorCuts=new Map(result.cuts.map(c=>[c.asset_id,c]));paintDirectorClips();
         if(result.plan){semanticPlan=result.plan;semanticResult=null;showSemanticPlan();}
       };
       function showSemanticPlan(){
         semanticPanel.replaceChildren();
         const plan=semanticPlan;if(!plan)return;
         semanticPanel.append(node("h4","Монтажний план · "+plan.provider+" · версія "+(plan.version||"нова")),node("p","Проаналізовано "+plan.analyzed_words+" слів, "+plan.analyzed_passages+" фрагментів. Межі кліпів редагуються у кадрах (30 кадрів/с). Зміни застосовуються після нового склеювання."));
         semanticPanel.append(node("p","Локальний аналіз кадрів: "+(plan.visual_sample_count||0)+" вимірів (кожні 2 с). Яскравість, контраст, деталізація, зміна кадру; без розпізнавання міміки."));
         if(planHistory.length){
           const history=node("select","");history.setAttribute("aria-label","Версія монтажу");
           for(const item of planHistory){const option=node("option","Версія "+item.version);option.value=String(item.version);history.append(option);}
           history.value=String(plan.version||latestPlanVersion);
           semanticPanel.append(history,btn("Відкрити версію плану",async()=>{await backupSemanticDraft();await restoreDirectorProject(Number(history.value));}));
         }
         semanticPanel.append(btn("Зберегти версію монтажу",async()=>{await saveSemanticPlan();await restoreDirectorProject();status("Монтажний план збережено на сервері.");}));
         const total=()=>plan.passages.filter(p=>p.keep).flatMap(p=>p.ranges).reduce((s,r)=>s+(r.end_frame-r.start_frame)/30,0);
         const lengthInfo=node("strong","");
         semanticPanel.append(lengthInfo);
         const list=node("div","");
         semanticPanel.append(node("small","Виправляйте слова вручну або скористайтеся перевіркою правопису. Пропозиції AI застосовуються лише після підтвердження; звук і межі кліпів не змінюються."),list);
         function redrawList(){
           lengthInfo.textContent="Тривалість плану: "+total().toFixed(2)+" с";
           list.replaceChildren();
           plan.passages.forEach((p,i)=>{
             const row=node("div","");row.style.cssText="padding:8px;border:1px solid #cbd5e1;margin:6px 0;border-radius:6px";
             const keep=node("input","");keep.type="checkbox";keep.checked=p.keep;keep.onchange=()=>{p.keep=keep.checked;lengthInfo.textContent="Тривалість плану: "+total().toFixed(2)+" с";};
             if(!p.original_text)p.original_text=p.text;
             if(!p.text_ranges)p.text_ranges=p.ranges.map(r=>({...r}));
             const label=node("label"," Залишити фрагмент");label.style.cssText="display:flex;align-items:center;gap:6px;margin-bottom:6px";keep.style.cssText="width:auto;margin:0";label.prepend(keep);
             const transcript=node("textarea","");transcript.value=p.text;transcript.lang="uk";transcript.spellcheck=true;transcript.maxLength=6000;transcript.rows=Math.max(2,Math.min(7,Math.ceil(p.text.length/80)));
             transcript.style.cssText="display:block;width:100%;box-sizing:border-box;resize:vertical;font:inherit;padding:8px;margin:6px 0";
             transcript.setAttribute("aria-label","Розпізнаний текст фрагмента "+(i+1));
             const review=node("div",""),editState=node("small","");
             function updateTextState(){editState.textContent=p.text.trim()===p.original_text.trim()?"Оригінальний текст Whisper":"Текст виправлено вручну / AI · збережіть версію монтажу";}
             updateTextState();
             transcript.oninput=()=>{p.text=transcript.value;review.replaceChildren();updateTextState();};
             const proof=btn("Перевірити орфографію",async()=>{
               const before=transcript.value.trim();
               if(!before)throw Error("Введіть текст фрагмента");
               const provider=directorMode.value==="deepseek"?"deepseek":"local";
               review.textContent="Перевірка правопису · "+(provider==="local"?"Qwen локально":"DeepSeek API")+"…";
               try{
                 const result=await api(endpoint+"/ai-director/proofread","POST",{revision:t.revision,asset_id:plan.asset_id,text:before,provider});
                 if(!studio.isConnected||semanticPlan!==plan||p.text.trim()!==before||!review.isConnected)return;
                 if(result.asset_id!==plan.asset_id||result.revision!==t.revision||result.provider!==provider||typeof result.text!=="string"||!result.text.trim()||result.text.length>6000)throw Error("Некоректна відповідь перевірки");
                 if(result.text===before){review.textContent="AI не запропонував виправлень.";return;}
                 const suggestion=node("p",result.text);suggestion.style.cssText="white-space:pre-wrap;padding:8px;background:#eff6ff;color:#172033;border:1px solid #bfdbfe;border-radius:5px";
                 const accept=node("button","Прийняти виправлення"),dismiss=node("button","Залишити мій текст");accept.type=dismiss.type="button";
                 accept.onclick=()=>{if(busy||p.text.trim()!==before)return;p.text=result.text;transcript.value=p.text;review.replaceChildren();updateTextState();};
                 dismiss.onclick=()=>review.replaceChildren();
                 review.replaceChildren(node("strong","Запропонований варіант"),suggestion,accept,dismiss);
               }catch(e){review.textContent="Перевірка не виконана: "+e.message;throw e;}
             });
             proof.title="Перевірка через вибрану модель: Qwen локально; у режимі DeepSeek текст фрагмента передається до API.";
             const original=node("details","");original.append(node("summary","Початковий текст Whisper"),node("p",p.original_text));
             const revert=node("button","Відновити текст Whisper");revert.type="button";revert.onclick=()=>{if(busy)return;p.text=p.original_text;transcript.value=p.text;review.replaceChildren();updateTextState();};
             const times=p.ranges.map(r=>(r.start_frame/30).toFixed(2)+"–"+(r.end_frame/30).toFixed(2)+" с").join(" · ");
             const up=node("button","↑"),down=node("button","↓");
             for(const b of [up,down]){b.type="button";b.className="btn";}up.disabled=i===0;down.disabled=i===plan.passages.length-1;
             up.onclick=()=>{if(i>0){[plan.passages[i-1],plan.passages[i]]=[plan.passages[i],plan.passages[i-1]];redrawList();}};
             down.onclick=()=>{if(i+1<plan.passages.length){[plan.passages[i+1],plan.passages[i]]=[plan.passages[i],plan.passages[i+1]];redrawList();}};
             row.append(label,transcript,editState,proof,review,original,revert,node("p",times+" · оцінка "+p.score+"/9"),up,down);
             if(p.visual)row.append(node("small","Кадри: "+p.visual.samples+" · контраст "+p.visual.contrast+" · деталізація "+p.visual.edge_detail+" · зміна "+(p.visual.frame_change??"—")));
             for(const [j,r] of p.ranges.entries()){
               const controls=node("div","");controls.style.cssText="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:5px 0";
               controls.append(node("small","Кліп "+(j+1)+" · кадри"));
               for(const [key,name] of [["start_frame","IN"],["end_frame","OUT"]]){
                 const input=node("input","");input.type="number";input.step="1";input.min="0";input.max=String(Math.floor(plan.source_duration*30+1e-6));input.value=String(r[key]);input.style.width="90px";input.setAttribute("aria-label",name+" кліпу "+(j+1));
                 input.onchange=()=>{const v=Number(input.value),old=r[key];r[key]=v;if(!input.value||!Number.isInteger(v)||v<0||r.start_frame>=r.end_frame||r.end_frame>Math.floor(plan.source_duration*30+1e-6)){r[key]=old;input.value=String(old);status("Некоректна межа кліпу");return;}lengthInfo.textContent="Тривалість плану: "+total().toFixed(2)+" с";};
                 controls.append(node("label",name),input);
               }
               if(p.ranges.length>1){const remove=node("button","Видалити кліп");remove.type="button";remove.onclick=()=>{p.ranges.splice(j,1);redrawList();};controls.append(remove);}
               row.append(controls);
             }
             list.append(row);
           });
         }
         redrawList();
         const progress=node("p","");
         const cutButton=btn("Створити змонтоване відео",async()=>{
           if(!studio.isConnected||!videoBackgroundOptions.some(a=>a.asset_id===plan.asset_id))throw Error("Оригінал відсутній у медіатеці.");
           const ranges=plan.passages.filter(p=>p.keep).flatMap(p=>p.ranges);
           if(!ranges.length||total()<3||total()>180)throw Error("Залиште від 3 до 180 секунд");
           progress.textContent="Нарізка відео та звуку, потім повторне розпізнавання мовлення…";
           try{
             const saved=await saveSemanticPlan();
             const result=await trackedDirectorRequest("/ai-director/semantic-cut",{revision:t.revision,asset_id:plan.asset_id,ranges,plan_version:saved.version,asr_mode:plan.asr_mode||"legacy"});
             if(!studio.isConnected||result.source_asset_id!==plan.asset_id||result.revision!==t.revision||!validSourceCues(result.captions,result.duration))throw Error("Некоректний результат монтажу");
             semanticResult=result;
             directorCuts.set(result.asset_id,{asset_id:result.asset_id,source_asset_id:result.source_asset_id,plan_version:result.plan_version,duration:result.duration,time_map:result.time_map,scene_presets:result.scene_presets,source_duration:result.source_duration,audio_ranges:result.audio_ranges,asr_mode:result.asr_mode});
             progress.textContent="Змонтовано "+result.duration.toFixed(2)+" с. Оригінал не змінено. "+correctionSummary(result);
             const video=node("video","");video.controls=true;video.playsInline=true;video.src=result.preview_url;video.style.cssText="display:block;width:100%;max-width:380px;margin:10px 0";
             const download=node("a","Відкрити змонтований MP4");download.href=result.preview_url;download.target="_blank";download.rel="noopener";
             const apply=btn("Використати нарізку у редакторі",async()=>{
               const r=semanticResult;
               const activeId=videoBackgroundAsset?.asset_id;
               if(!r||r.asset_id!==result.asset_id||!(activeId===r.source_asset_id||directorCuts.get(activeId)?.source_asset_id===r.source_asset_id))throw Error("Вихідне відео змінилося.");
               await ensureVideoReady();
               const c=audioControls[0],old=c?.file.files[0],p=c?trackParams(c):null;
               if(!old||!voiceManual||old.name!=="source-"+activeId+".wav"||Math.abs(p.start)>.005||Math.abs(p.offset)>.005||Math.abs(p.rate-1)>.0001||Math.abs(p.length-Number(duration.value))>.03)throw Error("Ручний монтаж голосу не буде перезаписано. Нарізку можна переглянути окремо.");
               // Byte-check the current source audio, not just its name, before replacing.
               const active=await api(endpoint+"/ai-director/extract-source-audio","POST",{revision:t.revision,asset_id:activeId});
               const expected=sourceFileFrom(active);
               const a=new Uint8Array(await old.arrayBuffer()),b=new Uint8Array(await expected.arrayBuffer());
               if(a.length!==b.length||!a.every((v,i)=>v===b[i]))throw Error("Голос змінено вручну; нарізку не застосовано.");
               await musicStorage(manualVoiceScope+":director-backup:"+activeId,"full",old,{duration:Number(duration.value),voice:savedVoiceTrack,captions:sourceCaption});
               await loadMediaAssets(null,r.asset_id);
               await installSourceAudio(r,old);
               sourceCaption={asset_id:r.asset_id,duration:r.duration,audioName:"source-"+r.asset_id+".wav",audioBytes:r.audio_bytes,captions:r.captions};
               saveSourceCaptions();showCaptions();setPreviewMode("video",true);redraw();paintDirectorClips();
               progress.textContent="Нарізка, оригінальний звук і нові титри відкрито у редакторі. "+correctionSummary(r)+" Інші шари перевірте перед експортом.";
             });
             const cues=btn("Зберегти cues.json",async()=>{
               const data=await api(endpoint+"/ai-director/cues/"+result.asset_id+"?revision="+t.revision+"&style="+directorStyle);
               const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
               const a=node("a","");a.href=url;a.download="cues.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
             });
             progress.after(video,download,apply,cues);
           }catch(e){progress.textContent="Помилка монтажу: "+e.message;throw e;}
         });
         semanticPanel.append(cutButton,progress);
       }
       async function buildSemanticPlan(sourcePlan,mode){
         if(!goal.value.trim())return false;
         if(goal.value.trim().length<3||!target.checkValidity()||!target.value)throw Error("Введіть завдання і тривалість 5–180 секунд");
         semanticPanel.textContent="Локальний аналіз кадрів кожні 2 секунди, потім оцінка всіх розпізнаних реплік обраною моделлю…";
         const result=await trackedDirectorRequest("/ai-director/semantic-plan",{revision:t.revision,asset_id:sourcePlan.asset_id,mode,goal:goal.value.trim(),target_seconds:Number(target.value),words:sourcePlan.words,tighten:tighten.checked,strongest_first:strongest.checked});
         if(!studio.isConnected||videoBackgroundAsset?.asset_id!==sourcePlan.asset_id||result.asset_id!==sourcePlan.asset_id||result.revision!==t.revision||!Array.isArray(result.passages)||!result.passages.length)throw Error("Некоректний монтажний план");
         semanticPlan={...result,asr_mode:sourcePlan.asr_mode||"legacy",goal:goal.value.trim(),source_duration:sourcePlan.duration,passages:result.passages.map(p=>({...p,keep:true}))};semanticResult=null;
         await saveSemanticPlan();
         await restoreDirectorProject();return true;
       }
       // Main director action: select an explicit input, analyze, and populate
       // the existing editable timeline, rather than merely changing tabs.
       runDirector=async()=>{
         const chosenMode=directorMode.value;
         await backupSemanticDraft();
         try{
           if(!videoBackgroundCatalogReady)throw Error("Медіатека ще завантажується. Повторіть після завантаження.");
           const shownSource=previewMode==="file"&&shownAsset?.kind==="video"&&shownAsset.palette==="uploaded"&&shownAsset.revision===t.revision?shownAsset:null;
           const selectedSource=shownSource||(videoBackgroundAsset?.kind==="video"?videoBackgroundAsset:null);
           if(!selectedSource){
             sourceReport.textContent="Виберіть вихідне відео або завантажте MP4 зі звуком. Готовий рендер не є вихідним файлом.";
             directorPanel.scrollIntoView({block:"start"});
             throw Error("Немає вихідного MP4");
           }
           if(outputMode!=="video")setPreviewMode("video",true);
           await ensureVideoReady();
           const c=audioControls[0],existing=c?.file.files[0];
           if(existing&&(!voiceManual||existing.name!=="source-"+selectedSource.asset_id+".wav")){
             throw Error("У проєкті вже є інша голосова доріжка. AI Director не перезаписує її.");
           }
           if(!existing)requireEmptyVoice();
           if(videoBackgroundAsset?.asset_id!==selectedSource.asset_id)chooseVideoBackground(selectedSource.asset_id,true);
           sourceReport.textContent="AI Director: локальний аналіз вихідного MP4…";
           const sourcePlan=await analyzeSourceVideo();
           // Caption application verifies the unchanged original WAV, project
           // duration and track geometry before changing any existing captions.
           const applied=await applyAnalyzedCaptions(false);
           if(applied){
             setPreviewMode("video",true);
             sourceReport.append(node("p","Whisper: оригінальний голос і субтитри додано до монтажу. Паузи — пропозиції; вихідний MP4 не обрізано."));
             if(goal.value.trim()){
               await buildSemanticPlan(sourcePlan,chosenMode);
               status("Монтажний план готовий. Перевірте репліки і натисніть «Створити змонтоване відео».");return;
             }
             const fragments=directorSpeechSample(sourcePlan.captions);
             const speechContext=fragments.map(c=>c.text).join(" … ").slice(0,900);
             const existingLayers=directorTextLayers();
             const targets=existingLayers.length?existingLayers:fragments.map((c,id)=>({id,text:c.text.slice(0,500),animation:"none"}));
             if(!targets.length){sourceReport.append(node("p","Немає тексту для плану ефектів."));return;}
             sourceReport.append(node("p","Підбір ефектів: "+directorModels[chosenMode]+"…"));
             status("AI Director: "+directorModels[chosenMode]+" підбирає ефекти.");
             try{
               const result=await planDirectorEffects(chosenMode,targets,speechContext,existingLayers.length>0,false);
               if(!result)return;
               sourceReport.append(node("p","Фактично використана модель: "+result.provider+(result.fallback?" (резервний перехід)":"")));
               const effects=node("pre",result.summary);effects.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere";
               sourceReport.append(node("strong",result.applied?"Ефекти застосовано до текстових шарів":"Рекомендації для реплік (без створення нових шарів)"),effects);
               status("AI Director: аналіз і план ефектів готові. Live Preview для перевірки.");
             }catch(e){
               sourceReport.append(node("p","Голос і субтитри збережено. Обрана модель не завершила підбір ефектів: "+e.message));
               status("Whisper завершено; помилка AI-плану: "+e.message);
             }
           }
         }catch(e){
           sourceReport.append(node("p","AI Director: "+e.message));
           throw e;
         }
       };
       const directorStart=node("button","✨ AI Director · запустити аналіз");directorStart.type="button";directorStart.className="btn mp-edit-main";
       directorStart.onclick=()=>{if(!busy)void action(runDirector,directorStart);};
       directorPanel.append(directorStart,liveProgress,sourcePanel);

     }
   }else{
     montageSection.body.append(node("p",supported?access.reason:"Формат локального рендерингу не підтримується."));
     if(supportsVideo){
       directorPanel=node("div","");directorPanel.className="mp-ai-director-panel";
       directorPanel.style.cssText="padding:12px;margin:10px 0;border:1px solid #d6bd83;border-radius:8px;background:#fff7e6";
       directorPanel.append(node("h4","AI Director · недоступний для редагування"),node("p",access.reason));
       const blocked=node("button","AI Director · заблоковано");blocked.type="button";blocked.disabled=true;blocked.dataset.mpWordTake="pending";directorPanel.append(blocked);
     }
   }
   const mediaList=node("div","");const mediaStatus=node("p","Завантаження медіаматеріалів…");mediaList.append(mediaStatus);exportSection.body.append(mediaList);box.append(studio);
   let mediaImportMode=null;
   const videoBackgroundSelect=node("select",""),videoBackgroundStatus=node("small","");
   videoBackgroundSelect.setAttribute("aria-label","Фон відео");videoBackgroundStatus.style.cssText="display:block;margin:6px 0";
   const videoBackgroundPanel=node("div","");
   videoBackgroundPanel.style.cssText="padding:10px;margin:10px 0;border:1px solid #aab4c3;border-radius:8px";
   videoBackgroundPanel.append(node("strong","Вибраний файл відеоряду / фону"),node("p","Відеоряд зі звуком відтворюється разом з окремою доріжкою «Голос». Фон без звуку — лише зображення або відеоряд."),videoBackgroundSelect,videoBackgroundStatus);
   let videoBackgroundOptions=[];
   function setVideoBackground(asset){
     if((asset?.asset_id||null)===(videoBackgroundAsset?.asset_id||null)&&(!asset||videoBackgroundSource&&!videoBackgroundError))return;
     const epoch=++videoBackgroundEpoch;
     pauseVideoBackground();
     if(videoBackgroundSource?.tagName==="VIDEO"){videoBackgroundSource.removeAttribute("src");videoBackgroundSource.load();}
     videoBackgroundAsset=asset||null;videoBackgroundSource=null;videoBackgroundReady=!asset;videoBackgroundError="";
     if(!asset){videoBackgroundStatus.textContent="Фірмовий градієнт";repaintVideoBackground();return;}
     videoBackgroundStatus.textContent="Завантаження фону…";
     const media=asset.kind==="video"?node("video",""):new Image();
     videoBackgroundSource=media;
     const ready=()=>{if(epoch!==videoBackgroundEpoch)return;videoBackgroundReady=true;videoBackgroundStatus.textContent=asset.kind==="video"?"MP4 · фон без звуку · повтор до кінця ролика":"Зображення · фон на всю тривалість";repaintVideoBackground();};
     media.onerror=()=>{if(epoch!==videoBackgroundEpoch)return;videoBackgroundReady=false;videoBackgroundError="Не вдалося завантажити фон відео.";videoBackgroundStatus.textContent=videoBackgroundError;};
     if(asset.kind==="video"){media.muted=true;media.defaultMuted=true;media.loop=true;media.playsInline=true;media.preload="auto";media.onloadeddata=ready;media.onseeked=()=>{if(epoch===videoBackgroundEpoch)repaintVideoBackground();};}
     else media.onload=ready;
     media.src=asset.preview_url;
   }
   function chooseVideoBackground(id,remember=true){
     const asset=videoBackgroundOptions.find(a=>a.asset_id===id)||null;
     if(remember){videoBackgroundChoice=asset?.asset_id||"none";try{localStorage.setItem(videoBackgroundKey,videoBackgroundChoice);}catch{}}
     videoBackgroundSelect.value=asset?.asset_id||"none";
     stopTimelinePreview();setVideoBackground(asset);repaintVideoBackground();paintDirectorClips();
   }
   videoBackgroundSelect.onchange=()=>{
     chooseVideoBackground(videoBackgroundSelect.value);
     if(!reconnectSourceAudio||mediaImportMode?.value!=="auto"||videoBackgroundAsset?.kind!=="video"||busy)return;
     void action(async()=>{
       try{
         setPreviewMode("video",true);await ensureVideoReady();
         if(audioControls[0]?.file.files[0]||currentVoiceTracks().length||savedVoiceTrack.source==="manual"){
           mediaImportReport.textContent="Відеоряд вибрано. Наявний голос збережено без перезапису.";return;
         }
         mediaImportReport.textContent="Відновлення оригінального звуку з медіатеки…";
         await reconnectSourceAudio();
         mediaImportReport.textContent="Відео та оригінальний звук відновлено.";montageSection.details.open=true;
       }catch(e){mediaImportReport.textContent="Помилка імпорту: "+e.message;throw e;}
     });
   };
   function updateVideoBackgroundOptions(assets,requested){
     videoBackgroundOptions=assets.filter(a=>a.revision===t.revision&&["background","uploaded"].includes(a.palette)&&["image","video"].includes(a.kind));
     videoBackgroundSelect.replaceChildren();
     const none=node("option","Фірмовий градієнт · без файлу");none.value="none";videoBackgroundSelect.append(none);
     for(const a of videoBackgroundOptions){const opt=node("option",(a.kind==="video"?"MP4":"Зображення")+" · "+a.asset_id.slice(0,8));opt.value=a.asset_id;videoBackgroundSelect.append(opt);}
     const choice=requested||videoBackgroundChoice||(videoBackgroundOptions.find(a=>a.palette==="uploaded"&&a.kind==="image")?.asset_id)||"none";
     if(requested)chooseVideoBackground(choice,true);
     else{const asset=videoBackgroundOptions.find(a=>a.asset_id===choice)||null;videoBackgroundSelect.value=asset?.asset_id||"none";setVideoBackground(asset);}
     videoBackgroundCatalogReady=true;
     if(!videoBackgroundAsset)videoBackgroundStatus.textContent="Фірмовий градієнт";
     paintDirectorClips();
   }
   if(supportsVideo){
     if(!mediaEditable)videoBackgroundSelect.disabled=true;
     if(reconnectSourceAudio){
       const recover=btn("Підключити звук вибраного MP4",async()=>{try{await reconnectSourceAudio();mediaImportReport.textContent="Оригінальний звук підключено.";}catch(e){mediaImportReport.textContent="Помилка: "+e.message;throw e;}});
       const recoveryState=()=>{recover.hidden=videoBackgroundAsset?.kind!=="video"||!!audioControls[0]?.file.files[0];};
       videoBackgroundSelect.addEventListener("change",recoveryState);
       videoBackgroundPanel.append(recover);
       const oldRepaint=repaintVideoBackground;repaintVideoBackground=()=>{oldRepaint();recoveryState();};
       recoveryState();
     }
     mediaSection.body.append(videoBackgroundPanel);
   }
   const mediaImportReport=node("p","");
   mediaImportReport.setAttribute("role","status");mediaImportReport.setAttribute("aria-live","polite");mediaImportReport.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere";
   // STUDIO_MEDIA_IMPORT_BEGIN
   function mediaImportRoute(mime,intent,videoAllowed,imageAllowed,editMode){
     const isVideo=mime==="video/mp4",isImage=["image/jpeg","image/png","image/webp"].includes(mime);
     if(!isVideo&&!isImage)throw Error("Підтримуються MP4, JPEG, PNG та WebP.");
     if(isVideo&&!videoAllowed)throw Error("Цей матеріал призначений для зображення, а не MP4.");
     if(intent==="finished"){
       if(isImage&&!imageAllowed)throw Error("Для Reels готовим файлом може бути лише MP4.");
       return {purpose:"publication",mode:isVideo?"video":"image",source:false};
     }
     if(isVideo)return {purpose:"background",mode:"video",source:intent!=="silent"};
     if(videoAllowed&&(!imageAllowed||editMode==="video"||intent==="silent"))return {purpose:"background",mode:"video",source:false};
     return {purpose:"publication",mode:"image",source:false};
   }
   // STUDIO_MEDIA_IMPORT_END
   if(mediaEditable&&supported){
     const file=node("input",""),upload=node("button","📎 Завантажити файл"),intent=node("select","");
     mediaImportMode=intent;intent.setAttribute("aria-label","Призначення медіафайлу");
     for(const [value,label] of [["auto","Автоматично: відео зі звуком / фото"],...(supportsVideo?[["silent","Лише фон, без імпорту звуку"]]:[]),["finished","Готовий файл для експорту / публікації"]]){
       const opt=node("option",label);opt.value=value;intent.append(opt);
     }
     file.type="file";file.accept=supportsVideo?".mp4,video/mp4,image/jpeg,image/png,image/webp":"image/jpeg,image/png,image/webp";file.hidden=true;file.style.display="none";
     upload.type="button";upload.className="btn mp-edit-main";upload.onclick=()=>file.click();
     const report=message=>{mediaImportReport.textContent=message;};
     async function uploadMedia(selected,mime,purpose){
       const url=base+endpoint+"/studio-assets/upload?revision="+encodeURIComponent(t.revision)+"&purpose="+encodeURIComponent(purpose);
       const opts={method:"POST",credentials:"same-origin",headers:{"Content-Type":mime,"X-CRM-Local-Session":"1"},body:selected};
       let response=await fetch(url,opts);
       if(response.status===401){const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});if(session.ok)response=await fetch(url,opts);}
       const data=await response.json();
       if(!response.ok)throw Error("HTTP "+response.status+" · "+(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data)));
       return data;
     }
     file.onchange=()=>{const selected=file.files[0],requested=intent.value;file.value="";if(!selected)return;void action(async()=>{
       try{
         const mime=({jpg:"image/jpeg",jpeg:"image/jpeg",png:"image/png",webp:"image/webp",mp4:"video/mp4"}[selected.name.split(".").pop().toLowerCase()])||selected.type;
         if(!selected.size||selected.size>(mime==="video/mp4"?100000000:8000000))throw Error("Файл порожній або перевищує ліміт: MP4 100 МБ, фото 8 МБ.");
         const route=mediaImportRoute(mime,requested,supportsVideo,supportsImage,outputMode);
         if(route.source){
           if(!importSourceUpload)throw Error("Імпорт вихідного відео недоступний.");
           await importSourceUpload(selected,uploadMedia,report);
         }else{
           setPreviewMode(route.mode,true);
           report("Завантаження "+selected.name+"…");
           const result=await uploadMedia(selected,mime,route.purpose);
           if(route.purpose==="background"){
             await loadMediaAssets(null,result.asset_id);setPreviewMode(route.mode,true);
             report("Фон додано. Існуючий голос не змінено.");
           }else{
             await loadMediaAssets(result.asset_id);
             if(requested!=="finished"){setPreviewMode(route.mode,true);report("Зображення завантажено в редактор.");}
             else{exportSection.details.open=true;report("Готовий файл збережено. Публікацію не запущено.");}
           }
         }
       }catch(e){
         const explanations={source_video_duration_out_of_range:"Вихідний проєкт підтримує від 0,1 секунди до 10 хвилин.",source_video_has_no_audio:"У MP4 немає аудіодоріжки. Для німого відео виберіть «Лише фон».",invalid_media_or_ffprobe_unavailable:"Файл не вдалося перевірити; потрібен MP4 H.264 або підтримуване фото.",unsupported_mp4_video_codec:"Відеокодек не підтримується. Потрібен MP4 H.264 (не HEVC/H.265).",invalid_mp4_container:"Файл не є коректним MP4.",media_probe_failed:"FFprobe не зміг прочитати файл."};
         const detail=Object.entries(explanations).find(([key])=>e.message.includes(key))?.[1];
         report("Помилка імпорту: "+e.message+(detail?"\n"+detail:""));throw e;
       }
     },upload);};
     const importer=node("div","");importer.style.cssText="padding:12px;margin:8px 0;border:1px solid #cbd5e1;border-radius:8px";
     importer.append(node("strong","Імпорт медіа"),intent,upload,file,mediaImportReport);
     mediaSection.body.prepend(importer);
   }
   const previewStage=node("div",""),activePreview=renderedFilePanel;
   previewStage.style.cssText="margin:12px 0";
   activePreview.style.cssText="text-align:center;margin:auto";
   if(directorPanel)montageSection.body.append(directorPanel);
   montageSection.body.append(previewStage);
   previewStage.append(imageEditorPanel,videoEditorPanel,renderedFilePanel);
   const previewButtons=new Map();
   let previewMode=outputMode,preferredEditMode=outputMode,shownAsset=null,previewInteracted=false;
   const modeStatus=node("small","");
   modeBar.append(node("strong","Формат / перегляд:"));
   for(const [mode,label,allowed] of [["image","Картинка · JPEG",supportsImage],["video","Відео · MP4",supportsVideo],["file","Готовий файл",supported]]){
     if(!allowed||editorOnly&&mode==="image")continue;
     const button=node("button",label);button.type="button";button.className="btn";button.onclick=()=>setPreviewMode(mode,true);
     modeBar.append(button);previewButtons.set(mode,button);
   }
   modeBar.append(modeStatus);
   function setPreviewMode(mode,user=false){
     if(mode==="file"&&!shownAsset)mode=outputMode;
     if(!previewButtons.has(mode))mode=outputMode;
     if(user)previewInteracted=true;
     const oldMode=outputMode;
     if(mode!=="file"){
       outputMode=mode;preferredEditMode=mode;
       if(oldMode!==mode){try{localStorage.setItem(outputModeKey,mode);}catch{}}
     }
     if(previewMode!==mode){
       activePreview.querySelector("video")?.pause();
       if(previewMode==="video"&&mode!=="video"){stopTimelinePreview();stopStandalonePhrase();}
     }
     previewMode=mode;
     for(const [key,element] of [["image",imageEditorPanel],["video",videoEditorPanel],["file",renderedFilePanel]]){
       element.hidden=!supported||key!==mode;element.style.display=supported&&key===mode?"block":"none";
     }
     if(mode!=="file"&&supported){
       if(oldMode!==mode){editLayer();redraw();}
     }

     if(renderImageButton)renderImageButton.hidden=outputMode!=="image";
     if(renderVideoButton)renderVideoButton.hidden=outputMode!=="video";
     textAnimationPanel.hidden=outputMode!=="video";if(textEffectsPanel)textEffectsPanel.hidden=outputMode!=="video";
     if(directorPanel)directorPanel.hidden=outputMode!=="video";
     voiceSection.details.hidden=outputMode!=="video";if(voiceJump)voiceJump.hidden=outputMode!=="video";
     if(mode==="file")montageSection.details.open=true;
     for(const [key,button] of previewButtons){
       button.setAttribute("aria-pressed",String(key===mode));
       button.dataset.mpWordTake=key==="file"&&!shownAsset?"pending":"ready";
       button.disabled=busy||key==="file"&&!shownAsset;
       button.style.fontWeight=key===mode?"700":"400";
       button.style.outline=key===mode?"2px solid currentColor":"";
     }
     modeStatus.textContent=outputMode==="image"?"Статичне зображення · без аудіо":"Відео · анімація, голос і музика";
     if(mode==="video"&&oldMode!==mode&&studio.isConnected)void ensureVideoReady().catch(e=>status("Підготовка відео: "+e.message));
   }
   showEditablePreview=(kind=outputMode)=>{if(kind===outputMode||previewMode==="file")setPreviewMode(kind,true);};
   setPreviewMode(outputMode);
   studio.addEventListener("input",e=>{
     const target=e.target;
     if([headline,subtitle,palette,...gradientInputs].includes(target)||editor.contains(target)){
       sharedLayoutEdited=true;
       if(previewMode==="file")showEditablePreview();
     }
   },true);
   for(const canvas of [jpegCanvas,videoCanvas])if(canvas)canvas.addEventListener("pointermove",e=>{if(e.buttons)sharedLayoutEdited=true;});
   for(const control of [addLayer,removeLayer])control.addEventListener("click",()=>{sharedLayoutEdited=true;},true);
   const assetPreviewKey="mp-active-media-preview:"+endpoint+":"+t.revision;
   let previewAssetId=null,mediaLoadEpoch=0;
   try{previewAssetId=localStorage.getItem(assetPreviewKey);}catch{}
   function choosePreviewAsset(eligible,requested,saved){
     return eligible.find(a=>a.asset_id===requested)||eligible.find(a=>a.asset_id===saved)||eligible[0]||null;
   }
   function showRenderedAsset(asset,reveal=true){
     activePreview.querySelector("video")?.pause();activePreview.replaceChildren();shownAsset=asset||null;
     previewAssetId=asset?.asset_id||null;
     try{if(previewAssetId)localStorage.setItem(assetPreviewKey,previewAssetId);else localStorage.removeItem(assetPreviewKey);}catch{}
     activePreview.append(node("strong","Готовий файл · фактичне прев’ю"));
     if(!asset){setPreviewMode(preferredEditMode);return;}
     const video=asset.kind==="video",media=node(video?"video":"img","");
     media.style.cssText="display:block;width:100%;max-width:400px;max-height:700px;object-fit:contain;margin:8px auto;border-radius:6px";
     if(video){media.controls=true;media.preload="metadata";media.playsInline=true;}else media.alt="Готовий JPEG";
     const info=node("p",(video?"MP4":"JPEG")+" · "+asset.asset_id.slice(0,8)+" · "+(asset.selected?"обрано для публікації":"лише перегляд; не обрано для публікації"));
     media.onerror=()=>{info.textContent="Не вдалося завантажити готовий файл "+asset.asset_id.slice(0,8);};
     media.src=asset.preview_url;activePreview.append(media,info);if(reveal)setPreviewMode("file");else setPreviewMode(previewMode);
   }
   async function loadMediaAssets(requested=null,requestedBackground=null){const epoch=++mediaLoadEpoch;try{
   let assets=await api(endpoint+"/studio-assets");
   if(epoch!==mediaLoadEpoch||!studio.isConnected)return;
   let eligible=assets.filter(a=>a.palette!=="background"&&a.revision===t.revision&&supported&&(editorOnly?a.kind==="video":story||(reel?a.kind==="video":a.kind==="image")));
   let active=eligible.find(a=>a.selected)||eligible[0];
   if(!editorOnly&&active&&!active.selected&&active.status==="VERIFIED_PUBLIC"&&mediaEditable){
     await api(endpoint+"/studio-assets/"+active.asset_id+"/select","POST");
     assets=await api(endpoint+"/studio-assets");
     if(epoch!==mediaLoadEpoch||!studio.isConnected)return;
     eligible=assets.filter(a=>a.palette!=="background"&&a.revision===t.revision&&supported&&(story||(reel?a.kind==="video":a.kind==="image")));
   }
   const displayed=choosePreviewAsset(eligible,requested,previewAssetId);
   showRenderedAsset(displayed,!!requested||previewMode==="file");
   if(supportsVideo)updateVideoBackgroundOptions(assets,requestedBackground);
   const source=eligible.find(a=>a.palette==="uploaded"&&a.kind==="image");
   backgroundAsset=source||null; backgroundImage=null;
   if(source){
     const picture=new Image();
     picture.onload=()=>{if(backgroundAsset?.asset_id===source.asset_id){backgroundImage=picture;redraw();}};
     picture.onerror=()=>{if(backgroundAsset?.asset_id===source.asset_id)status("Не вдалося завантажити фон редактора.");};
     picture.src=source.preview_url;
   }
   redraw();
   mediaList.replaceChildren(mediaStatus);
   const publicationAssets=assets.filter(a=>a.palette!=="background"&&(!editorOnly||a.kind==="video"));
   mediaStatus.textContent=publicationAssets.length?"":"Медіаматеріалів ще немає.";
   if(publicationAssets.length)mediaList.append(node("h4","Варіанти для перегляду"));
   for(const asset of publicationAssets){
     const holder=node("div","");holder.style.cssText="display:inline-flex;flex-direction:column;gap:6px;padding:8px;margin:6px;border:1px solid #ddd;border-radius:8px;vertical-align:top;max-width:240px";
     const video=asset.kind==="video";
     const media=node(video?"video":"img","");
     media.style.cssText="width:100%;max-width:210px;object-fit:contain;border-radius:6px";
     if(video){media.controls=true;media.preload="metadata";media.playsInline=true;}
     else{media.alt="Візуальна картка "+asset.palette;media.loading="lazy";}
     const error=node("p","");
     media.addEventListener("error",()=>{error.textContent="Не вдалося завантажити медіа.";});
     media.src=asset.preview_url;
     holder.append(media,error,node("p",(video?"MP4":"JPEG")+" · "+asset.status+(asset.selected?" · обрано для публікації":"")+(asset.revision!==t.revision?" · попередня версія":"")));
     const compatible=supported&&(story||(reel?video:!video));
     if(compatible&&asset.revision===t.revision){
       const inspect=node("button",asset.asset_id===previewAssetId?"Показано у прев’ю":"Переглянути цей файл");inspect.type="button";inspect.dataset.previewAsset=asset.asset_id;inspect.disabled=asset.asset_id===previewAssetId&&previewMode==="file";
       inspect.onclick=()=>{previewInteracted=true;showRenderedAsset(asset);for(const b of mediaList.querySelectorAll("button[data-preview-asset]")){b.disabled=b.dataset.previewAsset===asset.asset_id;b.textContent=b.disabled?"Показано у прев’ю":"Переглянути цей файл";}previewStage.scrollIntoView({block:"nearest"});};
       holder.append(inspect);
     }
     if(editorOnly&&video){const download=node("a","Завантажити MP4");download.href=asset.preview_url;download.download="video-"+asset.asset_id.slice(0,8)+".mp4";download.className="btn";holder.append(download);}
     if(!editorOnly&&asset.status==="VERIFIED_PUBLIC"&&!asset.selected&&asset.revision===t.revision&&mediaEditable&&compatible)
       holder.append(btn("Обрати для публікації",async()=>{
         await api(endpoint+"/studio-assets/"+asset.asset_id+"/select","POST");
         await loadMediaAssets(asset.asset_id);status("Верифікований медіафайл обрано. Постинг не запускався.");
       }));
     const remove=btn("🗑 Видалити",async()=>{
       if(!window.confirm("Видалити цей медіафайл? Текст публікації залишиться."))return;
       await api(endpoint+"/studio-assets/"+asset.asset_id,"DELETE");
       await loadMediaAssets();status("Медіафайл видалено. Активне прев’ю оновлено.");
     });
     if(asset.selected||asset.status==="VERIFIED_PUBLIC"){remove.disabled=true;remove.title="Захищений медіафайл";}
     holder.append(remove);
     mediaList.append(holder);
   }
   }catch(e){if(epoch===mediaLoadEpoch){mediaStatus.textContent="Не вдалося завантажити медіа: "+e.message;if(requested||requestedBackground)throw e;}}}
   void loadMediaAssets().then(()=>restoreDirectorProject()).catch(e=>status("Відновлення монтажного плану: "+e.message));
   let videoInit=null,videoInitialized=false;
   ensureVideoReady=async()=>{
     if(!supportsVideo||outputMode!=="video")return;
     if(!videoInitialized){
       if(!videoInit){
         videoEditorPanel.inert=true;modeStatus.textContent="Відновлення відеомонтажу…";
         videoInit=(async()=>{
           try{
             if(t.revision>=0){
               const records=await api(endpoint+"/voice?revision="+t.revision);
               if(!studio.isConnected)return;
               let layoutRecovered=false;
               for(const m of records){
                 if(deletedLayerKeys.has(m.layer_key))continue;
                 voiceRecords.set(m.layer_key,m);
                 if(!m.layer)continue;
                 let l=layers.find(l=>voiceKey(l)===m.layer_key);
                 if(l&&!hasSavedLayout&&!sharedLayoutEdited)Object.assign(l,m.layer,{text:m.text});
                 else if(!l&&layers.length<12){l={...m.layer,text:m.text};voiceKeys.set(l,m.layer_key);layers.push(l);layoutRecovered=true;}
                 if(l&&!voiceSettingsTouched.has(l))voiceSettings.set(l,{...voiceDefaults,...m.settings,...savedVoiceConfigs[m.layer_key]});
               }
               restoreTextDrafts();restoreEffects();reflectAnimationSelectors();
               if(layoutRecovered)saveLayout();
             }
             for(const track of audioControls)if(track.restoreAudio)await track.restoreAudio();
             if(outputMode==="video"&&!voiceManual)await refreshVoiceMix();
             videoInitialized=true;
             if(!hasSavedLayout&&!sharedLayoutEdited)saveLayout();
             if(outputMode==="video"&&studio.isConnected){editLayer();redraw();}
           }finally{videoEditorPanel.inert=false;videoInit=null;if(outputMode==="video")modeStatus.textContent="Відео · анімація, голос і музика";}
         })();
       }
       await videoInit;
     }
     if(outputMode==="video"&&studio.isConnected){
       if(!voiceManual)await refreshVoiceMix();
       renderSyncProgress();
     }
   };
   if(outputMode==="video")queueMicrotask(()=>{if(studio.isConnected&&outputMode==="video")void ensureVideoReady().catch(e=>{voiceInfo.textContent="Озвучення: "+e.message;status("Підготовка відео: "+e.message);});});
 }
 cards.append(box);
 }

 }else if(tab===5){
 const data=await api(p+"/schedule");
 showRecords(data,["scheduled_utc","platform","status","content_id"]);
 const check=await api(p+"/preflight");
 panel.append(node("h4","Перевірка перед запуском"));
 panel.append(node("p",check.content_ready?"Матеріали та формати перевірено.":"Перед публікацією потрібно усунути блокування або заповнити розклад."));
 if(check.blockers.length)showRecords(check.blockers,["content_id","code"]);
 if(!check.publishing_enabled)panel.append(node("p","Зовнішній постинг вимкнений у конфігурації. Активний статус кампанії сам по собі не публікує матеріали."));
 panel.append(node("p","Часовий пояс: "+current.draft.timezone+"; збережений розклад відображається в UTC."));
 const lecture=current.draft.sales_algorithm===STORIES_METHOD;
 if(current.status==="READY"||(lecture&&["REVIEW_REQUIRED","SCHEDULED","ACTIVE","PAUSED"].includes(current.status))){
 const slots=[];const pending=(await api(p+"/content")).filter(t=>!t.existing_story&&!t.publication_locked);
 const readyDays=new Set(pending.filter(t=>pending.filter(x=>x.brief.date===t.brief.date).every(x=>x.status==="APPROVED")).map(t=>t.brief.date));
 const dayPicker=node("select","");if(lecture){const empty=node("option","Оберіть готовий день");empty.value="";dayPicker.append(empty);for(const day of readyDays){const o=node("option",day);o.value=day;dayPicker.append(o);}panel.append(dayPicker);}
 for(const t of pending.filter(t=>!lecture||readyDays.has(t.brief.date))){
 const line=node("div","");line.style.cssText="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0";
 const time=node("input","");time.type="time";time.required=true;
 const fold=node("select","");for(const [v,l] of [["","Автоматично"],["0","Перша година"],["1","Друга година"]]){const o=node("option",l);o.value=v;fold.append(o)}
 line.append(node("span",t.brief.date+" · "+t.brief.platform+" · "+t.brief.topic),time,fold);panel.append(line);slots.push({t,time,fold,line});
 }
 if(lecture){const filter=()=>slots.forEach(x=>x.line.style.display=x.t.brief.date===dayPicker.value?"flex":"none");dayPicker.onchange=filter;filter();}
 panel.append(btn("Зберегти розклад",async()=>{
 const selected=lecture?slots.filter(x=>x.t.brief.date===dayPicker.value):slots;
 if(!selected.length||selected.some(x=>!x.time.value))throw Error("Оберіть день та вкажіть час для кожного матеріалу");
 const result=await api(p+"/schedule","POST",{revision:current.revision,slots:selected.map(({t,time,fold})=>({content_id:t.id,content_revision:t.revision,local_time:t.brief.date+"T"+time.value+":00",fold:fold.value===""?null:Number(fold.value)}))});
 current=result.campaign;await refreshCurrent();await renderTab();
 }));
 }
 const commands={SCHEDULED:[["activate","Запустити кампанію"],["cancel","Скасувати"]],ACTIVE:[["pause","Пауза"],["cancel","Скасувати"]],PAUSED:[["resume","Відновити"],["cancel","Скасувати"]]};
 for(const [cmd,label] of commands[current.status]||[])panel.append(btn(label,async()=>{
 if(!window.confirm(label+"? За ввімкнених інтеграцій запуск або відновлення може дозволити зовнішні публікації."))return;
 current=await api(p+"/lifecycle/"+cmd,"POST",{revision:current.revision,confirm:true});await refreshCurrent();await renderTab();
 }));
 }
 else if(tab===6){
 const data=await api(p+"/events");showRecords(data,current.draft.sales_algorithm?["campaign_day","event_type","reaction_role","status","product_id"]:["platform","event_type","status","product_id"]);
 const config=await api(p+"/funnel-mapping");
 const funnelName=id=>{const t=config.targets.find(x=>x.id===id);return t?.title?.trim()?t.title+" · "+t.channel:"Воронка "+String(id).slice(0,8)+(t?" · "+t.channel:"");};
 panel.append(node("h4","Тригери Instagram · коментарі"));
 const product=node("select",""), target=node("select",""), auto=node("input",""), keyword=node("input","");
 keyword.type="text";keyword.maxLength=100;keyword.placeholder="Напр. ХОРАР, ЦІНА (через кому; порожньо = будь-який коментар)";
 auto.type="checkbox";
 const ids=[...new Set(config.targets.map(t=>t.product_id))];
 for(const id of ids){const o=node("option",products.find(x=>x.id===id)?.name||id);o.value=id;product.append(o)}
 function sync(){
 target.replaceChildren();
 const saved=config.mappings.find(m=>m.product_id===product.value);
 for(const t of config.targets.filter(t=>t.product_id===product.value)){const o=node("option",funnelName(t.id));o.value=t.id;target.append(o)}
 if(saved)target.value=saved.crm_campaign_id;
 auto.checked=!!saved?.auto_prepare;
 keyword.value=saved?.keyword||"";
 }
 product.onchange=sync;sync();
 const label=node("label"," Автоматично готувати кандидатів");label.prepend(auto);
 panel.append(node("p","Продукт"),product,node("p","CRM-воронка"),target,node("p","Ключові слова або фрази (через кому, без регістру)"),keyword,label,
 node("p","Тригер: коментар під публікацією цього продукту. Розсилка потребує окремого погодження."),
 btn("Зберегти тригер",async()=>{if(!product.value||!target.value)throw Error("Оберіть продукт і воронку");await api(p+"/funnel-mapping","PUT",{product_id:product.value,crm_campaign_id:target.value,auto_prepare:auto.checked,keyword:keyword.value.trim()});await renderTab()}),
 btn("Зібрати кандидатів воронки",async()=>{await api(p+"/funnel-candidates","POST");await renderTab();status("Кандидатів оброблено; розсилки не запускалися.")}));
 panel.append(node("h4","Налаштовані тригери"));showRecords(config.mappings.map(m=>({...m,product:products.find(x=>x.id===m.product_id)?.name||m.product_id,funnel:funnelName(m.crm_campaign_id)})),["product","funnel","keyword","auto_prepare"]);
 if(current.draft.sales_algorithm===STORIES_METHOD){
   panel.append(node("h4","🔥 Зацікавлені — день 0"),node("p","Унікальні підтверджені реакції на прив’язану Stories. Вогник означає інтерес, а не заявку на покупку. Контакти без однозначного CRM-зв’язку потребують перевірки."));
   showRecords(config.interested||[],["actor_id","contact_id","reaction_count","last_reply_at","status"]);
   panel.append(btn("Синхронізувати 🔥 та зарахувати у воронку",async()=>{
     let added=0,waiting=0,unresolved=0,last;
     for(let i=0;i<10;i++){
       last=await api(p+"/funnel-interest/sync","POST");
       added+=last.enrolled||0;waiting=last.waiting||0;unresolved=last.unresolved||0;
       if(!last.archive?.has_more)break;
     }
     await renderTab();status("Зараховано: "+added+" · очікують заявки: "+waiting+" · потребують зіставлення CRM: "+unresolved+(last?.archive?.has_more?" · повторіть для решти архіву":"")+" · повідомлення не надсилалися.");
   }),node("h4","Воронка · очікування заявки (+)"),node("p","Контакти вже зараховані до цієї CRM-воронки. Відправлення не запускається, поки немає підтвердженої відповіді на пропозицію."));
   const directProgress=node("p","");
   let directCursor={after:"",offset:0};
   panel.append(btn("Відновити реакції з Instagram Direct",async()=>{
     let scanned=0,matched=0,last;
     for(let i=0;i<10;i++){
       const q=new URLSearchParams({after:directCursor.after,offset:String(directCursor.offset)});
       last=await api(p+"/funnel-interest/direct?"+q,"POST");
       scanned+=last.scanned;matched+=last.matched;
       directCursor={after:last.next_after,offset:last.next_offset};
       directProgress.textContent="Direct: перевірено "+scanned+" повідомлень · збігів Stories "+matched;
       if(!last.has_more){directCursor={after:"",offset:0};break;}
     }
     if(!last?.has_more){await renderTab();status("Direct: перевірено "+scanned+" · збігів "+matched+" · очікують заявки "+(last?.waiting??0)+" · без CRM "+(last?.unresolved??0));}
     else {directProgress.textContent+=" · натисніть ще раз для продовження";status("Direct: є наступні діалоги; продовжіть цією ж кнопкою.");}
   }),directProgress);
   showRecords(config.waiting||[],["display_name","contact_id","actor_id","stage","source_event_at"]);
   panel.append(node("h4","➕ Заявки з наліпок · ручний імпорт"));
   const manualGroups=new Map();
   for(const lead of config.manual_stickers||[]){
     const previous=manualGroups.get(lead.username);
     if(previous){previous.frames.push(lead.media_id);if(lead.stage==="REQUEST_READY")previous.stage=lead.stage;}
     else manualGroups.set(lead.username,{...lead,frames:[lead.media_id]});
   }
   if(!manualGroups.size)panel.append(node("p","Ручних заявок ще немає."));
   for(const lead of manualGroups.values()){
     const row=node("div","");row.style.cssText="border:1px solid #ddd;padding:10px;margin:6px 0";
     const a=node("a","@"+lead.username);a.href="https://www.instagram.com/"+encodeURIComponent(lead.username)+"/";a.target="_blank";a.rel="noopener noreferrer";
     row.append(a,node("p",(lead.stage==="REQUEST_READY"?"Кандидат Direct на погодження":lead.contact_id?"Можливий збіг CRM · ручний діалог":"Потрібне зіставлення CRM · ручний діалог")+" · кадрів "+lead.frames.length));
     panel.append(row);
   }

 }
 panel.append(node("h4","Кандидати на погодження"));
 showRecords(config.candidates.map(c=>({...c,funnel:funnelName(c.crm_campaign_id)})),["contact_id","funnel","created_at"]);
 for(const candidate of config.candidates){
   const line=node("div","");
   line.style.cssText="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0";
   line.append(node("span",candidate.contact_id+" · "+funnelName(candidate.crm_campaign_id)),
     btn("Передати на погодження",async()=>{
       if(current?.status!=="ACTIVE")throw Error("Спочатку активуйте маркетингову кампанію");
       if(!window.confirm("Передати один перевірений контакт воронки на окреме погодження оператора? Клієнту зараз нічого не надсилатиметься."))return;
       await crmStageCandidate(candidate);
       status("Запит на погодження створено у штатному CRM. Клієнту нічого не надіслано.");
     }));
   panel.append(line);
 }
 }
 else {const a=await api(p+"/analytics");panel.append(node("p","Підтверджені публікації: "+a.confirmed_publications));const o=await api(p+"/optimization");showRecords(o.groups,["platform","dimension","value","comparable_samples","interaction_rate","evidence"]);const ex=await api(p+"/experiments");panel.append(node("p","Експерименти: "+ex.length))}
}
let navigationPending=false;
sections.forEach((name,i)=>{
 const b=node("button",name);b.type="button";b.className="btn";b.dataset.mpNavigation="1";
 b.addEventListener("click",async(event)=>{
   event.preventDefault();event.stopPropagation();
   if(navigationPending||busy){status("Дочекайтеся завершення операції.");return;}
   navigationPending=true;
   try{tab=i;await renderTab();}
   catch(e){status("Помилка вкладки: "+e.message);}
   finally{navigationPending=false;}
 });
 tabs.append(b);
});
if(editorOnly){
 tabs.hidden=true;el("mp-new").hidden=true;el("mp-refresh").textContent="Оновити";
 listLabel.textContent="Проєкт";
 campaignPicker.classList.add("mp-editor-project-picker");
 action(async()=>{
   await list();
   let id="";try{id=localStorage.getItem("mp-editor-only-project")||"";}catch{}
   const selected=campaigns.find(c=>c.id===id)||campaigns.find(c=>["REVIEW_REQUIRED","PLAN_READY","READY","SCHEDULED"].includes(c.status));
   if(selected){fill(selected);el("mp-list").value=selected.id;}
   tab=3;await renderTab();status(selected?"":"Оберіть проєкт для монтажу.");
 });
}else{
 renderTab().catch(e=>status("Помилка вкладки: "+e.message));
 loadAudienceGroups();
 action(async()=>{products=await api("/products");options();await loadSalesOptions();await list();await renderTab();status("Кампанії завантажено. Оберіть кампанію або створіть нову.");});
}

})();
