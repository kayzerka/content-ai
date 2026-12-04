/* Universal CRM campaign wizard v3. Draft-only; no outbound actions. */
(()=>{'use strict';
const API='/api/crm/marketing-wizard/v3';
const E=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n};
const api=async(path,data,methodOverride)=>{
 const get=data===undefined;
 const method=methodOverride||(get?'GET':'POST');
 const req=()=>fetch(API+path,{method,credentials:'same-origin',cache:'no-store',
   headers:{'X-CRM-Local-Session':'1',...(get?{}:{'Content-Type':'application/json'})},
   ...(get?{}:{body:JSON.stringify(data)})});
 let r=await req();
 if(r.status===401){const s=await fetch('/api/crm/local-session',{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}});if(!s.ok)throw Error('CRM session '+s.status);r=await req()}
 if(!r.ok)throw Error('HTTP '+r.status+' '+(await r.text()).slice(0,250));
 return r.json();
};
const select=(options)=>{const s=E('select');options.forEach(([id,name])=>{const o=E('option',name);o.value=id;s.append(o)});return s};
const btn=(label,cb)=>{const b=E('button',label);b.type='button';b.className='btn';b.addEventListener('click',cb);return b};
const field=(name,node)=>{const w=E('label');w.style.cssText='display:grid;gap:6px;font-size:14px;font-weight:600';w.append(E('span',name),node);node.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:8px;width:100%;box-sizing:border-box';return w};
const form=()=>({
 title:E('input'),product:select([]),
 scenario:select([['first_sale','Перший продаж'],['nurture','Прогрів'],['cross_sell','Cross-sell'],['upsell','Upsell'],['downsell','Downsell'],['reactivation','Реактивація']]),
 offer:E('textarea'),
 audience:select([['warm','Тільки теплі'],['cold','Тільки холодні'],['all','Усі контакти CRM — холодні + теплі']]),
 interest:select([['','Без фільтра за інтересом']]),
 goal:select([['purchase','Покупка'],['booking','Запис'],['nurture','Прогрів'],['repeat_purchase','Повторна покупка']]),
 channel:select([['all','Instagram + Telegram'],['instagram','Instagram'],['telegram','Telegram']])
});
let root,fields,status,results,drafts,current=null,working=false,creationPanel=null;
const say=(message)=>{status.textContent=message};
const FIRST_SALE_PREFIX='first_sale::';
const scenarioSelection=(value)=>String(value).startsWith(FIRST_SALE_PREFIX)?{scenario:'first_sale',algorithm:String(value).slice(FIRST_SALE_PREFIX.length)}:{scenario:value,algorithm:null};
let scenarioMethods=[];
let pendingScenario=null;
const scenarioValue=(scenario,algorithm)=>scenario==='first_sale'&&algorithm?FIRST_SALE_PREFIX+algorithm:scenario;
function populateScenarioOptions(methods){
 scenarioMethods=methods.filter(m=>m&&m.id&&m.name&&m.scenario==='first_sale');
 const selectNode=fields.scenario, previous=pendingScenario||selectNode.value||'first_sale';
 const ordinary=[...selectNode.options].filter(o=>!o.value.startsWith(FIRST_SALE_PREFIX));
 const group=E('optgroup');group.label='Перший продаж';
 const first=ordinary.find(o=>o.value==='first_sale');if(first)group.append(first);
 for(const m of scenarioMethods){const option=E('option',m.name);option.value=scenarioValue('first_sale',m.id);group.append(option)}
 selectNode.replaceChildren(group,...ordinary.filter(o=>o.value!=='first_sale'));
 if([...selectNode.options].some(o=>o.value===previous)){selectNode.value=previous;pendingScenario=null;}
 else {selectNode.value='first_sale';pendingScenario=previous;}
 selectNode.dispatchEvent(new Event('change'));
}
const values=()=>({
 title:fields.title.value.trim(),product_id:fields.product.value,
 scenario:scenarioSelection(fields.scenario.value).scenario,audience:fields.audience.value,
 interest_product_id:fields.interest.value||null,
 goal:fields.goal.value,channel:fields.channel.value,
 sales_algorithm:scenarioSelection(fields.scenario.value).algorithm,
 sales_offer:scenarioSelection(fields.scenario.value).algorithm?fields.offer.value.trim():''
});
// Modal shell shared by campaign creation and editing.
let modalOverlay=null, modalContent=null;
const ensureModal=()=>{
 if(modalOverlay)return modalOverlay;
 modalOverlay=E('div');modalOverlay.id='crm-campaign-v3-modal';
 modalOverlay.style.cssText='position:fixed;inset:0;z-index:100000;background:rgba(15,23,42,.66);display:none;align-items:center;justify-content:center;padding:20px;box-sizing:border-box';
 const panel=E('div');panel.id='crm-campaign-v3-modal-panel';panel.style.cssText='display:block!important;visibility:visible!important;opacity:1!important;background:#fff!important;color:#0f172a!important;border-radius:14px;width:min(1150px,96vw);max-height:92vh;overflow:auto;padding:20px;box-sizing:border-box;position:relative;z-index:1;flex:0 1 1150px';
 const close=btn('✕ Закрити',()=>closeModal());close.style.cssText='position:sticky;top:0;float:right;z-index:2;background:#fff';
 modalContent=E('div');modalContent.id='crm-campaign-v3-modal-content';
 panel.append(close,modalContent);modalOverlay.append(panel);
 modalOverlay.addEventListener('click',e=>{if(e.target===modalOverlay)closeModal()});
 document.body.append(modalOverlay);
 return modalOverlay;
};
const closeModal=()=>{if(modalOverlay)modalOverlay.style.setProperty('display','none','important');document.body.style.overflow='';if(dashboard){dashboard.hidden=true;dashboard.style.display='none'}if(creationPanel)creationPanel.style.display='block'};
const showModal=()=>{ensureModal();modalContent.replaceChildren();modalContent.append(root);root.hidden=false;root.style.display='block';modalOverlay.style.setProperty('display','flex','important');document.body.style.overflow='hidden';const panel=document.getElementById('crm-campaign-v3-modal-panel');if(panel)panel.scrollTop=0};
const busy=(b)=>{working=b;root.querySelectorAll('button').forEach(x=>{if(x.dataset.action)x.disabled=b})};
// Separate campaign dashboard, opened from the funnel-area campaign registry.
let dashboard=null, registry=null;
const openEditor=async(id)=>{
 const slot=document.getElementById('crm-campaign-registry-slot-v3');
 let feedback=document.getElementById('crm-campaign-editor-feedback-v3');
 if(slot && !feedback){
  feedback=E('p');feedback.id='crm-campaign-editor-feedback-v3';
  feedback.style.cssText='margin:12px 0;color:#334155;font-weight:600';
  slot.append(feedback);
 }
 if(feedback)feedback.textContent='Відкриваю кампанію…';
 try{
   const d=await api('/drafts/'+encodeURIComponent(id));
   // Synchronize the upper campaign form with the selected saved draft.
   if(fields){
    fields.title.value=d.title||'';
    fields.product.value=d.product_id||'';
    const savedScenario=scenarioValue(d.scenario||'first_sale',d.report?.sales_algorithm);
    if([...fields.scenario.options].some(o=>o.value===savedScenario)){fields.scenario.value=savedScenario;pendingScenario=null;}
    else {pendingScenario=savedScenario;fields.scenario.value=d.scenario||'first_sale';}
    fields.offer.value=d.report?.sales_offer||'';
    fields.scenario.dispatchEvent(new Event('change'));
    fields.audience.value=d.audience||'cold';
    fields.goal.value=d.goal||'purchase';
    fields.channel.value=d.channel||'all';
    fields.interest.value=d.interest_product_id||'';
   }
   renderDraft(d);
   showModal();
   if(creationPanel)creationPanel.style.display='none';
   dashboard.hidden=false;
   dashboard.style.display='block';
   if(feedback)feedback.textContent='Відкрито редактор: '+d.title;
   const panel=document.getElementById('crm-campaign-v3-modal-panel');if(panel)panel.scrollTop=0;
 }catch(e){
   if(feedback)feedback.textContent='Помилка відкриття редактора: '+e.message;
   if(status)say('Помилка відкриття редактора: '+e.message);
   console.error('CRM campaign editor V3:',e);
 }
};
const renderDraft=(d)=>{
 current=d;
 if(!dashboard){
  dashboard=E('div');dashboard.id='crm-campaign-editor-dashboard-v3';
  dashboard.style.cssText='display:block;border:1px solid #cbd5e1;background:#fff;border-radius:14px;padding:18px;margin:16px 0';
  dashboard.hidden=true;
  root.append(dashboard);
 }
 if(dashboard._crmAudienceObserver){
  dashboard._crmAudienceObserver.disconnect();
  dashboard._crmAudienceObserver=null;
 }
 dashboard.replaceChildren();
 const header=E('div');header.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap';
 header.append(E('h3','✏️ Редактор кампанії — '+d.title));
 const close=btn('✕ Закрити редактор',()=>closeModal());header.append(close);
 dashboard.append(header,E('p','Статус: '+d.status+' · Продукт: '+d.product_id+' · Тільки чернетка, без автоматичних розсилок'));
 if(d.report?.sales_method){dashboard.append(E('h4',d.report.sales_method.name),E('p',d.report.sales_offer||'Офер не введено'));for(const day of d.report.sales_method.days)dashboard.append(E('p','День '+day.day+' — '+day.title+': '+day.blocks.join(' ')));}
 // crm-v3-persist-audience-v1: the campaign's saved audience, not the local visual canvas.
 const audiencePicker=select([['cold','Тільки холодні'],['warm','Тільки теплі'],['all','Усі контакти CRM — холодні + теплі']]);
 audiencePicker.value=d.audience;
 const audienceBox=E('div');
 audienceBox.style.cssText='margin:12px 0;padding:12px;border:1px solid #a5b4fc;background:#eef2ff;border-radius:10px';
 const channelPicker=select([['all','Instagram + Telegram'],['instagram','Instagram'],['telegram','Telegram']]);
 channelPicker.value=d.channel;
 audienceBox.append(field('🎯 Збережена аудиторія кампанії',audiencePicker),field('Канал кампанії',channelPicker));
 const audienceHint=E('p','Це налаштування записується в CRM лише кнопкою «💾 Зберегти редакцію» нижче. Вибір у візуальній карті не змінює аудиторію кампанії автоматично.');
 audienceHint.style.cssText='font-size:13px;color:#475569;margin:8px 0 0';
 audienceBox.append(audienceHint);
 dashboard.append(audienceBox);
 // crm-canvas-audience-sync-v1: synchronize cold/warm/all across both editors.
 const syncedCanvasSelects=new WeakSet();
 const canvasAudienceSelect=()=>{
  const host=dashboard.querySelector('#crm-campaign-technical-host-v3');
  if(!host)return null;
  for(const label of host.querySelectorAll('label')){
   const heading=label.querySelector('span'),dropdown=label.querySelector('select');
   if(heading&&dropdown&&heading.textContent.trim()==='Аудиторія')return dropdown;
  }
  return null;
 };
 const canvasChannelSelect=()=>{
  const host=dashboard.querySelector('#crm-campaign-technical-host-v3');
  return host ? [...host.querySelectorAll('select')].find(el=>['all','instagram','telegram'].every(v=>[...el.options].some(o=>o.value===v))) : null;
 };
 const syncCanvasChannel=()=>{
  const dropdown=canvasChannelSelect();if(!dropdown)return;
  if(!syncedCanvasSelects.has(dropdown)){
   syncedCanvasSelects.add(dropdown);
   dropdown.addEventListener('change',()=>{channelPicker.value=dropdown.value;});
  }
 };
 channelPicker.addEventListener('change',()=>{const dropdown=canvasChannelSelect();if(dropdown)dropdown.value=channelPicker.value;});
 const syncCanvasAudience=()=>{
  syncCanvasChannel();
  const dropdown=canvasAudienceSelect();
  if(!dropdown)return;
  if(![...dropdown.options].some(option=>option.value==='all')){
   const option=document.createElement('option');
   option.value='all';option.textContent='Усі контакти CRM — холодні + теплі';
   dropdown.insertBefore(option,dropdown.firstChild);
  }
  if(!syncedCanvasSelects.has(dropdown)){
   syncedCanvasSelects.add(dropdown);
   dropdown.addEventListener('change',()=>{
    if(['cold','warm','all'].includes(dropdown.value)){
     audiencePicker.value=dropdown.value;
     audienceHint.textContent='Аудиторію вибрано. Натисни «💾 Зберегти редакцію», щоб записати її в CRM.';
    }
   });
  }
  if(['cold','warm','all'].includes(audiencePicker.value)&&dropdown.value!==audiencePicker.value){
   dropdown.value=audiencePicker.value;

  }
 };
 audiencePicker.addEventListener('change',()=>{
  audienceHint.textContent='Аудиторію вибрано. Натисни «💾 Зберегти редакцію», щоб записати її в CRM.';
  syncCanvasAudience();
 });
 const blocks=[];
 const grid=E('div');grid.style.cssText='display:grid!important;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:12px';
 d.blocks.forEach((block,i)=>{
  const box=E('div');box.style.cssText='border:1px solid #e2e8f0;border-radius:12px;padding:14px;background:#f8fafc';
  const name=E('input');name.value=block.title;
  const text=E('textarea');text.value=block.text;text.rows=8;
  box.append(field('Блок '+(i+1),name),field('Зміст',text));grid.append(box);
  blocks.push({name,text});
 });
 const map=E('div');map.id='crm-campaign-graph-v3';
 map.style.cssText='display:block!important;visibility:visible!important;margin:14px 0;padding:14px;border:1px solid #cbd5e1;border-radius:12px;background:#f8fafc';
 map.append(E('h4','🗺 Карта кампанії — блоки та переходи'));
 map.append(E('p','Карта прив’язана до цієї кампанії. Натисніть блок для редагування тексту. Зміни видно відразу; збережіть їх кнопкою нижче.'));
 const viewport=E('div');viewport.style.cssText='overflow:auto;border:1px solid #dbe3ef;border-radius:12px;background:white';
 const stage=E('div');stage.style.cssText='position:relative;width:830px;height:'+ (Math.ceil(d.blocks.length/3)*155+40)+'px';
 const ns='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(ns,'svg');svg.setAttribute('width','830');svg.setAttribute('height',String(Math.ceil(d.blocks.length/3)*155+40));
 svg.style.cssText='position:absolute;inset:0;pointer-events:none';
 const defs=document.createElementNS(ns,'defs'),marker=document.createElementNS(ns,'marker');
 marker.setAttribute('id','crm-v3-arrow');marker.setAttribute('viewBox','0 0 10 10');marker.setAttribute('refX','9');marker.setAttribute('refY','5');marker.setAttribute('markerWidth','7');marker.setAttribute('markerHeight','7');marker.setAttribute('orient','auto');
 const tri=document.createElementNS(ns,'path');tri.setAttribute('d','M0 0L10 5L0 10Z');tri.setAttribute('fill','#64748b');marker.append(tri);defs.append(marker);svg.append(defs);
 const pos=i=>{const row=Math.floor(i/3),col=row%2===0?i%3:2-i%3;return {x:20+col*270,y:20+row*155}};
 d.blocks.forEach((block,i)=>{
  const p=pos(i),card=E('button');card.type='button';
  card.style.cssText='position:absolute;left:'+p.x+'px;top:'+p.y+'px;width:235px;height:108px;text-align:left;border:2px solid #94a3b8;border-radius:12px;background:#fff;color:#0f172a;padding:10px;overflow:hidden;cursor:pointer;z-index:1';
  const heading=E('strong',(i+1)+'. '+block.title),summary=E('div',String(block.text||'').slice(0,110));
  summary.style.cssText='font-size:12px;color:#475569;margin-top:6px;max-height:55px;overflow:hidden;white-space:pre-wrap';
  card.append(heading,summary);stage.append(card);
  card.onclick=()=>{blocks[i].text.scrollIntoView({block:'center',behavior:'smooth'});blocks[i].text.focus()};
  blocks[i].name.addEventListener('input',()=>heading.textContent=(i+1)+'. '+blocks[i].name.value);
  blocks[i].text.addEventListener('input',()=>summary.textContent=blocks[i].text.value.slice(0,110));
  if(i<d.blocks.length-1){
   const q=pos(i+1),path=document.createElementNS(ns,'path');
   const same=p.y===q.y,forward=q.x>p.x;
   const startX=same?p.x+(forward?235:0):p.x+117;
   const endX=same?q.x+(forward?0:235):q.x+117;
   const startY=same?p.y+54:p.y+108,endY=same?q.y+54:q.y;
   path.setAttribute('d',same?'M'+startX+' '+startY+' L'+endX+' '+endY:'M'+startX+' '+startY+' C'+startX+' '+(startY+38)+' '+endX+' '+(endY-38)+' '+endX+' '+endY);
   path.setAttribute('stroke','#64748b');path.setAttribute('stroke-width','2.5');path.setAttribute('fill','none');path.setAttribute('marker-end','url(#crm-v3-arrow)');svg.append(path);
  }
 });
 stage.prepend(svg);viewport.append(stage);map.append(viewport);
 const tabs=E('div');tabs.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:16px 0';
 const strategyButton=btn('🧭 Стратегія кампанії',()=>switchEditor('strategy'));
 const technicalButton=btn('⚙️ Технічна воронка та медіастудія',()=>switchEditor('technical'));
 tabs.append(strategyButton,technicalButton);
 const strategyView=E('div'),technicalView=E('div');
 strategyView.append(map,grid);
 const techDescription=E('p','Єдиний адаптивний граф кампанії. Стратегія задає продукт, мету й офер; граф задає етапи, AI-цілі та переходи за наміром клієнта. AI Sandbox використовує ті самі збережені вузли й продуктову базу. Це не послідовність обов’язкових реплік. Вкладення поки локальні; LIVE-розсилка потребує окремого погодження.');
 technicalView.append(techDescription);
 const technicalHost=E('div');technicalHost.id='crm-campaign-technical-host-v3';technicalView.append(technicalHost);
 const switchEditor=(which)=>{
   const technical=which==='technical';
   strategyView.style.display=technical?'none':'block';
   technicalView.style.display=technical?'block':'none';
   strategyButton.style.fontWeight=technical?'normal':'bold';
   technicalButton.style.fontWeight=technical?'bold':'normal';
   if(technical){
     if(typeof window.crmCampaignCanvasForDraft==='function'){
       window.crmCampaignCanvasForDraft(d,technicalHost);
     }else{
       techDescription.textContent='Технічний Canvas не завантажився. Перевірте crm-campaign-canvas-v5.js.';
     }
   }
 };
 dashboard.append(tabs,strategyView,technicalView);
 switchEditor('technical');
 syncCanvasAudience();
 const audienceObserver=new MutationObserver(()=>syncCanvasAudience());
 audienceObserver.observe(technicalHost,{childList:true,subtree:true});
 dashboard._crmAudienceObserver=audienceObserver;
 // Authoritative scenario status: do not present a three-step legacy funnel
 // as the executable form of the selected campaign's saved branching graph.
 const scenarioPanel=E('section');scenarioPanel.id='crm-campaign-scenario-overview-v1';
 scenarioPanel.style.cssText='margin:16px 0;padding:14px;border:1px solid #cbd5e1;border-radius:12px;background:#f8fafc;display:grid;gap:8px';
 scenarioPanel.append(E('h4','🧩 Сценарій вибраної кампанії'));
 const scenarioBody=E('div','Завантаження сценарію CRM…');scenarioPanel.append(scenarioBody);
 const refreshScenario=async()=>{
  if(current?.id!==d.id)return;
  try{
   const view=await api('/drafts/'+encodeURIComponent(d.id)+'/scenario-overview');
   if(current?.id!==d.id)return;
   scenarioBody.replaceChildren();
   if(view.graph){
    const details=view.graph;
    scenarioBody.append(E('p','Основний сценарій: збережений граф · '+details.nodes.length+' блоків · '+details.edges.length+' зв’язків.'));
    const state=E('p',view.graph_validation==='valid'
      ?'Граф перевірено. Запуск і автоматична розсилка вимкнені.'
      :'Потрібне виправлення графа: '+(view.graph_issues||[]).join(', '));
    state.style.color=view.graph_validation==='valid'?'#166534':'#b91c1c';
    scenarioBody.append(state);
    const dm=E('div');dm.style.cssText='display:grid;gap:10px;margin:12px 0';
    dm.append(E('h4','Адаптивний сценарій — цілі й переходи збереженого графа'));
    dm.append(E('p','Це ті самі вузли, що у графічному редакторі й AI Sandbox. AI адаптує приклади тексту до змісту діалогу, історії та бази знань. Для зміни цілі відкрийте відповідний вузол і збережіть граф.'));
    const kinds={message:'Повідомлення',question:'Запитання',wait:'Очікування',branch:'Умова / відповідь',end:'Завершення'};
    for(const node of details.nodes){
      const item=E('div');item.style.cssText='border:1px solid #cbd5e1;border-radius:8px;background:#fff;padding:12px';
      item.append(E('strong',(node.title||kinds[node.kind]||node.kind)+' · '+node.id));
      const goal=E('p','Мета AI: '+String(node.goal||node.text||'—'));goal.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font-weight:600';item.append(goal);const copy=E('p','Приклад / умова: '+String(node.text??''));copy.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere';item.append(copy);
      if(node.kind==='wait')item.append(E('small','Очікування: '+(node.response_timeout_seconds||0)+' сек (0 = без ліміту)'));
      if(['message','question'].includes(node.kind))item.append(E('small','Затримка: '+(node.delay_seconds||0)+' сек'));
      const links=details.edges.filter(edge=>edge.from===node.id);
      if(links.length)item.append(E('p','Переходи: '+links.map(edge=>(edge.label||'далі')+' → '+edge.to).join('; ')));
      item.append(btn('Редагувати цей блок',async()=>{switchEditor('technical');if(typeof window.crmCampaignFocusNode==='function')await window.crmCampaignFocusNode(d,technicalHost,node.id);}));
      dm.append(item);
    }
    scenarioBody.append(dm);
   }else{
    scenarioBody.append(E('p','Граф ще не збережено. Відкрийте вкладку «Технічна воронка» та збережіть сценарій.'));
   }
   const legacy=view.legacy_funnels||[];
   if(legacy.length){
    const heading=E('h5','Архівні лінійні воронки — не основний сценарій');scenarioBody.append(heading);
    legacy.forEach(item=>{
     const row=E('p','Воронка #'+item.funnel_id+' · '+item.channel+' · '+item.status+' · '+item.step_count+' кроків · '+(item.outdated_for_saved_graph?'ЗАСТАРІЛА КОПІЯ':'лінійна чернетка'));
     row.style.cssText='font-size:13px;color:#7c2d12;margin:4px 0';scenarioBody.append(row);
    });
   }
   const tasks=view.editorial_publication_tasks||[];
   if(tasks.length){
    const section=E('details');section.append(E('summary','Контент-план — '+tasks.length+' окремих чернеток публікацій (не DM)'));
    tasks.forEach(task=>section.append(E('p','День '+task.day+' · '+task.format+' · '+task.text)));
    scenarioBody.append(section);
   }
  }catch(err){scenarioBody.textContent='Помилка завантаження сценарію: '+err.message}
 };
 dashboard.append(scenarioPanel);
 void refreshScenario();
 dashboard.addEventListener('crm-scenario-graph-saved',()=>{void refreshScenario()});
 const report=E('div');report.style.cssText='display:block!important;margin:18px 0';report.append(E('h4','📊 Звіт AI'));
 for(const [key,label] of [['strategy','Стратегія'],['risks','Ризики'],['next_steps','Наступні кроки']]){
  report.append(E('h5',label),E('p',String(d.report?.[key]||'—')));
 }
 dashboard.append(report);
 const saveFeedback=E('p');
 saveFeedback.setAttribute('role','status');
 saveFeedback.style.cssText='font-weight:600;margin:8px 0;color:#334155';
 let saveTimer, saving=false, revision=0, persisted=0;
 const indicator=E('p','Автозбереження увімкнено');
 indicator.style.cssText='position:sticky;top:0;z-index:5;background:#fff;padding:8px;font-weight:600';
 dashboard.prepend(indicator);
 const schedule=()=>{revision++;indicator.textContent='Незбережені зміни…';clearTimeout(saveTimer);saveTimer=setTimeout(()=>save.click(),1000);};
 const save=btn('💾 Зберегти редакцію',async()=>{
  if(saving||!indicator.isConnected||current?.id!==d.id)return;
  clearTimeout(saveTimer);saving=true;const savingRevision=revision;save.disabled=true;
  indicator.textContent='Збереження…';
  saveFeedback.textContent='Зберігаємо налаштування в CRM…';
  try{
   const requestedAudience=audiencePicker.value;
   const requestedChannel=canvasChannelSelect()?.value||channelPicker.value;
   const fresh=await api('/drafts/'+encodeURIComponent(current.id));
   if(JSON.stringify(fresh.blocks)!==JSON.stringify(current.blocks))throw Error("draft_changed_reload");
   const updated=await api('/drafts/'+encodeURIComponent(current.id)+'/blocks',{
    blocks:blocks.map(x=>({title:x.name.value,text:x.text.value})),
    audience:requestedAudience,
    channel:requestedChannel,
    expected_updated_at:fresh.updated_at
   });
   if(updated.audience!==requestedAudience)throw Error('server_returned_different_audience');
   const verified=await api('/drafts/'+encodeURIComponent(updated.id));
   if(verified.channel!==requestedChannel)throw Error("channel_not_persisted");
   if(verified.audience!==requestedAudience)throw Error('audience_not_persisted_reload_required');
   if(fields)fields.audience.value=verified.audience;
   current=verified;persisted=savingRevision;
   const message='✓ Редакцію збережено. Поточна аудиторія: '+verified.audience+' · Канал: '+verified.channel+'.';
   say(message);
   const liveFeedback=dashboard.querySelector('[data-campaign-save-feedback="1"]');
   if(liveFeedback)liveFeedback.textContent=message;
   indicator.textContent=revision===persisted?'✓ Усі зміни збережено':'Незбережені зміни…';
  }catch(e){
   const message='Помилка збереження: '+e.message;
   saveFeedback.textContent=message;
   indicator.textContent=message;
   say(message);
  }finally{saving=false;save.disabled=false;if(revision>savingRevision){clearTimeout(saveTimer);saveTimer=setTimeout(()=>save.click(),1000);}}
 });
 for(const el of [audiencePicker,channelPicker,...blocks.flatMap(x=>[x.name,x.text])]){el.addEventListener('input',schedule);el.addEventListener('change',schedule);}
 dashboard.addEventListener('change',e=>{if(e.target===canvasChannelSelect()||e.target===canvasAudienceSelect())schedule();},{signal:(()=>{if(dashboard._autosaveAbort)dashboard._autosaveAbort.abort();dashboard._autosaveAbort=new AbortController();return dashboard._autosaveAbort.signal;})()});
 saveFeedback.dataset.campaignSaveFeedback='1';
 save.dataset.action='1';dashboard.append(save,saveFeedback);
 const remove=btn('🗑️ Видалити кампанію',async()=>{
  if(working)return;
  if(!confirm('Безповоротно видалити чернетку «'+d.title+'»? Цю дію неможливо скасувати.'))return;
  working=true;remove.disabled=true;
  try{
   await api('/drafts/'+encodeURIComponent(d.id),undefined,'DELETE');
   dashboard.hidden=true;dashboard.style.display='none';current=null;
   if(status)say('Кампанію видалено: '+d.title);
   await refresh();
  }catch(e){alert('Помилка видалення: '+e.message)}
  finally{working=false;remove.disabled=false}
 });
 remove.style.cssText='margin-left:10px;color:#b91c1c';
 dashboard.append(remove);
 dashboard.hidden=false;
 dashboard.style.display='block';
};
const refresh=async()=>{
 const slot=document.getElementById('crm-campaign-registry-slot-v3');
 if(slot)slot.replaceChildren(E('h4','✨ Створені AI-кампанії'),E('p','Завантаження збережених кампаній…'));
 let d;
 try {d=await api('/drafts')}
 catch(e){
   if(slot)slot.replaceChildren(E('h4','✨ Створені AI-кампанії'),E('p','Не вдалося отримати кампанії з CRM API: '+e.message));
   throw e;
 }
 if(!registry){
  registry=E('section');registry.id='crm-campaign-registry-v3';
  registry.style.cssText='background:#fafafa;border:1px solid #e2e8f0;border-radius:14px;padding:14px;margin:12px 0';
 }
 registry.replaceChildren();
 registry.append(E('h4','✨ Створені AI-кампанії'));
 const table=E('table');table.style.cssText='width:100%;border-collapse:collapse';
 const tr=E('tr');['Назва','Продукт','Сценарій','Аудиторія','Статус','Дії'].forEach(t=>{
  const th=E('th',t);th.style.cssText='text-align:left;border-bottom:1px solid #ddd;padding:9px';tr.append(th)
 });table.append(tr);
 if(!d.items.length){
  const empty=E('tr');const td=E('td','Поки немає AI-кампаній. Створіть першу у формі вище.');
  td.colSpan=6;td.style.padding='12px';empty.append(td);table.append(empty);
 }
 d.items.forEach(item=>{
  const tr=E('tr');
  [item.title,item.product_id,item.scenario,
    ({all:'Холодні + теплі',cold:'Холодні',warm:'Теплі'}[item.audience]||item.audience),
    item.status].forEach(value=>{
   const td=E('td',value);td.style.cssText='border-bottom:1px solid #eee;padding:9px';tr.append(td)
  });
  const action=E('td');action.style.padding='9px';
  action.append(btn('✏️ Редактор кампанії',()=>openEditor(item.id)));tr.append(action);table.append(tr);
 });
 registry.append(table);
 // Show inside the funnel constructor, not as a separate floating panel.
 const currentSlot=document.getElementById('crm-campaign-registry-slot-v3');
 if(currentSlot){
  // Do not replace the entire slot: keep editor feedback and other controls.
  currentSlot.querySelector('#crm-campaign-registry-v3')?.remove();
  currentSlot.prepend(registry);
 }else root.append(registry);
};
const init=()=>{
 if(root)return root;
 root=E('section');root.id='crm-universal-campaign-wizard-v3';
 root.style.cssText='background:white;border:1px solid #cbd5e1;border-radius:14px;padding:18px;margin:12px 0';
 creationPanel=E('div');creationPanel.id='crm-campaign-create-panel-v3';root.append(creationPanel);
 creationPanel.append(E('h3','✨ AI-конструктор маркетингових кампаній'));
 creationPanel.append(E('p','Спочатку заповніть параметри нижче. Потім натисніть «Розробити AI-кампанію» під формою. Подарунок або бонус визначається в офері; окремий продуктовий кошик поки не підключено. Автоматичних розсилок немає.'));
 fields=form();fields.title.value='Хорар — 5 питань · Перший продаж';
 fields.audience.value='cold';
 const grid=E('div');grid.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px';
 [['Назва кампанії','title'],['Цільовий продукт','product'],['Сценарій','scenario'],
  ['Аудиторія','audience'],['Група за інтересом','interest'],['Мета','goal'],['Канали','channel']]
  .forEach(([name,key])=>grid.append(field(name,fields[key])));
 const offerField=field('Офер і бонус (затверджені умови)',fields.offer);fields.offer.rows=3;
 const syncAlgorithm=()=>{offerField.hidden=!scenarioSelection(fields.scenario.value).algorithm;offerField.style.display=offerField.hidden?'none':'grid';};
 fields.scenario.addEventListener('change',e=>{if(e.isTrusted)pendingScenario=null;syncAlgorithm();});grid.append(offerField);syncAlgorithm();
 creationPanel.append(grid);
 status=E('p','Завантаження продуктів CRM…');status.style.cssText='color:#475569';
 const actions=E('div');actions.style.cssText='display:flex;flex-wrap:wrap;gap:8px;margin:12px 0';
 const preview=btn('👥 Перевірити аудиторію',async()=>{
   if(working)return;busy(true);try{const p=await api('/preview',values());
    say('Підтверджених збігів: '+p.audience_count+'. '+p.note)}
   catch(e){say('Помилка: '+e.message)}finally{busy(false)}
 });preview.dataset.action='1';
 const generate=btn('✨ Розробити AI-кампанію',async()=>{
   if(working)return;
   if(!fields.title.value.trim()){say('Введіть назву кампанії.');return}
   if(!confirm('Запустити AI-генерацію чернетки? Розсилок не буде.'))return;
   busy(true);say('AI створює стратегію…');
   try{const d=await api('/generate',values());say('AI-кампанію створено та збережено як чернетку.');
     await refresh();await openEditor(d.id)}
   catch(e){say('Помилка генерації: '+e.message)}finally{busy(false)}
 });generate.dataset.action='1';
 const list=btn('📋 Перелік кампаній',async()=>{try{await refresh();say('Чернетки завантажено.')}catch(e){say(e.message)}});list.dataset.action='1';
 actions.append(preview,generate,list);creationPanel.append(actions,status);
 results=E('div');drafts=E('div');creationPanel.append(results);
 ensureModal();modalContent.append(root);
 api('/options').then(o=>{
   populateScenarioOptions(Array.isArray(o.sales_algorithms)?o.sales_algorithms:[]);
   fields.product.replaceChildren(...o.products.map(p=>{const n=E('option',p.name);n.value=p.id;return n}));
   fields.interest.append(...o.interest_groups.map(p=>{const n=E('option',p.name);n.value=p.id;return n}));
   const horary=o.products.find(p=>/хорар/i.test(p.name)&&/5/.test(p.name));
   if(horary)fields.product.value=horary.id;
   say('Доступно продуктів: '+o.products.length+'. '+(scenarioMethods.length?'Готово до розробки кампанії.':'API не повернув підсценарії першого продажу (sales_algorithms). Перевірте версію сервера.'));
   refresh().catch(e=>say('Чернетки: '+e.message));
 }).catch(e=>say('Помилка завантаження продуктів: '+e.message));
 return root;
};
window.crmCampaignV3OpenEditor=async(id)=>{init();await openEditor(id)};
window.crmCampaignRegistryV3Refresh=()=>refresh().catch(e=>console.warn('CRM V3 registry:',e.message));
window.crmUniversalCampaignWizardV3Open=(preset)=>{
 const panel=init();panel.hidden=false;panel.style.display='block';showModal();if(creationPanel)creationPanel.style.display='block';if(dashboard){dashboard.hidden=true;dashboard.style.display='none'};
 if(preset==='bv_gift'){pendingScenario=null;fields.scenario.value='cross_sell';fields.scenario.dispatchEvent(new Event('change'));fields.audience.value='warm';
  fields.goal.value='purchase';fields.interest.value='bv_session';fields.title.value='BV → подарунок';
  say('Шаблон BV → подарунок: виберіть цільовий продукт із каталогу CRM.')}
 const panelEl=document.getElementById('crm-campaign-v3-modal-panel');if(panelEl)panelEl.scrollTop=0;
};
// Mount the registry on page load; it must not depend on opening the wizard.
const autoMount=()=>{};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',autoMount);
else autoMount();
})();
