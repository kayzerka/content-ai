/* CRM AI Campaign Studio v1: opt-in analysis, drafts only, no sending */
(()=>{'use strict';
const marker='crm-ai-campaign-studio-v1';
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n};
const style=(n,css)=>{n.style.cssText=css;return n};
const api=async(path,payload)=>{
  const get=payload===undefined;
  const req=()=>fetch(path,{method:get?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:{'X-CRM-Local-Session':'1',...(get?{}:{'Content-Type':'application/json'})},...(get?{}:{body:JSON.stringify(payload)})});
  let r=await req();
  if(r.status===401){const s=await fetch('/api/crm/local-session',{method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'}});if(!s.ok)throw Error('CRM session '+s.status);r=await req()}
  if(!r.ok)throw Error('HTTP '+r.status+': '+(await r.text()).slice(0,200));return r.json();
};
const safe=(x)=>String(x??'');
const button=(text,cb)=>{const b=el('button',text);b.type='button';b.className='btn';b.addEventListener('click',cb);return b};
const formSelect=(values)=>{const s=el('select');s.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:8px';values.forEach(([v,t])=>{const o=el('option',t);o.value=v;s.append(o)});return s};
const init=()=>{
 const root=document.getElementById('funnels');if(!root||document.getElementById(marker))return;
 const panel=el('section');panel.id=marker;panel.style.cssText='background:white;border:1px solid #cbd5e1;border-radius:14px;padding:18px;margin:16px 0';
 panel.append(el('h3','✨ AI-розробка кампаній'));
 panel.append(style(el('p','Аналіз карток CRM → кандидати за каналом і статусом → AI-план для обраного ліда. Чернетки; без розсилок і автоматичного запуску.'),'color:#475569'));
 const bar=style(el('div'),'display:flex;gap:10px;flex-wrap:wrap;align-items:center');
 const channel=formSelect([['all','Instagram + Telegram'],['instagram','Instagram'],['telegram','Telegram']]);
 const group=formSelect([['all','Холодні + теплі'],['cold','Холодні'],['warm','Теплі']]);

  // CRM_CAMPAIGN_GROUP_FILTER_V2
  const productFilter=formSelect([
    ['all','Усі контакти'],
    ['known','Усі продуктові інтереси'],
    ['unknown','Продуктовий інтерес не визначено']
  ]);
  productFilter.setAttribute('aria-label','Продуктова група');
  const status=style(el('p','Оберіть фільтри та натисніть «Завантажити кандидатів». Жодного AI-запиту ще не виконано.'),'color:#475569');
 const tables=el('div');
 const products=el('div');
 const output=style(el('div'),'white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #e2e8f0;border-radius:10px;padding:12px;margin-top:12px;display:none');
 let candidates=[];let catalog=[];
  let crmGroups=[];let loaded=false;let revision=0;

  const isProduct=g=>
    ['confirmed_product','product_marker']
    .includes(String(g.category||''));

  const groupId=g=>
    'group:'+String(g.lifecycle)+':'+
    String(g.category)+':'+String(g.key);

  const members=g=>
    (Array.isArray(g.members)?g.members:[])
    .map(m=>String(m.contact_id||m.id||''))
    .filter(Boolean);

  const productGroups=()=>crmGroups.filter(isProduct);

  const refillGroups=()=>{
    const prior=productFilter.value;
    productFilter.replaceChildren();

    const add=(id,label)=>{
      const o=el('option',label);
      o.value=id;
      productFilter.append(o);
    };

    add('all','Усі контакти');
    add('known','Усі визначені продуктові інтереси');
    add('unknown','Продуктовий інтерес не визначено');

    const bv=productGroups().filter(g=>
      ['bv_session','bv_training']
      .includes(String(g.key).toLowerCase())
    );

    if(bv.length){
      add('family:bv','Божественне вирівнювання · усі');

      for(const g of bv){
        add(
          groupId(g),
          '↳ '+(
            String(g.key).toLowerCase()==='bv_session'
              ? 'Сеанси':'Навчання'
          )+' ('+g.count+')'
        );
      }
    }

    for(const g of productGroups()){
      if(bv.includes(g))continue;

      add(
        groupId(g),
        String(g.label||g.key)+' ('+g.count+') · '+
        (g.lifecycle==='warm'?'теплі':'холодні')
      );
    }

    if([...productFilter.options].some(o=>o.value===prior)){
      productFilter.value=prior;
    }
  };

  const matchesProduct=x=>{
    const value=productFilter.value;
    if(value==='all')return true;

    const id=String(x.id);
    const all=productGroups();

    if(value==='known'){
      return all.some(g=>members(g).includes(id));
    }

    if(value==='unknown'){
      return !all.some(g=>members(g).includes(id));
    }

    const chosen=value==='family:bv'
      ? all.filter(g=>
          ['bv_session','bv_training']
          .includes(String(g.key).toLowerCase()))
      : all.filter(g=>groupId(g)===value);

    return chosen.some(g=>members(g).includes(id));
  };

  const invalidate=()=>{
    revision++;
    loaded=false;
    candidates=[];
    tables.replaceChildren();
    status.textContent=
      'Фільтри змінено. Завантажте кандидатів повторно.';
  };

  [channel,group,productFilter].forEach(control=>
    control.addEventListener('change',invalidate)
  );
 // crm-ai-campaign-batch-v2: operator-triggered sequential planning, drafts only.
 const queuePanel=el('section');queuePanel.style.cssText='margin:16px 0;padding:14px;border:1px solid #cbd5e1;border-radius:12px';
 queuePanel.append(el('h4','AI-відбір для кампаній'));
 queuePanel.append(style(el('p','Спочатку завантажте кандидатів. AI-аналіз виконується лише після підтвердження, максимум 20 контактів за один запуск. Жодних розсилок.'),'color:#475569;font-size:13px'));
 const queueActions=style(el('div'),'display:flex;gap:10px;align-items:center;flex-wrap:wrap');
 const limitLabel=el('label','Контактів за запуск (1–20): ');
 const limitInput=el('input');limitInput.type='number';limitInput.min='1';limitInput.max='20';limitInput.value='10';limitInput.style.cssText='width:65px;padding:8px;border:1px solid #cbd5e1;border-radius:8px';limitLabel.append(limitInput);
 const queueStatus=style(el('p','AI-черга не запускалася.'),'color:#475569');
 const selectedTables=el('div');
 const selected=[];let busy=false;let cancelRequested=false;
 const stopBtn=button('Зупинити після поточного контакту',()=>{cancelRequested=true;queueStatus.textContent='Зупинка запитана; очікуємо завершення поточного AI-запиту.'});stopBtn.disabled=true;
 const renderSelected=()=>{
   selectedTables.replaceChildren();
   for(const type of ['cold','warm']){
     const records=selected.filter(x=>x.group===type);
     const sec=el('section');sec.append(el('h4',(type==='cold'?'Холодна кампанія':'Тепла кампанія')+' · '+records.length));
     const tbl=el('table');tbl.style.cssText='width:100%;border-collapse:collapse';
     const tr=el('tr');['Лід','Джерело','AI-статус','Результат'].forEach(x=>{const th=el('th',x);th.style.cssText='text-align:left;border-bottom:1px solid #ddd;padding:8px';tr.append(th)});tbl.append(tr);
     records.forEach(rec=>{
       const row=el('tr');const td=(value)=>{const c=el('td',value);c.style.cssText='padding:8px;border-bottom:1px solid #eee;vertical-align:top';row.append(c);return c};
       td(rec.name);td(rec.platforms);td(rec.status);
       const actions=td('');
       if(rec.data){actions.append(button('Переглянути AI-план',()=>show({contact_id:rec.id,group:rec.group,ai_result:rec.data,products:catalog.map(p=>({id:p.id,name:p.name,price_minor:p.price_minor,currency:p.currency}))})));}
       tbl.append(row);
     });sec.append(tbl);selectedTables.append(sec);
   }
 };
 // crm-ai-campaign-segmentation-v3: manual interest evidence review; no outbound actions.
 const interestPanel=el('section');interestPanel.style.cssText='margin:14px 0;padding:14px;border:1px solid #cbd5e1;border-radius:12px';
 interestPanel.append(el('h4','🔎 AI-сегментація за інтересами та продуктами'));
 interestPanel.append(style(el('p','AI аналізує інтереси лише після підтвердження. Збіги з продуктовою картою — попередні рекомендації для перевірки оператором, не автоматичний запуск кампанії.'),'font-size:13px;color:#475569'));
 const interestStatus=style(el('p','Аналіз інтересів не запускався.'),'font-size:13px;color:#475569');
 // crm-interest-progress-v16: progress is visible at top and in analysis section.
 const interestProgress=el('div');
 interestProgress.style.cssText='margin:10px 0;padding:10px;border:1px solid #cbd5e1;border-radius:9px;background:#f8fafc;color:#172033';
 interestProgress.setAttribute('role','status');interestProgress.setAttribute('aria-live','polite');
 const interestProgressText=el('div','AI-аналіз ще не запускався.');
 const interestProgressBar=el('progress');interestProgressBar.max=100;interestProgressBar.value=0;
 interestProgressBar.style.cssText='display:block;width:100%;height:14px;margin:8px 0';
 const interestProgressDetail=el('div','Очікування запуску');interestProgressDetail.style.cssText='font-size:12px;color:#475569';
 interestProgress.append(interestProgressText,interestProgressBar,interestProgressDetail);
 const setInterestProgress=(done,total,label)=>{
   interestProgressBar.value=total?Math.round(100*done/total):0;
   interestProgressText.textContent=label;
   interestProgressDetail.textContent=done+' / '+total+' контактів · '+interestProgressBar.value+'%';
 };

 const interestTables=el('div');
 const interestResults=[];let interestBusy=false;let interestStop=false;
 const interestStopBtn=button('Зупинити після поточного',()=>{interestStop=true;interestStatus.textContent='Очікуємо завершення поточного запиту…'});interestStopBtn.disabled=true;
 const getEvidence=(data)=>{
   const out=[];const seen=new Set();
   const add=(label,value)=>{if(typeof value==='string'&&value.trim()){const v=value.trim().slice(0,1200);if(!seen.has(v)){seen.add(v);out.push({label,value:v})}}};
   const walk=(obj,path,depth)=>{
     if(depth>5||out.length>=35||!obj||typeof obj!=='object')return;
     if(Array.isArray(obj)){obj.slice(0,15).forEach((x,i)=>{if(typeof x==='string')add(path+'['+i+']',x);else walk(x,path+'['+i+']',depth+1)});return;}
     Object.entries(obj).slice(0,35).forEach(([k,v])=>{
       if(/token|password|secret|credential|email|phone|address|birth|session|cookie/i.test(k))return;
       const p=path?path+'.'+k:k;
       if(typeof v==='string'&&/interest|інтерес|topic|тема|need|потреб|intent|намір|summary|виснов|evidence|доказ|signal|сигнал|reason|причин|product|продукт|recommend|рекоменд|tag|тег/i.test(p))add(p,v);
       else if(v&&typeof v==='object')walk(v,p,depth+1);
     });
   };
   walk(data,'',0);return out;
 };
 const matchProducts=(evidence)=>{
   const text=evidence.map(x=>x.value).join(' ').toLocaleLowerCase('uk-UA');
   if(!text)return [];
   const aliases={regression:['регрес','regression'],bv_training:['навчання бв','навчання божествен','bv training'],numerology_course:['курс нумеролог','numerology course'],divine_flow:['божественний потік','divine flow'],mentorship:['наставництв','mentorship'],ethics_power:['етика. сила','етика сила'],karma_reading:['кармічний розбір','кармічн'],numerology_self:['нумеролог для себе'],horary:['хорар','horary'],horary_5:['хорар','horary'],bv_session:['сеанс бв','сеанс божествен'],bv_complex:['комплекс бв','комплекс божествен']};
   return catalog.filter(p=>{
     const id=String(p.id||'').toLowerCase();const name=String(p.name||'').toLowerCase();
     const terms=[...(aliases[id]||[])];
     if(name.length>=8)terms.push(name);
     return terms.some(t=>text.includes(t));
   }).map(p=>({id:p.id,name:p.name,price_minor:p.price_minor,currency:p.currency}));
 };
 const renderInterest=()=>{
   interestTables.replaceChildren();
   for(const type of ['cold','warm']){
     const records=interestResults.filter(x=>x.group===type);
     const sec=el('section');sec.append(el('h4',(type==='cold'?'Холодні':'Теплі')+' · '+records.length));
     const table=el('table');table.style.cssText='width:100%;border-collapse:collapse';
     const header=el('tr');['Контакт','Канал','Підтвердження інтересу','Продукти для перевірки','Статус'].forEach(t=>{const th=el('th',t);th.style.cssText='padding:8px;text-align:left;border-bottom:1px solid #ddd';header.append(th)});table.append(header);
     records.forEach(rec=>{
       const tr=el('tr');const td=(t)=>{const c=el('td',t);c.style.cssText='padding:8px;border-bottom:1px solid #eee;vertical-align:top;overflow-wrap:anywhere';tr.append(c);return c};
       td(rec.name);td(rec.platforms);const ev=td(rec.evidence.length?rec.evidence.slice(0,3).map(x=>x.value.slice(0,150)).join(' · '):'Немає підтверджених даних');
       if(rec.evidence.length){ev.append(' ');ev.append(button('Докази / AI-відповідь',()=>show({contact_id:rec.id,evidence:rec.evidence,ai_response:rec.data})));}
       td(rec.matches.length?rec.matches.map(x=>x.name).join(' · '):'Потрібна ручна оцінка');td(rec.status);table.append(tr);
     });sec.append(table);interestTables.append(sec);
   }
 };
 const runInterest=async()=>{
   if(interestBusy)return;
   if(!loaded||!candidates.length){
      setInterestProgress(0,0,'Спочатку завантажте кандидатів.');
     interestStatus.textContent='Спочатку завантажте кандидатів.';return;
   }
   const limit=Math.min(20,Math.max(1,Number.parseInt(limitInput.value,10)||10));
   const todo=candidates.slice(0,limit);
   setInterestProgress(0,todo.length,'Підготовлено '+todo.length+' контактів. Очікується підтвердження.');
   if(!window.confirm('Запустити AI-аналіз інтересів для '+todo.length+' контактів? Можливий запис результатів в AI-історію. Без повідомлень і запуску воронок.')){
     setInterestProgress(0,todo.length,'Скасовано оператором. AI-запити не запускалися.');
     return;
   }
   interestBusy=true;interestStop=false;interestBtn.disabled=true;interestStopBtn.disabled=false;interestResults.length=0;renderInterest();
   interestTopBtn.disabled=true;
   setInterestProgress(0,todo.length,'AI-аналіз запущено. Очікуємо відповідь першого контакту…');

   try{
     for(let i=0;i<todo.length;i++){
       if(interestStop)break;
       const x=todo[i];interestStatus.textContent='Аналіз інтересів '+(i+1)+' із '+todo.length+': '+safe(x.display_name||x.id);
       setInterestProgress(i,todo.length,'Виконується запит '+(i+1)+'/'+todo.length+': '+safe(x.display_name||x.id));

       try{
         const data=await api('/api/crm/contacts/'+encodeURIComponent(x.id)+'/ai/interests/analyze',{contact_id:x.id,dry_run:true,auto_send:false,require_operator_approval:true});
         const evidence=getEvidence(data);const matches=matchProducts(evidence);
         interestResults.push({id:x.id,name:safe(x.display_name||x.id),group:x._group,platforms:(Array.isArray(x.platforms)?x.platforms:[]).join(', '),evidence,matches,status:evidence.length?'Потребує перевірки':'Недостатньо доказів',data});
       }catch(e){interestResults.push({id:x.id,name:safe(x.display_name||x.id),group:x._group,platforms:(Array.isArray(x.platforms)?x.platforms:[]).join(', '),evidence:[],matches:[],status:'Помилка: '+e.message,data:null});}
       renderInterest();
       setInterestProgress(interestResults.length,todo.length,'Опрацьовано '+interestResults.length+' із '+todo.length+(interestStop?' · зупинка запитана':''));
     }
     interestStatus.textContent='Опрацьовано: '+interestResults.length+' із '+todo.length+(interestStop?' · зупинено':'')+'. Рекомендації не затверджені. Розсилок немає.';
   }finally{
     interestBusy=false;interestBtn.disabled=false;interestStopBtn.disabled=true;interestTopBtn.disabled=false;
     setInterestProgress(interestResults.length,todo.length,(interestStop?'Зупинено. ':'Завершено. ')+
       'Опрацьовано '+interestResults.length+' із '+todo.length+'. Перегляньте таблицю результатів.');
   }
 };
 const interestBtn=button('🧩 Групи з наявних інтересів CRM',()=>window.crmInterestGroupsV18?.open());
 const interestActions=style(el('div'),'display:flex;gap:8px;flex-wrap:wrap');interestActions.append(interestBtn,interestStopBtn);
 interestPanel.append(interestActions,interestStatus,interestTables);
 // Place progress directly under the visible Studio toolbar, not only below the canvas.
 bar.after(interestProgress);

 const runBatch=async()=>{
   if(busy)return;
   const limit=Math.min(20,Math.max(1,Number.parseInt(limitInput.value,10)||10));
   if(!loaded||!candidates.length){queueStatus.textContent='Спочатку натисніть «Завантажити кандидатів».';return;}
   const todo=candidates.slice(0,limit);
   if(!window.confirm('Запустити AI-планування для '+todo.length+' контактів? Це може створити записи AI-історії. Повідомлення не надсилатимуться.'))return;
   busy=true;cancelRequested=false;startBtn.disabled=true;stopBtn.disabled=false;selected.length=0;renderSelected();
   try{
     for(let i=0;i<todo.length;i++){
       if(cancelRequested)break;
       const x=todo[i];queueStatus.textContent='AI-аналіз '+(i+1)+' із '+todo.length+': '+safe(x.display_name||x.id);
       try{
         const data=await api('/api/crm/contacts/'+encodeURIComponent(x.id)+'/ai/funnels/plan',{contact_id:x.id,dry_run:true,auto_send:false,require_operator_approval:true});
         selected.push({id:x.id,name:safe(x.display_name||x.id),group:x._group,platforms:(Array.isArray(x.platforms)?x.platforms:[]).join(', '),status:'План отримано — потребує перевірки',data});
       }catch(e){selected.push({id:x.id,name:safe(x.display_name||x.id),group:x._group,platforms:(Array.isArray(x.platforms)?x.platforms:[]).join(', '),status:'Помилка: '+e.message,data:null});}
       renderSelected();
     }
     queueStatus.textContent='Завершено: '+selected.length+' із '+todo.length+(cancelRequested?' · зупинено оператором':'')+'. Плани — чернетки, запусків немає.';
   }finally{busy=false;startBtn.disabled=false;stopBtn.disabled=true}
 };
 const startBtn=button('✨ Розробити AI-плани для вибраної групи',runBatch);
 queueActions.append(limitLabel,startBtn,stopBtn);queuePanel.append(queueActions,queueStatus,selectedTables);queuePanel.append(interestPanel);

 const show=(obj)=>{output.style.display='block';output.replaceChildren();const pre=el('pre',JSON.stringify(obj,null,2));pre.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px';output.append(pre)};
 const load=async()=>{
    const thisRevision=++revision;
    loaded=false;
    candidates=[];
   status.textContent='Завантаження CRM…';tables.replaceChildren();products.replaceChildren();output.style.display='none';
   try{
     const [cold,warm,p,ig]=await Promise.all([
       api('/api/crm/contacts?lifecycle=cold'),
       api('/api/crm/contacts?lifecycle=warm'),
       api('/api/crm/products'),
       api('/api/crm/interest-groups/v18')
     ]);

     if(thisRevision!==revision)return;

     if(!Array.isArray(ig.groups)){
       throw Error('API interest groups unavailable');
     }

     crmGroups=ig.groups;
     refillGroups();
     catalog=Array.isArray(p.items)?p.items.filter(x=>x.active):[];
     candidates=[...(cold.items||[]).map(x=>({...x,_group:'cold'})),...(warm.items||[]).map(x=>({...x,_group:'warm'}))];
     candidates=candidates.filter(x=>
       (group.value==='all'||x._group===group.value)&&
       (channel.value==='all'||
         (Array.isArray(x.platforms)&&
          x.platforms.includes(channel.value)))&&
       matchesProduct(x)
     );
     loaded=true;
     status.textContent='Кандидатів: '+candidates.length+' · Активних продуктів: '+catalog.length+' · AI ще не запускався. Наявність каналу не означає дозволу на розсилку.';
     products.append(style(el('p','Продуктова карта: '+catalog.map(x=>x.name).join(' · ')),'color:#475569;font-size:13px'));
     ['cold','warm'].forEach(type=>{
       const rows=candidates.filter(x=>x._group===type);if(!rows.length)return;
       const section=el('section');section.append(el('h4',type==='cold'?'Холодні ліди · кандидати':'Теплі клієнти · кандидати'));
       const table=el('table');table.style.cssText='width:100%;border-collapse:collapse';
       const head=el('tr');['Контакт','Канали','AI-план','Результат'].forEach(t=>{const th=el('th',t);th.style.cssText='text-align:left;padding:8px;border-bottom:1px solid #ddd';head.append(th)});table.append(head);
       rows.forEach(x=>{
         const tr=el('tr');const cell=t=>{const td=el('td',t);td.style.cssText='padding:9px;border-bottom:1px solid #eee;vertical-align:top';tr.append(td);return td};
         cell(x.display_name||x.id);cell((x.platforms||[]).join(', ')||'Не визначено');
         const action=cell('');const result=cell('Не аналізовано');
         const btn=button('✨ Розробити план',async()=>{
           if(!confirm('Запустити AI-планування для контакту «'+safe(x.display_name||x.id)+'»? Розсилки не запускаються.'))return;
           btn.disabled=true;result.textContent='AI аналізує…';
           try{
             const data=await api('/api/crm/contacts/'+encodeURIComponent(x.id)+'/ai/funnels/plan',{
               contact_id:x.id,dry_run:true,auto_send:false,require_operator_approval:true
             });
             result.textContent=data.persisted?'План збережено в AI-історії':'Отримано результат без підтвердження збереження';
             show({contact_id:x.id,group:x._group,platforms:x.platforms,product_catalog:catalog.map(p=>({id:p.id,name:p.name,price_minor:p.price_minor,currency:p.currency})),ai_result:data});
           }catch(e){result.textContent='Помилка: '+e.message;status.textContent='AI-план не створено: '+e.message}
           finally{btn.disabled=false}
         });
         action.append(btn);
         const history=button('📋 Історія AI',async()=>{
           try{const data=await api('/api/crm/contacts/'+encodeURIComponent(x.id)+'/ai/history');show({contact_id:x.id,history:data})}
           catch(e){status.textContent='Історія недоступна: '+e.message}
         });action.append(' ',history);table.append(tr);
       });section.append(table);tables.append(section);
     });
   }catch(e){status.textContent='Помилка завантаження: '+e.message}
 };
 // crm-ai-interest-top-button-v4: visible action in main Studio toolbar.
 const interestTopBtn=button('🧩 Сформувати групи за інтересами',()=>window.crmInterestGroupsV18?.open());
 interestTopBtn.title='Групування вже наявних інтересів без AI-запитів';
 bar.append(
      channel,group,productFilter,
      button('↻ Завантажити кандидатів',load),
      interestTopBtn
    );
 // crm-campaign-canvas-v5: open visual draft editor, no execution.
 const canvasBtn=button('🗺 Карта кампанії',()=>window.crmCampaignCanvasOpen&&window.crmCampaignCanvasOpen());
 bar.append(canvasBtn);panel.append(bar,status,products,queuePanel,tables,output);
 const anchor=document.getElementById('funnels-native-root');
 if(anchor)anchor.parentNode.insertBefore(panel,anchor);else root.append(panel);
};
// crm-ai-campaign-button-v2: open the existing studio from the native Funnels toolbar.
window.crmCampaignStudioOpen=()=>{
  init();
  const panel=document.getElementById('crm-ai-campaign-studio-v1');
  if(!panel){window.alert('AI Campaign Studio не ініціалізовано. Перевірте завантаження JS.');return;}
  panel.hidden=false;
  panel.style.display='block';
  panel.scrollIntoView({behavior:'smooth',block:'start'});
};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();


// CRM_WIZARD_V3_CLEAN_ENTRY: no premature launch button or BV-specific gift shortcut.
// The universal wizard owns its fields and its single Generate button below them.
(()=>{
 const load=()=>{if(document.querySelector('script[data-crm-wizard-v3]'))return;
  const s=document.createElement('script');s.src='/static/js/crm-campaign-wizard-v3.js?v=stories-scenario-optgroup-20261204-v2';
  s.dataset.crmWizardV3='1';document.head.append(s)};
 const open=()=>{load();let attempts=0;const wait=()=>{
  if(window.crmUniversalCampaignWizardV3Open)return window.crmUniversalCampaignWizardV3Open();
  if(++attempts<40)setTimeout(wait,100);else alert('AI-конструктор V3 не завантажився. Оновіть сторінку.');
 };wait()};
 // Existing CRM navigation may call crmCampaignStudioOpen. Open the new form instead.
 window.crmCampaignStudioOpen=open;
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',load);else load();
})();
