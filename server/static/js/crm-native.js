/* CRM integrated tab for the main Content AI dashboard.
 * No iframe, redirect, automatic Telegram delivery, or payment ingestion.
 * Localhost-only HttpOnly session; no admin token in browser JavaScript.
 */
(() => {
  'use strict';
  let sessionReady = false;
  let active = 'cold';
  let items = [];
  let sortColumn = null;
  let sortAscending = true;
  let page = 0;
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
    ['campaigns', 'Кампанії', '/api/crm/campaigns']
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
      button.addEventListener('click', () => {active = key;page=0;sortColumn=null;layout(); refresh();});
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
    if(active==='campaigns'){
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
  function renderRows() {
    const target = document.getElementById('crm_native_table');
    if (!target) return;
    target.replaceChildren();
    const term = (document.getElementById('crm_native_search')?.value || '').toLowerCase();
    const filtered = items.filter(item => JSON.stringify(item).toLowerCase().includes(term));
    if (!filtered.length) {target.append(el('p','Записів немає.'));return;}
    const columns = (active==='cold'||active==='warm') ? ['display_name','lifecycle','birthday','created_at','updated_at'].filter(k=>Object.prototype.hasOwnProperty.call(filtered[0],k)) : Object.keys(filtered[0]).slice(0,12);
    if(sortColumn && columns.includes(sortColumn)){
      filtered.sort((a,b)=>{
        const left=String(a[sortColumn]??'');
        const right=String(b[sortColumn]??'');
        return left.localeCompare(right,'uk',{numeric:true})*(sortAscending?1:-1);
      });
    }
    const maxPage=Math.max(0,Math.ceil(filtered.length/pageSize)-1);
    page=Math.min(page,maxPage);
    const visible=filtered.slice(page*pageSize,(page+1)*pageSize);
    const table = el('table');table.style.cssText='border-collapse:collapse;width:100%;min-width:600px';
    const thead = el('thead'), heading = el('tr');
    columns.forEach(key => {
      const cell=el('th');cell.style.cssText='padding:9px;border-bottom:1px solid #ddd;text-align:left';
      const button=el('button',(key==='display_name'?'Ім’я клієнта':key==='lifecycle'?'Статус':key==='birthday'?'Дата народження':key)+(sortColumn===key?(sortAscending?' ▲':' ▼'):''),'btn');
      button.addEventListener('click',()=>{if(sortColumn===key)sortAscending=!sortAscending;else{sortColumn=key;sortAscending=true;}page=0;renderRows();});
      cell.append(button);heading.append(cell);
    });
    if(active==='outbox')heading.append(el('th','Дія'));
    if(active==='worklist' || active==='guidance')heading.append(el('th','Картка клієнта'));
    thead.append(heading);table.append(thead);
    const tbody=el('tbody');
    visible.forEach(item=>{
      const tr=el('tr');
      columns.forEach(key=>{
        const val=item[key];
        const td=el('td',key==='display_name' && (active==='cold'||active==='warm') ? crmContactName(item) : crmDisplayValue(key,val));
        td.style.cssText='padding:9px;border-bottom:1px solid #eee;max-width:300px;overflow-wrap:anywhere';
        if (key==='display_name' && (active==='cold'||active==='warm')) {
          td.append(contactPlatformBadges(item));
        }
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
      const end=Math.min((page+1)*pageSize,filtered.length);
      pager.append(el('span','Записи '+start+'–'+end+' із '+filtered.length));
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
      const data=await api(entry[2]);
      items=Array.isArray(data.items) ? data.items : [];
      renderRows();status('Записів: '+items.length);
    } catch(error) {sessionReady=false;items=[];renderRows();status('Не вдалося завантажити CRM: '+error.message,true);}
  }
  window.crmNativeLoad=()=>{if(!document.getElementById('crm_native_table')) layout();refresh();};
})();
