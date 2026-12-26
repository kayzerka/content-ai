/* crm-campaign-canvas-v5: local draft-only visual editor; no API, no outbound */
(()=>{'use strict';
const $=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e};
const style=(e,s)=>{e.style.cssText=s;return e};
let kinds=[['message','✉️ Повідомлення'],['question','❓ Запитання'],['branch','🔀 Умова / відповідь'],['wait','⏳ Очікування'],['end','🏁 Завершення']];
const defaults={presentation:'Надсилаю вам презентацію. Ознайомтеся, будь ласка.',message:'Вітаю! Тут текст повідомлення.',question:'Яке питання поставити клієнту?',branch:'Відповідь клієнта: A / B / інше',wait:'Очікування відповіді (без автоматичних дій)',approval:'Погодити наступний крок',end:'Завершити сценарій'};
const makeNode=(id,kind,x,y)=>({id,kind,x,y,text:defaults[kind]||"",attachment:'',branchA:'A / позитивна',branchB:'B / негативна',...(kind==='presentation'?{config:{presentation_mode:'pdf'}}:{})});
const rootId='crm-campaign-canvas-v5';
let blockMeta=new Map();
let graphResources=null;
let graphResourceError='';
let graphEntry=null, channelEntries=null, testChannel='telegram';
const entryFields=()=>channelEntries?{entries:channelEntries}:{start:effectiveEntry()};
const effectiveEntry=()=>nodes.some(n=>n.id===graphEntry)?graphEntry:(nodes.some(n=>n.id==='campaign_0')?'campaign_0':nodes[0]?.id);
const allocateId=()=>{let id;do{id='n'+next++;}while(nodes.some(n=>n.id===id));return id};let next=1;let nodes=[makeNode('n1','message',40,50),makeNode('n2','question',350,50),makeNode('n3','branch',660,50)];let edges=[{from:'n1',to:'n2',label:'далі'},{from:'n2',to:'n3',label:'відповідь'}];next=4;
let chosen='n1',connecting='',dirty=false;let canvas,svg,editor,status,flowTitle,segment,channel,product,attachment,edgeLabel,connectTo,table;
let canvasZoom=1; // crm-canvas-navigation-v8: visual scale, node positions remain unscaled
// API-created graphs need not contain editor coordinates or text on logic nodes.
const ccPositionOK=v=>Number.isFinite(v)&&v>=0&&v<=20000;
const ccNormalizeNodes=raw=>{
 const occupied=raw.filter(n=>ccPositionOK(n.x)&&ccPositionOK(n.y)).map(n=>({x:n.x,y:n.y}));
 let slot=0;
 return raw.map(n=>{
  const result={...n,text:typeof n.text==='string'?n.text:String(n.text??'')};
  if(ccPositionOK(n.x)&&ccPositionOK(n.y))return result;
  let x,y;
  do{x=40+(slot%5)*300;y=50+Math.floor(slot/5)*190;slot++;}
  while(occupied.some(p=>Math.abs(p.x-x)<250&&Math.abs(p.y-y)<150));
  occupied.push({x,y});return {...result,x,y};
 });
};
let ccCanvasBounds=null,ccCanvasWidth=1800,ccCanvasHeight=1100;
const ccSafeZoom=v=>Number.isFinite(v)?Math.max(0.1,Math.min(2.5,v)):1;
const ccSyncCanvasBounds=()=>{
 if(!ccCanvasBounds||!canvas||!svg)return;
 canvasZoom=ccSafeZoom(canvasZoom);
 ccCanvasWidth=Math.max(1800,...nodes.map(n=>n.x+260));
 ccCanvasHeight=Math.max(1100,...nodes.map(n=>n.y+200));
 canvas.style.width=ccCanvasWidth+'px';canvas.style.height=ccCanvasHeight+'px';
 svg.setAttribute('width',String(ccCanvasWidth));svg.setAttribute('height',String(ccCanvasHeight));
 canvas.style.transform='scale('+canvasZoom+')';
 ccCanvasBounds.style.width=(ccCanvasWidth*canvasZoom)+'px';ccCanvasBounds.style.height=(ccCanvasHeight*canvasZoom)+'px';
};

// CRM_CAMPAIGN_COHORT_BRIDGE_V7: V18 saved groups -> draft audience, no sending.
let ccGroups=[],ccGroupsReady=false,ccGroupsError='',ccAudienceNote=null,ccImportedCohort=null;
const ccGroupId=g=>JSON.stringify([String(g.lifecycle),String(g.category),String(g.key)]);
const ccGroupMembers=g=>Array.isArray(g.members)?g.members:[];
const ccMemberId=m=>m.contact_id??m.id??null;
const ccGroupByValue=v=>ccGroups.find(g=>'group:'+ccGroupId(g)===v);
const ccAudienceSnapshot=()=>{
 const g=ccGroupByValue(segment.value);
 if(!g)return {type:'lifecycle',lifecycle:segment.value,contact_ids:[],count:null,source:'crm-contacts',snapshot:false};
 const ids=[...new Set(ccGroupMembers(g).map(ccMemberId).filter(x=>x!==null&&x!==undefined&&String(x)!=='').map(String))];
 return {type:'interest_group',lifecycle:g.lifecycle,category:g.category,key:g.key,label:g.label,contact_ids:ids,count:ids.length,source:'crm-interest-groups-v18',snapshot:true,approval_required:true};
};
const ccAudienceMessage=()=>{
 if(!ccAudienceNote||!segment)return;
 const g=ccGroupByValue(segment.value);
 if(ccGroupsError){ccAudienceNote.textContent='⚠ Не вдалося завантажити групи: '+ccGroupsError+' · Перевірте сесію та оновіть.';return;}
 if(g){const ids=ccAudienceSnapshot().contact_ids;ccAudienceNote.textContent='Група: '+g.label+' · '+ids.length+' контактів · '+g.category+' · '+g.lifecycle+' · знімок складу потрапить у JSON (без надсилання).';return;}
 if(ccImportedCohort){ccAudienceNote.textContent='⚠ Імпортована група не знайдена в актуальних даних CRM. Оберіть аудиторію повторно.';return;}
 ccAudienceNote.textContent=ccGroupsReady?(segment.value==='all'?'Усі контакти CRM — холодні та теплі':'Усі '+(segment.value==='warm'?'теплі':'холодні')+' контакти')+' · кількість визначатиметься при майбутньому запуску. Розсилка вимкнена.':'Завантаження груп CRM…';
};
const ccSetGroupOptions=()=>{
 if(!segment)return;
 const prev=segment.value;
 segment.replaceChildren();
 const both=$('option','Усі контакти CRM — холодні + теплі');
  both.value='all';
  segment.append(both);
  for(const [life,title] of [['cold','ХОЛОДНІ — загальна аудиторія'],['warm','ТЕПЛІ — загальна аудиторія']]){
  const section=$('optgroup');section.label=title;
  const all=$('option',life==='cold'?'Усі холодні':'Усі теплі');all.value=life;section.append(all);
  const sorted=ccGroups.filter(g=>g.lifecycle===life&&Array.isArray(g.members)&&g.members.length).sort((a,b)=>String(a.label).localeCompare(String(b.label),'uk'));
  for(const g of sorted){const o=$('option','↳ '+g.label+' ['+g.category+'] ('+ccGroupMembers(g).length+')');o.value='group:'+ccGroupId(g);section.append(o)}
  segment.append(section);
 }
 if(ccImportedCohort){const g=ccGroups.find(x=>String(x.lifecycle)===String(ccImportedCohort.lifecycle)&&String(x.category)===String(ccImportedCohort.category)&&String(x.key)===String(ccImportedCohort.key));if(g){segment.value='group:'+ccGroupId(g);ccImportedCohort=null}else segment.value=ccImportedCohort.lifecycle==='warm'?'warm':'cold'}
 else if([...segment.querySelectorAll('option')].some(o=>o.value===prev))segment.value=prev;
 else segment.value='cold';
 ccAudienceMessage();
};
const ccFetchJson=async (path,method="GET",body)=>{
 const request=()=>fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{'X-CRM-Local-Session':'1','Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
 let r=await request();
 if(r.status===401){const s=await fetch('/api/crm/local-session',{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}});if(!s.ok)throw Error('CRM session HTTP '+s.status);r=await request()}
 if(!r.ok)throw Error('HTTP '+r.status+' '+path);
 return r.json();
};
let ccTriggerTimer;
const ccTriggerEditor=async(draft,host)=>{
 if(!host)return;
 clearTimeout(ccTriggerTimer);host.replaceChildren($('h4','Тригер запуску воронки'));
 const base='/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(draft.id)+'/instagram-trigger';
 const notice=$('p','Завантаження налаштувань…');host.append(notice);
 try{
  const data=await ccFetchJson(base);const rows=data.mappings||[];
  const mapping=select(rows.map(r=>[r.campaign_id,r.campaign_id]),rows[0]?.campaign_id||'',()=>render());
  const campaign=input(rows[0]?.campaign_id||'',()=>{});
  host.append(field('Пов’язаний контент-план (campaign ID)',campaign));
  if(rows.length>1)host.append(field('Наявні зв’язки',mapping));
  const form=$('div');form.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px';host.append(form);
  const log=$('pre');log.style.cssText='max-height:300px;overflow:auto;white-space:pre-wrap';
  const render=()=>{
   form.replaceChildren();const row=rows.find(r=>r.campaign_id===mapping.value)||rows[0];const cfg=row?.trigger||{};
   if(row)campaign.value=row.campaign_id;
   const kind=select([['post_comment','Коментар під дописом'],['reels_comment','Коментар під Reels'],['story_reaction','Реакція на Stories'],['story_reply','Відповідь на Stories'],['direct','Вхідне повідомлення Direct'],['manual','Ручний запуск']],cfg.kind||'manual',()=>{});
   const account=input(cfg.account_id||'',()=>{}),media=input((cfg.media_ids||[]).join(', '),()=>{}),publications=input((cfg.publication_ids||[]).join(', '),()=>{}),keywords=input(cfg.keywords||row?.keyword||'',()=>{});
   form.append(field('Тип тригера',kind),field('Instagram account ID',account),field('Media ID / дозволений набір (через кому)',media),field('Публікації: ID через кому',publications),field('Ключові слова та фрази (через кому)',keywords));
   const check=(label,value,disabled=false)=>{const el=$('input');el.type='checkbox';el.checked=value;el.disabled=disabled;form.append(field(label,el));return el};
   const enabled=check('Тригер увімкнено',cfg.enabled===true),register=check('Автоматична реєстрація заявки',cfg.auto_register!==false),prepare=check('Автоматична підготовка першого повідомлення',cfg.auto_prepare===true);check('Погодження в Telegram (обов’язкове)',true,true);
   const split=el=>el.value.split(',').map(s=>s.trim()).filter(Boolean);
   form.append(btn('Зберегти тригер',async()=>{try{await ccFetchJson(base,'PUT',{campaign_id:campaign.value.trim(),trigger:{kind:kind.value,account_id:account.value.trim(),media_ids:split(media),publication_ids:split(publications),keywords:keywords.value,enabled:enabled.checked,auto_register:register.checked,auto_prepare:prepare.checked,telegram_approval:true}});notice.textContent='Тригер збережено на сервері.'}catch(e){notice.textContent='Не збережено: '+e.message}}));
  };render();notice.textContent='Налаштування з funnel-mapping. Першу відправку має погодити адміністратор.';
  const refresh=async()=>{try{const d=await ccFetchJson(base+'/events');if(!host.isConnected)return;log.textContent='Остання успішна синхронізація: '+(d.last_success||'ще немає')+'\n'+d.journal.map(r=>r.at+' '+r.stage+' '+r.event_id+' '+r.reason).join('\n')+'\nЧерга (необроблені / помилки / повтори):\n'+JSON.stringify(d.queue,null,2)+'\nНормалізовані події:\n'+JSON.stringify(d.normalized,null,2)}catch(e){log.textContent=e.message}finally{if(host.isConnected)ccTriggerTimer=setTimeout(refresh,10000)}};
  host.append(btn('Завантажити наступні 100 подій архіву Render',async()=>{try{const cursor=Number(host.dataset.archiveCursor||0);const d=await ccFetchJson(base+'/archive?after_id='+cursor,'POST');host.dataset.archiveCursor=String(d.after_id);notice.textContent='Архів: '+d.processed+' подій. '+(d.has_more?'Є наступна сторінка.':'Синхронізацію завершено.');clearTimeout(ccTriggerTimer);await refresh()}catch(e){notice.textContent=e.message}}));
  host.append(btn('Безпечно повторити обробку збережених webhook',async()=>{try{await ccFetchJson(base+'/replay','POST');notice.textContent='Повторна обробка завершена. Claims відправок збережені.';clearTimeout(ccTriggerTimer);await refresh()}catch(e){notice.textContent=e.message}}),$('h4','Журнал обробки подій'),log);await refresh();
 }catch(e){notice.textContent='Помилка завантаження тригера: '+e.message}
};
const ccFetchGroups=async()=>{
 if(!segment)return;
 ccGroupsError='';ccGroupsReady=false;ccAudienceMessage();
 try{
  const data=await ccFetchJson('/api/crm/interest-groups/v18');
  if(!Array.isArray(data.groups))throw Error('API groups missing');
  // An explicit absence-of-profile signal is not equivalent to NO_EVIDENCE.
  // Include only cold contacts with an affirmative no-profile conclusion.
  const ai=await ccFetchJson('/api/crm/bulk-ai-results');
  if(!Array.isArray(ai.items))throw Error('AI results missing');
  const noProfile=new Map();
  for(const r of ai.items){
   if(String(r.lifecycle)!=='cold'||!r.contact_id)continue;
   let result={};try{result=typeof r.result_json==='string'?JSON.parse(r.result_json):r.result_json||{}}catch(_){continue}
   const analysis=result.analysis||{};
   const summary=String(analysis.summary||'');
   if(!/Профільного інтересу до послуг не виявлено/i.test(summary))continue;
   const id=String(r.contact_id);
   const old=noProfile.get(id);
   if(!old||String(r.created_at||'')>String(old.created_at||''))noProfile.set(id,{contact_id:id,display_name:r.display_name||id,evidence:[{source:'explicit_ai_no_profile',reference:r.channel||''}],created_at:r.created_at});
  }
  // CRM_GROUPS_V19_PROFILE_AUDIENCES: block arbitrary text/membership groups.
  const allowed=new Set(['confirmed_product','product_marker']);
  ccGroups=data.groups.filter(g=>['cold','warm'].includes(g.lifecycle)&&allowed.has(g.category)&&Array.isArray(g.members));
  // Explicit negative AI findings are only for cold contacts, never warm.
  const profileCold=new Set(ccGroups.filter(g=>g.lifecycle==='cold').flatMap(g=>ccGroupMembers(g).map(ccMemberId).map(String)));
  for(const id of profileCold)noProfile.delete(id);
  // Cold contacts with no established product signal are a separate review cohort.
  // This category is not a claim that AI has explicitly ruled out interest.
  const cold=await ccFetchJson('/api/crm/contacts?lifecycle=cold');
  if(!Array.isArray(cold.items))throw Error('Cold contacts missing');
  const unknown=cold.items.filter(c=>c.id!=null&&!profileCold.has(String(c.id))&&!noProfile.has(String(c.id))).map(c=>({contact_id:String(c.id),display_name:String(c.display_name||c.id),evidence:[{source:'crm_contacts',reference:'no_verified_product_signal'}]}));
  if(unknown.length)ccGroups.push({lifecycle:'cold',category:'interest_unknown',key:'interest_unknown',label:'Інтерес не визначено (потребує перевірки)',members:unknown,count:unknown.length});
  if(noProfile.size){ccGroups.push({lifecycle:'cold',category:'explicit_no_profile',key:'explicit_no_profile',label:'Профільного інтересу не виявлено (AI-висновок)',members:[...noProfile.values()],count:noProfile.size})}
  ccGroupsReady=true;ccSetGroupOptions();
 }catch(e){ccGroupsError=String(e.message||e);ccGroupsReady=false;ccAudienceMessage()}
};
const ccApplyCohortEvent=payload=>{
 if(!payload||!['cold','warm'].includes(payload.audience))return;
 const g=ccGroups.find(x=>String(x.lifecycle)===String(payload.audience)&&String(x.category)===String(payload.category)&&String(x.key)===String(payload.interest_key));
 if(g){segment.value='group:'+ccGroupId(g);ccImportedCohort=null;ccAudienceMessage();dirty=true}
 else {ccImportedCohort={lifecycle:payload.audience,category:payload.category,key:payload.interest_key};ccSetGroupOptions();void ccFetchGroups()}
 if(payload.target_product&&payload.target_product.name&&product){product.value=String(payload.target_product.name).slice(0,150);dirty=true}
};
window.addEventListener('crm-interest-cohort-v18',e=>ccApplyCohortEvent(e.detail));

const notify=t=>{status.textContent=t};

// crm-content-studio-v9: media files stay only in browser memory; JSON exports metadata, not file bytes.
const ccMedia=new Map();
const ccBrand={name:'Мій бренд',primary:'#762b55',secondary:'#253f73',font:'Arial, sans-serif',tone:'Теплий, професійний',subtitle:'Білий текст на темній підкладці'};
const ccMediaMax=150*1024*1024;
const ccPickMedia=(node,callback)=>{
 const inp=$('input');inp.type='file';inp.accept='image/*,video/*,.pdf,.txt,.doc,.docx';
 inp.addEventListener('change',()=>{
  const file=inp.files&&inp.files[0];if(!file)return;
  if(file.size>ccMediaMax){alert('Файл більший за 150 МБ. Не завантажено.');return}
  const old=ccMedia.get(node.id);if(old)URL.revokeObjectURL(old.url);
  const url=URL.createObjectURL(file);
  ccMedia.set(node.id,{file,url});node.attachment=file.name;dirty=true;draw();callback&&callback();
  notify('Файл додано лише в пам’ять браузера. Для постійного збереження потрібне серверне сховище.');
 });inp.click();
};

// crm-video-editor-v11 — original UI; manual timeline and brand preview, no automatic AI/video render.
const ccVideoEditor=(node)=>{
 const overlay=style($('div'),'position:fixed;inset:0;z-index:100001;background:#0f172add;display:flex;align-items:center;justify-content:center;padding:14px');
 const dialog=style($('div'),'width:min(1100px,98vw);max-height:95vh;overflow:auto;background:white;color:#172033;border-radius:16px;padding:20px;box-shadow:0 18px 65px #0006');
 dialog.style.setProperty('display','block','important');
 dialog.style.setProperty('visibility','visible','important');
 dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');dialog.setAttribute('aria-label','Відеоредактор');
 const close=()=>{document.removeEventListener('keydown',esc);overlay.remove()};const esc=e=>{if(e.key==='Escape')close()};
 document.addEventListener('keydown',esc);overlay.addEventListener('click',e=>{if(e.target===overlay)close()});
 const header=style($('div'),'display:flex;justify-content:space-between;align-items:center;gap:8px');header.append($('h2','🎬 Відеоредактор · '+node.id),btn('✕ Закрити',close));dialog.append(header);
 dialog.append(style($('p','Оригінальний локальний редактор: перегляд, ручне визначення хуків, точки обрізання, брендований макет і монтажний план JSON. Автоматичний AI-аналіз та MP4-рендер ще не підключені.'),'font-size:13px;color:#64748b'));
 const media=ccMedia.get(node.id);let active=media&&media.file.type.startsWith('video/')?media:null;
 const top=style($('div'),'display:flex;gap:9px;flex-wrap:wrap;margin:12px 0');
 const info=$('span',active?'Відео: '+active.file.name:'Відео не вибране');info.style.cssText='font-size:12px;color:#475569;align-self:center';
 const video=$('video');video.controls=true;video.preload='metadata';video.playsInline=true;video.style.cssText='width:100%;max-height:390px;background:#111827;border-radius:10px';if(active)video.src=active.url;
 const upload=btn('📁 Вибрати відео',()=>{
  const inp=$('input');inp.type='file';inp.accept='video/*';inp.addEventListener('change',()=>{const f=inp.files&&inp.files[0];if(!f)return;
   if(!f.type.startsWith('video/')){alert('Оберіть відеофайл');return}if(f.size>ccMediaMax){alert('Ліміт локального файлу: 150 МБ');return}
   const old=ccMedia.get(node.id);if(old)URL.revokeObjectURL(old.url);active={file:f,url:URL.createObjectURL(f)};ccMedia.set(node.id,active);node.attachment=f.name;dirty=true;video.src=active.url;info.textContent='Відео: '+f.name;draw();renderEditor();
  });inp.click();
 });top.append(upload,info);dialog.append(top);
 const layout=style($('div'),'display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px');
 const left=$('div');const right=$('div');left.append(video);
 const time=style($('div'),'font-size:12px;color:#475569;margin:8px 0');left.append(time);
 const timeFmt=t=>{t=Math.max(0,Number(t)||0);return Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')};
 const maxTime=()=>Number.isFinite(video.duration)?video.duration:0;
 const from=$('input');from.type='number';from.min='0';from.step='0.1';from.value='0';from.style.cssText='width:100%;padding:7px;box-sizing:border-box';
 const to=$('input');to.type='number';to.min='0';to.step='0.1';to.value='0';to.style.cssText=from.style.cssText;
 const segments=[];const list=$('div');list.style.cssText='display:grid;gap:7px;margin-top:8px';
 const caption=$('input');caption.placeholder='Заголовок / хук для фрагмента';caption.style.cssText='width:100%;padding:9px;box-sizing:border-box';
 const subtitle=$('input');subtitle.placeholder='Титр / підпис';subtitle.style.cssText=caption.style.cssText;
 const color=$('input');color.type='color';color.value=/^#[0-9a-fA-F]{6}$/.test(ccBrand.primary)?ccBrand.primary:'#762b55';
 const label=$('div');label.style.cssText='padding:12px;border-radius:9px;color:white;margin-top:10px;font-weight:bold;min-height:42px';
 const updateLabel=()=>{label.textContent=caption.value||'Тут буде ваш заголовок';label.style.background=color.value};
 caption.addEventListener('input',updateLabel);color.addEventListener('input',updateLabel);updateLabel();
 const refresh=()=>{list.replaceChildren();segments.forEach((seg,i)=>{
  const line=style($('div'),'border:1px solid #cbd5e1;border-radius:8px;padding:9px;display:flex;align-items:center;gap:8px;flex-wrap:wrap');
  const name=$('span',(i+1)+'. '+timeFmt(seg.start)+'–'+timeFmt(seg.end)+' · '+(seg.hook||'без заголовка'));name.style.flex='1';
  line.append(name,btn('▶ Перегляд',()=>{video.currentTime=seg.start;video.play().catch(()=>{})}),btn('✕',()=>{segments.splice(i,1);refresh()}));list.append(line);
 });};
 video.addEventListener('loadedmetadata',()=>{to.value=maxTime().toFixed(1);time.textContent='Тривалість: '+timeFmt(maxTime())+' · Поточна позиція: 0:00'});
 video.addEventListener('timeupdate',()=>{time.textContent='Тривалість: '+timeFmt(maxTime())+' · Поточна позиція: '+timeFmt(video.currentTime)});
 const cutActions=style($('div'),'display:flex;gap:7px;flex-wrap:wrap;margin:9px 0');
 cutActions.append(btn('⟵ Початок = курсор',()=>from.value=video.currentTime.toFixed(1)),btn('Кінець = курсор ⟶',()=>to.value=video.currentTime.toFixed(1)));
 left.append(cutActions);
 const pair=style($('div'),'display:grid;grid-template-columns:1fr 1fr;gap:8px');pair.append(field('Початок, сек',from),field('Кінець, сек',to));left.append(pair);
 left.append(btn('✂️ Додати фрагмент',()=>{const a=Number(from.value),b=Number(to.value),duration=maxTime();
  if(!duration||!Number.isFinite(a)||!Number.isFinite(b)||a<0||b<=a||b>duration+0.05){alert('Перевір початок і кінець фрагмента в межах тривалості відео');return}
  segments.push({start:a,end:b,hook:caption.value.trim(),subtitle:subtitle.value.trim()});refresh();}));
 left.append($('h4','Фрагменти монтажу'),list);
 right.append($('h4','Фірмове оформлення'));
 right.append(field('Хук / заголовок',caption),field('Текст титрів',subtitle),field('Основний колір',color),label);
 const aspect=$('select');[['9:16','Вертикальне 9:16 (Reels/Stories)'],['1:1','Квадратне 1:1'],['16:9','Горизонтальне 16:9']].forEach(([v,t])=>{const o=$('option',t);o.value=v;aspect.append(o)});
 right.append(field('Формат майбутнього експорту',aspect));
 const plan=()=>({format:'crm-video-edit-plan-v1',node_id:node.id,source_filename:active?.file.name||null,source_embedded:false,aspect_ratio:aspect.value,brand:{name:ccBrand.name,primary:color.value,secondary:ccBrand.secondary,subtitle_style:ccBrand.subtitle},segments:segments.map(x=>({...x})),rendered:false,ai_analyzed:false});
 right.append(style($('p','Титри тут — лише макет. Для автоматичних субтитрів, AI-пошуку хуків і MP4 потрібен окремий серверний відеодвигун.'),'font-size:12px;color:#64748b'));
 right.append(btn('💾 Експорт монтажного плану JSON',()=>{
  if(!active){alert('Спочатку виберіть відео');return}if(!segments.length){alert('Додайте хоча б один фрагмент');return}
  const blob=new Blob([JSON.stringify(plan(),null,2)],{type:'application/json'});const u=URL.createObjectURL(blob);const a=$('a');a.href=u;a.download='video-plan-'+node.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1500);
 }));
 layout.append(left,right);dialog.append(layout);overlay.append(dialog);document.body.append(overlay);
};


// crm-image-studio-v14: original offline brand image composition, not generative AI.
const ccImageStudio=(node,onSaved)=>{
 const ov=document.createElement('div');ov.style.cssText='position:fixed;inset:0;z-index:100005;background:#0f172acc;display:flex;align-items:center;justify-content:center;padding:12px';
 const dlg=document.createElement('div');dlg.setAttribute('role','dialog');dlg.setAttribute('aria-modal','true');dlg.setAttribute('aria-label','Студія зображень');dlg.style.cssText='display:block!important;visibility:visible!important;background:white;color:#172033;width:min(1020px,96vw);max-height:94vh;overflow:auto;border-radius:14px;padding:20px;box-shadow:0 20px 80px #0006';
 const make=(tag,txt)=>{const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;return e};
 const row=make('div');row.style.cssText='display:flex;justify-content:space-between;align-items:center;gap:10px';
 const close=()=>{document.removeEventListener('keydown',esc);ov.remove()};const esc=e=>{if(e.key==='Escape')close()};document.addEventListener('keydown',esc);
 const b=(label,fn)=>{const el=make('button',label);el.type='button';el.style.cssText='padding:9px 13px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;cursor:pointer';el.addEventListener('click',fn);return el};
 row.append(make('h3','🖼 Студія зображень · '+node.id),b('✕ Закрити',close));dlg.append(row);
 const note=make('p','Створення оригінального брендованого зображення у браузері. Це шаблонний дизайнер, не AI-генерація за текстовим описом. Нічого не надсилається на сервер.');note.style.cssText='color:#64748b;font-size:13px';dlg.append(note);
 const fields=make('div');fields.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:14px 0';
 const field=(label,value)=>{const wrap=make('label');wrap.style.cssText='display:flex;flex-direction:column;gap:5px;font-size:13px;font-weight:600';wrap.append(make('span',label));const el=make('input');el.value=value;el.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:7px;width:100%;box-sizing:border-box';wrap.append(el);fields.append(wrap);return el};
 const title=field('Заголовок / хук','Відкрий нові можливості');const sub=field('Підзаголовок','Індивідуальний підхід для вас');const cta=field('Заклик до дії','Напишіть у повідомлення');
 const fmt=make('select');fmt.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:7px';[['1080x1920','Stories / Reels 9:16'],['1080x1080','Пост 1:1'],['1200x628','Горизонтальний 1.91:1']].forEach(([v,t])=>{const o=make('option',t);o.value=v;fmt.append(o)});const fl=make('label');fl.style.cssText='display:flex;flex-direction:column;gap:5px;font-size:13px;font-weight:600';fl.append(make('span','Формат'),fmt);fields.append(fl);dlg.append(fields);
 const canvas=make('canvas');canvas.width=1080;canvas.height=1920;canvas.style.cssText='display:block;max-width:100%;max-height:55vh;margin:12px auto;border:1px solid #cbd5e1;border-radius:8px';dlg.append(canvas);
 const safe=(c,def)=>/^#[0-9a-fA-F]{6}$/.test(c||'')?c:def;
 const draw=()=>{const [w,h]=fmt.value.split('x').map(Number);canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');const a=safe(ccBrand.primary,'#762b55'),z=safe(ccBrand.secondary,'#253f73');const g=ctx.createLinearGradient(0,0,w,h);g.addColorStop(0,z);g.addColorStop(1,a);ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
 ctx.fillStyle='#ffffff14';ctx.beginPath();ctx.arc(w*.87,h*.15,w*.38,0,Math.PI*2);ctx.fill();ctx.beginPath();ctx.arc(w*.08,h*.87,w*.34,0,Math.PI*2);ctx.fill();
 const pad=w*.075;ctx.textBaseline='top';ctx.fillStyle='#fff';ctx.font=`600 ${Math.round(w*.038)}px Arial, sans-serif`;ctx.fillText((ccBrand.name||'Мій бренд').slice(0,36),pad,h*.08);
 const wrap=(text,size,y,maxLines)=>{ctx.font=`bold ${size}px Arial, sans-serif`;const words=String(text).split(/\s+/);let line='',lines=[];for(const word of words){const test=line?line+' '+word:word;if(ctx.measureText(test).width>w-pad*2&&line){lines.push(line);line=word}else line=test}if(line)lines.push(line);lines.slice(0,maxLines).forEach((l,i)=>ctx.fillText(l,pad,y+i*size*1.2));};
 wrap(title.value,Math.round(w*.077),h*.35,4);ctx.font=`${Math.round(w*.034)}px Arial, sans-serif`;wrap(sub.value,Math.round(w*.038),h*.63,3);
 ctx.fillStyle='#ffffff';ctx.fillRect(pad,h*.82,w-pad*2,Math.min(h*.085,125));ctx.fillStyle=z;ctx.font=`bold ${Math.round(w*.034)}px Arial, sans-serif`;ctx.fillText(cta.value.slice(0,44),pad*1.3,h*.84);
 };[title,sub,cta,fmt].forEach(el=>el.addEventListener('input',draw));draw();
 const controls=make('div');controls.style.cssText='display:flex;flex-wrap:wrap;gap:9px;margin:14px 0';
 const png=(attach)=>canvas.toBlob(blob=>{if(!blob){alert('Не вдалося створити PNG');return}const filename='crm-brand-'+node.id+'-'+Date.now()+'.png';const file=new File([blob],filename,{type:'image/png'});if(attach){const old=ccMedia.get(node.id);if(old)URL.revokeObjectURL(old.url);ccMedia.set(node.id,{file,url:URL.createObjectURL(file)});node.attachment=filename;dirty=true;draw();if(onSaved)onSaved();close();}else{const u=URL.createObjectURL(blob),a=make('a');a.href=u;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)}},'image/png');
 controls.append(b('↻ Оновити макет',draw),b('⬇ Завантажити PNG',()=>png(false)),b('✓ Додати до цього блока',()=>png(true)));dlg.append(controls);
 ov.addEventListener('click',e=>{if(e.target===ov)close()});ov.append(dlg);document.body.append(ov);
};

const ccModal=(node)=>{
 const overlay=style($('div'),'position:fixed;inset:0;z-index:100006;background:#0f172acc;display:flex;align-items:center;justify-content:center;padding:18px');
 const dialog=style($('div'),'background:white;color:#172033;border-radius:14px;padding:20px;width:min(900px,96vw);max-height:90vh;overflow:auto;box-shadow:0 12px 60px #0005');
 dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');dialog.setAttribute('aria-label','Редактор контенту повідомлення');
 // crm-content-modal-visibility-v13: CRM global section styles can hide modal sections.
 dialog.style.setProperty('display','block','important');
 dialog.style.setProperty('visibility','visible','important');
 const close=()=>{document.removeEventListener('keydown',esc);overlay.remove()};
 const esc=e=>{if(e.key==='Escape')close()};document.addEventListener('keydown',esc);
 overlay.addEventListener('click',e=>{if(e.target===overlay)close()});
 const top=style($('div'),'display:flex;justify-content:space-between;align-items:center;gap:12px');top.append($('h3','🎨 Контент-редактор · '+node.id),btn('✕ Закрити',close));dialog.append(top);
 dialog.append(style($('p','Текст, вкладення та бренд-параметри. AI-генерація і відеомонтаж ще не підключені; файли не надсилаються на сервер.'),'color:#64748b;font-size:13px'));
 const grid=style($('div'),'display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px');
 const brandField=(title,key)=>grid.append(field(title,input(ccBrand[key],v=>{ccBrand[key]=v;renderPreview()})));
 brandField('Назва бренду','name');brandField('Основний колір HEX','primary');brandField('Додатковий колір HEX','secondary');brandField('Шрифт CSS','font');brandField('Тон комунікації','tone');brandField('Стиль титрів','subtitle');dialog.append($('h4','Фірмовий стиль'),grid);
 const ta=$('textarea');ta.rows=6;ta.value=node.text;ta.style.cssText='width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:8px;padding:10px';
 ta.addEventListener('input',()=>{node.text=ta.value;dirty=true;draw();renderPreview()});dialog.append($('h4','Текст повідомлення'),ta);
 const actions=style($('div'),'display:flex;gap:8px;flex-wrap:wrap;margin:12px 0');
 actions.append(btn('📎 Додати файл / фото / відео',()=>ccPickMedia(node,renderPreview)),btn('🎬 Відеоредактор',()=>ccVideoEditor(node)),btn('🖼 Генератор зображень',()=>ccImageStudio(node,renderPreview)),btn('🗑 Прибрати вкладення',()=>{const old=ccMedia.get(node.id);if(old)URL.revokeObjectURL(old.url);ccMedia.delete(node.id);node.attachment='';dirty=true;draw();renderPreview()}));dialog.append(actions);
 const preview=style($('div'),'border:1px solid #cbd5e1;border-radius:12px;padding:16px;min-height:110px;overflow-wrap:anywhere');dialog.append($('h4','Попередній перегляд'),preview);
 const renderPreview=()=>{
  preview.replaceChildren();const safeColor=c=>/^#[0-9a-fA-F]{6}$/.test(c)?c:'#762b55';
  preview.style.borderTop='6px solid '+safeColor(ccBrand.primary);preview.style.fontFamily=ccBrand.font;
  preview.append(style($('strong',ccBrand.name),'color:'+safeColor(ccBrand.primary)),style($('p',node.text),'white-space:pre-wrap'));
  const m=ccMedia.get(node.id);
  if(m){const info=$('p',m.file.name+' · '+Math.round(m.file.size/1024)+' КБ');info.style.fontSize='12px';preview.append(info);
   if(m.file.type.startsWith('image/')){const img=$('img');img.src=m.url;img.alt=m.file.name;img.style.cssText='max-width:100%;max-height:330px;border-radius:8px';preview.append(img)}
   else if(m.file.type.startsWith('video/')){const v=$('video');v.src=m.url;v.controls=true;v.preload='metadata';v.style.cssText='max-width:100%;max-height:330px;border-radius:8px';preview.append(v)}
  }else if(node.attachment)preview.append($('p','Вкладення в JSON: '+node.attachment+' (сам файл потрібно додати повторно)'));
 };
 renderPreview();
 const note=style($('div'),'background:#f1f5f9;border-radius:9px;padding:12px;font-size:13px;margin-top:14px');
 note.append($('strong','AI Video Editor — наступний етап'),$('p','План: завантаження 5-хвилинного відео → транскрипція → пошук сильних моментів → таймкоди нарізки → субтитри → брендовий шаблон → рендер MP4 після ручного підтвердження. У V9 відео можна лише прикріпити й переглянути.'));dialog.append(note);
 const bottom=style($('div'),'display:flex;justify-content:flex-end;margin-top:14px');bottom.append(btn('Готово',()=>{renderEditor();draw();close()}));dialog.append(bottom);
 overlay.append(dialog);document.body.append(overlay);
};

const escapeXML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const valid=()=>{const ids=new Set(nodes.map(n=>n.id));return ids.size===nodes.length&&nodes.length>0&&nodes.length<=100&&nodes.every(n=>ids.has(n.id)&&kinds.some(k=>k[0]===n.kind)&&Number.isFinite(n.x)&&Number.isFinite(n.y))&&edges.every(e=>ids.has(e.from)&&ids.has(e.to)&&e.from!==e.to)};
let pendingConnection=null;
let simulationView=null;
const simFingerprint=()=>JSON.stringify({...entryFields(),nodes,edges});
const simTitle=id=>kinds.find(k=>k[0]===nodes.find(n=>n.id===id)?.kind)?.[1]||id;
const simStatus=s=>({awaiting_specialist:'Очікує спеціаліста',awaiting_manual_start:'Очікує ручного запуску',awaiting_operator_approval:'Очікує погодження',waiting_for_verified_inbound:'Очікує відповіді',completed:'Завершено',advance:'Перехід виконано',hold:'Очікування',awaiting_business_adapter:'Очікує бізнес-операції'}[s]||s);
const draw=()=>{
 if(nodes.some(n=>!ccPositionOK(n.x)||!ccPositionOK(n.y)||typeof n.text!=='string'))nodes=ccNormalizeNodes(nodes);
 ccSyncCanvasBounds();
 canvas.querySelectorAll('.cc-node').forEach(n=>n.remove());Array.from(svg.children).filter(x=>x.tagName.toLowerCase()!=='defs').forEach(x=>x.remove());
 const view=simulationView?.fingerprint===simFingerprint()?simulationView:null;
 const pos=id=>nodes.find(n=>n.id===id);
 for(const e of edges){const a=pos(e.from),b=pos(e.to);if(!a||!b)continue;
 const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',`M ${a.x+220} ${a.y+46} C ${a.x+275} ${a.y+46}, ${b.x-55} ${b.y+46}, ${b.x} ${b.y+46}`);path.setAttribute('fill','none');const passed=view?.coverage?view.coverage.some(t=>t.from===e.from&&t.to===e.to&&t.label===String(e.label||'').trim().toLowerCase()):view?.trace.some(t=>t.node_id===e.from&&t.outcome.next_node===e.to);path.setAttribute('stroke',passed?'#16a34a':'#64748b');path.setAttribute('stroke-width',passed?'4':'2');path.setAttribute('marker-end','url(#cc-arrow)');svg.append(path);
 const label=document.createElementNS('http://www.w3.org/2000/svg','text');label.setAttribute('x',String((a.x+b.x+220)/2));label.setAttribute('y',String((a.y+b.y)/2+35));label.setAttribute('font-size','12');label.setAttribute('text-anchor','middle');label.setAttribute('fill','#334155');label.textContent=e.label||'далі';svg.append(label);
 }
 for(const n of nodes){const card=style($('div'),'position:absolute;left:'+n.x+'px;top:'+n.y+'px;width:220px;min-height:92px;padding:10px;border-radius:12px;border:2px solid '+(n.id===chosen?'#2563eb':'#cbd5e1')+';background:white;box-shadow:0 2px 7px #0001;cursor:grab;user-select:none;box-sizing:border-box');card.className='cc-node';card.dataset.id=n.id;for(const [ch,id] of Object.entries(channelEntries||{}))if(id===n.id)card.append($('strong','▶ '+ch));
 if(view){const active=view.node_id===n.id&&view.status!=='completed',done=(view.coverage?.some(t=>t.from===n.id||t.to===n.id)||view.trace.some(t=>t.node_id===n.id&&t.outcome.status==='advance'))||(view.node_id===n.id&&view.status==='completed');if(active||done){card.style.borderColor=active?'#2563eb':'#16a34a';card.style.background=active?'#eff6ff':'#f0fdf4';card.append(style($('div',active?'▶ Виконується':'✓ Пройдено'),'font-size:11px;font-weight:bold;color:'+(active?'#2563eb':'#15803d')));}}
 const heading=$('strong',(kinds.find(k=>k[0]===n.kind)||['','Блок'])[1]);const body=style($('div',String(n.text||n.config?.title||n.config?.instruction||'').slice(0,90)),'font-size:12px;color:#475569;margin-top:6px;overflow-wrap:anywhere;white-space:pre-wrap');card.append(heading,body);
 // crm-node-editors-v10: buttons belong to this already-created node, not the sidebar.
 if(n.kind==='message'){
  const actions=style($('div'),'display:flex;gap:5px;flex-wrap:wrap;margin-top:9px');
  const nodeAction=(label,handler)=>{const b=btn(label,ev=>{ev.stopPropagation();chosen=n.id;handler()});b.style.cssText+=';font-size:11px;padding:5px 7px;cursor:pointer';b.addEventListener('pointerdown',ev=>ev.stopPropagation());return b};
  // crm-unified-content-studio-v12: one entry point for all content types.
  actions.append(nodeAction('🎨 Редактор',()=>{renderEditor();draw();ccModal(n)}));
  card.append(actions);
  if(n.attachment){const a=style($('div','📎 '+n.attachment),'font-size:11px;color:#475569;margin-top:5px;overflow-wrap:anywhere');card.append(a)}
 }
 if(n.kind==='presentation'){
  const text=ccPresentationMode(n)==='pdf'?(n.config?.pdf_filename?'📄 '+n.config.pdf_filename:'📎 PDF ще не обрано'):'🔗 HTTPS-посилання';
  card.append(style($('div',text),'font-size:11px;color:#475569;margin-top:5px;overflow-wrap:anywhere'));
 }
 if(retainedCanvasPanel?.dataset.universal==='1'){
  const port=(out)=>{const p=btn(out?'＋':'●',ev=>{ev.stopPropagation();if(out){pendingConnection=n.id;notify('Оберіть вхідний порт наступного блока');return;}const from=pendingConnection;pendingConnection=null;if(!from||from===n.id)return;const source=nodes.find(x=>x.id===from);if(!source||source.kind==='end')return;let label='далі';if(source.kind==='branch'){label=prompt('Назва умови переходу','');if(!label?.trim())return;label=label.trim();}if(edges.some(e=>e.from===from&&(source.kind!=='branch'||e.label===label)))return notify('Такий вихід уже зайнятий');edges.push({from,to:n.id,label});dirty=true;draw();});p.title=out?'Почати зв’язок':'Прийняти зв’язок';p.style.cssText='position:absolute;top:32px;'+(out?'right':'left')+':-12px;width:24px;height:24px;padding:0;border:2px solid #2563eb;border-radius:50%;background:white;color:#2563eb;cursor:crosshair;z-index:2';p.addEventListener('pointerdown',ev=>ev.stopPropagation());card.append(p);};port(false);if(n.kind!=='end')port(true);
 }
 canvas.append(card);
 card.addEventListener('click',()=>{chosen=n.id;renderEditor();draw()});
 card.addEventListener('pointerdown',ev=>{if(ev.button!==0)return;chosen=n.id;renderEditor();const startX=ev.clientX,startY=ev.clientY,ox=n.x,oy=n.y;card.setPointerCapture(ev.pointerId);let moved=false;
 const move=e=>{const dx=(e.clientX-startX)/canvasZoom,dy=(e.clientY-startY)/canvasZoom;if(Math.abs(dx)+Math.abs(dy)>4)moved=true;n.x=Math.max(0,Math.min(ccCanvasWidth-250,ox+dx));n.y=Math.max(0,Math.min(ccCanvasHeight-150,oy+dy));card.style.left=n.x+'px';card.style.top=n.y+'px'};
 const up=()=>{card.removeEventListener('pointermove',move);card.removeEventListener('pointerup',up);if(moved){dirty=true;draw()}};card.addEventListener('pointermove',move);card.addEventListener('pointerup',up,{once:true})});
 }
 drawEdgesList();
};
const field=(label,element)=>{const l=style($('label'),'display:flex;flex-direction:column;gap:5px;font-size:13px;font-weight:600');l.append($('span',label),element);return l};
const ccPdfPath='/api/crm/marketing-wizard/v3/presentation-pdfs';
const ccPdfPending=new Set();
const ccPdfMax=50000000;
const ccPresentationMode=n=>n.config?.presentation_mode||(n.config?.url?'link':'pdf');
const ccPdfSize=size=>Number.isFinite(size)?(size/1000000).toFixed(2)+' МБ':'';
const ccPdfLink=(id,label='Переглянути PDF')=>{
 const link=$('a',label);link.href=ccPdfPath+'/'+encodeURIComponent(id);link.target='_blank';link.rel='noopener noreferrer';
 link.style.cssText='font-size:12px;color:#1d4ed8;text-decoration:underline';return link;
};
const ccUploadPresentationPdf=async(node,file)=>{
 if(!file||ccPdfPending.has(node))return;
 if(!/\.pdf$/i.test(file.name)||!file.size||file.size>ccPdfMax){notify('Оберіть PDF-файл розміром до 50 МБ.');return;}
 const campaign=retainedCanvasPanel?.dataset.campaignId;
 ccPdfPending.add(node);renderEditor();
 try{
  const path=ccPdfPath+'?filename='+encodeURIComponent(file.name);
  const send=()=>fetch(path,{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1','Content-Type':'application/pdf'},body:file});
  let response=await send();
  if(response.status===401){
   const session=await fetch('/api/crm/local-session',{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}});
   if(!session.ok)throw Error('CRM session HTTP '+session.status);
   response=await send();
  }
  if(!response.ok)throw Error('HTTP '+response.status+' '+(await response.text()).slice(0,200));
  const result=await response.json();
  if(result.outbound!==false||!result.asset_id||result.filename!==file.name||result.size!==file.size)throw Error('Не підтверджено збереження PDF.');
  if(retainedCanvasPanel?.dataset.campaignId!==campaign||!nodes.includes(node)||node.kind!=='presentation'||ccPresentationMode(node)!=='pdf'){notify('PDF збережено в CRM, але блок змінився під час завантаження.');return;}
  node.config={...(node.config||{}),presentation_mode:'pdf',pdf_asset_id:result.asset_id,pdf_filename:result.filename,pdf_size:result.size};
  node.attachment='';dirty=true;draw();notify('PDF збережено в CRM. Збережіть сценарій або його копію.');
 }catch(e){notify('Не вдалося завантажити PDF: '+e.message);}
 finally{ccPdfPending.delete(node);if(nodes.includes(node)&&chosen===node.id)renderEditor();}
};
const ccPresentationEditor=(node,captionInput)=>{
 const mode=ccPresentationMode(node);
 const panel=$('div');panel.style.cssText='display:flex;flex-direction:column;gap:8px';
 const picker=select([['pdf','PDF-файл у Telegram'],['link','HTTPS-посилання']],mode,value=>{
  node.config={...(node.config||{}),presentation_mode:value};dirty=true;renderEditor();draw();
 });
 panel.append(field('Спосіб надсилання',picker));
 if(mode==='pdf'){
  captionInput.maxLength=1024;
  const pick=$('input');pick.type='file';pick.accept='.pdf,application/pdf';pick.style.display='none';
  pick.addEventListener('change',()=>{const file=pick.files?.[0];pick.value='';if(file)void ccUploadPresentationPdf(node,file);});
  const busy=ccPdfPending.has(node);
  const upload=btn(busy?'Завантаження PDF…':(node.config?.pdf_asset_id?'Замінити PDF':'📎 Завантажити PDF'),()=>pick.click());
  upload.disabled=busy;panel.append(pick,upload);
  if(node.config?.pdf_asset_id){
   const preview=style($('div'),'border:1px solid #cbd5e1;border-radius:8px;padding:10px;background:#f8fafc;overflow-wrap:anywhere;display:flex;flex-direction:column;gap:6px');
   preview.append($('strong','📄 '+(node.config.pdf_filename||'Документ PDF')),$('small',ccPdfSize(node.config.pdf_size)),ccPdfLink(node.config.pdf_asset_id));
   const caption=$('div',node.text||'Презентація');caption.style.whiteSpace='pre-wrap';preview.append(caption);
   captionInput.addEventListener('input',()=>{caption.textContent=node.text||'Презентація';});
   panel.append($('strong','Попередній перегляд у Telegram'),preview);
   const clear=btn('Прибрати PDF з блока',()=>{
    for(const key of ['pdf_asset_id','pdf_filename','pdf_size'])delete node.config[key];
    dirty=true;renderEditor();draw();
   });clear.disabled=busy;panel.append(clear);
  }else panel.append($('small','Оберіть PDF розміром до 50 МБ. Файл зберігається в CRM і надсилається як документ, без Google Drive.'));
 }else{
  panel.append(field('Посилання HTTPS',input(String(node.config?.url||''),value=>{
   node.config={...(node.config||{}),presentation_mode:'link',url:value};dirty=true;draw();
  })));
 }
 return panel;
};
const input=(value,onchange)=>{const e=$('input');e.value=value;e.style.cssText='width:100%;box-sizing:border-box;padding:8px;border:1px solid #cbd5e1;border-radius:7px';e.addEventListener('input',()=>{onchange(e.value);dirty=true});return e};
const select=(options,value,onchange)=>{const e=$('select');e.style.cssText='width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:7px';options.forEach(([v,t])=>{const o=$('option',t);o.value=v;e.append(o)});e.value=value;e.addEventListener('change',()=>{onchange(e.value);dirty=true});return e};
const btn=(text,fn)=>{const b=$('button',text);b.type='button';b.style.cssText='padding:8px 11px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;cursor:pointer';b.addEventListener('click',fn);return b};
const renderEditor=()=>{editor.replaceChildren();const n=nodes.find(x=>x.id===chosen);if(!n){editor.append($('p','Виберіть блок на карті.'));return}
 const universal=retainedCanvasPanel?.dataset.universal==='1';
 editor.append($('h4',universal?'Налаштування · '+(kinds.find(k=>k[0]===n.kind)?.[1]||n.kind):'Редагування цілі діалогу · '+n.id));
 if(universal){
 if(!channelEntries)editor.append(btn(n.id===effectiveEntry()?'✓ Стартовий блок':'Зробити стартовим',()=>{graphEntry=n.id;dirty=true;renderEditor();draw()}));
 const channelTools=$('details');channelTools.open=Boolean(channelEntries);channelTools.append($('summary','Старт за каналами'));
 for(const ch of ['telegram','instagram'])if(n.kind==='manual_trigger'||n.kind===ch+'_trigger')channelTools.append(btn((channelEntries?.[ch]===n.id?'✓ ':'')+'Старт '+ch,()=>{channelEntries={...(channelEntries||{}),[ch]:n.id};channel.value='all';testChannel=ch;dirty=true;renderEditor();draw()}));
 if(channelEntries)channelTools.append(btn('Одноканальний режим',()=>{if(!confirm('Видалити призначення каналів? Блоки залишаться.'))return;channelEntries=null;graphEntry=n.id;dirty=true;renderEditor();draw()}));
 if(channelTools.children.length>1)editor.append(channelTools);
 }
 const goal=$('textarea');goal.rows=3;goal.value=n.goal||'';goal.placeholder='Що AI має досягти на цьому етапі, з урахуванням відповіді клієнта?';goal.style.cssText='width:100%;box-sizing:border-box;padding:8px';goal.addEventListener('input',()=>{n.goal=goal.value;dirty=true;draw()});if(!universal||['message','question','ai_qualify'].includes(n.kind))editor.append(field('Мета AI на цьому етапі (головна інструкція)',goal));
 editor.append(field('Тип блока',select(kinds,n.kind,v=>{n.kind=v;if(v==='presentation'){n.config={...(n.config||{}),presentation_mode:n.config?.url?'link':'pdf'};n.attachment='';}dirty=true;renderEditor();draw()})));
 const ta=$('textarea');ta.rows=5;ta.value=n.text;ta.style.cssText='width:100%;box-sizing:border-box;padding:8px;border:1px solid #cbd5e1;border-radius:8px';ta.addEventListener('input',()=>{n.text=ta.value;dirty=true;draw()});if(!universal||['message','question','branch','presentation'].includes(n.kind))editor.append(field(n.kind==='presentation'?'Супровідний текст':['message','question'].includes(n.kind)?'Текст повідомлення':'Опис умови / внутрішня інструкція',ta));
 if(n.kind==='presentation')editor.append(ccPresentationEditor(n,ta));
 if(n.kind==='message'){
  const schedule=$('input');schedule.type='datetime-local';schedule.value=n.config?.scheduled_local||'';
  const zone=$('input');zone.value=n.config?.scheduled_timezone||Intl.DateTimeFormat().resolvedOptions().timeZone||'Europe/Berlin';
  const updateSchedule=()=>{n.config={...(n.config||{})};if(schedule.value){n.config.scheduled_local=schedule.value;n.config.scheduled_timezone=zone.value.trim();}else{delete n.config.scheduled_local;delete n.config.scheduled_timezone;}dirty=true;};
  schedule.addEventListener('change',updateSchedule);zone.addEventListener('change',updateSchedule);
  editor.append(field('Дата та час відправлення',schedule),field('Часовий пояс (IANA)',zone),$('small','Порожня дата — без календарного обмеження. Дата зберігається; автоматичне відправлення за розкладом ще не підключено.'));
 }
 if(['message','question','wait'].includes(n.kind)){
  const key=n.kind==='wait'?'response_timeout_seconds':'delay_seconds';
  const timing=$('div');timing.style.cssText='display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px';
  const total=Number(n[key]||0);
  const fields=[Math.floor(total/3600),Math.floor(total%3600/60),total%60].map((v,i)=>{
   const el=$('input');el.type='number';el.min='0';el.max=i===0?'8760':'59';el.step='1';el.value=v;el.style.width='100%';return el;
  });
  fields.forEach((el,i)=>{timing.append(field(['Год','Хв','Сек'][i],el));el.addEventListener('change',()=>{
   const values=fields.map((f,j)=>Math.max(0,Math.min(j===0?8760:59,Math.floor(Number(f.value)||0))));
   fields.forEach((f,j)=>f.value=values[j]);n[key]=values[0]*3600+values[1]*60+values[2];dirty=true;
  })});
  editor.append($('strong',n.kind==='wait'?'Ліміт очікування відповіді (0 = без ліміту)':'Затримка перед повідомленням'),timing);
  editor.append($('small','Таймінг зберігається у графі; поки застосовується лише у симуляції.'));
 }
 if(n.kind==='message'){
  const media=ccMedia.get(n.id);
  editor.append(style($('p','Вкладення цього блока: '+(media?media.file.name+' (локально)':n.attachment||'немає')+' · Кнопки редактора і файлу розміщені безпосередньо на блоці карти.'),'font-size:12px;color:#475569'));
 }else if(!universal&&n.kind!=='presentation')editor.append(field('Назва вкладення або посилання (лише чернетка)',input(n.attachment,v=>{n.attachment=v})));
 if(n.kind==='branch'){editor.append(field('Гілка A',input(n.branchA,v=>n.branchA=v)),field('Гілка B',input(n.branchB,v=>n.branchB=v)))}
 const resourcePanel=$('div');resourcePanel.append($('strong','Пов’язані ресурси блока (конфігурація чернетки)'));
 const required=n.kind==='presentation'?[]:(blockMeta.get(n.kind)?.required_config||[]);
 if(blockMeta.get(n.kind)?.simulation_only)resourcePanel.append($('p','Режим симуляції: автоматична дія ще не підключена.'));
 if(!graphResources){resourcePanel.append($('p',graphResourceError||'Завантаження ресурсів…'));}
 else{
  for(const [key,group,label] of [['product_id','products','Продукт'],['course_key','courses','Курс'],['campaign_id','campaigns','Кампанія']]){
   if(!required.includes(key))continue;
   const current=String(n.config?.[key]||'');
   const options=[['','Не вибрано'],...(graphResources[group]||[]).map(r=>[r.id,r.title])];
   if(current&&!options.some(o=>o[0]===current))options.push([current,'Недоступний ресурс: '+current]);
   resourcePanel.append(field(label,select(options,current,v=>{n.config={...(n.config||{})};if(v)n.config[key]=v;else delete n.config[key];dirty=true})));
  }
 }
 const labels={keyword:'Ключове слово',tag:'Тег',status:'Статус',title:'Назва',url:'Посилання HTTPS',instruction:'Інструкція AI',duration:'Тривалість'};
 for(const key of required.filter(k=>!['product_id','course_key','campaign_id'].includes(k))){
   resourcePanel.append(field(labels[key]||key,input(String(n.config?.[key]||''),v=>{n.config={...(n.config||{}),[key]:v};dirty=true})));
 }
 if(!universal||required.length||blockMeta.get(n.kind)?.simulation_only)editor.append(resourcePanel);
 if(universal){
  const specialist=['human_handoff','manual_sale'].includes(n.kind);
  const modes=[['off','Вимкнено'],['analysis','Лише аналіз'],['draft','Чернетка для спеціаліста'],...(!specialist?[['hybrid','Гібридний'],['auto','Автоматичний']]:[])];
  const aiTools=$('details');aiTools.open=Boolean(n.config?.ai_mode&&n.config.ai_mode!=='off');aiTools.append($('summary','Налаштування AI'));aiTools.append(field('AI-провайдер',select([['system','Системний'],['local','Локальна модель'],['deepseek','DeepSeek'],['openai','OpenAI'],['hybrid','Local + DeepSeek']],n.config?.ai_provider||'system',v=>{n.config={...(n.config||{}),ai_provider:v};dirty=true})));
  aiTools.append(field('Режим AI',select(modes,n.config?.ai_mode||'off',v=>{n.config={...(n.config||{}),ai_mode:v};dirty=true})));
  aiTools.append($('small','Режим AI налаштовує блок; реальне виконання залежить від дозволів та адаптерів.'));editor.append(aiTools);
 }
 editor.append(btn('Дублювати блок',()=>{if(nodes.length>=100)return notify('Ліміт 100 блоків');const copy={...JSON.parse(JSON.stringify(n)),id:allocateId(),x:Math.min(ccCanvasWidth-250,n.x+35),y:Math.min(ccCanvasHeight-150,n.y+35)};nodes.push(copy);chosen=copy.id;dirty=true;renderEditor();draw()}));
 editor.append(btn('🗑 Видалити блок',()=>{if(!confirm('Видалити блок та його зв’язки?'))return;nodes=nodes.filter(x=>x.id!==n.id);edges=edges.filter(x=>x.from!==n.id&&x.to!==n.id);chosen=nodes[0]?.id||'';dirty=true;renderEditor();draw()}));
};
const drawEdgesList=()=>{table.replaceChildren();table.append($('h4','Зв’язки між блоками'));
 for(const e of edges){const line=style($('div'),'display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:7px');line.append($('span',e.from+' → '+e.to),input(e.label,v=>{e.label=v;dirty=true}),btn('Оновити підпис',()=>draw()),btn('✕',()=>{edges=edges.filter(x=>x!==e);dirty=true;draw()}));table.append(line)}
};
const download=()=>{if(!valid()){notify('Некоректна схема — експорт зупинено.');return}
 const audience=ccAudienceSnapshot();if(segment.value.startsWith('group:')&&!ccGroupByValue(segment.value)){notify('Група недоступна. Експорт зупинено.');return}
 const data={format:'crm-campaign-canvas-v5',version:1,created_at:new Date().toISOString(),title:flowTitle.value,segment:audience.lifecycle,audience,channel:channel.value,product:product.value,approved:false,execution_enabled:false,auto_send:false,media_files_embedded:false,brand:{...ccBrand},...entryFields(),nodes,edges};
 const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=$('a');a.href=url;a.download='crm_campaign_draft_'+new Date().toISOString().slice(0,10)+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);notify('Чернетку експортовано у JSON. У CRM або на сервері її НЕ збережено.')};
const loadFile=async(file)=>{if(!file)return;try{if(file.size>200000)throw Error('Файл завеликий');const data=JSON.parse(await file.text());if(data.format!=='crm-campaign-canvas-v5'||!Array.isArray(data.nodes)||!Array.isArray(data.edges)||data.nodes.length>100||data.edges.length>300)throw Error('Непідтримуваний формат');
 const ids=new Set();for(const n of data.nodes){if(typeof n.id!=='string'||! /^[A-Za-z0-9_-]{1,120}$/.test(n.id)||ids.has(n.id)||!kinds.some(k=>k[0]===n.kind)||!Number.isFinite(n.x)||!Number.isFinite(n.y)||typeof n.text!=='string')throw Error('Некоректний блок');ids.add(n.id)}
 for(const e of data.edges){if(!ids.has(e.from)||!ids.has(e.to)||e.from===e.to||typeof e.label!=='string')throw Error('Некоректний зв’язок')}
 if(data.start!=null&&!ids.has(data.start))throw Error('Некоректний стартовий блок');
 for(const n of data.nodes){if(n.config!=null&&(typeof n.config!=='object'||Array.isArray(n.config)))throw Error('Некоректні налаштування блока');}
 if(!confirm('Замінити поточну незбережену карту імпортованою чернеткою?'))return;
 nodes=data.nodes.map(n=>({...makeNode(n.id,n.kind,n.x,n.y),config:JSON.parse(JSON.stringify(n.config||{})),text:n.text.slice(0,10000),attachment:String(n.attachment||'').slice(0,1000),branchA:String(n.branchA||'A').slice(0,200),branchB:String(n.branchB||'B').slice(0,200)}));edges=data.edges.map(e=>({from:e.from,to:e.to,label:e.label.slice(0,100)}));channelEntries=data.entries||null;graphEntry=data.start||null;next=Math.max(0,...nodes.filter(n=>/^n\d+$/.test(n.id)).map(n=>Number(n.id.slice(1))))+1;chosen=effectiveEntry()||'';
 flowTitle.value=String(data.title||'').slice(0,150);ccImportedCohort=data.audience?.type==='interest_group'?{lifecycle:data.audience.lifecycle,category:data.audience.category,key:data.audience.key}:null;segment.value=['all','cold','warm'].includes(data.segment)?data.segment:'cold';ccSetGroupOptions();channel.value=['instagram','telegram','all'].includes(data.channel)?data.channel:'all';product.value=String(data.product||'').slice(0,150);dirty=true;renderEditor();draw();notify('Чернетку імпортовано локально. Нічого не відправлено.')
 }catch(e){notify('Помилка імпорту: '+e.message)}};
let retainedCanvasPanel=null;
const mount=()=>{if(retainedCanvasPanel){if(!retainedCanvasPanel.isConnected){retainedCanvasPanel.hidden=true;retainedCanvasPanel.style.setProperty('display','none','important');document.body.append(retainedCanvasPanel);}return false;}const studio=document.getElementById('crm-ai-campaign-studio-v1')||document.getElementById('funnels')||document.body;if(document.getElementById(rootId))return false;
 const panel=style($('section'),'margin:16px 0;padding:16px;border:1px solid #cbd5e1;border-radius:12px;background:#fff');panel.id=rootId;panel.hidden=true;retainedCanvasPanel=panel;
 panel.append($('h3','🗺 Адаптивна карта діалогу · чернетка'));
 panel.append(style($('p','Перетягуйте етапи діалогу, описуйте ціль кожного вузла та розгалуження за відповідями клієнта. Текст вузла — приклад, а не обов’язковий скрипт: AI відповідає за змістом повідомлення й зважає на історію. Один граф для редактора та AI Sandbox; LIVE потребує окремого погодження.'),'font-size:13px;color:#475569'));
 const meta=style($('div'),'display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px');flowTitle=input('Нова кампанія',()=>{});segment=select([['all','Усі контакти CRM — холодні + теплі'],['cold','Усі холодні'],['warm','Усі теплі']],'cold',()=>{ccImportedCohort=null;dirty=true;ccAudienceMessage()});channel=select([['all','Instagram + Telegram'],['instagram','Instagram'],['telegram','Telegram']],'all',()=>{dirty=true;draw()});product=input('',()=>{});meta.append(field('Назва',flowTitle),field('Аудиторія',segment),field('Канал',channel),field('Продукт із каталогу (назва)',product));meta.id='crm-canvas-legacy-meta';panel.append(meta);const triggerHost=$('div');triggerHost.id='crm-instagram-trigger';panel.append(triggerHost);ccAudienceNote=style($('p','Завантаження груп CRM…'),'font-size:13px;color:#475569;margin:6px 0');panel.append(ccAudienceNote);const groupRefresh=btn('↻ Оновити групи інтересів',()=>void ccFetchGroups());groupRefresh.id='crm-canvas-legacy-groups';panel.append(groupRefresh);ccSetGroupOptions();void ccFetchGroups();
 const tools=style($('div'),'display:flex;flex-direction:column;align-items:stretch;gap:7px;margin:12px 0');const search=$('input');search.placeholder='Пошук блоків';const palette=style($('aside'),'min-width:0;max-height:65vh;overflow:auto;padding:10px;border:1px solid #cbd5e1;border-radius:10px');palette.append($('h4','Бібліотека блоків'),search);search.style.width='100%';const paletteOrder=['trigger','communication','logic','sales','crm','ai','learning','marketing','google'];
 const paletteLabels={logic:'Логіка',communication:'Повідомлення та діалог',sales:'Продажі',learning:'Навчання',trigger:'Запуск',crm:'CRM',marketing:'Маркетинг',google:'Google',ai:'AI'};
 const renderPalette=()=>{tools.replaceChildren();let last='',group=null;const rank=k=>{const i=paletteOrder.indexOf(blockMeta.get(k)?.category||'logic');return i<0?99:i;};
 kinds.filter(([k,name])=>(k+' '+name).toLowerCase().includes(search.value.toLowerCase())).sort((a,b)=>rank(a[0])-rank(b[0])).forEach(([k,name])=>{const category=blockMeta.get(k)?.category||'logic';if(category!==last){group=$('details');group.open=Boolean(search.value.trim())||['trigger','communication','logic'].includes(category);group.append($('summary',paletteLabels[category]||category));tools.append(group);last=category;}const add=btn('＋ '+name,()=>{if(nodes.length>=100)return notify('Ліміт 100 блоків');
 if(k!=='message'){
  const n=makeNode(allocateId(),k,50+(nodes.length%4)*260,170+Math.floor(nodes.length/4)*145);
  nodes.push(n);chosen=n.id;dirty=true;renderEditor();draw();return;
 }
 const draft=makeNode(allocateId(),'message',50+(nodes.length%4)*260,170+Math.floor(nodes.length/4)*145);
 const overlay=style($('div'),'position:fixed;inset:0;z-index:99998;background:#0f172acc;display:flex;align-items:center;justify-content:center;padding:16px');
 const dialog=style($('div'),'background:#fff;border-radius:12px;padding:18px;width:min(620px,95vw);max-height:90vh;overflow:auto');
 const close=()=>overlay.remove();dialog.append($('h3','✉️ Створити новий блок повідомлення'));
 dialog.append($('p','Це новий блок. Він з’явиться на карті тільки після натискання «Додати на карту».'));
 const ta=$('textarea');ta.rows=5;ta.value=draft.text;ta.style.cssText='width:100%;box-sizing:border-box;padding:9px;border:1px solid #cbd5e1;border-radius:8px';ta.addEventListener('input',()=>draft.text=ta.value);
 dialog.append(field('Текст нового повідомлення',ta));
 const info=$('p','Вкладення: немає');dialog.append(info);
 const actions=style($('div'),'display:flex;gap:8px;flex-wrap:wrap;margin-top:12px');
 actions.append(btn('📎 Файл для нового блока',()=>{
  const inp=$('input');inp.type='file';inp.accept='image/*,video/*,.pdf,.txt,.doc,.docx';
  inp.addEventListener('change',()=>{const f=inp.files&&inp.files[0];if(!f)return;if(f.size>ccMediaMax){alert('Файл більший за 150 МБ');return}
   const previous=ccMedia.get(draft.id);if(previous)URL.revokeObjectURL(previous.url);
   ccMedia.set(draft.id,{file:f,url:URL.createObjectURL(f)});draft.attachment=f.name;info.textContent='Вкладення: '+f.name+' (лише пам’ять браузера)';});inp.click();
 }),btn('🎨 Редактор нового блока',()=>{draft.text=ta.value;ccModal(draft)}),btn('Скасувати',()=>{
  const m=ccMedia.get(draft.id);if(m){URL.revokeObjectURL(m.url);ccMedia.delete(draft.id)}close();
 }),btn('➕ Додати на карту',()=>{
  draft.text=ta.value;if(nodes.length>=100){alert('Ліміт 100 блоків');return;}nodes.push(draft);chosen=draft.id;dirty=true;close();renderEditor();draw();
 }));dialog.append(actions);overlay.append(dialog);document.body.append(overlay);
 });add.draggable=true;add.addEventListener('dragstart',e=>e.dataTransfer.setData('application/x-crm-block',k));add.style.cssText+=';display:block;width:100%;margin:5px 0;text-align:left';group.append(add);});};
 search.addEventListener('input',renderPalette);renderPalette();
 const catalogNotice=$('p','Завантаження каталогу блоків…');
 palette.append(catalogNotice);
 void ccFetchJson('/api/crm/marketing-wizard/v3/graph-resources').then(data=>{if(data.read_only!==true||!data.items)throw Error('Некоректний каталог ресурсів');graphResources=data.items;renderEditor();}).catch(e=>{graphResourceError='Каталог ресурсів недоступний: '+e.message;renderEditor();});
 void ccFetchJson('/api/crm/marketing-wizard/v3/graph-blocks').then(data=>{
  if(!Array.isArray(data.items)||!data.items.length||data.items.some(b=>typeof b.kind!=='string'||typeof b.title!=='string'))throw Error('Некоректний каталог');
  blockMeta=new Map(data.items.map(b=>[b.kind,b]));kinds=data.items.map(b=>[b.kind,b.title]);
  renderPalette();renderEditor();draw();
  catalogNotice.textContent='Каталог блоків завантажено.';
 }).catch(e=>{catalogNotice.textContent='Каталог недоступний: '+e.message+' · локальні блоки лише для чернетки.'});
 const timingQuick=style($('div'),'display:flex;gap:8px;flex-wrap:wrap;align-items:center;border:1px solid #93c5fd;border-radius:8px;padding:8px;margin:8px 0;background:#eff6ff');
 const jumpTiming=btn('⏱ Таймінг вибраного блока',()=>{
   const n=nodes.find(x=>x.id===chosen);
   if(!n){notify('Оберіть блок на карті.');return}
   if(!['message','question','wait'].includes(n.kind)){notify('Таймінг доступний у блоках повідомлення, запитання й очікування.');return}
   renderEditor();editor.scrollIntoView({behavior:'smooth',block:'center'});
 });
 const jumpTest=btn('▶ Тестувати воронку',()=>{
   testBox.hidden=!testBox.hidden;
   testBox.style.setProperty('display',testBox.hidden?'none':'block','important');
   jumpTest.textContent=testBox.hidden?'▶ Тестувати воронку':'▼ Закрити AI Sandbox';
   if(testBox.hidden){stop();return;}
   previewTask();
   testBox.scrollIntoView({behavior:'auto',block:'nearest'});
   additionalTask.focus({preventScroll:true});
 });
 timingQuick.append(jumpTiming,jumpTest,$('span','Таймінг — у правій панелі вибраного блока; тест — нижче, без розсилки.'));
 timingQuick.id='crm-canvas-legacy-quick';panel.append(timingQuick);
 palette.append(tools);
 const testBox=style($('div'),'border:1px solid #cbd5e1;border-radius:9px;padding:12px;margin:10px 0');
 const testSeconds=$('input');testSeconds.type='number';testSeconds.min='0';testSeconds.max='180';testSeconds.value='180';
 const testLog=$('div');testLog.style.cssText='white-space:pre-wrap;font-size:13px';
 const chat=style($('div'),'display:flex;flex-direction:column;gap:10px;min-height:120px;max-height:420px;overflow:auto;background:#fff;border:1px solid #cbd5e1;border-radius:12px;padding:12px;margin:12px 0');
 const sandboxStatus=$('div');sandboxStatus.setAttribute('role','status');
 const bubble=(role,value)=>{const b=style($('div'),'max-width:85%;padding:10px 14px;border-radius:12px;white-space:pre-wrap;overflow-wrap:anywhere;align-self:'+(role==='client'?'flex-end;background:#dbeafe':'flex-start;background:#f1f5f9'));b.append($('strong',role==='client'?'Клієнт':'Спеціаліст'),$('div',String(value||'').replace(/^\s*Скрипт:\s*/i,'')));chat.append(b);chat.scrollTop=chat.scrollHeight;};
 const choices=$('div');let run=0,timer=null,controller=null;
 const additionalTask=$('textarea');additionalTask.placeholder='Необов’язково: відпрацюй заперечення, з’ясуй потребу клієнта…';
 const currentTask=style($('div'),'background:#fff;border:1px solid #93c5fd;border-radius:8px;padding:10px;white-space:pre-wrap;margin:8px 0');
 const showTask=(n,links)=>{
  const goals={message:'Надіслати повідомлення за сценарієм кампанії.',question:'Поставити запитання клієнту за сценарієм.',wait:'Дочекатися відповіді, зрозуміти намір клієнта та визначити доречну реакцію.',branch:'Проаналізувати відповідь, опрацювати заперечення за потреби та обрати відповідну гілку.',end:'Завершити діалог.'};
  currentTask.textContent=n?('Поточна задача · '+n.id+'\n'+(n.goal||n.ai_goal||goals[n.kind]||'Виконати крок графа.')+'\nЗміст блока: '+(n.text||'—')+(links.length?'\nДоступні переходи: '+links.map(e=>(e.label||'далі')+' → '+e.to).join('; '):'')):'Поточна задача: відкрийте кампанію та почніть тест.';
 };
 const previewTask=()=>{const n=nodes.find(x=>x.id==='campaign_0');showTask(n,edges.filter(e=>n&&e.from===n.id));};
 const stop=()=>{run++;clearTimeout(timer);if(controller)controller.abort();choices.replaceChildren();sandboxStatus.textContent='Тест зупинено.';};
 const scenario=select([['interest','Зацікавлений клієнт'],['doubt','Клієнт із сумнівами'],['refusal','Відмова']],'interest',()=>{});
 const start=(automatic=false)=>{
  stop();const token=run,cid=panel.dataset.campaignId;
  if(!cid||dirty){testLog.textContent='Спочатку збережіть граф кампанії.';return;}
  const snapshot=JSON.parse(JSON.stringify({nodes,edges}));
  const fingerprint=JSON.stringify({nodes,edges});
  const byId=new Map(snapshot.nodes.map(n=>[n.id,n]));
  const cap=Math.max(0,Math.min(180,Number(testSeconds.value)||0));
  const history=[];const visited=new Set();let steps=0,replyIndex=0;let conversationState={};const persona=scenario.value;const seenReplies=new Set();chat.replaceChildren();sandboxStatus.textContent='Тест розпочато.';
  const active=()=>token===run&&panel.isConnected&&panel.dataset.campaignId===cid&&!dirty&&JSON.stringify({nodes,edges})===fingerprint;
  testLog.textContent='AI Sandbox. Жодних реальних відправлень.\n';
  const log=t=>testLog.textContent+=t+'\n';
  const remember=(role,text)=>{history.push({role,text});if(history.length>40)history.shift();};
  const visit=id=>{
   if(!active())return;
   choices.replaceChildren();const n=byId.get(id);
   if(!n||++steps>100){log('Зупинено: відсутній блок або ліміт переходів.');return;}
   visited.add(id);chosen=id;draw();log('Вузол: '+id+' · '+n.kind+' | Покриття '+visited.size+'/'+byId.size);
   const links=snapshot.edges.filter(e=>e.from===id);
   showTask(n,links);
   if(n.kind==='end'){sandboxStatus.textContent='Діалог завершено. Пройдено '+visited.size+' із '+byId.size+' блоків.';log('Тест завершено.');return;}
   if(n.kind==='wait'||n.kind==='branch'){
    sandboxStatus.textContent='Очікуємо відповідь клієнта…';
    const input=$('textarea');input.placeholder='Довільна відповідь клієнта';
    const send=btn('Надіслати відповідь AI',async()=>{
     if(!active()||send.disabled||!input.value.trim())return;
     clearTimeout(timer);send.disabled=true;input.disabled=true;
     const message=input.value.trim();sandboxStatus.textContent='AI аналізує відповідь та готує повідомлення…';
     controller=new AbortController();
     const checkingCalendar=conversationState.booking?.phase==='awaiting_date';
     bubble('client',message);
     if(checkingCalendar){bubble('assistant','Одну хвилинку, будь ласка, я перевірю свій графік.');sandboxStatus.textContent='Перевіряємо графік…';}
     try{
      const response=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid)+'/adaptive-sandbox',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CRM-Local-Session':'1'},signal:controller.signal,body:JSON.stringify({node_id:id,message,history,conversation_state:conversationState,task:additionalTask.value})});
      if(!response.ok)throw Error('HTTP '+response.status);
      const result=await response.json();if(!active())return;
      if(result.sandbox!==true||result.outbound!==false)throw Error('Invalid sandbox response');
      conversationState=result.conversation_state||conversationState;
      additionalTask.value='';
      remember('client',message);
      if(checkingCalendar)remember('assistant','Одну хвилинку, будь ласка, я перевірю свій графік.');
      log('AI: '+result.intent+' · '+Math.round(result.confidence*100)+'% · '+result.action+'\n'+result.summary);
      if(result.response_draft){bubble('assistant',result.response_draft);remember('assistant',result.response_draft);}
      if(result.action==='stop'||result.action==='handoff'){choices.replaceChildren();sandboxStatus.textContent='Діалог зупинено: '+result.action+'. Пройдено '+visited.size+' із '+byId.size+' блоків.';log('Діалог зупинено: '+result.action);return;}
      if(result.action==='transition'){visit(result.next_node_id);return;}
      visit(id);
     }catch(e){if(active()){sandboxStatus.textContent='Помилка AI: '+e.message;log('Помилка AI: '+e.message);send.disabled=false;input.disabled=false;}}
    });
    choices.append(input,send);
    if(automatic){if(replyIndex++>=12){sandboxStatus.textContent='Автотест: ліміт відповідей; потрібна перевірка циклу.';choices.replaceChildren();return;}input.disabled=true;send.disabled=true;sandboxStatus.textContent='AI-клієнт формує відповідь…';controller=new AbortController();
     void (async()=>{try{const response=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid)+'/adaptive-sandbox',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CRM-Local-Session':'1'},signal:controller.signal,body:JSON.stringify({node_id:id,message:'Симуляція клієнта',simulate_client:true,persona,history})});if(!response.ok)throw Error('HTTP '+response.status);const result=await response.json();if(!active())return;if(result.sandbox!==true||result.outbound!==false||typeof result.message!=='string'||!result.message.trim())throw Error('Invalid simulated client');const normalized=result.message.trim().toLowerCase().replace(/\s+/g,' ');if(seenReplies.has(normalized))throw Error('Повтор відповіді клієнта — можливий цикл');seenReplies.add(normalized);input.value=result.message;input.disabled=false;send.disabled=false;send.click();}catch(e){if(active()){sandboxStatus.textContent='Автотест зупинено: '+e.message;log(sandboxStatus.textContent);choices.replaceChildren();}}})();return;}
    if(n.kind==='wait'&&n.response_timeout_seconds>0){const seconds=Math.min(cap,n.response_timeout_seconds);log('Очікування: '+seconds+' сек');timer=setTimeout(()=>{if(active()){choices.replaceChildren();sandboxStatus.textContent='Час очікування вичерпано.';log('Час вичерпано. Тест зупинено.');}},seconds*1000);}
    return;
   }
   if(links.length!==1){log('Помилка: потрібен один наступний блок.');return;}
   const seconds=automatic?0:Math.min(cap,Math.max(0,Number(n.delay_seconds)||0));
   timer=setTimeout(async()=>{if(!active())return;
    if(n.kind==='message'||n.kind==='question'){
     sandboxStatus.textContent='AI формує повідомлення спеціаліста…';controller=new AbortController();
     try{
      const response=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid)+'/adaptive-sandbox',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CRM-Local-Session':'1'},signal:controller.signal,body:JSON.stringify({node_id:id,message:'Сформуй клієнтське повідомлення для поточного блока.',render_node:true,history,conversation_state:conversationState,task:additionalTask.value})});
      if(!response.ok)throw Error('HTTP '+response.status);
      const result=await response.json();if(!active())return;
      if(result.sandbox!==true||result.outbound!==false||typeof result.response_draft!=='string')throw Error('Invalid sandbox message');
      conversationState=result.conversation_state||conversationState;if(result.response_draft.trim()){bubble('assistant',result.response_draft);remember('assistant',result.response_draft);}
     }catch(e){if(active()){sandboxStatus.textContent='Помилка генерації повідомлення: '+e.message;log(sandboxStatus.textContent);}return;}
    }
    visit(links[0].to);
   },seconds*1000);
  };
  visit('campaign_0');
 };
 testBox.id='crm-campaign-test-panel-v1';
 testBox.style.cssText+='background:#eff6ff;border:2px solid #2563eb;scroll-margin-top:20px';
 testBox.append($('h4','AI Sandbox — тестування воронки без розсилки'),$('p','Авторський стиль підключається автоматично. AI визначає задачу за графом кампанії.'),currentTask,field('Додаткова задача для поточного AI-кроку (необов’язково)',additionalTask),field('Максимальна тестова пауза, секунд (180 = 3 хв)',testSeconds),field('Сценарій автоматичного тесту',scenario),btn('▶ Автоматичний прогін',()=>start(true)),btn('▶ Ручний тест',()=>start(false)),btn('■ Зупинити тест',()=>{stop();testLog.textContent+='\nТест зупинено.'}),chat,sandboxStatus,choices);const diagnostics=$('details');diagnostics.append($('summary','Технічний журнал переходів'),testLog);testBox.append(diagnostics);testBox.hidden=true;testBox.style.setProperty('display','none','important');

 const linkTools=style($('div'),'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0');connectTo=select([], '',()=>{});edgeLabel=select([['далі','далі'],['A','A / позитивна'],['B','B / негативна'],['інше','інше / невідомо'],['відповідь','відповідь']], 'далі',()=>{});
 const refreshLink=()=>{connectTo.replaceChildren();nodes.forEach(n=>{const o=$('option',n.id+' · '+n.kind);o.value=n.id;connectTo.append(o)})};
 linkTools.append($('span','З вибраного блока →'),connectTo,edgeLabel,btn('З’єднати',()=>{if(!chosen||chosen===connectTo.value){notify('Оберіть два різні блоки.');return}if(edges.some(e=>e.from===chosen&&e.to===connectTo.value&&e.label===edgeLabel.value)){notify('Такий зв’язок уже є.');return}edges.push({from:chosen,to:connectTo.value,label:edgeLabel.value});dirty=true;draw()}));linkTools.id='crm-canvas-link-tools';panel.append(linkTools);
 const layout=style($('div'),'display:grid;grid-template-columns:230px minmax(0,1fr) 290px;gap:12px;align-items:start');const viewport=style($('div'),'overflow:auto;max-width:100%;height:clamp(470px,65vh,900px);border:1px solid #cbd5e1;border-radius:10px;background:#f8fafc');canvas=style($('div'),'width:1800px;height:1100px;position:relative');svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('width','1800');svg.setAttribute('height','1100');svg.style.cssText='position:absolute;inset:0;pointer-events:none';const defs=document.createElementNS('http://www.w3.org/2000/svg','defs');const marker=document.createElementNS('http://www.w3.org/2000/svg','marker');marker.setAttribute('id','cc-arrow');marker.setAttribute('markerWidth','8');marker.setAttribute('markerHeight','8');marker.setAttribute('refX','7');marker.setAttribute('refY','3');marker.setAttribute('orient','auto');const arrow=document.createElementNS('http://www.w3.org/2000/svg','path');arrow.setAttribute('d','M0,0 L0,6 L7,3 z');arrow.setAttribute('fill','#64748b');marker.append(arrow);defs.append(marker);svg.append(defs);canvas.append(svg);
 // crm-canvas-navigation-v8: keep the scroll area in sync with scaled content.
 const canvasBounds=style($('div'),'position:relative;width:1800px;height:1100px');
 ccCanvasBounds=canvasBounds;canvasZoom=1;
 canvas.style.transformOrigin='0 0';canvasBounds.append(canvas);viewport.append(canvasBounds);
 const applyZoom=(value,clientX,clientY)=>{
   const before=ccSafeZoom(canvasZoom),after=ccSafeZoom(value);
   const rect=viewport.getBoundingClientRect();
   const px=Number.isFinite(clientX)?clientX-rect.left-viewport.clientLeft:0;
   const py=Number.isFinite(clientY)?clientY-rect.top-viewport.clientTop:0;
   const localX=(viewport.scrollLeft+px)/before,localY=(viewport.scrollTop+py)/before;
   canvasZoom=after;ccSyncCanvasBounds();
   viewport.scrollLeft=localX*after-px;viewport.scrollTop=localY*after-py;
   zoomReadout.textContent=Math.round(after*100)+'%';
 };
 const zoomReadout=$('span','100%');zoomReadout.style.cssText='font-size:12px;font-weight:600;min-width:42px;text-align:center';
 const zoomBar=style($('div'),'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:4px 0 10px');
 zoomBar.append(btn('−',()=>{const r=viewport.getBoundingClientRect();applyZoom(canvasZoom/1.2,r.left+r.width/2,r.top+r.height/2)}),zoomReadout,
   btn('+',()=>{const r=viewport.getBoundingClientRect();applyZoom(canvasZoom*1.2,r.left+r.width/2,r.top+r.height/2)}),
   btn('100%',()=>{const r=viewport.getBoundingClientRect();applyZoom(1,r.left+r.width/2,r.top+r.height/2)}),
   btn('Показати весь граф',()=>{
     if(!nodes.length){applyZoom(1);return;}
     if(!viewport.clientWidth||!viewport.clientHeight)return;
     const cards=Array.from(canvas.querySelectorAll('.cc-node'));
     const left=Math.min(...nodes.map(n=>n.x)),top=Math.min(...nodes.map(n=>n.y));
     const right=Math.max(...nodes.map(n=>n.x+220)),bottom=Math.max(...nodes.map(n=>n.y+(cards.find(c=>c.dataset.id===n.id)?.offsetHeight||120)));
     const r=viewport.getBoundingClientRect();
     applyZoom(Math.min(1,(viewport.clientWidth-48)/(right-left),(viewport.clientHeight-48)/(bottom-top)),r.left,r.top);
     viewport.scrollLeft=Math.max(0,left*canvasZoom-24);viewport.scrollTop=Math.max(0,top*canvasZoom-24);
   }),
   $('span','Середня кнопка миші — переміщення · ⌘ + коліщатко — масштаб'));
 zoomBar.querySelectorAll('button')[3].id='crm-canvas-fit-graph';
 zoomBar.lastChild.style.cssText='font-size:12px;color:#475569';
 zoomBar.id='crm-canvas-zoom-bar';panel.append(zoomBar);
 viewport.addEventListener('wheel',ev=>{
   if(!ev.metaKey)return; // ordinary wheel still scrolls normally
   ev.preventDefault();
   const factor=Math.exp(-ev.deltaY*0.0015);
   applyZoom(canvasZoom*factor,ev.clientX,ev.clientY);
 },{passive:false});
 let pan=null;
 viewport.addEventListener('pointerdown',ev=>{
   if(ev.button!==1)return;
   ev.preventDefault();ev.stopPropagation();
   pan={id:ev.pointerId,x:ev.clientX,y:ev.clientY,left:viewport.scrollLeft,top:viewport.scrollTop};
   viewport.setPointerCapture(ev.pointerId);viewport.style.cursor='grabbing';
 });
 viewport.addEventListener('pointermove',ev=>{
   if(!pan||ev.pointerId!==pan.id)return;
   viewport.scrollLeft=pan.left-(ev.clientX-pan.x);
   viewport.scrollTop=pan.top-(ev.clientY-pan.y);
 });
 const stopPan=ev=>{if(!pan||ev.pointerId!==pan.id)return;pan=null;viewport.style.cursor='';if(viewport.hasPointerCapture(ev.pointerId))viewport.releasePointerCapture(ev.pointerId)};
 viewport.addEventListener('pointerup',stopPan);viewport.addEventListener('pointercancel',stopPan);
 viewport.addEventListener('auxclick',ev=>{if(ev.button===1)ev.preventDefault()});

 canvas.addEventListener('dragover',e=>{if(Array.from(e.dataTransfer.types).includes('application/x-crm-block'))e.preventDefault()});
 canvas.addEventListener('drop',e=>{const k=e.dataTransfer.getData('application/x-crm-block');if(!kinds.some(x=>x[0]===k))return;e.preventDefault();if(nodes.length>=100)return notify('Ліміт 100 блоків');const r=canvas.getBoundingClientRect();const n=makeNode(allocateId(),k,Math.max(0,Math.min(ccCanvasWidth-250,(e.clientX-r.left)/canvasZoom)),Math.max(0,Math.min(ccCanvasHeight-150,(e.clientY-r.top)/canvasZoom)));nodes.push(n);chosen=n.id;dirty=true;renderEditor();draw()});
 editor=style($('aside'),'display:flex;flex-direction:column;gap:10px;padding:12px;border:1px solid #cbd5e1;border-radius:10px;max-height:65vh;overflow:auto;min-width:0');layout.append(palette,viewport,editor);panel.append(layout);testBox.id='crm-canvas-legacy-sandbox';panel.append(testBox);
 const graphTools=$('details');graphTools.id='crm-canvas-graph-tools';graphTools.style.cssText='margin-top:12px;border:1px solid #e2e8f0;border-radius:8px;padding:8px';graphTools.append($('summary','Зв’язки та імпорт / експорт'));table=$('div');graphTools.append(table);const bottom=style($('div'),'display:flex;gap:10px;flex-wrap:wrap;margin-top:12px');const pick=$('input');pick.type='file';pick.accept='.json,application/json';pick.style.display='none';pick.addEventListener('change',()=>{loadFile(pick.files[0]);pick.value=''});
 bottom.append(btn('💾 Експорт JSON',download),btn('📂 Імпорт JSON',()=>pick.click()),btn('Очистити карту',()=>{if(!confirm('Очистити всю карту?'))return;nodes=[];edges=[];graphEntry=null;channelEntries=null;chosen='';dirty=true;renderEditor();draw()}),pick);graphTools.append(bottom);panel.append(graphTools);status=style($('p','Оберіть сценарій або створіть новий граф.'),'font-size:13px;color:#475569');panel.append(status);
 studio.append(panel);const observer=new MutationObserver(()=>{if(panel.isConnected)refreshLink()});observer.observe(canvas,{childList:true});refreshLink();renderEditor();draw();
 return true; // crm-canvas-visibility-v7: single global open handler below
};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{try{mount()}catch(e){console.error('[CRM canvas init]',e)}});else {try{mount()}catch(e){console.error('[CRM canvas init]',e)}}
// Save As snapshots the CURRENT editor, not the last stored graph.
const ccScenarioSnapshot=()=>JSON.stringify({...entryFields(),nodes,edges,channel:channel.value});
const ccSaveScenarioAs=async(panel,save,saveAs)=>{
 const sourceId=panel.dataset.campaignId;
 if(!sourceId||save.disabled||saveAs.disabled)return;
 if(ccPdfPending.size)return notify('Дочекайтеся завершення завантаження PDF.');
 if(!valid())return alert('Перевірте зв’язки між блоками');
 if(nodes.some(n=>['message','question'].includes(n.kind)&&!String(n.text||'').trim()))return alert('Кожен етап має мати ціль AI або текстову інструкцію.');
 const value=prompt('Назва нового сценарію (оригінал не зміниться)',(flowTitle?.value||'Сценарій')+' — копія');
 if(value===null)return;
 const title=value.trim();
 if(title.length<3||title.length>200)return alert('Назва має містити від 3 до 200 символів.');
 if(nodes.some(n=>n.attachment)&&!confirm('Назви вкладень збережуться, але самі файли поки залишаються лише локально у браузері. Зберегти новий сценарій?'))return;
 const submitted=ccScenarioSnapshot();
 save.disabled=saveAs.disabled=true;
 try{
  const path='/api/crm/marketing-wizard/v3/constructor-drafts/'+encodeURIComponent(sourceId)+'/save-as';
  const response=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1','Content-Type':'application/json'},body:JSON.stringify({title,...JSON.parse(submitted)})});
  if(!response.ok)throw Error('HTTP '+response.status+' '+(await response.text()).slice(0,250));
  const draft=await response.json();
  if(!draft.saved||draft.outbound!==false||!draft.id||draft.id===sourceId||draft.source_campaign_id!==sourceId)throw Error('Сервер не підтвердив створення нового сценарію.');
  // If the operator edited the canvas during the request, keep those later
  // edits with the source. Never mark them saved in the copy or overwrite them.
  const activate=panel.isConnected&&panel.dataset.campaignId===sourceId&&ccScenarioSnapshot()===submitted;
  if(activate){
   panel.dataset.campaignId=String(draft.id);
   flowTitle.value=draft.title;
   panel.querySelector('h3').textContent='Конструктор · '+draft.title;
   dirty=false;simulationView=null;
   panel.querySelector('#crm-graph-simulation-v1')?.querySelector('button')?.click();
   try{localStorage.setItem('crm.constructor.lastDraft',String(draft.id));}catch(_){}
  }
  panel.dispatchEvent(new CustomEvent('crm-scenario-saved-as',{bubbles:true,detail:{draft,activate}}));
  if(panel.dataset.campaignId===sourceId||activate)notify(activate?'Новий сценарій «'+draft.title+'» збережено. Оригінал не змінено.':'Копію «'+draft.title+'» збережено. Пізніші правки залишилися незбереженими в оригіналі.');
 }catch(err){notify('Не вдалося зберегти новий сценарій: '+err.message);}
 finally{save.disabled=saveAs.disabled=false;}
};

// crm-canvas-open-lifecycle-v6: lazy mount with visible diagnostics.
// Embed the existing technical canvas in the selected campaign editor.
// Its media attachments are still browser-local until server storage is implemented.
window.crmCampaignCanvasForDraft=async(draft,host)=>{
 try{
  if(!draft||!draft.id||!host)throw Error('Не обрано кампанію');
  if(!document.getElementById(rootId))mount();
  const panel=document.getElementById(rootId);
  if(!panel)throw Error('Canvas не завантажено');
  const changedDraft=panel.dataset.campaignId!==String(draft.id);
  let loadedSavedGraph=false;
  if(changedDraft){
   if(ccPdfPending.size||panel.querySelector('#crm-campaign-technical-save-v3')?.disabled){notify('Дочекайтеся завершення збереження сценарію.');return false;}
   if(dirty&&panel.dataset.campaignId&&!confirm('Є незбережені зміни технічної воронки. Перейти до іншої кампанії без збереження?'))return false;
   let savedGraph=null;
   try{
     const response=await ccFetchJson('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(draft.id)+'/technical-graph');
     savedGraph=response.graph;loadedSavedGraph=Boolean(savedGraph);
     channel.value=response.channel||draft.channel||"all";
   }catch(err){console.warn('[CRM technical graph load]',err);throw Error('Не вдалося перевірити збережену воронку: '+err.message)}
   const blocks=Array.isArray(draft.blocks)?draft.blocks:[];
   const texts=[blocks[3]?.text,blocks[5]?.text,blocks[2]?.text,blocks[6]?.text];
   const specs=[
    ['message','Перше повідомлення',texts[0]],
    ['wait','Очікування відповіді','Очікувати вхідне повідомлення Instagram / Telegram'],
    ['branch','Реакція клієнта','Зацікавлений / заперечення / відмова / невідомо'],
    ['message','Відповідь на заперечення',texts[1]],
    ['message','Пропозиція',texts[2]],
    ['message','Заклик до дії',texts[3]],
    ['end','Завершення','Зупинити сценарій або передати спеціалісту']
   ];
   const stageGoals=[
    'Почати природну розмову зі знайомим CRM-контактом, без зайвого представлення.',
    'Дочекатися реальної відповіді, не надсилати повторного повідомлення без підстав.',
    'Визначити намір і питання клієнта, відповісти на останнє питання та вибрати доречний напрям.',
    'Зрозуміти сумнів клієнта, відповісти конкретно за базою знань, не повторювати раніше пояснене.',
    'Пояснити користь і межі продукту відповідно до потреби, ненав’язливо запропонувати консультацію.',
    'Якщо клієнт готовий, пояснити мету консультації та запитати зручну дату; при прямій готовності купити перейти до перевірених умов оплати.',
    'Поважати відмову або завершити після узгодженого наступного кроку.'
   ];
   nodes=specs.map(([kind,title,body],i)=>({...makeNode('campaign_'+i,kind,40+(i%3)*310,55+Math.floor(i/3)*175),title,text:String(body||title),goal:stageGoals[i]}));
   edges=[
    {from:'campaign_0',to:'campaign_1',label:'відправлено'},
    {from:'campaign_1',to:'campaign_2',label:'отримано відповідь'},
    {from:'campaign_2',to:'campaign_3',label:'заперечення'},
    {from:'campaign_2',to:'campaign_4',label:'зацікавленість'},
    {from:'campaign_2',to:'campaign_6',label:'відмова'},
    {from:'campaign_3',to:'campaign_1',label:'очікувати'},
    {from:'campaign_4',to:'campaign_5',label:'далі'},
    {from:'campaign_5',to:'campaign_6',label:'кінець'}
   ];
   if(savedGraph){
     if(!Array.isArray(savedGraph.nodes)||!Array.isArray(savedGraph.edges))throw Error('Некоректна збережена воронка');
     nodes=ccNormalizeNodes(savedGraph.nodes);edges=savedGraph.edges;
   }
   channelEntries=savedGraph?.entries||null;testChannel=Object.keys(channelEntries||{})[0]||'telegram';graphEntry=savedGraph?.start||null;next=nodes.length+1;chosen=nodes[0]?.id||'';
   panel.dataset.campaignId=String(draft.id);
   dirty=false;
  }
  const universal=host.dataset.constructorWorkspace==='1';
  if(!universal)await ccTriggerEditor(draft,panel.querySelector('#crm-instagram-trigger'));
  pendingConnection=null;panel.dataset.universal=universal?'1':'0';
  for(const id of ['crm-canvas-legacy-meta','crm-instagram-trigger','crm-canvas-legacy-groups','crm-canvas-legacy-sandbox','crm-canvas-legacy-quick','crm-canvas-link-tools']){const el=panel.querySelector('#'+id);if(el){if(universal)el.style.setProperty('display','none','important');else el.style.removeProperty('display');}}
  ccAudienceNote.hidden=universal;
  panel.querySelector('h3').textContent=universal?'Конструктор · '+draft.title:'🗺 Адаптивна карта діалогу · чернетка';
  panel.querySelector('h3').nextElementSibling.textContent=universal?'Додавайте блоки з бібліотеки, з’єднуйте їх та налаштовуйте кожен окремо.':'Перетягуйте етапи діалогу та налаштовуйте переходи.';
  if(!channel.dataset.persistInstalled){
    channel.dataset.persistInstalled='1';
    channel.addEventListener('change',async()=>{
      const cid=panel.dataset.campaignId, selected=channel.value;
      if(!cid||panel.dataset.universal==='1')return;
      channel.disabled=true;
      try{
        const url='/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid);
        const response=await fetch(url+'/channel',{method:'PUT',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1','Content-Type':'application/json'},body:JSON.stringify({channel:selected})});
        if(!response.ok)throw Error('HTTP '+response.status+' '+await response.text());
        const verified=await ccFetchJson(url+'/technical-graph');
        if(verified.channel!==selected)throw Error('Канал не підтверджено сервером');
        notify('Канал збережено в CRM: '+verified.channel);
      }catch(e){notify('Помилка збереження каналу: '+e.message);}
      finally{channel.disabled=false;}
    });
  }
  simulationView=null;
  host.append(panel);panel.hidden=false;
  panel.style.setProperty('display','block','important');
  if(flowTitle)flowTitle.value=draft.title||'';
  if(product)product.value=draft.product_id||'';
  if(segment&&['cold','warm'].includes(draft.audience))segment.value=draft.audience;
  renderEditor();draw();
  if(changedDraft)notify(loadedSavedGraph?'Завантажено збережений граф.':'Граф ще не збережено. Збережіть його перед запуском.');
  if(changedDraft)requestAnimationFrame(()=>{if(panel.isConnected&&panel.dataset.campaignId===String(draft.id))panel.querySelector('#crm-canvas-fit-graph')?.click();});
  let save=panel.querySelector('#crm-campaign-technical-save-v3');
  if(!save){
    save=btn('💾 Зберегти технічну воронку в CRM',async()=>{
      const campaignId=panel.dataset.campaignId;
      if(!campaignId)return alert('Спочатку відкрийте кампанію');
      if(ccPdfPending.size)return notify('Дочекайтеся завершення завантаження PDF.');
      if(!valid())return alert('Перевірте зв’язки між блоками');
      if(nodes.some(n=>['message','question'].includes(n.kind)&&!String(n.text||'').trim()))return alert('Кожен етап має мати ціль AI або текстову інструкцію.');
      const saveAsButton=panel.querySelector('#crm-campaign-technical-save-as-v1');
      save.disabled=true;if(saveAsButton)saveAsButton.disabled=true;
      const submitted=ccScenarioSnapshot();
      try{
        const response=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(campaignId)+'/technical-graph',{
          method:'PUT',credentials:'same-origin',
          headers:{'X-CRM-Local-Session':'1','Content-Type':'application/json'},
          body:submitted
        });
        if(!response.ok)throw Error('HTTP '+response.status+' '+(await response.text()).slice(0,250));
        dirty=ccScenarioSnapshot()!==submitted;
        panel.dispatchEvent(new CustomEvent('crm-scenario-graph-saved',{bubbles:true,detail:{campaignId}}));
        if(channelEntries){notify('Багатоканальний граф збережено. Реальний запуск заблоковано.');return;}
        const previewResponse=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(campaignId)+'/graph-compile-preview',{
          credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}
        });
        const preview=await previewResponse.json().catch(()=>({}));
        if(!previewResponse.ok){
          notify('Граф збережено, але перевірка не пройдена: '+(preview.detail||('HTTP '+previewResponse.status))+'. Запуск заблоковано.');
        }else{
          notify('Єдиний адаптивний граф збережено і перевірено: '+preview.node_count+' етапів, '+preview.edge_count+' переходів. AI Sandbox читає ці цілі й переходи; LIVE окремо погоджується.');
        }
      }catch(err){notify('Помилка збереження: '+err.message)}
      finally{save.disabled=false;if(saveAsButton)saveAsButton.disabled=false}
    });
    save.id='crm-campaign-technical-save-v3';
    panel.append(save);
  }
  let saveAs=panel.querySelector('#crm-campaign-technical-save-as-v1');
  if(!saveAs){
   saveAs=btn('Зберегти сценарій як…',()=>ccSaveScenarioAs(panel,save,saveAs));
   saveAs.id='crm-campaign-technical-save-as-v1';
   saveAs.title='Зберегти поточні блоки та зв’язки під новою назвою без зміни оригіналу';
   panel.append(saveAs);
  }
  saveAs.hidden=!universal;
  if(!panel.querySelector('#crm-regenerate-graph-copy')){
    const generate=async(rebuild,regenerate)=>{
      if(dirty)return notify('Спочатку збережіть поточний граф.');
      if(!confirm(rebuild?'Перебудувати весь граф, тексти та таймінг за стратегією? Наявні вкладення блоків не переносяться.':'Оновити тексти всіх блоків за стратегією кампанії? Зв’язки та таймінг залишаться без змін.'))return;
      const cid=panel.dataset.campaignId, fingerprint=JSON.stringify({nodes,edges});
      regenerate.disabled=true;
      try{
        const response=await fetch('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid)+'/regenerate-graph-copy?rebuild='+String(rebuild),{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}});
        if(!response.ok)throw Error('HTTP '+response.status+' '+(await response.text()).slice(0,250));
        const result=await response.json();
        if(panel.dataset.campaignId!==cid||dirty||JSON.stringify({nodes,edges})!==fingerprint)throw Error('Граф змінився під час генерації.');
        if(result.outbound!==false||!Array.isArray(result.graph?.nodes))throw Error('Некоректний результат');
        nodes=ccNormalizeNodes(result.graph.nodes);edges=result.graph.edges;chosen=nodes[0]?.id||'';next=nodes.length+1;dirty=true;renderEditor();draw();
        notify('AI узгодив адаптивні цілі й тексти зі стратегією. Зберігаємо єдиний граф…');
        panel.querySelector('#crm-campaign-technical-save-v3').click();
      }catch(e){notify('Помилка генерації: '+e.message)}
      finally{regenerate.disabled=false}
    };
    const regenerate=btn('✨ Узгодити цілі та приклади відповідей зі стратегією',()=>generate(false,regenerate));
    const rebuild=btn('✨ AI: перебудувати адаптивний граф та переходи',()=>generate(true,rebuild));
    rebuild.id='crm-rebuild-graph-copy';save.before(rebuild);
    regenerate.id='crm-regenerate-graph-copy';save.before(regenerate);
  }
  for(const id of ['crm-rebuild-graph-copy','crm-regenerate-graph-copy']){const el=panel.querySelector('#'+id);if(el)el.hidden=universal;}
  save.textContent=universal?'💾 Зберегти сценарій':'💾 Зберегти технічну воронку в CRM';
  if(!panel.querySelector('#crm-graph-simulation-v1')){
    const host=$('div');host.id='crm-graph-simulation-v1';host.style.cssText='padding:12px;border:1px solid #cbd5e1;border-radius:8px;margin:6px 0;max-height:420px;overflow:auto';host.hidden=true;host.style.setProperty('display','none','important');
    host.append($('h3','Тестування графа без відправлень'),btn('✕ Закрити тест',()=>{simulationView=null;host.hidden=true;host.style.setProperty('display','none','important');draw();}));
    const output=$('div'), controls=$('div');
    const entry=$('select');
    const refreshEntry=()=>{const old=effectiveEntry();entry.replaceChildren();if(channelEntries){for(const ch of Object.keys(channelEntries)){const o=$('option',ch);o.value=ch;entry.append(o)}if(!channelEntries[testChannel])testChannel=Object.keys(channelEntries)[0];entry.value=testChannel;return;}for(const n of nodes){const o=$('option',n.id+' · '+(kinds.find(k=>k[0]===n.kind)?.[1]||n.kind));o.value=n.id;entry.append(o)}if(nodes.some(n=>n.id===old))entry.value=old;else if(nodes.some(n=>n.id==='campaign_0'))entry.value='campaign_0';};
    const observer=new MutationObserver(refreshEntry);observer.observe(canvas,{childList:true});refreshEntry();
    entry.addEventListener('change',()=>{if(channelEntries){testChannel=entry.value;simulationView=null;draw();}else{graphEntry=entry.value;dirty=true;}controls.replaceChildren();output.replaceChildren($('p','Точку входу змінено. Почніть тест заново.'));});
    host.append(field('Точка входу графа',entry));
    let events=[], snapshot='', current=null, busy=false, automatic=false, timer=null, generation=0;
    const stopAuto=()=>{automatic=false;generation++;clearTimeout(timer);timer=null;};
    const autoButton=btn('▶ Автоматична симуляція',()=>{if(busy)return;stopAuto();automatic=true;void run(true);});autoButton.id='crm-graph-auto';
    const stopButton=btn('■ Зупинити симуляцію',()=>{stopAuto();output.append($('p','Автоматичний режим зупинено. Можна продовжити покроково.'));});
    host.append(autoButton,stopButton);
    host.querySelector('button').addEventListener('click',stopAuto);
    entry.addEventListener('change',stopAuto);
    const sessionKey=()=>panel.dataset.campaignId;
    const run=async(reset=false)=>{
      if(busy)return;
      busy=true;controls.replaceChildren();const token=generation,campaign=sessionKey();
      try{
        const graph={...entryFields(),nodes,edges};
        const fingerprint=JSON.stringify(graph);
        if(reset){events=[];snapshot=fingerprint;simulationView=null;draw();}
        if(snapshot!==fingerprint)throw Error('Граф змінено. Почніть тест заново.');
        const result=await ccFetchJson('/api/crm/marketing-wizard/v3/graph-simulate','POST',{graph,events,...(channelEntries?{channel:testChannel}:{})});
        if(result.simulation!==true||result.external_effects!==false)throw Error('Непідтверджений режим симуляції');
        if(JSON.stringify({...entryFields(),nodes,edges})!==fingerprint)throw Error('Граф змінено під час тесту.');
        if(token!==generation||campaign!==sessionKey()||host.style.display==='none')return;
        current=result.node_id;
        simulationView={...result,fingerprint};draw();
        output.replaceChildren($('strong','Поточний блок: '+simTitle(current)+' · '+simStatus(result.status)));
        for(const row of result.trace){const detail=$('details');detail.append($('summary',simTitle(row.node_id)+' → '+simStatus(row.outcome.status)+(row.outcome.next_node?' → '+simTitle(row.outcome.next_node):'')),style($('pre',JSON.stringify({input:row.input,outcome:row.outcome},null,2)),'white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px'));output.append(detail);}
        const node=nodes.find(n=>n.id===current);
        if(node?.kind==='presentation'){output.append($('p',node.text||'Презентація'));if(ccPresentationMode(node)==='pdf'&&node.config?.pdf_asset_id)output.append(ccPdfLink(node.config.pdf_asset_id,'📄 '+node.config.pdf_filename));else if(ccPresentationMode(node)==='link')output.append($('p',node.config?.url||''));}
        if(result.step_limit_reached||events.length>=100){stopAuto();output.append($('p','Досягнуто ліміту 100 кроків симуляції.'));return;}
        if(!node||result.status==='completed'){stopAuto();return;}
        const choices=[];
        const add=(label,event)=>{choices.push(event);controls.append(btn(label,()=>{if(busy)return;const resume=automatic;stopAuto();automatic=resume;events.push(event);void run()}));};
        if(['message','question','presentation'].includes(node.kind))add('Імітувати погоджену доставку',{event:'approved_delivery',approved:true});
        if(node.kind==='wait')add('Імітувати вхідну відповідь',{event:'verified_inbound'});
        if(node.kind==='manual_trigger')add('Імітувати ручний запуск',{event:'manual_start',approved:true});
        if(node.kind==='approval')add('Імітувати погодження',{event:'operator_approval',approved:true});
        if(['human_handoff','manual_sale'].includes(node.kind))add('Підтвердити завершення етапу спеціаліста',{event:'specialist_completed',approved:true});
        if(blockMeta.get(node.kind)?.simulation_only)add('Імітувати успіх бізнес-операції',{event:'mock_business_success',approved:true});
        if(node.kind==='branch')for(const edge of edges.filter(e=>e.from===current))add(edge.label,{event:'operator_classification',approved:true,branch_label:edge.label});
        if(automatic){if(choices.length===1&&node.kind!=='branch'){timer=setTimeout(()=>{if(!automatic||token!==generation||campaign!==sessionKey()||host.style.display==='none'||!host.isConnected)return;if(snapshot!==simFingerprint()){stopAuto();output.append($('p','Граф змінено. Почніть тест заново.'));return;}events.push(choices[0]);void run();},650);}else if(choices.length>0){output.append($('p','Оберіть тестову гілку. Після вибору автоматична симуляція продовжиться.'));}else{stopAuto();output.append($('p','Для цього блока немає доступної тестової події.'));}}
      }catch(e){stopAuto();simulationView=null;draw();output.replaceChildren($('p','Тест зупинено: '+e.message))}
      finally{busy=false}
    };
    const validateButton=btn('Перевірити структуру',async()=>{if(busy)return;busy=true;try{const result=await ccFetchJson('/api/crm/marketing-wizard/v3/graph-simulate','POST',{graph:{...entryFields(),nodes,edges},events:[]});output.replaceChildren($('p','Структура валідна · '+(result.routes?Object.keys(result.routes).join(', '):result.status)));}catch(e){output.replaceChildren($('p','Помилка структури: '+e.message));}finally{busy=false;controls.replaceChildren();}});validateButton.id='crm-graph-validate';const testButton=btn('Почати тест заново',()=>{if(busy)return;stopAuto();void run(true);});testButton.id='crm-graph-test';host.append(validateButton,testButton,controls,output);
    const allTestButton=btn('Тестувати весь сценарій',async()=>{
      if(busy)return;stopAuto();busy=true;controls.replaceChildren();
      const fingerprint=simFingerprint(), campaign=sessionKey();
      try{
        const result=await ccFetchJson('/api/crm/marketing-wizard/v3/graph-test-all','POST',{graph:JSON.parse(fingerprint)});
        if(fingerprint!==simFingerprint()||campaign!==sessionKey())throw Error('Граф змінено');
        if(result.simulation!==true||result.external_effects!==false)throw Error('Непідтверджена симуляція');
        simulationView={fingerprint,trace:[],coverage:Object.values(result.routes).flatMap(r=>r.covered),status:'coverage'};draw();
        output.replaceChildren($('p',result.passed?'PASS — усі переходи перевірено':'FAIL — є помилки переходів'));
        for(const [ch,r] of Object.entries(result.routes)){
          output.append($('p',ch+' · блоки '+r.nodes_tested+'/'+r.nodes_total+' · переходи '+r.edges_tested+'/'+r.edges_total));
          for(const e of r.failures)output.append($('p','Помилка: '+e.from+' → '+e.to+' ('+e.label+')'));
        }
        output.append($('small','Симуляція переходів, без реальних бізнес-операцій.'));
      }catch(e){output.replaceChildren($('p','Помилка тесту: '+e.message));}finally{busy=false;}
    });allTestButton.id='crm-graph-test-all';host.append(allTestButton);
    host.append(btn('Перевірити готовність до виконання',async()=>{
      if(busy)return;
      busy=true;controls.replaceChildren();
      const fingerprint=JSON.stringify({...entryFields(),nodes,edges});
      try{
        const result=await ccFetchJson('/api/crm/marketing-wizard/v3/graph-readiness','POST',{graph:JSON.parse(fingerprint)});
        if(fingerprint!==JSON.stringify({...entryFields(),nodes,edges}))throw Error('Граф змінено. Повторіть перевірку.');
        output.replaceChildren($('p','Структура валідна'),$('p',result.manual_execution_ready?'Ручне виконання: доступне за погодженням':'Ручне виконання: є непідключені адаптери'),$('p','Автоматичне виконання: '+(result.automatic_execution_ready?'готове':'заблоковано')));
        for(const blocker of result.blockers||[])output.append(btn(blocker.node_id+' · '+(kinds.find(k=>k[0]===blocker.kind)?.[1]||blocker.kind)+' — адаптер не підключено',()=>{chosen=blocker.node_id;renderEditor();draw();}));
      }catch(e){output.replaceChildren($('p','Перевірка не пройдена: '+e.message));}
      finally{busy=false;}
    }));
    panel.append(host);
  }
  let toolbar=panel.querySelector('#crm-constructor-toolbar');
  if(!toolbar){toolbar=style($('div'),'display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0');toolbar.id='crm-constructor-toolbar';panel.querySelector('#crm-canvas-zoom-bar').before(toolbar);
    const action=(label,id,scroll)=>btn(label,()=>{const target=panel.querySelector('#'+id);if(!target)return notify('Не знайдено команду: '+label);if(target.disabled)return notify('Команда вже виконується');if(scroll){const simulation=panel.querySelector('#crm-graph-simulation-v1');simulation.hidden=false;simulation.style.setProperty('display','block','important');toolbar.after(simulation);}target.click();});
    toolbar.append(action('✓ Перевірити граф','crm-graph-validate',true),action('▶ Тестувати без надсилання','crm-graph-test',true));
  }
  if(!toolbar.querySelector('#crm-sales-template')){
    const templates=[
      ['personal','Персональний продаж',['manual_trigger','message','wait','presentation','human_handoff','manual_sale','wayforpay_link','payment','end']],
      ['automatic','Автоматичний продаж',['manual_trigger','message','offer','wayforpay_link','payment','end']],
      ['hybrid','Гібридний продаж',['manual_trigger','message','wait','ai_analysis','human_handoff','manual_sale','wayforpay_link','payment','end']],
      ['gift','Продаж через подарунок',['manual_trigger','gift','message','offer','wayforpay_link','payment','end']],
      ['consultation','Продаж через консультацію',['manual_trigger','message','booking','consultation','manual_sale','wayforpay_link','payment','end']],
      ['ai','Продаж через AI',['manual_trigger','message','wait','ai_dialogue','offer','wayforpay_link','payment','end']],
      ['webinar','Продаж через вебінар',['manual_trigger','webinar','reminder','offer','wayforpay_link','payment','end']]
    ];
    const picker=$('select');picker.id='crm-sales-template';
    for(const [id,title] of [['','Оберіть шаблон продажу'],...templates.map(t=>t.slice(0,2))]){const o=$('option',title);o.value=id;picker.append(o);}
    const templateTools=$('details');templateTools.id='crm-canvas-template-tools';templateTools.append($('summary','Шаблони продажу'),picker,btn('Застосувати шаблон',()=>{
      const template=templates.find(t=>t[0]===picker.value);if(!template)return notify('Оберіть шаблон');
      if(!template[2].every(k=>blockMeta.has(k)))return notify('Каталог блоків ще не готовий');
      if(!confirm('Замінити поточне полотно шаблоном? Незаповнені параметри потрібно налаштувати перед збереженням.'))return;
      nodes=template[2].map((kind,i)=>makeNode('n'+(i+1),kind,40+(i%4)*300,50+Math.floor(i/4)*190));
      edges=nodes.slice(0,-1).map((n,i)=>({from:n.id,to:nodes[i+1].id,label:'далі'}));
      graphEntry=nodes[0].id;channelEntries=null;next=nodes.length+1;chosen=graphEntry;dirty=true;simulationView=null;renderEditor();draw();notify('Шаблон завантажено. Заповніть параметри блоків.');
    }));toolbar.append(templateTools);
  }
  toolbar.style.display=universal?'flex':'none';
  const simulationPanel=panel.querySelector('#crm-graph-simulation-v1');
  const graphTools=panel.querySelector('#crm-canvas-graph-tools');if(graphTools)graphTools.open=!universal;
  if(universal){
    toolbar.prepend(save,saveAs);toolbar.after(status);
    if(changedDraft){simulationPanel.querySelector('button')?.click();simulationPanel.hidden=true;}
  }else{
    panel.append(status,save,simulationPanel);simulationPanel.hidden=false;simulationPanel.style.removeProperty('display');
  }
  // Do not offer partial text sync: it overwrites legacy copy without
  // synchronizing graph edges and creates the false impression of execution.
  const obsoleteSync=panel.querySelector('#crm-campaign-sync-copy-v1');
  if(obsoleteSync)obsoleteSync.remove();
  // Constructor edits stay local until Save or Save As. The legacy marketing
  // editor retains its existing autosave. One interval for the singleton.
  if(!panel.dataset.autoSyncInstalled){
    panel.dataset.autoSyncInstalled='1';
    window.addEventListener('beforeunload',event=>{
      if(panel.dataset.universal==='1'&&panel.dataset.campaignId&&(dirty||ccPdfPending.size||panel.querySelector('#crm-campaign-technical-save-v3')?.disabled)){
        event.preventDefault();event.returnValue='';
      }
    });
    let lastFingerprint='',lastChanged=0;
    window.setInterval(()=>{
      if(!panel.isConnected||!panel.dataset.campaignId||!dirty)return;
      const fingerprint=JSON.stringify({campaign:panel.dataset.campaignId,...entryFields(),nodes,edges,channel:channel.value});
      if(fingerprint!==lastFingerprint){
        lastFingerprint=fingerprint;
        lastChanged=Date.now();
        notify(panel.dataset.universal==='1'?'Є незбережені зміни. Збережіть сценарій або створіть новий через «Зберегти сценарій як…».':'Зміни виявлено — автоматичне збереження через 1 секунду…');
        return;
      }
      if(panel.dataset.universal==='1'||Date.now()-lastChanged<1000)return;
      const saveButton=panel.querySelector('#crm-campaign-technical-save-v3');
      if(!saveButton||saveButton.disabled)return;
      // Clear only the timer checkpoint. The save handler clears dirty on success.
      lastChanged=Date.now()+30000;
      saveButton.click();
    },200);
  }
  return true;
 }catch(err){console.error('[CRM campaign technical editor]',err);alert('Помилка технічного редактора: '+err.message);return false}
};
window.crmCampaignCanvasCanRemoveDraft=cid=>{
 const panel=retainedCanvasPanel;
 return !panel||panel.dataset.campaignId!==cid||(!dirty&&!ccPdfPending.size&&!panel.querySelector('#crm-campaign-technical-save-v3')?.disabled);
};
window.crmCampaignCanvasForgetDraft=cid=>{
 const panel=retainedCanvasPanel;
 if(!panel||panel.dataset.campaignId!==cid)return;
 dirty=false;delete panel.dataset.campaignId;simulationView=null;
 panel.hidden=true;panel.style.setProperty('display','none','important');
};
window.crmCampaignFocusNode=async(draft,host,id)=>{
 const ok=await window.crmCampaignCanvasForDraft(draft,host);
 if(!ok||!nodes.some(n=>n.id===id))return false;
 chosen=id;renderEditor();draw();editor.scrollIntoView({behavior:'smooth',block:'center'});return true;
};
window.crmCampaignCanvasOpen=()=>{
  try {
    let panel=document.getElementById(rootId);
    if(!panel){mount();panel=document.getElementById(rootId)}
    if(!panel)throw new Error('Панель карти кампанії не створена');
    panel.hidden=false;
    panel.style.setProperty('display','block','important');
    panel.scrollIntoView({behavior:'smooth',block:'start'});
    if(getComputedStyle(panel).display==='none')throw new Error('CSS продовжує приховувати карту');
    console.info('[CRM canvas V7] OPENED');
  }catch(err){console.error('[CRM canvas V7]',err);alert('Помилка відкриття карти кампанії: '+(err?.message||String(err)))}
};
})();
