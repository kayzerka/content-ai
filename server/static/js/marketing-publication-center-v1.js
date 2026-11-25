(() => {
"use strict";
const root = document.getElementById("marketing-publication-root");
if (!root) return;
const base = "/api/crm/marketing/v1";
let current = null, products = [], campaigns = [], busy = false;
const el = (id) => root.querySelector("#" + id);
const node = (tag, text) => { const n = document.createElement(tag); n.textContent = text; return n; };
async function api(path, method="GET", body) {
  const options = {method, credentials:"same-origin", headers:{"Content-Type":"application/json"}, cache:"no-store"};
  if (body !== undefined) options.body = JSON.stringify(body);
  let response = await fetch(base+path, options);
  if (response.status === 401) {
    const session = await fetch("/api/crm/local-session",{method:"POST",credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"}});
    if (session.ok) response = await fetch(base+path,options);
  }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
  return data;
}
function status(s) { el("mp-status").textContent = s; }
async function action(fn) {
  if (busy) return;
  busy=true; root.querySelectorAll("button").forEach(b=>b.disabled=true);
  try { await fn(); } catch(e) { status("Помилка: "+e.message); }
  finally { busy=false; root.querySelectorAll("button").forEach(b=>b.disabled=false); }
}
function options() {
  const select=el("mp-products"); select.replaceChildren();
  products.forEach(p=>{const o=node("option",p.name);o.value=p.id;select.append(o);});
}
function fill(c) {
  current=c; const d=c?.draft;
  el("mp-title").value=d?.title||"";
  el("mp-audience").value=d?.audience||"";
  el("mp-goal").value=d?.goal||"";
  el("mp-date").value=d?.start_date||new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Berlin",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  el("mp-days").value=d?.days||7;
  el("mp-task").value=d?.task||"";
  el("mp-all").checked=!!d?.all_products;
  Array.from(el("mp-products").options).forEach(o=>o.selected=!!d?.product_ids.includes(o.value));
  root.querySelectorAll("[name=mp-platform]").forEach(o=>o.checked=d?d.platforms.includes(o.value):o.value==="instagram");
  el("mp-output").replaceChildren();
  status(c ? c.status+" · версія "+c.revision+(c.product_stale?" · Дані продукту змінилися":"") : "Нова кампанія");
}
function draft() {
  return {title:el("mp-title").value.trim(),audience:el("mp-audience").value.trim(),goal:el("mp-goal").value.trim(),
    start_date:el("mp-date").value,days:Number(el("mp-days").value),timezone:"Europe/Berlin",task:el("mp-task").value,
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
async function save() {
  const d=draft();
  current=current?await api("/campaigns/"+current.id,"PUT",{revision:current.revision,draft:d}):await api("/campaigns","POST",d);
  fill(current);await list();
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
el("mp-refresh").onclick=()=>action(async()=>{products=await api("/products");options();await list();fill(current);await artifacts();});
el("mp-new").onclick=()=>{fill(null);el("mp-list").value="";};
el("mp-list").onchange=()=>action(async()=>{fill(campaigns.find(c=>c.id===el("mp-list").value)||null);await artifacts();});
el("mp-save").onclick=()=>action(save);
for(const kind of ["strategy","plan"])el("mp-"+kind).onclick=()=>action(async()=>{
  if(!current)throw new Error("Спочатку збережіть кампанію");
  status("AI працює…");const result=await api("/campaigns/"+current.id+"/"+kind,"POST",{revision:current.revision});
  fill(result.campaign);await list();await artifacts();
});
fill(null);
})();
