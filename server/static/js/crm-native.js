/* CRM integrated tab for the main Content AI dashboard.
 * No iframe, redirect, automatic Telegram delivery, or payment ingestion.
 * Localhost-only HttpOnly session; no admin token in browser JavaScript.
 */
(() => {
  'use strict';
  let sessionReady = false;
  let active = 'cold';
  let items = [];
  const tabs = [
    ['cold', 'Холодні ліди', '/api/crm/contacts?lifecycle=cold'],
    ['warm', 'Теплі клієнти', '/api/crm/contacts?lifecycle=warm'],
    ['unmatched', 'Невизначені оплати', '/api/crm/payments/unmatched'],
    ['outbox', 'Telegram · чернетки', '/api/crm/telegram/outbox'],
    ['followups', 'Нагадування', '/api/crm/followups/due'],
    ['bank', 'monobank · звірка', '/api/crm/monobank/credits'],
    ['worklist', 'CRM · робочий список', '/api/crm/unified/worklist?limit=100'],
    ['guidance', 'CRM · рекомендації', '/api/crm/unified/guidance?limit=100'],
    ['consultations', 'Консультації', '/api/crm/consultations/overview?limit=100']
  ];
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text ?? '');
    if (cls) node.className = cls;
    return node;
  };
  const root = () => document.getElementById('crm_native_root');
  const api = async (path, payload) => {
    const response = await fetch(path, {
      method: payload === undefined ? 'GET' : 'POST',
      headers: {'X-CRM-Local-Session': '1', ...(payload === undefined ? {} : {'Content-Type':'application/json'})},
      credentials: 'same-origin',
      ...(payload === undefined ? {} : {body: JSON.stringify(payload)}),
      cache: 'no-store'
    });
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
    host.append(toolbar);
    const nav = el('div'); nav.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px';
    tabs.forEach(([key,label]) => {
      const button = el('button',label,'btn' + (active === key ? ' primary' : ''));
      button.addEventListener('click', () => {active = key; layout(); refresh();});
      nav.append(button);
    });
    host.append(nav);
    const message = el('p', '', ''); message.id = 'crm_native_status'; message.setAttribute('role','status');host.append(message);
    const search = el('input'); search.placeholder = 'Пошук у поточній таблиці';search.id='crm_native_search';
    search.style.cssText='padding:10px;border:1px solid #cbd5e1;border-radius:8px;width:100%;max-width:420px';
    search.addEventListener('input', renderRows); host.append(search);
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
  function renderRows() {
    const target = document.getElementById('crm_native_table');
    if (!target) return;
    target.replaceChildren();
    const term = (document.getElementById('crm_native_search')?.value || '').toLowerCase();
    const filtered = items.filter(item => JSON.stringify(item).toLowerCase().includes(term));
    if (!filtered.length) {target.append(el('p','Записів немає.'));return;}
    const columns = Object.keys(filtered[0]).slice(0,12);
    const table = el('table');table.style.cssText='border-collapse:collapse;width:100%;min-width:600px';
    const thead = el('thead'), heading = el('tr');
    columns.forEach(key => {const cell=el('th',key);cell.style.cssText='padding:9px;border-bottom:1px solid #ddd;text-align:left';heading.append(cell);});
    if(active==='outbox')heading.append(el('th','Дія'));
    if(active==='worklist' || active==='guidance')heading.append(el('th','Картка клієнта'));
    thead.append(heading);table.append(thead);
    const tbody=el('tbody');
    filtered.forEach(item=>{
      const tr=el('tr');
      columns.forEach(key=>{
        const val=item[key];
        const td=el('td',typeof val==='object' ? JSON.stringify(val) : val);
        td.style.cssText='padding:9px;border-bottom:1px solid #eee;max-width:300px;overflow-wrap:anywhere';
        tr.append(td);
      });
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
              const summary=el('pre',JSON.stringify({
                contact:result.contact,consultations:result.consultations,
                growth_plans:result.growth_plans,actions:result.actions,
                orders:result.orders,confirmed_payments:result.confirmed_payments,
                totals:result.confirmed_totals_minor_by_currency,
                attribution:result.sales_attribution
              },null,2));
              summary.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere';
              panel.append(summary);
            }
            status('Картку завантажено; дані лише для перегляду');
          } catch(e) {status('Картку не завантажено: '+e.message,true);}
          finally {detail.disabled=false;}
        });
        td.append(detail);tr.append(td);
      }
      if (active==='outbox') {
        const td=el('td');const action=el('button',item.status==='draft'?'Підтвердити':item.status==='approved'?'Надіслати':'—','btn');
        action.disabled=!['draft','approved'].includes(item.status);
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
      const data=await api(entry[2]);
      items=Array.isArray(data.items) ? data.items : [];
      renderRows();status('Записів: '+items.length);
    } catch(error) {sessionReady=false;items=[];renderRows();status('Не вдалося завантажити CRM: '+error.message,true);}
  }
  window.crmNativeLoad=()=>{if(!document.getElementById('crm_native_table')) layout();refresh();};
})();
