(() => {
"use strict";
const root = document.getElementById("marketing-publication-root");
if (!root) return;
const base = "/api/crm/marketing/v1";
let current = null, products = [], campaigns = [], busy = false;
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
      expected_updated_at:candidate.expected_updated_at,confirm:true})};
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
async function action(fn,progressButton=null) {
  if (busy || autosaveRunning) {status("Триває попередня операція. Дочекайтеся завершення.");return;}
  if(current&&current.status!=="DRAFT"){clearTimeout(autosaveTimer);autosavePending=false;}
  if(autosavePending){await flushAutosave();if(autosavePending){try{validateDraft(draft());}catch(e){status(e.message);}return;}}
  if(busy||autosaveRunning)return;
  busy=true; const stopProgress=progressButton?startGenerationProgress(progressButton):null; root.querySelectorAll("button:not([data-mp-navigation])").forEach(b=>b.disabled=true);
  try { await fn(); } catch(e) { status("Помилка: "+e.message); }
  finally { if(stopProgress)stopProgress(); busy=false; root.querySelectorAll("button:not([data-mp-navigation])").forEach(b=>b.disabled=false); syncCampaignActions(); }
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
    platforms:Array.from(root.querySelectorAll("[name=mp-platform]:checked"),o=>o.value)};
}
async function list() {
  campaigns=await api("/campaigns");const s=el("mp-list");s.replaceChildren();
  const empty=node("option","Нова кампанія");empty.value="";s.append(empty);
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
<label>Аудиторія</label><textarea id="mp-audience" rows="2"></textarea>
<label>Мета</label><textarea id="mp-goal" rows="2"></textarea>
<div style="display:flex;gap:12px;flex-wrap:wrap"><div><label>Початок</label><input type="date" id="mp-date"></div><div><label>Тривалість (днів)</label><input type="number" id="mp-days" min="1" max="365" value="7"></div></div>
<label>Платформи</label><div style="display:flex;gap:12px;flex-wrap:wrap">${["instagram","facebook","telegram","youtube","tiktok"].map(p=>'<label><input style="width:auto" type="checkbox" name="mp-platform" value="'+p+'"> '+p+'</label>').join("")}</div>
<label>Додаткове завдання для AI</label><textarea id="mp-task" rows="3"></textarea>
<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn primary" id="mp-save">Зберегти кампанію</button><button class="btn" id="mp-strategy">Створити AI-стратегію</button><button class="btn" id="mp-plan">Створити контент-план</button></div>
<p id="mp-status" role="status"></p><div id="mp-output" style="overflow-x:auto"></div>`;
el("mp-refresh").onclick=()=>action(async()=>{products=await api("/products");options();await list();fill(campaigns.find(c=>c.id===current?.id)||null);await renderTab();});
el("mp-new").onclick=()=>action(async()=>{fill(null);el("mp-list").value="";tab=0;await renderTab();});
el("mp-list").onchange=()=>action(async()=>{fill(campaigns.find(c=>c.id===el("mp-list").value)||null);await renderTab();});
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
const draftFields=["mp-title","mp-audience","mp-goal","mp-date","mp-days","mp-task","mp-all","mp-products"];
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
 const controls=root.querySelectorAll("button:not([data-mp-navigation]), #mp-list");
 controls.forEach(b=>b.disabled=true);
 try{
 const saved=await api("/campaigns/"+id,"PUT",{revision,draft:snapshot});
 if(current?.id===id){current=saved;campaigns=campaigns.map(c=>c.id===id?saved:c);const option=Array.from(el("mp-list").options).find(o=>o.value===id);if(option)option.textContent=saved.draft.title+" — "+saved.status;status("Автозбережено · версія "+saved.revision);}
 }catch(e){status("Автозбереження не виконано: "+e.message+"; введені дані залишено у формі.");}
 finally{autosaveRunning=false;controls.forEach(b=>b.disabled=false);if(editSequence!==sequence&&autosavePending){clearTimeout(autosaveTimer);autosaveTimer=setTimeout(flushAutosave,1000)}}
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
let tab=0, studioLimit=10;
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
 panel.append(node("h3",sections[tab]));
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
 if(!current){panel.append(node("p","Оберіть кампанію у першій вкладці."));return}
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
       const table=node("table","");const keys=["date","platform","product_id","format","topic","hook","cta"];const head=node("tr","");keys.forEach(k=>head.append(node("th",k)));table.append(head);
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
           if(editable&&k==="date"){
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
 if(tab===3)panel.append(btn("Створити завдання з плану",async()=>{await api(p+"/content","POST",{revision:current.revision});await refreshCurrent();await renderTab();const created=await api(p+"/content");if(!created.length)throw Error("Сервер не повернув жодного завдання після створення.");status("Завдань у AI Studio: "+created.length)}),btn("Згенерувати наступні 5 матеріалів",async()=>{const r=await api(p+"/content/generate-batch","POST");await refreshCurrent();await renderTab();status("Залишилось: "+r.remaining+"; помилок: "+r.results.filter(x=>x.status==="FAILED").length)}));
 const tasks=await api(p+"/content");
 const brand=tab===3?await api("/brand-kit"):null;
 const cards=node("div","");cards.style.cssText="display:block!important;visibility:visible!important;width:100%;min-width:0";
 if(tab===3)panel.append(node("p",tasks.length?"Завдань у кампанії: "+tasks.length:"Завдань ще немає. Натисніть «Створити завдання з плану»."));
 const visibleTasks=tab===3?tasks.slice(0,studioLimit):tasks;
 panel.append(cards);
 for(const t of visibleTasks){
 const box=node("div","");box.className="mp-studio-task-card";box.style.cssText="display:block!important;visibility:visible!important;opacity:1!important;padding:16px;margin:12px 0;border:1px solid #b3b7c7;border-radius:8px;min-width:0";
 box.append(node("h4",t.brief.date+" · "+t.brief.topic),node("p",t.status+" · "+t.brief.platform+" · "+t.brief.format+" · версія "+t.revision));
 const input=node("textarea","");input.rows=5;input.style.width="100%";input.value=t.text||"";box.append(input);
 const endpoint=p+"/content/"+t.id;
 box.append(btn("AI-генерація тексту",async()=>{await api(endpoint+"/generate","POST",{revision:t.revision});await refreshCurrent();await renderTab()}),btn("Зберегти версію",async()=>{await api(endpoint,"PUT",{revision:t.revision+1,text:input.value});await refreshCurrent();await renderTab()}),btn("Погодити",async()=>{if(input.value!==(t.text||""))throw Error("Спочатку збережіть зміни");await api(endpoint+"/approve","POST",{revision:t.revision});await refreshCurrent();await renderTab()}));
 if(tab===3){
   const studio=node("div","");let backgroundAsset=null,backgroundImage=null;
   function drawBackground(ctx,w,h){if(!backgroundImage?.naturalWidth)return;const scale=Math.max(w/backgroundImage.naturalWidth,h/backgroundImage.naturalHeight),dw=backgroundImage.naturalWidth*scale,dh=backgroundImage.naturalHeight*scale;ctx.drawImage(backgroundImage,(w-dw)/2,(h-dh)/2,dw,dh);}studio.style.cssText="margin:12px 0;padding:12px;border:1px solid #b3b7c7;border-radius:8px";
   const fmt=String(t.brief.format||"").trim().toLowerCase();
   const reel=["reel","reels","рілс"].includes(fmt);
   const story=["story","stories","сторіс"].includes(fmt);
   const image=["image","image_post","photo","фото","зображення","фотопост","пост","post"].includes(fmt);
   const supported=t.brief.platform==="instagram"&&(reel||story||image);
   studio.append(node("h4","Візуальна студія · "+(reel?"Reels MP4":story?"Stories JPEG / MP4":"JPEG-картка")));
   studio.append(node("p","Локальна шаблонна графіка та MP4, не генеративне AI-відео. Постинг не запускається."));
   const headline=node("input","");headline.placeholder="Заголовок на картці";headline.maxLength=150;headline.value=t.brief.hook||"";
   const subtitle=node("textarea","");subtitle.rows=2;subtitle.maxLength=350;subtitle.placeholder="Підзаголовок";subtitle.value=t.brief.topic||"";
   const palette=node("select","");
   for(const [v,label] of [["burgundy","Фірмовий оригінал"],["navy","Синій → винний"],["ivory","Світлий лавандовий"],["wine","Винний"],["violet","Фіолетовий"],["night","Нічний синій"],["corporate_wine","Корпоративний · бордовий"],["corporate_ivory","Корпоративний · кремовий"],["corporate_navy","Корпоративний · темно-синій"],["custom","Власний градієнт"]]){const opt=node("option",label);opt.value=v;palette.append(opt)}
   studio.append(node("p","Заголовок"),headline,node("p","Підзаголовок"),subtitle,node("p","Палітра"),palette);
   const baseGradient=[brand?.kit.background||"#650D39",brand?.kit.middle||"#310B49",brand?.kit.end||"#17296B"];
   const presets={corporate_wine:["#401326","#401326","#401326"],corporate_ivory:["#F3EBDF","#F3EBDF","#F3EBDF"],corporate_navy:["#14243D","#14243D","#14243D"],burgundy:baseGradient,navy:["#17296B","#310B49","#650D39"],ivory:["#EEE5D4","#D8C3E5","#B9BCE1"],wine:["#801A45","#510D39","#310B49"],violet:["#59236E","#310B49","#17296B"],night:["#310B49","#20245C","#101B45"]};
   const gradientInputs=["Початок","Середина","Кінець"].map((label,i)=>{const input=node("input","");input.type="color";input.value=baseGradient[i];input.style.cssText="width:54px;height:36px;padding:2px";const wrap=node("label",label+" ");wrap.style.cssText="display:inline-flex;align-items:center;gap:6px;margin:6px";wrap.append(input);studio.append(wrap);return input;});
   const gradient=()=>Object.fromEntries(["background","middle","end"].map((k,i)=>[k,gradientInputs[i].value]));
   palette.addEventListener("input",()=>{if(presets[palette.value])gradientInputs.forEach((input,i)=>input.value=presets[palette.value][i]);const old=layers._defaultInk||brand?.kit.foreground||"#FFF5E9",ink=palette.value==="corporate_ivory"?"#401326":palette.value.startsWith("corporate_")?"#FFF5E6":palette.value==="ivory"?"#310B49":brand?.kit.foreground||"#FFF5E9";layers.forEach(l=>{if(l.color.toLowerCase()===old.toLowerCase())l.color=ink;});layers._defaultInk=ink;editLayer();redraw();});
   gradientInputs.forEach(input=>input.addEventListener("input",()=>{palette.value="custom";redraw();}));
   studio.append(node("p","Кольори змінюються лише для цього матеріалу. Фірмовий стиль залишається незмінним."));
   const mediaEditable=t.revision>0&&(
     (t.status==="REVIEW_REQUIRED"&&current.status==="REVIEW_REQUIRED")||
     (t.status==="APPROVED"&&["REVIEW_REQUIRED","READY","SCHEDULED"].includes(current.status))
   );
   const duration=node("input","");
   duration.type="number";duration.min="3";duration.max="60";duration.step="1";duration.value="8";
   if(reel||story)studio.append(node("p","Тривалість MP4, секунд"),duration);
   const animation=node("select","");
   for(const [value,label] of [["word","Поява по словах"],["zoom","Зум слів"],["left","Виїзд зліва"],["right","Виїзд справа"],["bottom","Виїзд знизу"],["fade","Плавна поява"],["typing","Друкарська машинка"],["none","Без анімації"]]){const o=node("option",label);o.value=value;animation.append(o);}
   const subtitleAnimation=animation.cloneNode(true),ctaAnimation=animation.cloneNode(true);
   const layers=[{text:current?.draft?.title||"",x:.5,y:.09,size:18,animation:"none",start:0},{text:headline.value,x:.5,y:.255,size:34,animation:animation.value,start:0},{text:subtitle.value,x:.5,y:.59,size:23,animation:subtitleAnimation.value,start:.8},{text:t.brief.cta||"",x:.5,y:.84,size:20,animation:ctaAnimation.value,start:1.5}].map(l=>({...l,color:brand?.kit.foreground||"#FFF5E9",serif:true,align:"center",speed:1.2}));
   const originalLayers=layers.slice();
   let selected=1, redraw=()=>{}, hits=[];
   const layerPanel=node("div","");layerPanel.style.cssText="padding:10px;border:1px solid #aab4c3;border-radius:8px;margin:8px 0";
   const layerSelect=node("select",""),editor=node("div","");
   function editLayer(){
     layerSelect.replaceChildren();layers.forEach((l,i)=>{const o=node("option",(i+1)+" · "+(l.text.slice(0,35)||"Текст"));o.value=i;layerSelect.append(o);});layerSelect.value=selected;
     editor.replaceChildren();const l=layers[selected];if(!l)return;
     const field=(label,key,type,options)=>{const wrap=node("label",label+" ");wrap.style.cssText="display:inline-flex;align-items:center;gap:5px;margin:4px;flex-wrap:wrap";const el=node(type==="select"?"select":type==="textarea"?"textarea":"input","");if(type==="select"){for(const [v,n] of options){const o=node("option",n);o.value=v;el.append(o);}}else if(type!=="textarea")el.type=type;el.value=String(l[key]);if(type==="number"){el.min=key==="size"?10:key==="speed"?.1:0;el.max=key==="size"?100:60;el.step=key==="size"?1:.1;}if(type==="textarea"){el.rows=3;el.maxLength=500;el.style.width="100%";wrap.style.display="block";}else el.style.width="auto";el.oninput=()=>{if(!el.checkValidity())return;l[key]=type==="number"?Number(el.value):key==="serif"?el.value==="true":el.value;redraw();};wrap.append(el);editor.append(wrap);};
     field("Текст","text","textarea");field("Розмір","size","number");field("Колір","color","color");field("Шрифт","serif","select",[["true","Georgia"],["false","Arial"]]);field("Вирівнювання","align","select",[["left","Ліворуч"],["center","Центр"],["right","Праворуч"]]);field("Ефект","animation","select",Array.from(animation.options).map(o=>[o.value,o.textContent]));field("Початок, с","start","number");field("Анімація, с","speed","number");
   }
   layerSelect.onchange=()=>{selected=Number(layerSelect.value);editLayer();redraw();};
   const addLayer=node("button","+ Текст"),removeLayer=node("button","Видалити шар");addLayer.type=removeLayer.type="button";addLayer.onclick=()=>{if(layers.length>=12)return;layers.push({text:"Новий текст",x:.5,y:.5,size:28,color:brand?.kit.foreground||"#FFF5E9",serif:true,align:"center",animation:"none",start:0,speed:1.2});selected=layers.length-1;editLayer();redraw();};function deleteSelectedLayer(){if(!layers[selected])return;layers.splice(selected,1);selected=-1;editLayer();redraw();}
   removeLayer.onclick=deleteSelectedLayer;
   function bindCanvasDelete(canvas){canvas.tabIndex=0;canvas.addEventListener("keydown",e=>{if(e.key==="Delete"||e.key==="Backspace"){e.preventDefault();e.stopPropagation();deleteSelectedLayer();}});}
   layerPanel.append(node("strong","Текстові шари · натисніть текст у прев’ю, перетягніть або видаліть клавішею Delete"),layerSelect,addLayer,removeLayer,editor);editLayer();studio.append(layerPanel);
   for(const [input,index,key] of [[headline,1,"text"],[subtitle,2,"text"],[animation,1,"animation"],[subtitleAnimation,2,"animation"],[ctaAnimation,3,"animation"]])input.addEventListener("input",()=>{if(layers.includes(originalLayers[index])){originalLayers[index][key]=input.value;editLayer();redraw();}});
   const audioControls=[];
   if(reel||story){
     studio.append(node("p","Анімація заголовка"),animation,node("p","Анімація підзаголовка"),subtitleAnimation,node("p","Анімація CTA"),ctaAnimation);
     const timeline=node("div","");timeline.style.cssText="background:#18212e;color:#e7edf5;padding:12px;border-radius:10px;margin:12px 0;max-width:900px";
     const ruler=node("div","");ruler.style.cssText="display:flex;justify-content:space-between;font:12px monospace;padding:8px 0";
     const updateRuler=()=>{ruler.replaceChildren();for(let i=0;i<=4;i++)ruler.append(node("span",(Number(duration.value)*i/4).toFixed(1)+" с"));};updateRuler();duration.addEventListener("input",updateRuler);
     timeline.append(node("strong","Монтажна шкала"),ruler);
     const videoLane=node("div","");const videoLabel=node("span","");videoLane.append(videoLabel);videoLane.style.cssText="background:#394b68;border-radius:5px;padding:8px;position:relative;overflow:hidden";
     const playhead=node("div","");playhead.style.cssText="position:absolute;top:0;bottom:0;width:2px;background:#fff;left:0;pointer-events:none";videoLane.append(playhead);timeline.append(videoLane);
     for(const [label,vol] of [["Голос",1],["Музика",0.25]]){
       const area=node("div","");area.style.cssText="margin-top:10px;padding:8px;background:#253244;border-radius:6px";
       const file=node("input","");file.type="file";file.accept="audio/*,.m4a";file.style.cssText="display:none";
       const upload=node("button","+ "+label);upload.type="button";upload.onclick=()=>file.click();
       const info=node("span"," Аудіо не вибрано");const preview=node("audio","");preview.preload="metadata";
       const canvas=node("canvas","");canvas.width=1000;canvas.height=84;canvas.style.cssText="width:100%;height:72px;display:block;touch-action:none;cursor:ew-resize;background:#111827;border-radius:4px;margin:6px 0";
       const number=(value,min,max,step)=>{const i=node("input","");i.type="number";i.value=String(value);i.min=String(min);i.max=String(max);i.step=String(step);i.style.cssText="width:64px!important;padding:3px";return i;};
       const start=number(0,0,36000,0.1),length=number(8,0.1,60,0.1),volume=number(vol,0,2,0.05),fade_in=number(0.5,0,10,0.1),fade_out=number(1,0,10,0.1);
       const offset=number(0,0,60,.1),rate=number(1,.5,2,.05);
       const lane=node("canvas","");lane.width=1000;lane.height=64;lane.style.cssText="width:100%;height:52px;display:block;touch-action:none;cursor:grab;background:#111827;border-radius:4px";
       let total=0,peaks=[],url,drag=null,clipDrag=null;
       const drawLane=(time=0)=>{const ctx=lane.getContext("2d"),w=lane.width,h=lane.height,d=Number(duration.value)||8,x=Number(offset.value)/d*w,cw=Number(length.value)/Number(rate.value)/d*w;ctx.fillStyle="#111827";ctx.fillRect(0,0,w,h);if(total){ctx.save();ctx.beginPath();ctx.rect(x,0,cw,h);ctx.clip();ctx.fillStyle="#24545c";ctx.fillRect(x,0,cw,h);ctx.fillStyle="#86d5cd";for(let i=0;i<500;i++){const source=Number(start.value)+i/500*Number(length.value),p=peaks[Math.min(499,Math.floor(source/total*500))]||0;ctx.fillRect(x+i*cw/500,h/2-p*h*.4,Math.max(1,cw/500-1),p*h*.8);}ctx.fillStyle="#fff";ctx.font="14px sans-serif";ctx.fillText(Number(offset.value).toFixed(1)+" с · "+Number(rate.value).toFixed(2)+"×",x+6,15);ctx.restore();}ctx.fillStyle="#fff";ctx.fillRect(time/d*w,0,2,h);};
       lane.onpointerdown=e=>{if(!total)return;const d=Number(duration.value),p=(e.clientX-lane.getBoundingClientRect().left)/lane.clientWidth*d,o=Number(offset.value),end=o+Number(length.value)/Number(rate.value);if(p<o||p>end)return;clipDrag={p,o};lane.setPointerCapture(e.pointerId);};
       lane.onpointermove=e=>{if(!clipDrag)return;const d=Number(duration.value),p=(e.clientX-lane.getBoundingClientRect().left)/lane.clientWidth*d;offset.value=Math.max(0,Math.min(d-.1,clipDrag.o+p-clipDrag.p)).toFixed(1);drawLane();};
       lane.onpointerup=lane.onpointercancel=()=>{clipDrag=null;};
       offset.oninput=rate.oninput=()=>drawLane();duration.addEventListener("input",()=>drawLane());
       const draw=()=>{const ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;ctx.fillStyle="#111827";ctx.fillRect(0,0,w,h);ctx.fillStyle="#8198b8";peaks.forEach((p,i)=>ctx.fillRect(i*w/peaks.length,h/2-p*h*.44,Math.max(1,w/peaks.length-1),p*h*.88));if(total){const x=Number(start.value)/total*w,end=(Number(start.value)+Number(length.value))/total*w;ctx.fillStyle="#46b6a64d";ctx.fillRect(x,0,end-x,h);ctx.fillStyle="#5eead4";ctx.fillRect(x,0,5,h);ctx.fillRect(end-5,0,5,h);ctx.fillStyle="#fff";ctx.font="14px sans-serif";ctx.fillText(Number(start.value).toFixed(1)+" – "+(Number(start.value)+Number(length.value)).toFixed(1)+" с",Math.min(x+8,w-160),16);}};
       const clamp=()=>{if(total){start.value=String(Math.max(0,Math.min(total-.1,Number(start.value))).toFixed(1));length.value=String(Math.max(.1,Math.min(60,total-Number(start.value),Number(length.value))).toFixed(1));}draw();drawLane();};
       file.onchange=async()=>{const selected=file.files[0];if(!selected)return;if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(selected);preview.src=url;info.textContent=" "+selected.name+" · декодування…";try{const ac=new AudioContext();try{const buffer=await ac.decodeAudioData(await selected.arrayBuffer());total=buffer.duration;const data=buffer.getChannelData(0);peaks=Array.from({length:500},(_,i)=>{let p=0;const lo=Math.floor(i*data.length/500),hi=Math.floor((i+1)*data.length/500);for(let j=lo;j<hi;j++)p=Math.max(p,Math.abs(data[j]));return p;});start.value="0";length.value=String(Math.min(total,Number(duration.value)).toFixed(1));info.textContent=" "+selected.name+" · "+total.toFixed(1)+" с";clamp();}finally{await ac.close();}}catch(e){info.textContent=" Не вдалося декодувати аудіо: "+e.message;}};
       const position=e=>(e.clientX-canvas.getBoundingClientRect().left)/canvas.clientWidth*total;
       canvas.onpointerdown=e=>{if(!total)return;const x=position(e),l=Number(start.value),r=l+Number(length.value),tol=total*0.025;drag={mode:Math.abs(x-l)<tol?"left":Math.abs(x-r)<tol?"right":"move",x,l,r};canvas.setPointerCapture(e.pointerId);};
       canvas.onpointermove=e=>{if(!drag)return;const d=position(e)-drag.x;if(drag.mode==="left"){const l=Math.max(0,Math.min(drag.r-.1,drag.l+d));start.value=l.toFixed(1);length.value=(drag.r-l).toFixed(1);}else if(drag.mode==="right"){length.value=Math.max(.1,Math.min(total-drag.l,drag.r+d-drag.l)).toFixed(1);}else start.value=Math.max(0,Math.min(total-(drag.r-drag.l),drag.l+d)).toFixed(1);clamp();};
       canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
       start.oninput=length.oninput=clamp;
       const listen=node("button","▶ Фрагмент");listen.type="button";listen.onclick=()=>{if(!file.files[0])return;if(!preview.paused){preview.pause();return;}preview.volume=Math.min(1,Number(volume.value));preview.currentTime=Number(start.value);preview.play().catch(e=>info.textContent=e.message);};preview.ontimeupdate=()=>{if(preview.currentTime>=Number(start.value)+Number(length.value))preview.pause();};
       const controls=node("div","");controls.style.cssText="display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:12px";
       for(const [label,input] of [["Старт у файлі",start],["Довжина",length],["Позиція на відео",offset],["Швидкість ×",rate],["Гучність",volume],["Fade in",fade_in],["Fade out",fade_out]])controls.append(node("span",label),input);
       controls.append(listen);area.append(upload,file,info,node("span","Обрізка джерела"),canvas,node("span","Монтажна доріжка · перетягніть кліп"),lane,controls);timeline.append(area);draw();
       audioControls.push({file,start,length,volume,fade_in,fade_out,preview,offset,rate,drawLane});
     }
     const live=node("canvas","");live.width=540;live.height=960;live.style.cssText="display:block;height:360px;max-width:100%;object-fit:contain;margin:auto;border-radius:6px";
     const transport=node("div","");transport.style.cssText="display:flex;align-items:center;gap:8px;margin:8px 0";
     const play=node("button","▶ Live preview");play.type="button";
     const seek=node("input","");seek.type="range";seek.min="0";seek.step=".02";seek.value="0";seek.style.cssText="flex:1;min-width:0";
     const clock=node("span","0.0 с");transport.append(play,seek,clock);
     timeline.prepend(node("strong","Попередній перегляд ефектів · LIVE"),live,transport);
     let playing=false,origin=0,raf=0;
     function paint(time){
       const ctx=live.getContext("2d"),w=540,h=960;
       const colors=brand?.configured?[brand.kit.background,brand.kit.accent,brand.kit.foreground]:({burgundy:["#2B1029","#742544","#F5CFAB"],navy:["#14263e","#536b92","#f5e2c4"],ivory:["#eee5d4","#742544","#39222a"]}[palette.value]||["#401326","#C9A66B","#FFF5E6"]);
       const gradient=ctx.createLinearGradient(0,0,w,h);gradient.addColorStop(0,gradientInputs[0].value);gradient.addColorStop(.5,gradientInputs[1].value);gradient.addColorStop(1,gradientInputs[2].value);ctx.fillStyle=gradient;ctx.fillRect(0,0,w,h);drawBackground(ctx,w,h);ctx.strokeStyle=colors[1];ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(160,760);ctx.lineTo(380,760);ctx.stroke();
       hits=[];
       layers.forEach((l,index)=>{
         const {size,animation:mode}=l,p=mode==="none"?1:Math.max(0,Math.min(1,(time-l.start)/l.speed));ctx.save();ctx.fillStyle=l.color;ctx.font=size+"px "+(l.serif?"Georgia, serif":"Arial, sans-serif");ctx.textBaseline="top";
         const lines=[];for(const para of l.text.split("\\n")){let line="";for(const word of para.split(/\s+/)){const next=line?line+" "+word:word;if(line&&ctx.measureText(next).width>420){lines.push(line);line=word;}else line=next;}if(line)lines.push(line);}
         const factor={left:0,center:.5,right:1}[l.align],width=Math.max(30,...lines.map(line=>ctx.measureText(line).width)),x=l.x*w,y=l.y*h;hits.push({index,x:x-width*factor,y,width,height:Math.max(size,lines.length*size*1.25)});
         if(time>=l.start){if(mode==="left")ctx.translate(-w*(1-p),0);if(mode==="right")ctx.translate(w*(1-p),0);if(mode==="bottom")ctx.translate(h*(1-p),0);if(mode==="fade")ctx.globalAlpha=p;
         lines.forEach((line,i)=>{let xx=x-ctx.measureText(line).width*factor,yy=y+i*size*1.25;if(mode==="typing")ctx.fillText(line.slice(0,Math.floor(line.length*p)),xx,yy);else if(mode==="word"||mode==="zoom"){const words=line.split(" "),n=p*words.length;words.forEach((word,j)=>{const width=ctx.measureText(word+" ").width;if(j<n){ctx.save();ctx.translate(xx,yy);if(mode==="zoom"){const z=.5+.5*Math.min(1,n-j);ctx.scale(z,z);}ctx.fillText(word,0,0);ctx.restore();}xx+=width;});}else ctx.fillText(line,xx,yy);});}ctx.restore();
       });
       if(!playing){const hit=hits.find(v=>v.index===selected);if(hit){ctx.strokeStyle="#E7BC70";ctx.setLineDash([5,4]);ctx.strokeRect(hit.x-5,hit.y-5,hit.width+10,hit.height+10);ctx.setLineDash([]);}}
       videoLabel.textContent="Відео · "+Number(duration.value).toFixed(1)+" с";seek.max=String(Number(duration.value)||8);seek.value=String(time);for(const c of audioControls)c.drawLane(time);clock.textContent=time.toFixed(1)+" с";playhead.style.left=(100*time/Math.max(1,Number(duration.value)))+"%";
     }
     function stop(){playing=false;cancelAnimationFrame(raf);play.textContent="▶ Live preview";for(const c of audioControls)c.preview?.pause();}
     function tick(now){if(!playing||!live.isConnected){stop();return;}const time=(now-origin)/1000;if(time>=Number(duration.value)){paint(Number(duration.value));stop();return;}paint(time);syncAudio(time);raf=requestAnimationFrame(tick);}
     function syncAudio(time){for(const c of audioControls){c.drawLane(time);const a=c.preview,r=Number(c.rate.value),local=time-Number(c.offset.value),len=Number(c.length.value)/r;if(!c.file.files[0]||local<0||local>=len){a.pause();continue;}const target=Number(c.start.value)+local*r;if(Math.abs(a.currentTime-target)>.2)a.currentTime=target;a.playbackRate=r;a.preservesPitch=true;const fi=Number(c.fade_in.value),fo=Number(c.fade_out.value);a.volume=Math.min(1,Number(c.volume.value)*Math.min(1,fi?local/fi:1,fo?(len-local)/fo:1));if(a.paused)a.play().catch(()=>{});}}
     play.onclick=()=>{if(playing){stop();return;}let time=Number(seek.value);if(time>=Number(duration.value))time=0;origin=performance.now()-time*1000;playing=true;play.textContent="Ⅱ Пауза";syncAudio(time);raf=requestAnimationFrame(tick);};
     seek.oninput=()=>{stop();paint(Number(seek.value));};
     videoLane.onclick=e=>{stop();paint(Math.max(0,Math.min(Number(duration.value),(e.clientX-videoLane.getBoundingClientRect().left)/videoLane.clientWidth*Number(duration.value))));};
     for(const input of [headline,subtitle,palette,animation,subtitleAnimation,ctaAnimation,duration])input.addEventListener("input",()=>{stop();paint(0);play.click();});
     redraw=()=>{stop();paint(Number(duration.value));};
     live.style.touchAction="none";live.style.cursor="move";let dragLayer=null;
     const point=e=>{const r=live.getBoundingClientRect();return {x:(e.clientX-r.left)/r.width*540,y:(e.clientY-r.top)/r.height*960};};
     bindCanvasDelete(live);
     live.onpointerdown=e=>{live.focus({preventScroll:true});stop();paint(Number(duration.value));const p=point(e),hit=[...hits].reverse().find(v=>p.x>=v.x-8&&p.x<=v.x+v.width+8&&p.y>=v.y-8&&p.y<=v.y+v.height+8);if(!hit){selected=-1;editLayer();redraw();return;}selected=hit.index;editLayer();dragLayer={p,x:layers[selected].x,y:layers[selected].y};live.setPointerCapture(e.pointerId);redraw();};
     live.onpointermove=e=>{if(!dragLayer)return;const p=point(e),l=layers[selected];l.x=Math.max(0,Math.min(1,dragLayer.x+(p.x-dragLayer.p.x)/540));l.y=Math.max(0,Math.min(1,dragLayer.y+(p.y-dragLayer.p.y)/960));redraw();};
     live.onpointerup=live.onpointercancel=()=>{dragLayer=null;};
     paint(Number(duration.value));
     studio.append(timeline);
   }
   const jpegRatio=node("select","");
   for(const [v,label] of [["1:1","1:1 · 1080 × 1080"],["4:5","4:5 · 1080 × 1350"],["3:4","3:4 · 1080 × 1440"],["9:16","9:16 · 1080 × 1920"]]){const o=node("option",label);o.value=v;jpegRatio.append(o);}
   jpegRatio.value=story?"9:16":"4:5";
   if(image||story){
     const panel=node("div","");panel.style.cssText="padding:12px;margin:12px 0;border:1px solid #aab4c3;border-radius:8px";
     const live=node("canvas","");live.width=540;live.height=675;live.style.cssText="display:block;width:100%;max-width:400px;height:auto;margin:12px auto;border-radius:6px;touch-action:none;cursor:move";
     panel.append(node("strong","Попередній перегляд JPEG · LIVE"),node("p","Формат JPEG"),jpegRatio,node("p","Натисніть текст для редагування або перетягніть його. Анімації не застосовуються до статичного прев’ю."),live);
     let imageHits=[],drag=null;
     const paintImage=()=>{
       live.height=({"1:1":540,"4:5":675,"3:4":720,"9:16":960})[jpegRatio.value];
       const ctx=live.getContext("2d"),w=live.width,h=live.height,g=ctx.createLinearGradient(0,0,w,h);
       gradientInputs.forEach((input,i)=>g.addColorStop(i/2,input.value));ctx.fillStyle=g;ctx.fillRect(0,0,w,h);drawBackground(ctx,w,h);imageHits=[];
       layers.forEach((l,index)=>{
         ctx.font=l.size+"px "+(l.serif?"Georgia, serif":"Arial, sans-serif");ctx.textBaseline="top";ctx.fillStyle=l.color;
         const lines=[];for(const para of l.text.split("\n")){let line="";for(const word of para.split(/\s+/)){const next=line?line+" "+word:word;if(line&&ctx.measureText(next).width>420){lines.push(line);line=word;}else line=next;}if(line)lines.push(line);}
         const factor={left:0,center:.5,right:1}[l.align],x=l.x*w,y=l.y*h,width=Math.max(30,...lines.map(line=>ctx.measureText(line).width));
         lines.slice(0,20).forEach((line,i)=>ctx.fillText(line,x-ctx.measureText(line).width*factor,y+i*l.size*1.25));
         if(lines.length)imageHits.push({index,x:x-width*factor,y,width,height:Math.min(20,lines.length)*l.size*1.25});
       });
       const hit=imageHits.find(v=>v.index===selected);if(hit){ctx.strokeStyle="#E7BC70";ctx.setLineDash([5,4]);ctx.strokeRect(hit.x-5,hit.y-5,hit.width+10,hit.height+10);ctx.setLineDash([]);}
     };
     const previousRedraw=redraw;redraw=()=>{previousRedraw();paintImage();};
     const point=e=>{const r=live.getBoundingClientRect();return {x:(e.clientX-r.left)/r.width*live.width,y:(e.clientY-r.top)/r.height*live.height};};
     bindCanvasDelete(live);
     live.onpointerdown=e=>{live.focus({preventScroll:true});const p=point(e),hit=[...imageHits].reverse().find(v=>p.x>=v.x-8&&p.x<=v.x+v.width+8&&p.y>=v.y-8&&p.y<=v.y+v.height+8);if(!hit){selected=-1;editLayer();redraw();return;}selected=hit.index;editLayer();drag={p,x:layers[selected].x,y:layers[selected].y};live.setPointerCapture(e.pointerId);redraw();};
     live.onpointermove=e=>{if(!drag)return;const p=point(e),l=layers[selected];l.x=Math.max(0,Math.min(1,drag.x+(p.x-drag.p.x)/live.width));l.y=Math.max(0,Math.min(1,drag.y+(p.y-drag.p.y)/live.height));redraw();};
     live.onpointerup=live.onpointercancel=()=>{drag=null;};
     jpegRatio.onchange=()=>{drag=null;paintImage();};studio.insertBefore(panel,layerPanel);paintImage();
   }
   async function readTracks(){
     const tracks=[];
     for(const c of audioControls){const file=c.file.files[0];if(!file)continue;if(file.size>10000000)throw Error("Аудіофайл має бути до 10 МБ");
       const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=reject;reader.readAsDataURL(file);});
       const track={data};for(const key of ["start","length","volume","fade_in","fade_out","offset","rate"]){if(!c[key].checkValidity())throw Error("Перевірте параметри аудіо");track[key]=Number(c[key].value);}tracks.push(track);
     }return tracks;
   }
   const renderMedia=async(kind)=>{
     const seconds=Number(duration.value);
     if(kind==="video"&&(!Number.isInteger(seconds)||seconds<3||seconds>60))throw Error("Тривалість: 3–60 секунд");
     await api(endpoint+"/render-card","POST",{revision:t.revision,palette:["burgundy","navy","ivory"].includes(palette.value)?palette.value:"burgundy",gradient:gradient(),
       headline:headline.value,subtitle:subtitle.value,layers,kind,background_asset_id:backgroundAsset?.asset_id||null,aspect_ratio:kind==="image"?jpegRatio.value:null,duration:kind==="video"?seconds:8,animation:kind==="video"?animation.value:"none",headline_animation:kind==="video"?animation.value:null,subtitle_animation:kind==="video"?subtitleAnimation.value:null,cta_animation:kind==="video"?ctaAnimation.value:null,audio:kind==="video"?await readTracks():[]});
     await loadMediaAssets();status("Рендеринг завершено. Новий файл готовий; налаштування редактора збережені. AI не викликався.");
   };
   if(mediaEditable&&supported){
     studio.append(node("p","Рендеринг поточних налаштувань без повторної AI-генерації. Кожен рендер створює новий варіант файлу."));
     if(image||story)studio.append(btn("Рендеринг JPEG",()=>renderMedia("image")));
     if(reel||story)studio.append(btn("Рендеринг MP4",()=>renderMedia("video")));
   }else studio.append(node("p",supported?"Медіа доступні після збереження тексту, до активації.":"Формат локального рендерингу не підтримується."));
   const mediaList=node("div","");const mediaStatus=node("p","Завантаження медіаматеріалів…");mediaList.append(mediaStatus);studio.append(mediaList);box.append(studio);
   if(mediaEditable&&supported){
     const uploadInput=node("input","");uploadInput.type="file";uploadInput.accept=reel?".mp4,video/mp4":story?"image/jpeg,image/png,image/webp,video/mp4":"image/jpeg,image/png,image/webp";uploadInput.hidden=true;
     const uploadButton=node("button","📎 Завантажити власний файл");uploadButton.type="button";uploadButton.className="btn";uploadButton.onclick=()=>uploadInput.click();
     uploadInput.onchange=()=>{const file=uploadInput.files[0];if(!file)return;uploadInput.value="";void action(async()=>{
       const mime=file.type||({jpg:"image/jpeg",jpeg:"image/jpeg",png:"image/png",webp:"image/webp",mp4:"video/mp4"}[file.name.split(".").pop().toLowerCase()]);
       if(!mime||file.size>(mime==="video/mp4"?100000000:8000000))throw Error("Завеликий або непідтримуваний файл");
       const opts={method:"POST",credentials:"same-origin",headers:{"Content-Type":mime,"X-CRM-Local-Session":"1"},body:file};
       const url=base+endpoint+"/studio-assets/upload?revision="+encodeURIComponent(t.revision);
       status("Завантаження "+file.name+"…");
       let response=await fetch(url,opts);
       if(response.status===401){const session=await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});if(session.ok)response=await fetch(url,opts);}
       const result=await response.json();if(!response.ok)throw Error(result.detail||"HTTP "+response.status);
       await loadMediaAssets();status("Файл збережено · "+result.status+". Публікацію не запущено.");
     });};
     studio.insertBefore(uploadButton,mediaList);studio.insertBefore(uploadInput,mediaList);
   }
   const activePreview=node("div","");
   activePreview.style.cssText="text-align:center;margin:12px auto";
   const templateCanvas=studio.querySelector('canvas[width="540"]');
   if(templateCanvas)templateCanvas.after(activePreview);else studio.prepend(activePreview);
   async function loadMediaAssets(){try{
   let assets=await api(endpoint+"/studio-assets");
   const eligible=assets.filter(a=>a.revision===t.revision&&supported&&(story||(reel?a.kind==="video":a.kind==="image")));
   let active=eligible.find(a=>a.selected)||eligible[0];
   if(active&&!active.selected&&active.status==="VERIFIED_PUBLIC"&&mediaEditable){
     await api(endpoint+"/studio-assets/"+active.asset_id+"/select","POST");
     assets=await api(endpoint+"/studio-assets");
     active=assets.find(a=>a.revision===t.revision&&a.selected)||active;
   }
   activePreview.replaceChildren();
   const source=eligible.find(a=>a.palette==="uploaded"&&a.kind==="image");
   backgroundAsset=source||null; backgroundImage=null;
   if(templateCanvas)templateCanvas.hidden=false;
   if(source){
     const picture=new Image();
     picture.onload=()=>{if(backgroundAsset?.asset_id===source.asset_id){backgroundImage=picture;redraw();}};
     picture.onerror=()=>{activePreview.textContent="Не вдалося завантажити фон.";};
     picture.src=source.preview_url;
     activePreview.append(node("p","Завантажене зображення · фон для текстових шарів. Рендеринг створить готовий файл."));
   }
   redraw();
   mediaList.replaceChildren(mediaStatus);
   mediaStatus.textContent=assets.length?"":"Медіаматеріалів ще немає.";
   if(assets.length)mediaList.append(node("h4","Варіанти для перегляду"));
   for(const asset of assets){
     const holder=node("div","");holder.style.cssText="display:inline-flex;flex-direction:column;gap:6px;padding:8px;margin:6px;border:1px solid #ddd;border-radius:8px;vertical-align:top;max-width:240px";
     const video=asset.kind==="video";
     const media=node(video?"video":"img","");
     media.style.cssText="width:100%;max-width:210px;object-fit:contain;border-radius:6px";
     if(video){media.controls=true;media.preload="metadata";media.playsInline=true;}
     else{media.alt="Візуальна картка "+asset.palette;media.loading="lazy";}
     const error=node("p","");
     media.addEventListener("error",()=>{error.textContent="Не вдалося завантажити медіа.";});
     media.src=asset.preview_url;
     holder.append(media,error,node("p",(video?"MP4":"JPEG")+" · "+asset.status+(asset.selected?" · обрано":"")+(asset.revision!==t.revision?" · попередня версія":"")));
     const compatible=supported&&(story||(reel?video:!video));
     if(asset.status==="VERIFIED_PUBLIC"&&!asset.selected&&asset.revision===t.revision&&mediaEditable&&compatible)
       holder.append(btn("Обрати для публікації",async()=>{
         await api(endpoint+"/studio-assets/"+asset.asset_id+"/select","POST");
         await renderTab();status("Верифікований медіафайл обрано. Постинг не запускався.");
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
   }catch(e){mediaStatus.textContent="Не вдалося завантажити медіа: "+e.message;}}
   void loadMediaAssets();
 }
 cards.append(box);
 }
 if(tab===3&&tasks.length>visibleTasks.length){
   panel.append(btn("Показати ще 10 матеріалів ("+visibleTasks.length+"/"+tasks.length+")",async()=>{
     studioLimit+=10;await renderTab();
   }));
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
 if(current.status==="READY"){
 const slots=[];
 for(const t of await api(p+"/content")){
 const line=node("div","");line.style.cssText="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0";
 const time=node("input","");time.type="time";time.required=true;
 const fold=node("select","");for(const [v,l] of [["","Автоматично"],["0","Перша година"],["1","Друга година"]]){const o=node("option",l);o.value=v;fold.append(o)}
 line.append(node("span",t.brief.date+" · "+t.brief.platform+" · "+t.brief.topic),time,fold);panel.append(line);slots.push({t,time,fold});
 }
 panel.append(btn("Зберегти розклад",async()=>{
 if(!slots.length||slots.some(x=>!x.time.value))throw Error("Вкажіть час для кожного матеріалу");
 const result=await api(p+"/schedule","POST",{revision:current.revision,slots:slots.map(({t,time,fold})=>({content_id:t.id,content_revision:t.revision,local_time:t.brief.date+"T"+time.value+":00",fold:fold.value===""?null:Number(fold.value)}))});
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
 const data=await api(p+"/events");showRecords(data,["platform","event_type","status","product_id"]);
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
   if(navigationPending)return;
   navigationPending=true;
   try{tab=i;await renderTab();}
   catch(e){status("Помилка вкладки: "+e.message);}
   finally{navigationPending=false;}
 });
 tabs.append(b);
});
renderTab().catch(e=>status("Помилка вкладки: "+e.message));
loadAudienceGroups();
action(async()=>{products=await api("/products");options();await list();await renderTab();status("Кампанії завантажено. Оберіть кампанію або створіть нову.");});

})();
