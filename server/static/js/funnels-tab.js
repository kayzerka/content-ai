(function(){
  const ROOT_ID = "funnels-native-root";

  // LOCAL_AUTO_BACKUP_FUNNELS_V1
  async function autoBackupFunnels(reason){
    try{
      const r = await fetch("/api/funnels/backup/auto_save_all", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({reason: reason || "funnels_save"})
      });

      const j = await r.json().catch(()=>({ok:false}));
      console.log("[funnels auto backup]", reason, j);
      return j;
    }catch(e){
      console.error("[funnels auto backup failed]", e);
      return {ok:false,error:String(e)};
    }
  }


  const PANEL_ID = "funnels-ui-v2-panel";

  let state = {
    view: "campaigns",
    selectedKey: "",
    funnels: [],
    current: null,
    steps: [],
    leads: [],
    sessions: [],
    crmContacts: [],
    crmContactsError: "",
    last: null
  };

  async function api(path, opts){
    const r = await fetch(path, opts || {});
    const text = await r.text();
    try { return JSON.parse(text); }
    catch(e){ return {ok:false, status:r.status, error:"bad_json", body:text}; }
  }


  function show(x){
    const el = document.getElementById("fu-raw");
    const text = JSON.stringify(x || {}, null, 2);
    if (el) el.textContent = text;
    else console.log("[funnels show]", x);
  }

  function esc(s){
    return String(s == null ? "" : s)
      .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  }

  function val(id){ return document.getElementById(id)?.value || ""; }

  function css(){
    if (document.getElementById("funnels-v2-style")) return;
    const st = document.createElement("style");
    st.id = "funnels-v2-style";
    st.textContent = `
      #${ROOT_ID}, #${PANEL_ID}{background:#fff;color:#111;font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
      #${ROOT_ID}{padding:16px}
      #${PANEL_ID}{
        position:fixed;right:18px;bottom:100px;width:980px;max-width:calc(100vw - 36px);
        max-height:84vh;overflow:auto;z-index:99999;border:1px solid #ddd;border-radius:18px;
        box-shadow:0 20px 70px rgba(0,0,0,.32);padding:16px;
      }
      .fu-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:12px}
      .fu-card{border:1px solid #eee;border-radius:14px;padding:12px;margin:10px 0;background:#fafafa}
      .fu-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
      .fu-grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}
      .fu-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
      .fu-muted{color:#666;font-size:12px}
      .fu-pill{display:inline-block;border:1px solid #ddd;border-radius:999px;padding:2px 8px;font-size:12px;background:#fff}
      .fu-on{background:#eafff1;border-color:#b8e8c7;color:#087b2f}
      .fu-off{background:#fff0f0;border-color:#f0caca;color:#9b0000}
      input,textarea,select{
        box-sizing:border-box;border:1px solid #ddd;border-radius:10px;padding:9px;margin:4px 0;
        background:#fff;color:#111;font:inherit;width:100%;
      }
      textarea{min-height:72px;resize:vertical;font-size:13px}
      button{border:1px solid #ddd;border-radius:10px;background:#f7f7f7;padding:8px 10px;cursor:pointer;font-weight:700}
      button.primary{background:#111;color:#fff;border-color:#111}
      button.danger{background:#fff2f2;color:#900;border-color:#f0caca}
      button.good{background:#eafff1;color:#087b2f;border-color:#b8e8c7}
      .fu-table{width:100%;border-collapse:collapse;font-size:13px}
      .fu-table th,.fu-table td{border-bottom:1px solid #eee;padding:8px;text-align:left;vertical-align:top}
      .fu-active-lead{display:inline-flex;align-items:center;gap:6px;background:#eafff1;color:#087b2f;border:1px solid #b8e8c7;border-radius:999px;padding:3px 9px;font-size:12px;font-weight:800}
      .fu-inactive-lead{display:inline-flex;align-items:center;gap:6px;background:#f3f4f6;color:#667085;border:1px solid #e5e7eb;border-radius:999px;padding:3px 9px;font-size:12px;font-weight:800}
      .fu-apply-loading{opacity:.65;pointer-events:none}
      .fu-spinner{display:inline-block;width:12px;height:12px;border:2px solid #ddd;border-top-color:#111;border-radius:50%;animation:fuSpin .75s linear infinite;vertical-align:-2px}
      @keyframes fuSpin{to{transform:rotate(360deg)}}
      pre{white-space:pre-wrap;background:#f6f6f6;border-radius:12px;padding:10px;font-size:12px;max-height:220px;overflow:auto}
    `;
    document.head.appendChild(st);
  }

  function root(){
    let r = document.getElementById(ROOT_ID);
    if (!r) {
      r = document.getElementById(PANEL_ID);
      if (!r) {
        r = document.createElement("div");
        r.id = PANEL_ID;
        document.body.appendChild(r);
      }
    }
    return r;
  }

  async function loadAll(){
    const funnels = await api("/api/funnels/configs/list");
    state.funnels = funnels.items || [];
    // Legacy leads are isolated from the main CRM contact view.
    if(["list","edit","steps","sessions"].includes(state.view)){
      const leads=await api("/api/funnels/leads/list_safe?limit=100");
      state.leads=leads.items||[];
      const sessions=await api("/api/funnels/runtime/sessions?limit=50");
      state.sessions=sessions.items||[];
    }
    if(state.view==="leads"){
      state.crmContacts=[];state.crmContactsError="";
      try{
        for(const lifecycle of ["cold","warm"]){
          const r=await fetch("/api/crm/contacts?lifecycle="+lifecycle,{
            credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!r.ok)throw Error("CRM HTTP "+r.status);
          const data=await r.json();
          state.crmContacts.push(...(data.items||[]).map(c=>({...c,lifecycle})));
        }
      }catch(e){state.crmContactsError=e.message}
    }
  }

  async function loadOne(key){
    if (!key) return;
    const res = await api(`/api/funnels/configs/by-key/${encodeURIComponent(key)}`);
    state.current = res.item || null;
    state.steps = res.steps || [];
    state.selectedKey = key;
  }

  async function render(){
    css();
    await loadAll();

    const r = root();
    r.innerHTML = `
      <div class="fu-head">
        <div>
          <h3 style="margin:0">✨ AI-кампанії та їхні воронки</h3>
          <div class="fu-muted">Стратегія та технічна воронка редагуються всередині кожної кампанії.</div>
        </div>
        <button id="fu-close">×</button>
      </div>

      <div class="fu-row">
        <button type="button" id="fu-ai-campaign" onclick="window.crmCampaignStudioOpen && window.crmCampaignStudioOpen()">✨ AI-розробка кампаній</button> <!-- crm-ai-campaign-button-v2 -->
          <button class="primary" id="fu-campaigns">✨ AI-кампанії</button>
        <button id="fu-leads">👥 Контакти CRM</button>


      </div>



      ${state.view === "leads" ? leadsHtml() : ""}




      ${state.view === "campaigns" ? `
        <div id="crm-campaign-registry-slot-v3" class="fu-card">
          <h4>✨ Створені AI-кампанії</h4>
          <p class="fu-muted">Завантаження збережених чернеток CRM…</p>
        </div>
      ` : ""}

      <div class="fu-card">
        <h4>Raw output</h4>
        <pre id="fu-output">${esc(JSON.stringify(state.last || {}, null, 2))}</pre>
      </div>
    `;

    bind();
    loadCampaignRegistryV3();

  }

  // The funnels view is re-rendered with innerHTML. Fetch and render the campaign
  // registry here so it does not depend on the separate wizard being initialized.
  // crm-multiselect-v1 — selections persist during in-page refresh, no outbound.
  const crmCampaignMultiSelections=new Map();
  async function loadCampaignRegistryV3(){
    const slot = document.getElementById("crm-campaign-registry-slot-v3");
    if(!slot)return;
    const heading = document.createElement("h4");
    heading.textContent = "✨ Створені AI-кампанії";
    const status = document.createElement("p");
    status.className = "fu-muted";
    status.textContent = "Завантаження кампаній…";
    slot.replaceChildren(heading,status);
    try{
      const endpoint="/api/crm/marketing-wizard/v3/drafts";
      const request=()=>fetch(endpoint,{credentials:"same-origin",cache:"no-store",
        headers:{"X-CRM-Local-Session":"1"}});
      let response=await request();
      if(response.status===401){
        const session=await fetch("/api/crm/local-session",{
          method:"POST",credentials:"same-origin",
          headers:{"X-CRM-Local-Session":"1"}});
        if(!session.ok)throw Error("CRM session HTTP "+session.status);
        response=await request();
      }
      if(!response.ok)throw Error("CRM API HTTP "+response.status);
      const data=await response.json();
      if(!Array.isArray(data.items))throw Error("CRM API: items is not an array");
      if(!slot.isConnected)return;
      status.textContent="Збережено кампаній: "+data.items.length;
      if(!data.items.length)return;
      const chooser=document.createElement("div");
      chooser.style.cssText="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0";
      const campaignSelect=document.createElement("select");
      campaignSelect.setAttribute("aria-label","Вибрати AI-кампанію");
      for(const item of data.items){
        const option=document.createElement("option");
        option.value=item.id;option.textContent=item.title;campaignSelect.append(option);
      }
      const target=document.createElement("select");
      for(const [value,label] of [["group","Група кампанії"],["single","Окремий контакт CRM"],["multiple","Вибрані контакти CRM ✓"]]){
        const option=document.createElement("option");option.value=value;option.textContent=label;target.append(option);
      }
      const person=document.createElement("select");
      person.style.display="none";
      person.setAttribute("aria-label","Контакт CRM");
        // crm-contact-search-v1
        const personSearch=document.createElement("input");
        personSearch.type="search";
        personSearch.placeholder="🔎 Пошук за ім’ям або Instagram-ніком";
        personSearch.setAttribute("aria-label","Пошук контакту CRM");
        personSearch.autocomplete="off";
        personSearch.style.cssText="display:none;width:100%;box-sizing:border-box;padding:11px;margin:8px 0;border:1px solid #cbd5e1;border-radius:9px";
        let contactOptions=[];
        const filterContacts=()=>{
          const query=personSearch.value.trim().toLocaleLowerCase();
          const previous=person.value;
          person.replaceChildren();
          const matches=contactOptions.filter(item=>
            item.label.toLocaleLowerCase().includes(query)
          );
          for(const item of matches){
            const option=document.createElement("option");
            option.value=item.value;
            option.textContent=item.label;
            person.append(option);
          }
          if(matches.some(item=>item.value===previous))person.value=previous;
          if(!matches.length){
            const option=document.createElement("option");
            option.value="";
            option.textContent="Контактів не знайдено";
            person.append(option);
          }
        };
        personSearch.addEventListener("input",filterContacts);

      const preview=document.createElement("button");
      preview.type="button";preview.textContent="👥 Перевірити вибір (без запуску)";
      const prepare=document.createElement("button");
      prepare.type="button";prepare.textContent="📤 Підготувати реальну відправку";
      prepare.title="Створити Telegram outbox із перевіркою прив'язки, без автоматичного відправлення";
      const simulate=document.createElement("button");
      simulate.type="button";simulate.textContent="🧪 Тест воронки для контакту";
      simulate.title="Створює симуляцію в CRM без повідомлень в Instagram";
      const note=document.createElement("p");note.className="fu-muted";
      // crm-test-report-mount-v2: stable report area outside the note observer.
      const testReportHost=document.createElement("div");
      testReportHost.id="crm-campaign-test-report-host";
      testReportHost.style.cssText="display:block;flex-basis:100%;width:100%;margin:12px 0;clear:both";
      note.textContent="Спочатку сформуйте воронку, потім виберіть конкретних контактів і запустіть погодження в Telegram.";

      // crm-multiselect-v1: safe recipient basket and explicit inclusion controls.
      const addMulti=document.createElement("button");
      addMulti.type="button";
      addMulti.textContent="＋ Додати контакт";
      addMulti.style.display="none";
      const multiPanel=document.createElement("section");
      multiPanel.style.cssText="display:none;flex-basis:100%;width:100%;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:12px;box-sizing:border-box";
      const multiCount=document.createElement("strong");
      const multiHint=document.createElement("p");
      multiHint.style.cssText="font-size:13px;color:#475569;margin:8px 0";
      const multiRows=document.createElement("div");
      multiRows.style.cssText="display:grid;gap:8px;margin-top:10px";
      multiPanel.append(multiCount,multiHint,multiRows);
      const multiStore=()=>{
        const id=campaignSelect.value;
        if(!crmCampaignMultiSelections.has(id))crmCampaignMultiSelections.set(id,new Map());
        return crmCampaignMultiSelections.get(id);
      };
      const multiActive=()=>[...multiStore().values()].filter(c=>c.enabled);
      const renderMulti=()=>{
        const store=multiStore(),active=multiActive();
        const cold=active.filter(c=>c.lifecycle==="cold").length;
        const warm=active.filter(c=>c.lifecycle==="warm").length;
        multiCount.textContent="✓ Активних: "+active.length+" · холодних: "+cold+" · теплих: "+warm+" · всього в списку: "+store.size;
        const campaign=data.items.find(c=>c.id===campaignSelect.value);
        const wrong=active.filter(c=>campaign&&campaign.audience!=="all"&&campaign.audience!==c.lifecycle);
        multiHint.textContent=wrong.length
          ?"⚠ "+wrong.length+" контактів не відповідають аудиторії кампанії ("+campaign.audience+"). Для обох баз збережена кампанія має бути з аудиторією all."
          :"Зелена галочка — бере участь. Натисни ще раз — виключений, але залишається у списку. Хрестик — видалити зі списку. Запуск тільки для позначених контактів, після підтвердження.";
        multiRows.replaceChildren();
        if(!store.size){const p=document.createElement("p");p.textContent="Немає вибраних контактів. Знайди контакт і натисни «＋ Додати контакт».";multiRows.append(p);}
        for(const c of store.values()){
          const row=document.createElement("div");
          row.style.cssText="display:flex;align-items:center;gap:10px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:8px;flex-wrap:wrap";
          const check=document.createElement("button");
          check.type="button";check.textContent=c.enabled?"✓":"○";
          check.setAttribute("aria-label",(c.enabled?"Виключити ":"Включити ")+c.label);
          check.style.cssText="width:34px;height:34px;font-size:20px;font-weight:bold;border-radius:8px;cursor:pointer;"+(c.enabled?"background:#16a34a;color:white;border:1px solid #15803d":"background:white;color:#64748b;border:1px solid #94a3b8");
          check.addEventListener("click",()=>{c.enabled=!c.enabled;renderMulti();});
          const name=document.createElement("span");
          name.textContent=c.label;name.style.cssText="flex:1;min-width:160px;"+(c.enabled?"":"opacity:.5");
          const del=document.createElement("button");del.type="button";del.textContent="✕ Видалити";
          del.addEventListener("click",()=>{store.delete(c.value);renderMulti();});
          row.append(check,name,del);multiRows.append(row);
        }
        const chosen=contactOptions.find(c=>c.value===person.value);
        addMulti.disabled=!chosen;
        addMulti.textContent=chosen&&store.has(chosen.value)?"✓ Уже доданий":"＋ Додати контакт";
      };
      addMulti.addEventListener("click",()=>{
        const chosen=contactOptions.find(c=>c.value===person.value);
        if(!chosen)return;
        const store=multiStore();
        if(store.has(chosen.value))store.get(chosen.value).enabled=true;
        else store.set(chosen.value,{...chosen,enabled:true});
        personSearch.value="";filterContacts();renderMulti();
      });
      person.addEventListener("change",renderMulti);
      personSearch.addEventListener("input",renderMulti);

        // crm-campaign-action-report-v1
        const report=document.createElement("section");
        report.id="crm-campaign-action-report";
        report.setAttribute("role","status");
        report.setAttribute("aria-live","polite");
        report.style.cssText="margin:14px 0;padding:16px;border:1px solid #cbd5e1;border-left:4px solid #64748b;border-radius:10px;background:#f8fafc;white-space:normal";

        const reportTitle=document.createElement("strong");
        const reportDetails=document.createElement("p");
        const reportResult=document.createElement("p");
        const reportNext=document.createElement("p");

        reportDetails.style.cssText="margin:8px 0;color:#475569";
        reportResult.style.cssText="margin:8px 0;white-space:pre-wrap";
        reportNext.style.cssText="margin:8px 0 0;font-weight:600";

        report.append(reportTitle,reportDetails,reportResult,reportNext);

        let reportAction="initial";

        const renderReport=()=>{
          const campaign=data.items.find(x=>x.id===campaignSelect.value);
          const contact=target.value==="single"
            ?person.options[person.selectedIndex]?.textContent
            :"Група кампанії";

          const message=note.textContent.trim();
          const error=/помилка|error|failed|http [45]\d\d|не вдалося/i.test(message);

          const info={
            initial:[
              "Очікування дії",
              "Спочатку перевірте вибір кампанії та контакту.",
              "Наступний крок: 👥 Перевірити вибір (без запуску)."
            ],
            preview:[
              "Перевірка вибору",
              "Результат CRM: "+message,
              error
                ?"Виправте помилку та повторіть перевірку."
                :"Наступний крок: 🧪 Тест воронки для контакту."
            ],
            simulate:[
              "Тест воронки",
              "Результат CRM: "+message,
              error
                ?"Перевірте помилку перед продовженням."
                :"Перевірте результат симуляції. Реальне повідомлення не відправлялося цією кнопкою."
            ],
            prepare:[
              "Підготовка реальної відправки",
              "Результат CRM: "+message,
              error
                ?"Підготовка завершилася помилкою. Не підтверджуйте відправлення."
                :"Перевірте створений Outbox і Telegram-підтвердження. Не натискайте підтвердження, доки не перевірите отримувача й текст."
            ]
          };

          const current=info[reportAction]||info.initial;
          reportTitle.textContent=(error?"⚠️ ":"📋 ")+current[0];
          reportDetails.textContent=
            "Кампанія: "+(campaign?.title||"не вибрано")+
            " | Контакт: "+(contact||"не вибрано");
          reportResult.textContent=current[1];
          reportNext.textContent=current[2];
          report.style.borderLeftColor=error?"#dc2626":"#2563eb";
        };

        [
          [preview,"preview"],
          [simulate,"simulate"],
          [prepare,"prepare"]
        ].forEach(([button,action])=>{
          button.addEventListener("click",()=>{
            reportAction=action;
            reportTitle.textContent="⏳ Виконується дія…";
            reportResult.textContent="Очікуємо результат CRM.";
            reportNext.textContent="Не натискайте кнопку повторно.";
          });
        });

        const noteObserver=new MutationObserver(renderReport);
        noteObserver.observe(note,{
          childList:true,
          characterData:true,
          subtree:true
        });

        const attachReport=()=>{
          if(!note.isConnected)return false;
          if(!report.isConnected)note.after(report);
          renderReport();
          return true;
        };

        if(!attachReport()){
          const mountObserver=new MutationObserver(()=>{
            if(attachReport())mountObserver.disconnect();
          });
          mountObserver.observe(document.body,{
            childList:true,
            subtree:true
          });
        }

      const getSelected=()=>data.items.find(x=>x.id===campaignSelect.value);
      const loadContacts=async()=>{
          if(!personSearch.isConnected)person.before(personSearch);
          personSearch.style.display="block";
          contactOptions=[];

        person.replaceChildren();
        const selected=getSelected();
        if(!selected)return;
        const groups=["cold","warm"]; // Show all CRM contacts; campaign audience remains unchanged
        for(const lifecycle of groups){
          const response=await fetch("/api/crm/contacts?lifecycle="+encodeURIComponent(lifecycle),{
            credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("CRM contacts HTTP "+response.status);
          const result=await response.json();
          for(const contact of result.items||[]){
            const option=document.createElement("option");option.value=contact.id;
            option.textContent=(contact.display_name||contact.name||contact.id)+" · "+lifecycle;
            contactOptions.push({
                value:String(option.value),
                label:option.textContent,
                lifecycle
              });
          }
        }
      filterContacts();
        };
      target.addEventListener("change",async()=>{
        person.style.display=target.value==="single"?"":"none";
          personSearch.style.display=target.value==="single"?"block":"none";

        if(target.value==="single")try{await loadContacts()}catch(e){note.textContent=e.message}
      });
      campaignSelect.addEventListener("change",async()=>{
        if(target.value==="single")try{await loadContacts()}catch(e){note.textContent=e.message}
      });
      // crm-multiselect-v1: preserve legacy single/group flows, never batch-send.
      target.addEventListener("change",async()=>{
        const multi=target.value==="multiple";
        person.style.display=target.value==="group"?"none":"";
        personSearch.style.display=target.value==="group"?"none":"block";
        addMulti.style.display=multi?"":"none";
        multiPanel.style.display=multi?"block":"none";
        simulate.disabled=multi;prepare.disabled=multi;
        if(multi){
          note.textContent="Позначте контактів галочками. Після формування воронки їх можна передати на погодження запуску.";
          try{await loadContacts()}catch(e){note.textContent="Помилка контактів: "+e.message;}
        }
        renderMulti();
      });
      campaignSelect.addEventListener("change",async()=>{
        if(target.value==="multiple"){
          try{await loadContacts()}catch(e){note.textContent="Помилка контактів: "+e.message;}
        }
        renderMulti();
      });
      preview.addEventListener("click",async()=>{
        const selected=getSelected();if(!selected)return;
        if(target.value==="multiple"){
          const active=multiActive();
          const cold=active.filter(c=>c.lifecycle==="cold").length;
          const warm=active.filter(c=>c.lifecycle==="warm").length;
          const invalid=active.filter(c=>selected.audience!=="all"&&selected.audience!==c.lifecycle);
          note.textContent=!active.length?"Спочатку додай контакт і познач його зеленою галочкою."
            :"Кампанія «"+selected.title+"»: вибрано "+active.length+" контактів (холодні: "+cold+", теплі: "+warm+"). "+
            (invalid.length?"⚠ "+invalid.length+" поза аудиторією збереженої кампанії "+selected.audience+". Для обох баз потрібна аудиторія all.":"Вибір перевірено.")+
            " Повідомлень відправлено: 0. Пакетний запуск вимкнено.";
          return;
        }
        if(target.value==="single"){
          note.textContent=person.value?
            "Обрано кампанію «"+selected.title+"» та контакт CRM "+person.selectedOptions[0].textContent+". Запуск вимкнено.":
            "Спочатку оберіть контакт CRM.";
          return;
        }
        try{
          const response=await fetch("/api/crm/marketing-wizard/v3/drafts/"+encodeURIComponent(selected.id),{
            credentials:"same-origin",headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("CRM draft HTTP "+response.status);
          const draft=await response.json();
          const previewResponse=await fetch("/api/crm/marketing-wizard/v3/preview",{
            method:"POST",credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1","Content-Type":"application/json"},
            body:JSON.stringify({title:draft.title,product_id:draft.product_id,
              scenario:draft.scenario,audience:draft.audience,goal:draft.goal,
              interest_product_id:draft.interest_product_id,channel:draft.channel})
          });
          if(!previewResponse.ok)throw Error("CRM preview HTTP "+previewResponse.status);
          const info=await previewResponse.json();
          note.textContent="Кампанія: "+selected.title+" · група: "+selected.audience+
            " · збігів у CRM: "+info.audience_count+
            " · лише перегляд, без запуску. "+(info.note||"");
        }catch(e){note.textContent="Помилка попереднього перегляду: "+e.message}
      });
      simulate.addEventListener("click",async()=>{
        const selected=getSelected();
        if(!selected||target.value!=="single"||!person.value){
          note.textContent="Для тесту виберіть окремий контакт CRM.";return;
        }
        simulate.disabled=true;
        try{
          const r=await fetch("/api/crm/marketing-wizard/v3/drafts/"+
            encodeURIComponent(selected.id)+"/test-run",{
              method:"POST",credentials:"same-origin",
              headers:{"X-CRM-Local-Session":"1","Content-Type":"application/json"},
              body:JSON.stringify({contact_id:person.value})
            });
          if(!r.ok)throw Error("HTTP "+r.status+" "+(await r.text()).slice(0,200));
          const result=await r.json();
          note.textContent="🧪 Симуляція створена: "+result.simulation_id+
            " · "+result.steps.length+" кроків · повідомлень відправлено: 0.";
          // crm-test-report-readable-v1: readable step cards, safe text only.
          testReportHost.replaceChildren();
          const details=document.createElement("div");
          details.dataset.crmTestReport="1";
          details.setAttribute("aria-label","Звіт тестування воронки");
          details.style.cssText="margin:14px 0;padding:16px;border:1px solid #cbd5e1;border-radius:12px;background:#fff;color:#172033;font-family:system-ui,-apple-system,sans-serif;font-size:14px;line-height:1.55;max-height:600px;overflow:auto";
          const title=document.createElement("h3");
          title.textContent="🧪 Звіт симуляції воронки";
          title.style.cssText="margin:0 0 10px;color:#0f172a;font-size:18px";
          const summary=document.createElement("p");
          summary.textContent="Кампанія: "+selected.title+" · Контакт: "+person.selectedOptions[0].textContent+" · Кроків: "+result.steps.length+" · Реальних відправлень: 0";
          summary.style.cssText="margin:0 0 12px;color:#334155";
          const copy=document.createElement("button");
          copy.type="button";
          copy.textContent="📋 Скопіювати текст воронки";
          copy.style.cssText="margin:0 0 14px;padding:9px 12px;border:1px solid #94a3b8;border-radius:8px;background:#f8fafc;color:#0f172a;cursor:pointer";
          const exportText=result.steps.map((step,index)=>
            (index+1)+". "+(step.key||"Крок")+" → "+(step.next||"кінець")+
            (step.content?"\n"+step.content:"")).join("\n\n");
          copy.addEventListener("click",async()=>{
            try{
              await navigator.clipboard.writeText(exportText);
              copy.textContent="✓ Скопійовано";
            }catch(error){
              const selection=document.createElement("textarea");
              selection.value=exportText;
              details.append(selection);selection.select();
              copy.textContent="Виділено текст — натисни Cmd+C";
            }
          });
          details.append(title,summary,copy);
          for(const [index,step] of result.steps.entries()){
            const card=document.createElement("article");
            card.style.cssText="padding:13px;margin:0 0 10px;border:1px solid #e2e8f0;border-radius:9px;background:#f8fafc;color:#172033";
            const heading=document.createElement("h4");
            heading.textContent="Крок "+(index+1)+" · "+(step.key||"Без назви");
            heading.style.cssText="margin:0 0 6px;color:#0f172a;font-size:15px;font-weight:700";
            const transition=document.createElement("p");
            transition.textContent="Перехід: "+(step.next||"кінець");
            transition.style.cssText="margin:0 0 8px;color:#475569;font-size:12px";
            const content=document.createElement("div");
            content.textContent=step.content||"Текст повідомлення для цього кроку відсутній.";
            content.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;color:#172033;font-size:14px;line-height:1.65";
            card.append(heading,transition,content);details.append(card);
          }
          testReportHost.append(details);
          if(!testReportHost.isConnected)slot.insertBefore(testReportHost,slot.querySelector("table")||null);
        }catch(e){note.textContent="Помилка тесту: "+e.message}
        finally{simulate.disabled=false}
      });
      prepare.addEventListener("click",async()=>{
        const selected=getSelected();
        if(!selected||target.value!=="single"||!person.value){
          note.textContent="Виберіть одну кампанію та конкретний CRM-контакт.";return;
        }
        try{
          const detail=await fetch("/api/crm/marketing-wizard/v3/drafts/"+
            encodeURIComponent(selected.id),{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!detail.ok)throw Error("Campaign HTTP "+detail.status);
          const campaign=await detail.json();
          const message=String(campaign.blocks?.[3]?.text||"").trim();
          if(!message)throw Error("Перший контакт кампанії порожній");
          const channel=campaign.channel==="all"?
            prompt("Канал доставки: telegram або instagram","telegram"):campaign.channel;
          if(!["telegram","instagram"].includes(channel))return;
          if(!confirm("Підготувати повідомлення для "+person.selectedOptions[0].textContent+
            " через "+channel+"?\n\n"+message.slice(0,1000)))return;
          const operator_id=prompt("Ідентифікатор оператора для аудиту","crm_operator");
          if(!operator_id)return;
          const r=await fetch("/api/crm/marketing-wizard/v3/drafts/"+
            encodeURIComponent(selected.id)+"/prepare-delivery",{
            method:"POST",credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1","Content-Type":"application/json"},
            body:JSON.stringify({contact_id:person.value,operator_id,
              expected_text:message,channel,confirm:true})
          });
          if(!r.ok)throw Error("HTTP "+r.status+" "+(await r.text()).slice(0,300));
          const result=await r.json();
          note.textContent="Telegram outbox: "+result.outbox_id+
            ". Чернетку створено; для реального відправлення потрібне підтвердження в Telegram outbox.";
        }catch(e){note.textContent="Не підготовлено: "+e.message}
      });
      // Campaign-wide launch preflight. Read-only; never sends or changes campaign data.
      const launchCheck=document.createElement("button");
      launchCheck.type="button";
      launchCheck.className="btn";
      launchCheck.textContent="🚦 Перевірити готовність запуску";
      launchCheck.addEventListener("click",async()=>{
        const selected=getSelected();
        if(!selected){note.textContent="Спочатку оберіть збережену кампанію.";return;}
        launchCheck.disabled=true;
        try{
          const url="/api/crm/marketing-wizard/v3/drafts/"+
            encodeURIComponent(selected.id)+"/launch-readiness";
          const response=await fetch(url,{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("HTTP "+response.status);
          const result=await response.json();
          const labels={
            campaign_run_api_requires_instagram_only:"API погодження наразі підтримує лише Instagram",
            initial_message_missing:"відсутній текст першого повідомлення",
            invalid_audience:"некоректна аудиторія",
            mixed_channel_requires_explicit_selection:"потрібно вибрати один канал",
            explicit_draft_to_funnel_mapping_required:"немає підтвердженого зв'язку з виконуваною воронкою",
            verified_platform_recipient_ids_and_consent_required:"не підтверджено ID та згоду отримувачів",
            executable_steps_and_worker_not_verified:"виконувані кроки й воркер не перевірені"
          };
          note.textContent="Кампанія «"+result.title+"»: "+
            (result.ready?"готова до наступної перевірки":"запуск заблоковано")+
            ". "+(result.issues||[]).map(code=>labels[code]||code).join("; ")+
            ". Повідомлень відправлено: 0.";
        }catch(e){note.textContent="Перевірка запуску не вдалася: "+e.message;}
        finally{launchCheck.disabled=false;}
      });
      // Explicit funnel selection. No automatic name-based matching or DB writes.
      const funnelIdInput=document.createElement("input");
      funnelIdInput.type="number";
      funnelIdInput.min="1";
      funnelIdInput.step="1";
      funnelIdInput.placeholder="ID воронки";
      funnelIdInput.setAttribute("aria-label","ID виконуваної воронки");
      funnelIdInput.style.maxWidth="130px";
      const funnelCheck=document.createElement("button");
      funnelCheck.type="button";
      funnelCheck.className="btn";
      funnelCheck.textContent="Зіставити з воронкою";
      funnelCheck.addEventListener("click",async()=>{
        const selected=getSelected();
        const id=funnelIdInput.value.trim();
        if(!selected){note.textContent="Оберіть кампанію.";return;}
        if(!/^[1-9]\d*$/.test(id)){
          note.textContent="Вкажіть числовий ID існуючої воронки.";return;
        }
        funnelCheck.disabled=true;
        try{
          const url="/api/crm/marketing-wizard/v3/drafts/"+
            encodeURIComponent(selected.id)+"/funnel-compatibility/"+encodeURIComponent(id);
          const response=await fetch(url,{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("HTTP "+response.status);
          const result=await response.json();
          const labels={
            campaign_channel_not_supported_by_run_api:"канал кампанії не підтримується API запуску",
            funnel_platform_mismatch:"канал воронки не збігається",
            funnel_steps_missing:"у воронці немає кроків",
            unsupported_funnel_step:"непідтримуваний тип кроку",
            funnel_message_copy_mismatch:"тексти відправлення не збігаються",
            no_matching_static_message_steps:"немає жодного збігу статичних текстів",
            recipient_identity_and_consent_not_verified:"адресати та їхня згода не перевірені",
            telegram_campaign_approval_not_staged:"погодження Telegram ще не створено",
            worker_not_verified:"воркер виконання не перевірений"
          };
          note.textContent="Воронка #"+result.funnel_id+" («"+result.funnel_name+"»): "+
            "збіг кроків "+(result.matching_static_step_orders||[]).join(", ")+
            "; невідповідні кроки "+(result.unmatched_send_step_orders||[]).join(", ")+
            ". "+(result.issues||[]).map(x=>labels[x]||x).join("; ")+
            ". Запуск вимкнено, повідомлень: 0.";
        }catch(e){note.textContent="Зіставлення не виконано: "+e.message;}
        finally{funnelCheck.disabled=false;}
      });
      const bindFunnel=document.createElement("button");
      bindFunnel.type="button";
      bindFunnel.className="btn";
      bindFunnel.textContent="Зберегти прив'язку";
      bindFunnel.addEventListener("click",async()=>{
        const selected=getSelected();
        const id=funnelIdInput.value.trim();
        if(!selected||!/^[1-9]\d*$/.test(id)){
          note.textContent="Оберіть кампанію та введіть ID воронки.";return;
        }
        if(!window.confirm("Зберегти прив'язку кампанії до воронки #"+id+
          "? Це НЕ запускає повідомлення клієнтам."))return;
        bindFunnel.disabled=true;
        try{
          const base="/api/crm/marketing-wizard/v3/drafts/"+encodeURIComponent(selected.id);
          const draftResponse=await fetch(base,{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!draftResponse.ok)throw Error("Campaign HTTP "+draftResponse.status);
          const draft=await draftResponse.json();
          const response=await fetch(base+"/funnel-binding",{
            method:"POST",credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1","Content-Type":"application/json"},
            body:JSON.stringify({funnel_id:Number(id),
              expected_updated_at:draft.updated_at,confirm:true})
          });
          if(!response.ok)throw Error("Binding HTTP "+response.status+" "+
            (await response.text()).slice(0,180));
          const result=await response.json();
          note.textContent="Кампанію прив'язано до воронки #"+result.funnel_id+
            " для перевірки. Погодження та розсилка НЕ запущені.";
        }catch(e){note.textContent="Прив'язку не збережено: "+e.message;}
        finally{bindFunnel.disabled=false;}
      });
      // CRM GENERATED FUNNEL V1: no manual binding to unrelated funnels.
      const executionChannel=document.createElement("select");
      executionChannel.setAttribute("aria-label","Канал виконання кампанії");
      for(const channel of ["instagram","telegram"]){
        const option=document.createElement("option");
        option.value=channel;option.textContent=channel==="instagram"?"Instagram":"Telegram";
        executionChannel.append(option);
      }
      const delayLabel=document.createElement("label");
      delayLabel.textContent="Пауза між повідомленнями, годин: ";
      const delayHours=document.createElement("input");
      delayHours.type="number";delayHours.min="0";delayHours.max="720";
      delayHours.step="1";delayHours.value="24";delayHours.style.maxWidth="90px";
      delayLabel.append(delayHours);
      const delayMinutesLabel=document.createElement("label");
      delayMinutesLabel.textContent="Хвилин: ";
      const delayMinutes=document.createElement("select");
      delayMinutes.setAttribute("aria-label","Додаткові хвилини паузи");
      for(const minutes of [0,1,3,5,10,15,30,45]){
        const option=document.createElement("option");
        option.value=String(minutes);
        option.textContent=minutes===3?"3 хв (тест)":String(minutes);
        delayMinutes.append(option);
      }
      delayMinutesLabel.append(delayMinutes);
      const quickThreeMinutes=document.createElement("button");
      quickThreeMinutes.type="button";quickThreeMinutes.className="btn";
      quickThreeMinutes.textContent="⏱ Тест: 3 хв";
      quickThreeMinutes.addEventListener("click",()=>{
        delayHours.value="0";delayMinutes.value="3";
        note.textContent="Тестова пауза 3 хвилини. Натисни «Сформувати воронку», щоб зберегти її.";
      });
      const generateFunnel=document.createElement("button");
      generateFunnel.type="button";generateFunnel.className="btn";
      generateFunnel.textContent="⚙️ Сформувати воронку";
      const viewFunnel=document.createElement("button");
      viewFunnel.type="button";viewFunnel.className="btn";
      viewFunnel.textContent="🧭 Переглянути кроки воронки";
      const generatedFunnelView=document.createElement("section");
      generatedFunnelView.style.cssText="display:block;width:100%;flex-basis:100%;margin-top:10px;padding:12px;border:1px solid #cbd5e1;border-radius:10px;background:#fff";
      generatedFunnelView.textContent="Сформована воронка ще не вибрана.";
      const stageFunnel=document.createElement("button");
      stageFunnel.type="button";stageFunnel.className="btn";
      stageFunnel.textContent="🚀 Запустити для вибраних контактів";
      const refreshAllowedChannel=()=>{
        const chosen=getSelected();
        if(!chosen)return;
        const allowed=chosen.channel||"all";
        for(const option of executionChannel.options){
          option.disabled=allowed!=="all"&&option.value!==allowed;
        }
        executionChannel.value=allowed==="all"?"telegram":allowed;
      };
      campaignSelect.addEventListener("change",refreshAllowedChannel);
      refreshAllowedChannel();
      const campaignBase=()=>"/api/crm/marketing-wizard/v3/drafts/"+
        encodeURIComponent(getSelected()?.id||"");
      const writeHeaders={"X-CRM-Local-Session":"1","Content-Type":"application/json"};
      const jsonPost=async(url,payload)=>{
        const response=await fetch(url,{method:"POST",credentials:"same-origin",
          headers:writeHeaders,body:JSON.stringify(payload)});
        if(!response.ok)throw Error("HTTP "+response.status+" "+(await response.text()).slice(0,220));
        return response.json();
      };
      viewFunnel.addEventListener("click",async()=>{
        const chosen=getSelected();if(!chosen)return;
        viewFunnel.disabled=true;
        try{
          const url=campaignBase()+"/generated-funnels";
          const response=await fetch(url,{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("HTTP "+response.status);
          const json=await response.json();
          const item=(json.items||[]).find(x=>x.channel===executionChannel.value);
          if(!item){generatedFunnelView.textContent="Спочатку сформуйте воронку для цього каналу.";return;}
          const detail=await fetch("/api/funnels/"+item.funnel_id,{credentials:"same-origin"});
          if(!detail.ok)throw Error("Funnel HTTP "+detail.status);
          const responseBody=await detail.json();
          const funnel=responseBody.item;
          if(!funnel)throw Error("Воронка не знайдена");
          generatedFunnelView.replaceChildren();
          const heading=document.createElement("strong");
          heading.textContent="Воронка #"+item.funnel_id+" · "+funnel.status+
            " · "+(funnel.steps||[]).length+" кроків";
          generatedFunnelView.append(heading);
          const editorial=funnel.config?.editorial_publication_plan;
          if(editorial){
            const notice=document.createElement("div");
            notice.style.cssText="padding:10px;margin-top:8px;border:1px solid #e2e8f0;border-radius:8px;white-space:pre-wrap";
            notice.textContent="📋 Контент-план (НЕ відправляється клієнтам):\n"+editorial;
            generatedFunnelView.append(notice);
          }
          const publicationTasks=funnel.config?.publication_tasks||[];
          if(publicationTasks.length){
            const title=document.createElement("strong");
            title.textContent="🗓️ Чернетки публікацій для ручного погодження ("+
              publicationTasks.length+")";
            generatedFunnelView.append(title);
            for(const task of publicationTasks){
              const card=document.createElement("div");
              card.style.cssText="padding:10px;margin-top:8px;border:1px solid #e2e8f0;border-radius:8px;background:#fff;white-space:pre-wrap";
              const header=document.createElement("strong");
              header.textContent="День "+task.day+" · "+task.format+
                " · Чернетка (не заплановано)";
              const body=document.createElement("div");
              body.textContent=String(task.text||"").replace(/\\\\n/g,"\\n");
              card.append(header,body);
              generatedFunnelView.append(card);
            }
          }
          for(const step of funnel.steps||[]){
            const row=document.createElement("div");
            row.style.cssText="padding:10px;margin-top:8px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;white-space:pre-wrap";
            row.textContent=step.step_order+". "+step.step_name+
              " ["+step.step_type+"]\n"+
              (step.config?.text||("Пауза "+(step.config?.delay_seconds||0)+" секунд"));
            generatedFunnelView.append(row);
          }
        }catch(e){generatedFunnelView.textContent="Не вдалося переглянути: "+e.message;}
        finally{viewFunnel.disabled=false;}
      });
      generateFunnel.addEventListener("click",async()=>{
        const chosen=getSelected();
        if(!chosen)return;
        const hours=Number(delayHours.value);
        const minutes=Number(delayMinutes.value);
        if(!Number.isInteger(hours)||hours<0||hours>720||
           !Number.isInteger(minutes)||minutes<0||minutes>=60||
           hours*3600+minutes*60>30*86400){
          note.textContent="Вкажіть паузу до 30 днів.";return;
        }
        generateFunnel.disabled=true;
        try{
          const result=await jsonPost(campaignBase()+"/generate-funnel",{
            channel:executionChannel.value,delay_seconds:hours*3600+minutes*60
          });
          note.textContent="✓ Окрема воронка #"+result.funnel_id+
            " · кроків: "+result.steps+" · канал: "+result.channel+
            ". Воронку сформовано. Одержувачів ще не додано; повідомлень не відправлено.";
        }catch(e){note.textContent="Не вдалося сформувати воронку: "+e.message;}
        finally{generateFunnel.disabled=false;}
      });
      stageFunnel.addEventListener("click",async()=>{
        const chosen=getSelected();
        if(!chosen)return;
        let ids=[];
        if(target.value==="single"&&person.value)ids=[person.value];
        else if(target.value==="multiple")ids=multiActive().map(c=>c.value);
        else{
          note.textContent="Вибери конкретний контакт або декілька контактів із галочками. Автоматичний вибір усієї бази вимкнено.";
          return;
        }
        if(!ids.length){note.textContent="Не обрано жодного контакту.";return;}
        if(!window.confirm("Передати на погодження кампанію «"+chosen.title+
          "» для "+ids.length+" вибраних контактів через "+
          executionChannel.value+"? Розсилка почнеться лише після твого підтвердження в Telegram і перевірки доступності доставки."))return;
        stageFunnel.disabled=true;
        try{
          const response=await fetch(campaignBase(),{credentials:"same-origin",
            headers:{"X-CRM-Local-Session":"1"},cache:"no-store"});
          if(!response.ok)throw Error("Campaign HTTP "+response.status);
          const detail=await response.json();
          const result=await jsonPost(campaignBase()+"/stage-funnel",{
            channel:executionChannel.value,contact_ids:ids,
            expected_updated_at:detail.updated_at,confirm:true
          });
          note.textContent="✓ Запуск #"+result.run_id+
            " створено для "+result.recipients+" контактів. Статус: "+result.status+
            ". Підтверди кампанію в Telegram. Клієнтам поки нічого не відправлено.";
        }catch(e){note.textContent="Запуск не створено: "+e.message;}
        finally{stageFunnel.disabled=false;}
      });
      if(data.items.length){
        chooser.append("Кампанія:",campaignSelect,"Кому:",target,person,addMulti,multiPanel,"Канал:",executionChannel,delayLabel,delayMinutesLabel,quickThreeMinutes,generateFunnel,viewFunnel,stageFunnel,generatedFunnelView,preview,prepare,simulate);
        slot.append(chooser,note,testReportHost);
        if(window.crmCampaignPendingContactId){
          const contactId=window.crmCampaignPendingContactId;
          window.crmCampaignPendingContactId=null;
          target.value="single";person.style.display="";
          try{
            await loadContacts();
            person.value=contactId;
            note.textContent=person.value===contactId?
              "Обрано контакт CRM. Перевірте кампанію та натисніть «Перевірити вибір». Запуск вимкнено.":
              "Контакт не входить до аудиторії цієї кампанії. Оберіть відповідну кампанію.";
          }catch(e){note.textContent="Помилка завантаження контакту: "+e.message}
        }
      }
      const table=document.createElement("table");
      table.className="fu-table";
      const thead=document.createElement("thead");
      const header=document.createElement("tr");
      ["Назва","Продукт","Сценарій","Аудиторія","Статус","Дії"].forEach(label=>{
        const th=document.createElement("th");th.textContent=label;header.append(th);
      });
      thead.append(header);table.append(thead);
      const tbody=document.createElement("tbody");
      for(const item of data.items){
        const tr=document.createElement("tr");
        for(const key of ["title","product_id","scenario","audience","status"]){
          const td=document.createElement("td");
          td.textContent=String(item[key]??"—");tr.append(td);
        }
        const td=document.createElement("td");
        const button=document.createElement("button");
        button.type="button";button.textContent="✏️ Редактор";
        button.addEventListener("click",async()=>{
          button.disabled=true;
          const label=button.textContent;
          button.textContent="⏳ Відкриваю…";
          try{
            if(typeof window.crmCampaignV3OpenEditor!=="function")
              throw Error("Модуль редактора V3 не завантажений");
            await window.crmCampaignV3OpenEditor(item.id);
          }catch(error){
            status.textContent="Помилка редактора: "+error.message;
            console.error("CRM V3 editor",error);
          }finally{
            button.disabled=false;button.textContent=label;
          }
        });
        td.append(button);
        const remove=document.createElement("button");
        remove.type="button";remove.textContent="🗑️ Видалити";
        remove.style.cssText="margin-left:8px;color:#b91c1c";
        remove.addEventListener("click",async()=>{
          if(item.status!=="draft"){status.textContent="Видаляти можна лише чернетки.";return;}
          if(!confirm("Безповоротно видалити кампанію «"+item.title+"»?"))return;
          remove.disabled=true;
          try{
            const response=await fetch("/api/crm/marketing-wizard/v3/drafts/"+encodeURIComponent(item.id),{
              method:"DELETE",credentials:"same-origin",
              headers:{"X-CRM-Local-Session":"1"}
            });
            if(!response.ok)throw Error("HTTP "+response.status+" "+(await response.text()).slice(0,150));
            await loadCampaignRegistryV3();
          }catch(error){status.textContent="Помилка видалення: "+error.message;remove.disabled=false}
        });
        td.append(remove);tr.append(td);tbody.append(tr);
      }
      table.append(tbody);slot.append(table);
    }catch(error){
      if(slot.isConnected)status.textContent="Не вдалося завантажити кампанії: "+error.message;
      console.error("CRM campaign registry V3",error);
    }
  }

  function listHtml(){
    return `
      <div class="fu-card">
        <h4>⚙️ Технічні воронки (legacy)</h4>
        <p class="fu-muted">Це налаштування runtime, а не AI-кампанії. Не запускайте їх без перевірки.</p>
        <table class="fu-table">
          <thead>
            <tr>
              <th>Статус</th>
              <th>Назва</th>
              <th>funnel_key</th>
              <th>Тригери</th>
              <th>Дія</th>
            </tr>
          </thead>
          <tbody>
            ${state.funnels.map(f => `
              <tr>
                <td><span class="fu-pill ${Number(f.active) ? "fu-on" : "fu-off"}">${Number(f.active) ? "active" : "inactive"}</span></td>
                <td><b>${esc(f.funnel_name || "")}</b></td>
                <td><code>${esc(f.funnel_key || "")}</code></td>
                <td>${esc((f.trigger_keywords || "").slice(0,120))}</td>
                <td>
                  <button data-edit="${esc(f.funnel_key)}">Редагувати</button>
                  <button data-steps="${esc(f.funnel_key)}">Кроки</button>
                  <button data-toggle="${esc(f.funnel_key)}" data-active="${Number(f.active) ? 0 : 1}">
                    ${Number(f.active) ? "Деактивувати" : "Активувати"}
                  </button>
                </td>
              </tr>
            `).join("") || `<tr><td colspan="5" class="fu-muted">Ще немає створених воронок.</td></tr>`}
          </tbody>
        </table>
      </div>
    `;
  }

  function editorHtml(){
    const f = state.current || {};
    return `
      <div class="fu-card">
        <h4>${f.funnel_key ? "Редагувати воронку" : "Створити нову воронку з нуля"}</h4>

        <div class="fu-grid3">
          <label>funnel_key<input id="fu-key" value="${esc(f.funnel_key || "")}" placeholder="naprklad_bv_intro"></label>
          <label>Назва<input id="fu-name" value="${esc(f.funnel_name || "")}" placeholder="Назва воронки"></label>
          <label>Активна<select id="fu-active"><option value="1" ${String(f.active ?? 1)==="1"?"selected":""}>1</option><option value="0" ${String(f.active)==="0"?"selected":""}>0</option></select></label>
        </div>

        <div class="fu-grid3">
          <label>Пріоритет<input id="fu-priority" value="${esc(f.priority || 100)}"></label>
          <label>Платформа<input id="fu-source" value="${esc(f.source_platform || "instagram")}"></label>
          <label>Telegram bot username<input id="fu-bot" value="${esc(f.telegram_bot_username || "")}" placeholder="без @"></label>
        </div>

        <label>Trigger keywords<textarea id="fu-triggers" placeholder="слова, які запускають воронку">${esc(f.trigger_keywords || "")}</textarea></label>
        <label>Content keywords<textarea id="fu-content-keywords">${esc(f.content_keywords || "")}</textarea></label>

        <div class="fu-grid">
          <label>Telegram channel URL<input id="fu-channel" value="${esc(f.telegram_channel_url || "")}"></label>
          <label>Next funnel key<input id="fu-next" value="${esc(f.next_funnel_key || "")}"></label>
        </div>

        <label>DM template <span class="fu-muted">{{funnel_name}}, {{telegram_deeplink}}, {{source_user_id}}, {{source_message}}</span>
          <textarea id="fu-dm">${esc(f.dm_template || "")}</textarea>
        </label>

        <label>Intro text<textarea id="fu-intro">${esc(f.intro_text || "")}</textarea></label>
        <label>Notes<textarea id="fu-notes">${esc(f.notes || "")}</textarea></label>

        <div class="fu-row">
          <button class="primary" id="fu-save">💾 Зберегти</button>
          <button id="fu-cancel">Назад</button>
        </div>
      </div>
    `;
  }

  function stepsHtml(){
    const f = state.current || {};
    return `
      <div class="fu-card">
        <h4>Кроки: ${esc(f.funnel_name || f.funnel_key || "")}</h4>
        <div class="fu-muted">Кроки зберігаються окремо в БД і редагуються після створення воронки.</div>

        ${state.steps.map(st => `
          <div class="fu-card">
            <div class="fu-row">
              <b>${esc(st.step_order)}. ${esc(st.step_key)}</b>
              <span class="fu-pill">${esc(st.trigger_stage)} → ${esc(st.next_stage)}</span>
              <button data-edit-step="${esc(st.step_key)}">Редагувати</button>
              <button class="danger" data-delete-step="${esc(st.step_key)}">Видалити</button>
            </div>
            <div>${esc((st.message_text || "").slice(0,240))}</div>
            <div class="fu-muted">${esc(st.button_text || "")} ${st.button_url ? "→ " + esc(st.button_url) : ""}</div>
          </div>
        `).join("") || `<div class="fu-muted">Кроків ще немає.</div>`}

        <div class="fu-card">
          <h4>Додати / оновити крок</h4>
          <div class="fu-grid3">
            <label>step_key<input id="st-key" placeholder="intro"></label>
            <label>Порядок<input id="st-order" value="${state.steps.length + 1}"></label>
            <label>Активний<select id="st-active"><option value="1">1</option><option value="0">0</option></select></label>
            <label>Тип кроку<select id="st-type">
              <option value="send_message">send_message</option>
              <option value="send_free_gift">send_free_gift</option>
              <option value="send_ai_message">send_ai_message</option>
              <option value="wait_delay">wait_delay</option>
            </select></label>
          </div>
          <div class="fu-grid">
            <label>trigger_stage<input id="st-trigger" placeholder="tg_started"></label>
            <label>next_stage<input id="st-next" placeholder="intro_sent"></label>
          </div>
          <label>message_text<textarea id="st-message"></textarea></label>
          <div class="fu-grid">
            <label>button_text<input id="st-button"></label>
            <label>button_url<input id="st-url"></label>
          </div>
          <label>delay_minutes<input id="st-delay" value="0"></label>
          <div class="fu-row">
            <button class="primary" id="st-save">💾 Зберегти крок</button>
            <button id="st-back">Назад</button>
          </div>
        </div>
      </div>
    `;
  }

  function leadUserId(l){
    return String(l.source_user_id || l.external_user_id || "").trim();
  }

  function latestSessionForLead(l){
    const uid = leadUserId(l);
    if (!uid) return null;

    return (state.sessions || [])
      .filter(s => String(s.source_user_id || "") === uid)
      .sort((a,b) => Number(b.id || 0) - Number(a.id || 0))[0] || null;
  }

  function leadMatchedFunnelKey(l){
    return String(
      l.matched_funnel_key ||
      l.matched_plan_key ||
      ""
    ).trim();
  }

  function leadActiveFunnelKey(l){
    const sess = latestSessionForLead(l);
    return String((sess && sess.funnel_key) || "").trim();
  }

  function leadsHtml(){
    return `
      <div class="fu-card">
        <h4>👥 Єдині контакти CRM</h4>
        <p class="fu-muted">Джерело: /api/crm/contacts. Старі Instagram-ліди не імпортуються автоматично. Запуск повідомлень вимкнено.</p>
        ${state.crmContactsError?`<p role="alert">Помилка CRM: ${esc(state.crmContactsError)}</p>`:""}
        <table class="fu-table">
          <thead><tr><th>Контакт</th><th>CRM ID</th><th>Група</th><th>Вибір кампанії</th></tr></thead>
          <tbody>${state.crmContacts.map(c=>`
            <tr><td>${esc(c.display_name||c.name||"—")}</td><td><code>${esc(c.id)}</code></td>
            <td>${esc(c.lifecycle)}</td>
            <td><button data-crm-contact="${esc(c.id)}">Обрати для кампанії</button></td></tr>
          `).join("")||'<tr><td colspan="4">Контактів немає або CRM недоступна.</td></tr>'}</tbody>
        </table>
      </div>
    `;
  }

  function sessionsHtml(){
    return `
      <div class="fu-card">
        <h4>Sessions</h4>
        <table class="fu-table">
          <thead><tr><th>ID</th><th>Воронка</th><th>User</th><th>Status</th><th>DM</th></tr></thead>
          <tbody>
            ${state.sessions.map(s => `
              <tr>
                <td>${esc(s.id)}</td>
                <td>${esc(s.funnel_key)}<br><span class="fu-muted">${esc(s.funnel_name)}</span></td>
                <td>${esc(s.source_user_id)}</td>
                <td>${esc(s.status)}<br><span class="fu-muted">${esc(s.stage)}</span></td>
                <td><button data-copy="${esc(s.dm_text || "")}">Copy DM</button><br><span class="fu-muted">${esc(s.telegram_deeplink || "")}</span></td>
              </tr>
            `).join("") || `<tr><td colspan="5" class="fu-muted">Sessions ще немає.</td></tr>`}
          </tbody>
        </table>
      </div>
    `;
  }

  function backupHtml(){ return ""; }

  async function exportBackup(){
    return show({ok:true, skipped:true, reason:"backup_ui_disabled"});
  }

  async function downloadBackup(){
    return show({ok:true, skipped:true, reason:"backup_download_disabled"});
  }

  async function snapshotBackup(reason){
    return show({ok:true, skipped:true, reason:"telegram_snapshot_disabled"});
  }

  async function autoSnapshotBackup(reason){
    return {ok:true, skipped:true, reason:"auto_backup_disabled"};
  }

  async function importBackup(){
    return show({ok:true, skipped:true, reason:"manual_import_disabled"});
  }

  async function saveConfig(){
    const payload = {
      funnel_key: val("fu-key"),
      funnel_name: val("fu-name"),
      active: Number(val("fu-active") || 1),
      priority: Number(val("fu-priority") || 100),
      source_platform: val("fu-source") || "instagram",
      telegram_bot_username: val("fu-bot"),
      trigger_keywords: val("fu-triggers"),
      content_keywords: val("fu-content-keywords"),
      telegram_channel_url: val("fu-channel"),
      next_funnel_key: val("fu-next"),
      dm_template: val("fu-dm"),
      intro_text: val("fu-intro"),
      notes: val("fu-notes")
    };
    const res = await api("/api/funnels/configs/upsert", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
    });
    show(res);

    if (res && res.ok) {
      await autoBackupFunnels("after_save_config");
    }

    state.view = "list";
    state.current = null;
    await render();
  }

  async function toggleFunnel(key, active){
    const one = await api(`/api/funnels/configs/by-key/${encodeURIComponent(key)}`);
    const f = one.item || {};
    f.active = Number(active);
    const res = await api("/api/funnels/configs/upsert", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(f)
    });
    show(res);
    await autoBackupFunnels("after_toggle_funnel");
    await render();
  }

  async function saveStep(){
    const key = state.selectedKey;
    const payload = {
      funnel_key: key,
      step_key: val("st-key"),
      step_order: Number(val("st-order") || 100),
      active: Number(val("st-active") || 1),
      trigger_stage: val("st-trigger"),
      next_stage: val("st-next"),
      message_text: val("st-message"),
      button_text: val("st-button"),
      button_url: val("st-url"),
      delay_minutes: Number(val("st-delay") || 0),
      settings_json: JSON.stringify({step_type: val("st-type") || "send_message"})
    };
    const res = await api(`/api/funnels/steps/upsert`, {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
    });
    show(res);
    await autoBackupFunnels("after_save_step");
    await loadOne(key);
    await render();
  }

  function bind(){
    const close = document.getElementById("fu-close");
    if (close) close.onclick = () => {
      const r = root();
      if (r.id === ROOT_ID) r.innerHTML = "";
      else r.remove();
    };

    const newFunnel=document.getElementById("fu-new");
    if(newFunnel)newFunnel.onclick = async () => {
      state.view = "edit";
      state.current = {};
      await render();
    };

    document.getElementById("fu-campaigns").onclick=async()=>{state.view="campaigns";await render()};

    document.getElementById("fu-leads").onclick = async () => { state.view = "leads"; await render(); };
    const sessionsButton=document.getElementById("fu-sessions");
    if(sessionsButton)sessionsButton.onclick = async () => { state.view = "sessions"; await render(); };
    document.querySelectorAll("[data-crm-contact]").forEach(button=>{
      button.onclick=async()=>{
        window.crmCampaignPendingContactId=button.getAttribute("data-crm-contact");
        state.view="campaigns";await render();
      };
    });
    const pullRenderBackupBtn = document.getElementById("fu-pull-render-backup");
    if (pullRenderBackupBtn) pullRenderBackupBtn.onclick = async () => {
      pullRenderBackupBtn.disabled = true;
      const oldText = pullRenderBackupBtn.textContent;
      pullRenderBackupBtn.textContent = "⏳ Зберігаю backup...";

      try {
        const res = await api("/api/funnels/restore/save_render_to_local", {
          method:"POST",
          headers:{"Content-Type":"application/json"},
          body:JSON.stringify({reason:"manual_frontend_pull_render_to_local"})
        });

        show(res);
        pullRenderBackupBtn.textContent = res && res.ok ? "✅ Backup збережено" : "❌ Помилка backup";
      } catch(e) {
        show({ok:false, error:String(e)});
        pullRenderBackupBtn.textContent = "❌ Помилка backup";
      } finally {
        setTimeout(() => {
          pullRenderBackupBtn.disabled = false;
          pullRenderBackupBtn.textContent = oldText;
        }, 2500);
      }
    };

    const statusButton=document.getElementById("fu-status");
    if(statusButton)statusButton.onclick = async () => show(await api("/api/funnels/runtime/status"));
    var ingestLeadsBtn = document.getElementById("fu-ingest-leads");
    if (ingestLeadsBtn) ingestLeadsBtn.onclick = async () => {
      const res = await api("/api/funnels/leads/ingest", {
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({limit:1000})
      });
      show(res);
      await render();
    };

    document.querySelectorAll("[data-edit]").forEach(b => {
      b.onclick = async () => {
        await loadOne(b.getAttribute("data-edit"));
        state.view = "edit";
        await render();
      };
    });

    document.querySelectorAll("[data-steps]").forEach(b => {
      b.onclick = async () => {
        await loadOne(b.getAttribute("data-steps"));
        state.view = "steps";
        await render();
      };
    });

    document.querySelectorAll("[data-toggle]").forEach(b => {
      b.onclick = async () => toggleFunnel(b.getAttribute("data-toggle"), b.getAttribute("data-active"));
    });

    const save = document.getElementById("fu-save");
    if (save) save.onclick = saveConfig;

    const cancel = document.getElementById("fu-cancel");
    if (cancel) cancel.onclick = async () => { state.view = "list"; await render(); };

    const stBack = document.getElementById("st-back");
    if (stBack) stBack.onclick = async () => { state.view = "list"; await render(); };

    const stSave = document.getElementById("st-save");
    if (stSave) stSave.onclick = saveStep;

    document.querySelectorAll("[data-edit-step]").forEach(b => {
      b.onclick = () => {
        const stepKey = b.getAttribute("data-edit-step");
        if (window.openFunnelStepEditor) {
          window.openFunnelStepEditor(state.selectedKey, stepKey);
          return;
        }
        alert("funnel-steps-editor.js не підключений");
      };
    });

    document.querySelectorAll("[data-delete-step]").forEach(b => {
      b.onclick = async () => {
        const step_key = b.getAttribute("data-delete-step");
        const res = await api(`/api/funnels/configs/${encodeURIComponent(state.selectedKey)}/steps/delete`, {
          method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({step_key})
        });
        show(res);
        await loadOne(state.selectedKey);
        await render();
      };
    });

    document.querySelectorAll("[data-start-lead]").forEach(b => {
      b.onclick = async () => {
        const user = b.getAttribute("data-start-lead");
        const select = document.querySelector(`[data-funnel-select="${CSS.escape(user)}"]`);
        const statusEl = document.querySelector(`[data-start-status="${CSS.escape(user)}"]`);
        const funnel_key = select?.value || "";

        const oldText = b.innerHTML;
        b.classList.add("fu-apply-loading");
        b.innerHTML = `<span class="fu-spinner"></span> Застосовується...`;
        if (statusEl) statusEl.textContent = "Створюю session і застосовую воронку...";

        try {
          const res = await api("/api/funnels/runtime/manual-start", {
            method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify({
              funnel_key,
              source_platform:"instagram",
              source_user_id:user,
              source_username:b.getAttribute("data-lead-user") || "",
              source_message:b.getAttribute("data-lead-text") || "",
              mode:"send"
            })
          });

          show(res);

          if (res && res.ok) {
            if (statusEl) statusEl.textContent = `✅ Застосовано: ${funnel_key}`;
            await autoBackupFunnels("after_manual_start_lead");

            const leads = await api("/api/funnels/leads/list_safe?limit=100");
            state.leads = leads.items || [];

            const sessions = await api("/api/funnels/runtime/sessions?limit=50");
            state.sessions = sessions.items || [];

            state.view = "leads";
            await render();
          } else {
            if (statusEl) statusEl.textContent = `❌ Помилка: ${(res && (res.error || res.status)) || "unknown"}`;
            b.innerHTML = oldText;
            b.classList.remove("fu-apply-loading");
          }
        } catch(e) {
          if (statusEl) statusEl.textContent = "❌ " + String(e);
          b.innerHTML = oldText;
          b.classList.remove("fu-apply-loading");
        }
      };
    });

    document.querySelectorAll("[data-copy]").forEach(b => {
      b.onclick = async () => {
        const text = b.getAttribute("data-copy") || "";
        try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; }
        catch(e){ show({ok:false, error:"clipboard_failed", text}); }
      };
    });
  }

  function boot(){
    css();
    window.renderFunnelsNativeTab = render;
    const nativeRoot = document.getElementById(ROOT_ID);
    if (nativeRoot) return;

    if (!document.getElementById("funnels-floating-btn")) {
      const btn = document.createElement("button");
      btn.id = "funnels-floating-btn";
      btn.textContent = "Funnels";
      btn.style.cssText = "position:fixed;right:18px;bottom:82px;z-index:99999;border:0;border-radius:999px;padding:12px 16px;background:#111;color:#fff;box-shadow:0 10px 30px rgba(0,0,0,.22);cursor:pointer;font-weight:800";
      btn.onclick = render;
      document.body.appendChild(btn);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
