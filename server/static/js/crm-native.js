/* CRM integrated tab for the main Content AI dashboard.
 * No iframe, redirect, automatic Telegram delivery, or payment ingestion.
 * Localhost-only HttpOnly session; no admin token in browser JavaScript.
 */
(() => {
  'use strict';
  let sessionReady = false;
  let active = 'cold';
  let items = [];
  let courseOverview = null;
  let launchCatalog = null;
  let sortColumn = null;
  let sortAscending = true;
  let page = 0;
  let crmHighlightedContactId = null; // crm-ai-name-to-table-v1
  const pageSize = 25;
  const tabs = [
    ['cold', 'Холодні ліди', '/api/crm/contacts?lifecycle=cold'],
    ['warm', 'Теплі клієнти', '/api/crm/contacts?lifecycle=warm'],
    ['unmatched', 'Невизначені оплати', '/api/crm/payments/unmatched'],
    ['outbox', 'Telegram · чернетки', '/api/crm/telegram/outbox'],
    ['followups', 'Нагадування', '/api/crm/followups/due'],
    ['bank', 'monobank · звірка', '/api/crm/monobank/credits'],
    ['worklist', 'CRM · робочий список', '/api/crm/unified/worklist?limit=100'],
    ['guidance', 'CRM · рекомендації', '/api/crm/unified/guidance?limit=100'],
    ['consultations', 'Консультації', '/api/crm/consultations/overview?limit=100'],
    ['products', 'Каталог продуктів', '/api/crm/products'],
    ['launches', 'Запуски продуктів', '/api/crm/launches'],
    ['courses', 'Навчальні курси', '/api/crm/courses/overview'],
    ['constructor', 'Конструктор', '/api/crm/marketing-wizard/v3/constructor-drafts'],
    ['funnels', '🧲 Воронки', null]
  ];
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text ?? '');
    if (cls) node.className = cls;
    return node;
  };
  const root = () => document.getElementById('crm_native_root');
  // crm-session-get-retry-v1: renew local session once on authenticated GET failure.
  let crmSessionRenewal = null;
  const renewCrmSession = async () => {
    if (!crmSessionRenewal) {
      crmSessionRenewal = (async () => {
        const response = await fetch('/api/crm/local-session', {
          method: 'POST', credentials: 'same-origin',
          headers: {'X-CRM-Local-Session': '1'}, cache: 'no-store'
        });
        if (!response.ok) throw new Error('Локальна сесія CRM: HTTP ' + response.status);
        sessionReady = true;
      })().finally(() => { crmSessionRenewal = null; });
    }
    return crmSessionRenewal;
  };
  const api = async (path, payload, method = 'POST') => {
    const isGet = payload === undefined;
    const request = () => fetch(path, {
      method: isGet ? 'GET' : method,
      headers: {'X-CRM-Local-Session': '1', ...(isGet ? {} : {'Content-Type':'application/json'})},
      credentials: 'same-origin',
      ...(isGet ? {} : {body: JSON.stringify(payload)}),
      cache: 'no-store'
    });
    let response = await request();
    if (response.status === 401 && isGet) {
      sessionReady = false;
      await renewCrmSession();
      response = await request();
    }
    if (!response.ok) throw new Error('HTTP ' + response.status + ' · ' + (await response.text()).slice(0,180));
    return response.json();
  };
  const status = (message, error = false) => {
    const node = document.getElementById('crm_native_status');
    if (node) { node.textContent = message; node.style.color = error ? '#b91c1c' : '#475569'; }
  };
  function layout() {
    const host = root();
    if (!host) return;
    host.replaceChildren();
    const toolbar = el('div'); toolbar.style.cssText = 'display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px';
    const reload = el('button', '↻ Оновити', 'btn'); reload.addEventListener('click', refresh); toolbar.append(reload);
    const sync=el('button','↻ Імпорт Telegram-контактів','btn');
    sync.addEventListener('click',async()=>{
      sync.disabled=true;
      try{
        const result=await api('/api/crm/sync/telegram-registry',{});
        await refresh();
        status('Telegram: нових '+result.created+', наявних '+result.existing+', пропущено '+result.skipped+'. Надсилань: 0');
      }catch(e){status('Імпорт не виконано: '+e.message,true);}
      finally{sync.disabled=false;}
    });
    toolbar.append(sync);
    // crm-bulk-ai-v1: operator-controlled local batch analysis.
    const bulkBtn=el('button','🧠 AI-аналіз інтересів','btn');
    toolbar.append(bulkBtn);
    const bulkPanel=el('section');bulkPanel.style.cssText='display:none;border:1px solid #cbd5e1;border-radius:12px;padding:14px;margin:12px 0;max-width:700px';
    bulkPanel.append(el('h3','Масовий AI-аналіз інтересів'));
    const bulkLine=el('div');bulkLine.style.cssText='display:flex;gap:10px;flex-wrap:wrap;align-items:center';
    const bulkSelect=(opts)=>{const sel=el('select');sel.style.cssText='padding:8px;border:1px solid #cbd5e1;border-radius:8px';opts.forEach(([value,label])=>{const op=el('option',label);op.value=value;sel.append(op)});bulkLine.append(sel);return sel};
    // CRM_AI_AUDIENCE_SYNC_V1: independent lifecycle filter, enforced by server.
    const bulkAudience=bulkSelect([['all','Усі без аналізу'],['cold','Холодні без аналізу'],['warm','Теплі без аналізу']]); // CRM_AI_UNANALYZED_V3
    bulkAudience.setAttribute('aria-label','Аудиторія AI-аналізу');
    const bulkChannel=bulkSelect([['all','Усі канали'],['instagram','Instagram'],['telegram','Telegram']]);
    const bulkMode=bulkSelect([['unanalyzed_new','Спочатку нові'],['unanalyzed_old','Спочатку давніші']]);
    const bulkLimit=bulkSelect([['3','3 контакти'],['1','1 контакт'],['5','5 контактів'],['10','10 контактів'],['20','20 контактів'],['50','50 контактів'],['100','100 контактів'],['150','150 контактів']]);
    bulkPanel.append(bulkLine);
    const bulkProgress=el('p','Локальна Qwen · результати потребують перевірки · без розсилок');bulkPanel.append(bulkProgress);
    const bulkStart=el('button','▶ Запустити','btn primary');bulkStart.style.marginRight='8px';
    // crm-bulk-results-v15: history browser; no AI execution.
    const bulkResultsBtn=el('button','📋 Результати аналізу','btn');bulkResultsBtn.style.marginRight='8px';
    const bulkCancel=el('button','Зупинити після поточного контакту','btn');bulkCancel.disabled=true;
    // CRM_BULK_STOP_INDICATOR_V2: server status is authoritative.
    let bulkCancelPending=false;
    const bulkCancelVisual=(mode)=>{
      const palette={idle:['#f8fafc','#334155','#cbd5e1'],pending:['#ffedd5','#9a3412','#fb923c'],accepted:['#fee2e2','#991b1b','#f87171'],done:['#dcfce7','#166534','#86efac']};
      const c=palette[mode]||palette.idle;
      bulkCancel.style.backgroundColor=c[0];bulkCancel.style.color=c[1];bulkCancel.style.border='2px solid '+c[2];
      bulkCancel.style.fontWeight=mode==='idle'?'500':'700';
      bulkCancel.textContent=mode==='pending'?'⏳ Надсилаємо запит…':mode==='accepted'?'■ Зупинку прийнято · завершуємо контакт':mode==='done'?'✓ AI-завдання завершено':'Зупинити після поточного контакту';
      bulkCancel.title=mode==='pending'?'Очікуємо відповіді сервера':mode==='accepted'?'Зупинка підтверджена сервером; поточний контакт ще обробляється':mode==='done'?'AI-завдання завершене':'Зупинити після поточного контакту';
      bulkCancel.setAttribute('aria-label',bulkCancel.textContent);
    };
    bulkCancelVisual('idle');
    bulkPanel.append(bulkStart,bulkResultsBtn,bulkCancel);
    // crm-bulk-ai-resume-v20: server remains authoritative; localStorage is a hint only.
    const bulkStorageKey='crm_bulk_ai_active_job_v20';
    let bulkJob=null,bulkTimer=null,bulkPolling=false;
    const bulkSetJob=(jobId)=>{
      bulkJob=jobId||null;
      try{if(bulkJob)localStorage.setItem(bulkStorageKey,bulkJob);else localStorage.removeItem(bulkStorageKey);}catch(_){}
    };
    const bulkPaint=(j)=>{
      const counts=j.counts&&typeof j.counts==='object'?j.counts:{};
      bulkProgress.textContent='Оброблено '+(j.done||0)+' / '+(j.total||0)+' · '+(j.state||'UNKNOWN')+
        (j.current?' · Поточний: '+j.current:'')+' · '+JSON.stringify(counts);
      const running=j.state==='RUNNING';
        bulkStart.disabled=running;
        if(j.cancel){bulkCancelPending=false;bulkCancelVisual(running?'accepted':'done');}
        else if(!running){bulkCancelPending=false;bulkCancelVisual('done');}
        else{bulkCancelVisual(bulkCancelPending?'pending':'idle');}
        bulkCancel.disabled=!running||Boolean(j.cancel)||bulkCancelPending;
    };
    const bulkPoll=async()=>{
      if(!bulkJob||bulkPolling||!bulkPanel.isConnected)return;
      bulkPolling=true;
      const jobId=bulkJob;
      try{
        const j=await api('/api/crm/bulk-ai/'+encodeURIComponent(jobId));
        if(!bulkPanel.isConnected||bulkJob!==jobId)return;
        bulkPaint(j);
        if(j.state!=='RUNNING'){bulkSetJob(null);crmAiStatusReload();return;}
      }catch(e){
        if(!bulkPanel.isConnected||bulkJob!==jobId)return;
        if(String(e.message||e).includes('HTTP 404')){
          // crm-bulk-ai-stale-job-v21: stop polling an ID lost on restart.
          bulkSetJob(null);
          bulkStart.disabled=false;
          bulkCancel.disabled=true;
          bulkProgress.textContent='AI-завдання більше не знайдено на сервері. Можна запускати новий аналіз.';
        }else{
          bulkProgress.textContent='Статус тимчасово недоступний: '+e.message;
        }
      }finally{
        bulkPolling=false;
        clearTimeout(bulkTimer);
        if(bulkPanel.isConnected&&bulkJob===jobId)bulkTimer=setTimeout(bulkPoll,1800);
      }
    };
    const bulkRestore=async()=>{
      try{
        const active=await api('/api/crm/bulk-ai/active');
        if(!bulkPanel.isConnected)return;
        if(active.job_id&&active.state==='RUNNING'){
          bulkSetJob(active.job_id);bulkPaint(active);bulkPoll();return;
        }
        let saved=null;
        try{saved=localStorage.getItem(bulkStorageKey)}catch(_){}
        if(saved){
          try{
            const last=await api('/api/crm/bulk-ai/'+encodeURIComponent(saved));
            if(!bulkPanel.isConnected)return;
            bulkPaint(last);
            if(last.state==='RUNNING'){bulkSetJob(saved);bulkPoll();return;}
          }catch(e){
            // crm-bulk-ai-stale-job-v21: job IDs are memory-only on the server.
            // A 404 after restart means the stored browser ID is obsolete.
            if(!String(e.message||e).includes('HTTP 404'))throw e;
            if(!bulkPanel.isConnected)return;
            bulkProgress.textContent='Попереднє AI-завдання більше не активне. Можна запускати новий аналіз.';
          }
        }
        bulkSetJob(null);bulkStart.disabled=false;bulkCancel.disabled=true;
      }catch(e){
        if(!bulkPanel.isConnected)return;
        bulkProgress.textContent='Не вдалося відновити стан AI: '+e.message;
        bulkStart.disabled=true;bulkCancel.disabled=true;
      }
    };
    bulkStart.disabled=true;
    bulkRestore();
    bulkStart.addEventListener('click',async()=>{
      if(bulkJob)return;
      bulkStart.disabled=true;
      try{
        // A second tab or a freshly rendered table may already have a running job.
        const active=await api('/api/crm/bulk-ai/active');
        if(active.job_id&&active.state==='RUNNING'){
          bulkSetJob(active.job_id);bulkPaint(active);bulkPoll();return;
        }
        const j=await api('/api/crm/bulk-ai/start',{channel:bulkChannel.value,lifecycle:bulkAudience.value,selection:bulkMode.value,limit:Number(bulkLimit.value)});
        bulkSetJob(j.job_id);bulkPaint(j);bulkPoll();
      }catch(e){
        bulkProgress.textContent='Запуск не виконано: '+e.message;
        bulkRestore();
      }
    });
    bulkCancel.addEventListener('click',async()=>{
        if(!bulkJob||bulkCancelPending||bulkCancel.disabled)return;
        const requestedJob=bulkJob;
        bulkCancelPending=true;bulkCancel.disabled=true;bulkCancelVisual('pending');
        try{
          await api('/api/crm/bulk-ai/'+encodeURIComponent(requestedJob)+'/cancel',{});
          if(bulkJob!==requestedJob)return;
          bulkProgress.textContent='Запит на зупинку прийнято. Очікуємо підтвердження стану сервера…';
          bulkPoll();
        }catch(e){
          if(bulkJob!==requestedJob)return;
          bulkCancelPending=false;bulkCancelVisual('idle');bulkCancel.disabled=false;
          bulkProgress.textContent='Не вдалося зупинити: '+e.message;
        }
      });
    // crm-bulk-results-v15: reuse existing contact plan modal.
    bulkResultsBtn.addEventListener('click',async()=>{
      const overlay=el('div');
      overlay.style.cssText='position:fixed;inset:0;background:rgba(15,23,42,.65);z-index:99999;display:flex;align-items:center;justify-content:center;padding:16px';
      const dialog=el('div');dialog.style.cssText='background:#fff;color:#0f172a;border-radius:14px;padding:20px;width:min(1100px,96vw);max-height:90vh;overflow:auto';
      dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');dialog.setAttribute('aria-label','Результати AI-аналізу');
      const top=el('div');top.style.cssText='display:flex;justify-content:space-between;align-items:center;gap:12px';
      top.append(el('h3','Збережені результати AI'));
      const close=el('button','Закрити','btn');top.append(close);dialog.append(top);
      const filters=el('div');filters.style.cssText='display:flex;flex-wrap:wrap;gap:8px;margin:12px 0';
      const filterSelect=(options)=>{const s=el('select');s.style.cssText='padding:8px;border:1px solid #cbd5e1;border-radius:8px';options.forEach(([v,t])=>{const o=el('option',t);o.value=v;s.append(o)});filters.append(s);return s};
      const channel=filterSelect([['all','Усі канали'],['instagram','Instagram'],['telegram','Telegram']]);
      const state=filterSelect([['all','Усі статуси'],['REVIEW','REVIEW'],['UNVERIFIED','UNVERIFIED'],['NO_EVIDENCE','NO_EVIDENCE'],['INSUFFICIENT_DATA','INSUFFICIENT_DATA'],['INVALID','INVALID'],['ERROR','ERROR'],['TIMEOUT','TIMEOUT']]);
      const search=el('input');search.placeholder='Пошук за ім’ям';search.style.cssText='padding:8px;border:1px solid #cbd5e1;border-radius:8px;flex:1;min-width:180px';filters.append(search);
      dialog.append(filters);
      const count=el('p','Завантаження…');dialog.append(count);
      const wrap=el('div');wrap.style.cssText='overflow:auto';dialog.append(wrap);
      const dismiss=()=>{overlay.remove();document.removeEventListener('keydown',onKey)};
      const onKey=e=>{if(e.key==='Escape')dismiss()};
      close.addEventListener('click',dismiss);
      overlay.addEventListener('click',e=>{if(e.target===overlay)dismiss()});
      overlay.append(dialog);document.body.append(overlay);
      document.addEventListener('keydown',onKey);close.focus();
      let items=[];
      const render=()=>{
        const term=search.value.trim().toLowerCase();
        // crm-ai-results-dedup-v2: one row per CRM contact, not per channel.
        // Preserve original channel records in the database and in the per-contact plan.
        const grouped=new Map();
        for(const r of items){
          const key=String(r.contact_id||'');
          if(!key)continue;
          if(!grouped.has(key))grouped.set(key,[]);
          grouped.get(key).push(r);
        }
        const informative=(r)=>{
          let analysis={};
          try{const payload=JSON.parse(r.result_json||'{}');analysis=payload.analysis||{}}catch(_){}
          const content=Boolean(analysis.need||analysis.product_interest||
            (Array.isArray(analysis.objections)&&analysis.objections.length)||
            (Array.isArray(analysis.needs)&&analysis.needs.length)||
            (Array.isArray(analysis.buying_signals)&&analysis.buying_signals.length));
          const status=String(r.status||'').toUpperCase();
          const rank={REVIEW:5,UNVERIFIED:4,NO_EVIDENCE:2,INSUFFICIENT_DATA:1,TIMEOUT:0,INVALID:0,ERROR:0};
          return (content?100:0)+(rank[status]??2);
        };
        const consolidated=Array.from(grouped.values()).map(rows=>{
          rows.sort((a,b)=>informative(b)-informative(a)||String(b.created_at||'').localeCompare(String(a.created_at||'')));
          const primary={...rows[0]};
          primary._channelRows=rows;
          primary._channels=Array.from(new Set(rows.map(x=>String(x.channel||'')).filter(Boolean)));
          return primary;
        });
        const filtered=consolidated.filter(r=>
          (channel.value==='all'||r._channelRows.some(x=>channel.value==='telegram'?String(x.channel).startsWith('telegram'):x.channel===channel.value))&&
          (state.value==='all'||r._channelRows.some(x=>x.status===state.value))&&
          (!term||String(r.display_name||'').toLowerCase().includes(term)));
        count.textContent='Контактів: '+filtered.length+' · записів за каналами: '+
          filtered.reduce((n,r)=>n+r._channelRows.length,0)+' · один рядок на контакт';
        wrap.replaceChildren();
        if(!filtered.length){wrap.append(el('p','За цими фільтрами результатів немає.'));return;}
        const table=el('table');table.style.cssText='width:100%;border-collapse:collapse;font-size:14px';
        const head=el('thead');const hr=el('tr');
        ['Контакт','Канал','Статус','Дата','Висновок','Дія'].forEach(t=>{const th=el('th',t);th.style.cssText='text-align:left;padding:10px;border-bottom:2px solid #cbd5e1';hr.append(th)});head.append(hr);table.append(head);
        const body=el('tbody');
        filtered.forEach(r=>{
          const tr=el('tr');tr.style.cssText='border-bottom:1px solid #e2e8f0';
          let analysis={};try{const payload=JSON.parse(r.result_json||'{}');analysis=payload.analysis||{}}catch(_){}
          const hasClaim=Boolean(analysis.need||analysis.product_interest||(Array.isArray(analysis.objections)&&analysis.objections.length));
          const explicitNonprofile=/Профільного інтересу до послуг не виявлено/i.test(String(analysis.summary||'')) && /Загальні теми\s*:\s*\S/i.test(String(analysis.summary||''));
          const summary=explicitNonprofile?'Непрофільний інтерес':(hasClaim?'Є поля AI (потребує перевірки)':'Немає підтвердженого висновку');
          const channels=(r._channels||[r.channel]).join(', ');
          const other=(r._channelRows||[]).filter(x=>x!==r&&
            (x.channel!==r.channel||x.status!==r.status));
          const channelInfo=channels+(other.length?' · '+other.map(x=>x.channel+': '+x.status).join('; '):'');
          const cells=[r.display_name||'Ім’я не отримано',channelInfo,r.status||'',r.created_at?new Date(r.created_at).toLocaleString('uk-UA'):'',summary];
          cells.forEach((t,index)=>{
            const td=el('td');td.style.cssText='padding:10px;vertical-align:top';
            if(index===0 && r.contact_id){
              const jump=el('button',String(t),'');
              jump.type='button';
              jump.style.cssText='border:0;background:transparent;padding:0;color:#1d4ed8;text-decoration:underline;text-underline-offset:3px;cursor:pointer;font:inherit;text-align:left';
              jump.title='Знайти контакт в основній таблиці CRM';
              jump.addEventListener('click',async()=>{
                // crm-ai-name-to-table-v2: exact-ID navigation, clear filters, page and highlight.
                if(jump.disabled)return;
                jump.disabled=true;
                const wanted=String(r.contact_id||'').trim();
                try{
                  if(!wanted)throw new Error('У результаті AI відсутній contact_id');
                  const preferred=r.lifecycle==='warm'?'warm':'cold';
                  let match=null,segment=null,rows=[];
                  for(const candidate of [preferred,preferred==='warm'?'cold':'warm']){
                    const data=await api('/api/crm/contacts?lifecycle='+candidate);
                    const candidates=Array.isArray(data.items)?data.items:[];
                    const found=candidates.find(x=>String(x.id)===wanted);
                    if(found){match=found;segment=candidate;rows=candidates;break;}
                  }
                  if(!match){
                    count.textContent='Контакт '+wanted+' не знайдено в CRM. Можливо, його видалено або перенесено.';
                    return;
                  }
                  dismiss();
                  active=segment;
                  items=rows;
                  page=0;
                  sortColumn=null;
                  sortAscending=true;
                  crmAiStatusFilter='all';
                  crmHighlightedContactId=wanted;
                  layout();
                  const searchInput=document.getElementById('crm_native_search');
                  if(searchInput)searchInput.value='';
                  const index=items.findIndex(x=>String(x.id)===wanted);
                  page=Math.floor(index/pageSize);
                  renderRows();
                  status('Знайдено: '+crmContactName(match)+' · '+(segment==='warm'?'Теплі клієнти':'Холодні ліди'));
                  const targetRow=Array.from(document.querySelectorAll('[data-crm-contact-id]'))
                    .find(x=>x.dataset.crmContactId===wanted);
                  if(targetRow)targetRow.scrollIntoView({block:'center',behavior:'auto'});
                  else status('Контакт знайдено, але рядок не відображено. Спробуйте «Оновити».',true);
                }catch(err){
                  count.textContent='Помилка переходу: '+String(err.message||err);
                }finally{jump.disabled=false;}
              });
              td.append(jump);
            }else td.textContent=String(t);
            tr.append(td);
          });
          const td=el('td');td.style.cssText='padding:10px';
          const open=el('button','Відкрити картку','btn');
          open.addEventListener('click',async()=>{
            // crm-ai-results-back-v1: preserve filters and scroll position in the results modal.
            const previousDisplay=overlay.style.display;
            overlay.style.display='none';
            const priorChildren=new Set(Array.from(document.body.children));
            let contactOverlay=null;
            let observer=null;
            let restored=false;
            const restoreResults=()=>{
              if(restored)return;
              restored=true;
              if(observer)observer.disconnect();
              if(overlay.isConnected){overlay.style.display=previousDisplay;}
            };
            try{
              await openContactPlan({id:r.contact_id,display_name:r.display_name,lifecycle:r.lifecycle});
              const added=Array.from(document.body.children).filter(node=>!priorChildren.has(node));
              contactOverlay=added.find(node=>node.querySelector &&
                Array.from(node.querySelectorAll('h1,h2,h3')).some(h=>h.textContent.includes('Карта просування продукту')));
              if(!contactOverlay){restoreResults();return;}
              const heading=Array.from(contactOverlay.querySelectorAll('h1,h2,h3'))
                .find(h=>h.textContent.includes('Карта просування продукту'));
              const back=document.createElement('button');
              back.type='button';
              back.className='btn';
              back.textContent='← Назад до результатів';
              back.style.cssText='display:inline-flex;align-items:center;margin:0 0 12px;padding:8px 12px;border:1px solid #2563eb;border-radius:9px;background:#fff;color:#1d4ed8;font-weight:600;cursor:pointer';
              back.addEventListener('click',()=>{
                if(contactOverlay.isConnected)contactOverlay.remove();
                restoreResults();
              });
              if(heading && heading.parentNode)heading.parentNode.insertBefore(back,heading);
              else contactOverlay.prepend(back);
              observer=new MutationObserver(()=>{
                if(!contactOverlay.isConnected)restoreResults();
              });
              observer.observe(document.body,{childList:true});
            }catch(err){
              restoreResults();
              console.error('CRM: cannot open contact from AI results',err);
            }
          });
          td.append(open);tr.append(td);body.append(tr);
        });table.append(body);wrap.append(table);
      };
      channel.addEventListener('change',render);state.addEventListener('change',render);search.addEventListener('input',render);
      try{const data=await api('/api/crm/bulk-ai-results');if(!overlay.isConnected)return;items=Array.isArray(data.items)?data.items:[];render()}
      catch(e){if(overlay.isConnected)count.textContent='Не вдалося завантажити результати: '+String(e.message||e)}
    });

    bulkBtn.addEventListener('click',()=>{bulkPanel.style.display=bulkPanel.style.display==='none'?'block':'none';});
    host.append(bulkPanel);
    host.append(toolbar);
    const nav = el('div'); nav.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px';
    tabs.forEach(([key,label]) => {
      const button = el('button',label,'btn' + (active === key ? ' primary' : ''));
      // crm-funnels-nav-v1: open the EXISTING Funnels section, not CRM campaigns.
      button.addEventListener('click', () => {
        if (key === 'funnels') {
          if (typeof window.showSection !== 'function') {
            status('Модуль воронок недоступний: showSection не знайдено',true);
            return;
          }
          window.showSection('funnels');
          if (typeof window.renderFunnelsNativeTab === 'function') {
            try { Promise.resolve(window.renderFunnelsNativeTab()).catch(e=>console.error('Funnels render failed',e)); }
            catch(e) { console.error('Funnels render failed',e); }
          } else {
            console.error('Funnels module not loaded: renderFunnelsNativeTab missing');
          }
          return;
        }
        active = key;page=0;sortColumn=null;layout(); refresh();
      });
      nav.append(button);
    });
    host.append(nav);
    const message = el('p', '', ''); message.id = 'crm_native_status'; message.setAttribute('role','status');host.append(message);
    const search = el('input'); search.placeholder = 'Пошук у поточній таблиці';search.id='crm_native_search';
    search.style.cssText='padding:10px;border:1px solid #cbd5e1;border-radius:8px;width:100%;max-width:420px';
    search.addEventListener('input', () => {page=0;renderRows();}); host.append(search);
    const table = el('div');table.id='crm_native_table';table.style.cssText='overflow-x:auto;margin-top:12px';host.append(table);
    if (active==='worklist' || active==='guidance') {
      host.append(el('p','Дані для оператора. Рекомендації не означають згоди на розсилку; автоматичних повідомлень немає.'));
      const detail=el('section');detail.id='crm_native_detail';
      detail.style.cssText='margin-top:16px;overflow-wrap:anywhere';
      host.append(detail);
    }
    if (active==='consultations') {
      host.append(el('p','Огляд бронювань у часовому поясі Europe/Berlin. Ця вкладка не змінює Google Calendar.'));
    }

    // Explicit operator actions only. These forms never submit on page load.
    const makeForm = (heading, fields, caption, onSave) => {
      const panel=el('section');panel.style.cssText='display:grid;gap:8px;max-width:680px;margin:16px 0';
      panel.append(el('h3',heading));
      const controls={};
      fields.forEach(([key,placeholder,type])=>{
        const input=el(type==='textarea'?'textarea':'input');
        input.placeholder=placeholder;
        if(type==='number')input.type='number';
        if(type==='date')input.type='date';
        if(type==='datetime-local')input.type='datetime-local';
        if(type==='textarea')input.rows=3;
        input.setAttribute('aria-label',placeholder);
        controls[key]=input;panel.append(input);
      });
      const button=el('button',caption,'btn');
      button.addEventListener('click',async()=>{
        button.disabled=true;
        try{await onSave(controls);await refresh();}
        catch(e){status('Дія не виконана: '+e.message,true);}
        finally{button.disabled=false;}
      });
      panel.append(button);host.append(panel);
    };
    const required=(controls,key)=>{
      const value=controls[key].value.trim();
      if(!value)throw new Error('Заповніть: '+controls[key].placeholder);
      return value;
    };
    if(active==='cold'||active==='warm'){
      makeForm('Додати контакт',[
        ['platform','Джерело (telegram / instagram / manual)'],
        ['external_id','Зовнішній ID контакту'],
        ['event_id','Унікальний ID події'],
        ['display_name',"Ім’я клієнта"]
      ],'Створити контакт',async c=>{
        const result=await api('/api/crm/leads',{
          platform:required(c,'platform'),external_id:required(c,'external_id'),
          event_id:required(c,'event_id'),display_name:c.display_name.value.trim(),
          event_type:'inquiry'});
        status('Контакт: '+result.contact_id);
      });
      makeForm('Створити замовлення',[
        ['contact_id','CRM contact ID'],
        ['description','Продукт або послуга'],
        ['amount_minor','Сума в мінорних одиницях (центи)', 'number'],
        ['currency','Валюта (EUR / UAH)']
      ],'Створити замовлення',async c=>{
        const amount=Number(required(c,'amount_minor'));
        if(!Number.isSafeInteger(amount)||amount<=0)throw new Error('Некоректна сума');
        const result=await api('/api/crm/orders',{
          contact_id:required(c,'contact_id'),description:required(c,'description'),
          amount_minor:amount,currency:required(c,'currency').toUpperCase()});
        status('Замовлення: '+result.order_id);
      });
    }
    if(active==='warm'){
      makeForm('Дата народження клієнта · лише теплий контакт',[
        ['contact_id','CRM contact ID'],['birthday','Дата народження YYYY-MM-DD','date']
      ],'Зберегти дату народження',async c=>{
        const id=encodeURIComponent(required(c,'contact_id'));
        await api('/api/crm/contacts/'+id+'/birthday',{birthday:required(c,'birthday')});
        status('Дату народження збережено');
      });
    }
    if(active==='unmatched'){
      host.append(el('p','Невизначені платежі не прив’язуються автоматично до клієнта. Звірка потребує перевіреного доказу платника.'));
      makeForm('Зареєструвати платіжне посилання · без підтвердження оплати',[
        ['provider_link_ref','WayForPay link reference'],
        ['service_name','Назва послуги'],['kind','Тип посилання: reusable / individual'],
        ['contact_id','CRM contact ID (необов’язково)'],
        ['order_id','Order ID (необов’язково)']
      ],'Зареєструвати посилання',async c=>{
        if(!window.confirm('Зареєструвати посилання? Це НЕ підтверджує платіж.'))return;
        const kind=required(c,'kind');
        if(!['reusable','individual'].includes(kind))throw new Error('Тип має бути reusable або individual');
        if(kind==='reusable'&&(c.contact_id.value.trim()||c.order_id.value.trim()))throw new Error('Повторне посилання не прив’язується до платника');
        if(kind==='individual'&&(!c.contact_id.value.trim()||!c.order_id.value.trim()))throw new Error('Індивідуальне посилання потребує контакт і замовлення');
        const result=await api('/api/crm/payment-links',{
          provider_link_ref:required(c,'provider_link_ref'),
          service_name:required(c,'service_name'),kind,
          contact_id:c.contact_id.value.trim()||null,
          order_id:c.order_id.value.trim()||null});
        status('Посилання: '+result.link_id+'; оплата не підтверджена');
      });
    }
    if(active==='followups'){
      makeForm('Запланувати нагадування',[
        ['contact_id','CRM contact ID'],['due_at','Дата та час (ISO 8601)'],
        ['reason','Причина нагадування','textarea']
      ],'Зберегти нагадування',async c=>{
        const result=await api('/api/crm/followups',{
          contact_id:required(c,'contact_id'),due_at:required(c,'due_at'),
          reason:required(c,'reason')});
        status('Нагадування: '+result.followup_id);
      });
    }
    if(active==='worklist'||active==='guidance'){
      makeForm('Growth Planner · підготовка з підтвердженням',[
        ['contact_id','CRM contact ID']
      ],'Перевірити готовність і підготувати план',async c=>{
        const id=encodeURIComponent(required(c,'contact_id'));
        const readiness=await api('/api/crm/unified/contacts/'+id+'/growth-readiness');
        if(!readiness.ready_to_prepare){
          throw new Error('План заблоковано: '+(readiness.blockers||[]).join(', '));
        }
        if(!window.confirm('Підготувати план для '+c.contact_id.value+'? Без надсилання клієнту.'))return;
        const result=await api('/api/crm/unified/contacts/'+id+'/prepare-growth',{confirm:true});
        status('План '+result.plan.id+' створено як чернетку; потрібне погодження');
      });
      makeForm('Growth Planner · рішення оператора',[
        ['plan_id','Growth plan ID'],['operator_id','Operator ID'],
        ['reason','Підстава рішення','textarea']
      ],'Переглянути / погодити / відхилити',async c=>{
        const id=encodeURIComponent(required(c,'plan_id'));
        const choice=window.prompt('Дія: review, approve або reject','review');
        if(!['review','approve','reject'].includes(choice))return;
        if(!window.confirm('Підтвердити '+choice+' для плану '+c.plan_id.value+'?'))return;
        const payload=choice==='review'?{}:{
          operator_id:required(c,'operator_id'),reason:c.reason.value.trim()};
        const suffix=choice==='review'?'request-review':choice;
        const result=await api('/api/crm/growth/plans/'+id+'/'+suffix,payload);
        status('Статус плану: '+result.status+'; повідомлень клієнту: 0');
      });
    }
    if(active==='consultations'){
      makeForm('Нове бронювання · без створення події Google',[
        ['booking_id','Унікальний booking ID'],['contact_id','CRM contact ID'],
        ['kind','Тип консультації (дозволений код)'],
        ['start_iso','Початок ISO 8601 з часовим поясом']
      ],'Забронювати вільний час',async c=>{
        if(!window.confirm('Перевірити доступність Google та створити локальне бронювання?'))return;
        const result=await api('/api/crm/consultations/reserve',{
          booking_id:required(c,'booking_id'),contact_id:required(c,'contact_id'),
          kind:required(c,'kind'),start_iso:required(c,'start_iso')});
        status('Бронювання: '+result.booking_id);
      });
      makeForm('Перенести непідтверджене бронювання',[
        ['booking_id','Booking ID'],['start_iso','Новий час ISO 8601 з часовим поясом']
      ],'Перенести',async c=>{
        const id=encodeURIComponent(required(c,'booking_id'));
        if(!window.confirm('Перенести лише непідтверджене бронювання?'))return;
        const result=await api('/api/crm/consultations/'+id+'/reschedule',{start_iso:required(c,'start_iso')});
        status('Бронювання: '+result.status);
      });
      makeForm('Скасувати непідтверджене бронювання',[
        ['booking_id','Booking ID']
      ],'Скасувати бронювання',async c=>{
        const id=encodeURIComponent(required(c,'booking_id'));
        if(!window.confirm('Скасувати НЕПІДТВЕРДЖЕНЕ бронювання?'))return;
        const result=await api('/api/crm/consultations/'+id+'/cancel',{});
        status('Бронювання: '+result.status);
      });
      makeForm('Підтвердити в Google Calendar · реальна зовнішня дія',[
        ['booking_id','Booking ID']
      ],'Підтвердити з погодженням власника',async c=>{
        const id=encodeURIComponent(required(c,'booking_id'));
        if(!window.confirm('УВАГА: створиться реальна подія Google Calendar. Власник погодив?'))return;
        const verified=window.confirm('Для навчальної консультації: інтерес до навчання перевірено? Скасування означає «ні».');
        const result=await api('/api/crm/consultations/'+id+'/confirm',{
          owner_approved:true,learning_interest_verified:verified});
        status('Результат підтвердження: '+(result.status||result.booking_id||'OK'));
      });
      makeForm('Скасувати підтверджену Google-подію · реальна зовнішня дія',[
        ['booking_id','Booking ID']
      ],'Видалити подію з погодженням власника',async c=>{
        const id=encodeURIComponent(required(c,'booking_id'));
        if(!window.confirm('УВАГА: буде видалено реальну подію Google Calendar. Власник погодив?'))return;
        const result=await api('/api/crm/consultations/'+id+'/cancel-confirmed',{owner_approved:true});
        status('Скасування: '+result.status);
      });
    }
    if(active==='products'){
      makeForm('Новий продукт у каталозі',[
        ['id','Унікальний ID продукту'],['name','Назва'],
        ['description','Опис','textarea'],['tags','Теги потреб через кому'],
        ['audience','Аудиторія: cold / warm / both'],['url','HTTPS-посилання (необов’язково)']
      ],'Зберегти продукт',async c=>{
        const audience=required(c,'audience');
        if(!['cold','warm','both'].includes(audience))throw new Error('Некоректна аудиторія');
        const result=await api('/api/crm/products',{
          id:required(c,'id'),name:required(c,'name'),description:required(c,'description'),
          tags:c.tags.value.split(',').map(x=>x.trim()).filter(Boolean),
          audience,url:c.url.value.trim()||null,active:true});
        status('Продукт збережено: '+(result.id||c.id.value));
      });
    }
    if(active==='outbox'){
      host.append(el('p','Кампанії готують лише чернетки. Пауза не видаляє історію; запуск термінових чернеток не надсилає повідомлень.'));
      makeForm('Поставити кампанію на паузу',[
        ['campaign_id','Campaign ID']
      ],'Зупинити кампанію',async c=>{
        const id=encodeURIComponent(required(c,'campaign_id'));
        if(!window.confirm('Призупинити кампанію '+c.campaign_id.value+'?'))return;
        await api('/api/crm/campaigns/'+id+'/pause',{});
        status('Кампанію призупинено');
      });
      const run=el('button','Створити належні чернетки вручну','btn');
      run.addEventListener('click',async()=>{
        if(!window.confirm('Запустити підготовку належних чернеток? Повідомлення не надсилатимуться.'))return;
        run.disabled=true;
        try{
          const result=await api('/api/crm/campaigns/run-due',{});
          status('Обробку чернеток завершено: '+JSON.stringify(result).slice(0,180));
          await refresh();
        }catch(e){status('Помилка кампаній: '+e.message,true);}
        finally{run.disabled=false;}
      });
      host.append(run);
    }
    if (active === 'cold' || active === 'warm') {
      const panel=el('div');panel.style.cssText='display:grid;gap:8px;max-width:650px;margin:16px 0';
      panel.append(el('h3','Контекстна пам’ять і каталог продуктів'));
      const cid=el('input');cid.placeholder='CRM contact ID';
      const kind=el('select');['need','interest','objection','preference','note','opt_out'].forEach(v=>{const o=el('option',v);o.value=v;kind.append(o);});
      const value=el('input');value.placeholder='Підтверджений факт або потреба клієнта';
      const evidence=el('input');evidence.placeholder='Джерело доказу (посилання, ID повідомлення або нотатка оператора)';
      const save=el('button','Зберегти факт','btn');
      save.addEventListener('click',async()=>{try{await api('/api/crm/contacts/'+encodeURIComponent(cid.value.trim())+'/memory',{
        kind:kind.value,value:value.value,source:'operator',evidence_ref:evidence.value
      });status('Факт збережено');}catch(e){status(e.message,true);}});
      const suggest=el('button','Підібрати продукт за пам’яттю','btn');
      suggest.addEventListener('click',async()=>{try{
        const r=await api('/api/crm/contacts/'+encodeURIComponent(cid.value.trim())+'/recommendations');
        status(r.recommendations.length?r.recommendations.map(x=>x.name+' ('+x.matched_evidence.join(', ')+')').join('; '):'Немає підтвердженого збігу з каталогом');
      }catch(e){status(e.message,true);}});
      const product=el('input');product.placeholder='ID продукту';
      const name=el('input');name.placeholder='Назва продукту';
      const desc=el('textarea');desc.placeholder='Опис продукту';desc.rows=2;
      const tags=el('input');tags.placeholder='Теги потреб через кому (точний збіг)';
      const audience=el('select');['cold','warm','both'].forEach(v=>{const o=el('option',v);o.value=v;audience.append(o);});
      const url=el('input');url.placeholder='HTTPS-посилання';
      const saveProduct=el('button','Зберегти продукт у каталог','btn');
      saveProduct.addEventListener('click',async()=>{try{
        await api('/api/crm/products',{id:product.value.trim(),name:name.value,
          description:desc.value,tags:tags.value.split(',').map(x=>x.trim()).filter(Boolean),
          audience:audience.value,url:url.value.trim()||null,active:true});
        status('Продукт збережено');
      }catch(e){status(e.message,true);}});
      [cid,kind,value,evidence,save,suggest,product,name,desc,tags,audience,url,saveProduct].forEach(x=>panel.append(x));
      host.append(panel);
    }
    if (active === 'outbox') {
      const form = el('div'); form.style.cssText='display:grid;gap:8px;max-width:650px;margin:14px 0';
      const contact=el('input');contact.placeholder='CRM contact ID';contact.id='crm_contact';
      const chat=el('input');chat.placeholder='Telegram chat ID';chat.id='crm_chat';
      const operator=el('input');operator.placeholder='Operator ID';operator.id='crm_operator';
      const message=el('textarea');message.placeholder='Текст повідомлення';message.rows=4;message.id='crm_message';
      const create=el('button','Створити чернетку','btn');
      create.addEventListener('click',async()=>{
        try {
          const result=await api('/api/crm/telegram/outbox',{
            contact_id:contact.value.trim(),destination_kind:'bot',chat_id:chat.value.trim(),
            message_text:message.value,operator_id:operator.value.trim()});
          status('Чернетку створено: '+result.id);await refresh();
        }catch(e){status(e.message,true);}
      });
      const offer=el('textarea');offer.placeholder='Що пропонуємо клієнту? Опиши продукт, користь, умови';offer.rows=3;
      const link=el('input');link.placeholder='HTTPS-посилання на продукт або курс (необов’язково)';
      const ai=el('button','✨ AI · Матриця м’яких продажів → чернетка','btn');
      ai.addEventListener('click',async()=>{
        if(!contact.value.trim()||!chat.value.trim()||!operator.value.trim()){
          status('Вкажи контакт, чат і оператора',true);return;
        }
        ai.disabled=true;
        try{
          const result=await api('/api/crm/telegram/ai-draft',{
            contact_id:contact.value.trim(),chat_id:chat.value.trim(),
            operator_id:operator.value.trim(),offer:offer.value.trim()||null,url:link.value.trim()||null
          });
          message.value=result.message_text;await refresh();
          status('AI створив чернетку '+result.id+' — перевір текст перед підтвердженням');
        }catch(e){status(e.message,true);}finally{ai.disabled=false;}
      });
      const interval=el('select');[7,14,30,60,90].forEach(days=>{const option=el('option',days+' днів');option.value=String(days);interval.append(option);});
      const consent=el('input');consent.placeholder='Підстава згоди на маркетингові повідомлення (обов’язково)';
      const schedule=el('button','📅 Запланувати регулярні AI-чернетки','btn');
      schedule.addEventListener('click',async()=>{
        if(!window.confirm('Створити повторювану кампанію? Повідомлення НЕ надсилатимуться автоматично.'))return;
        try{
          const result=await api('/api/crm/campaigns',{
            contact_id:contact.value.trim(),chat_id:chat.value.trim(),
            operator_id:operator.value.trim(),offer:offer.value.trim(),
            url:link.value.trim()||null,interval_days:Number(interval.value),
            consent_evidence:consent.value.trim()
          });status('Кампанію створено: '+result.id+'; надсилання вимкнене');
        }catch(e){status(e.message,true);}
      });
      [contact,chat,operator,message,create,offer,link,ai,interval,consent,schedule].forEach(x=>form.append(x));
      host.append(form);
      host.append(el('p','Для відправлення потрібні окреме підтвердження, дозволений chat ID і ввімкнений серверний транспорт. Автоматичних відправлень немає.'));
    }
  }
  const crmContactName = item => {
    const name = String(item.display_name || '').trim();
    if (!name || /^(instagram|telegram|telegram_bot|telegram_business):/i.test(name) || /^\\d+$/.test(name)) {
      return 'Ім’я не отримано';
    }
    return name;
  };
  const contactPlatformBadges = item => {
    const wrapper = el('span');
    wrapper.style.cssText='display:inline-flex;gap:5px;flex-wrap:wrap;margin-left:8px;vertical-align:middle';
    const names = {instagram:'Instagram',telegram:'Telegram',manual:'Вручну'};
    const styles = {
      instagram:'background:#fce7f3;color:#9d174d;border:1px solid #f9a8d4',
      telegram:'background:#e0f2fe;color:#075985;border:1px solid #7dd3fc',
      manual:'background:#f1f5f9;color:#334155;border:1px solid #cbd5e1'
    };
    (Array.isArray(item.platforms) ? item.platforms : []).forEach(platform => {
      const badge=el('span',names[platform]||platform);
      badge.style.cssText='font-size:11px;font-weight:600;padding:2px 7px;border-radius:999px;white-space:nowrap;'+(styles[platform]||styles.manual);
      badge.title='Джерело контакту; не є дозволом на надсилання';
      wrapper.append(badge);
    });
    return wrapper;
  };
  const crmDisplayValue = (key, value) => {
    if(value === null || value === undefined || value === '') return '—';
    if(key==='created_at' || key==='updated_at'){
      const date = new Date(value);
      if(!Number.isNaN(date.getTime())){
        return date.toLocaleString('uk-UA',{
          timeZone:'Europe/Berlin',day:'2-digit',month:'2-digit',year:'numeric',
          hour:'2-digit',minute:'2-digit'
        });
      }
    }
    return typeof value==='object' ? JSON.stringify(value) : value;
  };
  // crm-contact-edit-profiles-v1: safe contact editor; identity keys remain immutable.
  async function crmOpenContactEditor(item, afterSave) {
    const id=String(item.id||item.contact_id||'').trim();
    if(!id){status('Немає ID контакту',true);return;}
    let data;
    try{data=await api('/api/crm/contacts/'+encodeURIComponent(id)+'/edit-data');}
    catch(e){window.alert('Не вдалося отримати дані контакту: '+e.message);return;}
    const overlay=el('div');overlay.style.cssText='position:fixed;inset:0;z-index:110000;background:#0f172ab3;display:flex;align-items:center;justify-content:center;padding:14px';
    const dialog=el('div');dialog.style.cssText='background:white;color:#0f172a;border-radius:14px;padding:20px;width:min(620px,96vw);max-height:92vh;overflow:auto;display:grid;gap:10px';
    dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');dialog.setAttribute('aria-label','Редагування контакту');
    const top=el('div');top.style.cssText='display:flex;justify-content:space-between;align-items:center';
    top.append(el('h3','✏️ Редагувати контакт'));
    const close=el('button','✕ Закрити','btn');close.type='button';top.append(close);dialog.append(top);
    const dismiss=()=>{overlay.remove();document.removeEventListener('keydown',onKey);};
    const onKey=e=>{if(e.key==='Escape')dismiss();};
    close.addEventListener('click',dismiss);overlay.addEventListener('click',e=>{if(e.target===overlay)dismiss();});
    const fields={};
    const addField=(key,title,value,multiline=false)=>{
      const label=el('label',title);label.style.cssText='font-weight:600;font-size:13px';
      const input=el(multiline?'textarea':'input');input.value=value||'';
      input.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:8px;width:100%;box-sizing:border-box';
      if(multiline)input.rows=3;
      dialog.append(label,input);fields[key]=input;
    };
    addField('display_name','Ім’я контакту',data.contact.display_name);
    const statusLabel=el('label','Статус CRM');statusLabel.style.fontWeight='600';dialog.append(statusLabel);
    const lifecycle=el('select');lifecycle.style.cssText='padding:9px;border:1px solid #cbd5e1;border-radius:8px';
    [['cold','Холодний'],['warm','Теплий']].forEach(([v,t])=>{const o=el('option',t);o.value=v;lifecycle.append(o);});
    lifecycle.value=data.contact.lifecycle;dialog.append(lifecycle);
    addField('birthday','Дата народження (РРРР-ММ-ДД, тільки для теплих)',data.contact.birthday);
    fields.birthday.type='date';
    addField('notes','Примітки',data.notes,true);
    addField('tags','Теги (через кому)',data.tags);
    const links=el('div');links.style.cssText='display:flex;gap:8px;flex-wrap:wrap';
    (data.links||[]).forEach(link=>{
      if(!['instagram','telegram'].includes(link.platform))return;
      const a=el('a',link.platform==='instagram'?'↗ Instagram':'↗ Telegram','btn');
      a.href=link.url;a.target='_blank';a.rel='noopener noreferrer';links.append(a);
    });
    if(links.childNodes.length)dialog.append(links);
    dialog.append(el('p','ID платформи та історія переписки не змінюються. Якщо посилання немає, профіль за збереженим ID не можна надійно відкрити.'));
    const save=el('button','Зберегти зміни','btn primary');save.type='button';
    save.addEventListener('click',async()=>{
      if(lifecycle.value==='cold'&&fields.birthday.value){window.alert('Дата народження доступна лише для теплого контакту.');return;}
      save.disabled=true;
      try{
        await api('/api/crm/contacts/'+encodeURIComponent(id)+'/edit-data',{
          display_name:fields.display_name.value.trim(),lifecycle:lifecycle.value,
          birthday:fields.birthday.value||null,notes:fields.notes.value,tags:fields.tags.value,
          expected_updated_at:data.contact.updated_at
        });
        dismiss();
        if(afterSave)await afterSave();else await refresh();
        status('Дані контакту збережено');
      }catch(e){window.alert('Збереження не виконано: '+e.message);save.disabled=false;}
    });
    dialog.append(save);overlay.append(dialog);document.body.append(overlay);
    document.addEventListener('keydown',onKey);fields.display_name.focus();
  }
  async function crmRenderProfileLinks(item, host) {
    const id=String(item.id||item.contact_id||'').trim();
    if(!id)return;
    try{
      const data=await api('/api/crm/contacts/'+encodeURIComponent(id)+'/edit-data');
      if(!host.isConnected)return;
      const line=el('div');line.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 14px';
      (data.links||[]).forEach(link=>{
        if(!['instagram','telegram'].includes(link.platform))return;
        const a=el('a',link.platform==='instagram'?'↗ Instagram':'↗ Telegram','btn');
        a.href=link.url;a.target='_blank';a.rel='noopener noreferrer';line.append(a);
      });
      const edit=el('button','✏️ Редагувати контакт','btn');
      edit.addEventListener('click',()=>crmOpenContactEditor(item,async()=>{
        const updated=await api('/api/crm/contacts/'+encodeURIComponent(id)+'/edit-data');
        title.textContent='Клієнт: '+crmContactName(updated.contact)+' · статус CRM: '+updated.contact.lifecycle;
        await refresh();
      }));
      line.append(edit);
      const title=host;
      title.after(line);
    }catch(e){console.warn('CRM profile links unavailable:',e.message);}
  }
  // Per-contact product promotion map. Read-only until the operator explicitly creates a draft.
  async function openContactPlan(item) {
    const id=String(item.id || item.contact_id || '').trim();
    if (!id) {status('У контакту немає ID',true);return;}
    document.getElementById('crm_contact_plan_modal')?.remove();
    const overlay=el('div');overlay.id='crm_contact_plan_modal';
    overlay.style.cssText='position:fixed;inset:0;z-index:100000;background:rgba(15,23,42,.6);display:flex;align-items:center;justify-content:center;padding:16px';
    const dialog=el('div');dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');
    dialog.setAttribute('aria-label','Карта просування продукту');
    dialog.style.cssText='background:white;color:#0f172a;border-radius:14px;padding:22px;max-width:850px;width:100%;max-height:90vh;overflow:auto;box-shadow:0 18px 70px #0004';
    const top=el('div');top.style.cssText='display:flex;justify-content:space-between;gap:12px;align-items:center';
    top.append(el('h2','Карта просування продукту'));
    const close=el('button','✕ Закрити','btn');close.type='button';
    const previousFocus=document.activeElement;
    const dismiss=()=>{overlay.remove();document.removeEventListener('keydown',onKey);previousFocus?.focus?.();};
    const onKey=e=>{if(e.key==='Escape')dismiss();};
    close.addEventListener('click',dismiss);top.append(close);dialog.append(top);
    const contactTitle=el('p','Клієнт: '+crmContactName(item)+' · статус CRM: '+(item.lifecycle||active));
    dialog.append(contactTitle);
    crmRenderProfileLinks(item,contactTitle);

    // crm-contact-ai-tools-v1
    // AI actions are contact-scoped and require dedicated server endpoints.
    const aiTools=el('div');
    aiTools.style.cssText='margin:16px 0;padding:14px;border:1px solid #dbeafe;border-radius:12px;background:#f8fafc';

    const aiTitle=el('h3','AI-інструменти контакту');
    aiTitle.style.cssText='margin:0 0 12px';
    aiTools.append(aiTitle);

    const aiButtons=el('div');
    aiButtons.style.cssText='display:flex;flex-wrap:wrap;gap:10px';

    const interestBtn=el('button','🧠 AI-аналіз інтересів','btn');
    interestBtn.type='button';

    const funnelBtn=el('button','🔀 AI-план воронок','btn');
    funnelBtn.type='button';

    aiButtons.append(interestBtn,funnelBtn);
    aiTools.append(aiButtons);

    const aiStatus=el('p','Оберіть AI-дію для цього контакту.');
    aiStatus.style.cssText='font-size:13px;margin:12px 0 0';
    aiStatus.setAttribute('aria-live','polite');
    aiTools.append(aiStatus);

    const aiResult=el('div');
    aiResult.style.cssText='margin-top:10px;overflow-wrap:anywhere';
    aiTools.append(aiResult);

    dialog.append(aiTools);

    // Persistent, append-only AI history. Each report has its own container and actions.
    const historyTitle=el('h3','Історія AI-аналізів');
    historyTitle.style.cssText='margin:16px 0 8px';
    aiTools.append(historyTitle);
    const historyList=el('div');
    historyList.style.cssText='display:flex;flex-direction:column;gap:12px';
    aiTools.append(historyList);
    const aiPath='/api/crm/contacts/'+encodeURIComponent(id)+'/ai';
    const addAction=(parent,caption,handler)=>{
      const btn=el('button',caption,'btn');btn.type='button';
      btn.addEventListener('click',async()=>{
        btn.disabled=true;
        try{await handler();}
        catch(e){aiStatus.textContent='Дію не виконано: '+String(e?.message||e);aiStatus.style.color='#b91c1c';}
        finally{btn.disabled=false;}
      });
      parent.append(btn);
    };
    const appendText=(parent,heading,values)=>{
      if(values==null)return;
      const arr=Array.isArray(values)?values:[values];
      const meaningful=arr.filter(v=>v!==null&&v!==undefined&&v!=='');
      if(!meaningful.length)return;
      const section=el('section');section.style.cssText='margin:10px 0';
      const title=el('strong',heading);section.append(title);
      for(const value of meaningful){
        const line=el('div',typeof value==='string'?value:JSON.stringify(value,null,2));
        line.style.cssText='margin:5px 0;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5';
        section.append(line);
      }
      parent.append(section);
    };
    const renderAnalysis=(record)=>{
      const report=record.result||{};
      const isInterest=record.analysis_type==='interests';
      const card=el('article');
      card.style.cssText='background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:14px';
      const date=record.created_at?new Date(record.created_at).toLocaleString('uk-UA'): 'Щойно';
      const header=el('h4',(isInterest?'🧠 Аналіз інтересів':'🔀 План воронок')+' · '+date);
      header.style.cssText='margin:0 0 8px';card.append(header);
      appendText(card,'Висновок',report.summary);
      if(isInterest){
        appendText(card,'Потреби',report.needs);
        appendText(card,'Заперечення',report.objections);
        appendText(card,'Сигнали покупки',report.buying_signals);
        appendText(card,'Невизначеності',report.uncertainties);
        appendText(card,'Рекомендовані дії',report.recommended_operator_actions);
        for(const interest of (Array.isArray(report.product_interests)?report.product_interests:[])){
          appendText(card,'Інтерес до продукту',[
            'Продукт: '+String(interest.product_id||'—'),
            String(interest.reason||''),
            'Джерела: '+(Array.isArray(interest.evidence_refs)?interest.evidence_refs.join(', '):'—')
          ]);
        }
        const interests=(Array.isArray(report.product_interests)?report.product_interests:[])
          .filter(x=>x&&x.product_id&&x.reason&&Array.isArray(x.evidence_refs)&&x.evidence_refs.length);
        if(interests.length){
          addAction(card,'💾 Зберегти інтереси в CRM',async()=>{
            if(!window.confirm('Зберегти '+interests.length+' інтересів з цього аналізу?'))return;
            const saved=await api(aiPath+'/interests/save',{product_interests:interests,needs:report.needs||[]});
            aiStatus.textContent='Збережено/оновлено інтересів: '+String(saved.saved??0);
            aiStatus.style.color='#166534';
          });
        }
        const suggestion=report.suggested_name;
        if(suggestion&&suggestion.name&&suggestion.evidence_ref){
          appendText(card,'Можливе ім’я',[suggestion.name,'Джерело: '+suggestion.evidence_ref]);
          addAction(card,'✓ Підтвердити ім’я',async()=>{
            const name=window.prompt('Перевір ім’я у переписці:',suggestion.name);
            if(!name)return;
            const existing=String(item.display_name||'').trim();
            const overwrite=Boolean(existing);
            if(overwrite&&!window.confirm('Замінити поточне ім’я/нік '+existing+'?'))return;
            await api(aiPath+'/name/confirm',{
              name,evidence_ref:suggestion.evidence_ref,confirm_replace_existing:overwrite
            });
            item.display_name=name;
            aiStatus.textContent='Ім’я підтверджено: '+name;
          });
        }
      }else{
        appendText(card,'Відсутня інформація',report.missing_information);
        for(const funnel of (Array.isArray(report.funnels)?report.funnels:[])){
          appendText(card,'Воронка: '+String(funnel.product_id||'—'),[
            funnel.goal||'',funnel.rationale||'',
            'Джерела: '+(Array.isArray(funnel.evidence_refs)?funnel.evidence_refs.join(', '):'—')
          ]);
          for(const stage of (Array.isArray(funnel.stages)?funnel.stages:[])){
            appendText(card,'Етап: '+String(stage.stage||'—'),[
              stage.operator_action||'',stage.draft_message||'',stage.condition_to_continue||''
            ]);
          }
          appendText(card,'Ризики',funnel.risks);
        }
      }
      if(!card.querySelector('section'))appendText(card,'Повна відповідь AI',JSON.stringify(report,null,2));
      historyList.append(card);
    };
    const loadAiHistory=async()=>{
      historyList.replaceChildren(el('p','Завантаження історії AI…'));
      try{
        const data=await api(aiPath+'/history');
        if(!overlay.isConnected)return;
        historyList.replaceChildren();
        const records=Array.isArray(data.items)?data.items:[];
        // Separate per-contact AI history from bulk AI status: do not mislabel as absent.
        if(records.some(r=>r&&r.analysis_type==='interests')){
          const badge=document.querySelector('[data-crm-ai-contact-id=+CSS.escape(id)+]');
          if(badge){badge.textContent='AI ✓ Історія інтересів';badge.title='Є індивідуальний AI-аналіз у плані контакту (окремо від масового AI)';}
        }
        if(!records.length)historyList.append(el('p','Історія поки порожня.'));
        records.forEach(renderAnalysis);
      }catch(e){
        if(overlay.isConnected)historyList.replaceChildren(el('p','Не вдалося завантажити історію: '+String(e.message||e)));
      }
    };
    const runContactAI=async(kind)=>{
      const isInterest=kind==='interests';
      if(!isInterest&&!window.confirm('Створити AI-план воронок? Розсилки не запускаються.'))return;
      interestBtn.disabled=true;funnelBtn.disabled=true;
      aiStatus.style.color='#475569';
      aiStatus.textContent=isInterest?'Виконується AI-аналіз…':'AI готує план воронок…';
      try{
        const endpoint=isInterest?aiPath+'/interests/analyze':aiPath+'/funnels/plan';
        const result=await api(endpoint,{
          contact_id:id,dry_run:true,auto_send:false,require_operator_approval:true
        });
        if(!overlay.isConnected)return;
        if(!result.persisted)throw new Error('Сервер не підтвердив збереження аналізу');
        await loadAiHistory();
        if(isInterest)await load();
        aiStatus.textContent='Новий аналіз збережено в історії. Попередні записи не змінені.';
        aiStatus.style.color='#166534';
      }catch(e){
        if(!overlay.isConnected)return;
        const msg=String(e?.message||e);
        aiStatus.textContent=msg.includes('409')
          ?'Немає текстової Instagram-переписки для цього контакту.'
          :'AI-операцію не виконано: '+msg;
        aiStatus.style.color='#b91c1c';
      }finally{
        if(overlay.isConnected){interestBtn.disabled=false;funnelBtn.disabled=false;}
      }
    };

    interestBtn.addEventListener('click',()=>runContactAI('interests'));
    funnelBtn.addEventListener('click',()=>runContactAI('funnels'));

    const content=el('div');content.setAttribute('aria-live','polite');dialog.append(content);
    overlay.append(dialog);document.body.append(overlay);
    loadAiHistory();
    overlay.addEventListener('click',e=>{if(e.target===overlay)dismiss();});
    document.addEventListener('keydown',onKey);close.focus();
    // crm-interests-human-v18: presentation only; preserve original CRM facts and source data.
    const section=(heading,records)=>{
      const panel=el('div');panel.style.cssText='margin:16px 0;padding:14px;border:1px solid #e2e8f0;border-radius:10px';
      panel.append(el('h3',heading));
      if(!Array.isArray(records)||!records.length){panel.append(el('p','Поки немає записів'));content.append(panel);return;}
      if(heading==='Інтереси та потреби'){
        const labels={need:'Потреба',interest:'Інтерес',preference:'Уподобання',objection:'Заперечення',note:'Примітка'};
        const textValue=(v)=>{
          if(v===null||v===undefined)return '';
          if(Array.isArray(v))return v.map(textValue).filter(Boolean).join('; ');
          if(typeof v==='object')return String(v.text||v.value||v.description||'').trim();
          return String(v).trim();
        };
        const isQwen=(r)=>String(r.source||'').toLowerCase().includes('qwen');
        const hasEvidence=(r)=>{
          const refs=r.evidence_refs;
          return Array.isArray(refs)?refs.length>0:typeof refs==='string'&&refs.trim()!==''&&refs.trim().toLowerCase()!=='немає';
        };
        let shown=0;
        records.forEach(r=>{
          if(!r||typeof r!=='object')return;
          const value=textValue(r.value??r.text??r.description);
          if(!value)return;
          shown++;
          const entry=el('div');entry.style.cssText='padding:12px 0;border-bottom:1px solid #e2e8f0;overflow-wrap:anywhere';
          const label=labels[String(r.kind||'').toLowerCase()]||'Інформація про клієнта';
          const headingEl=el('strong',label);headingEl.style.cssText='display:block;margin-bottom:5px';
          entry.append(headingEl,el('div',value));
          const source=String(r.source||'');
          const qwen=isQwen(r);
          const channel=source.toLowerCase().includes('instagram')?'Instagram':source.toLowerCase().includes('telegram')?'Telegram':'';
          const rawDate=r.created_at||r.analyzed_at||r.date||'';
          let date='';
          if(rawDate){const parsed=new Date(rawDate);date=Number.isNaN(parsed.getTime())?'':parsed.toLocaleDateString('uk-UA');}
          const meta=[qwen?'AI-аналіз Qwen':(channel?'Джерело: '+channel:''),qwen&&channel?channel:'',date].filter(Boolean).join(' · ');
          if(meta){const line=el('div',meta);line.style.cssText='font-size:12px;color:#64748b;margin-top:6px';entry.append(line);}
          const status=String(r.status||'').toUpperCase();
          if(qwen&&(status==='UNVERIFIED'||status==='NO_EVIDENCE'||!hasEvidence(r))){
            const caution=el('div','Припущення AI — не підтверджено повідомленнями. Потрібна перевірка.');
            caution.style.cssText='font-size:12px;color:#92400e;margin-top:5px';entry.append(caution);
          }
          panel.append(entry);
        });
        if(!shown)panel.append(el('p','Змістовних записів поки немає'));
        content.append(panel);return;
      }
      records.forEach((record,index)=>{
        const card=el('div');card.style.cssText='padding:10px 0;border-bottom:1px solid #e2e8f0;overflow-wrap:anywhere';
        const title=record.product_name||record.title||record.name||record.stage||record.action_type||record.status||('Етап '+(index+1));
        card.append(el('strong',title));
        Object.entries(record).filter(([k,v])=>v!==null&&v!==''&&v!==undefined&&k!=='id'&&k!=='contact_id'&&k!=='product_name'&&k!=='title'&&k!=='name').slice(0,12).forEach(([k,v])=>{
          card.append(el('div',k+': '+(typeof v==='object'?JSON.stringify(v):String(v))));
        });
        panel.append(card);
      });
      content.append(panel);
    };
    const load=async()=>{
      content.replaceChildren(el('p','Завантаження карти…'));
      try{
        const result=await api('/api/crm/unified/contacts/'+encodeURIComponent(id)+'/outcomes');
        if(!overlay.isConnected)return;
        content.replaceChildren();
        try {
          const ctx=await api('/api/crm/contacts/'+encodeURIComponent(id)+'/context');
          if(!overlay.isConnected)return;
          const facts=Array.isArray(ctx.facts)?ctx.facts:[];
          // Group membership is context, not an evidenced intention to purchase.
          const bvMembership=facts.some(f=>f && f.source==='telegram_group_membership' &&
            f.kind==='interest' && f.value==='warm_group_member' &&
            /^group:-1004495667251:user:[0-9]+$/.test(String(f.evidence_ref||'')));
          if(bvMembership){
            const badge=el('span','Telegram · Група БВ');
            badge.style.cssText='display:inline-block;margin:8px 0;padding:5px 10px;border-radius:999px;background:#e0f2fe;color:#075985;border:1px solid #7dd3fc;font-size:12px;font-weight:600';
            badge.title='Підтверджена участь у групі; не є підтвердженим наміром покупки';
            content.append(badge);
            const contextNote=el('p','Контекст: учасник групи БВ. Інтерес до покупки потребує окремих доказів із повідомлень.');
            contextNote.style.cssText='font-size:12px;color:#64748b;margin:4px 0 10px';
            content.append(contextNote);
          }
          // crm-qwen-interests-v17: merge saved bulk Qwen insights into the EXISTING interests section.
          const existingInterests=facts.filter(f=>
            ['interest','need','preference','objection','note'].includes(f.kind) &&
            !(f.source==='telegram_group_membership' && f.value==='warm_group_member'));
          const qwenInterests=[];
          try {
            const bulkData=await api('/api/crm/bulk-ai/contact/'+encodeURIComponent(id)+'/history');
            if(!overlay.isConnected)return;
            const bulkRecords=Array.isArray(bulkData.history)?bulkData.history:[];
            const parseBulk=(value)=>{
              if(value&&typeof value==='object')return value;
              try{return JSON.parse(value||'{}')||{}}catch(_){return {}}
            };
            const seen=new Set();
            bulkRecords.forEach(record=>{
              const payload=parseBulk(record.result_json);
              const analysis=payload.analysis&&typeof payload.analysis==='object'?payload.analysis:{};
              const source=String(record.channel||'Qwen');
              const status=String(record.status||'UNKNOWN');
              const date=String(record.created_at||'');
              const evidence=Array.isArray(analysis.evidence_refs)?analysis.evidence_refs:[];
              const meta='Qwen · '+source+' · '+status+(date?' · '+date:'');
              const add=(kind,label,value)=>{
                const values=Array.isArray(value)?value:[value];
                values.forEach(v=>{
                  if(v===null||v===undefined||typeof v==='object')return;
                  const text=String(v).trim();
                  if(!text||['none','null','unknown','not specified','не визначено'].includes(text.toLowerCase()))return;
                  const key=[source,kind,text].join('|');
                  if(seen.has(key))return;
                  seen.add(key);
                  qwenInterests.push({kind,source:meta,title:label,value:text,
                    status:status==='UNVERIFIED'||status==='NO_EVIDENCE'?'Не підтверджено повідомленнями':status,
                    evidence_refs:evidence.length?evidence.join(', '):'Немає'});
                });
              };
              // crm-qwen-analysis-v2: full structured report, historical results remain intact.
              add('note','Висновок Qwen',analysis.summary);
              add('need','Потреба',Array.isArray(analysis.needs)&&analysis.needs.length?analysis.needs:analysis.need);
              add('interest','Інтерес до продукту',analysis.product_interest);
              add('objection','Заперечення',analysis.objections);
              add('note','Сигнали покупки',analysis.buying_signals);
              add('note','Невизначеності',analysis.uncertainties);
              add('note','Рекомендовані дії',analysis.recommended_operator_actions);
            });
          } catch(e) {
            // Do not hide existing CRM facts if the bulk-history API is unavailable.
            const warning=el('p','Не вдалося завантажити результати Qwen: '+String(e?.message||e));
            warning.style.cssText='font-size:12px;color:#b45309';
            content.append(warning);
          }
          // crm-deepseek-full-report-v192: latest saved interests analysis only; historical records remain in AI history.
          const deepseekInterests=[];
          try {
            const aiData=await api(aiPath+'/history');
            if(!overlay.isConnected)return;
            const records=Array.isArray(aiData.items)?aiData.items:[];
            const latest=records.filter(r=>r&&r.analysis_type==='interests'&&
              String(r.model_source||'').toLowerCase()==='deepseek')
              .sort((a,b)=>String(b.created_at||'').localeCompare(String(a.created_at||'')))[0];
            if(latest){
              const report=latest.result&&typeof latest.result==='object'?latest.result:{};
              const date=String(latest.created_at||'');
              const source='DeepSeek'+(date?' · '+date:'');
              const seenDeepseek=new Set();
              const normalize=(v)=>String(v||'').trim().replace(/\s+/g,' ').toLocaleLowerCase();
              const readable=(value)=>{
                if(typeof value==='string'||typeof value==='number')return String(value).trim();
                if(!value||typeof value!=='object')return '';
                return String(value.text||value.value||value.description||value.reason||value.summary||value.name||'').trim();
              };
              const add=(kind,label,raw)=>{
                for(const item of (Array.isArray(raw)?raw:[raw])){
                  const value=readable(item);
                  if(!value||['none','null','unknown','не визначено'].includes(normalize(value)))continue;
                  const key=kind+'|'+normalize(value);
                  if(seenDeepseek.has(key))continue;
                  seenDeepseek.add(key);
                  deepseekInterests.push({kind,title:label,value,source,
                    status:'Пропозиція DeepSeek — потребує перевірки оператором'});
                }
              };
              add('note','Загальний висновок DeepSeek',report.summary);
              add('need','Потреба',report.needs);
              add('objection','Заперечення',report.objections);
              add('note','Сигнали покупки',report.buying_signals);
              add('note','Що потрібно уточнити',report.uncertainties);
              add('note','Рекомендовані дії менеджера',report.recommended_operator_actions);
              for(const interest of (Array.isArray(report.product_interests)?report.product_interests:[])){
                if(!interest||typeof interest!=='object')continue;
                const product=String(interest.product_name||interest.product_id||'').trim();
                const reason=String(interest.reason||'').trim();
                const refs=Array.isArray(interest.evidence_refs)?interest.evidence_refs.filter(Boolean):[];
                const description=[product?'Продукт: '+product:'',reason,refs.length?'Джерела повідомлень: '+refs.join(', '):''].filter(Boolean).join(' — ');
                add('interest','Інтерес до продукту',description);
              }
            }
          }catch(err){
            const warning=el('p','Не вдалося завантажити історію DeepSeek: '+String(err?.message||err));
            warning.style.cssText='font-size:12px;color:#b45309';content.append(warning);
          }
          section('Інтереси та потреби',existingInterests.concat(qwenInterests,deepseekInterests));
          section('Підтверджені покупки',ctx.verified_purchases);
          section('Раніше запропоновані продукти',ctx.previous_recommendations);
          if(Array.isArray(ctx.verified_purchases)&&ctx.verified_purchases.length&&item.lifecycle==='cold'){
            const warning=el('p','Статус cold суперечить наявності підтверджених покупок. Перевірте прив’язку платежів і статус контакту.');
            warning.style.cssText='color:#9a3412;font-weight:600';
            content.prepend(warning);
          }
        }catch(e){content.append(el('p','Історія інтересів і покупок недоступна: '+e.message));}
        section('Плани просування продуктів',result.growth_plans);
        section('Етапи та дії оператора',result.actions);
        section('Консультації',result.consultations);
        section('Замовлення',result.orders);
        section('Підтверджені оплати',result.confirmed_payments);
        content.append(el('p','AI-розробка персональної воронки поки не підключена до серверного API. Ця кнопка створює чернетку Growth Planner, не AI-воронку.'));
        if(!Array.isArray(result.growth_plans)||!result.growth_plans.length){
          const note=el('p','Плану ще немає. Можна підготувати чернетку після перевірки готовності клієнта.');
          content.append(note);
          const prepare=el('button','Створити чернетку плану (без AI)','btn');prepare.type='button';
          prepare.addEventListener('click',async()=>{
            prepare.disabled=true;
            try{
              const readiness=await api('/api/crm/unified/contacts/'+encodeURIComponent(id)+'/growth-readiness');
              if(readiness.ready_to_prepare !== true){
                content.append(el('p','Перевірка готовності: '+JSON.stringify(readiness)));
                return;
              }
              if(!window.confirm('Створити чернетку плану для '+crmContactName(item)+'? Жодних повідомлень клієнту не надсилати.'))return;
              await api('/api/crm/unified/contacts/'+encodeURIComponent(id)+'/prepare-growth',{confirm:true});
              await load();
            }catch(e){content.append(el('p','Не вдалося підготувати план: '+e.message));}
            finally{prepare.disabled=false;}
          });
          content.append(prepare);
        }
      }catch(e){if(overlay.isConnected)content.replaceChildren(el('p','Не вдалося завантажити карту: '+e.message));}
    };
    await load();
  }
  // crm-ai-status-v1: statuses are historical and read-only; no AI job is started.
  // CRM_AI_QUEUE_VISIBILITY_V4
  let crmAiQueueSummary = {};
  let crmAiStatusByContact = {};
  let crmAiStatusFilter = 'all';
  let crmAiStatusLoading = false;
  let crmAiStatusLoaded = false;
  let crmAiStatusFailed = false;
  function crmAiStatus(item) {
    const entry=crmAiStatusByContact[String(item.id)] || null;
    if(!entry)return 'pending';
    const states=Object.values(entry.channels||{}).map(x=>x.status);
    if(states.includes('REVIEW'))return 'review';
    if(states.includes('NO_EVIDENCE'))return 'no_evidence';
    if(states.some(x=>['INVALID','ERROR','TIMEOUT'].includes(x)))return 'failed';
    if(states.includes('UNVERIFIED'))return 'unverified';
    if(states.includes('INSUFFICIENT_DATA'))return 'insufficient';
    return 'pending';
  }
  async function crmAiStatusReload() {
    if(crmAiStatusLoading)return;
    crmAiStatusLoading=true;
    try {
      const data=await api('/api/crm/bulk-ai/status-summary');
      crmAiStatusByContact=data.contacts||{};
      crmAiQueueSummary=data.queue_summary||{};
      crmAiStatusLoaded=true;crmAiStatusFailed=false;
      crmInterestLoaded=false;
    } catch(err) {
      crmAiStatusFailed=true;status('Не вдалося завантажити AI-статуси: '+err.message,true);
      console.warn('CRM AI status unavailable:',err.message);
    } finally {
      crmAiStatusLoading=false;
      renderRows();
    }
  }
  function crmAiStatusControls(target) {
    if(!['cold','warm'].includes(active))return;
    if(document.getElementById('crm_ai_status_controls'))return;
    const bar=el('div');bar.id='crm_ai_status_controls';
    bar.style.cssText='display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0';
    const label=el('label','AI-аналіз: ');
    const select=el('select');select.setAttribute('aria-label','Фільтр AI-аналізу');
    [['all','Усі'],['review','Є висновок'],['no_evidence','Без доказів'],['pending','Без результату масового AI'],['failed','Помилка AI'],['unverified','Без доказів · перевірити'],['insufficient','Недостатньо даних']].forEach(([v,t])=>{
      const option=el('option',t);option.value=v;select.append(option);
    });
    select.value=crmAiStatusFilter;
    select.addEventListener('change',()=>{crmAiStatusFilter=select.value;page=0;renderRows();});
    const refreshBtn=el('button','↻ Оновити AI-статуси','btn');refreshBtn.type='button';
    refreshBtn.addEventListener('click',crmAiStatusReload);
    const counts=el('span');counts.id='crm_ai_status_counts';counts.style.cssText='font-size:12px;color:#64748b';
    bar.append(label,select,refreshBtn,counts);
    crmInterestControls(bar);
    target.parentNode.insertBefore(bar,target);
  }
  function crmAiStatusBadge(item) {
    const s=crmAiStatus(item);
    const labels={review:'AI ✓ Є висновок',no_evidence:'AI ✓ Без доказів',pending:'AI · Статус не визначено',failed:'AI ! Помилка',unverified:'AI ? Перевірити',insufficient:'AI · Мало даних'};
    const eligibility=crmAiStatusByContact[String(item.id)]?.queue_eligibility;
    if(s==='pending'){
      if(eligibility==='ready')labels.pending='AI · Без аналізу · готовий';
      else if(eligibility==='no_dialogue')labels.pending='AI · Без аналізу · немає діалогу';
    }
    const badge=el('span',labels[s]);
    badge.dataset.crmAiContactId=String(item.id);
    const style={review:'background:#dcfce7;color:#166534',no_evidence:'background:#e0f2fe;color:#075985',pending:'background:#f1f5f9;color:#475569',failed:'background:#fee2e2;color:#991b1b',unverified:'background:#fef3c7;color:#92400e',insufficient:'background:#fef3c7;color:#92400e'};
    badge.style.cssText='display:inline-block;margin-left:6px;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap;'+style[s];
    const entry=crmAiStatusByContact[String(item.id)];
    if(entry)badge.title=Object.entries(entry.channels||{}).map(([ch,v])=>ch+': '+v.status+' ('+v.at+')').join('; ');
    return badge;
  }

  // crm-interest-counters-v1: read-only cohort counters; current V2.1 analyses only.
  let crmInterestRows=[];
  let crmInterestLoaded=false;
  let crmInterestLoading=false;
  let crmInterestError=null;
  // CRM_LEGACY_INTEREST_V3: strict evidence-gated legacy compatibility.
  // CRM_INTEREST_CLASSIFIER_V5: refusals are not positive service interest.
  function crmInterestClassify(row) {
    if(!row || !['REVIEW','NO_EVIDENCE','UNVERIFIED'].includes(row.status))return null;
    let raw;try{raw=JSON.parse(row.result_json||'{}')}catch(_){return null}
    const data=raw && raw.analysis && typeof raw.analysis==='object' && !Array.isArray(raw.analysis) ? raw.analysis : null;
    if(!data)return null;
    const summary=typeof data.summary==='string'?data.summary.trim():'';
    const evidence=(()=>{try{return JSON.parse(row.evidence_json||'[]')}catch(_){return []}})();
    const verified=row.status==='REVIEW'&&Array.isArray(evidence)&&evidence.length>0;
    const text=v=>typeof v==='string'?v.trim():'';
    const serviceText=[text(data.need),text(data.product_interest)].filter(Boolean).join(' ');
    const negative=/\b(?:відмов(?:а|ив|ила|ля|лено)|відхил(?:ив|ила|ено)|не\s+цікав(?:ить|о)|не\s+потрібн|не\s+хоч(?:е|у)|відмова|refus(?:al|ed)|reject(?:ed|ion)|not interested|declined)\b/i;
    const refusalSummary=/Заперечення\s*:\s*(?:Відмова|відмов)/i.test(summary);
    const explicitNoProfile=/Профільного інтересу до послуг не виявлено/i.test(summary);
    const positiveProfile=/Профільний інтерес\s*:\s*(?!немає|не\s+виявлено|відсутн)/i.test(summary);
    // A legacy need/product_interest value alone does not establish buying intent.
    // Positive service signals must be explicitly recorded and backed by evidence.
    const positiveSignal=/(?:хоч(?:е|у|уть)|цікав(?:ить|иться|люсь)|плану(?:є|ю)|запис(?:атись|атися|у)|замов(?:ити|ля)|куп(?:ити|лю)|готов(?:а|ий)\s+(?:придбати|купити)|вартіст(?:ь|ю)|скільки\s+коштує|ціна\s+(?:сеанс|консультац|курс|навчан)|навчан(?:ня|ні)\s*бв|регресі(?:я|ї|ю)|божественн(?:ий|ого)\s+потік|сеанс\s*бв|квантов(?:а|ої)\s+регрес)/i;
    const isNegative=refusalSummary||explicitNoProfile||negative.test(summary)||negative.test(serviceText);
    const profileOk=verified&&!isNegative&&Boolean(serviceText)&&
      (positiveProfile||positiveSignal.test(serviceText));
    // General interests are never inferred from old unstructured summaries.
    // Explicit no-profile classification requires a real semantic finding;
    // missing messages and failed AI runs remain unknown, not nonprofile.
    const noProfileWithTopic=explicitNoProfile && /Загальні теми\s*:\s*\S/i.test(summary);
    const generalMatch=summary.match(/Загальні теми\s*:\s*([^\n]+)/i);
    const generalOk=Boolean(noProfileWithTopic && generalMatch && generalMatch[1].trim().length>2);
    if(!profileOk&&!generalOk)return null;
    return {profile:profileOk,general:generalOk,summary};
  }

  async function crmInterestReload(){
    crmColdWorkGroup=null;crmColdWorkError=null;crmColdWorkLoad();
    if(crmInterestLoading)return;
    crmInterestLoading=true;
    try{
      const data=await api('/api/crm/bulk-ai-results');
      crmInterestRows=Array.isArray(data.items)?data.items:[];
      crmInterestLoaded=true;
    }catch(err){crmInterestLoaded=true;crmInterestError=String(err.message||err);console.warn('CRM interest counters unavailable',crmInterestError);status('Лічильники інтересів: '+crmInterestError,true)}
    finally{crmInterestLoading=false;renderRows()}
  }
  // CRM_INTEREST_V4: API lifecycle is authoritative; local tab items are optional.
  // CRM_COLD_WORKGROUP_V2: authoritative read-only campaign audience.
  let crmColdWorkGroup=null,crmColdWorkLoading=false,crmColdWorkError=null;
  let crmWarmInterestGroups=[];
  function crmColdWorkLoad(){
    if(crmColdWorkLoading)return;
    crmColdWorkLoading=true;
    api('/api/crm/interest-groups/v18').then(data=>{
      if(!Array.isArray(data.groups))throw Error('Invalid interest groups response');
      crmColdWorkGroup=data.groups.find(g=>g.lifecycle==='cold'&&g.category==='cold_no_profile')||{members:[],count:0};
      crmWarmInterestGroups=data.groups.filter(g=>String(g.lifecycle||'').toLowerCase()==='warm' && Array.isArray(g.members) && g.members.length>0);
      crmColdWorkError=null;
    }).catch(err=>{crmColdWorkError=String(err.message||err);crmColdWorkGroup=null;crmWarmInterestGroups=[]})
      .finally(()=>{crmColdWorkLoading=false;renderRows()});
  }
  function crmColdWorkOpen(){
    if(!crmColdWorkGroup)return;
    const overlay=el('div');overlay.style.cssText='position:fixed;inset:0;z-index:100050;background:rgba(15,23,42,.6);display:flex;align-items:center;justify-content:center;padding:12px';
    const dialog=el('div');dialog.style.cssText='background:#fff;color:#0f172a;width:min(1000px,96vw);max-height:90vh;overflow:auto;border-radius:14px;padding:18px';
    const close=()=>overlay.remove();dialog.append(el('h3','Без підтвердженого профільного інтересу · '+crmColdWorkGroup.members.length));
    const done=el('button','Закрити','btn');done.onclick=close;dialog.append(done);
    const info=el('p','Непрофільний інтерес — підтверджений сторонній діалог. Інтерес не визначено — недостатньо доказів. Обидві категорії в одній робочій аудиторії.');dialog.append(info);
    const search=el('input');search.placeholder='Пошук контакту';search.style.cssText='padding:9px;width:95%;margin:10px 0';dialog.append(search);
    const holder=el('div');dialog.append(holder);
    const draw=()=>{holder.replaceChildren();const table=el('table');table.style.width='100%';for(const m of crmColdWorkGroup.members.filter(m=>(m.display_name+' '+m.contact_id).toLowerCase().includes(search.value.toLowerCase()))){
      const tr=el('tr');for(const v of [m.display_name,m.reason==='explicit_no_profile'?'Непрофільний інтерес':'Інтерес не визначено']){const td=el('td',v);td.style.padding='8px';tr.append(td)}
      const td=el('td'),btn=el('button','Знайти в CRM','btn');btn.onclick=()=>{close();crmHighlightedContactId=String(m.contact_id);page=0;const inp=document.getElementById('crm_native_search');if(inp)inp.value=m.display_name;renderRows();};td.append(btn);tr.append(td);table.append(tr)
    }holder.append(table)};search.oninput=draw;draw();overlay.append(dialog);document.body.append(overlay);
  }
  // CRM_WARM_INTEREST_GROUPS_V1: display existing server-generated groups; no AI rerun.
  function crmWarmGroupsOpen(profileOnly=false){
    const groups=profileOnly
      ? crmWarmInterestGroups.filter(crmIsProductInterestGroup)
      : crmWarmInterestGroups;
    const overlay=el('div');overlay.style.cssText='position:fixed;inset:0;z-index:100050;background:rgba(15,23,42,.6);display:flex;align-items:center;justify-content:center;padding:12px';
    const dialog=el('div');dialog.style.cssText='background:#fff;color:#0f172a;width:min(1050px,96vw);max-height:90vh;overflow:auto;border-radius:14px;padding:18px';
    dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');
    const dismiss=()=>{overlay.remove();document.removeEventListener('keydown',esc)};
    const esc=e=>{if(e.key==='Escape')dismiss()};
    dialog.append(el('h3',profileOnly
      ? 'Профільні продуктові інтереси · теплі клієнти'
      : 'Сформовані групи інтересів · теплі клієнти'));
    const done=el('button','Закрити','btn');done.addEventListener('click',dismiss);dialog.append(done);
    const search=el('input');search.placeholder='Пошук групи або контакту';search.style.cssText='display:block;margin:12px 0;padding:9px;width:95%;border:1px solid #cbd5e1;border-radius:8px';dialog.append(search);
    const holder=el('div');dialog.append(holder);
    const draw=()=>{
      holder.replaceChildren();const term=search.value.trim().toLowerCase();let shown=0;
      for(const g of groups){
        const members=g.members.filter(m=>String((m.display_name||'')+' '+(m.contact_id||m.id||'')+' '+(g.label||g.name||g.category||'')).toLowerCase().includes(term));
        if(!members.length)continue;
        shown+=members.length;
        const title=el('h4',String(g.label||g.name||g.category||'Група')+' · '+members.length);title.style.margin='16px 0 6px';holder.append(title);
        const table=el('table');table.style.cssText='width:100%;border-collapse:collapse';
        for(const m of members){
          const tr=el('tr');tr.style.borderBottom='1px solid #e2e8f0';
          const name=el('td',m.display_name||'Ім’я не отримано');name.style.padding='8px';tr.append(name);
          const reason=el('td',m.reason||'');reason.style.padding='8px';tr.append(reason);
          const action=el('td');action.style.padding='8px';
          const jump=el('button','Знайти в CRM','btn');jump.type='button';
          jump.addEventListener('click',async()=>{
            const wanted=String(m.contact_id||m.id||'');if(!wanted)return;
            jump.disabled=true;
            try{
              const data=await api('/api/crm/contacts?lifecycle=warm');
              const rows=Array.isArray(data.items)?data.items:[];
              const index=rows.findIndex(x=>String(x.id)===wanted);
              if(index<0)throw Error('Контакт відсутній у теплій таблиці');
              dismiss();active='warm';items=rows;page=Math.floor(index/pageSize);sortColumn=null;crmAiStatusFilter='all';crmHighlightedContactId=wanted;
              layout();renderRows();status('Знайдено: '+crmContactName(rows[index]));
              document.querySelector('[data-crm-contact-id="'+wanted.replace(/[^a-zA-Z0-9_-]/g,'')+'"]')?.scrollIntoView({block:'center'});
            }catch(err){window.alert('Перехід не виконано: '+String(err.message||err));}
            finally{jump.disabled=false;}
          });action.append(jump);tr.append(action);table.append(tr);
        }holder.append(table);
      }
      if(!shown)holder.append(el('p','За цим пошуком контактів немає.'));
    };
    search.addEventListener('input',draw);draw();overlay.append(dialog);document.body.append(overlay);
    overlay.addEventListener('click',e=>{if(e.target===overlay)dismiss()});document.addEventListener('keydown',esc);search.focus();
  }
  // CRM_WARM_PROFILE_COUNTER_V2
  function crmIsProductInterestGroup(group){
    const category=String(group.category||'').toLowerCase();
    return category==='confirmed_product'||category==='product_marker';
  }

  function crmWarmProfileIds(){
    const ids=new Set();
    for(const group of crmWarmInterestGroups){
      if(!crmIsProductInterestGroup(group))continue;
      for(const member of (Array.isArray(group.members)?group.members:[])){
        const id=String(member.contact_id||member.id||'').trim();
        if(id)ids.add(id);
      }
    }
    return ids;
  }

  function crmInterestCohort(kind){
    if(!['cold','warm'].includes(active))return [];
    const current=new Map(items.map(item=>[String(item.id),item]));
    const matches=new Map();
    for(const row of crmInterestRows){
      if(String(row.lifecycle||'').toLowerCase()!==active)continue;
      const classification=crmInterestClassify(row);
      if(!classification||!classification[kind])continue;
      const id=String(row.contact_id||'');if(!id)continue;
      const item=current.get(id)||{id,display_name:row.display_name||'',lifecycle:row.lifecycle};
      const existing=matches.get(id);
      if(!existing||String(row.created_at)>String(existing.row.created_at))matches.set(id,{item,row,classification});
    }
    return [...matches.values()].sort((a,b)=>String(b.row.created_at).localeCompare(String(a.row.created_at)));
  }
  function crmInterestOpen(kind){
    const records=crmInterestCohort(kind);
    const overlay=el('div');overlay.style.cssText='position:fixed;inset:0;z-index:100050;background:rgba(15,23,42,.6);display:flex;align-items:center;justify-content:center;padding:12px';
    const dialog=el('div');dialog.style.cssText='background:#fff;color:#0f172a;width:min(1100px,96vw);max-height:90vh;overflow:auto;border-radius:14px;padding:18px';
    dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');
    const heading=el('h3',(kind==='profile'?'Профільні':'Непрофільні')+' інтереси · '+records.length);
    const close=()=>{overlay.remove();document.removeEventListener('keydown',onEsc)};
    const onEsc=e=>{if(e.key==='Escape')close()};
    const done=el('button','Закрити','btn');done.addEventListener('click',close);
    dialog.append(heading,done);
    const search=el('input');search.placeholder='Пошук за ім’ям або висновком';search.style.cssText='display:block;margin:12px 0;padding:9px;width:95%;border:1px solid #cbd5e1;border-radius:8px';dialog.append(search);
    const holder=el('div');holder.style.overflowX='auto';dialog.append(holder);
    function draw(){
      holder.replaceChildren();const term=search.value.toLowerCase();
      const list=records.filter(x=>(crmContactName(x.item)+' '+x.classification.summary).toLowerCase().includes(term));
      const table=el('table');table.style.cssText='width:100%;border-collapse:collapse;min-width:650px';
      const head=el('tr');for(const name of ['Контакт','Канал','AI-висновок','Дата','Дія']){const th=el('th',name);th.style.cssText='padding:9px;text-align:left;border-bottom:1px solid #cbd5e1';head.append(th)}table.append(head);
      for(const entry of list){
        const tr=el('tr');const values=[crmContactName(entry.item),entry.row.channel,entry.classification.summary,entry.row.created_at];
        for(const value of values){const td=el('td',value);td.style.cssText='padding:9px;border-bottom:1px solid #e2e8f0;vertical-align:top';tr.append(td)}
        const td=el('td');const jump=el('button','Знайти в CRM','btn');jump.type='button';jump.addEventListener('click',()=>{
          close();crmHighlightedContactId=String(entry.item.id);crmAiStatusFilter='all';page=0;
          const input=document.getElementById('crm_native_search');if(input)input.value=crmContactName(entry.item);
          renderRows();document.getElementById('crm_native_table')?.scrollIntoView({behavior:'smooth',block:'start'});
          status('Контакт виділено у таблиці. Відкрий його картку з рядка.');
        });td.append(jump);tr.append(td);table.append(tr);
      }holder.append(table);if(!list.length)holder.append(el('p','Контактів немає.'));
    }
    search.addEventListener('input',draw);draw();overlay.append(dialog);document.body.append(overlay);
    overlay.addEventListener('click',e=>{if(e.target===overlay)close()});document.addEventListener('keydown',onEsc);search.focus();
  }
  function crmInterestControls(bar){
    if(!['cold','warm'].includes(active))return;
    if(!crmInterestLoaded&&!crmInterestLoading){crmInterestLoading=true;
      api('/api/crm/bulk-ai-results').then(data=>{if(!Array.isArray(data.items))throw new Error('Invalid AI results response');crmInterestRows=data.items;crmInterestError=null;crmInterestLoaded=true})
      .catch(err=>{crmInterestLoaded=true;crmInterestError=String(err.message||err);console.warn('CRM interest counters unavailable',crmInterestError);status('Лічильники інтересів: '+crmInterestError,true)})
      .finally(()=>{crmInterestLoading=false;renderRows()});
    }
    if(!crmColdWorkGroup&&!crmColdWorkLoading&&!crmColdWorkError)crmColdWorkLoad();
    const profile=crmInterestCohort('profile').length,general=crmInterestCohort('general').length;
    if(active==='warm'){
      const ids=crmWarmProfileIds();

      const b=el('button',
        'Профільні інтереси: '+
        (crmColdWorkError?'Помилка':crmColdWorkLoading?'…':ids.size),
        'btn');

      b.type='button';
      b.disabled=crmColdWorkLoading||!!crmColdWorkError||!ids.size;
      b.title='Унікальні контакти у продуктових групах CRM';
      b.addEventListener('click',()=>crmWarmGroupsOpen(true));
      bar.append(b);

      const ai=el('button',
        'AI-підтверджено: '+
        (crmInterestError?'Помилка':crmInterestLoaded?profile:'…'),
        'btn');

      ai.type='button';
      ai.disabled=!crmInterestLoaded||!!crmInterestError;
      ai.addEventListener('click',()=>crmInterestOpen('profile'));
      bar.append(ai);
    }else{
      const button=el('button',
        'Профільні інтереси (AI): '+
        (crmInterestError?'Помилка':crmInterestLoaded?profile:'…'),
        'btn');

      button.type='button';
      button.disabled=!crmInterestLoaded||!!crmInterestError;
      button.addEventListener('click',()=>crmInterestOpen('profile'));
      bar.append(button);
    }
    if(active==='cold'){
      const n=crmColdWorkGroup?crmColdWorkGroup.members.length:'…';
      const b=el('button','Без профільного інтересу: '+(crmColdWorkError?'Помилка':n),'btn');
      b.type='button';b.disabled=!crmColdWorkGroup;b.onclick=crmColdWorkOpen;
      b.title=crmColdWorkError||'Спільна холодна робоча аудиторія';bar.append(b);
    }
    if(active==='warm'){
      const count=crmWarmInterestGroups.reduce((n,g)=>n+g.members.length,0);
      const b=el('button','Сформовані групи: '+(crmColdWorkError?'Помилка':crmColdWorkLoading?'…':crmWarmInterestGroups.length)+' · контактів: '+count,'btn');
      b.type='button';b.disabled=crmColdWorkLoading||!!crmColdWorkError||!crmWarmInterestGroups.length;
      b.title=crmColdWorkError||'Готові групи з API без повторного AI-аналізу';b.addEventListener('click',crmWarmGroupsOpen);bar.append(b);
    }
    const reload=el('button','↻ Інтереси','btn');reload.type='button';reload.addEventListener('click',crmInterestReload);bar.append(reload);
  }

  // crm-products-cards-v1: catalog is a collection of editable product cards.
  // crm-product-render-v3: independent cards with visible errors, no silent removal.
  // crm-product-tables-v4: two explicit tables; no nested section/card styling.
  function renderProductCards(target) {
    const term=(document.getElementById('crm_native_search')?.value||'').trim().toLowerCase();
    const products=items.filter(p=>p&&typeof p==='object'&&[p.id,p.name,p.description,p.audience,...(Array.isArray(p.tags)?p.tags:[])].join(' ').toLowerCase().includes(term));
    const intro=el('p','Каталог продуктів · '+products.length+' із '+items.length);
    intro.style.cssText='margin:8px 0 16px;color:#475569';target.append(intro);
    const highIds=new Set(['regression','bv_training','numerology_course','divine_flow','mentorship','ethics_power']);
    const lowIds=new Set(['karma_reading','numerology_self','horary','horary_5','bv_session','bv_complex']);
    const tier=p=>{
      const id=String(p.id||'').toLowerCase(),name=String(p.name||'').toLowerCase();
      if(highIds.has(id)||/регрес|навчання бв|курс нумеролог|божественний потік|наставництво|етика.*сила/.test(name))return 'high';
      if(lowIds.has(id)||/кармічний розбір|нумеролог для себе|хорар|сеанс бв|комплекс бв/.test(name))return 'low';
      return 'other';
    };
    const money=p=>{
      if(p.price_minor==null)return 'Не вказана';
      const amount=Number(p.price_minor)/100;
      return Number.isFinite(amount)?amount.toLocaleString('uk-UA',{minimumFractionDigits:0,maximumFractionDigits:2})+' '+(p.currency||''):'Некоректна ціна';
    };
    const groups=[['low','Низькочекові продукти'],['high','Високочекові продукти'],['other','Без визначеної категорії']];
    const counts={low:0,high:0,other:0};
    const tables={};
    for(const [key,label] of groups){
      const wrap=el('div');wrap.style.cssText='display:block!important;visibility:visible!important;opacity:1!important;margin:20px 0 26px;width:100%';
      const heading=el('h3',label);heading.style.cssText='display:block!important;font-size:20px;margin:0 0 10px';wrap.append(heading);
      const scroll=el('div');scroll.style.cssText='display:block!important;overflow-x:auto;width:100%';
      const table=el('table');table.style.cssText='display:table!important;visibility:visible!important;opacity:1!important;width:100%;border-collapse:collapse;background:white;min-width:440px';
      const thead=el('thead'),head=el('tr');
      for(const name of ['Назва продукту','Ціна','Дія']){
        const th=el('th',name);th.style.cssText='text-align:left;padding:12px;border-bottom:2px solid #cbd5e1';head.append(th);
      }
      thead.append(head);table.append(thead);
      const tbody=el('tbody');table.append(tbody);scroll.append(table);wrap.append(scroll);target.append(wrap);
      tables[key]={wrap,tbody};
    }
    for(const p of products){
      try{
        const group=tier(p);counts[group]++;
        const row=el('tr');
        const name=el('td',p.name||p.id||'Без назви');
        name.style.cssText='padding:12px;border-bottom:1px solid #e2e8f0;font-weight:600';
        const price=el('td',money(p));price.style.cssText='padding:12px;border-bottom:1px solid #e2e8f0;white-space:nowrap';
        const action=el('td');action.style.cssText='padding:12px;border-bottom:1px solid #e2e8f0';
        const edit=el('button','✏️ Редагувати','btn');edit.type='button';
        edit.addEventListener('click',()=>{
          const overlay=el('div');overlay.style.cssText='position:fixed;inset:0;z-index:100010;background:rgba(15,23,42,.65);display:flex;align-items:center;justify-content:center;padding:14px';
          const dialog=el('div');dialog.style.cssText='width:min(680px,96vw);max-height:92vh;overflow:auto;background:white;color:#0f172a;border-radius:14px;padding:22px;display:grid;gap:12px';
          dialog.setAttribute('role','dialog');dialog.setAttribute('aria-modal','true');dialog.append(el('h3','Редагування: '+(p.name||p.id)));
          const fields={};
          const field=(key,label,value,multiline=false)=>{
            const wrap=el('label');wrap.style.cssText='display:grid;gap:5px;font-weight:600';wrap.append(el('span',label));
            const input=el(multiline?'textarea':'input');input.value=value==null?'':String(value);if(multiline)input.rows=5;
            input.style.cssText='width:100%;box-sizing:border-box;padding:10px;border:1px solid #cbd5e1;border-radius:8px;font:inherit;font-weight:400';
            wrap.append(input);dialog.append(wrap);fields[key]=input;return input;
          };
          field('name','Назва продукту',p.name);field('description','Повний опис продукту',p.description,true);
          const audWrap=el('label');audWrap.append(el('span','Для кого продукт'));
          const audience=el('select');[['both','Усі клієнти'],['cold','Холодні ліди'],['warm','Теплі клієнти']].forEach(([v,t])=>{const opt=el('option',t);opt.value=v;audience.append(opt)});audience.value=p.audience||'both';audWrap.append(audience);dialog.append(audWrap);
          field('tags','Теги через кому',Array.isArray(p.tags)?p.tags.join(', '):'');field('url','HTTPS-посилання',p.url||'');
          field('price','Ціна',p.price_minor==null?'':(Number(p.price_minor)/100).toFixed(2).replace('.',','));field('currency','Валюта',p.currency||'');
          const enabled=el('input');enabled.type='checkbox';enabled.checked=Boolean(p.active);const enabledLabel=el('label');enabledLabel.append(enabled,el('span',' Продукт активний'));dialog.append(enabledLabel);
          dialog.append(el('p','ID: '+p.id+' (не змінюється)'));
          const error=el('p');error.style.color='#b91c1c';dialog.append(error);
          const actions=el('div');actions.style.cssText='display:flex;gap:10px;justify-content:flex-end';
          const cancel=el('button','Скасувати','btn'),save=el('button','Зберегти зміни','btn primary');
          const close=()=>{overlay.remove();document.removeEventListener('keydown',esc)};
          const esc=e=>{if(e.key==='Escape')close()};cancel.addEventListener('click',close);overlay.addEventListener('click',e=>{if(e.target===overlay)close()});
          save.addEventListener('click',async()=>{
            error.textContent='';const name=fields.name.value.trim(),description=fields.description.value.trim();
            if(!name||!description||name.length>200||description.length>1500){error.textContent='Назва й опис обов’язкові (до 200 і 1500 символів).';return;}
            const raw=fields.price.value.trim().replace(',','.');const amount=raw===''?null:Number(raw);
            if(raw!==''&&(!Number.isFinite(amount)||amount<0||Math.abs(amount*100-Math.round(amount*100))>0.000001)){error.textContent='Некоректна ціна.';return;}
            const currency=fields.currency.value.trim().toUpperCase();if(currency&&!/^[A-Z]{3}$/.test(currency)){error.textContent='Валюта має містити 3 літери.';return;}
            if(amount!==null&&!currency){error.textContent='Для ціни потрібна валюта.';return;}
            const url=fields.url.value.trim();if(url){try{const u=new URL(url);if(u.protocol!=='https:'||u.username||u.password)throw Error()}catch(_){error.textContent='Потрібне коректне HTTPS-посилання.';return;}}
            const payload={id:p.id,name,description,audience:audience.value,tags:fields.tags.value.split(',').map(x=>x.trim()).filter(Boolean),url:url||null,price_minor:amount===null?null:Math.round(amount*100),currency:currency||null,active:enabled.checked};
            save.disabled=true;
            try{await api('/api/crm/products',payload);close();await refresh();status('Продукт «'+name+'» збережено.');}
            catch(e){error.textContent='Не вдалося зберегти: '+e.message;save.disabled=false;}
          });
          actions.append(cancel,save);dialog.append(actions);overlay.append(dialog);document.body.append(overlay);document.addEventListener('keydown',esc);fields.name.focus();
        });
        action.append(edit);row.append(name,price,action);tables[group].tbody.append(row);
      }catch(error){
        const group=tier(p);counts[group]++;
        const row=el('tr');const cell=el('td','Помилка відображення «'+String(p.name||p.id||'')+'»: '+String(error.message||error));
        cell.colSpan=3;cell.style.cssText='padding:12px;color:#b91c1c';row.append(cell);tables[group].tbody.append(row);
        console.error('CRM product table row error',p.id,error);
      }
    }
    for(const [key] of groups){
      if(counts[key]===0){
        if(key==='other')tables[key].wrap.remove();
        else {const row=el('tr'),cell=el('td','Продуктів у цій категорії немає');cell.colSpan=3;cell.style.padding='12px';row.append(cell);tables[key].tbody.append(row)}
      }
    }
  }

  function renderLaunches(target) {
    const labels={content_plan:'Контент-план',campaign:'Кампанія',trigger:'Тригер',gift:'Лід-магніт',sale:'Продаж',payment:'Оплата',course:'Курс',feedback:'Відгук',assessment:'AI-аналіз',nurture:'Догрівання',mentoring:'Менторство',end:'Завершення'};
    const fresh=()=>({title:'Кармічний гайд',revision:0,graph:{nodes:Object.keys(labels).map(kind=>({id:kind,kind,config:{}})),edges:[...Object.keys(labels).slice(0,8).map((kind,i)=>({from:kind,to:Object.keys(labels)[i+1]})),{from:'assessment',to:'nurture'},{from:'assessment',to:'mentoring'},{from:'nurture',to:'mentoring'},{from:'mentoring',to:'end'}]}});
    let draft=fresh();
    const catalog=launchCatalog;
    if(!catalog){target.append(el('p','Каталог CRM недоступний. Оновіть сторінку.'));return;}
    const choices={product_id:catalog.products.map(p=>[p.id,p.name+(p.active?'':' (неактивний)')]),course_key:catalog.courses.map(p=>[p.course_key,p.name]),campaign_id:catalog.campaigns.map(p=>[p.id,p.title+' · '+p.channel])};
    choices.plan_id=catalog.plans.map(p=>[p.id,p.draft.title+' · '+p.status]);
    const picker=el('select');picker.append(new Option('Новий запуск',''));
    items.forEach(x=>picker.append(new Option(x.title,x.id)));
    const panel=el('div');target.append(picker,panel);
    const draw=()=>{
      panel.replaceChildren();
      const title=el('input');title.value=draft.title;title.oninput=()=>draft.title=title.value;
      panel.append(el('p','Чернетка · без розсилки та активації'),title);
      const viewport=el('div');viewport.style.cssText='overflow:auto;max-height:680px;border:1px solid #94a3b8;border-radius:8px;margin:12px 0';
      const nodes=el('div');nodes.style.cssText='position:relative;min-width:100%;background-image:radial-gradient(#94a3b855 1px,transparent 1px);background-size:20px 20px';
      const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
      svg.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
      nodes.append(svg);viewport.append(nodes);panel.append(viewport);
      const cards=new Map();
      const position=(n,i)=>{if(!Number.isFinite(n.x)||!Number.isFinite(n.y)){n.x=30+(i%4)*260;n.y=30+Math.floor(i/4)*250;}n.x=Math.max(0,Math.min(10000,n.x));n.y=Math.max(0,Math.min(10000,n.y));};
      const paint=()=>{
        let w=900,h=480;
        for(const n of draft.graph.nodes){const c=cards.get(n.id);if(!c)continue;c.style.left=n.x+'px';c.style.top=n.y+'px';w=Math.max(w,n.x+c.offsetWidth+40);h=Math.max(h,n.y+c.offsetHeight+40);}
        nodes.style.width=w+'px';nodes.style.height=h+'px';svg.replaceChildren();
        const defs=document.createElementNS(ns,'defs'),marker=document.createElementNS(ns,'marker'),arrow=document.createElementNS(ns,'path');
        marker.setAttribute('id','crm-launch-arrow');marker.setAttribute('viewBox','0 0 10 10');marker.setAttribute('refX','9');marker.setAttribute('refY','5');marker.setAttribute('markerWidth','7');marker.setAttribute('markerHeight','7');marker.setAttribute('orient','auto');arrow.setAttribute('d','M0 0 L10 5 L0 10 Z');arrow.setAttribute('fill','#64748b');marker.append(arrow);defs.append(marker);svg.append(defs);
        for(const e of draft.graph.edges){const f=draft.graph.nodes.find(n=>n.id===e.from),t=draft.graph.nodes.find(n=>n.id===e.to),fc=cards.get(e.from),tc=cards.get(e.to);if(!f||!t||!fc||!tc)continue;
          const right=t.x>=f.x,x1=f.x+(right?fc.offsetWidth:0),x2=t.x+(right?0:tc.offsetWidth),y1=f.y+fc.offsetHeight/2,y2=t.y+tc.offsetHeight/2,dx=Math.max(35,Math.abs(x2-x1)/2)*(right?1:-1);
          const p=document.createElementNS(ns,'path');p.setAttribute('d','M'+x1+' '+y1+' C'+(x1+dx)+' '+y1+' '+(x2-dx)+' '+y2+' '+x2+' '+y2);p.setAttribute('fill','none');p.setAttribute('stroke','#64748b');p.setAttribute('stroke-width','2');p.setAttribute('marker-end','url(#crm-launch-arrow)');svg.append(p);
        }
      };
      draft.graph.nodes.forEach((n,i)=>{
        position(n,i);
        const card=el('div');card.style.cssText='position:absolute;box-sizing:border-box;width:220px;border:1px solid #94a3b8;border-radius:8px;padding:12px;background:var(--card-bg,#f8fafc);color:#172033;box-shadow:0 2px 6px #0002';
        const handle=el('strong','⠿ '+(labels[n.kind]||n.kind));handle.style.cssText='display:block;cursor:grab;touch-action:none;user-select:none';
        handle.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();handle.setPointerCapture(e.pointerId);const sx=e.clientX,sy=e.clientY,ox=n.x,oy=n.y;handle.style.cursor='grabbing';handle.onpointermove=m=>{n.x=Math.max(0,Math.min(10000,Math.round(ox+m.clientX-sx)));n.y=Math.max(0,Math.min(10000,Math.round(oy+m.clientY-sy)));paint();};const stop=()=>{handle.onpointermove=null;handle.style.cursor='grab';};handle.onpointerup=stop;handle.onpointercancel=stop;handle.onlostpointercapture=stop;};
        card.append(handle,el('p',n.id));
        const fields={
          content_plan:[['plan_id','Контент-план'],['brief','Тема та завдання','area']],
          campaign:[['campaign_id','Кампанія'],['channel','Канал',['telegram','instagram','all']],['message_text','Рекламне повідомлення','area']],
          trigger:[['keyword','Кодове слово або +'],['channel','Канал',['telegram','instagram','all']]],
          gift:[['message_text','Повідомлення з подарунком','area'],['url','Посилання на подарунок','url']],
          sale:[['product_id','Продукт CRM'],['message_text','Вітальне повідомлення та пропозиція','area']],
          payment:[['url','Готове посилання WayForPay','url']],
          course:[['course_key','Курс'],['days','Кількість днів'],['lesson_time','Час уроку'],['reminder_time','Час нагадування'],['homework_mode','Звітність (none — без, self — відмітка, form — форма, review — перевірка)',['none','self','form','review']],['homework_reminders','Нагадування',['off','on']],['feedback_mode','Підсумковий відгук',['none','form']],['homework_questions','Питання ДЗ (кожне з нового рядка)','area'],['feedback_questions','Питання відгуку (кожне з нового рядка)','area']],
          feedback:[['message_text','Запитання для відгуку','area']],
          assessment:[['instructions','Критерії AI-оцінки','area']],
          nurture:[['campaign_id','Кампанія догрівання']],
          mentoring:[['product_id','Високочековий продукт'],['campaign_id','Кампанія']],
          end:[['message_text','Фінальне повідомлення','area']]
        };
        const cfg=el('div');cfg.style.cssText='display:grid;gap:6px';
        n.config=n.config||{};
        for(const [key,label,type] of fields[n.kind]||[]){
          const wrap=el('label',label);wrap.style.cssText='display:grid;gap:3px;font-size:12px';
          const options=choices[key];
          const input=el(options||Array.isArray(type)?'select':type==='area'?'textarea':'input');
          if(options){input.append(new Option('Не вибрано',''));options.forEach(([v,t])=>input.append(new Option(t,v)));if(n.config[key]&&!options.some(([v])=>v===n.config[key]))input.append(new Option('Недоступний запис: '+n.config[key],n.config[key]));}
          else if(Array.isArray(type)){input.append(new Option('Не вибрано',''));type.forEach(v=>input.append(new Option(v,v)));if(n.config[key]&&!type.includes(n.config[key]))input.append(new Option(String(n.config[key]),String(n.config[key])));}
          else if(type==='area')input.rows=3;else input.type=type==='url'?'url':'text';
          input.style.cssText='width:100%;box-sizing:border-box';input.value=n.config[key]??'';
          input.oninput=()=>{n.config[key]=input.value;};wrap.append(input);cfg.append(wrap);
        }
        const remove=el('button','Видалити','btn');remove.onclick=()=>{draft.graph.nodes=draft.graph.nodes.filter(x=>x.id!==n.id);draft.graph.edges=draft.graph.edges.filter(x=>x.from!==n.id&&x.to!==n.id);draw();};
        card.append(cfg,remove);nodes.append(card);cards.set(n.id,card);
      });paint();
      const reset=el('button','Вирівняти блоки','btn');reset.onclick=()=>{draft.graph.nodes.forEach((n,i)=>{n.x=30+(i%4)*260;n.y=30+Math.floor(i/4)*250;});paint();};panel.append(reset);
      const kind=el('select');Object.entries(labels).forEach(([k,v])=>kind.append(new Option(v,k)));
      const add=el('button','Додати блок','btn');add.onclick=()=>{draft.graph.nodes.push({id:'node_'+crypto.randomUUID(),kind:kind.value,config:{}});draw();};panel.append(kind,add);
      const from=el('select'),to=el('select');draft.graph.nodes.forEach(n=>{from.append(new Option(n.id,n.id));to.append(new Option(n.id,n.id));});
      const link=el('button','З’єднати','btn');link.onclick=()=>{if(from.value!==to.value&&!draft.graph.edges.some(e=>e.from===from.value&&e.to===to.value)){draft.graph.edges.push({from:from.value,to:to.value});draw();}};
      panel.append(el('h4','Зв’язки'),from,to,link);
      draft.graph.edges.forEach((e,i)=>{const line=el('div',e.from+' → '+e.to+' ');const del=el('button','×','btn');del.onclick=()=>{draft.graph.edges.splice(i,1);draw();};line.append(del);panel.append(line);});
      const save=el('button','Зберегти чернетку','btn');save.onclick=async()=>{if([...panel.querySelectorAll('input,textarea,select')].some(x=>!x.reportValidity()))return;save.disabled=true;try{const r=await api('/api/crm/launches',{id:draft.id||null,title:draft.title,revision:draft.revision,graph:draft.graph});draft.id=r.id;draft.revision=r.revision;const snapshot=JSON.parse(JSON.stringify(draft));const idx=items.findIndex(x=>x.id===r.id);if(idx<0){items.push(snapshot);picker.append(new Option(draft.title,r.id));}else{items[idx]=snapshot;[...picker.options].find(o=>o.value===r.id).text=draft.title;}picker.value=r.id;status('Чернетку збережено · версія '+r.revision); }catch(e){status(e.message,true);}finally{save.disabled=false;}};
      panel.append(save);
      const prepare=el('button','Підготувати Google-форми','btn');
      prepare.onclick=async()=>{
        const saved=items.find(x=>x.id===draft.id);
        if(!saved||JSON.stringify(saved.graph)!==JSON.stringify(draft.graph)||saved.title!==draft.title){status('Спочатку збережіть чернетку',true);return;}
        if(!window.confirm('Створити Google-ресурси для збереженої версії? Розсилка не запускається.'))return;
        prepare.disabled=true;
        try{const r=await api('/api/crm/launches/'+encodeURIComponent(draft.id)+'/prepare-reports',{revision:draft.revision,confirm:true});status(r.status==='NOT_REQUIRED'?'Google-ресурси не потрібні':'Google-ресурси підготовлено');}
        catch(e){status(e.message,true);}finally{prepare.disabled=false;}
      };
      panel.append(prepare);
      const activate=el('button','Зареєструвати тригер запуску','btn');
      activate.onclick=async()=>{
        const saved=items.find(x=>x.id===draft.id);
        if(!saved||JSON.stringify(saved.graph)!==JSON.stringify(draft.graph)||saved.title!==draft.title){status('Спочатку збережіть чернетку',true);return;}
        if(!window.confirm('Зареєструвати тригер Telegram? Якщо worker увімкнено, нові вхідні повідомлення можуть запустити воронку.'))return;
        activate.disabled=true;
        try{await api('/api/crm/launches/'+encodeURIComponent(draft.id)+'/activate',{revision:draft.revision,confirm:true});await refresh();status('Тригер зареєстровано · версія '+draft.revision);}
        catch(e){status(e.message,true);}finally{activate.disabled=false;}
      };
      panel.append(activate);
      const registered=items.find(x=>x.id===draft.id);
      if(registered?.registered_revision){
        const paused=registered.status==='PAUSED';
        panel.append(el('p',(paused?'Прийом призупинено':'Прийом зареєстровано')+' · версія '+registered.registered_revision));
        const intake=el('button',paused?'Відновити прийом':'Призупинити прийом','btn');
        intake.onclick=async()=>{
          if(!window.confirm('Змінити прийом нових клієнтів? Поточні учасники продовжать сценарій.'))return;
          intake.disabled=true;
          try{await api('/api/crm/launches/'+encodeURIComponent(draft.id)+'/intake',{revision:registered.registered_revision,paused:!paused,confirm:true});await refresh();}
          catch(e){status(e.message,true);}finally{intake.disabled=false;}
        };
        panel.append(intake);
      }
    };
    picker.onchange=()=>{draft=picker.value?JSON.parse(JSON.stringify(items.find(x=>x.id===picker.value))):fresh();draw();};draw();
  }
  function renderCourses(target) {
    if (!courseOverview) {target.append(el('p','Дані курсів недоступні'));return;}
    const data=courseOverview;
    const term=(document.getElementById('crm_native_search')?.value||'').toLowerCase();
    const courses=data.courses||[];
    if(!courses.length) target.append(el('p','Курсів немає. Спочатку відкрийте каталог продуктів для синхронізації.'));
    for(const c of courses.filter(c=>JSON.stringify(c).toLowerCase().includes(term))){
      const card=el('section');card.style.cssText='border:1px solid #cbd5e1;border-radius:12px;padding:16px;margin:12px 0';
      card.append(el('h3',c.name),el('p',c.course_key+' · '+(c.active?'Активний продукт':'Неактивний продукт')));
      const path='/api/crm/courses/'+encodeURIComponent(c.course_key);
      const checkbox=(label,checked)=>{const l=el('label');l.style.marginRight='16px';const i=el('input');i.type='checkbox';i.checked=Boolean(checked);l.append(i,document.createTextNode(' '+label));card.append(l);return i;};
      const individual=checkbox('Індивідуальний',c.individual_enabled),cohort=checkbox('Груповий',c.cohort_enabled);
      const action=(label,fn)=>{const b=el('button',label,'btn');b.type='button';b.addEventListener('click',async()=>{b.disabled=true;try{await fn();await refresh();}catch(e){status(e.message,true);}finally{b.disabled=false;}});card.append(b);};
      action('Зберегти формати',()=>api(path+'/formats',{individual_enabled:individual.checked,cohort_enabled:cohort.checked},'PUT'));
      card.append(el('h4','Вітальний подарунок'));
      const gift=el('textarea');gift.rows=5;gift.maxLength=4096;gift.style.cssText='display:block;width:100%;margin:8px 0';
      gift.value=(data.gifts||[]).find(x=>x.course_key===c.course_key)?.message_text||'';
      gift.placeholder='Привітання та посилання на медитацію';
      gift.setAttribute('aria-label','Текст вітального подарунка');
      card.append(gift);
      action('Зберегти подарунок',()=>{if(!gift.value.trim())throw Error('Вкажіть текст подарунка');return api(path+'/gift',{message_text:gift.value},'PUT');});
      card.append(el('h4','Навчальні потоки'));
      for(const x of (data.cohorts||[]).filter(x=>x.course_key===c.course_key)){
        card.append(el('p',x.id+' · '+x.starts_at+' · '+(x.active?'Активний':'Неактивний')+' · '+x.channel_id+(x.group_id?' / '+x.group_id:'')));
        if(!x.active && c.cohort_enabled)action('Активувати потік '+x.id.slice(0,8),()=>{if(!window.confirm('Активувати цей потік? Активний worker може почати доставку.'))return;return api(path+'/cohorts/'+encodeURIComponent(x.id)+'/activate',{});});
      }
      if(c.cohort_enabled){
        const field=(label,type)=>{const l=el('label',label+' ');l.style.cssText='display:block;margin:8px 0';const i=el('input');i.type=type;l.append(i);card.append(l);return i;};
        const channel=field('ID каналу','text'),group=field('ID групи (необов’язково)','text'),start=field('Старт (локальний час браузера)','datetime-local');
        action('Створити неактивний потік',()=>{if(!channel.value.trim()||!start.value)throw Error('Вкажіть канал і дату старту');return api(path+'/cohorts',{channel_id:channel.value.trim(),group_id:group.value.trim()||null,starts_at:new Date(start.value).toISOString(),active:false});});
      }
      card.append(el('h4','Післякурсова воронка'));
      const segment=el('select');
      for(const [v,label] of [['NURTURE','Догрівання'],['LOW_TICKET','Низький чек'],['HIGH_TICKET','Високий чек']]){const o=el('option',label);o.value=v;segment.append(o);}
      const campaign=el('select');
      const updateCampaigns=()=>{campaign.replaceChildren();for(const x of (data.campaigns||[]).filter(x=>Boolean(x.product_id)===(segment.value!=='NURTURE'))){const o=el('option',x.id+' · '+(x.product_id||'Без продукту'));o.value=x.id;campaign.append(o);}};
      segment.addEventListener('change',updateCampaigns);updateCampaigns();
      card.append(segment,campaign);
      action('Зберегти маршрут',()=>{const x=(data.campaigns||[]).find(x=>x.id===campaign.value);if(!x)throw Error('Оберіть кампанію');return api(path+'/postcourse-route',{segment:segment.value,product_id:x.product_id||null,campaign_id:x.id},'PUT');});
      for(const r of (data.routes||[]).filter(r=>r.course_key===c.course_key))card.append(el('p',r.segment+' · '+(r.product_id||'Без продукту')+' → '+r.campaign_id));
      card.append(el('h4','Останні зарахування'));
      for(const x of (data.enrollments||[]).filter(x=>x.course_key===c.course_key)){
        const p=(data.postcourse||[]).find(p=>p.order_id===x.order_id);
        const selection=(data.selections||[]).find(s=>s.order_id===x.order_id);
        card.append(el('p',x.order_id+' · '+x.mode+' · '+x.status+(p?' · '+(p.segment||'')+' '+p.status:'')+(selection?' · '+(selection.product_id||'Без продукту'):'')));
        if(p?.status==='READY_FOR_FUNNEL')action('Підготувати воронку '+x.order_id,()=>{if(!window.confirm('Підготувати воронку для цього клієнта? Надсилання потребує окремого затвердження.'))return;return api('/api/crm/courses/orders/'+encodeURIComponent(x.order_id)+'/stage-postcourse',{confirm:true});});
      }
      target.append(card);
    }
  }
  function renderConstructor(target) {
    target.replaceChildren();
    target.append(el('h2','Конструктор бізнес-процесів'));
    target.append(el('p','Оберіть сценарій, щоб редагувати, запускати або переглядати виконання.'));
    const select=el('select');
    select.append(new Option('Оберіть сценарій',''));
    for(const draft of items.filter(d=>!d.archived)) select.append(new Option(draft.title||draft.name||draft.id,String(draft.id)));
    const open=el('button','Конструктор','btn primary');
    const launchMode=el('button','Запуск','btn');
    const executionMode=el('button','Виконання','btn');
    const modeBar=el('div');modeBar.id='crm-constructor-modes';
    modeBar.style.cssText='display:flex;flex-wrap:wrap;gap:6px;border-bottom:1px solid #e2e8f0;padding:10px 0;margin:8px 0 12px';
    modeBar.append(open,launchMode,executionMode);
    let currentMode='editor',openedDraftId='';
    const workspace=el('div');
    workspace.dataset.constructorWorkspace='1';
    open.addEventListener('click',async()=>{
      if(managementBusy||tgBusy)return;
      setMode('editor');
      const draft=items.find(d=>String(d.id)===select.value);
      if(!draft){status('Оберіть сценарій',true);return;}
      if(openedDraftId===String(draft.id)&&workspace.children.length){setMode('editor');return;}
      if(typeof window.crmCampaignCanvasForDraft!=='function'){status('Модуль полотна не завантажено',true);return;}
      open.disabled=true;const previousDisabled=select.disabled;select.disabled=true;
      try{
        const ok=await window.crmCampaignCanvasForDraft(draft,workspace);
        if(ok){openedDraftId=String(draft.id);try{localStorage.setItem('crm.constructor.lastDraft',openedDraftId);}catch(_){}status('Конструктор відкрито');}
      }catch(e){status(String(e.message||e),true);}
      finally{open.disabled=false;select.disabled=previousDisabled;setMode(currentMode);}
    });
    workspace.addEventListener('crm-scenario-saved-as',event=>{
      const {draft,activate}=event.detail||{};
      if(active!=='constructor'||!target.isConnected||!workspace.isConnected||!draft?.id||!draft.saved||draft.outbound!==false)return;
      const id=String(draft.id);
      if(!items.some(d=>String(d.id)===id)){
        items.unshift(draft);select.append(new Option(draft.title,id));
      }
      if(activate){
        openedDraftId=id;select.value=id;
        try{localStorage.setItem('crm.constructor.lastDraft',id);}catch(_){}
        setMode('editor');select.dispatchEvent(new Event('change'));
        status('Новий сценарій «'+draft.title+'» збережено.');
      }else{
        status('Копію «'+draft.title+'» додано до списку. Пізніші правки залишилися в поточному сценарії.');
      }
    });
    const title=el('input');title.placeholder='Назва нового сценарію';title.maxLength=200;
    const channel=el('select');
    for(const [value,label] of [['all','Усі канали'],['telegram','Telegram'],['instagram','Instagram']])channel.append(new Option(label,value));
    const create=el('button','Створити сценарій','btn primary');
    create.addEventListener('click',async()=>{
      if(title.value.trim().length<3){status('Введіть назву сценарію',true);return;}
      create.disabled=true;
      try{
        const draft=await api('/api/crm/marketing-wizard/v3/constructor-drafts',{title:title.value.trim(),channel:channel.value});
        if(active!=='constructor'||!target.isConnected)return;
        items.unshift(draft);
        select.append(new Option(draft.title,String(draft.id)));
        select.value=String(draft.id);title.value='';newDetails.open=false;setMode('editor');select.dispatchEvent(new Event('change'));
      }catch(e){status(String(e.message||e),true);}
      finally{create.disabled=false;}
    });
    // CRM_CONSTRUCTOR_MANAGEMENT_V1: explicit actions; archive preserves history.
    const archive=el('button','Архівувати сценарій','btn');
    const remove=el('button','Видалити чернетку','btn');
    const archiveList=el('details');
    const archiveSummary=el('summary','Архів сценаріїв ('+items.filter(d=>d.archived).length+')');
    archiveList.append(archiveSummary);
    let managementBusy=false;
    const managementErrors={
      pause_or_complete_graph_sessions_first:'Спочатку відкрийте «Виконання сценарію» та призупиніть або завершіть активні виконання.',
      campaign_has_history_archive_instead:'Сценарій має історію або пов’язані записи. Використайте архівування.',
      only_unused_constructor_drafts_can_be_deleted:'Видаляти можна лише невикористані чернетки конструктора. Використайте архівування.',
      delivery_in_progress:'Триває відправлення. Дочекайтеся завершення та оновіть список.',
      draft_changed_reload:'Чернетка змінилася. Оновіть сторінку.'
    };
    const manage=async(draft,action)=>{
      if(!draft||managementBusy)return;
      if(tgBusy||open.disabled){status('Дочекайтеся завершення поточної операції.',true);return;}
      const label=draft.title||draft.id;
      const message=action==='delete'?'Назавжди видалити невикористану чернетку «'+label+'» та її граф?':action==='archive'?'Прибрати «'+label+'» в архів конструктора? Граф та історія залишаться. Архів не зупиняє сторонні воронки.':'Повернути «'+label+'» до списку сценаріїв?';
      if(!confirm(message))return;
      if(action!=='restore'&&typeof window.crmCampaignCanvasCanRemoveDraft==='function'&&!window.crmCampaignCanvasCanRemoveDraft(String(draft.id))){status('Збережіть зміни або оновіть сторінку, щоб відкинути незбережені правки.',true);return;}
      managementBusy=true;archive.disabled=true;remove.disabled=true;
      const oldDisabled=select.disabled;select.disabled=true;
      try{
        const result=await api('/api/crm/marketing-wizard/v3/constructor-drafts/'+encodeURIComponent(draft.id)+'/manage',{action,confirmed:true,expected_title:draft.title});
        if(result.action!==action||result.id!==String(draft.id))throw Error('Не підтверджено зміну сценарію.');
        if(action!=='restore'){
          window.crmCampaignCanvasForgetDraft?.(String(draft.id));
          try{if(localStorage.getItem('crm.constructor.lastDraft')===String(draft.id))localStorage.removeItem('crm.constructor.lastDraft');}catch(_){}
        }
        if(active==='constructor'&&target.isConnected){await refresh();status(action==='archive'?'Сценарій в архіві.':action==='restore'?'Сценарій відновлено.':'Чернетку видалено.');}
      }catch(e){const error=String(e.message||e);status(Object.entries(managementErrors).find(([key])=>error.includes(key))?.[1]||error,true);}
      finally{managementBusy=false;select.disabled=oldDisabled;updateManagement();}
    };
    const updateManagement=()=>{
      const draft=items.find(d=>String(d.id)===select.value&&!d.archived);
      archive.disabled=managementBusy||!draft;
      remove.disabled=managementBusy||!draft||draft.scenario!=='constructor'||draft.status!=='draft';
    };
    const chosenDraft=()=>items.find(d=>String(d.id)===select.value&&!d.archived);
    archive.addEventListener('click',()=>manage(chosenDraft(),'archive'));
    remove.addEventListener('click',()=>manage(chosenDraft(),'delete'));
    select.addEventListener('change',updateManagement);
    for(const draft of items.filter(d=>d.archived)){
      const line=el('div');const restore=el('button','Відновити','btn');
      restore.addEventListener('click',()=>manage(draft,'restore'));
      line.append(el('span',draft.title||draft.id),restore);archiveList.append(line);
    }
    updateManagement();
    const full=el('button','Повноекранний режим','btn');
    full.addEventListener('click',async()=>{
      try{if(document.fullscreenElement)await document.exitFullscreen();else await workspace.requestFullscreen();}
      catch(e){status('Повноекранний режим: '+e.message,true);}
    });
    workspace.style.cssText='background:white;color:#172033;overflow:auto;min-width:0';
    const runs=el('div');
    const refreshRuns=el('button','Оновити виконання','btn');
    const loadRuns=async()=>{
      if(!select.value){status('Оберіть сценарій',true);return;}
      const cid=select.value;
      runs.replaceChildren(el('p','Завантаження виконань…'));
      try{
        const base='/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid);
        const data=await api(base+'/graph-sessions');
        if(select.value!==cid||!runs.isConnected)return;
        runs.replaceChildren(el('h3','Екземпляри виконання'));
        if(!data.items?.length)runs.append(el('p','Немає запущених екземплярів.'));
        const selectedDelivery=new Map();
        const permissionReport=el('div');
        const batchActions=el('details');batchActions.append(el('summary','Масові дії з дозволами доставки'));
        for(const approved of [true,false]){
          const batchPermission=el('button',approved?'Погодити доставку вибраним':'Відкликати дозвіл вибраним','btn');
          batchPermission.addEventListener('click',async()=>{
            const items=[...selectedDelivery.values()];
            if(!items.length){status('Виберіть контакти',true);return;}
            if(!confirm((approved?'Погодити':'Відкликати')+' дозвіл для '+items.length+' контактів?'))return;
            batchPermission.disabled=true;
            try{
              const r=await api(base+'/graph-delivery-permission-batch',{approved,items});
              permissionReport.replaceChildren(el('p','Змінено: '+r.changed+' / '+items.length));
              for(const x of r.items||[])if(!x.ok)permissionReport.append(el('p',x.contact_id+' · '+x.reason));
              status('Змінено дозволів: '+r.changed);
            }catch(e){status(String(e.message||e),true);}finally{batchPermission.disabled=false;}
          });
          batchActions.append(batchPermission);
        }
        batchActions.append(permissionReport);runs.append(batchActions);
        const checkpoints=new Map();
        for(const item of data.items||[])if(item.status==='awaiting_continuation')checkpoints.set(JSON.stringify([item.channel,item.node_id]),item);
        for(const item of checkpoints.values()){
          const batch=el('button','Продовжити всіх: '+item.channel+' · '+item.node_id,'btn primary');
          const report=el('div');
          batch.addEventListener('click',async()=>{
            if(!confirm('Перевести всіх контактів у цій точці очікування до збереженого продовження?'))return;
            batch.disabled=true;
            try{
              const r=await api(base+'/graph-continue-batch',{channel:item.channel,node_id:item.node_id,approved:true});
              report.replaceChildren(el('p','Переведено: '+r.advanced+' · Залишено: '+r.held));
              for(const x of r.items||[])if(!x.advanced)report.append(el('p',x.contact_id+' · '+x.reason));
              status('Переведено: '+r.advanced+' · Залишено: '+r.held);
            }catch(e){report.replaceChildren(el('p',String(e.message||e)));}finally{batch.disabled=false;}
          });
          runs.append(batch,report);
        }
        for(const item of data.items||[]){
          const shell=el('div');shell.style.cssText='display:flex;gap:10px;align-items:flex-start;padding:12px;border:1px solid #e2e8f0;border-radius:10px;margin:8px 0';
          const sessionDetails=el('details');sessionDetails.style.cssText='flex:1;min-width:0';
          const sessionStates={awaiting_manual_start:'Очікує запуску',awaiting_operator_approval:'Очікує відправлення',waiting_for_verified_inbound:'Очікує відповіді',awaiting_specialist:'Передано спеціалісту',awaiting_manual_approval:'Очікує погодження',awaiting_operator_classification:'Потрібно вибрати гілку',awaiting_continuation:'Очікує продовження',completed:'Завершено'};
          const contactName=item.display_name||tgItems.find(c=>String(c.id)===String(item.contact_id))?.display_name||('Контакт '+String(item.contact_id).slice(0,8));
          const stateLabel=String(item.status).startsWith('paused:')?'Призупинено':(sessionStates[item.status]||item.status);
          const sessionTitle=el('summary',contactName+' · '+item.channel+' · '+stateLabel+' · '+item.node_id);
          sessionTitle.title=item.contact_id+' · r'+item.revision;
          sessionDetails.append(sessionTitle);
          const row=el('div');row.style.cssText='padding:10px 0;display:flex;flex-wrap:wrap;gap:6px;align-items:center';
          const history=el('button','Історія','btn');
          const detail=el('div');
          history.addEventListener('click',async()=>{
            try{
              const h=await api(base+'/graph-sessions/'+encodeURIComponent(item.contact_id)+'/history?channel='+encodeURIComponent(item.channel));
              detail.replaceChildren();
              for(const event of h.items||[])detail.append(el('p',event.created_at+' · '+event.event_type+' · '+event.node_before+' → '+event.node_after));
              if(!h.items?.length)detail.append(el('p','Переходів ще немає.'));
              detail.append(el('h4','Вхідні повідомлення контакту (канал, останні 200)'));
              for(const msg of h.inbound_messages||[]){
                const entry=el('p',msg.received_at+' · '+msg.message_text);
                entry.style.whiteSpace='pre-wrap';
                detail.append(entry);
              }
              if(!h.inbound_messages?.length)detail.append(el('p','Збережених повідомлень графа ще немає.'));
            }catch(e){detail.replaceChildren(el('p',String(e.message||e)));}
          });
          const paused=String(item.status).startsWith('paused:');
          const toggle=el('button',paused?'Відновити':'Призупинити','btn');
          toggle.addEventListener('click',async()=>{
            toggle.disabled=true;
            try{
              await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,
                event_id:'control:'+crypto.randomUUID(),event_type:paused?'resume':'pause',
                expected_revision:item.revision,approved:true});
              if(select.value===cid)await loadRuns();
            }catch(e){status(String(e.message||e),true);}
            finally{toggle.disabled=false;}
          });
          row.append(history);if(item.status!=='completed')row.append(toggle);
          if(item.status==='awaiting_continuation'){
            const extend=el('button','Підключити збережене продовження','btn primary');
            extend.addEventListener('click',async()=>{
              if(!confirm('Перевести контакт у нову частину збереженого графа без повторення попередніх кроків?'))return;
              extend.disabled=true;
              try{await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,event_id:'continue:'+crypto.randomUUID(),event_type:'publish_continuation',expected_revision:item.revision,approved:true});await loadRuns();}
              catch(e){status(String(e.message||e),true);}finally{extend.disabled=false;}
            });
            row.append(extend);
          }
          const eventType=({awaiting_specialist:'specialist_completed',awaiting_manual_start:'manual_start',awaiting_manual_approval:'operator_approval'})[item.status];
          if(eventType){
            const complete=el('button',eventType==='specialist_completed'?'Завершити етап спеціаліста':eventType==='manual_start'?'Запустити':'Погодити етап','btn');
            complete.addEventListener('click',async()=>{
              if(!confirm('Підтвердити перехід до наступного блока?'))return;
              complete.disabled=true;
              try{await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,event_id:'operator:'+crypto.randomUUID(),event_type:eventType,expected_revision:item.revision,approved:true});if(select.value===cid)await loadRuns();}
              catch(e){status(String(e.message||e),true);}finally{complete.disabled=false;}
            });
            row.append(complete);
          }
          if(item.automation_blocked){
            row.append(el('p','Автоматичні відповіді заблоковано спеціалістом'));
            const release=el('button','Дозволити автоматичні відповіді','btn');
            release.disabled=String(item.status).endsWith('awaiting_specialist');
            release.addEventListener('click',async()=>{
              if(!confirm('Дозволити автоматизацію для цього контакту та каналу в усіх сценаріях?'))return;
              release.disabled=true;
              try{await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,event_id:'release:'+crypto.randomUUID(),event_type:'release_automation',expected_revision:item.revision,approved:true});if(select.value===cid)await loadRuns();}
              catch(e){status(String(e.message||e),true);release.disabled=false;}
            });
            row.append(release);
          }
          if(item.channel==='telegram'){
            const choice=el('input');choice.type='checkbox';
            choice.setAttribute('aria-label','Вибрати контакт '+item.contact_id);
            choice.addEventListener('change',()=>{if(choice.checked)selectedDelivery.set(item.contact_id,{contact_id:item.contact_id,revision:item.revision});else selectedDelivery.delete(item.contact_id);});
            choice.style.cssText='width:16px;height:16px;flex:0 0 16px;padding:0;margin:3px 0';shell.append(choice);
            const permitted=Boolean(item.delivery_permission);
            const permission=el('button',permitted?'Відкликати дозвіл доставки':'Погодити автоматичну доставку','btn');
            permission.disabled=!permitted&&(item.automation_blocked||item.status==='completed');
            permission.addEventListener('click',async()=>{
              if(!confirm(permitted?'Відкликати дозвіл?':'Погодити автоматичну доставку для цього контакту за поточною версією графа?'))return;
              permission.disabled=true;
              try{await api(base+'/graph-delivery-permission',{contact_id:item.contact_id,expected_revision:item.revision,approved:!permitted});await loadRuns();}
              catch(e){status(String(e.message||e),true);permission.disabled=false;}
            });
            row.append(permission);
          }
          if(item.node_text)row.append(el('p',item.node_text));
          if(item.node_document){const file=el('a','📄 '+item.node_document.filename,'btn');file.href='/api/crm/marketing-wizard/v3/presentation-pdfs/'+encodeURIComponent(item.node_document.asset_id);file.target='_blank';file.rel='noopener noreferrer';row.append(file);}
          if(item.channel==='telegram'&&item.status==='awaiting_operator_approval'&&!item.automation_blocked&&['message','question','presentation'].includes(item.node_kind)){
            const deliver=el('button','Надіслати та перейти далі','btn primary');
            deliver.addEventListener('click',async()=>{
              if(!confirm(item.node_document?'Надіслати PDF «'+item.node_document.filename+'» з показаним текстом цьому контакту через Telegram?':'Надіслати показане повідомлення цьому контакту через Telegram?'))return;
              deliver.disabled=true;
              try{await api(base+'/graph-deliver-step',{contact_id:item.contact_id,channel:item.channel,event_id:'deliver:'+crypto.randomUUID(),event_type:'approved_delivery',expected_revision:item.revision,approved:true});await loadRuns();}
              catch(e){status(String(e.message||e),true);}finally{deliver.disabled=false;}
            });
            row.append(deliver);
          }
          if(!paused&&item.status!=='completed'&&item.ai_mode&&item.ai_mode!=='off'){
            const aiPanel=el('div');
            aiPanel.append(el('p','AI: '+item.ai_provider+' · '+item.ai_mode+' (без надсилання)'));
            const check=el('button','Перевірити доступність моделей','btn');
            const configStatus=el('p');
            check.addEventListener('click',async()=>{
              check.disabled=true;
              try{const allow=confirm('Перевірити також зовнішні API DeepSeek та OpenAI? Текст клієнта не передається.');const r=await api('/api/crm/marketing-wizard/v3/graph-ai-probe?allow_external='+allow,{});configStatus.textContent=Object.entries(r.providers||{}).map(([k,v])=>k+': '+({model_listed:'модель доступна у списку',model_not_listed:'модель не знайдена',not_configured:'не налаштовано',permission_required:'потрібен дозвіл',unreachable_or_unauthorized:'API недоступний або немає доступу'}[v]||v)).join(' · ');}
              catch(e){configStatus.textContent=String(e.message||e);}finally{check.disabled=false;}
            });
            const message=el('textarea');message.placeholder='Текст для аналізу або підготовки чернетки';message.maxLength=8000;
            const external=el('input');external.type='checkbox';
            const permission=el('label');permission.append(external,document.createTextNode(' Дозволити передачу тексту зовнішньому AI API (можлива оплата)'));
            const preview=el('button','Виконати AI без надсилання','btn');
            const output=el('pre');output.style.whiteSpace='pre-wrap';
            if(item.node_kind==='branch'&&['auto','hybrid'].includes(item.ai_mode)&&!item.automation_blocked){
              const classify=el('button','AI: обрати гілку та перейти','btn');
              classify.addEventListener('click',async()=>{
                if(!message.value.trim()||!confirm('Дозволити AI обрати гілку та виконати перехід?'))return;
                classify.disabled=true;
                try{await api(base+'/graph-ai-classify',{contact_id:item.contact_id,channel:item.channel,expected_revision:item.revision,message:message.value,approved:true,allow_external:external.checked});if(select.value===cid)await loadRuns();}
                catch(e){output.textContent=String(e.message||e);classify.disabled=false;}
              });
              aiPanel.append(classify);
            }
            preview.addEventListener('click',async()=>{
              if(!message.value.trim()||!confirm('Виконати AI-запит? Клієнту нічого не надсилається.'))return;
              preview.disabled=true;output.textContent='Виконується…';
              try{const r=await api(base+'/graph-ai-preview',{contact_id:item.contact_id,channel:item.channel,expected_revision:item.revision,message:message.value.trim(),approved:true,allow_external:external.checked});output.textContent=r.provider+' · '+r.mode+'\n'+r.output;}
              catch(e){output.textContent=String(e.message||e);}finally{preview.disabled=false;}
            });
            aiPanel.append(check,configStatus,message,permission,preview,output);row.append(aiPanel);
          }
          if(!paused&&['payment','enroll','course_access'].includes(item.node_kind)){
            const orders=el('select');orders.append(new Option('Оберіть підтверджене оплачене замовлення',''));
            for(const id of item.order_options||[])orders.append(new Option(id,id));
            if(orders.options.length===2)orders.selectedIndex=1;
            row.append(orders);
            const actions=item.node_kind==='payment'?[['verify_course_payment','Підтвердити оплату']]:item.node_kind==='enroll'?[['reconcile_course_enrollment','Зарахувати на курс']]:[['prepare_course_access','Підготувати доступ'],['confirm_course_access','Перевірити надання доступу']];
            for(const [eventType,label] of actions){
              const action=el('button',label,'btn');action.disabled=orders.options.length<2;
              action.addEventListener('click',async()=>{
                if(!orders.value||!confirm(label+'?'))return;
                action.disabled=true;
                try{await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,event_id:'course:'+crypto.randomUUID(),event_type:eventType,order_id:orders.value,expected_revision:item.revision,approved:true});if(select.value===cid)await loadRuns();}
                catch(e){status(String(e.message||e),true);}finally{action.disabled=false;}
              });row.append(action);
            }
          }

          if(item.status==='awaiting_operator_classification'){
            const choice=el('select');choice.append(new Option('Оберіть результат діалогу',''));
            for(const label of item.branch_options||[])choice.append(new Option(label,label));
            const advance=el('button','Підтвердити гілку','btn');
            advance.addEventListener('click',async()=>{
              if(!choice.value){status('Оберіть гілку сценарію',true);return;}
              if(!confirm('Перейти за обраною гілкою?'))return;
              advance.disabled=true;
              try{await api(base+'/graph-events',{contact_id:item.contact_id,channel:item.channel,event_id:'classification:'+crypto.randomUUID(),event_type:'operator_classification',branch_label:choice.value,expected_revision:item.revision,approved:true});if(select.value===cid)await loadRuns();}
              catch(e){status(String(e.message||e),true);}finally{advance.disabled=false;}
            });
            row.append(choice,advance);
          }
          if(item.channel==='telegram'&&item.status==='awaiting_operator_approval'){
            const stage=el('button','Підготувати в Telegram Outbox','btn');
            const receipt=el('button','Перевірити доставку і продовжити','btn');
            const draftId=el('input');draftId.placeholder='Чернетка Outbox';draftId.readOnly=true;
            const payload={contact_id:item.contact_id,channel:item.channel,expected_revision:item.revision,approved:true};
            const prepare=async()=>api(base+'/graph-telegram-draft',{...payload,event_id:'stage:'+crypto.randomUUID(),event_type:'stage_telegram'});
            stage.addEventListener('click',async()=>{
              if(!confirm('Створити чернетку повідомлення без відправлення?'))return;
              stage.disabled=true;
              try{const result=await prepare();draftId.value=result.draft_id;detail.replaceChildren(el('p','Чернетка '+result.draft_id+' — погодьте та відправте в Telegram Outbox.'));}
              catch(e){status(String(e.message||e),true);}finally{stage.disabled=false;}
            });
            receipt.addEventListener('click',async()=>{
              receipt.disabled=true;
              try{if(!draftId.value){const result=await prepare();draftId.value=result.draft_id;}await api(base+'/graph-events',{...payload,event_id:'receipt:'+crypto.randomUUID(),event_type:'confirm_telegram_delivery',draft_id:draftId.value.trim()});if(select.value===cid)await loadRuns();}
              catch(e){status(String(e.message||e),true);}finally{receipt.disabled=false;}
            });
            row.append(stage,draftId,receipt);
          }
          row.append(detail);sessionDetails.append(row);shell.append(sessionDetails);runs.append(shell);
        }
      }catch(e){runs.replaceChildren(el('p',String(e.message||e)));}
    };
    refreshRuns.addEventListener('click',loadRuns);
    select.addEventListener('change',()=>runs.replaceChildren());
    const launchPanel=el('div');launchPanel.id='crm-constructor-manual-launch';
    launchPanel.style.cssText='display:block;border:1px solid #cbd5e1;border-radius:12px;padding:14px;margin:12px 0';
    launchPanel.append(el('h3','Ручний запуск збереженого графа'));
    const contacts=el('select');contacts.append(new Option('Оберіть контакт',''));
    const findContacts=el('button','Завантажити контакти','btn');
    const filter=el('input');filter.placeholder='Пошук контакту';
    let contactList=[];
    const renderContacts=()=>{
      const previous=contacts.value;
      const term=filter.value.trim().toLowerCase();
      contacts.replaceChildren(new Option('Оберіть контакт',''));
      for(const item of contactList.filter(x=>String(x.display_name||x.id).toLowerCase().includes(term))){
        contacts.append(new Option(item.display_name||item.id,String(item.id)));
      }
      contacts.value=previous;
      if(!contacts.value)contacts.selectedIndex=0;
    };
    filter.addEventListener('input',renderContacts);
    findContacts.addEventListener('click',async()=>{
      findContacts.disabled=true;
      try{
        const lists=await Promise.all(['cold','warm'].map(l=>api('/api/crm/contacts?lifecycle='+l)));
        contactList=Array.from(new Map(lists.flatMap(x=>x.items||[]).filter(x=>x.id).map(x=>[String(x.id),x])).values());
        renderContacts();
        status('Завантажено контактів: '+contactList.length);
      }catch(e){status(String(e.message||e),true);}
      finally{findContacts.disabled=false;}
    });
    const runChannel=el('select');
    runChannel.append(new Option('Telegram','telegram'),new Option('Instagram','instagram'));
    const start=el('button','Створити екземпляр','btn primary');
    start.addEventListener('click',async()=>{
      if(managementBusy)return;
      const cid=select.value,contactId=contacts.value,chosenChannel=runChannel.value;
      if(!cid||!contactId){status('Оберіть сценарій та контакт',true);return;}
      if(!confirm('Створити екземпляр останньої збереженої версії графа? Повідомлення не надсилаються.'))return;
      start.disabled=true;
      try{
        await api('/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid)+'/graph-sessions',
          {contact_id:contactId,channel:chosenChannel,confirm:true});
        if(select.value===cid&&runs.isConnected)await loadRuns();
        status('Екземпляр створено. Автоматичне надсилання не активовано.');
      }catch(e){status(String(e.message||e),true);}
      finally{start.disabled=false;}
    });
    launchPanel.append(el('p','Запуск використовує останній збережений граф, а не незбережені зміни полотна.'),findContacts,filter,contacts,runChannel,start);
    // CRM_TELEGRAM_AUDIENCE_V1
    const telegramAudiencePanel=el('div');telegramAudiencePanel.id='crm-constructor-telegram-launch';
    telegramAudiencePanel.style.cssText='display:block;border:1px solid #cbd5e1;border-radius:12px;padding:14px;margin:12px 0';
    telegramAudiencePanel.append(el('h3','Запуск Telegram-сценарію'));
    const tgLoadButton=el('button','Оновити контакти','btn');
    const tgSearch=el('input');tgSearch.placeholder='Ім’я або username';
    const tgFilter=el('select');
    tgFilter.append(new Option('Усі Telegram-контакти','all'),new Option('Активовані в боті','bot_active'),new Option('Активовані та прив’язані','bot_bound'),new Option('Писали боту, без прив’язки','bot_unbound'),new Option('Активацію не зафіксовано','bot_unknown'),new Option('Готові до запуску','ready'),new Option('Потрібне запрошення','activation'),new Option('Запрошення підготовлені','invited'),new Option('Не доступні / вже запущені','blocked'));
    const tgInventoryFilters=new Set(['all','bot_active','bot_bound','bot_unbound','bot_unknown']);
    const tgSelectAll=el('input');tgSelectAll.type='checkbox';tgSelectAll.setAttribute('aria-label','Вибрати всі доступні контакти у фільтрі');
    const checkStyle='width:18px;height:18px;padding:0;margin:0;vertical-align:middle;accent-color:#172033';
    tgSelectAll.style.cssText=checkStyle;
    const tgClear=el('button','Очистити вибір','btn');
    const tgRun=el('button','Підтвердити кампанію','btn primary');
    const tgTemplate=el('textarea');tgTemplate.rows=6;tgTemplate.style.cssText='width:100%;box-sizing:border-box;margin:8px 0';
    const tgConsent=el('p');tgConsent.style.cssText='font-size:12px;color:#475569';
    const tgEdit=el('details');tgEdit.style.cssText='margin:10px 0';
    tgEdit.append(el('summary','Текст запрошення для клієнтів'),el('p','Змініть текст за потреби. {link} буде замінено персональним посиланням. Нижче автоматично додається пояснення згоди.'),tgTemplate,tgConsent);
    const tgInfo=el('p','Завантажте Telegram-контакти.');
    const tgCampaignInfo=el('p');tgCampaignInfo.style.cssText='font-size:13px;color:#475569;margin:4px 0';
    const tgNotice=el('p');tgNotice.style.cssText='padding:10px;background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;color:#9a3412';
    const tgList=el('div');tgList.style.cssText='max-height:520px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px';
    const tgFooter=el('div');tgFooter.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:12px';
    const tgCount=el('strong','Вибрано: 0');
    const tgReport=el('div');
    let tgItems=[],tgSelected=new Set(),tgLoadedCid='',tgInventoryFor=null,tgBusy=false,tgRuntime={},tgGraphHash='';
    const tgLabels={bot_bound:'Активований · прив’язаний',business_bound:'Telegram Business',business_unbound:'Telegram Business',needs_binding:'Потрібна прив’язка',needs_activation:'Активацію не зафіксовано'};
    // Compatibility with server versions before bot_activation_state was exposed.
    const tgBotState=item=>item.bot_activation_state||(item.binding_state==='bot_bound'?'bound':(item.platforms||[]).some(x=>x==='telegram_bot'||x.startsWith('telegram_bot:'))?'unbound':'not_recorded');
    const tgReasons={ready:'Можна запустити зараз',outside_allowlist:'Потрібна згода на цю кампанію',delivery_disabled:'Автодоставка вимкнена',existing_session:'Сценарій уже запущено',stale_session_graph:'Інша версія сценарію',client_bot_not_configured:'Клієнтський бот не налаштовано',contact_opted_out:'Контакт відмовився від повідомлень',graph_entry_not_launchable:'Потрібен інший початковий блок',specialist_takeover:'Діалог передано спеціалісту',multiple_bindings:'Неоднозначна прив’язка',business_transport_unsupported:'Потрібне запрошення в бот',business_unbound:'Потрібне запрошення в бот',needs_binding:'Потрібне запрошення в бот',needs_activation:'Потрібне запрошення в бот',another_active_scenario:'Виконується інший сценарій',campaign_archived:'Сценарій архівовано',invitation_entry_message_required:'Першим має бути текстове повідомлення (після ручного запуску)',saved_graph_changed:'Граф змінено. Скасуйте та підготуйте нове запрошення.',identity_review_required:'Перевірте, кому належить Telegram-акаунт'};
    const tgInviteLabels={prepared:'Готове до надсилання вручну',invited:'Запрошення надіслано · чекаємо активації',activated:'Активовано · сценарій запущено',review:'Потрібна перевірка особи',expired:'Запрошення прострочено',cancelled:'Запрошення скасовано',opted_out:'Клієнт відмовився від повідомлень'};
    const tgVisibility=()=>tgItems.filter(item=>{
      const mode=tgFilter.value,state=tgBotState(item);
      if(mode==='bot_active'&&state==='not_recorded')return false;
      if(mode==='bot_bound'&&state!=='bound')return false;
      if(mode==='bot_unbound'&&state!=='unbound')return false;
      if(mode==='bot_unknown'&&state!=='not_recorded')return false;
      if(mode==='ready'&&item.prepare_mode!=='launch')return false;
      if(mode==='activation'&&item.prepare_mode!=='invite')return false;
      if(mode==='invited'&&!item.invitation)return false;
      if(mode==='blocked'&&(item.can_prepare||['prepared','invited','review'].includes(item.invitation?.status)))return false;
      const term=tgSearch.value.trim().toLowerCase();
      return !term||[item.display_name,...(item.usernames||[])].some(x=>String(x||'').toLowerCase().includes(term));
    });
    const tgBase=cid=>'/api/crm/marketing-wizard/v3/drafts/'+encodeURIComponent(cid);
    async function tgFetch(cid){
      const data=await api(tgBase(cid)+'/telegram-audience');
      if(!Array.isArray(data.items)||!data.graph_hash)throw new Error('Потрібно оновити сервер Telegram-кампаній');
      return data;
    }
    function tgApply(data,cid){
      const changed=tgLoadedCid!==cid;
      tgItems=data.items;tgRuntime=data.runtime||{};tgGraphHash=data.graph_hash;tgLoadedCid=cid;tgInventoryFor=null;
      if(changed||!tgTemplate.value)tgTemplate.value=data.invitation_template||'';
      tgConsent.textContent=data.consent_text||'';
    }
    async function tgFetchInventory(){
      const data=await api('/api/crm/marketing-wizard/v3/telegram-contacts');
      if(!Array.isArray(data.items)||data.read_only!==true||data.outbound!==false)throw new Error('Не підтверджено режим перегляду контактів.');
      return data;
    }
    function tgApplyInventory(data,cid){
      tgInventoryFor=cid;tgLoadedCid='';tgGraphHash='';tgRuntime={};tgSelected.clear();
      // A standalone contact inventory must never be treated as a launchable audience.
      tgItems=data.items.map(item=>({...item,can_prepare:false,prepare_mode:null,invitation:null,session:null}));
      if(!tgInventoryFilters.has(tgFilter.value))tgFilter.value='bot_active';
    }
    async function tgCopy(message){
      try{await navigator.clipboard.writeText(message);status('Персональне запрошення скопійовано. Надішліть його клієнту в особистому чаті.');}
      catch(_){window.prompt('Скопіюйте запрошення для клієнта:',message);}
    }
    async function tgAction(item,action){
      const cid=select.value;
      if(tgBusy||!cid||tgInventoryFor!==null||tgLoadedCid!==cid)return;
      if(action==='cancel'&&!confirm('Скасувати це запрошення? Посилання більше не запускатиме сценарій.'))return;
      if(action==='approve_identity'&&!confirm('Ви особисто перевірили, що '+(item.invitation.review_name||'цей Telegram-акаунт')+' (ID '+item.invitation.review_sender+') належить контакту '+item.display_name+'? Після підтвердження сценарій зможе надсилати повідомлення.'))return;
      tgBusy=true;tgDraw();
      try{
        await api(tgBase(cid)+'/telegram-invitations/'+encodeURIComponent(item.id),{action,confirmed:true,sender:item.invitation?.review_sender});
        if(select.value===cid)tgApply(await tgFetch(cid),cid);
        status(action==='mark_sent'?'Позначено як надіслане вручну.':'Запрошення оновлено.');
      }catch(e){status(String(e.message||e),true);}
      finally{tgBusy=false;tgDraw();}
    }
    const tgDraw=()=>{
      const inventory=tgInventoryFor!==null;
      const valid=new Set(tgItems.filter(x=>!inventory&&x.can_prepare).map(x=>String(x.id)));
      for(const id of tgSelected)if(!valid.has(id))tgSelected.delete(id);
      tgList.replaceChildren();
      const visible=tgVisibility();
      tgNotice.style.display='none';
      const selected=tgItems.filter(x=>tgSelected.has(String(x.id)));
      const ready=selected.filter(x=>x.prepare_mode==='launch').length;
      tgCount.textContent='Вибрано: '+selected.length+' · Запуск зараз: '+ready+' · Запрошення: '+(selected.length-ready);
      tgEdit.style.display=inventory?'none':'';
      tgFooter.style.display=inventory?'none':'flex';
      for(const option of tgFilter.options)option.disabled=inventory&&!tgInventoryFilters.has(option.value);
      tgCampaignInfo.textContent='';
      if(tgLoadedCid||inventory){
        const enabled=tgRuntime.client_send&&tgRuntime.auto_delivery&&tgRuntime.client_bot_configured;
        const bound=tgItems.filter(x=>tgBotState(x)==='bound').length;
        const unbound=tgItems.filter(x=>tgBotState(x)==='unbound').length;
        tgInfo.textContent='Усього: '+tgItems.length+' · Активовані в боті: '+(bound+unbound)+' (прив’язані: '+bound+', без прив’язки: '+unbound+') · Активацію не зафіксовано: '+(tgItems.length-bound-unbound)+' · Показано: '+visible.length;
        if(inventory){
          tgCampaignInfo.textContent='Перегляд контактів без запуску. Для розсилки оберіть збережений Telegram-сценарій.';
        }else{
          tgCampaignInfo.textContent='Готові до запуску: '+tgItems.filter(x=>x.prepare_mode==='launch').length+' · Потрібне запрошення: '+tgItems.filter(x=>x.prepare_mode==='invite').length+' · Очікують активації: '+tgItems.filter(x=>['prepared','invited','review'].includes(x.invitation?.status)).length+' · Запустили через запрошення: '+tgItems.filter(x=>x.invitation?.status==='activated').length;
        }
        if(!inventory&&(!enabled||!valid.size)){
          tgNotice.style.display='block';
          tgNotice.textContent=!enabled?'Автодоставка вимкнена. Запрошення можна підготувати; сценарій не надсилатиме повідомлення, доки автодоставку не увімкнено.':'Нових контактів для підготовки немає. Перевірте поточні запрошення та статуси.';
        }
        const table=el('table');table.style.cssText='width:100%;min-width:720px;border-collapse:collapse;table-layout:fixed';
        const head=el('thead'),header=el('tr');
        const columns=inventory?[['Контакт','40%'],['Telegram','35%'],['Розсилка','auto']]:[['','48px'],['Контакт','25%'],['Telegram','20%'],['Кампанія / запрошення','auto']];
        for(const [label,width] of columns){
          const th=el('th',label);th.style.cssText='position:sticky;top:0;z-index:1;background:#f1f5f9;text-align:left;padding:10px;width:'+width;
          if(!label)th.append(tgSelectAll);
          header.append(th);
        }
        head.append(header);table.append(head);
        const body=el('tbody');
        for(const item of visible){
          const id=String(item.id),line=el('tr');
          const cells=[el('td'),el('td'),el('td'),el('td')];
          for(const cell of cells)cell.style.cssText='padding:10px;vertical-align:middle;overflow-wrap:anywhere;border-bottom:1px solid #e2e8f0';
          const check=el('input');check.type='checkbox';check.style.cssText=checkStyle;check.checked=tgSelected.has(id);check.disabled=inventory||tgBusy||!item.can_prepare;check.setAttribute('aria-label','Вибрати '+item.display_name);
          check.addEventListener('change',()=>{if(check.checked)tgSelected.add(id);else tgSelected.delete(id);tgDraw();});
          cells[0].append(check);
          const name=el('strong',item.display_name===id?'Контакт '+id.slice(0,8):item.display_name||'Контакт '+id.slice(0,8));name.title=id;cells[1].append(name);
          if(item.usernames?.length)cells[1].append(el('div',item.usernames.join(' · ')));
          const botState=tgBotState(item);
          const botStatus=el('span',botState==='bound'?'Активований · прив’язаний':botState==='unbound'?'Писав боту · без прив’язки':'Активацію не зафіксовано');
          botStatus.style.cssText='font-weight:600;color:'+(botState==='bound'?'#166534':botState==='unbound'?'#92400e':'#64748b');
          cells[2].append(botStatus);
          if(item.binding_state==='business_bound'||item.binding_state==='business_unbound')cells[2].append(el('div',tgLabels[item.binding_state]));
          const invite=item.invitation;
          const reason=el('div',inventory?(item.reason==='contact_opted_out'?'Відмовився від повідомлень':'Не перевірено для кампанії'):invite?tgInviteLabels[invite.status]||invite.status:tgReasons[item.reason]||item.reason);
          reason.style.cssText='font-size:13px;font-weight:600;color:'+(item.prepare_mode==='launch'||invite?.status==='activated'?'#166534':'#475569');
          cells[3].append(reason);
          if(invite?.reason)cells[3].append(el('small',tgReasons[invite.reason]||invite.reason));
          if(invite?.text){
            const actions=el('div');actions.style.cssText='display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin-top:5px';
            const copy=el('button','Копіювати запрошення','btn');copy.disabled=tgBusy;copy.addEventListener('click',()=>tgCopy(invite.text));actions.append(copy);
            const handle=(item.usernames||[]).find(x=>/^@?[A-Za-z0-9_]{5,32}$/.test(x));
            if(handle){const chat=el('a','Відкрити чат','btn');chat.href='https://t.me/'+handle.replace(/^@/,'');chat.target='_blank';chat.rel='noopener noreferrer';actions.append(chat);}
            if(invite.status==='prepared'){const sent=el('button','Позначити надісланим','btn');sent.disabled=tgBusy;sent.addEventListener('click',()=>tgAction(item,'mark_sent'));actions.append(sent);}
            if(invite.status==='review'&&invite.review_sender){
              cells[3].append(el('p',(invite.review_name||'Telegram')+' · ID '+invite.review_sender));
              const approve=el('button','Підтвердити особу','btn');approve.disabled=tgBusy;approve.addEventListener('click',()=>tgAction(item,'approve_identity'));actions.append(approve);
            }
            const cancel=el('button','Скасувати','btn');cancel.disabled=tgBusy;cancel.addEventListener('click',()=>tgAction(item,'cancel'));actions.append(cancel);
            cells[3].append(actions);
          }
          if(item.session)cells[3].append(el('small',' · '+item.session.node_id));
          line.append(...(inventory?cells.slice(1):cells));body.append(line);
        }
        if(!visible.length){const line=el('tr');const cell=el('td','Немає контактів у цьому фільтрі.');cell.colSpan=columns.length;line.append(cell);body.append(line);}
        table.append(body);tgList.append(table);
      }else if(tgBusy){tgList.append(el('p','Завантаження контактів…'));}
      else{tgList.append(el('p','Завантажте контакти. Сценарій потрібен лише для розсилки.'));}
      const readyVisible=visible.filter(x=>x.can_prepare);
      tgSelectAll.checked=readyVisible.length>0&&readyVisible.every(x=>tgSelected.has(String(x.id)));
      tgSelectAll.indeterminate=!tgSelectAll.checked&&readyVisible.some(x=>tgSelected.has(String(x.id)));
      tgLoadButton.disabled=tgBusy;
      tgSearch.disabled=tgBusy;tgFilter.disabled=tgBusy;tgTemplate.disabled=tgBusy;
      tgSelectAll.disabled=tgBusy||!readyVisible.length;
      tgClear.disabled=tgBusy||!tgSelected.size;tgClear.style.display=tgSelected.size?'inline-flex':'none';
      tgRun.disabled=inventory||tgBusy||!tgSelected.size||tgLoadedCid!==select.value;tgRun.style.opacity=tgRun.disabled?'0.5':'1';
    };
    tgLoadButton.addEventListener('click',async()=>{
      const cid=select.value;
      if(tgBusy)return;
      if(tgLoadedCid!==cid){tgLoadedCid='';tgItems=[];tgSelected.clear();}
      tgInventoryFor=null;
      tgBusy=true;tgDraw();
      try{
        if(cid){
          try{
            const data=await tgFetch(cid);
            if(select.value!==cid||!telegramAudiencePanel.isConnected)return;
            tgApply(data,cid);
            return;
          }catch(e){
            // A missing/incompatible saved graph cannot prevent viewing contacts.
            // Never ignore authentication, connectivity or unexpected server errors.
            if(!/^HTTP (404|409|422) · /.test(String(e.message||e)))throw e;
          }
        }
        if(select.value!==cid||!telegramAudiencePanel.isConnected)return;
        tgLoadedCid='';tgItems=[];tgSelected.clear();tgGraphHash='';tgRuntime={};
        const data=await tgFetchInventory();
        if(select.value!==cid||!telegramAudiencePanel.isConnected)return;
        tgApplyInventory(data,cid);
      }catch(e){
        if(select.value===cid&&telegramAudiencePanel.isConnected){
          tgLoadedCid='';tgInventoryFor=null;tgItems=[];tgSelected.clear();tgGraphHash='';tgRuntime={};
          tgInfo.textContent='Не вдалося завантажити контакти. Спробуйте оновити список.';
          status(String(e.message||e),true);
        }
      }
      finally{
        tgBusy=false;tgDraw();
        if(select.value!==cid&&currentMode==='launch'&&telegramAudiencePanel.isConnected)void tgLoadButton.click();
      }
    });
    tgSearch.addEventListener('input',tgDraw);
    tgFilter.addEventListener('change',()=>{tgSelected.clear();tgDraw();});
    tgSelectAll.addEventListener('change',()=>{for(const x of tgVisibility())if(x.can_prepare){if(tgSelectAll.checked)tgSelected.add(String(x.id));else tgSelected.delete(String(x.id));}tgDraw();});
    tgClear.addEventListener('click',()=>{tgSelected.clear();tgDraw();});
    select.addEventListener('change',()=>{tgItems=[];tgLoadedCid='';tgInventoryFor=null;tgSelected.clear();tgRuntime={};tgGraphHash='';tgTemplate.value='';tgReport.replaceChildren();tgInfo.textContent='Завантажте Telegram-контакти.';tgDraw();});
    tgRun.addEventListener('click',async()=>{
      const cid=select.value,ids=[...tgSelected],template=tgTemplate.value;
      if(managementBusy||!cid||tgInventoryFor!==null||tgLoadedCid!==cid||!ids.length)return;
      if(typeof window.crmCampaignCanvasCanRemoveDraft==='function'&&!window.crmCampaignCanvasCanRemoveDraft(cid)){status('Спочатку збережіть зміни в конструкторі.',true);return;}
      if(template.length<20||template.length>3000||template.split('{link}').length!==2){tgEdit.open=true;status('У тексті запрошення має бути одне {link}.',true);return;}
      const previousDisabled=select.disabled,expected=tgGraphHash;
      tgBusy=true;select.disabled=true;tgDraw();
      try{
        const fresh=await tgFetch(cid);
        tgApply(fresh,cid);
        const byId=new Map(fresh.items.map(x=>[String(x.id),x]));
        const chosen=ids.map(id=>byId.get(id));
        if(expected!==fresh.graph_hash||chosen.some(x=>!x||!x.can_prepare)){
          status('Граф або доступність контактів змінилися. Перевірте оновлений список.',true);return;
        }
        const ready=chosen.filter(x=>x.prepare_mode==='launch').length;
        if(!confirm('Підтвердити кампанію для '+chosen.length+' контактів? '+ready+' — почнуть автоматичну доставку, '+(chosen.length-ready)+' — отримають персональні запрошення для ручного надсилання. Після підтвердженої активації бота сценарій зможе надсилати повідомлення автоматично.'))return;
        const result=await api(tgBase(cid)+'/telegram-invitations',{approved:true,contact_ids:ids,template,expected_graph_hash:fresh.graph_hash});
        tgReport.replaceChildren(el('h4','Результат кампанії'),el('p','Запуск: '+result.started+' · Запрошення підготовлено: '+result.prepared));
        for(const item of result.items||[])if(item.status==='blocked')tgReport.append(el('p',(byId.get(item.contact_id)?.display_name||item.contact_id)+' · '+(tgReasons[item.reason]||item.reason)));
        tgSelected.clear();
        if(select.value===cid)tgApply(await tgFetch(cid),cid);
        if(result.prepared){tgFilter.value='invited';status('Скопіюйте персональні запрошення та надішліть клієнтам.');}
        if(select.value===cid&&runs.isConnected)await loadRuns();
      }catch(e){status(String(e.message||e),true);}
      finally{tgBusy=false;select.disabled=previousDisabled;tgDraw();}
    });
    const tgControls=el('div');tgControls.style.cssText='display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0';
    tgSearch.style.cssText='width:auto;min-width:190px;flex:2 1 240px;box-sizing:border-box;margin:0;padding:9px';
    tgFilter.style.cssText='width:auto;min-width:180px;flex:1 1 220px;box-sizing:border-box;margin:0;padding:9px';
    tgControls.append(tgSearch,tgFilter,tgLoadButton);
    const tgFooterActions=el('div');tgFooterActions.style.cssText='display:flex;align-items:center;gap:8px;flex-wrap:wrap';
    tgFooterActions.append(tgClear,tgRun);tgFooter.append(tgCount,tgFooterActions);
    telegramAudiencePanel.append(el('p','Активація означає, що CRM зафіксувала взаємодію з ботом або підтверджену прив’язку. Це не гарантія доставки чи згода на цю кампанію.'),tgControls,tgInfo,tgCampaignInfo,tgNotice,tgEdit,tgList,tgFooter,tgReport);
    const newDetails=el('details');newDetails.style.cssText='padding:8px 0';
    newDetails.append(el('summary','＋ Новий сценарій'),title,channel,create);
    const manageDetails=el('details');manageDetails.style.cssText='padding:8px 0';
    manageDetails.append(el('summary','Керування сценаріями'),archive,remove,archiveList);
    const setup=el('div');setup.style.cssText='display:flex;gap:24px;flex-wrap:wrap;align-items:flex-start';setup.append(newDetails,manageDetails);
    const editorHint=el('p','Оберіть сценарій, щоб відкрити полотно.');
    const editorActions=el('div');editorActions.style.cssText='display:flex;justify-content:flex-end';editorActions.append(full);
    const manualDetails=el('details');manualDetails.append(el('summary','Розширений ручний запуск (без надсилання)'),launchPanel);
    const runsPanel=el('div');runsPanel.append(refreshRuns,runs);
    const setMode=mode=>{
      const previousMode=currentMode;
      if(currentMode==='editor'&&mode!=='editor'){
        const simulation=workspace.querySelector?.('#crm-graph-simulation-v1');
        if(simulation&&!simulation.hidden)simulation.querySelector('button')?.click();
      }
      currentMode=mode;
      for(const [key,button] of [['editor',open],['launch',launchMode],['runs',executionMode]]){
        button.className='btn'+(key===mode?' primary':'');button.setAttribute('aria-pressed',String(key===mode));
      }
      const showEditor=mode==='editor',sameDraft=Boolean(select.value&&openedDraftId===select.value);
      editorActions.style.display=showEditor&&sameDraft?'flex':'none';
      workspace.style.display=showEditor&&sameDraft?'block':'none';
      editorHint.style.display=showEditor&&!sameDraft?'block':'none';
      telegramAudiencePanel.style.display=mode==='launch'?'block':'none';
      manualDetails.style.display=mode==='launch'?'block':'none';
      runsPanel.style.display=mode==='runs'?'block':'none';
      if(mode==='launch'&&!tgBusy&&!(tgLoadedCid&&tgLoadedCid===select.value)&&(tgInventoryFor!==select.value||previousMode!=='launch'))void tgLoadButton.click();
    };
    launchMode.addEventListener('click',()=>{if(managementBusy||tgBusy||open.disabled)return;setMode('launch');});
    executionMode.addEventListener('click',async()=>{if(managementBusy||tgBusy||open.disabled)return;setMode('runs');if(select.value)await loadRuns();});
    select.addEventListener('change',()=>{setMode(currentMode);if(!select.value)return;if(currentMode==='editor')open.click();else if(currentMode==='runs')void loadRuns();});
    tgDraw();
    target.append(select,setup,modeBar,telegramAudiencePanel,manualDetails,editorHint,editorActions,workspace,runsPanel);
    setMode('editor');
    let lastDraft='';try{lastDraft=localStorage.getItem('crm.constructor.lastDraft')||'';}catch(_){}
    if(lastDraft&&items.some(d=>String(d.id)===lastDraft&&!d.archived)){select.value=lastDraft;updateManagement();tgDraw();queueMicrotask(()=>{if(active==='constructor'&&workspace.isConnected&&select.value===lastDraft&&!open.disabled)open.click();});}
  }
  function renderRows() {
    const target = document.getElementById('crm_native_table');
    if (!target) return;
    target.replaceChildren();
    if(active==='constructor'){renderConstructor(target);return;}
    if(active==='launches'){renderLaunches(target);return;}
    if(active==='courses'){renderCourses(target);return;}
    if(active==='products'){renderProductCards(target);return;}
    if(['cold','warm'].includes(active)) {
      document.getElementById('crm_ai_status_controls')?.remove();
      crmAiStatusControls(target);
      if(!crmAiStatusLoaded && !crmAiStatusLoading && !crmAiStatusFailed) { crmAiStatusLoading=true;
        api('/api/crm/bulk-ai/status-summary').then(data=>{crmAiStatusByContact=data.contacts||{};crmAiQueueSummary=data.queue_summary||{};crmAiStatusLoaded=true;crmAiStatusFailed=false;})
          .catch(err=>{crmAiStatusLoaded=false;crmAiStatusFailed=true;console.warn('CRM AI status unavailable:',err.message);status('Не вдалося завантажити AI-статуси: '+err.message,true);})
          .finally(()=>{crmAiStatusLoading=false;renderRows();});
      }
    }
    const term = (document.getElementById('crm_native_search')?.value || '').toLowerCase();
    const filtered = items.filter(item => JSON.stringify(item).toLowerCase().includes(term));
    if(['cold','warm'].includes(active)) {
      const counts={review:0,no_evidence:0,pending:0,failed:0,insufficient:0,unverified:0};
      items.forEach(x=>{counts[crmAiStatus(x)]++;});
      const counter=document.getElementById('crm_ai_status_counts');
      if(counter)counter.textContent='Висновки: '+counts.review+' · Без доказів: '+counts.no_evidence+' · Без запису масового AI: '+counts.pending+' · Помилки: '+counts.failed+' · Мало даних: '+counts.insufficient+' · Без доказів: '+counts.unverified;
    }
    if(['cold','warm'].includes(active)){
      const s=crmAiQueueSummary[active];
      const counter=document.getElementById('crm_ai_status_counts');
      if(s&&counter){
        const detail='Усього: '+s.total+' · Спроби AI: '+s.attempted+' · Готові до AI: '+s.ready+' · Без діалогу: '+s.no_dialogue;
        counter.textContent=detail+' | '+counter.textContent;
      }
    }
    const aiFiltered=['cold','warm'].includes(active) && crmAiStatusFilter!=='all' ? filtered.filter(x=>crmAiStatus(x)===crmAiStatusFilter) : filtered;

    if (!aiFiltered.length) {target.append(el('p','Записів немає.'));return;}
    const columns = (active==='cold'||active==='warm') ? ['display_name','lifecycle','birthday','created_at','updated_at'].filter(k=>Object.prototype.hasOwnProperty.call(aiFiltered[0],k)) : Object.keys(aiFiltered[0]).slice(0,12);
    if(sortColumn && columns.includes(sortColumn)){
      aiFiltered.sort((a,b)=>{
        const left=String(a[sortColumn]??'');
        const right=String(b[sortColumn]??'');
        return left.localeCompare(right,'uk',{numeric:true})*(sortAscending?1:-1);
      });
    }
    const maxPage=Math.max(0,Math.ceil(aiFiltered.length/pageSize)-1);
    page=Math.min(page,maxPage);
    const visible=aiFiltered.slice(page*pageSize,(page+1)*pageSize);
    const table = el('table');table.style.cssText='border-collapse:collapse;width:100%;min-width:600px';
    const thead = el('thead'), heading = el('tr');
    columns.forEach(key => {
      const cell=el('th');cell.style.cssText='padding:9px;border-bottom:1px solid #ddd;text-align:left';
      const button=el('button',(key==='display_name'?'Ім’я клієнта':key==='lifecycle'?'Статус':key==='birthday'?'Дата народження':key)+(sortColumn===key?(sortAscending?' ▲':' ▼'):''),'btn');
      button.addEventListener('click',()=>{if(sortColumn===key)sortAscending=!sortAscending;else{sortColumn=key;sortAscending=true;}page=0;renderRows();});
      cell.append(button);heading.append(cell);
    });
    if(active==='cold'||active==='warm')heading.append(el('th','План'));
    if(active==='cold'||active==='warm')heading.append(el('th','Змінити статус'));
    if(active==='cold'||active==='warm')heading.append(el('th','Редагувати'));
    // crm-contact-delete-v1
    if(active==='cold'||active==='warm')heading.append(el('th','Видалити'));
    if(active==='outbox')heading.append(el('th','Дія'));
    if(active==='worklist' || active==='guidance')heading.append(el('th','Картка клієнта'));
    thead.append(heading);table.append(thead);
    const tbody=el('tbody');
    visible.forEach(item=>{
      const tr=el('tr');
      if(active==='cold'||active==='warm')tr.dataset.crmContactId=String(item.id);
      if((active==='cold'||active==='warm') && String(item.id)===crmHighlightedContactId){
        tr.style.cssText='background:#fef3c7;outline:2px solid #d97706;outline-offset:-2px';
      }
      columns.forEach(key=>{
        const val=item[key];
        const td=el('td',key==='display_name' && (active==='cold'||active==='warm') ? crmContactName(item) : crmDisplayValue(key,val));
        td.style.cssText='padding:9px;border-bottom:1px solid #eee;max-width:300px;overflow-wrap:anywhere';
        if (key==='display_name' && (active==='cold'||active==='warm')) {
          td.append(contactPlatformBadges(item));
          td.append(crmAiStatusBadge(item));
        }
        tr.append(td);
      });
      if (active==='cold' || active==='warm') {
        const td=el('td');
        const plan=el('button','План','btn');plan.type='button';
        plan.setAttribute('aria-label','Карта просування: '+crmContactName(item));
        plan.addEventListener('click',()=>openContactPlan(item));
        td.append(plan);tr.append(td);
      }
      if(active==='cold'||active==='warm'){
        const td=el('td');
        const current=item.lifecycle;
        const next=current==='cold'?'warm':'cold';
        const button=el('button',next==='warm'?'→ Теплі':'→ Холодні','btn');
        button.type='button';
        button.setAttribute('aria-label','Змінити статус '+crmContactName(item)+' на '+(next==='warm'?'теплий':'холодний'));
        button.addEventListener('click',async()=>{
          const reason=window.prompt('Причина ручного переведення '+crmContactName(item)+' до '+(next==='warm'?'теплих':'холодних')+':');
          if(reason===null)return;
          if(reason.trim().length<3){status('Вкажіть причину (щонайменше 3 символи)',true);return;}
          if(!window.confirm('Підтвердити зміну статусу '+crmContactName(item)+' з '+current+' на '+next+'?'))return;
          button.disabled=true;
          try{
            await api('/api/crm/contacts/'+encodeURIComponent(item.id)+'/lifecycle',{
              lifecycle:next,expected_lifecycle:current,reason:reason.trim()
            });
            await refresh();
            status('Статус клієнта змінено. Дія записана в історію.');
          }catch(e){status('Не вдалося змінити статус: '+e.message,true);button.disabled=false;}
        });
        td.append(button);tr.append(td);
      }
      // crm-contact-delete-v1: explicit, double-confirmed, per-contact deletion.
      if(active==='cold'||active==='warm'){
        const td=el('td');
        const remove=el('button','🗑 Видалити','btn');
        remove.type='button';
        remove.style.cssText='color:#b91c1c;border:1px solid #fecaca';
        remove.addEventListener('click',async()=>{
          const name=String(item.display_name||'');
          if(!window.confirm('Безповоротно видалити контакт «'+name+'» та всі його дані з CRM?\n\nЦю дію неможливо скасувати.'))return;
          remove.disabled=true;
          try{
            await api('/api/crm/contacts/'+encodeURIComponent(item.id)+'/delete-permanently',{
              confirm:'DELETE',expected_name:name
            });
            await refresh();
            status('Контакт «'+name+'» видалено з CRM.');
          }catch(e){status('Видалення заблоковано: '+e.message,true);remove.disabled=false;}
        });
        td.append(remove);tr.append(td);
      }
      if(active==='cold'||active==='warm'){
        const td=el('td');
        const edit=el('button','✏️ Редагувати','btn');edit.type='button';
        edit.addEventListener('click',()=>crmOpenContactEditor(item));
        td.append(edit);tr.append(td);
      }
      if (active==='worklist' || active==='guidance') {
        const td=el('td');
        const detail=el('button','Результати клієнта','btn');
        detail.addEventListener('click',async()=>{
          const id=String(item.contact_id || '').trim();
          if (!id) {status('Не вказано contact ID',true);return;}
          detail.disabled=true;
          try {
            const result=await api('/api/crm/unified/contacts/'+encodeURIComponent(id)+'/outcomes');
            const panel=document.getElementById('crm_native_detail');
            if (panel) {
              panel.replaceChildren();
              panel.append(el('h3','Картка клієнта: '+(result.contact?.display_name || id)));
              const sections=[
                ['Плани розвитку',result.growth_plans],
                ['Дії оператора',result.actions],
                ['Консультації',result.consultations],
                ['Замовлення',result.orders],
                ['Підтверджені платежі',result.confirmed_payments]
              ];
              sections.forEach(([heading,records])=>{
                panel.append(el('h4',heading+' · '+(records||[]).length));
                if(!Array.isArray(records)||!records.length){
                  panel.append(el('p','Записів немає'));return;
                }
                const wrapper=el('div');wrapper.style.cssText='overflow-x:auto;margin-bottom:16px';
                const table=el('table');table.style.cssText='border-collapse:collapse;width:100%';
                const keys=Object.keys(records[0]).slice(0,12);
                const head=el('tr');keys.forEach(k=>head.append(el('th',k)));
                const thead=el('thead');thead.append(head);table.append(thead);
                const tbody=el('tbody');
                records.forEach(record=>{
                  const tr=el('tr');
                  keys.forEach(k=>{
                    const value=record[k];
                    const td=el('td',value&&typeof value==='object'?JSON.stringify(value):value);
                    td.style.cssText='padding:8px;border-bottom:1px solid #ddd;overflow-wrap:anywhere';
                    tr.append(td);
                  });
                  tbody.append(tr);
                });
                table.append(tbody);wrapper.append(table);panel.append(wrapper);
              });
              const totals=result.confirmed_totals_minor_by_currency||{};
              panel.append(el('p','Підтверджені суми (мінорні одиниці): '+JSON.stringify(totals)));
              panel.append(el('p','Атрибуція продажів: '+(result.sales_attribution||'не встановлена')));
            }
            status('Картку завантажено; дані лише для перегляду');
          } catch(e) {status('Картку не завантажено: '+e.message,true);}
          finally {detail.disabled=false;}
        });
        td.append(detail);tr.append(td);
      }
      if (active==='outbox') {
        const td=el('td');const action=el('button',item.status==='draft'?'Підтвердити':item.status==='approved'?'Надіслати':'—','btn');
        action.disabled=!['draft','approved'].includes(item.status)||Boolean(item.document_error);
        if(item.document){const file=el('a','📄 '+item.document.filename);file.href='/api/crm/marketing-wizard/v3/presentation-pdfs/'+encodeURIComponent(item.document.asset_id);file.target='_blank';file.rel='noopener noreferrer';td.append(file,el('br'));}else if(item.document_error){td.append(el('p','PDF недоступний'));}
        action.addEventListener('click',async()=>{
          const operator=window.prompt(item.status==='draft'?'ID оператора, який підтверджує:':'ID іншого оператора, який надсилає:');
          if(!operator)return;
          if(!window.confirm('Підтверджуєте дію для чату '+item.chat_id+'?\\n'+item.message_text))return;
          try{
            const path='/api/crm/telegram/outbox/'+encodeURIComponent(item.id);
            const result=item.status==='draft'
              ? await api(path+'/approve',{operator_id:operator,expected_hash:item.message_hash})
              : await api(path+'/send',{operator_id:operator});
            await refresh();status('Результат: '+JSON.stringify(result));
          }catch(e){status(e.message,true);}
        });
        td.append(action);tr.append(td);
      }
      tbody.append(tr);
    });
    table.append(tbody);target.append(table);
    // Rebuild the visible slice on every navigation and return the viewport
    // to the first row. Paging controls are accessible above AND below the table.
    const gotoPage = nextPage => {
      if (!Number.isInteger(nextPage) || nextPage < 0 || nextPage > maxPage || nextPage === page) return;
      page = nextPage;
      renderRows();
      document.getElementById('crm_native_table')?.scrollIntoView({block:'start',behavior:'auto'});
    };
    const makePager = () => {
      const pager=el('nav');
      pager.setAttribute('aria-label','Сторінки CRM');
      pager.style.cssText='display:flex;gap:8px;align-items:center;margin:12px 0;flex-wrap:wrap';
      const prev=el('button','← Попередня','btn');
      prev.type='button';prev.disabled=page===0;
      prev.addEventListener('click',()=>gotoPage(page-1));
      pager.append(prev);
      const start=page*pageSize+1;
      const end=Math.min((page+1)*pageSize,aiFiltered.length);
      pager.append(el('span','Записи '+start+'–'+end+' із '+aiFiltered.length));
      for(let i=0;i<=maxPage;i++){
        if (maxPage>9 && Math.abs(i-page)>2 && i!==0 && i!==maxPage) continue;
        const number=el('button',String(i+1),'btn'+(i===page?' primary':''));
        number.type='button';
        number.disabled=i===page;
        number.setAttribute('aria-label','Сторінка '+(i+1));
        if(i===page)number.setAttribute('aria-current','page');
        number.addEventListener('click',()=>gotoPage(i));
        pager.append(number);
      }
      const next=el('button','Наступна →','btn');
      next.type='button';next.disabled=page>=maxPage;
      next.addEventListener('click',()=>gotoPage(page+1));
      pager.append(next);
      return pager;
    };
    target.prepend(makePager());
    target.append(makePager());
  }
  async function refresh() {
    if (!root()) return;
    if (!document.getElementById('crm_native_table')) layout();

    status('Завантаження…');
    try {
      if (!sessionReady) {
        const response = await fetch('/api/crm/local-session', {method:'POST',credentials:'same-origin',headers:{'X-CRM-Local-Session':'1'},cache:'no-store'});
        if (!response.ok) throw new Error('Локальна сесія CRM: HTTP '+response.status);
        sessionReady = true;
      }
      const entry=tabs.find(row=>row[0]===active);
      const requested=active;
      const data=await api(entry[2]);
      if(active!==requested)return;
      if(requested==='launches'){
        launchCatalog=null;
        const products=await api('/api/crm/products');
        const [courses,campaigns]=await Promise.all([api('/api/crm/courses/overview'),api('/api/crm/marketing-wizard/v3/drafts')]);
        if(active!==requested)return;
        const plans=await api('/api/crm/marketing/v1/campaigns');
        if(active!==requested)return;
        launchCatalog={products:products.items||[],courses:courses.courses||[],campaigns:campaigns.items||[],plans:Array.isArray(plans)?plans:[]};
      }
      if(active==='courses'){courseOverview=data;renderRows();status('Курсів: '+(data.courses||[]).length);return;}
      items=Array.isArray(data.items) ? data.items : [];
      renderRows();status('Записів: '+items.length);
    } catch(error) {sessionReady=false;items=[];courseOverview=null;renderRows();status('Не вдалося завантажити CRM: '+error.message,true);}
  }
  window.crmNativeLoad=()=>{if(!document.getElementById('crm_native_table')) layout();refresh();};
})();
