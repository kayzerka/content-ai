(function () {
  const API = "/api/courses";

  let courses = [];
  let currentCourseKey = null;
  let currentCourse = null;
  let currentLessonNo = 1;
  let currentPartNo = 1; // LESSON_PARTS_FRONTEND_V1

  function el(id) {
    return document.getElementById(id);
  }

  function safeText(v) {
    return v == null ? "" : String(v);
  }

  async function apiGet(url) {
    const r = await fetch(url);
    const j = await r.json();
    if (!r.ok || j.ok === false) throw new Error(j.detail || j.error || "API error");
    return j;
  }

  async function apiPost(url, data) {
    const r = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(data || {})
    });
    const j = await r.json();
    if (!r.ok || j.ok === false) throw new Error(j.detail || j.error || "API error");
    return j;
  }

  function showStatus(msg, isError=false) {
    const box = el("courses-status");
    if (!box) return;
    box.textContent = msg || "";
    box.style.color = isError ? "#b91c1c" : "#166534";
  }

  async function loadCourses() {
    try {
      const data = await apiGet(API);
      courses = data.courses || [];
      renderCourseList();
      showStatus("Курси завантажено");
    } catch (e) {
      showStatus("Помилка завантаження курсів: " + e.message, true);
    }
  }

  function renderCourseList() {
    const list = el("courses-list");
    if (!list) return;

    if (!courses.length) {
      list.innerHTML = `<div class="muted">Курсів ще немає</div>`;
      return;
    }

    list.innerHTML = courses.map(c => `
      <button class="course-item ${c.course_key === currentCourseKey ? "active" : ""}"
              data-course-key="${c.course_key}">
        <b>${safeText(c.title)}</b>
        <span>${safeText(c.status || "draft")} · уроків: ${c.lessons_count || 0}</span>
      </button>
    `).join("");

    list.querySelectorAll("[data-course-key]").forEach(btn => {
      btn.addEventListener("click", () => openCourse(btn.dataset.courseKey));
    });
  }

  async function createCourse() {
    const title = prompt("Назва курсу?");
    if (!title) return;

    try {
      const data = await apiPost(API + "/create", {
        title,
        description: "",
        telegram_chat_id: "",
        telegram_channel_url: "",
        ai_system_prompt: "Пиши українською, структурно, глибоко, але зрозуміло.",
        methodology_context: ""
      });
      currentCourseKey = data.course_key;
      await loadCourses();
      await openCourse(currentCourseKey);
      showStatus("Курс створено");
    } catch (e) {
      showStatus("Помилка створення курсу: " + e.message, true);
    }
  }



  // COURSE_DELETE_LESSON_V1
  function installLessonDeleteButtons() {
    const tabs = document.getElementById('lessons-tabs');
    if (!tabs) return;
    tabs.querySelectorAll('[data-lesson-no]').forEach(tab => {
      if (tab.dataset.deleteUiInstalled === '1') return;
      tab.dataset.deleteUiInstalled = '1';
      const no = Number(tab.dataset.lessonNo);
      if (!Number.isInteger(no) || no < 1) return;
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;align-items:center;gap:8px;width:100%;margin-bottom:6px;';
      tab.parentNode.insertBefore(row, tab);
      row.appendChild(tab);
      tab.style.flex = '1';
      tab.style.minWidth = '0';
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '🗑️';
      del.title = 'Видалити урок ' + no;
      del.setAttribute('aria-label', 'Видалити урок ' + no);
      del.style.cssText = 'flex:0 0 34px;width:34px;height:34px;padding:0;border:1px solid #fecaca;border-radius:8px;background:#fff5f5;cursor:pointer;font-size:15px;';
      del.addEventListener('click', async ev => {
        ev.preventDefault();
        ev.stopPropagation();
        if (!confirm('Видалити урок ' + no + ' разом з усіма його постами та матеріалами з конструктора?\n\nПовідомлення Telegram та файли Google Drive залишаться.')) return;
        del.disabled = true;
        try {
          await apiPost(API + '/lesson/delete', {course_key: currentCourseKey, lesson_no: no});
          await openCourse(currentCourseKey);
          showStatus('✅ Урок ' + no + ' видалено. Резервна копія збережена.');
        } catch (e) {
          del.disabled = false;
          showStatus('❌ Не вдалося видалити урок: ' + e.message, true);
          alert('Помилка видалення: ' + e.message);
        }
      });
      // LESSON_TITLES_EDITOR_V1
      const editTitle = document.createElement('button');
      editTitle.type = 'button';
      editTitle.textContent = '✏️';
      editTitle.title = 'Редагувати назву уроку ' + no;
      editTitle.setAttribute('aria-label', 'Редагувати назву уроку ' + no);
      editTitle.style.cssText = 'flex:0 0 34px;width:34px;height:34px;padding:0;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;cursor:pointer;font-size:15px;';
      editTitle.addEventListener('click', async ev => {
        ev.preventDefault(); ev.stopPropagation();
        const lesson = (currentCourse?.lessons || []).find(x => Number(x.lesson_no) === no);
        const current = (lesson?.title || '').trim();
        const proposed = prompt('Назва уроку ' + no + ':', current === 'Урок ' + no ? '' : current);
        if (proposed === null) return;
        const title = proposed.trim();
        if (!title || title.length > 180) { alert('Введіть назву до 180 символів.'); return; }
        editTitle.disabled = true;
        try {
          await apiPost(API + '/lesson/title/save', {course_key:currentCourseKey,lesson_no:no,title});
          await openCourse(currentCourseKey);
          showStatus('✅ Назву уроку ' + no + ' збережено. AI вступу використовуватиме цю назву.');
        } catch (e) {
          editTitle.disabled = false;
          showStatus('❌ Помилка збереження назви: ' + e.message, true);
          alert(e.message);
        }
      });
      row.appendChild(editTitle);
      row.appendChild(del);
    });
  }

  // COURSE_INTRO_NAV_V1
  function installCourseIntroduction() {
    const panel=el('course-intro-editor');
    const toggle=()=>{panel.style.display=panel.style.display==='none'?'block':'none';};
    el('course-intro-create-btn')?.addEventListener('click',()=>{panel.style.display='block';el('course-intro-text')?.focus();});
    el('course-intro-open-btn')?.addEventListener('click',toggle);
    const info=el('course-intro-info');
    const setInfo=(msg)=>{if(info) info.textContent=msg;};
    const load=async()=>{
      try {
        const d=await apiGet(API+'/introduction/'+encodeURIComponent(currentCourseKey));
        const v=d.introduction||{};
        el('course-intro-text').value=v.intro_text||'';
        el('course-intro-prompt').value=v.ai_prompt||'';
        setInfo(v.telegram_message_id?'Опубліковано: message_id='+v.telegram_message_id:'Вступ ще не опубліковано');
      } catch(e){setInfo('Помилка завантаження вступу: '+e.message);}
    };
    const save=()=>apiPost(API+'/introduction/save',{
      course_key:currentCourseKey,intro_text:el('course-intro-text').value,
      ai_prompt:el('course-intro-prompt').value
    });
    el('course-intro-save-btn')?.addEventListener('click',async()=>{
      try{await save();setInfo('✅ Вступ збережено');}catch(e){alert(e.message);}
    });
    el('course-intro-ai-btn')?.addEventListener('click',async()=>{
      const btn=el('course-intro-ai-btn');btn.disabled=true;setInfo('AI створює чернетку…');
      try{
        await save();
        const d=await apiPost(API+'/introduction/generate',{course_key:currentCourseKey});
        if(el('course-intro-text').value.trim()&&!confirm('Замінити поточний текст вступу новою AI-чернеткою?')) return;
        el('course-intro-text').value=d.draft||'';
        setInfo('Чернетку створено. Перевір текст і натисни «Зберегти вступ».');
      }catch(e){setInfo('❌ '+e.message);}finally{btn.disabled=false;}
    });
    el('course-intro-publish-btn')?.addEventListener('click',async()=>{
      if(!confirm('Опублікувати або оновити вступ у Telegram та закріпити його?'))return;
      const btn=el('course-intro-publish-btn');btn.disabled=true;
      try{
        await save();
        const d=await apiPost(API+'/introduction/publish',{course_key:currentCourseKey});
        setInfo('✅ Вступ '+(d.edited?'оновлено':'опубліковано')+'. Кнопок уроків: '+d.buttons+'. '+(d.pin_warning||d.warning||''));
      }catch(e){setInfo('❌ '+e.message);alert(e.message);}finally{btn.disabled=false;}
    });
    // COURSE_PUBLICATION_RESET_V1: manual reconciliation, not Telegram deletion.
    el('course-lesson-reset-btn')?.addEventListener('click',async()=>{
      const raw=prompt('Номер уроку, повідомлення якого ви видалили безпосередньо в Telegram:');
      if(raw===null)return;
      const value=raw.trim();
      if(!/^[1-9]\d*$/.test(value)){alert('Введіть коректний номер уроку.');return;}
      const lessonNo=Number(value);
      if(!confirm('Позначити урок '+lessonNo+' як неопублікований у Telegram та оновити його кнопку? Це не видалить матеріали уроку.'))return;
      const btn=el('course-lesson-reset-btn');btn.disabled=true;
      try{
        const d=await apiPost(API+'/introduction/navigation/lesson/reset',{course_key:currentCourseKey,lesson_no:lessonNo});
        setInfo('✅ Урок '+lessonNo+' позначено як неопублікований. Кнопки оновлено.');
      }catch(e){setInfo('❌ '+e.message);alert(e.message);}finally{btn.disabled=false;}
    });
    el('course-intro-refresh-btn')?.addEventListener('click',async()=>{
      try{const d=await apiPost(API+'/introduction/navigation/refresh',{course_key:currentCourseKey});
        setInfo(d.updated?'✅ Кнопки оновлено: '+d.buttons:'Вступ ще не опубліковано');
      }catch(e){setInfo('❌ '+e.message);}
    });
    load();
  }

  async function openCourse(courseKey) {
    try {
      // CONTENT_AI_ATTACHMENTS_CONTEXT_V50: preserve lesson/post on same-course refresh.
      const sameCourse = String(currentCourseKey) === String(courseKey);
      const previousLesson = sameCourse ? Number(currentLessonNo) : 1;
      const previousPart = sameCourse ? Number(currentPartNo) : 1;
      currentCourseKey = courseKey;
      const data = await apiGet(API + "/" + encodeURIComponent(courseKey));
      currentCourse = data;
      const availableLessons = data.lessons || [];
      currentLessonNo = availableLessons.some(x => Number(x.lesson_no) === previousLesson)
        ? previousLesson : (availableLessons.length ? Number(availableLessons[0].lesson_no) : 1);
      const availableParts = (data.lesson_parts || []).filter(x => Number(x.lesson_no) === currentLessonNo);
      currentPartNo = previousPart === 1 || availableParts.some(x => Number(x.part_no) === previousPart)
        ? previousPart : 1;
      renderCourseList();
      renderCourseEditor();
      showStatus("Курс відкрито");
    } catch (e) {
      showStatus("Помилка відкриття курсу: " + e.message, true);
    }
  }

  function renderCourseEditor() {
    const wrap = el("course-editor");
    if (!wrap || !currentCourse) return;

    const c = currentCourse.course;
    const lessons = currentCourse.lessons || [];

    wrap.innerHTML = `
      <div class="course-card">
        <h2>Редактор курсу</h2>

        <label>Назва курсу</label>
        <input id="course-title" value="${escapeHtml(c.title)}">

        <label>Опис</label>
        <textarea id="course-description">${escapeHtml(c.description || "")}</textarea>

        <label>Telegram канал</label>
        <select id="course-telegram-chat-id">
          <option value="">-- вибрати Telegram канал --</option>
        </select>
        <div style="margin-top:6px;font-size:12px;color:#6b7280;">
          Поточний: ${escapeHtml(c.telegram_chat_id || "")}
        </div>

        <label>Telegram channel URL</label>
        <input id="course-telegram-url" value="${escapeHtml(c.telegram_channel_url || "")}">

        <label>AI system prompt</label>
        <textarea id="course-ai-system-prompt">${escapeHtml(c.ai_system_prompt || "")}</textarea>

        <label>Методологічна база AI</label>
        <div class="muted" style="margin-bottom:6px;">
          Сюди вставляється перевірена методика курсу.
          AI використовує її як основу і не повинен вигадувати
          відсутні правила або трактування.
        </div>
        <textarea
          id="course-methodology-context"
          class="big-textarea"
          placeholder="Встав сюди методологію курсу..."
        >${escapeHtml(c.methodology_context || "")}</textarea>

        <div class="course-actions">
          <button id="course-save-btn">💾 Зберегти курс</button>
          <button id="course-invite-btn">💌 Запросити на курс</button>
          <button id="course-backup-btn">🧷 Backup now</button>
          <button id="course-restore-btn">♻️ Restore backup</button>
        </div>
      </div>

      <div class="course-card">
        <div class="course-row">
          <h2>Уроки</h2>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <button type="button" id="course-intro-create-btn">+ Створити вступ</button>
            <button id="lesson-add-btn">+ Додати урок</button>
          </div>
        </div>

        <div id="course-intro-first" style="margin:10px 0;">
          <button type="button" id="course-intro-open-btn" style="width:100%;text-align:left;padding:12px;border:1px solid #a5b4fc;border-radius:9px;background:#eef2ff;cursor:pointer;font-weight:700;">📖 Вступ до курсу</button>
          <div id="course-intro-editor" style="display:none;margin:10px 0;padding:16px;border:1px solid #c7d2fe;border-radius:10px;">
            <label>Побажання до AI-генерації</label>
            <textarea id="course-intro-prompt" class="big-textarea" placeholder="Необов'язково"></textarea>
            <label>Текст вступу до курсу</label>
            <textarea id="course-intro-text" class="big-textarea" placeholder="Привітання, мета курсу, програма…"></textarea>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
              <button type="button" id="course-intro-ai-btn">🤖 Створити вступ AI</button>
              <button type="button" id="course-intro-save-btn">💾 Зберегти вступ</button>
              <button type="button" id="course-intro-publish-btn">📌 Опублікувати та закріпити в Telegram</button>
              <button type="button" id="course-intro-refresh-btn">🔗 Оновити кнопки уроків</button>
              <button type="button" id="course-lesson-reset-btn">↩️ Урок видалено з Telegram</button>
            </div>
            <p id="course-intro-info" class="muted"></p>
          </div>
        </div>
        <div id="lessons-tabs">
          ${renderLessonsTabs(lessons)}
        </div>

        <div id="lesson-editor"></div>
      </div>
    `;

    loadTelegramTargets(c.telegram_chat_id || "");

    el("course-save-btn").addEventListener("click", saveCourse);
    el("course-invite-btn").addEventListener("click", openCourseInviteModal);
    el("course-backup-btn").addEventListener("click", backupNow);
    el("course-restore-btn").addEventListener("click", restoreBackup);
    el("lesson-add-btn").addEventListener("click", addLesson);
    installCourseIntroduction(); // COURSE_INTRO_NAV_V1

    // V50: selection was validated in openCourse; never reset on refresh.
    const firstLesson = lessons[0];
    if (!lessons.some(x => Number(x.lesson_no) === Number(currentLessonNo))) {
      currentLessonNo = firstLesson ? Number(firstLesson.lesson_no) : 1;
      currentPartNo = 1;
    }
    window.__calcCurrentCourseKey = currentCourseKey; window.__calcCurrentLessonNo = currentLessonNo;
    renderLessonEditor(currentLessonNo);
    syncActiveLessonTabs();

    installLessonDeleteButtons();
    document.querySelectorAll("[data-lesson-no]").forEach(btn => {
      btn.addEventListener("click", () => {
        currentLessonNo = Number(btn.dataset.lessonNo);
        currentPartNo = 1;
        renderLessonEditor(currentLessonNo);
        syncActiveLessonTabs();
      });
    });
  }

  async function openCourseInviteModal() {
    if (!currentCourseKey || !currentCourse || !currentCourse.course) {
      showStatus("Спочатку відкрий курс", true);
      return;
    }

    const rawTarget = prompt("Введи Telegram контакт: @username, t.me/username або chat_id. Якщо залишити пусто — буде тільки стартовий лінк.");
    const target = (rawTarget || "").trim();

    try {
      const r = await fetch(API + "/invite/generate", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          course_key: currentCourseKey,
          target: target
        })
      });

      const data = await r.json();
      if (!data.ok) throw new Error(data.detail || data.error || "invite failed");

      const text = data.message || "";
      const startUrl = data.start_url || "";

      const fullText = text + (startUrl ? "\n\n" + startUrl : "");

      if (navigator.clipboard && fullText) {
        await navigator.clipboard.writeText(fullText);
        alert("✅ Запрошення скопійовано в буфер обміну:\n\n" + fullText);
      } else {
        prompt("Скопіюй запрошення:", fullText);
      }

      showStatus("Запрошення згенеровано");
    } catch (e) {
      showStatus("Помилка запрошення: " + e.message, true);
    }
  }


  // ACTIVE_LESSON_TAB_SYNC_V1
  function syncActiveLessonTabs() {
    const container = document.getElementById('lessons-tabs');
    if (!container) return;
    container.querySelectorAll('[data-lesson-no]').forEach(btn => {
      const selected = Number(btn.dataset.lessonNo) === Number(currentLessonNo);
      btn.classList.toggle('active', selected);
      btn.setAttribute('aria-current', selected ? 'true' : 'false');
    });
  }

  function renderLessonsTabs(lessons) {
    if (!lessons.length) {
      return `<div class="muted">Уроків ще немає. Натисни “Додати урок”.</div>`;
    }

    return lessons.map(l => `
      <button class="lesson-tab ${Number(l.lesson_no) === currentLessonNo ? "active" : ""}"
              data-lesson-no="${l.lesson_no}">
        Урок ${l.lesson_no}${(l.title || '').trim() && (l.title || '').trim() !== ('Урок ' + l.lesson_no) ? ' / ' + escapeHtml((l.title || '').trim()) : ''}
      </button>
    `).join("");
  }

  function getLesson(lessonNo) {
    const lessons = currentCourse?.lessons || [];
    return lessons.find(l => Number(l.lesson_no) === Number(lessonNo)) || {
      course_key: currentCourseKey,
      lesson_no: lessonNo,
      title: "",
      topic: "",
      ai_prompt: "",
      lecture_text: "",
      telegram_post_text: "",
      telegram_parts_json: "",
      status: "draft"
    };
  }

  function getLessonPart(lessonNo, partNo) {
    if (Number(partNo) === 1) {
      const base = getLesson(lessonNo);
      return {
        ...base,
        part_no: 1
      };
    }

    const parts = currentCourse?.lesson_parts || [];

    return parts.find(p =>
      Number(p.lesson_no) === Number(lessonNo) &&
      Number(p.part_no) === Number(partNo)
    ) || {
      course_key: currentCourseKey,
      lesson_no: lessonNo,
      part_no: partNo,
      title: "",
      topic: "",
      ai_prompt: "",
      lecture_text: "",
      telegram_post_text: "",
      status: "draft"
    };
  }


  function getLessonPartNumbers(lessonNo) {
    const nums = [1];

    for (const part of (currentCourse?.lesson_parts || [])) {
      if (Number(part.lesson_no) === Number(lessonNo)) {
        nums.push(Number(part.part_no));
      }
    }

    return [...new Set(nums)].sort((a, b) => a - b);
  }


  function renderLessonPartTabs(lessonNo) {
    const nums = getLessonPartNumbers(lessonNo);

    return `
      <div style="
        display:flex;
        gap:8px;
        flex-wrap:wrap;
        align-items:center;
        margin:0 0 18px 0;
        padding:12px;
        background:#f8fafc;
        border:1px solid #e5e7eb;
        border-radius:10px;
      ">
        <b style="margin-right:4px;">Пости уроку:</b>

        ${nums.map(n => `
          <button
            type="button"
            class="lesson-part-tab"
            data-part-no="${n}"
            style="${
              Number(n) === Number(currentPartNo)
                ? "font-weight:700;border:2px solid #2563eb;"
                : ""
            }"
          >
            Пост ${n}
          </button>
          <button type="button" class="lesson-part-delete-btn" data-delete-part="${n}" title="Видалити пост ${n}" style="color:#b91c1c">🗑️</button>
        `).join("")}

        <button
          type="button"
          id="lesson-part-add-btn"
          style="font-weight:700;"
        >
          + Додати пост
        </button>
        <button type="button" id="methodology-open-btn" style="font-weight:700;">📘 Створити методичку</button>
        <button type="button" id="methodology-library-v2-btn" style="font-weight:700;">📚 Бібліотека методичок</button>
      </div>
    `;
  }


  async function addLessonPart() {
    if (!currentCourseKey || !currentLessonNo) return;

    const nums = getLessonPartNumbers(currentLessonNo);
    const nextPart = Math.max(...nums) + 1;

    try {
      await apiPost(API + "/lesson/part/save", {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        part_no: nextPart,
        title: "Пост " + nextPart,
        topic: "",
        ai_prompt: "",
        lecture_text: "",
        telegram_post_text: "",
        status: "draft"
      });

      currentPartNo = nextPart;

      const data = await apiGet(
        API + "/" + encodeURIComponent(currentCourseKey)
      );

      currentCourse = data;
      renderLessonEditor(currentLessonNo);

      showStatus(
        "Пост " + nextPart +
        " додано до уроку " + currentLessonNo
      );

    } catch (e) {
      showStatus(
        "Помилка додавання поста: " + e.message,
        true
      );
    }
  }


  async function deleteLessonPart(partNo) {
    if (partNo < 1 || !currentCourseKey || !currentLessonNo) return;
    if (!confirm(`Видалити пост ${partNo} з уроку ${currentLessonNo}? Файли поста будуть перенесені до резервної папки. Telegram не зміниться.`)) return;
    try {
      await apiPost(API + "/lesson/part/delete-safe", {
        course_key: currentCourseKey, lesson_no: currentLessonNo, part_no: partNo
      });
      currentPartNo = 1;
      await openCourse(currentCourseKey);
      showStatus(`Пост ${partNo} видалено з конструктора`);
    } catch(e) { alert("Не вдалося видалити пост: " + e.message); }
  }

  async function deletePostVideo(assetId) {
    if (!confirm("Видалити це відео з поста? Файл буде переміщено до резервної папки. Telegram не зміниться.")) return;
    try {
      await apiPost(API + "/assets/video/delete-safe", {asset_id: assetId});
      await openCourse(currentCourseKey);
      showStatus("Відео прибрано з поста");
    } catch(e) { alert("Не вдалося видалити відео: " + e.message); }
  }

  window.courseDeletePostVideo = deletePostVideo;

  // LESSON_SPECIAL_POSTS_V1
  function specialPostIds(type) {
    return {
      prompt: `lesson-special-${type}-prompt`,
      text: `lesson-special-${type}-text`,
      generate: `lesson-special-${type}-generate`,
      save: `lesson-special-${type}-save`,
      publish: `lesson-special-${type}-publish`,
      status: `lesson-special-${type}-status`
    };
  }

  async function loadSpecialPost(type) {
    const ids = specialPostIds(type);

    try {
      const data = await apiPost(
        API + "/lesson/special/get",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          post_type: type
        }
      );

      const post = data.post || {};

      const promptEl = el(ids.prompt);
      const textEl = el(ids.text);
      const statusEl = el(ids.status);

      if (promptEl) {
        promptEl.value = post.ai_prompt || "";
      }

      if (textEl) {
        textEl.value =
          post.telegram_post_text || "";
      }

      if (statusEl) {
        statusEl.textContent =
          post.status
            ? `Статус: ${post.status}`
            : "";
      }

    } catch (e) {
      console.error(
        "[loadSpecialPost]",
        type,
        e
      );
    }
  }

  async function generateSpecialPost(type) {
    const ids = specialPostIds(type);

    const promptEl = el(ids.prompt);
    const textEl = el(ids.text);
    const btn = el(ids.generate);

    const prompt =
      promptEl?.value || "";

    if (!prompt.trim()) {
      alert(
        "Спочатку введи AI prompt."
      );
      return;
    }

    try {
      if (btn) {
        btn.disabled = true;
        btn.textContent =
          "⏳ Генерується...";
      }

      const data = await apiPost(
        API + "/lesson/special/generate",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          post_type: type,
          ai_prompt: prompt
        }
      );

      if (textEl) {
        textEl.value =
          data.telegram_post_text || "";
      }

      showStatus(
        "✅ Telegram-пост згенеровано. " +
        "Перевір і збережи."
      );

    } catch (e) {
      showStatus(
        "Помилка AI: " + e.message,
        true
      );

    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent =
          "🤖 Згенерувати AI";
      }
    }
  }

  async function saveSpecialPost(type) {
    const ids = specialPostIds(type);

    try {
      await apiPost(
        API + "/lesson/special/save",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          post_type: type,
          ai_prompt:
            el(ids.prompt)?.value || "",
          telegram_post_text:
            el(ids.text)?.value || ""
        }
      );

      showStatus(
        "✅ Пост збережено."
      );

      await loadSpecialPost(type);

    } catch (e) {
      showStatus(
        "Помилка збереження: " +
        e.message,
        true
      );
    }
  }

  async function publishSpecialPost(type) {
    const ids = specialPostIds(type);

    if (
      !confirm(
        type === "intro"
          ? "Опублікувати вступ у Telegram?"
          : "Опублікувати висновок у Telegram?"
      )
    ) {
      return;
    }

    try {
      /*
       * Save current form first so publish always
       * uses the exact visible edited text.
       */
      await apiPost(
        API + "/lesson/special/save",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          post_type: type,
          ai_prompt:
            el(ids.prompt)?.value || "",
          telegram_post_text:
            el(ids.text)?.value || ""
        }
      );

      const data = await apiPost(
        API + "/lesson/special/publish",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          post_type: type,
          telegram_chat_id:
            el("course-telegram-chat-id")?.value
            || ""
        }
      );

      showStatus(
        "✅ Опубліковано у Telegram. " +
        "message_id=" +
        (data.message_id || "")
      );

      await loadSpecialPost(type);

    } catch (e) {
      showStatus(
        "Помилка публікації: " +
        e.message,
        true
      );
    }
  }

  function renderLessonEditor(lessonNo) {
    window.__calcCurrentCourseKey = currentCourseKey; window.__calcCurrentLessonNo = currentLessonNo;

    const box = el("lesson-editor");
    if (!box || !currentCourse) return;

    const l = getLessonPart(lessonNo, currentPartNo);

    box.innerHTML = `
      <div class="lesson-editor-box">
        <h3>Урок ${lessonNo}</h3>

        <details open style="
          border:1px solid #d1d5db;
          border-radius:10px;
          padding:12px;
          margin-bottom:18px;
        ">
          <summary style="
            font-weight:700;
            cursor:pointer;
          ">
            🟢 Вступ до уроку
          </summary>

          <div style="margin-top:12px;">
            <label>AI prompt для вступу</label>
            <textarea
              id="lesson-special-intro-prompt"
            ></textarea>

            <div style="
              display:flex;
              justify-content:space-between;
              align-items:center;
              gap:10px;
              margin-top:10px;
            ">
              <label style="margin:0;">
                Telegram пост — вступ
              </label>

              <button
                type="button"
                class="lesson-extra-section-ai-edit-btn"
                data-section-target="intro"
              >
                ✏️ Редагувати вступ
              </button>
            </div>
            <textarea
              id="lesson-special-intro-text"
              class="big-textarea"
            ></textarea>

            <div
              id="lesson-special-intro-status"
              class="muted"
              style="margin:8px 0;"
            ></div>

            <div class="course-actions">
              <button id="lesson-special-intro-generate">
                🤖 Згенерувати AI
              </button>

              <button id="lesson-special-intro-save">
                💾 Зберегти вступ
              </button>

              <button id="lesson-special-intro-publish">
                📨 Опублікувати вступ
              </button>
            </div>
          </div>
        </details>

        ${renderLessonPartTabs(lessonNo)}

        <div style="
          margin-bottom:14px;
          font-weight:700;
          font-size:16px;
        ">
          Редагується: Пост ${currentPartNo}
        </div>

        <label>${currentPartNo === 1 ? "Назва уроку / поста" : "Назва поста"}</label>
        <input id="lesson-title" value="${escapeHtml(l.title || "")}">

        <label>Тема</label>
        <input id="lesson-topic" value="${escapeHtml(l.topic || "")}">

        <label>AI prompt для поста ${currentPartNo}</label>
        <textarea id="lesson-ai-prompt">${escapeHtml(l.ai_prompt || "")}</textarea>

        <div style="
          display:flex;
          justify-content:space-between;
          align-items:center;
          gap:10px;
          margin-top:10px;
        ">
          <label style="margin:0;">
            Текст лекції
          </label>

          <button
            type="button"
            class="lesson-extra-section-ai-edit-btn"
            data-section-target="lecture_text"
          >
            ✏️ Редагувати загальний текст лекції
          </button>
          <button
            type="button"
            class="lesson-section-save-btn"
            data-save-target="lecture_text"
          >
            💾 Зберегти текст
          </button>
        </div>
        <textarea id="lesson-lecture" class="big-textarea">${escapeHtml(l.lecture_text || "")}</textarea>
          <div id="lesson-video-lecture-panel" style="margin:12px 0;padding:12px;border:1px solid #64748b;border-radius:8px;">
            <div id="lesson-video-lecture-status">Транскрипція основного відео першого поста.</div>
            <details><summary>Дослівна транскрипція</summary><textarea id="lesson-video-transcript" class="big-textarea" readonly></textarea></details>
            <label>Попередній перегляд створеної лекції</label>
            <textarea id="lesson-video-draft" class="big-textarea" placeholder="Тут з’явиться готова лекція. Перевірте її перед застосуванням."></textarea>
            <button id="lesson-video-apply-btn" type="button" disabled>✅ Перенести в редактор лекції</button>
          </div>

        <div style="display:none" aria-hidden="true"><div id="lesson-lecture-parts"></div></div>

        <div style="
          display:flex;
          justify-content:space-between;
          align-items:center;
          gap:10px;
          margin-top:10px;
        ">
          <label style="margin:0;">
            Telegram пост
          </label>

          <button
            type="button"
            class="lesson-extra-section-ai-edit-btn"
            data-section-target="telegram_post"
          >
            ✏️ Редагувати Telegram-пост
          </button>
          <button
            type="button"
            class="lesson-section-save-btn"
            data-save-target="telegram_post"
          >
            💾 Зберегти Telegram-пост
          </button>
        </div>
        <textarea id="lesson-telegram-post" class="big-textarea">${escapeHtml(l.telegram_post_text || "")}</textarea>

        <label>Статус</label>
        <select id="lesson-status">
          <option value="draft" ${l.status === "draft" ? "selected" : ""}>draft</option>
          <option value="ready" ${l.status === "ready" ? "selected" : ""}>ready</option>
          <option value="published" ${l.status === "published" ? "selected" : ""}>published</option>
        </select>

        <div class="course-actions">
          <button id="lesson-save-btn">💾 Зберегти пост</button>
          <button id="lesson-generate-btn">🤖 Згенерувати пост AI</button>
          <button id="lesson-edit-ai-btn">✏️ Редагувати текст AI</button>
          <button id="lesson-methodology-audit-btn">🔬 Перевірити за методологією</button>
          <button id="lesson-regenerate-parts-btn" style="display:none" hidden>🧩 Перегенерувати частини</button>
          <button id="lesson-publish-btn" type="button">📚 Опублікувати весь урок у Telegram</button>
          <button id="lesson-post-publish-v22" type="button">📨 Опублікувати цей пост у Telegram</button>
          <button id="lesson-bot-prepare-btn" type="button">📦 Підготувати урок для бота (без відправлення)</button>
          <button id="lesson-excel-btn">📊 Створити Excel</button>
          <button id="lesson-tables-btn">📊 Таблиці уроку</button>
          <button id="lesson-upload-btn">📎 Upload файл</button>
          <button id="lesson-video-upload-btn">🎥 Додати відео до посту</button>
            <button id="lesson-video-lecture-btn" type="button">🎙️ Створити лекцію з відео</button>
          <button id="lesson-image-upload-btn">🖼 Upload зображення</button>
          <input id="lesson-file-input" type="file" style="display:none" multiple>
          <input id="lesson-video-input" type="file" accept="video/*" style="display:none" multiple>
          <input id="lesson-image-input" type="file" accept="image/*" style="display:none" multiple>
        </div>

        <div id="lesson-assets">
          ${renderAssets(lessonNo)}
        </div>

        <details style="
          border:1px solid #d1d5db;
          border-radius:10px;
          padding:12px;
          margin-top:22px;
        ">
          <summary style="
            font-weight:700;
            cursor:pointer;
          ">
            🔵 Висновок уроку
          </summary>

          <div style="margin-top:12px;">
            <label>AI prompt для висновку</label>
            <textarea
              id="lesson-special-conclusion-prompt"
            ></textarea>

            <label>Telegram пост — висновок</label>
            <textarea
              id="lesson-special-conclusion-text"
              class="big-textarea"
            ></textarea>

            <div
              id="lesson-special-conclusion-status"
              class="muted"
              style="margin:8px 0;"
            ></div>

            <div class="course-actions">
              <button id="lesson-special-conclusion-generate">
                🤖 Згенерувати AI
              </button>

              <button id="lesson-special-conclusion-save">
                💾 Зберегти висновок
              </button>

              <button id="lesson-special-conclusion-publish">
                📨 Опублікувати висновок
              </button>
            </div>
          </div>
        </details>
      </div>
    `;

    renderLecturePartsEditor(
      parseLectureParts(l.lecture_parts_json || "")
    );

    bindLessonManualEditing();
    bindLessonSelectionAI();
    bindLectureFullTextAutoSync();

    loadSpecialPost("intro");
    loadSpecialPost("conclusion");

    el("lesson-special-intro-generate")
      ?.addEventListener(
        "click",
        () => generateSpecialPost("intro")
      );

    el("lesson-special-intro-save")
      ?.addEventListener(
        "click",
        () => saveSpecialPost("intro")
      );

    el("lesson-special-intro-publish")
      ?.addEventListener(
        "click",
        () => publishSpecialPost("intro")
      );

    el("lesson-special-conclusion-generate")
      ?.addEventListener(
        "click",
        () => generateSpecialPost("conclusion")
      );

    el("lesson-special-conclusion-save")
      ?.addEventListener(
        "click",
        () => saveSpecialPost("conclusion")
      );

    el("lesson-special-conclusion-publish")
      ?.addEventListener(
        "click",
        () => publishSpecialPost("conclusion")
      );

    el("lesson-save-btn").addEventListener("click", saveLesson);
    el("lesson-generate-btn").addEventListener("click", generateLessonAI);
    el("lesson-edit-ai-btn").addEventListener("click", editLessonAI);

    el("lesson-methodology-audit-btn")
      ?.addEventListener(
        "click",
        auditLessonMethodology
      );

    el("lesson-regenerate-parts-btn")
      ?.addEventListener(
        "click",
        regenerateLecturePartsOnly
      );

    el("lesson-publish-btn").addEventListener("click", publishLesson);
    el("lesson-post-publish-v22")?.addEventListener("click", publishPostV22);
    el("lesson-bot-prepare-btn")?.addEventListener("click", prepareLessonForBot);
    el("lesson-excel-btn").addEventListener(
      "click",
      createBlankLessonTable
    );
    el("lesson-tables-btn").addEventListener("click", openLessonTablesManager);
    el("lesson-upload-btn").addEventListener("click", () => el("lesson-file-input").click());
    el("lesson-file-input").addEventListener("change", uploadLessonFiles);
    el("lesson-video-upload-btn").addEventListener("click", () => el("lesson-video-input").click());
    el("lesson-video-input").addEventListener("change", uploadLessonVideos);
    el("lesson-video-lecture-btn")?.addEventListener("click", startVideoLecture);
    el("lesson-video-apply-btn")?.addEventListener("click", applyVideoLecture);
    loadExistingVideoLecture();
    el("lesson-image-upload-btn").addEventListener("click", () => el("lesson-image-input").click());
    el("lesson-image-input").addEventListener("change", uploadLessonImages);

    document.querySelectorAll("[data-part-no]").forEach(btn => {
      btn.addEventListener("click", () => {
        currentPartNo = Number(btn.dataset.partNo);
        renderLessonEditor(currentLessonNo);
      });
    });

    document.querySelectorAll("[data-delete-part]").forEach(btn => {
      btn.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteLessonPart(Number(btn.dataset.deletePart));
      });
    });

    const addPartBtn = el("lesson-part-add-btn");
    if (addPartBtn) {
      addPartBtn.addEventListener("click", addLessonPart);
      const methodologyBtn = el("methodology-open-btn");
      if (methodologyBtn) methodologyBtn.addEventListener("click", openMethodologyBuilder);
      const libBtn = el("methodology-library-v2-btn");
      if (libBtn) libBtn.addEventListener("click", () => window.openMethodologyLibraryV2(currentCourseKey, currentLessonNo));
    }
  }

  // LESSON_SECTION_MANUAL_SAVE_V1

  function markLessonSectionDirty(field) {
    if (!field) return;

    field.dataset.unsaved = "1";
    field.style.outline = "2px solid #f59e0b";
  }

  function markLessonSectionSaved(field) {
    if (!field) return;

    delete field.dataset.unsaved;
    field.style.outline = "";
  }

  async function saveLessonSectionManual(
    target,
    partIndex = null,
    button = null
  ) {
    let textEl = null;
    let titleEl = null;
    let sectionTitle = "";

    if (target === "lecture_text") {
      textEl = el("lesson-lecture");
      sectionTitle = "Загальний текст лекції";

    } else if (target === "telegram_post") {
      textEl = el("lesson-telegram-post");
      sectionTitle = "Telegram-пост";

    } else if (target === "lecture_part") {
      const cards = Array.from(
        document.querySelectorAll(
          ".lecture-part-editor"
        )
      );

      const index = Number(partIndex);

      if (
        !Number.isInteger(index)
        || index < 0
        || index >= cards.length
      ) {
        throw new Error(
          "Не знайдено потрібну частину."
        );
      }

      const card = cards[index];

      textEl = card.querySelector(
        ".lecture-part-text"
      );

      titleEl = card.querySelector(
        ".lecture-part-title"
      );

      const title =
        titleEl?.value.trim()
        || `Частина ${index + 1}`;

      sectionTitle =
        `__INDEX__:${index}\n${title}`;
    }

    if (!textEl) {
      throw new Error(
        "Не знайдено текст рубрики."
      );
    }

    const oldText =
      button?.textContent || "";

    try {
      if (button) {
        button.disabled = true;
        button.textContent = "⏳ Зберігаю...";
      }

      await apiPost(
        API + "/lesson/save-section",
        {
          course_key: currentCourseKey,
          lesson_no: Number(currentLessonNo),
          part_no: Number(currentPartNo || 1),
          target: target,
          text: textEl.value || "",
          section_title: sectionTitle
        }
      );

      markLessonSectionSaved(textEl);
      markLessonSectionSaved(titleEl);

      showStatus(
        "✅ Збережено тільки цю рубрику. " +
        "Інші частини не змінені."
      );

    } catch (e) {
      console.error(
        "[manual section save]",
        e
      );

      showStatus(
        "❌ Помилка збереження: " +
        e.message,
        true
      );

      alert(
        "Помилка збереження: " +
        e.message
      );

    } finally {
      if (button) {
        button.disabled = false;
        button.textContent = oldText;
      }
    }
  }

  function bindLessonManualEditing() {
    const fields = [
      el("lesson-lecture"),
      el("lesson-telegram-post")
    ].filter(Boolean);

    document
      .querySelectorAll(
        ".lecture-part-text, .lecture-part-title"
      )
      .forEach(field => fields.push(field));

    fields.forEach(field => {
      field.addEventListener(
        "input",
        () => markLessonSectionDirty(field)
      );
    });

    document
      .querySelectorAll(
        ".lesson-section-save-btn"
      )
      .forEach(button => {
        button.addEventListener(
          "click",
          () => saveLessonSectionManual(
            button.dataset.saveTarget,
            button.dataset.partIndex ?? null,
            button
          )
        );
      });
  }


  // SEMANTIC_LECTURE_PARTS_V1
  function parseLectureParts(raw) {
    if (!raw) return [];

    if (Array.isArray(raw)) {
      return raw;
    }

    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) {
      console.warn("[lecture parts parse]", e);
      return [];
    }
  }

  function renderLecturePartsEditor(parts) {
    const root = el("lesson-lecture-parts");
    if (!root) return;

    const list = Array.isArray(parts) ? parts : [];

    if (!list.length) {
      root.innerHTML = `
        <div class="muted">
          AI ще не створив смислові частини лекції.
        </div>
      `;
      return;
    }

    root.innerHTML = list.map((part, index) => `
      <div
        class="lecture-part-editor"
        data-lecture-part-index="${index}"
        style="
          border:1px solid #d1d5db;
          border-radius:10px;
          padding:12px;
          margin:10px 0;
        "
      >
        <div
          style="
            display:flex;
            align-items:center;
            justify-content:space-between;
            gap:10px;
            margin-bottom:8px;
          "
        >
          <div style="font-weight:700;">
            📖 Частина ${index + 1}
          </div>

          <button
            type="button"
            class="lesson-section-ai-edit-btn"
            data-part-index="${index}"
          >
            ✏️ Редагувати частину ${index + 1}
          </button>
          <button
            type="button"
            class="lesson-section-save-btn"
            data-save-target="lecture_part"
            data-part-index="${index}"
          >
            💾 Зберегти частину ${index + 1}
          </button>
        </div>

        <input
          class="lecture-part-title"
          value="${escapeHtml(part.title || `Частина ${index + 1}`)}"
          style="width:100%;box-sizing:border-box;margin-bottom:8px;"
        >

        <textarea
          class="lecture-part-text big-textarea"
          style="width:100%;box-sizing:border-box;"
        >${escapeHtml(part.text || "")}</textarea>

        <div class="muted lecture-part-length">
          ${(part.text || "").length} символів
        </div>
      </div>
    `).join("");

    root.querySelectorAll(".lecture-part-text").forEach(ta => {
      ta.addEventListener("input", () => {
        const card = ta.closest(".lecture-part-editor");
        const len = card && card.querySelector(".lecture-part-length");
        if (len) {
          len.textContent = `${ta.value.length} символів`;
        }
      });
    });
  }

  function collectLecturePartsFromEditor() {
    return Array.from(
      document.querySelectorAll(".lecture-part-editor")
    ).map((card, index) => ({
      title:
        card.querySelector(".lecture-part-title")?.value.trim()
        || `Частина ${index + 1}`,
      text:
        card.querySelector(".lecture-part-text")?.value.trim()
        || ""
    })).filter(x => x.text);
  }


  function renderAssets(lessonNo) {
    const assets = (currentCourse?.assets || []).filter(a =>
      Number(a.lesson_no) === Number(lessonNo) &&
      Number(a.part_no || 1) === Number(currentPartNo)
    );
    if (!assets.length) return `<div class="muted">Урок ${lessonNo} · пост ${currentPartNo}: вкладень немає</div>`;

    return `
      <h4>Матеріали уроку ${lessonNo} · поста ${currentPartNo}</h4>
      <ul>
        ${assets.map(a => `
          <li>${safeText(a.asset_type)} · ${safeText(a.file_name)} · ${safeText(a.mime_type || "")} ${a.asset_type === "spreadsheet" ? `
            <button onclick="window.openExcelModal(${a.id})">📊 Відкрити</button>
            <button onclick="window.CoursesModule.deletePostSpreadsheet(${a.id})">🗑 Видалити</button>
          ` : ""}${a.asset_type === "video" ? `
            <button type="button" onclick="window.courseDeletePostVideo(${a.id})" title="Видалити відео з поста">🗑️ Видалити відео</button>
          ` : ""}</li>
        `).join("")}
      </ul>
    `;
  }


  async function loadTelegramTargets(selectedValue) {
    const select = el("course-telegram-chat-id");
    if (!select) return;

    try {
      const data = await apiGet(API + "/telegram/targets");
      const targets = data.targets || [];

      select.innerHTML = `<option value="">-- вибрати Telegram канал --</option>` + targets.map(t => {
        const label = [
          t.title || "",
          t.username ? ("@" + t.username) : "",
          t.chat_id || ""
        ].filter(Boolean).join(" · ");

        return `<option value="${escapeHtml(t.chat_id)}">${escapeHtml(label)}</option>`;
      }).join("");

      if (selectedValue) select.value = selectedValue;
    } catch (e) {
      console.error("[Courses] telegram targets load error", e);
    }
  }

  async function saveCourse() {
    try {
      await apiPost(API + "/save", {
        course_key: currentCourseKey,
        title: el("course-title").value,
        description: el("course-description").value,
        telegram_chat_id: el("course-telegram-chat-id").value,
        telegram_channel_url: el("course-telegram-url").value,
        ai_system_prompt: el("course-ai-system-prompt").value,
        methodology_context: el("course-methodology-context").value,
        status: "draft"
      });
      await loadCourses();
      await openCourse(currentCourseKey);
      showStatus("Курс збережено + backup оновлено");
    } catch (e) {
      showStatus("Помилка збереження курсу: " + e.message, true);
    }
  }


  
  // METHODOLOGY_AUDIT_FRONTEND_V1
  async function auditLessonMethodology() {
    const btn = el(
      "lesson-methodology-audit-btn"
    );

    const lectureEl = el(
      "lesson-lecture"
    );

    const telegramEl = el(
      "lesson-telegram-post"
    );

    const currentText =
      lectureEl?.value || "";

    if (!currentText.trim()) {
      alert(
        "Поле «Текст лекції» порожнє."
      );
      return;
    }

    if (
      !confirm(
        "AI перевірить весь поточний текст за " +
        "методологічною базою та може прибрати " +
        "непідтверджені твердження.\n\n" +
        "Продовжити?"
      )
    ) {
      return;
    }

    try {
      if (btn) {
        btn.disabled = true;
        btn.textContent =
          "⏳ Методологічний аудит...";
      }

      showStatus(
        "⏳ AI звіряє весь текст із методологічною базою..."
      );

      const data = await apiPost(
        API + "/lesson/audit-methodology",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          part_no:
            Number(currentPartNo || 1),
          title:
            el("lesson-title")?.value || "",
          topic:
            el("lesson-topic")?.value || "",
          current_lecture_text:
            currentText
        }
      );

      if (!data.lecture_text) {
        throw new Error(
          "AI повернув порожню лекцію"
        );
      }

      lectureEl.value =
        data.lecture_text;

      if (telegramEl) {
        telegramEl.value =
          data.telegram_post_text || "";
      }

      renderLecturePartsEditor(
        Array.isArray(
          data.lecture_parts
        )
          ? data.lecture_parts
          : []
      );

      const summary =
        Array.isArray(
          data.audit_summary
        )
          ? data.audit_summary
          : [];

      if (summary.length) {
        console.group(
          "[Methodology audit summary]"
        );

        summary.forEach(
          (item, index) => {
            console.log(
              `${index + 1}. ${item}`
            );
          }
        );

        console.groupEnd();
      }

      showStatus(
        "✅ Методологічний аудит завершено. " +
        "Перевір лекцію, Telegram-пост і частини. " +
        "Зміни ще НЕ записані в БД — натисни «💾 Зберегти пост»."
      );

      if (summary.length) {
        alert(
          "Методологічний аудит завершено.\n\n" +
          "AI повідомив про " +
          summary.length +
          " виправлень/видалень.\n\n" +
          "Деталі є в Console.\n\n" +
          "Перевір текст перед збереженням."
        );
      }

    } catch (e) {
      console.error(
        "[methodology audit]",
        e
      );

      showStatus(
        "❌ Помилка методологічного аудиту: " +
        e.message,
        true
      );

      alert(
        "Помилка методологічного аудиту: " +
        e.message
      );

    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent =
          "🔬 Перевірити за методологією";
      }
    }
  }


  async function regenerateLecturePartsOnly() {
    const btn = el(
      "lesson-regenerate-parts-btn"
    );

    const lectureEl = el(
      "lesson-lecture"
    );

    const currentText =
      lectureEl?.value || "";

    if (!currentText.trim()) {
      alert(
        "Поле «Текст лекції» порожнє."
      );
      return;
    }

    try {
      if (btn) {
        btn.disabled = true;
        btn.textContent =
          "⏳ Ділю на частини...";
      }

      showStatus(
        "⏳ AI тільки перегенеровує смислові частини. " +
        "Текст лекції не змінюється."
      );

      const beforeText =
        lectureEl.value;

      const telegramBefore =
        el("lesson-telegram-post")
          ?.value || "";

      const data = await apiPost(
        API + "/lesson/regenerate-parts",
        {
          course_key: currentCourseKey,
          lesson_no: currentLessonNo,
          part_no:
            Number(currentPartNo || 1),
          current_lecture_text:
            beforeText
        }
      );

      /*
       * Safety contract:
       * this operation MUST NOT mutate lecture
       * or Telegram post.
       */
      lectureEl.value =
        beforeText;

      if (
        el("lesson-telegram-post")
      ) {
        el(
          "lesson-telegram-post"
        ).value = telegramBefore;
      }

      renderLecturePartsEditor(
        Array.isArray(
          data.lecture_parts
        )
          ? data.lecture_parts
          : []
      );

      showStatus(
        "✅ Смислові частини перегенеровано. " +
        "Лекція і Telegram-пост не змінені. " +
        "Для запису частин натисни «💾 Зберегти пост»."
      );

    } catch (e) {
      console.error(
        "[regenerate lecture parts]",
        e
      );

      showStatus(
        "❌ Помилка генерації частин: " +
        e.message,
        true
      );

      alert(
        "Помилка генерації частин: " +
        e.message
      );

    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent =
          "🧩 Перегенерувати частини";
      }
    }
  }




  // FULL_LECTURE_PARTS_AUTOSYNC_V1

  let lecturePartsAutoSyncTimer = null;
  let lecturePartsAutoSyncSeq = 0;
  let lecturePartsAutoSyncLastText = "";


  function bindAutoSyncedLecturePartEditing() {
    document
      .querySelectorAll(
        ".lecture-part-editor"
      )
      .forEach((card, fallbackIndex) => {
        const rawIndex =
          card.dataset.lecturePartIndex;

        const partIndex =
          Number.isFinite(Number(rawIndex))
            ? Number(rawIndex)
            : fallbackIndex;

        card
          .querySelectorAll(
            ".lecture-part-text, .lecture-part-title"
          )
          .forEach(field => {
            if (
              field.dataset
                .autoSyncInputBound === "1"
            ) {
              return;
            }

            field.dataset
              .autoSyncInputBound = "1";

            field.addEventListener(
              "input",
              () => {
                if (
                  typeof markLessonSectionDirty
                  === "function"
                ) {
                  markLessonSectionDirty(
                    field
                  );
                }
              }
            );
          });

        const saveBtn =
          card.querySelector(
            ".lesson-section-save-btn"
          );

        if (
          saveBtn
          && saveBtn.dataset
            .autoSyncSaveBound !== "1"
        ) {
          saveBtn.dataset
            .autoSyncSaveBound = "1";

          saveBtn.addEventListener(
            "click",
            event => {
              event.preventDefault();

              if (
                typeof saveLessonSectionManual
                === "function"
              ) {
                saveLessonSectionManual(
                  "lecture_part",
                  partIndex,
                  saveBtn
                );
              }
            }
          );
        }
      });
  }


  function markAutoSyncedLecturePartsDirty() {
    document
      .querySelectorAll(
        ".lecture-part-text, .lecture-part-title"
      )
      .forEach(field => {
        if (
          typeof markLessonSectionDirty
          === "function"
        ) {
          markLessonSectionDirty(
            field
          );
        }
      });
  }


  async function autoSyncLecturePartsFromFullText(
    requestedText,
    requestSeq,
    reason = "manual"
  ) {
    const lectureEl =
      el("lesson-lecture");

    if (!lectureEl) return;

    const sourceText =
      String(requestedText || "");

    if (!sourceText.trim()) {
      return;
    }

    /*
     * Another edit happened before this request
     * even started.
     */
    if (
      requestSeq !==
      lecturePartsAutoSyncSeq
    ) {
      return;
    }

    try {
      showStatus(
        reason === "ai"
          ? "⏳ Повну лекцію змінено AI. Автоматично оновлюю смислові частини..."
          : "⏳ Повний текст лекції змінено. Автоматично оновлюю смислові частини..."
      );

      const data =
        await apiPost(
          API + "/lesson/regenerate-parts",
          {
            course_key:
              currentCourseKey,

            lesson_no:
              currentLessonNo,

            part_no:
              Number(
                currentPartNo || 1
              ),

            current_lecture_text:
              sourceText
          }
        );

      /*
       * CRITICAL RACE GUARD.
       *
       * While AI was splitting the lecture,
       * the user may have continued typing.
       * Never render parts made from an old
       * version of the lecture.
       */
      if (
        requestSeq !==
          lecturePartsAutoSyncSeq
        || lectureEl.value !==
          sourceText
      ) {
        console.log(
          "[lecture parts autosync] stale result ignored"
        );

        return;
      }

      const parts =
        Array.isArray(
          data.lecture_parts
        )
          ? data.lecture_parts
          : [];

      renderLecturePartsEditor(
        parts
      );

      /*
       * renderLecturePartsEditor creates
       * new DOM nodes, therefore restore
       * manual edit/save behavior for
       * those new nodes only.
       */
      bindAutoSyncedLecturePartEditing();

      /*
       * They are preview changes,
       * not persisted DB changes.
       */
      markAutoSyncedLecturePartsDirty();

      lecturePartsAutoSyncLastText =
        sourceText;

      showStatus(
        "✅ Повний текст і смислові частини синхронізовано. " +
        "Нові частини ще не збережені."
      );

    } catch (e) {
      console.error(
        "[lecture parts autosync]",
        e
      );

      /*
       * Do not mark this text as synced.
       * Next edit/retry may try again.
       */
      showStatus(
        "❌ Не вдалося автоматично оновити частини: " +
        e.message,
        true
      );
    }
  }


  function scheduleLecturePartsAutoSync({
    immediate = false,
    reason = "manual"
  } = {}) {
    const lectureEl =
      el("lesson-lecture");

    if (!lectureEl) return;

    const currentText =
      String(
        lectureEl.value || ""
      );

    if (!currentText.trim()) {
      return;
    }

    /*
     * Actual change detector.
     */
    if (
      currentText ===
      lecturePartsAutoSyncLastText
    ) {
      return;
    }

    if (lecturePartsAutoSyncTimer) {
      clearTimeout(
        lecturePartsAutoSyncTimer
      );

      lecturePartsAutoSyncTimer =
        null;
    }

    /*
     * Every new edit invalidates
     * every older in-flight response.
     */
    const requestSeq =
      ++lecturePartsAutoSyncSeq;

    const delay =
      immediate
        ? 0
        : 1600;

    lecturePartsAutoSyncTimer =
      setTimeout(
        () => {
          lecturePartsAutoSyncTimer =
            null;

          autoSyncLecturePartsFromFullText(
            currentText,
            requestSeq,
            reason
          );
        },
        delay
      );
  }


  function bindLectureFullTextAutoSync() {
    const lectureEl =
      el("lesson-lecture");

    if (!lectureEl) return;

    /*
     * Constructor can be rendered again.
     * Bind only once per actual textarea.
     */
    if (
      lectureEl.dataset
        .partsAutoSyncBound === "1"
    ) {
      return;
    }

    lectureEl.dataset
      .partsAutoSyncBound = "1";

    /*
     * The currently loaded lecture and
     * its loaded parts are considered
     * synchronized baseline.
     */
    lecturePartsAutoSyncLastText =
      String(
        lectureEl.value || ""
      );

    lectureEl.addEventListener(
      "input",
      () => {
        scheduleLecturePartsAutoSync({
          immediate: false,
          reason: "manual"
        });
      }
    );
  }


  // LESSON_SECTION_AI_EDITOR_FRONTEND_V1

  let lessonSectionAIState = null;


  function getLessonSectionData(
    target,
    partIndex = null
  ) {

    // LESSON_SECTION_EXTRA_TARGETS_V1

    if (target === "intro") {

      const textEl =
        el("lesson-special-intro-text");

      if (!textEl) {
        throw new Error(
          "Не знайдено текст вступу."
        );
      }

      return {
        target: "intro",
        partIndex: null,
        label: "Вступ",
        sectionTitle: "Telegram пост — вступ",
        currentText: textEl.value || "",
        contextBefore: "",
        contextAfter:
          el("lesson-lecture")?.value || "",
        targetElement: textEl,
        card: null
      };
    }


    if (target === "lecture_text") {

      const textEl =
        el("lesson-lecture");

      if (!textEl) {
        throw new Error(
          "Не знайдено загальний текст лекції."
        );
      }

      return {
        target: "lecture_text",
        partIndex: null,
        label: "Загальний текст лекції",
        sectionTitle: "Загальний текст лекції",
        currentText: textEl.value || "",
        contextBefore:
          el("lesson-special-intro-text")?.value || "",
        contextAfter:
          el("lesson-telegram-post")?.value || "",
        targetElement: textEl,
        card: null
      };
    }


    if (target === "telegram_post") {

      const textEl =
        el("lesson-telegram-post");

      if (!textEl) {
        throw new Error(
          "Не знайдено Telegram-пост."
        );
      }

      const parts =
        collectLecturePartsFromEditor();

      return {
        target: "telegram_post",
        partIndex: null,
        label: "Telegram-пост",
        sectionTitle: "Telegram-пост",
        currentText: textEl.value || "",
        contextBefore:
          parts.length
            ? parts[parts.length - 1].text
            : (el("lesson-lecture")?.value || ""),
        contextAfter: "",
        targetElement: textEl,
        card: null
      };
    }

    if (target !== "lecture_part") {
      throw new Error(
        "Цей тип рубрики поки не підключений."
      );
    }

    const cards = Array.from(
      document.querySelectorAll(
        ".lecture-part-editor"
      )
    );

    const index = Number(partIndex);

    if (
      !Number.isInteger(index)
      || index < 0
      || index >= cards.length
    ) {
      throw new Error(
        "Не знайдено потрібну частину."
      );
    }

    const card = cards[index];

    const titleEl = card.querySelector(
      ".lecture-part-title"
    );

    const textEl = card.querySelector(
      ".lecture-part-text"
    );

    if (!textEl) {
      throw new Error(
        "Не знайдено текст частини."
      );
    }

    const beforeCard =
      index > 0
        ? cards[index - 1]
        : null;

    const afterCard =
      index < cards.length - 1
        ? cards[index + 1]
        : null;

    const beforeText =
      beforeCard?.querySelector(
        ".lecture-part-text"
      )?.value || "";

    const afterText =
      afterCard?.querySelector(
        ".lecture-part-text"
      )?.value || "";

    return {
      target: "lecture_part",
      partIndex: index,

      label:
        `Частина ${index + 1}`,

      sectionTitle:
        titleEl?.value.trim()
        || `Частина ${index + 1}`,

      currentText:
        textEl.value || "",

      contextBefore:
        beforeText,

      contextAfter:
        afterText,

      targetElement:
        textEl,

      card
    };
  }


  function openLessonSectionAIEditor({
    target,
    partIndex = null
  }) {

    let data;

    try {
      data = getLessonSectionData(
        target,
        partIndex
      );
    } catch (e) {
      alert(e.message);
      return;
    }

    if (!data.currentText.trim()) {
      alert(
        `Рубрика «${data.label}» порожня.`
      );
      return;
    }

    lessonSectionAIState = data;

    let modal =
      document.getElementById(
        "lesson-section-ai-modal"
      );

    if (!modal) {
      modal = document.createElement("div");
      modal.id = "lesson-section-ai-modal";
      document.body.appendChild(modal);
    }

    modal.style.cssText = `
      position:fixed;
      inset:0;
      z-index:100000;
      background:rgba(0,0,0,.45);
      display:flex;
      align-items:center;
      justify-content:center;
      padding:20px;
      box-sizing:border-box;
    `;

    modal.innerHTML = `
      <div
        style="
          width:min(760px,96vw);
          max-height:90vh;
          overflow:auto;
          background:#fff;
          border-radius:14px;
          padding:18px;
          box-shadow:0 20px 60px rgba(0,0,0,.25);
          box-sizing:border-box;
        "
      >

        <div
          style="
            display:flex;
            justify-content:space-between;
            align-items:center;
            gap:12px;
            margin-bottom:14px;
          "
        >

          <div>

            <div
              style="
                font-size:18px;
                font-weight:700;
              "
            >
              ✏️ AI-редагування:
              ${escapeHtml(data.label)}
            </div>

            <div
              class="muted"
              style="margin-top:4px;"
            >
              AI змінить тільки цю частину.
              Решта уроку залишиться без змін.
            </div>

          </div>

          <button
            type="button"
            id="lesson-section-ai-close"
          >
            ✕
          </button>

        </div>


        <label
          style="
            display:block;
            font-weight:700;
            margin-bottom:6px;
          "
        >
          Що потрібно змінити?
        </label>


        <textarea
          id="lesson-section-ai-instruction"
          style="
            width:100%;
            min-height:150px;
            box-sizing:border-box;
            resize:vertical;
          "
          placeholder="Наприклад: додай приклад, прибери повтори або розкрий цю думку глибше."
        ></textarea>


        
        <div
          id="lesson-section-ai-comparison"
          style="
            margin-top:14px;
            display:grid;
            gap:10px;
          "
        >
          <div
            style="
              padding:10px;
              border:1px solid #e5e7eb;
              border-radius:10px;
            "
          >
            <div
              style="
                font-weight:700;
                margin-bottom:6px;
              "
            >
              Було:
            </div>

            <textarea id="lesson-section-ai-before" aria-label="Редагувати вихідний текст" style="width:100%;min-height:180px;box-sizing:border-box;resize:vertical;font-size:13px;line-height:1.5;">${escapeHtml(data.currentText)}</textarea>
          </div>

          <div
            style="
              padding:10px;
              border:1px solid #e5e7eb;
              border-radius:10px;
            "
          >
            <div
              style="
                font-weight:700;
                margin-bottom:6px;
              "
            >
              Стало:
            </div>

            <textarea id="lesson-section-ai-after" aria-label="Редагувати кінцевий текст" placeholder="Тут з’явиться результат AI, або введи текст вручну" style="width:100%;min-height:260px;box-sizing:border-box;resize:vertical;font-size:13px;line-height:1.55;"></textarea>
          </div>
        </div>

        <div
          id="lesson-section-ai-result-status"
          class="muted"
          style="
            margin-top:10px;
            min-height:20px;
          "
        ></div>



        <div
          style="
            display:flex;
            justify-content:flex-end;
            gap:8px;
            margin-top:16px;
          "
        >

          <button
            type="button"
            id="lesson-section-ai-cancel"
          >
            Закрити
          </button>

          <button
            type="button"
            id="lesson-section-ai-save"
            style="
              font-weight:700;
            "
          >
            💾 Зберегти
          </button>

          <button
            type="button"
            id="lesson-section-ai-submit"
          >
            ✨ Відредагувати AI
          </button>

        </div>

      </div>
    `;

    // MANUAL_SECTION_AI_EDIT_V1: all section types use this shared dialog.
    const manualBefore = modal.querySelector('#lesson-section-ai-before');
    const manualAfter = modal.querySelector('#lesson-section-ai-after');
    let manualLastEdited = 'before';
    manualBefore?.addEventListener('input', () => { manualLastEdited = 'before'; });
    manualAfter?.addEventListener('input', () => { manualLastEdited = 'after'; });
    const applyManualText = () => {
      const state = lessonSectionAIState;
      if (!state?.targetElement) return;
      const candidate = manualLastEdited === 'after' ? manualAfter : manualBefore;
      if (!candidate) return;
      const value = candidate.value;
      if (state.targetElement.value === value) return;
      state.targetElement.value = value;
      state.targetElement.dispatchEvent(new Event('input', {bubbles:true}));
      if (typeof markLessonSectionDirty === 'function') {
        markLessonSectionDirty(state.targetElement);
      }
      const count = state.targetElement.closest?.('.lecture-part-editor')
        ?.querySelector('.lecture-part-length');
      if (count) count.textContent = `${value.length} символів`;
      lessonSectionAIState = {...state, currentText:value};
    };
    // Capture before existing save / AI handlers read constructor field.
    modal.querySelector('#lesson-section-ai-save')?.addEventListener('click', applyManualText, true);
    modal.querySelector('#lesson-section-ai-submit')?.addEventListener('click', applyManualText, true);



    const close = () => {
      const targetEl =
        lessonSectionAIState?.targetElement || null;

      modal.style.display = "none";
      lessonSectionAIState = null;

      if (targetEl) {
        setTimeout(() => {
          targetEl.scrollIntoView({
            behavior: "smooth",
            block: "center"
          });

          try {
            targetEl.focus({
              preventScroll: true
            });
          } catch (_) {
            targetEl.focus();
          }
        }, 60);
      }
    };


    document.getElementById(
      "lesson-section-ai-close"
    ).onclick = close;


    document.getElementById(
      "lesson-section-ai-cancel"
    ).onclick = close;


    modal.onclick = e => {
      if (e.target === modal) {
        close();
      }
    };


    document.getElementById(
      "lesson-section-ai-save"
    ).onclick =
      saveLessonSectionFromAIModal;

    document.getElementById(
      "lesson-section-ai-submit"
    ).onclick =
      submitLessonSectionAIEditPersistent;


    setTimeout(() => {
      document.getElementById(
        "lesson-section-ai-instruction"
      )?.focus();
    }, 0);
  }



  // LESSON_AI_MODAL_DIFF_V3

  function lessonDiffTokens(text) {
    return String(text ?? "")
      .split(/(\s+)/)
      .filter(token => token !== "");
  }


  // PRECISE_AI_DIFF_FINAL_V3
  function buildLessonHighlightedDiff(
    beforeText,
    afterText
  ) {
    const beforeRaw =
      String(beforeText ?? "");

    const afterRaw =
      String(afterText ?? "");

    if (beforeRaw === afterRaw) {
      return escapeHtml(afterRaw);
    }

    /*
     * Tokenize into WORDS, whitespace and punctuation.
     *
     * This is important:
     * the previous version split only on whitespace,
     * so punctuation changes could make large regions
     * look different.
     */
    const tokenize = text => {
      return (
        String(text ?? "")
          .match(
            /[\p{L}\p{N}]+(?:['’ʼ-][\p{L}\p{N}]+)*|\s+|[^\s\p{L}\p{N}]/gu
          )
        || []
      );
    };

    const before =
      tokenize(beforeRaw);

    const after =
      tokenize(afterRaw);

    const mark = text => {
      if (!text) return "";

      return (
        '<mark style="' +
        'background:#fff19d;' +
        'padding:1px 2px;' +
        'border-radius:3px;' +
        '">' +
        escapeHtml(text) +
        '</mark>'
      );
    };

    /*
     * Common prefix.
     */
    let prefix = 0;

    while (
      prefix < before.length
      && prefix < after.length
      && before[prefix] === after[prefix]
    ) {
      prefix++;
    }

    /*
     * Common suffix.
     *
     * This immediately solves the common case:
     * AI changes one word/sentence in a long lecture.
     */
    let beforeEnd =
      before.length - 1;

    let afterEnd =
      after.length - 1;

    while (
      beforeEnd >= prefix
      && afterEnd >= prefix
      && before[beforeEnd] === after[afterEnd]
    ) {
      beforeEnd--;
      afterEnd--;
    }

    const prefixHtml =
      escapeHtml(
        after
          .slice(0, prefix)
          .join("")
      );

    const suffixHtml =
      escapeHtml(
        after
          .slice(afterEnd + 1)
          .join("")
      );

    const oldMiddle =
      before.slice(
        prefix,
        beforeEnd + 1
      );

    const newMiddle =
      after.slice(
        prefix,
        afterEnd + 1
      );

    /*
     * Nothing new in "Стало":
     * AI only deleted something.
     */
    if (!newMiddle.length) {
      return (
        prefixHtml
        + suffixHtml
      );
    }

    /*
     * For a small changed region use exact LCS.
     * Crucially, LCS is calculated ONLY for
     * the changed middle, never for the entire
     * long lecture.
     */
    const n =
      oldMiddle.length;

    const m =
      newMiddle.length;

    if (
      n <= 500
      && m <= 500
      && n * m <= 120000
    ) {
      const dp =
        Array.from(
          { length: n + 1 },
          () =>
            new Uint16Array(
              m + 1
            )
        );

      for (
        let i = n - 1;
        i >= 0;
        i--
      ) {
        for (
          let j = m - 1;
          j >= 0;
          j--
        ) {
          dp[i][j] =
            oldMiddle[i]
              === newMiddle[j]
              ? dp[i + 1][j + 1] + 1
              : Math.max(
                  dp[i + 1][j],
                  dp[i][j + 1]
                );
        }
      }

      let i = 0;
      let j = 0;
      let middleHtml = "";

      while (j < m) {
        if (
          i < n
          && oldMiddle[i]
            === newMiddle[j]
        ) {
          middleHtml +=
            escapeHtml(
              newMiddle[j]
            );

          i++;
          j++;
          continue;
        }

        if (
          i < n
          && dp[i + 1][j]
            >= dp[i][j + 1]
        ) {
          /*
           * Deleted old token.
           * It does not exist in "Стало",
           * therefore show nothing.
           */
          i++;
          continue;
        }

        /*
         * Token exists only in the new
         * version -> actual addition/change.
         */
        middleHtml +=
          mark(
            newMiddle[j]
          );

        j++;
      }

      return (
        prefixHtml
        + middleHtml
        + suffixHtml
      );
    }

    /*
     * Large changed middle:
     *
     * NEVER highlight the whole lecture.
     * Search for unchanged local anchors
     * and highlight only new runs between them.
     */
    let i = 0;
    let j = 0;
    let middleHtml = "";

    const isWord = token =>
      /[\p{L}\p{N}]/u.test(
        String(token || "")
      );

    const anchorMatches = (
      ai,
      bj,
      length
    ) => {
      let words = 0;

      for (
        let k = 0;
        k < length;
        k++
      ) {
        if (
          oldMiddle[ai + k]
            === undefined
          || newMiddle[bj + k]
            === undefined
          || oldMiddle[ai + k]
            !== newMiddle[bj + k]
        ) {
          return false;
        }

        if (
          isWord(
            oldMiddle[ai + k]
          )
        ) {
          words++;
        }
      }

      return words >= 1;
    };

    const findAnchor = (
      fromI,
      fromJ
    ) => {
      const LOOK = 220;

      const maxI =
        Math.min(
          n,
          fromI + LOOK
        );

      const maxJ =
        Math.min(
          m,
          fromJ + LOOK
        );

      for (
        const length of [6, 5, 4, 3, 2]
      ) {
        let best = null;

        for (
          let ai = fromI;
          ai < maxI;
          ai++
        ) {
          for (
            let bj = fromJ;
            bj < maxJ;
            bj++
          ) {
            if (
              !anchorMatches(
                ai,
                bj,
                length
              )
            ) {
              continue;
            }

            const distance =
              (ai - fromI)
              + (bj - fromJ);

            if (
              !best
              || distance
                < best.distance
            ) {
              best = {
                ai,
                bj,
                distance
              };
            }
          }
        }

        if (best) {
          return best;
        }
      }

      return null;
    };

    while (
      i < n
      && j < m
    ) {
      if (
        oldMiddle[i]
          === newMiddle[j]
      ) {
        middleHtml +=
          escapeHtml(
            newMiddle[j]
          );

        i++;
        j++;
        continue;
      }

      const anchor =
        findAnchor(i, j);

      if (!anchor) {
        /*
         * Critical rule:
         * this marks ONLY the unresolved
         * changed middle — never prefix/suffix
         * and therefore never the whole lecture
         * just because it is long.
         */
        middleHtml +=
          mark(
            newMiddle
              .slice(j)
              .join("")
          );

        break;
      }

      const inserted =
        newMiddle
          .slice(
            j,
            anchor.bj
          )
          .join("");

      if (inserted) {
        middleHtml +=
          mark(inserted);
      }

      i =
        anchor.ai;

      j =
        anchor.bj;
    }

    if (
      j < m
    ) {
      middleHtml +=
        mark(
          newMiddle
            .slice(j)
            .join("")
        );
    }

    return (
      prefixHtml
      + middleHtml
      + suffixHtml
    );
  }


  async function saveLessonSectionFromAIModal() {
    const state =
      lessonSectionAIState;

    if (!state) return;

    const saveBtn =
      document.getElementById(
        "lesson-section-ai-save"
      );

    const statusEl =
      document.getElementById(
        "lesson-section-ai-result-status"
      );

    const oldButtonText =
      saveBtn?.textContent || "";

    try {
      if (saveBtn) {
        saveBtn.disabled = true;
        saveBtn.textContent =
          "⏳ Зберігаю...";
      }

      if (statusEl) {
        statusEl.textContent =
          "⏳ Зберігаю поточну версію...";
      }

      /*
       * INTRO has its own existing
       * persistence function.
       */
      if (
        state.target === "intro"
      ) {
        if (
          typeof saveSpecialPost
          !== "function"
        ) {
          throw new Error(
            "Функція збереження вступу не знайдена."
          );
        }

        await saveSpecialPost(
          "intro"
        );

      /*
       * Normal constructor sections use
       * the same existing save function
       * as their main 💾 buttons.
       */
      } else if (
        state.target === "lecture_text"
        || state.target === "telegram_post"
        || state.target === "lecture_part"
      ) {
        if (
          typeof saveLessonSectionManual
          !== "function"
        ) {
          throw new Error(
            "Функція збереження секції не знайдена."
          );
        }

        await saveLessonSectionManual(
          state.target,
          state.partIndex,
          saveBtn
        );

      } else {
        throw new Error(
          "Цей тип секції поки не підтримує збереження з AI-модалки."
        );
      }

      /*
       * Modal stays open after SAVE.
       */
      if (statusEl) {
        statusEl.textContent =
          "✅ Поточну версію збережено. Можеш продовжувати редагування.";
      }

      /*
       * Refresh state text from the actual
       * constructor field after save.
       */
      if (
        state.targetElement
      ) {
        lessonSectionAIState = {
          ...state,
          currentText:
            state.targetElement.value || ""
        };
      }

    } catch (e) {
      console.error(
        "[AI modal direct save]",
        e
      );

      if (statusEl) {
        statusEl.textContent =
          "❌ Помилка збереження: "
          + e.message;
      }

      alert(
        "Помилка збереження: "
        + e.message
      );

    } finally {
      if (saveBtn) {
        saveBtn.disabled = false;
        saveBtn.textContent =
          oldButtonText || "💾 Зберегти";
      }
    }
  }


  async function submitLessonSectionAIEditPersistent() {
    const previousState =
      lessonSectionAIState;

    if (!previousState) return;

    const instructionEl =
      document.getElementById(
        "lesson-section-ai-instruction"
      );

    const submitBtn =
      document.getElementById(
        "lesson-section-ai-submit"
      );

    const statusEl =
      document.getElementById(
        "lesson-section-ai-result-status"
      );

    const beforeEl =
      document.getElementById(
        "lesson-section-ai-before"
      );

    const afterEl =
      document.getElementById(
        "lesson-section-ai-after"
      );

    const instruction =
      instructionEl?.value.trim() || "";

    if (!instruction) {
      alert(
        "Напиши, що саме потрібно змінити."
      );

      instructionEl?.focus();
      return;
    }

    /*
     * Read current constructor value again.
     * Important for second/third AI pass.
     */
    let state;

    try {
      state =
        getLessonSectionData(
          previousState.target,
          previousState.partIndex
        );

    } catch (e) {
      alert(e.message);
      return;
    }

    const beforeText =
      state.targetElement?.value
      || state.currentText
      || "";

    const oldButtonText =
      submitBtn?.textContent || "";

    try {
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent =
          "⏳ AI редагує...";
      }

      if (statusEl) {
        statusEl.textContent =
          "⏳ Редагую тільки цю частину...";
      }

      const payload = {
        course_key:
          currentCourseKey,

        lesson_no:
          currentLessonNo,

        target:
          state.target,

        part_index:
          state.partIndex,

        section_title:
          state.sectionTitle,

        title:
          el("lesson-title")?.value || "",

        topic:
          el("lesson-topic")?.value || "",

        instruction,

        current_text:
          beforeText,

        context_before:
          state.contextBefore || "",

        context_after:
          state.contextAfter || ""
      };

      const data =
        await apiPost(
          API + "/lesson/edit-section",
          payload
        );

      const newText =
        String(
          data.text || ""
        );

      if (!newText.trim()) {
        throw new Error(
          "AI повернув порожній текст."
        );
      }

      /*
       * Main constructor receives clean text.
       * NO yellow highlighting there.
       */
      state.targetElement.value =
        newText;

      /*
       * Full lecture is the source of truth.
       * AI changed it -> immediately rebuild
       * semantic parts from this new version.
       */
      if (
        state.target ===
        "lecture_text"
      ) {
        scheduleLecturePartsAutoSync({
          immediate: true,
          reason: "ai"
        });
      }

      if (
        typeof markLessonSectionDirty
        === "function"
      ) {
        markLessonSectionDirty(
          state.targetElement
        );
      }

      const card =
        state.targetElement.closest?.(
          ".lecture-part-editor"
        );

      const len =
        card?.querySelector(
          ".lecture-part-length"
        );

      if (len) {
        len.textContent =
          `${newText.length} символів`;
      }

      /*
       * Highlight only inside modal.
       */
      if (beforeEl) {
        beforeEl.value = beforeText;
      }

      if (afterEl) {
        afterEl.value = newText;
        afterEl.dispatchEvent(new Event('input', {bubbles:true}));
      }

      lessonSectionAIState = {
        ...state,
        currentText:
          newText
      };

      if (statusEl) {
        statusEl.textContent =
          "✅ Застосовано. Жовтим показані зміни. Можеш дати ще одну команду.";
      }

      /*
       * Modal stays OPEN.
       */
      if (instructionEl) {
        instructionEl.value = "";

        setTimeout(
          () => instructionEl.focus(),
          0
        );
      }

    } catch (e) {
      console.error(
        "[persistent section AI]",
        e
      );

      if (statusEl) {
        statusEl.textContent =
          "❌ " + e.message;
      }

      alert(
        "Помилка AI-редагування: "
        + e.message
      );

    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent =
          oldButtonText;
      }
    }
  }


  // =========================================================
  // MICRO AI EDIT — SELECTED TEXT ONLY
  // =========================================================

  let lessonSelectionAIState = null;
  let lessonSelectionAIButton = null;


  function isLessonAISelectableField(
    field
  ) {
    if (!field) return false;

    if (
      field.id ===
        "lesson-special-intro-text"
      || field.id ===
        "lesson-special-conclusion-text"
      || field.id ===
        "lesson-lecture"
      || field.id ===
        "lesson-telegram-post"
    ) {
      return true;
    }

    return field.classList?.contains(
      "lecture-part-text"
    );
  }


  function hideLessonSelectionAIButton() {
    if (lessonSelectionAIButton) {
      lessonSelectionAIButton.style.display =
        "none";
    }
  }


  function ensureLessonSelectionAIButton() {
    if (lessonSelectionAIButton) {
      return lessonSelectionAIButton;
    }

    const btn =
      document.createElement("button");

    btn.type = "button";

    btn.id =
      "lesson-selection-ai-floating-btn";

    btn.textContent =
      "✨ AI";

    btn.style.cssText = `
      position:fixed;
      z-index:100001;
      display:none;
      padding:6px 11px;
      border:1px solid #d1d5db;
      border-radius:999px;
      background:#fff;
      box-shadow:0 8px 24px rgba(0,0,0,.20);
      font-size:13px;
      font-weight:700;
      cursor:pointer;
    `;

    btn.addEventListener(
      "mousedown",
      event => {
        event.preventDefault();
      }
    );

    btn.addEventListener(
      "click",
      event => {
        event.preventDefault();
        event.stopPropagation();

        if (
          lessonSelectionAIState
        ) {
          openLessonSelectionAIModal();
        }
      }
    );

    document.body.appendChild(btn);

    lessonSelectionAIButton = btn;

    return btn;
  }


  function captureLessonTextSelection(
    field,
    mouseEvent = null
  ) {
    if (
      !isLessonAISelectableField(
        field
      )
    ) {
      return;
    }

    const start =
      Number(field.selectionStart);

    const end =
      Number(field.selectionEnd);

    if (
      !Number.isInteger(start)
      || !Number.isInteger(end)
      || end <= start
    ) {
      hideLessonSelectionAIButton();
      return;
    }

    const selectedText =
      field.value.slice(
        start,
        end
      );

    if (!selectedText.trim()) {
      hideLessonSelectionAIButton();
      return;
    }

    const fullText =
      field.value || "";

    lessonSelectionAIState = {
      field,
      start,
      end,
      selectedText,

      contextBefore:
        fullText.slice(
          Math.max(
            0,
            start - 1800
          ),
          start
        ),

      contextAfter:
        fullText.slice(
          end,
          Math.min(
            fullText.length,
            end + 1800
          )
        )
    };

    const btn =
      ensureLessonSelectionAIButton();

    const rect =
      field.getBoundingClientRect();

    let x =
      mouseEvent?.clientX
      ?? (rect.right - 60);

    let y =
      mouseEvent?.clientY
      ?? (rect.top + 8);

    x = Math.max(
      8,
      Math.min(
        window.innerWidth - 78,
        x + 8
      )
    );

    y = Math.max(
      8,
      Math.min(
        window.innerHeight - 45,
        y + 8
      )
    );

    btn.style.left =
      `${x}px`;

    btn.style.top =
      `${y}px`;

    btn.style.display =
      "block";
  }


  function closeLessonSelectionAIModal() {
    const modal =
      document.getElementById(
        "lesson-selection-ai-modal"
      );

    const state =
      lessonSelectionAIState;

    if (modal) {
      modal.style.display =
        "none";
    }

    hideLessonSelectionAIButton();

    if (state?.field) {
      setTimeout(() => {
        state.field.scrollIntoView({
          behavior: "smooth",
          block: "center"
        });

        state.field.focus();

        try {
          state.field.setSelectionRange(
            state.start,
            state.end
          );
        } catch (_) {}
      }, 50);
    }
  }


  function openLessonSelectionAIModal() {
    const state =
      lessonSelectionAIState;

    if (!state) return;

    hideLessonSelectionAIButton();

    let modal =
      document.getElementById(
        "lesson-selection-ai-modal"
      );

    if (!modal) {
      modal =
        document.createElement("div");

      modal.id =
        "lesson-selection-ai-modal";

      document.body.appendChild(
        modal
      );
    }

    modal.style.cssText = `
      position:fixed;
      inset:0;
      z-index:100002;
      background:rgba(0,0,0,.38);
      display:flex;
      align-items:center;
      justify-content:center;
      padding:20px;
      box-sizing:border-box;
    `;

    modal.innerHTML = `
      <div
        style="
          width:min(560px,96vw);
          max-height:90vh;
          overflow:auto;
          background:#fff;
          border-radius:14px;
          padding:16px;
          box-shadow:0 20px 60px rgba(0,0,0,.28);
          box-sizing:border-box;
        "
      >
        <div
          style="
            display:flex;
            justify-content:space-between;
            align-items:center;
            gap:10px;
          "
        >
          <div
            style="
              font-size:17px;
              font-weight:700;
            "
          >
            ✨ AI — виділений фрагмент
          </div>

          <button
            type="button"
            id="lesson-selection-ai-close"
          >
            ✕
          </button>
        </div>

        <div
          style="
            margin-top:12px;
            padding:10px;
            border:1px solid #e5e7eb;
            border-radius:10px;
          "
        >
          <div
            style="
              font-weight:700;
              margin-bottom:5px;
            "
          >
            Було:
          </div>

          <div
            id="lesson-selection-ai-before"
            style="
              white-space:pre-wrap;
            "
          >${escapeHtml(state.selectedText)}</div>
        </div>

        <div
          id="lesson-selection-ai-after-box"
          style="
            display:none;
            margin-top:10px;
            padding:10px;
            border:1px solid #e5e7eb;
            border-radius:10px;
          "
        >
          <div
            style="
              font-weight:700;
              margin-bottom:5px;
            "
          >
            Стало:
          </div>

          <div
            id="lesson-selection-ai-after"
            style="
              white-space:pre-wrap;
              line-height:1.5;
            "
          ></div>
        </div>

        <label
          style="
            display:block;
            margin-top:14px;
            margin-bottom:6px;
            font-weight:700;
          "
        >
          Що змінити?
        </label>

        <textarea
          id="lesson-selection-ai-instruction"
          style="
            width:100%;
            min-height:100px;
            resize:vertical;
            box-sizing:border-box;
          "
          placeholder="Наприклад: заміни це слово; скажи простіше; переформулюй природніше."
        ></textarea>

        <div
          id="lesson-selection-ai-status"
          class="muted"
          style="
            min-height:20px;
            margin-top:10px;
          "
        ></div>

        <div
          style="
            display:flex;
            justify-content:flex-end;
            gap:8px;
            margin-top:12px;
          "
        >
          <button
            type="button"
            id="lesson-selection-ai-cancel"
          >
            Закрити
          </button>

          <button
            type="button"
            id="lesson-selection-ai-submit"
          >
            ✨ Замінити AI
          </button>
        </div>
      </div>
    `;

    document.getElementById(
      "lesson-selection-ai-close"
    ).onclick =
      closeLessonSelectionAIModal;

    document.getElementById(
      "lesson-selection-ai-cancel"
    ).onclick =
      closeLessonSelectionAIModal;

    document.getElementById(
      "lesson-selection-ai-submit"
    ).onclick =
      submitLessonSelectionAIEdit;

    setTimeout(() => {
      document.getElementById(
        "lesson-selection-ai-instruction"
      )?.focus();
    }, 0);
  }


  async function submitLessonSelectionAIEdit() {
    const state =
      lessonSelectionAIState;

    if (!state) return;

    const field =
      state.field;

    const instructionEl =
      document.getElementById(
        "lesson-selection-ai-instruction"
      );

    const submitBtn =
      document.getElementById(
        "lesson-selection-ai-submit"
      );

    const statusEl =
      document.getElementById(
        "lesson-selection-ai-status"
      );

    const instruction =
      instructionEl?.value.trim() || "";

    if (!instruction) {
      alert(
        "Напиши, що потрібно змінити."
      );

      instructionEl?.focus();
      return;
    }

    /*
     * Guard:
     * selected source must still be identical.
     */
    const currentSelected =
      field.value.slice(
        state.start,
        state.end
      );

    if (
      currentSelected !==
      state.selectedText
    ) {
      alert(
        "Текст уже змінився після виділення. Виділи потрібний фрагмент ще раз."
      );

      return;
    }

    const oldButtonText =
      submitBtn?.textContent || "";

    try {
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent =
          "⏳ Замінюю...";
      }

      if (statusEl) {
        statusEl.textContent =
          "⏳ AI редагує тільки виділений фрагмент...";
      }

      const data =
        await apiPost(
          API + "/lesson/edit-selection",
          {
            course_key:
              currentCourseKey,

            lesson_no:
              Number(currentLessonNo),

            title:
              el("lesson-title")?.value || "",

            topic:
              el("lesson-topic")?.value || "",

            selected_text:
              state.selectedText,

            instruction,

            context_before:
              state.contextBefore || "",

            context_after:
              state.contextAfter || ""
          }
        );

      const replacement =
        String(
          data.replacement || ""
        );

      if (!replacement.trim()) {
        throw new Error(
          "AI повернув порожню заміну."
        );
      }

      const originalSelection =
        state.selectedText;

      const before =
        field.value.slice(
          0,
          state.start
        );

      const after =
        field.value.slice(
          state.end
        );

      /*
       * Physical replacement of selected range only.
       */
      field.value =
        before
        + replacement
        + after;

      /*
       * Micro-AI changed a fragment
       * of the full lecture.
       */
      if (
        field.id ===
        "lesson-lecture"
      ) {
        scheduleLecturePartsAutoSync({
          immediate: true,
          reason: "ai"
        });
      }

      const newStart =
        state.start;

      const newEnd =
        newStart
        + replacement.length;

      if (
        typeof markLessonSectionDirty
        === "function"
      ) {
        markLessonSectionDirty(
          field
        );
      }

      const card =
        field.closest?.(
          ".lecture-part-editor"
        );

      const len =
        card?.querySelector(
          ".lecture-part-length"
        );

      if (len) {
        len.textContent =
          `${field.value.length} символів`;
      }

      /*
       * Yellow highlighting ONLY in mini modal.
       */
      const beforePreview =
        document.getElementById(
          "lesson-selection-ai-before"
        );

      const afterBox =
        document.getElementById(
          "lesson-selection-ai-after-box"
        );

      const afterPreview =
        document.getElementById(
          "lesson-selection-ai-after"
        );

      if (beforePreview) {
        beforePreview.textContent =
          originalSelection;
      }

      if (afterBox) {
        afterBox.style.display =
          "block";
      }

      if (afterPreview) {
        afterPreview.innerHTML =
          buildLessonHighlightedDiff(
            originalSelection,
            replacement
          );
      }

      lessonSelectionAIState = {
        field,
        start:
          newStart,
        end:
          newEnd,

        selectedText:
          replacement,

        contextBefore:
          field.value.slice(
            Math.max(
              0,
              newStart - 1800
            ),
            newStart
          ),

        contextAfter:
          field.value.slice(
            newEnd,
            Math.min(
              field.value.length,
              newEnd + 1800
            )
          )
      };

      if (statusEl) {
        statusEl.textContent =
          "✅ Замінено. Жовтим показана зміна. Можеш редагувати цей фрагмент ще раз.";
      }

      /*
       * Mini modal also stays OPEN.
       */
      if (instructionEl) {
        instructionEl.value = "";
        instructionEl.focus();
      }

    } catch (e) {
      console.error(
        "[selection AI]",
        e
      );

      if (statusEl) {
        statusEl.textContent =
          "❌ " + e.message;
      }

      alert(
        "Помилка точкового AI-редагування: "
        + e.message
      );

    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent =
          oldButtonText;
      }
    }
  }


  function bindLessonSelectionAI() {
    if (
      document.body.dataset
        .lessonSelectionAiBound
      === "1"
    ) {
      return;
    }

    document.body.dataset
      .lessonSelectionAiBound =
      "1";

    /*
     * Mouse selection.
     */
    document.addEventListener(
      "mouseup",
      event => {
        const field =
          event.target;

        if (
          isLessonAISelectableField(
            field
          )
        ) {
          setTimeout(
            () => {
              captureLessonTextSelection(
                field,
                event
              );
            },
            0
          );
        }
      }
    );

    /*
     * Keyboard selection.
     */
    document.addEventListener(
      "keyup",
      event => {
        const field =
          event.target;

        if (
          isLessonAISelectableField(
            field
          )
          && (
            event.shiftKey
            || event.key === "ArrowLeft"
            || event.key === "ArrowRight"
            || event.key === "ArrowUp"
            || event.key === "ArrowDown"
          )
        ) {
          setTimeout(
            () => {
              captureLessonTextSelection(
                field,
                null
              );
            },
            0
          );
        }
      }
    );

    /*
     * Hide floating button after click elsewhere.
     */
    document.addEventListener(
      "mousedown",
      event => {
        if (
          event.target?.id ===
          "lesson-selection-ai-floating-btn"
        ) {
          return;
        }

        if (
          event.target?.closest?.(
            "#lesson-selection-ai-modal"
          )
        ) {
          return;
        }

        hideLessonSelectionAIButton();
      }
    );
  }


  async function submitLessonSectionAIEdit() {

    const state =
      lessonSectionAIState;

    if (!state) return;

    const instructionEl =
      document.getElementById(
        "lesson-section-ai-instruction"
      );

    const submitBtn =
      document.getElementById(
        "lesson-section-ai-submit"
      );

    const instruction =
      instructionEl?.value.trim()
      || "";

    if (!instruction) {
      alert(
        "Напиши, що саме потрібно змінити."
      );

      instructionEl?.focus();
      return;
    }

    try {

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent =
          "⏳ AI редагує...";
      }

      showStatus(
        `⏳ AI редагує тільки «${state.label}»...`
      );

      const payload = {
        course_key:
          currentCourseKey,

        lesson_no:
          currentLessonNo,

        target:
          state.target,

        part_index:
          state.partIndex,

        section_title:
          state.sectionTitle,

        title:
          el("lesson-title")?.value || "",

        topic:
          el("lesson-topic")?.value || "",

        instruction,

        current_text:
          state.targetElement?.value
          || state.currentText,

        context_before:
          state.contextBefore || "",

        context_after:
          state.contextAfter || ""
      };

      const data =
        await apiPost(
          API + "/lesson/edit-section",
          payload
        );

      if (!data.text) {
        throw new Error(
          "AI повернув порожній текст."
        );
      }

      /*
       * CRITICAL:
       * replace ONLY selected section.
       */
      state.targetElement.value =
        data.text;

      state.targetElement.dispatchEvent(
        new Event(
          "input",
          { bubbles: true }
        )
      );

      const len =
        state.card?.querySelector(
          ".lecture-part-length"
        );

      if (len) {
        len.textContent =
          `${data.text.length} символів`;
      }

      const modal =
        document.getElementById(
          "lesson-section-ai-modal"
        );

      if (modal) {
        modal.style.display = "none";
      }

      lessonSectionAIState = null;

      showStatus(
        `✅ «${state.label}» відредаговано. ` +
        `Інші частини уроку не змінювалися. ` +
        `Перевір і збережи урок.`
      );

    } catch (e) {

      console.error(
        "[Lesson section AI edit]",
        e
      );

      showStatus(
        "❌ Помилка AI-редагування: "
        + e.message,
        true
      );

      alert(
        "Помилка AI-редагування: "
        + e.message
      );

    } finally {

      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent =
          "✨ Відредагувати AI";
      }

    }
  }


  document.addEventListener(
    "click",
    function (event) {

      const btn =
        event.target.closest(
          ".lesson-extra-section-ai-edit-btn"
        );

      if (!btn) return;

      openLessonSectionAIEditor({
        target: btn.dataset.sectionTarget,
        partIndex: null
      });
    }
  );


  /*
   * Event delegation.
   * Працює навіть після повторного renderLecturePartsEditor().
   */
  document.addEventListener(
    "click",
    function (event) {

      const btn =
        event.target.closest(
          ".lesson-section-ai-edit-btn"
        );

      if (!btn) return;

      const partIndex =
        Number(
          btn.dataset.partIndex
        );

      openLessonSectionAIEditor({
        target: "lecture_part",
        partIndex
      });
    }
  );



  // AI_LESSON_TEXT_EDITOR_V1
  async function editLessonAI() {
    const btn = el("lesson-edit-ai-btn");
    const lectureEl = el("lesson-lecture");
    const telegramEl = el("lesson-telegram-post");
    const promptEl = el("lesson-ai-prompt");

    try {
      const currentText = lectureEl?.value || "";
      const instruction = promptEl?.value || "";

      if (!currentText.trim()) {
        alert(
          "Поле «Текст лекції» порожнє. Спочатку створи або введи текст."
        );
        return;
      }

      if (!instruction.trim()) {
        alert(
          "У полі AI prompt напиши, що саме треба змінити."
        );
        return;
      }

      const payload = {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        part_no: Number(currentPartNo || 1),
        title: el("lesson-title")?.value || "",
        topic: el("lesson-topic")?.value || "",
        ai_prompt: instruction,
        current_lecture_text: currentText
      };

      if (btn) {
        btn.disabled = true;
        btn.textContent = "⏳ AI редагує...";
      }

      showStatus(
        "⏳ AI редагує поточний текст лекції..."
      );

      const data = await apiPost(
        API + "/lesson/edit-ai",
        payload
      );

      if (!data.lecture_text) {
        throw new Error(
          "AI повернув порожній текст лекції"
        );
      }

      if (!data.telegram_post_text) {
        throw new Error(
          "AI повернув порожній Telegram-пост"
        );
      }

      /*
       * PREVIEW ONLY.
       * Update both fields in the form.
       * Nothing is written to DB until user clicks Save.
       */
      lectureEl.value = data.lecture_text;

      if (telegramEl) {
        telegramEl.value = data.telegram_post_text;
      }

      renderLecturePartsEditor(
        Array.isArray(data.lecture_parts)
          ? data.lecture_parts
          : []
      );

      showStatus(
        "✅ Лекцію і Telegram-пост оновлено AI. " +
        "Перевір результат і натисни «💾 Зберегти пост»."
      );

    } catch (e) {
      console.error(
        "[Courses AI edit error]",
        e
      );

      showStatus(
        "❌ AI edit error: " + e.message,
        true
      );

      alert(
        "AI edit error: " + e.message
      );

    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent =
          "✏️ Редагувати текст AI";
      }
    }
  }


  async function generateLessonAI() {
    const btn = el("lesson-generate-btn");

    try {
      const payload = {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        title: el("lesson-title")?.value || "",
        topic: el("lesson-topic")?.value || "",
        ai_prompt: el("lesson-ai-prompt")?.value || ""
      };

      if (!payload.ai_prompt.trim()) {
        alert("Спочатку заповни поле “Опис уроку / завдання для AI”.");
        return;
      }

      if (btn) {
        btn.disabled = true;
        btn.textContent = "⏳ Генерується...";
      }

      showStatus("⏳ AI генерує урок. Зачекай...");

      const data = await apiPost(API + "/lesson/generate", payload);

      console.log("[Courses AI generated]", data);

      const lectureEl = document.getElementById("lesson-lecture");
      const postEl = document.getElementById("lesson-telegram-post");

      if (!lectureEl) {
        throw new Error("Поле lesson-lecture не знайдено на фронті");
      }

      if (!postEl) {
        throw new Error("Поле lesson-telegram-post не знайдено на фронті");
      }

      lectureEl.value = data.lecture_text || "";
      postEl.value = data.telegram_post_text || "";

      renderLecturePartsEditor(
        Array.isArray(data.lecture_parts)
          ? data.lecture_parts
          : []
      );

      const saveUrl = Number(currentPartNo) === 1
        ? API + "/lesson/save"
        : API + "/lesson/part/save";

      const savePayload = {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        title: payload.title,
        topic: payload.topic,
        ai_prompt: payload.ai_prompt,
        lecture_text: lectureEl.value,
        lecture_parts_json: JSON.stringify(
          Array.isArray(data.lecture_parts)
            ? data.lecture_parts
            : []
        ),
        telegram_post_text: postEl.value,
        status: el("lesson-status")?.value || "draft"
      };

      if (Number(currentPartNo) > 1) {
        savePayload.part_no = currentPartNo;
      }

      await apiPost(saveUrl, savePayload);

      await openCourse(currentCourseKey);

      showStatus(
        "✅ AI пост " + currentPartNo +
        " згенеровано і збережено"
      );
    } catch (e) {
      console.error("[Courses AI generation error]", e);
      showStatus("❌ AI generation error: " + e.message, true);
      alert("AI generation error: " + e.message);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "🤖 Згенерувати урок AI";
      }
    }
  }


  async function saveLesson() {
    try {
      const payload = {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        title: el("lesson-title").value,
        topic: el("lesson-topic").value,
        ai_prompt: el("lesson-ai-prompt").value,
        lecture_text: el("lesson-lecture").value,
        lecture_parts_json: JSON.stringify(
          collectLecturePartsFromEditor()
        ),
        telegram_post_text: el("lesson-telegram-post").value,
        status: el("lesson-status").value
      };

      let url = API + "/lesson/save";

      if (Number(currentPartNo) > 1) {
        url = API + "/lesson/part/save";
        payload.part_no = currentPartNo;
      }

      await apiPost(url, payload);

      const keepLesson = currentLessonNo;
      const keepPart = currentPartNo;

      const data = await apiGet(
        API + "/" + encodeURIComponent(currentCourseKey)
      );

      currentCourse = data;
      currentLessonNo = keepLesson;
      currentPartNo = keepPart;

      renderLessonEditor(currentLessonNo);

      showStatus(
        "Пост " + currentPartNo +
        " збережено + backup оновлено"
      );

    } catch (e) {
      showStatus(
        "Помилка збереження поста: " + e.message,
        true
      );
    }
  }

  async function addLesson() {
    if (!currentCourseKey) return;

    const lessons = currentCourse?.lessons || [];
    const nextNo = lessons.length ? Math.max(...lessons.map(l => Number(l.lesson_no))) + 1 : 1;
    currentLessonNo = nextNo;
    currentPartNo = 1;

    try {
      await apiPost(API + "/lesson/save", {
        course_key: currentCourseKey,
        lesson_no: nextNo,
        title: "Урок " + nextNo,
        topic: "",
        ai_prompt: "",
        lecture_text: "",
        telegram_post_text: "",
        status: "draft"
      });
      await openCourse(currentCourseKey);
      // Keep the newly created lesson selected after openCourse resets selection.
      currentLessonNo = nextNo;
      currentPartNo = 1;
      renderLessonEditor(currentLessonNo);
      syncActiveLessonTabs();
      showStatus("Урок додано");
    } catch (e) {
      showStatus("Помилка додавання уроку: " + e.message, true);
    }
  }



  async function createLessonExcel() {
    if (!currentCourseKey || !currentLessonNo) return;

    try {
      await saveLesson();

      const data = await apiPost(API + "/lesson/create-excel", {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        part_no: currentPartNo,
        file_name:
          "lesson_" + currentLessonNo +
          "_part_" + currentPartNo +
          "_materials.xlsx"
      });

      await openCourse(currentCourseKey);
      showStatus("Excel створено: " + (data.file_name || ""));
    } catch (e) {
      showStatus("Помилка створення Excel: " + e.message, true);
      alert("Помилка Excel: " + e.message);
    }
  }


  async function sendCourseInviteToPlanner() {
    if (!currentCourseKey) return;

    try {
      await saveCourse();

      const data = await apiPost(API + "/invite/send-to-planner", {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo
      });

      showStatus("Запрошення відправлено в planner chat");
      openInviteCopyModal(data.invite_text || "");
    } catch (e) {
      showStatus("Помилка запрошення: " + e.message, true);
      alert("Помилка запрошення: " + e.message);
    }
  }



  function openInviteCopyModal(inviteText) {
    let modal = document.getElementById("invite-copy-modal");

    if (!modal) {
      modal = document.createElement("div");
      modal.id = "invite-copy-modal";
      modal.className = "excel-modal";
      document.body.appendChild(modal);
    }

    modal.style.display = "block";
    modal.style.left = modal.style.left || "160px";
    modal.style.top = modal.style.top || "120px";
    modal.style.width = modal.style.width || "640px";
    modal.style.height = modal.style.height || "460px";

    modal.innerHTML = `
      <div class="excel-modal-header" id="invite-copy-header">
        <b>📨 Запрошення для клієнта</b>
        <div>
          <button id="invite-copy-btn">📋 Скопіювати запрошення</button>
          <button id="invite-close-btn">✕</button>
        </div>
      </div>

      <div style="padding:12px;height:calc(100% - 48px);box-sizing:border-box;">
        <p style="margin:0 0 8px 0;color:#6b7280;">
          Цей текст можна скопіювати і відправити клієнту в Telegram.
        </p>
        <textarea id="invite-copy-text" style="width:100%;height:calc(100% - 48px);box-sizing:border-box;border:1px solid #d1d5db;border-radius:10px;padding:10px;font-size:14px;">${escapeHtml(inviteText)}</textarea>
      </div>

      <div class="excel-resize-handle" id="invite-copy-resize"></div>
    `;

    document.getElementById("invite-close-btn").onclick = () => {
      modal.style.display = "none";
    };

    document.getElementById("invite-copy-btn").onclick = async () => {
      const txt = document.getElementById("invite-copy-text").value;

      try {
        await navigator.clipboard.writeText(txt);
        showStatus("Запрошення скопійовано");
        document.getElementById("invite-copy-btn").textContent = "✅ Скопійовано";
        setTimeout(() => {
          const b = document.getElementById("invite-copy-btn");
          if (b) b.textContent = "📋 Скопіювати запрошення";
        }, 1500);
      } catch (e) {
        const ta = document.getElementById("invite-copy-text");
        ta.focus();
        ta.select();
        document.execCommand("copy");
        showStatus("Запрошення скопійовано");
      }
    };

    makeTablesManagerDraggable(modal, "invite-copy-header");
    makeTablesManagerResizable(modal, "invite-copy-resize");
  }




  // REGRESOLOG_BOT_LESSON_CATALOG_V1
  async function prepareLessonForBot() {
    if (!currentCourseKey || !currentLessonNo) {
      showStatus('Спочатку вибери урок.', true); return;
    }
    if (!confirm('Підготувати весь урок для особистого Telegram-бота? PDF будуть створені локально. Жодних повідомлень у Telegram не надсилатиметься.')) return;
    try {
      await saveLesson();
      const data = await apiPost(API + '/bot/lesson/prepare', {
        course_key: currentCourseKey, lesson_no: currentLessonNo
      });
      showStatus('✅ Урок ' + data.lesson_no + ' підготовлено для бота. PDF: ' + data.methodology_pdfs + ', матеріали: ' + data.assets + '. В Telegram нічого не відправлено.');
    } catch(e) { showStatus('Помилка підготовки уроку: ' + e.message, true); }
  }

  // CONTENT_AI_TELEGRAM_POST_V22
  async function publishPostV22() {
    const chatId = el('course-telegram-chat-id')?.value.trim() || '';
    if (!chatId) { alert('Вибери Telegram-канал і збережи курс.'); return; }
    const no = Number(currentPartNo);
    if (!confirm('Опублікувати пост ' + no + ' у Telegram із прикріпленим відео (якщо є)?\n\nЦе реальна відправка.')) return;
    const btn = el('lesson-post-publish-v22');
    if (btn) btn.disabled = true;
    try {
      await saveLesson();
      const d = await apiPost(API + '/publish/post-v22', {
        course_key: currentCourseKey, lesson_no: currentLessonNo,
        part_no: no, telegram_chat_id: chatId
      });
      showStatus('✅ Пост ' + no + ' відправлено. Telegram message_id=' + d.message_id + (d.conclusion_sent ? '. Висновок опубліковано.' : ''));
    } catch (e) { showStatus('❌ ' + e.message, true); alert(e.message); }
    finally { if (btn) btn.disabled = false; }
  }

  async function publishLesson() {
    const chatId = el("course-telegram-chat-id") ? el("course-telegram-chat-id").value.trim() : "";

    if (!chatId) {
      alert("Спочатку вибери Telegram канал у налаштуваннях курсу і збережи курс.");
      return;
    }

    if (!confirm('Опублікувати ВСЮ послідовність уроку в Telegram?\nВступ → відеолекція → пости → висновок → методички.')) return;

    try {
      await saveLesson();

      const data = await apiPost(API + "/publish/full-lesson-v24", {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        part_no: 1,
        telegram_chat_id: chatId
      });

      await openCourse(currentCourseKey);
      showStatus(
        "✅ Повний урок опубліковано. Нових повідомлень: " + data.sent_count
      );
    } catch (e) {
      showStatus("Помилка відправлення анонсу: " + e.message, true);
      alert("Помилка відправлення анонсу: " + e.message);
    }
  }



  async function uploadLessonImages(ev) {
    const files = Array.from(ev.target.files || []);
    if (!files.length) return;

    try {
      for (const file of files) {
        const fd = new FormData();
        fd.append("course_key", currentCourseKey);
        fd.append("lesson_no", currentLessonNo);
        fd.append("part_no", currentPartNo);
        fd.append("asset_type", "image");
        fd.append("file", file);

        const r = await fetch(API + "/assets/upload", {
          method: "POST",
          body: fd
        });

        const j = await r.json();
        if (!r.ok || j.ok === false) throw new Error(j.detail || j.error || "image upload error");
      }

      await openCourse(currentCourseKey);
      showStatus("Зображення завантажено + backup оновлено");
    } catch (e) {
      showStatus("Помилка upload зображення: " + e.message, true);
      alert("Помилка upload зображення: " + e.message);
    }
  }



  // COURSE_VIDEO_LECTURE_V1
  async function startVideoLecture() {
    if (Number(currentPartNo) !== 1) {
      alert('Створення лекції з основного відео доступне лише в першому пості уроку.');
      return;
    }
    if (!confirm('Розпізнати все основне відео через OpenAI? Це платний API-запит. Наявна лекція не зміниться.')) return;
    const btn = el('lesson-video-lecture-btn');
    const status = el('lesson-video-lecture-status');
    btn.disabled = true;
    try {
      const started = await apiPost(API + '/lecture/from-video/start', {
        course_key: currentCourseKey, lesson_no: currentLessonNo
      });
      const jobId = started.job_id;
      status.textContent = '🎙️ Транскрипція запущена. Можна залишити цю вкладку відкритою.';
      while (true) {
        await new Promise(resolve => setTimeout(resolve, 3000));
        const r = await apiGet(API + '/lecture/from-video/status/' + encodeURIComponent(jobId));
        if (r.status === 'error') throw new Error(r.error || 'Помилка транскрипції');
        if (r.status === 'done') {
          el('lesson-video-transcript').value = r.transcript || '';
          el('lesson-video-draft').value = r.draft_lecture || '';
          el('lesson-video-apply-btn').disabled = !r.draft_lecture;
          status.textContent = '✅ Готово. Перевірте текст і натисніть «Перенести в редактор лекції».';
          break;
        }
        status.textContent = r.status === 'drafting'
          ? '✍️ AI формує навчальну лекцію…'
          : '🎙️ Розпізнано фрагментів: ' + (r.progress || 0) + ' / ' + (r.total || '?');
      }
    } catch (e) {
      status.textContent = '❌ ' + e.message;
      alert('Не вдалося створити лекцію: ' + e.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function loadExistingVideoLecture() {
    if (Number(currentPartNo) !== 1) return;
    try {
      const r = await apiGet(API + '/lecture/from-video/result?course_key=' +
        encodeURIComponent(currentCourseKey) + '&lesson_no=' + encodeURIComponent(currentLessonNo));
      if (!r.result) return;
      el('lesson-video-transcript').value = r.result.transcript || '';
      el('lesson-video-draft').value = r.result.draft_lecture || '';
      el('lesson-video-apply-btn').disabled = !r.result.draft_lecture;
      el('lesson-video-lecture-status').textContent = 'Раніше створена транскрипція завантажена.';
    } catch (e) { console.warn('Cannot load saved video lecture', e); }
  }

  function applyVideoLecture() {
    const draft = el('lesson-video-draft')?.value || '';
    if (!draft.trim()) return;
    const target = el('lesson-lecture');
    if (!target) return;
    if (target.value.trim() && !confirm('У редакторі вже є текст. Замінити його попереднім переглядом?')) return;
    target.value = draft;
    target.dispatchEvent(new Event('input', {bubbles: true}));
    el('lesson-video-lecture-status').textContent = 'Текст перенесено. Натисніть «Зберегти текст» або «Зберегти пост».';
  }

  async function uploadLessonVideos(ev) {
    const files = Array.from(ev.target.files || []);
    if (!files.length) return;

    try {
      for (const file of files) {
        const fd = new FormData();
        fd.append("course_key", currentCourseKey);
        fd.append("lesson_no", currentLessonNo);
        fd.append("part_no", currentPartNo);
        fd.append("asset_type", "video");
        fd.append("file", file);

        const r = await fetch(API + "/assets/upload", {
          method: "POST",
          body: fd
        });

        const j = await r.json();
        if (!r.ok || j.ok === false) throw new Error(j.detail || j.error || "video upload error");
      }

      await openCourse(currentCourseKey);
      showStatus("Відео завантажено + backup оновлено");
    } catch (e) {
      showStatus("Помилка upload відео: " + e.message, true);
      alert("Помилка upload відео: " + e.message);
    }
  }


  async function uploadLessonFiles(ev) {
    const files = Array.from(ev.target.files || []);
    if (!files.length) return;

    try {
      for (const file of files) {
        const fd = new FormData();
        fd.append("course_key", currentCourseKey);
        fd.append("lesson_no", currentLessonNo);
        fd.append("part_no", currentPartNo);
        fd.append("asset_type", detectAssetType(file));
        fd.append("file", file);

        const r = await fetch(API + "/assets/upload", {
          method: "POST",
          body: fd
        });
        const j = await r.json();
        if (!r.ok || j.ok === false) throw new Error(j.detail || j.error || "upload error");
      }

      await openCourse(currentCourseKey);
      showStatus("Файли завантажено + backup оновлено");
    } catch (e) {
      showStatus("Помилка upload: " + e.message, true);
    }
  }

  function detectAssetType(file) {
    const name = (file.name || "").toLowerCase();
    const type = file.type || "";

    if (type.startsWith("image/")) return "image";
    if (type.startsWith("video/")) return "video";
    if (name.endsWith(".xlsx") || name.endsWith(".xls") || name.endsWith(".csv")) return "spreadsheet";
    if (name.endsWith(".pdf")) return "pdf";
    return "document";
  }

  async function pushCoursesToRender() {
    const btn = el("courses-global-render-sync-btn");
    const originalText = btn ? btn.textContent : "🚀 На Render";

    if (btn) {
      btn.disabled = true;
      btn.textContent = "⏳ Синхронізація...";
    }

    try {
      showStatus("⏳ Local → Render: синхронізація курсів...");

      const data = await apiPost(API + "/sync/push_to_render", {});

      if (!data || !data.ok) {
        let message = "Render sync failed";

        if (data && data.error) {
          message = data.error;
        } else if (data && data.status) {
          message = data.status;
        }

        if (data && data.mismatches) {
          message += " · " + JSON.stringify(data.mismatches);
        }

        throw new Error(message);
      }

      const local = data.local_counts || {};
      const remote = data.render_counts || {};

      showStatus(
        "✅ Local → Render готово. " +
        "Курси: " + Number(remote.courses || 0) +
        " · Уроки: " + Number(remote.lessons || 0) +
        " · Додаткові пости: " + Number(remote.lesson_parts || 0) +
        " · Файли: " + Number(remote.assets || 0)
      );

      console.log("COURSE_RENDER_SYNC_OK", data);

    } catch (e) {
      console.error("COURSE_RENDER_SYNC_ERROR", e);
      showStatus("❌ Local → Render: " + e.message, true);

    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = originalText;
      }
    }
  }

  async function backupNow() {
    try {
      const data = await apiPost(API + "/backup/auto_save_all", {});
      showStatus("Backup створено: " + JSON.stringify(data.counts || {}));
    } catch (e) {
      showStatus("Backup error: " + e.message, true);
    }
  }

  async function restoreBackup() {
    // no confirm

    try {
      await apiPost(API + "/restore/from_static_backup", {});
      await loadCourses();
      currentCourseKey = null;
      currentCourse = null;
      if (el("course-editor")) el("course-editor").innerHTML = "";
      showStatus("Courses відновлено з backup");
    } catch (e) {
      showStatus("Restore error: " + e.message, true);
    }
  }

  function escapeHtml(str) {
    return safeText(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function initCoursesUI() {
    const section = document.getElementById("courses");
    if (section) {
      section.style.display = "block";
      section.hidden = false;
      section.classList.remove("hidden");
      section.classList.add("active");
    }

    const root = el("courses-root");
    if (!root) {
      console.warn("[Courses] courses-root not found");
      return;
    }

    console.log("[Courses] initCoursesUI render start");

    root.innerHTML = `
      <div class="courses-layout">
        <aside class="courses-sidebar">
          <div class="course-row">
            <h2>Courses</h2>
            <button id="course-create-btn">+ Курс</button>
          </div>

          <div class="course-actions" style="margin-bottom:12px;">
            <button id="courses-global-restore-btn">♻️ Відновити дані</button>
            <button id="courses-global-backup-btn">🧷 Backup</button>
            <button id="courses-global-render-sync-btn">🚀 На Render</button>
          </div>

          <div id="courses-list"></div>
        </aside>

        <main class="courses-main">
          <div id="courses-status"></div>
          <div id="course-editor" class="muted">Обери курс або створи новий.</div>
        </main>
      </div>
    `;

    el("course-create-btn").addEventListener("click", createCourse);
    el("courses-global-restore-btn").addEventListener("click", restoreBackup);
    el("courses-global-backup-btn").addEventListener("click", backupNow);
    el("courses-global-render-sync-btn").addEventListener("click", pushCoursesToRender);
    loadCourses();
  }




  async function createBlankLessonTable() {
    if (!currentCourseKey || !currentLessonNo) {
      showStatus("Спочатку обери урок.", true);
      return;
    }

    const title = window.prompt(
      "Назва таблиці:",
      "Таблиця"
    );

    if (title === null) return;

    try {
      showStatus("⏳ Створюю таблицю...");

      const data = await apiPost(
        API + "/assets/table/create",
        {
          course_key: currentCourseKey,
          lesson_no: Number(currentLessonNo),
          part_no: Number(currentPartNo || 1),
          title:
            String(title || "Таблиця").trim()
            || "Таблиця"
        }
      );

      if (!data || !data.ok) {
        throw new Error(
          (data && (data.detail || data.error))
          || "Не вдалося створити таблицю"
        );
      }

      await openCourse(currentCourseKey);

      showStatus("✅ Таблицю створено");

      if (data.asset_id) {
        await window.openExcelModal(data.asset_id);
      }

    } catch (e) {
      console.error(
        "CREATE_BLANK_TABLE_ERROR",
        e
      );

      showStatus(
        "❌ Створення таблиці: " + e.message,
        true
      );

      alert(
        "Create table error: " + e.message
      );
    }
  }


  function openLessonTablesManager() {
    const spreadsheets = (currentCourse?.assets || []).filter(a =>
      Number(a.lesson_no) === Number(currentLessonNo) &&
      Number(a.part_no || 1) === Number(currentPartNo) &&
      a.asset_type === "spreadsheet"
    );

    let modal = document.getElementById("tables-manager-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "tables-manager-modal";
      modal.className = "excel-modal";
      document.body.appendChild(modal);
    }

    modal.style.display = "block";
    modal.style.left = modal.style.left || "120px";
    modal.style.top = modal.style.top || "100px";
    modal.style.width = modal.style.width || "760px";
    modal.style.height = modal.style.height || "440px";

    const listHtml = spreadsheets.length
      ? spreadsheets.map(a => `
          <div class="table-manager-row">
            <div>
              <b>${escapeHtml(a.file_name || "")}</b>
              <div style="font-size:12px;color:#6b7280;">asset_id=${a.id} · ${escapeHtml(a.file_path || "")}</div>
            </div>
            <div class="table-manager-actions">
              <button onclick="window.openExcelModal(${a.id})">📊 Редагувати</button>
              <button onclick="window.CoursesModule.deleteLessonTable(${a.id})">🗑 Видалити</button>
            </div>
          </div>
        `).join("")
      : `<div class="muted">У цьому уроці ще немає Excel-таблиць.</div>`;

    modal.innerHTML = `
      <div class="excel-modal-header" id="tables-manager-header">
        <b>📊 Таблиці · урок ${currentLessonNo} · пост ${currentPartNo}</b>
        <div>
          <button id="tables-manager-db-create-btn">➕ Нова таблиця</button>
          <button id="tables-manager-create-btn">+ Створити Excel</button>
          <button id="tables-manager-close-btn">✕</button>
        </div>
      </div>

      <div style="padding:12px;overflow:auto;height:calc(100% - 48px);">
        ${listHtml}
      </div>

      <div class="excel-resize-handle" id="tables-manager-resize"></div>
    `;

    document.getElementById("tables-manager-close-btn").onclick = () => {
      modal.style.display = "none";
    };

    document.getElementById("tables-manager-db-create-btn").onclick =
      createBlankLessonTable;

    document.getElementById("tables-manager-create-btn").onclick = async () => {
      await createLessonExcel();
      await openCourse(currentCourseKey);
      openLessonTablesManager();
    };

    makeTablesManagerDraggable(modal, "tables-manager-header");
    makeTablesManagerResizable(modal, "tables-manager-resize");
  }

  async function deletePostSpreadsheet(assetId) {
    if (!confirm("Видалити цю таблицю? Цю дію неможливо скасувати.")) {
      return;
    }

    try {
      await apiPost(
        API + "/assets/delete",
        { asset_id: assetId }
      );

      await openCourse(currentCourseKey);

      showStatus("Таблицю видалено");

    } catch (e) {
      console.error("[deletePostSpreadsheet]", e);

      showStatus(
        "Помилка видалення таблиці: " + e.message,
        true
      );

      alert("Помилка видалення: " + e.message);
    }
  }


  async function deleteLessonTable(assetId) {
    try {
      const data = await apiPost(API + "/assets/delete", { asset_id: assetId });
      await openCourse(currentCourseKey);
      openLessonTablesManager();
      showStatus("Таблицю видалено: " + assetId);
    } catch (e) {
      showStatus("Помилка видалення таблиці: " + e.message, true);
      alert("Delete error: " + e.message);
    }
  }

  function makeTablesManagerDraggable(modal, headerId) {
    const header = document.getElementById(headerId);
    if (!header) return;

    let dragging = false, sx = 0, sy = 0, sl = 0, st = 0;

    header.onmousedown = e => {
      if (e.target.tagName === "BUTTON") return;
      dragging = true;
      sx = e.clientX;
      sy = e.clientY;
      sl = parseInt(modal.style.left || "120", 10);
      st = parseInt(modal.style.top || "100", 10);
    };

    window.addEventListener("mousemove", e => {
      if (!dragging) return;
      modal.style.left = (sl + e.clientX - sx) + "px";
      modal.style.top = (st + e.clientY - sy) + "px";
    });

    window.addEventListener("mouseup", () => {
      dragging = false;
    });
  }

  function makeTablesManagerResizable(modal, handleId) {
    const handle = document.getElementById(handleId);
    if (!handle) return;

    let resizing = false, sx = 0, sy = 0, sw = 0, sh = 0;

    handle.onmousedown = e => {
      resizing = true;
      sx = e.clientX;
      sy = e.clientY;
      sw = modal.offsetWidth;
      sh = modal.offsetHeight;
      e.preventDefault();
    };

    window.addEventListener("mousemove", e => {
      if (!resizing) return;
      modal.style.width = Math.max(520, sw + e.clientX - sx) + "px";
      modal.style.height = Math.max(320, sh + e.clientY - sy) + "px";
    });

    window.addEventListener("mouseup", () => {
      resizing = false;
    });
  }



  document.addEventListener("click", function(ev) {
    const btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;

    const ids = {
      "course-save-btn": saveCourse,
      "lesson-save-btn": saveLesson,
      "course-backup-btn": backupNow,
      "course-restore-btn": restoreBackup,
      "course-invite-btn": openCourseInviteModal,
      "lesson-generate-btn": generateLessonAI,
      /* lesson-publish-btn handled by direct listener */
      /* LESSON_ADD_DB_AND_DOUBLE_CLICK_FIX_V1: handled by direct listener */
      "lesson-excel-btn": createBlankLessonTable,
      "lesson-tables-btn": openLessonTablesManager,
      "lesson-upload-btn": function(){ el("lesson-file-input").click(); },
      "lesson-video-upload-btn": function(){ el("lesson-video-input").click(); },
      "lesson-image-upload-btn": function(){ el("lesson-image-input").click(); },
      "courses-global-backup-btn": backupNow,
      "courses-global-restore-btn": restoreBackup
    };

    if (!ids[btn.id]) return;

    ev.preventDefault();
    ev.stopPropagation();

    try {
      ids[btn.id]();
    } catch (e) {
      console.error("[Courses button error]", btn.id, e);
      alert("Помилка кнопки " + btn.id + ": " + e.message);
    }
  }, true);


  window.CoursesModule = {
    init: initCoursesUI,
    load: loadCourses,
    deleteLessonTable: deleteLessonTable,
    deletePostSpreadsheet: deletePostSpreadsheet,
    createBlankLessonTable: createBlankLessonTable
  };

  document.addEventListener("DOMContentLoaded", initCoursesUI);

  // METHODOLOGY_BUILDER_V1: standalone lesson document, no Telegram publication.
  let methodologyReturnFocus = null;
  function methodologyEscape(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }
  function methodologyPreview(text) {
    const lines = String(text || '').split('\n');
    let html = '', inTable = false;
    const close = () => { if (inTable) { html += '</tbody></table>'; inTable = false; } };
    for (const line of lines) {
      const trimmed = line.trim();
      if (/^\|(?:[^|]+\|)+$/.test(trimmed)) {
        const cells = trimmed.slice(1,-1).split('|').map(x=>x.trim());
        if (cells.every(x=>/^:?-{3,}:?$/.test(x))) continue;
        if (!inTable) { html += '<table style="border-collapse:collapse;width:100%;margin:12px 0"><tbody>'; inTable = true; }
        html += '<tr>' + cells.map(x=>'<td style="border:1px solid #cbd5e1;padding:8px">'+methodologyEscape(x)+'</td>').join('') + '</tr>';
      } else {
        close();
        if (!trimmed) { html += '<div style="height:12px"></div>'; continue; }
        const m = trimmed.match(/^(#{1,4})\s+(.+)$/);
        const image = trimmed.match(/^!\[([^\]\n]{0,150})\]\(tarot:\/\/major\/([a-z0-9_]+\.jpg)(?:\?width=(small|medium|large)(?:&align=(left|center|right|wrap-left|wrap-right))?)?\)$/);
        if (image) {
          const pos=image[4]||'center', floatSide=pos.startsWith('wrap-')?pos.slice(5):'';
          const width=({small:125,medium:190,large:265}[image[3]||'medium']);
          // A float must NOT be enclosed in a flow-root wrapper: that wrapper
          // ends the float context before the next text paragraph begins.
          const style=floatSide
            ? 'float:'+floatSide+';width:'+width+'px;max-width:45%;height:auto;margin:'+(floatSide==='left'?'4px 18px 12px 0':'4px 0 12px 18px')+';'
            : 'display:block;width:'+width+'px;max-width:100%;height:auto;margin:12px '+(pos==='left'?'auto 12px 0':pos==='right'?'0 12px auto':'auto')+';';
          html += '<img loading="lazy" alt="'+methodologyEscape(image[1])+'" style="'+style+'" src="/api/methodology-library/tarot/major/'+image[2]+'">';
        }
        else if (m) html += '<h'+Math.min(4,m[1].length)+'>'+methodologyEscape(m[2])+'</h'+Math.min(4,m[1].length)+'>';
        else html += '<p style="white-space:pre-wrap;margin:4px 0">'+methodologyEscape(line)+'</p>';
      }
    }
    close();
    return html;
  }
  async function openMethodologyBuilder() {
    if (!currentCourseKey || !currentLessonNo) { showStatus('Спочатку обери урок', true); return; }
    const courseKey = currentCourseKey, lessonNo = currentLessonNo;
    methodologyReturnFocus = document.activeElement;
    let overlay = document.getElementById('methodology-builder-overlay');
    if (overlay) overlay.remove();
    overlay = document.createElement('div');
    overlay.id = 'methodology-builder-overlay';
    overlay.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.72);z-index:99999;overflow:auto;padding:20px;box-sizing:border-box';
    overlay.innerHTML = `<div role="dialog" aria-modal="true" aria-label="Конструктор методички" style="background:white;border-radius:12px;max-width:1150px;margin:0 auto;padding:20px;box-sizing:border-box;color:#111827">
      <div style="display:flex;justify-content:space-between;gap:12px;align-items:center"><h2 style="margin:0">📘 Методичка · Урок ${Number(lessonNo)}</h2><button type="button" id="methodology-close">✕ Закрити</button></div>
      <p style="color:#64748b">Новий незалежний документ бібліотеки V2. Не публікується як пост.</p>
      <!-- METHODOLOGY_MODES_PROD_V1 -->
      <label for="methodology-generation-mode"><b>Режим генерації</b></label>
      <select id="methodology-generation-mode" style="display:block;width:100%;box-sizing:border-box;margin:6px 0 12px;padding:9px">
        <option value="expert_methodology">Експертна методичка (наявні джерела)</option>
        <option value="source_transform">Оформити мій текст (без авторських джерел)</option>
        <option value="table_local">Таблиця 22 Арканів без AI</option>
      </select>
      <label for="methodology-prompt"><b>Промпт для AI</b></label>
      <textarea id="methodology-prompt" rows="5" style="width:100%;box-sizing:border-box;margin:6px 0 14px;padding:10px"></textarea>
      <label for="methodology-content"><b>Текст методички (Markdown)</b></label>
      <textarea id="methodology-content" rows="19" style="width:100%;box-sizing:border-box;margin:6px 0 10px;padding:10px;font-family:inherit"></textarea>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
        <button type="button" id="methodology-generate">🤖 Генерувати / редагувати AI</button>
        <button type="button" id="methodology-table">▦ Вставити таблицю в текст</button>
        <button type="button" id="methodology-tarot">🃏 Вставити аркан</button>
        <button type="button" id="methodology-preview-btn">👁 Перегляд</button>
        <button type="button" id="methodology-save">💾 Зберегти в бібліотеку V2</button>
        <button type="button" id="methodology-pdf">📄 Згенерувати PDF</button>
        <button type="button" id="methodology-drive">☁️ Завантажити на Google Drive</button>
      </div>
      <div id="methodology-feedback" role="status" style="margin-bottom:10px;color:#166534"></div>
      <div id="methodology-preview" style="display:none;border:1px solid #cbd5e1;border-radius:8px;padding:15px;max-height:500px;overflow:auto"></div>
    </div>`;
    document.body.appendChild(overlay);
    const $ = id => overlay.querySelector('#'+id);
    const status = (s, error=false) => { $('methodology-feedback').textContent=s; $('methodology-feedback').style.color=error?'#b91c1c':'#166534'; };
    const payload = () => ({course_key:courseKey,lesson_no:lessonNo,prompt:$('methodology-prompt').value,content:$('methodology-content').value});

    // METHODOLOGY_BUILDER_INDEPENDENT_V1: a fresh V2 document per builder session.
    // Never write through /api/methodologies/save: that legacy endpoint is keyed by lesson.
    let builderDocumentId = null;
    let builderRevision = null;
    const builderArcanaNames = {
      1:'Маг',2:'Жриця',3:'Імператриця',4:'Імператор',5:'Ієрофант',6:'Закохані',
      7:'Колісниця',8:'Сила',9:'Відлюдник',10:'Колесо Фортуни',11:'Справедливість',
      12:'Повішений',13:'Смерть',14:'Помірність',15:'Диявол',16:'Вежа',
      17:'Зірка',18:'Місяць',19:'Сонце',20:'Суд',21:'Світ',22:'Дурень'
    };
    const builderTitle = () => {
      const text = $('methodology-prompt').value;
      if (/всіх\s*22|усіх\s*22|22\s*(?:старших\s*)?аркан/i.test(text)) return 'Кармічні теми всіх 22 Старших Арканів Таро';
      const match = text.match(/(?:^|[^\d])(\d{1,2})\s*(?:[-–—.]\s*)?(?:-?\s*го\s*)?(?:аркан(?:а|у|ом)?|енергі[яї])(?=$|[^а-яіїєґ])/i)
        || text.match(/аркан(?:а|у|ом)?\s*№?\s*(\d{1,2})(?!\d)/i);
      const number = match ? Number(match[1]) : null;
      if (builderArcanaNames[number]) return number+' ЕНЕРГІЯ — '+builderArcanaNames[number];
      return 'Методичка · '+new Date().toLocaleString('uk-UA');
    };
    const builderSaveV2 = async () => {
      const p = payload();
      if (!p.content.trim()) throw new Error('Немає тексту методички для збереження');
      if (!builderDocumentId) {
        const created = await apiPost('/api/methodology-library/create',{
          course_key:courseKey,lesson_no:lessonNo,title:builderTitle(),prompt:p.prompt,content:p.content
        });
        if (!created.document_id) throw new Error('Сервер не повернув document_id');
        builderDocumentId = created.document_id;
        builderRevision = created.revision;
      } else {
        const updated = await apiPost('/api/methodology-library/save',{
          document_id:builderDocumentId,expected_revision:builderRevision,
          title:builderTitle(),prompt:p.prompt,content:p.content
        });
        builderRevision = updated.revision;
      }
      const verified = await apiPost('/api/methodology-library/get',{document_id:builderDocumentId});
      if (!verified.document || verified.document.document_id !== builderDocumentId) {
        throw new Error('Не вдалося перевірити створений документ у бібліотеці');
      }
      builderRevision = verified.document.revision;
      return verified.document;
    };

    const close = () => { overlay.remove(); if (methodologyReturnFocus && methodologyReturnFocus.isConnected) methodologyReturnFocus.focus(); };
    $('methodology-close').addEventListener('click', close);
    overlay.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
    $('methodology-tarot').addEventListener('click', () => window.regresologInsertMajorArcana($('methodology-content'), () => status('Аркан вставлено. Збережи методичку.')));
    $('methodology-table').addEventListener('click', () => {
      const field=$('methodology-content'), start=field.selectionStart, end=field.selectionEnd;
      const table='\n| Показник | Плюс | Мінус |\n| --- | --- | --- |\n| Характеристика |  |  |\n';
      field.setRangeText(table,start,end,'end'); field.focus(); status('Таблицю вставлено в текст. Заповни клітинки та збережи.');
    });
    $('methodology-preview-btn').addEventListener('click', () => {
      const box=$('methodology-preview');
      box.style.display=box.style.display==='none'?'block':'none';
      box.innerHTML=methodologyPreview($('methodology-content').value);
    });
    $('methodology-save').addEventListener('click', async () => {
      try { status('Збереження окремого документа...'); const doc=await builderSaveV2(); status('Збережено в бібліотеці: «'+doc.title+'» (v'+doc.revision+').'); }
      catch(e) { status('Помилка збереження: '+e.message,true); }
    });
    $('methodology-pdf').addEventListener('click', async () => {
      try {
        status('Зберігаю методичку та формую PDF...');
        const doc=await builderSaveV2();
        await apiPost('/api/methodology-library/pdf/export',{
          document_id:doc.document_id,expected_revision:doc.revision
        });
        status('PDF збережено на Mac для «'+doc.title+'» (v'+doc.revision+').');
      } catch(e) { status('Помилка PDF: '+e.message,true); }
    });
    // METHODOLOGY_BUILDER_DRIVE_DOCUMENT_ID_V2
    $('methodology-drive').addEventListener('click', async () => {
      const btn = $('methodology-drive');
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        status('Зберігаю поточний документ і завантажую його PDF на Google Drive...');
        const doc = await builderSaveV2();
        if (!doc.document_id || !Number.isInteger(doc.revision))
          throw new Error('Сервер не повернув ідентифікатор або ревізію документа');
        const result = await apiPost('/api/methodology-library/drive/upload', {
          document_id: doc.document_id,
          expected_revision: doc.revision,
          public: false
        });
        if (result.document_id !== doc.document_id || result.revision !== doc.revision || !result.drive_url)
          throw new Error('Некоректна відповідь Google Drive для поточного документа');
        status('PDF поточної методички завантажено на Google Drive. ');
        const link = document.createElement('a');
        link.href = result.drive_url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = 'Відкрити PDF на Google Drive';
        $('methodology-feedback').appendChild(link);
      } catch (e) {
        status('Помилка Google Drive: ' + e.message, true);
      } finally {
        btn.disabled = false;
      }
    });

    $('methodology-generate').addEventListener('click', async () => {
      if (!$('methodology-prompt').value.trim() && !($('methodology-generation-mode').value==='table_local' && $('methodology-content').value.trim())) { status('Спочатку введи промпт або вихідний матеріал',true); return; }
      if ($('methodology-content').value.trim() && !confirm('AI замінить текст у редакторі. Продовжити?')) return;
      const btn=$('methodology-generate'); btn.disabled=true;
      try {
        status('Генерація AI...');
        const selectedMode=$('methodology-generation-mode').value;
        const request={...payload(),generation_mode:selectedMode};
        const result=await apiPost(selectedMode==='expert_methodology' ? '/api/methodologies/generate' : '/api/methodologies/generate-modes',request);
        $('methodology-content').value=result.content || '';window.regresologRefreshVisualPreview?.('methodology-content');
        status('Готово. Перевір текст і натисни «Зберегти методичку».');
      } catch(e) { status('Помилка генерації: '+e.message,true); }
      finally { btn.disabled=false; }
    });
    // Intentionally blank: this button starts a NEW document, not the last lesson revision.
    $('methodology-prompt').value='';
    $('methodology-content').value='';
    status('Нова методичка. Введи промпт, згенеруй текст і збережи як окремий документ.');
  }

})();


window.openExcelModal = async function(assetId) {
  const API = "/api/courses";

  const r = await fetch(API + "/assets/excel/read", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({asset_id: assetId})
  });

  const data = await r.json();
  if (!r.ok || data.ok === false) {
    alert("Excel read error: " + (data.detail || data.error || "unknown"));
    return;
  }

  let sheets = data.sheets || [];
  let active = 0;

  let modal = document.getElementById("excel-modal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "excel-modal";
    modal.className = "excel-modal";
    document.body.appendChild(modal);
  }

  modal.style.display = "block";
  modal.style.left = modal.style.left || "80px";
  modal.style.top = modal.style.top || "80px";
  modal.style.width = modal.style.width || "980px";
  modal.style.height = modal.style.height || "680px";

  function esc(v) {
    return String(v ?? "")
      .replaceAll("&","&amp;")
      .replaceAll("<","&lt;")
      .replaceAll(">","&gt;")
      .replaceAll('"',"&quot;");
  }

  function colName(i) {
    let s = "";
    let n = i + 1;
    while (n > 0) {
      let r = (n - 1) % 26;
      s = String.fromCharCode(65 + r) + s;
      n = Math.floor((n - 1) / 26);
    }
    return s;
  }

  function cellToRC(ref) {
    const m = String(ref || "").toUpperCase().match(/^([A-Z]+)(\d+)$/);
    if (!m) return null;

    let col = 0;
    for (const ch of m[1]) col = col * 26 + (ch.charCodeAt(0) - 64);

    return { r: Number(m[2]) - 1, c: col - 1 };
  }

  function rawCell(sheet, r, c) {
    return sheet.rows?.[r]?.[c] ?? "";
  }

  function numberValue(v) {
    if (typeof v === "number") return v;
    const s = String(v ?? "").replace(",", ".").trim();
    const n = Number(s);
    return Number.isFinite(n) ? n : 0;
  }

  function rangeValues(sheet, range) {
    const [a, b] = String(range || "").split(":");
    const start = cellToRC(a);
    const end = cellToRC(b || a);
    if (!start || !end) return [];

    const vals = [];
    for (let r = Math.min(start.r, end.r); r <= Math.max(start.r, end.r); r++) {
      for (let c = Math.min(start.c, end.c); c <= Math.max(start.c, end.c); c++) {
        vals.push(evaluateCell(sheet, r, c, new Set()));
      }
    }
    return vals;
  }

  function evaluateCell(sheet, r, c, seen) {
    const key = r + ":" + c;
    if (seen.has(key)) return "#CYCLE";
    seen.add(key);

    const raw = rawCell(sheet, r, c);
    if (typeof raw !== "string" || !raw.trim().startsWith("=")) return raw;

    try {
      let expr = raw.trim().slice(1);

      
      expr = expr.replace(/\b(ARCAN_DAY|ARCAN_MONTH|ARCAN_YEAR)\(([A-Z]+\d+)\)/gi, function(_, fn, ref) {
        const pos = cellToRC(ref);
        if (!pos) return "0";

        const dateRaw = String(rawCell(sheet, pos.r, pos.c) ?? "").trim();
        const m = dateRaw.match(/^(\d{1,2})\.(\d{1,2})\.(\d{4})$/);

        if (!m) return "0";

        const day = Number(m[1]);
        const month = Number(m[2]);
        const yearDigits = String(m[3]).split("").map(Number);
        let yearSum = yearDigits.reduce((a,b) => a + b, 0);

        function reduce22(n) {
          n = Number(n || 0);
          while (n > 22) n = n - 22;
          return n;
        }

        const name = fn.toUpperCase();

        if (name === "ARCAN_DAY") return String(reduce22(day));
        if (name === "ARCAN_MONTH") return String(month);
        if (name === "ARCAN_YEAR") return String(reduce22(yearSum));

        return "0";
      });


      expr = expr.replace(/\b(SUM|AVERAGE|AVG|MIN|MAX|COUNT)\(([A-Z]+\d+(?::[A-Z]+\d+)?)\)/gi, function(_, fn, range) {
        const vals = rangeValues(sheet, range).map(numberValue);
        const name = fn.toUpperCase();

        if (name === "SUM") return String(vals.reduce((a,b) => a + b, 0));
        if (name === "AVERAGE" || name === "AVG") return String(vals.length ? vals.reduce((a,b) => a + b, 0) / vals.length : 0);
        if (name === "MIN") return String(vals.length ? Math.min(...vals) : 0);
        if (name === "MAX") return String(vals.length ? Math.max(...vals) : 0);
        if (name === "COUNT") return String(vals.filter(v => v !== 0 && v !== "").length);

        return "0";
      });

      expr = expr.replace(/\b([A-Z]+\d+)\b/g, function(ref) {
        const pos = cellToRC(ref);
        if (!pos) return "0";
        return String(numberValue(evaluateCell(sheet, pos.r, pos.c, new Set(seen))));
      });

      if (!/^[0-9+\-*/().\s]+$/.test(expr)) return "#ERR";

      const result = Function('"use strict"; return (' + expr + ')')();

      if (typeof result === "number" && Number.isFinite(result)) {
        return Math.round(result * 100000000) / 100000000;
      }

      return result;
    } catch (e) {
      return "#ERR";
    }
  }

  function displayValue(sheet, r, c) {
    const raw = rawCell(sheet, r, c);
    if (typeof raw === "string" && raw.trim().startsWith("=")) {
      return evaluateCell(sheet, r, c, new Set());
    }
    return raw;
  }

  function render() {
    const sheet = sheets[active] || {name:"Sheet", rows:[]};
    sheet.rows = sheet.rows || [];
    const rows = sheet.rows;
    const maxCols = Math.max(8, ...rows.map(r => (r || []).length));

    let tabs = sheets.map((s, i) =>
      `<button data-sheet="${i}" style="margin:6px;padding:6px;border-radius:8px;${i===active?'background:#eef2ff;border:1px solid #6366f1;':''}">${esc(s.name)}</button>`
    ).join("");

    let html = `
      <div class="excel-modal-header" id="excel-modal-header">
        <b>📊 ${esc(data.asset.file_name || "Excel")}</b>
        <div>
          <button id="excel-add-row">+ Row</button>
          <button id="excel-add-col">+ Col</button>
          <button id="excel-recalc">🔢 Recalc</button>
          <button id="excel-save">💾 Save XLSX</button>
          <button id="excel-close">✕</button>
        </div>
      </div>

      <div style="padding:8px;border-bottom:1px solid #e5e7eb;background:#f9fafb;">
        <b>Формули:</b>
        <code>=A1+B1</code>
        <code>=A1*B1</code>
        <code>=SUM(A1:A10)</code>
        <code>=AVERAGE(B1:B5)</code>
        <code>=ARCAN_DAY(A1)</code>
        <code>=ARCAN_MONTH(A1)</code>
        <code>=ARCAN_YEAR(A1)</code>
      </div>

      <!-- AI_TABLE_EDITOR_V1 -->
      <div style="
        padding:10px;
        border-bottom:1px solid #e5e7eb;
        background:#fff;
        display:flex;
        gap:8px;
        align-items:center;
      ">
        <input
          id="excel-ai-prompt"
          type="text"
          placeholder="Наприклад: створи таблицю 22 арканів з назвою, значенням і рекомендацією"
          style="
            flex:1;
            min-width:220px;
            padding:8px 10px;
            border:1px solid #d1d5db;
            border-radius:8px;
          "
        >

        <button
          id="excel-ai-generate"
          type="button"
          style="white-space:nowrap;"
        >✨ AI Generate</button>

        <span
          id="excel-ai-status"
          style="
            font-size:12px;
            color:#6b7280;
            min-width:90px;
          "
        ></span>
      </div>

      <div>${tabs}</div>
      <div class="excel-table-wrap">
        <table class="excel-grid"><thead><tr><th></th>`;

    for (let c = 0; c < maxCols; c++) html += `<th>${colName(c)}</th>`;
    html += `</tr></thead><tbody>`;

    for (let r = 0; r < rows.length; r++) {
      html += `<tr><th>${r+1}</th>`;
      for (let c = 0; c < maxCols; c++) {
        const raw = rawCell(sheet, r, c);
        const shown = displayValue(sheet, r, c);
        const isFormula = typeof raw === "string" && raw.trim().startsWith("=");

        html += `<td contenteditable="true"
                     data-r="${r}"
                     data-c="${c}"
                     data-raw="${esc(raw)}"
                     class="${isFormula ? "excel-formula-cell" : ""}"
                     title="${isFormula ? esc(raw) : ""}">${esc(shown)}</td>`;
      }
      html += `</tr>`;
    }

    html += `</tbody></table></div><div class="excel-resize-handle" id="excel-resize-handle"></div>`;
    modal.innerHTML = html;

    modal.querySelectorAll("[data-sheet]").forEach(btn => {
      btn.onclick = () => { active = Number(btn.dataset.sheet); render(); };
    });

    modal.querySelectorAll("td[contenteditable]").forEach(td => {
      td.onfocus = () => {
        const raw = td.dataset.raw || "";
        if (raw.startsWith("=")) td.innerText = raw;
      };

      function syncCellValue() {
        const r = Number(td.dataset.r);
        const c = Number(td.dataset.c);

        if (!sheets[active]) {
          sheets[active] = {name: "Sheet", rows: []};
        }

        if (!Array.isArray(sheets[active].rows)) {
          sheets[active].rows = [];
        }

        if (!Array.isArray(sheets[active].rows[r])) {
          sheets[active].rows[r] = [];
        }

        const value = td.innerText.trim();

        sheets[active].rows[r][c] = value;
        td.dataset.raw = value;
      }

      // TABLE_EDITOR_LIVE_CELL_SYNC_V1
      //
      // Keep the JS model synchronized while the user types.
      // Do NOT call render() on blur: clicking Save first causes blur,
      // and rebuilding the modal here can destroy the Save button
      // before its click event fires.
      td.oninput = syncCellValue;

      td.onblur = () => {
        syncCellValue();
      };

      td.onkeydown = e => {
        if (e.key === "Enter") {
          e.preventDefault();
          td.blur();
        }
      };
    });

    document.getElementById("excel-close").onclick = () => modal.style.display = "none";

    document.getElementById("excel-add-row").onclick = () => {
      const maxCols = Math.max(8, ...rows.map(r => (r || []).length));
      sheets[active].rows.push(Array(maxCols).fill(""));
      render();
    };

    document.getElementById("excel-add-col").onclick = () => {
      sheets[active].rows.forEach(r => r.push(""));
      render();
    };

    document.getElementById("excel-recalc").onclick = render;
    document.getElementById("excel-save").onclick = save;

    // AI_TABLE_EDITOR_V1
    const aiPrompt = document.getElementById("excel-ai-prompt");
    const aiButton = document.getElementById("excel-ai-generate");
    const aiStatus = document.getElementById("excel-ai-status");

    if (aiPrompt) {
      aiPrompt.value = aiPromptValue || "";

      aiPrompt.oninput = () => {
        aiPromptValue = aiPrompt.value;
      };

      aiPrompt.onkeydown = e => {
        if (e.key === "Enter") {
          e.preventDefault();
          generateWithAI();
        }
      };
    }

    if (aiButton) {
      aiButton.onclick = generateWithAI;
    }

    if (aiStatus && aiGenerating) {
      aiStatus.textContent = "Генерація...";
    }

    if (aiButton && aiGenerating) {
      aiButton.disabled = true;
    }

    enableDrag();
    enableResize();
  }

  let aiPromptValue = "";
  let aiGenerating = false;

  async function generateWithAI() {
    if (aiGenerating) return;

    const promptEl = document.getElementById("excel-ai-prompt");
    const prompt = String(
      promptEl ? promptEl.value : aiPromptValue
    ).trim();

    aiPromptValue = prompt;

    if (!prompt) {
      alert("Введи завдання для AI");
      if (promptEl) promptEl.focus();
      return;
    }

    // Preserve any manual edits currently visible in the grid.
    syncVisibleCellsToSheets();

    aiGenerating = true;

    const button = document.getElementById("excel-ai-generate");
    const status = document.getElementById("excel-ai-status");

    if (button) button.disabled = true;
    if (status) status.textContent = "Генерація...";

    try {
      const r = await fetch(API + "/assets/table/generate-ai", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({
          asset_id: assetId,
          prompt: prompt
        })
      });

      let j = null;

      try {
        j = await r.json();
      } catch (_) {
        j = null;
      }

      if (!r.ok || !j || j.ok === false) {
        throw new Error(
          (j && (j.detail || j.error)) ||
          ("HTTP " + r.status)
        );
      }

      let generatedSheets = null;

      if (Array.isArray(j.sheets)) {
        generatedSheets = j.sheets;
      } else if (
        j.table &&
        Array.isArray(j.table.sheets)
      ) {
        generatedSheets = j.table.sheets;
      } else if (
        j.result &&
        Array.isArray(j.result.sheets)
      ) {
        generatedSheets = j.result.sheets;
      }

      if (!generatedSheets || !generatedSheets.length) {
        throw new Error(
          "AI response does not contain sheets"
        );
      }

      sheets = generatedSheets.map((sheet, index) => ({
        name: String(
          (sheet && sheet.name) ||
          ("Sheet" + (index + 1))
        ),
        rows: Array.isArray(sheet && sheet.rows)
          ? sheet.rows.map(row =>
              Array.isArray(row) ? row : [row]
            )
          : []
      }));

      active = 0;

      console.log(
        "[Courses AI Table Preview]",
        {
          asset_id: assetId,
          prompt: prompt,
          sheets: sheets
        }
      );

      // IMPORTANT:
      // This only updates the editor preview.
      // Database persistence still happens exclusively through Save.
      render();

      const nextStatus =
        document.getElementById("excel-ai-status");

      if (nextStatus) {
        nextStatus.textContent = "Готово · не збережено";
      }

    } catch (e) {
      console.error("[Courses AI Table Error]", e);
      alert("AI table error: " + e.message);

      const statusNow =
        document.getElementById("excel-ai-status");

      if (statusNow) {
        statusNow.textContent = "Помилка";
      }

    } finally {
      aiGenerating = false;

      const buttonNow =
        document.getElementById("excel-ai-generate");

      if (buttonNow) {
        buttonNow.disabled = false;
      }
    }
  }

  function syncVisibleCellsToSheets() {
    // TABLE_EDITOR_SAVE_SYNC_V1
    //
    // A cell is normally copied into `sheets` on blur.
    // Save can be clicked while a cell is still active, so collect
    // the current DOM values explicitly before sending the payload.
    modal.querySelectorAll("td[contenteditable]").forEach(td => {
      const r = Number(td.dataset.r);
      const c = Number(td.dataset.c);

      if (!Number.isInteger(r) || !Number.isInteger(c)) return;

      if (!sheets[active]) {
        sheets[active] = {name: "Sheet", rows: []};
      }

      if (!Array.isArray(sheets[active].rows)) {
        sheets[active].rows = [];
      }

      if (!Array.isArray(sheets[active].rows[r])) {
        sheets[active].rows[r] = [];
      }

      sheets[active].rows[r][c] = td.innerText.trim();
    });
  }

  async function save() {
    // Persist the currently edited cells before serializing `sheets`.
    syncVisibleCellsToSheets();

    console.log(
      "[Courses Excel Save]",
      {
        asset_id: assetId,
        active_sheet: active,
        sheets: sheets
      }
    );

    const r = await fetch(API + "/assets/excel/save", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({asset_id: assetId, sheets})
    });

    const j = await r.json();
    if (!r.ok || j.ok === false) {
      alert("Excel save error: " + (j.detail || j.error || "unknown"));
      return;
    }

    alert("Excel збережено");
  }

  function enableDrag() {
    const header = document.getElementById("excel-modal-header");
    let dragging = false, sx=0, sy=0, sl=0, st=0;

    header.onmousedown = e => {
      if (e.target.tagName === "BUTTON") return;
      dragging = true;
      sx=e.clientX;
      sy=e.clientY;
      sl=parseInt(modal.style.left || "80",10);
      st=parseInt(modal.style.top || "80",10);
    };

    window.onmousemove = e => {
      if (!dragging) return;
      modal.style.left = (sl + e.clientX - sx) + "px";
      modal.style.top = (st + e.clientY - sy) + "px";
    };

    window.onmouseup = () => dragging = false;
  }

  function enableResize() {
    const handle = document.getElementById("excel-resize-handle");
    let resizing = false, sx=0, sy=0, sw=0, sh=0;

    handle.onmousedown = e => {
      resizing = true;
      sx=e.clientX;
      sy=e.clientY;
      sw=modal.offsetWidth;
      sh=modal.offsetHeight;
      e.preventDefault();
    };

    window.addEventListener("mousemove", e => {
      if (!resizing) return;
      modal.style.width = Math.max(520, sw + e.clientX - sx) + "px";
      modal.style.height = Math.max(360, sh + e.clientY - sy) + "px";
    });

    window.addEventListener("mouseup", () => resizing = false);
  }

  render();
};


window.openLessonTablesManager = function() {
  const spreadsheets = (currentCourse?.assets || []).filter(a =>
    Number(a.lesson_no) === Number(currentLessonNo) &&
    Number(a.part_no || 1) === Number(currentPartNo) &&
    a.asset_type === "spreadsheet"
  );

  let modal = document.getElementById("tables-manager-modal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "tables-manager-modal";
    modal.className = "excel-modal";
    document.body.appendChild(modal);
  }

  modal.style.display = "block";
  modal.style.left = modal.style.left || "120px";
  modal.style.top = modal.style.top || "100px";
  modal.style.width = modal.style.width || "720px";
  modal.style.height = modal.style.height || "420px";

  const listHtml = spreadsheets.length
    ? spreadsheets.map(a => `
        <div class="table-manager-row">
          <div>
            <b>${String(a.file_name || "")}</b>
            <div style="font-size:12px;color:#6b7280;">asset_id=${a.id} · ${a.file_path || ""}</div>
          </div>
          <div class="table-manager-actions">
            <button onclick="window.openExcelModal(${a.id})">📊 Редагувати</button>
            <button onclick="window.deleteLessonTable(${a.id})">🗑 Видалити</button>
          </div>
        </div>
      `).join("")
    : `<div class="muted">У цьому уроці ще немає Excel-таблиць.</div>`;

  modal.innerHTML = `
    <div class="excel-modal-header" id="tables-manager-header">
      <b>📊 Таблиці · урок ${currentLessonNo} · пост ${currentPartNo}</b>
      <div>
        <button onclick="window.CoursesModule.createBlankLessonTable()">➕ Нова таблиця</button>
        <button onclick="window.createTableFromManager()">+ Створити Excel</button>
        <button onclick="document.getElementById('tables-manager-modal').style.display='none'">✕</button>
      </div>
    </div>

    <div style="padding:12px;overflow:auto;height:calc(100% - 48px);">
      ${listHtml}
    </div>

    <div class="excel-resize-handle" id="tables-manager-resize"></div>
  `;

  makeSimpleModalDraggable(modal, "tables-manager-header");
  makeSimpleModalResizable(modal, "tables-manager-resize");
};

window.createTableFromManager = async function() {
  if (typeof createLessonExcel === "function") {
    await createLessonExcel();
  } else {
    alert("createLessonExcel не знайдено");
  }
  setTimeout(() => window.openLessonTablesManager(), 300);
};

window.deleteLessonTable = async function(assetId) {
  try {
    const r = await fetch("/api/courses/assets/delete", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({asset_id: assetId})
    });
    const j = await r.json();

    if (!r.ok || j.ok === false) {
      alert("Delete error: " + (j.detail || j.error || "unknown"));
      return;
    }

    await openCourse(currentCourseKey);
    window.openLessonTablesManager();
  } catch (e) {
    alert("Delete error: " + e.message);
  }
};

function makeSimpleModalDraggable(modal, headerId) {
  const header = document.getElementById(headerId);
  if (!header) return;

  let dragging = false, sx = 0, sy = 0, sl = 0, st = 0;

  header.onmousedown = e => {
    if (e.target.tagName === "BUTTON") return;
    dragging = true;
    sx = e.clientX;
    sy = e.clientY;
    sl = parseInt(modal.style.left || "120", 10);
    st = parseInt(modal.style.top || "100", 10);
  };

  window.addEventListener("mousemove", e => {
    if (!dragging) return;
    modal.style.left = (sl + e.clientX - sx) + "px";
    modal.style.top = (st + e.clientY - sy) + "px";
  });

  window.addEventListener("mouseup", () => {
    dragging = false;
  });
}

function makeSimpleModalResizable(modal, handleId) {
  const handle = document.getElementById(handleId);
  if (!handle) return;

  let resizing = false, sx = 0, sy = 0, sw = 0, sh = 0;

  handle.onmousedown = e => {
    resizing = true;
    sx = e.clientX;
    sy = e.clientY;
    sw = modal.offsetWidth;
    sh = modal.offsetHeight;
    e.preventDefault();
  };

  window.addEventListener("mousemove", e => {
    if (!resizing) return;
    modal.style.width = Math.max(520, sw + e.clientX - sx) + "px";
    modal.style.height = Math.max(320, sh + e.clientY - sy) + "px";
  });

  window.addEventListener("mouseup", () => {
    resizing = false;
  });
}


/* METHODOLOGY_LIBRARY_UI_V2_20261023: independent, non-publishing editor */

// METHODOLOGY_LIBRARY_PREVIEW_BLACK_V1
(function(){
  if (document.getElementById('methodology-library-preview-black-style')) return;
  const style = document.createElement('style');
  style.id = 'methodology-library-preview-black-style';
  style.textContent = `
    #methodology-library-v2-overlay #ml-preview,
    #methodology-library-v2-overlay #ml-preview * {
      color: #111827 !important;
    }
  `;
  document.head.appendChild(style);
})();

window.openMethodologyLibraryV2 = async function(courseKey, selectedLessonNo) {
  if (!courseKey) { alert('Спочатку обери курс'); return; }
  const existing=document.getElementById('methodology-library-v2-overlay');
  if(existing) { existing.focus(); return; }
  const overlay=document.createElement('div');
  overlay.id='methodology-library-v2-overlay'; overlay.tabIndex=-1;
  overlay.style.cssText='position:fixed;inset:0;background:rgba(15,23,42,.72);z-index:100001;overflow:auto;padding:18px;box-sizing:border-box';
  overlay.innerHTML=`<div role="dialog" aria-modal="true" aria-label="Бібліотека методичок" style="max-width:1200px;margin:auto;background:#fff;color:#111827;border-radius:14px;padding:20px;box-sizing:border-box">
  <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap"><h2 style="margin:0">📚 Бібліотека методичок V2</h2><button id="ml-close" type="button">✕ Закрити</button></div>
  <p style="color:#475569">Курс: <strong id="ml-course"></strong> · Локальна SQLite · Без публікації у Telegram</p>
  <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0"><label>Розділ: <select id="ml-scope"><option value="all">Усі документи</option><option value="general">Загальні матеріали курсу</option><option value="lesson">Матеріали уроку</option></select></label><label>Номер уроку: <input id="ml-lesson" type="number" min="1" style="width:80px" /></label><button id="ml-refresh" type="button">↻ Оновити</button><button id="ml-create" type="button">＋ Новий документ</button><label><input id="ml-archived" type="checkbox" /> Показати архів</label></div>
  <div style="display:grid;grid-template-columns:minmax(200px,30%) minmax(0,1fr);gap:16px"><div style="border:1px solid #cbd5e1;border-radius:8px;padding:10px"><strong>Документи</strong><label style="display:block;margin-top:9px;font-size:13px">Сортування: <select id="ml-sort" style="max-width:100%;padding:5px"><option value="number-asc">За номером ↑</option><option value="number-desc">За номером ↓</option><option value="updated">За датою редагування</option></select></label><div id="ml-list" style="max-height:65vh;overflow:auto;margin-top:10px"></div></div>
  <div style="min-width:0"><div id="ml-empty">Обери документ або створи новий.</div><div id="ml-editor" hidden>
  <label>Назва документа <input id="ml-title" maxlength="250" style="width:100%;box-sizing:border-box;padding:8px;margin:5px 0 10px" /></label>
  <div id="ml-meta" style="font-size:13px;color:#475569;margin-bottom:10px"></div>
  <!-- METHODOLOGY_LIBRARY_TWO_AI_MODES_V1 -->
  <label style="display:block;margin:6px 0 10px"><b>Режим AI-генерації</b>
    <select id="ml-generation-mode" style="display:block;width:100%;box-sizing:border-box;padding:8px;margin-top:5px">
      <option value="source_transform" selected>Генерація за моїм текстом (без експертних джерел)</option>
      <option value="expert_methodology">Експертна генерація (база знань)</option>
    </select>
  </label>
  <label>Промпт для AI <textarea id="ml-prompt" rows="3" style="width:100%;box-sizing:border-box;padding:8px;margin:5px 0 10px"></textarea></label>
  <label>Текст методички (Markdown) <textarea id="ml-content" rows="18" style="width:100%;box-sizing:border-box;padding:8px;margin:5px 0 10px;font-family:monospace"></textarea></label>
  <div style="display:flex;gap:8px;flex-wrap:wrap"><button id="ml-save" type="button">💾 Зберегти версію</button><button id="ml-save-new" type="button">📄 Зберегти як новий документ</button><button id="ml-ai-whole" type="button">🤖 AI · весь документ</button><button id="ml-ai-selection" type="button">✨ AI · вибраний фрагмент</button><button id="ml-pdf-v2" type="button">📄 PDF локально</button><button id="ml-drive-v2" type="button">☁️ PDF на Google Drive</button><button id="ml-table" type="button">▦ Вставити таблицю</button><button id="ml-tarot" type="button">🃏 Вставити аркан</button><button id="ml-preview-toggle" type="button">👁 Перегляд</button><button id="ml-versions" type="button">🕘 Історія</button><button id="ml-archive" type="button">🗃 Архівувати</button><button id="ml-unarchive" type="button" hidden>↩ Відновити з архіву</button><button id="ml-delete" type="button" style="color:#b91c1c">🗑 Видалити назавжди</button></div>
  <div id="ml-history" hidden style="margin-top:12px;padding:10px;border:1px solid #cbd5e1;border-radius:8px"></div><pre id="ml-preview" hidden style="white-space:pre-wrap;overflow-wrap:anywhere;background:#f8fafc;border:1px solid #cbd5e1;padding:12px;border-radius:8px"></pre>
  </div></div></div><p id="ml-status" role="status" style="min-height:24px;color:#166534"></p></div>`;
  document.body.appendChild(overlay);
  const $=id=>overlay.querySelector('#'+id);
  $('ml-course').textContent=courseKey;
  $('ml-lesson').value=Number(selectedLessonNo)||1;
  let active=null, dirty=false, loading=false;
  const status=(s,error=false)=>{ $('ml-status').textContent=s; $('ml-status').style.color=error?'#b91c1c':'#166534'; };
  async function post(path,data){
    const r=await fetch('/api/methodology-library/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result=await r.json().catch(()=>({}));
    if(!r.ok||result.ok===false) throw new Error(typeof result.detail==='string'?result.detail:JSON.stringify(result.detail||result.error||('HTTP '+r.status)));
    return result;
  }
  const confirmDiscard=()=>!dirty||confirm('Є незбережені зміни. Відкинути їх?');
  const scopeLesson=()=>{const n=Number($('ml-lesson').value); if(!Number.isInteger(n)||n<1) throw new Error('Вкажи коректний номер уроку');return n;};
  function showDoc(doc){active=doc;dirty=false;$('ml-empty').hidden=true;$('ml-editor').hidden=false;$('ml-title').value=doc.title||'';$('ml-prompt').value=doc.prompt||'';$('ml-content').value=doc.content||'';window.regresologRefreshVisualPreview?.('ml-content');$('ml-meta').textContent=(doc.lesson_no==null?'Загальний документ':'Урок '+doc.lesson_no)+' · Редакція '+doc.revision;$('ml-history').hidden=true;$('ml-preview').hidden=true;setArchiveControls();}
  function setArchiveControls(){
    const archived=!!active?.archived_at;
    $('ml-archive').hidden=archived;
    $('ml-unarchive').hidden=!archived;
    for(const id of ['ml-save','ml-save-new','ml-ai-whole','ml-ai-selection','ml-pdf-v2','ml-drive-v2','ml-table','ml-tarot'])
      $(id).disabled=archived;
    for(const id of ['ml-title','ml-prompt','ml-content']) $(id).readOnly=archived;
  }
  async function refresh(){
    const result=await post('list',{course_key:courseKey,all_lessons:true,include_archived:$('ml-archived').checked});
    const scope=$('ml-scope').value, lesson=scope==='lesson'?scopeLesson():null;
    // METHODOLOGY_LIBRARY_SORT_V1
    const docs=result.documents.filter(d=>scope==='all'||(scope==='general'?d.lesson_no==null:d.lesson_no===lesson));
    // Extract Arcana number from title only; never confuse lesson number with Arcana number.
    const arcanaSortNumber = d => {
      const title=String(d.title||'').trim();
      const matches=[
        title.match(/^(?:№\s*)?(\d{1,2})\s*(?:[-–—.:)]\s*)?(?:аркан\w*|енергі\w*)\b/i),
        title.match(/^(?:№\s*)?(\d{1,2})\s*[-–—.:)]\s*[^\d]/i),
        title.match(/\b(?:аркан\w*|енергі\w*)\s*(?:№\s*)?(\d{1,2})(?!\d)/i),
      ];
      for(const match of matches){
        if(match){const n=Number(match[1]);if(n>=1&&n<=22)return n;}
      }
      return null;
    };
    const sortMode=$('ml-sort').value;
    docs.sort((a,b)=>{
      if(sortMode==='updated'){
        const dates=String(b.updated_at||'').localeCompare(String(a.updated_at||''));
        return dates||String(b.document_id||'').localeCompare(String(a.document_id||''));
      }
      const an=arcanaSortNumber(a),bn=arcanaSortNumber(b);
      if(an===null&&bn!==null)return 1;
      if(bn===null&&an!==null)return -1;
      if(an!==null&&bn!==null&&an!==bn)return sortMode==='number-desc'?bn-an:an-bn;
      return String(a.title||'').localeCompare(String(b.title||''),'uk',{numeric:true}) || String(a.document_id||'').localeCompare(String(b.document_id||''));
    });
    $('ml-list').replaceChildren();
    if(!docs.length){const p=document.createElement('p');p.textContent='Документів поки немає.';$('ml-list').append(p);}
    docs.forEach(d=>{const b=document.createElement('button');b.type='button';b.style.cssText='display:block;width:100%;text-align:left;margin:6px 0;padding:9px;border:1px solid #cbd5e1;border-radius:6px;background:#f8fafc;color:#111827;cursor:pointer';b.textContent=(d.lesson_no==null?'📁 Загальне':'📘 Урок '+d.lesson_no)+' · '+d.title+' (v'+d.revision+')'+(d.archived_at?' [архів]':'');b.addEventListener('click',async()=>{if(!confirmDiscard())return;try{const x=await post('get',{document_id:d.document_id});showDoc(x.document);status('Документ відкрито');}catch(e){status(e.message,true);}});$('ml-list').append(b);});
  }
  $('ml-close').onclick=()=>{if(confirmDiscard())overlay.remove();};
  overlay.addEventListener('keydown',e=>{if(e.key==='Escape'&&confirmDiscard())overlay.remove();});
  for(const id of ['ml-title','ml-prompt','ml-content']) $(id).addEventListener('input',()=>{dirty=true;});
  $('ml-refresh').onclick=async()=>{try{await refresh();status('Список оновлено');}catch(e){status(e.message,true);}};
  $('ml-scope').onchange=async()=>{try{await refresh();}catch(e){status(e.message,true);}};
  $('ml-lesson').onchange=async()=>{try{await refresh();}catch(e){status(e.message,true);}};
  $('ml-archived').onchange=async()=>{try{await refresh();}catch(e){status(e.message,true);}};
  $('ml-sort').onchange=async()=>{try{await refresh();}catch(e){status(e.message,true);}};
  $('ml-create').onclick=async()=>{if(!confirmDiscard())return;try{const title=prompt('Назва нової методички:');if(title===null)return;if(!title.trim())throw new Error('Назва не може бути порожньою');const scope=$('ml-scope').value;const lesson_no=scope==='lesson'?scopeLesson():null;const r=await post('create',{course_key:courseKey,lesson_no,title:title.trim(),prompt:'',content:''});const x=await post('get',{document_id:r.document_id});showDoc(x.document);await refresh();status('Документ створено локально. Редакція 1.');}catch(e){status(e.message,true);}};
  // METHODOLOGY_LIBRARY_SEPARATE_ARCANA_V1
  const mlArcanaNames = {1:'МАГ',2:'ЖРИЦЯ',3:'ІМПЕРАТРИЦЯ',4:'ІМПЕРАТОР',5:'ІЄРОФАНТ',6:'ЗАКОХАНІ',7:'КОЛІСНИЦЯ',8:'СИЛА',9:'ВІДЛЮДНИК',10:'КОЛЕСО ФОРТУНИ',11:'СПРАВЕДЛИВІСТЬ',12:'ПОВІШЕНИЙ',13:'СМЕРТЬ',14:'ПОМІРНІСТЬ',15:'ДИЯВОЛ',16:'ВЕЖА',17:'ЗІРКА',18:'МІСЯЦЬ',19:'СОНЦЕ',20:'СУД',21:'СВІТ',22:'ДУРЕНЬ'};
  function mlArcanaNumber(title, instruction, markdown) {
    const extract = value => {
      const text = String(value || '');
      const m = text.match(/(?:^|[^\d])(\d{1,2})\s*(?:[-–—.]\s*)?(?:-?\s*го\s*)?(?:аркан(?:а|у|ом)?|енергі[яї])(?=$|[^а-яіїєґ])/i) || text.match(/аркан(?:а|у|ом)?\s*№?\s*(\d{1,2})(?!\d)/i);
      const n = m ? Number(m[1]) : 0;
      return mlArcanaNames[n] ? n : null;
    };
    const fromTitle = extract(title);
    if (fromTitle) return fromTitle;
    const fromPrompt = extract(instruction);
    if (fromPrompt) return fromPrompt;
    const image = String(markdown || '').match(/tarot:\/\/major\/(\d{2})_[a-z_]+\.jpg/i);
    if (image) {
      const imageNumber = Number(image[1]) + 1;
      if (mlArcanaNames[imageNumber]) return imageNumber;
    }
    return extract(String(markdown || '').slice(0, 3500));
  }
  function mlArcanaTitle(number) { return number + ' ЕНЕРГІЯ — ' + mlArcanaNames[number]; }
  function mlGenericTitle(title) { return !String(title || '').trim() || /(?:^|[·\s])(?:методичка\s*[·:-]?\s*)?урок\s*\d+\b/i.test(title); }

  // METHODOLOGY_LIBRARY_SAFE_NEW_V2: explicit new document never updates active document.
  async function mlSaveSeparate() {
    if(!active) return;
    const title=$('ml-title').value.trim();
    const instruction=$('ml-prompt').value;
    const markdown=$('ml-content').value;
    if(!markdown.trim()) {status('Новий документ порожній. Спочатку введи або згенеруй текст.',true);return;}
    const number=mlArcanaNumber('',instruction,markdown);
    const name=number ? mlArcanaTitle(number) : title;
    if(!name) {status('Вкажи назву нового документа.',true);return;}
    if(!confirm('Створити НОВИЙ документ «'+name+'»?\n\nПоточний документ та його версії залишаться без змін.'))return;
    const button=$('ml-save-new');button.disabled=true;
    try {
      const created=await post('create',{course_key:active.course_key,lesson_no:active.lesson_no,title:name,prompt:instruction,content:markdown});
      const fresh=await post('get',{document_id:created.document_id});
      showDoc(fresh.document);
      await refresh();
      status('Створено ОКРЕМИЙ документ «'+fresh.document.title+'» · v1. Старий не змінено.');
    } catch(e) {status('Не створено: '+e.message,true);}
    finally {button.disabled=false;}
  }
  $('ml-save-new').onclick=mlSaveSeparate;
  $('ml-save').onclick=async()=>{
    if(!active)return;
    try {
      const title=$('ml-title').value.trim();
      const instruction=$('ml-prompt').value;
      const markdown=$('ml-content').value;
      if(!title) throw new Error('Назва документа не може бути порожньою');
      // Compare saved content FIRST: a stale/generic lesson title or edited prompt
      // must not redefine the identity of the previously saved document.
      const savedContentNumber=mlArcanaNumber('', '', active.content);
      const savedTitleNumber=mlGenericTitle(active.title)?null:mlArcanaNumber(active.title,'','');
      const previousNumber=savedContentNumber || savedTitleNumber || mlArcanaNumber('',active.prompt,'');
      const nextContentNumber=mlArcanaNumber('', '', markdown);
      const nextNumber=nextContentNumber || mlArcanaNumber(mlGenericTitle(title)?'':title,instruction,'');
      if(previousNumber && nextNumber && previousNumber!==nextNumber) {
        status('Виявлено інший Аркан. Використай «Зберегти як новий документ» — попередній не буде перезаписано.',true);
        return;
      }
      if(!previousNumber && nextNumber && String(active.content||'').trim()) {
        status('Аркан попереднього документа невідомий. Для безпечного збереження використай «Зберегти як новий документ».',true);
        return;
      }
      const r=await post('save',{document_id:active.document_id,expected_revision:active.revision,title,prompt:instruction,content:markdown});
      const fresh=await post('get',{document_id:active.document_id});
      showDoc(fresh.document);
      await refresh();
      status('Збережено «'+fresh.document.title+'» · редакція '+r.revision);
    } catch(e) {status('Не збережено: '+e.message,true);}
  };

  // METHODOLOGY_LIBRARY_FEATURES_V2_20261023
  async function aiGenerate(mode) {
    if(!active) return;
    const field=$('ml-content');
    const start=field.selectionStart, end=field.selectionEnd;
    const selection=field.value.slice(start,end);
    if(mode==='selection' && !selection.trim()) {status('Спочатку виділи фрагмент у тексті',true);return;}
    const instruction=$('ml-prompt').value.trim();
    if(!instruction) {status('Введи промпт для AI',true);return;}
    const message=mode==='selection'
      ? 'AI замінить вибраний фрагмент у редакторі (без автозбереження). Продовжити?'
      : 'AI замінить увесь текст у редакторі (без автозбереження). Продовжити?';
    if(!confirm(message)) return;
    const btn=$('ml-ai-'+(mode==='selection'?'selection':'whole'));
    btn.disabled=true;
    try {
      status('Генерація AI... Зміни не зберігаються автоматично.');
      const result=await post('ai/generate',{
        document_id:active.document_id,
        prompt:instruction,
        content:field.value,
        selection,
        mode,
        generation_mode:$('ml-generation-mode').value
      });
      if(mode==='selection') field.setRangeText(result.content,start,end,'end');
      else field.value=result.content;
      dirty=true;
      status('AI завершив генерацію. Перевір результат і натисни «Зберегти версію».');
    } catch(e) {status('Помилка AI: '+e.message,true);}
    finally {btn.disabled=false;}
  }
  $('ml-ai-whole').onclick=()=>aiGenerate('whole');
  $('ml-ai-selection').onclick=()=>aiGenerate('selection');
  $('ml-pdf-v2').onclick=async()=>{
    if(!active) return;
    if(dirty) {status('Спочатку збережи зміни перед PDF',true);return;}
    const btn=$('ml-pdf-v2');btn.disabled=true;
    try {
      status('Формування PDF...');
      const result=await post('pdf/export',{document_id:active.document_id,expected_revision:active.revision});
      // METHODOLOGY_UNIFIED_LOCAL_PDF_V3: no browser Save As dialog.
      void result.download_url;
      status('PDF збережено на Mac у server/data/methodology_library/ · редакція '+result.revision+'.');
    } catch(e) {status('Помилка PDF: '+e.message,true);}
    finally {btn.disabled=false;}
  };


  // METHODOLOGY_LIBRARY_DRIVE_INDEPENDENT_V1
  $('ml-drive-v2').onclick=async()=>{
    if(!active) return;
    if(dirty) {status('Спочатку збережи зміни перед завантаженням на Google Drive',true);return;}
    if(active.archived_at) {status('Архівований документ не можна завантажити',true);return;}
    const id=active.document_id, revision=active.revision;
    const btn=$('ml-drive-v2'); btn.disabled=true;
    try {
      status('Формую PDF вибраної методички та завантажую на Google Drive...');
      const result=await post('drive/upload',{document_id:id,expected_revision:revision,public:true});
      if(result.document_id!==id || result.revision!==revision || !result.drive_url)
        throw new Error('Сервер повернув некоректні дані документа');
      status('PDF завантажено на Google Drive: ');
      const a=document.createElement('a');
      a.href=result.drive_url; a.target='_blank'; a.rel='noopener noreferrer';
      a.textContent='🔗 Відкрити PDF на Google Drive';
      $('ml-status').appendChild(a);
    } catch(e) {status('Google Drive: '+e.message,true);}
    finally {btn.disabled=false;}
  };

  $('ml-tarot').onclick=()=>window.regresologInsertMajorArcana($('ml-content'),()=>{dirty=true;status('Аркан вставлено. Збережи версію перед PDF.');});
  $('ml-table').onclick=()=>{const f=$('ml-content');f.setRangeText('\n| Показник | Значення |\n| --- | --- |\n| Приклад | Текст |\n',f.selectionStart,f.selectionEnd,'end');dirty=true;f.focus();};
  $('ml-preview-toggle').onclick=()=>{const p=$('ml-preview');p.hidden=!p.hidden;if(!p.hidden) p.innerHTML=window.regresologTarotLayoutRender($('ml-content').value);};
  $('ml-versions').onclick=async()=>{if(!active)return;try{const x=await post('versions',{document_id:active.document_id});const h=$('ml-history');h.replaceChildren();h.hidden=false;const head=document.createElement('strong');head.textContent='Історія версій';h.append(head);x.versions.forEach(v=>{const line=document.createElement('div');line.style.margin='8px 0';const label=document.createElement('span');label.textContent='v'+v.revision+' · '+v.saved_at+' ';line.append(label);const view=document.createElement('button');view.type='button';view.textContent='Переглянути';view.onclick=async()=>{try{const a=await post('version/get',{document_id:active.document_id,expected_revision:active.revision,restore_revision:v.revision});const pre=document.createElement('pre');pre.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:300px;overflow:auto';pre.textContent=a.version.content;h.querySelectorAll('pre').forEach(x=>x.remove());h.append(pre);}catch(e){status(e.message,true);}};line.append(view);const restore=document.createElement('button');restore.type='button';restore.textContent='Відновити як нову версію';restore.style.marginLeft='8px';restore.onclick=async()=>{if(!confirmDiscard()||!confirm('Відновити версію '+v.revision+'? Поточна залишиться в історії.'))return;try{await post('restore',{document_id:active.document_id,expected_revision:active.revision,restore_revision:v.revision});const z=await post('get',{document_id:active.document_id});showDoc(z.document);await refresh();status('Версію відновлено');}catch(e){status(e.message,true);}};line.append(restore);h.append(line);});}catch(e){status(e.message,true);}};
  $('ml-archive').onclick=async()=>{if(!active||!confirmDiscard()||!confirm('Архівувати документ? Його можна буде відновити.'))return;try{await post('archive',{document_id:active.document_id});active=null;dirty=false;$('ml-editor').hidden=true;$('ml-empty').hidden=false;await refresh();status('Документ архівовано');}catch(e){status(e.message,true);}};
  $('ml-unarchive').onclick=async()=>{if(!active||!confirm('Відновити документ з архіву?'))return;try{await post('unarchive',{document_id:active.document_id});const x=await post('get',{document_id:active.document_id});showDoc(x.document);await refresh();status('Документ відновлено з архіву');}catch(e){status(e.message,true);}};
  // SIMPLE_DELETE_CONFIRM_V2
  $('ml-delete').onclick=async()=>{
    if(!active)return;
    const docId=active.document_id;
    const revision=active.revision;
    const title=active.title||'Без назви';
    const message='Видалити назавжди «'+title+'»?\n\n'+
      'Документ, усі його версії та пов’язаний запис у звичайному редакторі будуть видалені з бази. '+
      'Локальні PDF і файли Google Drive залишаться.';
    if(!window.confirm(message))return;
    const btn=$('ml-delete');
    btn.disabled=true;
    try{
      const result=await post('delete',{
        document_id:docId,expected_revision:revision,confirmation:'DELETE'
      });
      if(!result?.ok)throw new Error('Сервер не підтвердив видалення');
      active=null;dirty=false;
      $('ml-editor').hidden=true;$('ml-empty').hidden=false;
      await refresh();
      const check=await post('list',{course_key:courseKey,all_lessons:true,include_archived:true});
      if(check.documents?.some(d=>d.document_id===docId)){
        throw new Error('Сервер підтвердив видалення, але документ залишився у списку. Перевір серверний журнал.');
      }
      status('Документ видалено назавжди');
    }catch(e){
      status('Помилка видалення: '+e.message,true);
    }finally{btn.disabled=false;}
  };
  try{await refresh();status('Бібліотеку завантажено');}catch(e){status('Помилка завантаження: '+e.message,true);}
  overlay.focus();
};


// REGRESOLOG_LIVE_ARCANA_PREVIEW_V1
// Read-only visual pane beneath the Markdown editor. Markdown remains authoritative.
(function () {
  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }
  function renderMarkdown(text) {
    const lines=String(text||'').split('\n');
    let html='', table=false;
    const close=()=>{if(table){html+='</tbody></table>';table=false;}};
    for(const line of lines) {
      const s=line.trim();
      const image=s.match(/^!\[([^\]\n]{0,150})\]\(tarot:\/\/major\/([a-z0-9_]+\.jpg)(?:\?width=(small|medium|large)(?:&align=(left|center|right|wrap-left|wrap-right))?)?\)$/);
      if(image){close();const w={small:125,medium:190,large:265}[image[3]||'medium'];const pos=image[4]||'center';
        const side=pos.startsWith('wrap-')?pos.slice(5):'';
        // Float the figure itself; no clear/flow-root between it and the text.
        // The explicit width prevents the figure's default margins from
        // occupying the whole line and pushing following text underneath.
        const alignStyle=side
          ? 'float:'+side+';width:'+w+'px;max-width:45%;margin:'+(side==='left'?'6px 18px 12px 0':'6px 0 12px 18px')+';'
          : 'width:'+w+'px;max-width:100%;margin:14px '+(pos==='left'?'auto 0 14px 0':pos==='right'?'0 0 14px auto':'auto')+';';
        html+='<figure style="'+alignStyle+'"><img loading="lazy" alt="'+escapeHtml(image[1])+'" src="/api/methodology-library/tarot/major/'+image[2]+'" style="display:block;width:100%;height:auto;border-radius:5px"><figcaption style="color:#64748b;font-size:12px;text-align:center">'+escapeHtml(image[1])+'</figcaption></figure>';continue;}
      if(/^\|(?:[^|]+\|)+$/.test(s)) {
        const cells=s.slice(1,-1).split('|').map(x=>x.trim());
        if(cells.every(x=>/^:?-{3,}:?$/.test(x)))continue;
        if(!table){html+='<table style="border-collapse:collapse;width:100%;margin:10px 0"><tbody>';table=true;}
        html+='<tr>'+cells.map(x=>'<td style="border:1px solid #cbd5e1;padding:7px">'+escapeHtml(x)+'</td>').join('')+'</tr>';continue;
      }
      close();
      if(!s){html+='<div style="height:9px"></div>';continue;}
      const heading=s.match(/^(#{1,4})\s+(.+)$/);
      if(heading){const n=heading[1].length;html+='<h'+n+'>'+escapeHtml(heading[2])+'</h'+n+'>';continue;}
      html+='<p style="white-space:pre-wrap;margin:4px 0">'+escapeHtml(line)+'</p>';
    }
    close();return '<div style="display:flow-root">'+html+'</div>';
  }
  window.regresologTarotLayoutRender=renderMarkdown;
  function attach(id) {
    const field=document.getElementById(id);
    if(!field || field.dataset.arcanaLivePreview==='1')return;
    field.dataset.arcanaLivePreview='1';
    const pane=document.createElement('section');
    pane.id=id+'-arcana-live';
    pane.style.cssText='margin:10px 0 14px;padding:14px;border:1px solid #cbd5e1;border-radius:10px;background:#fff;color:#111827;max-height:520px;overflow:auto;overflow-wrap:anywhere';
    const heading=document.createElement('div');heading.textContent='🖼 Візуальний вигляд методички · зображення відображаються нижче';
    heading.style.cssText='font-weight:700;font-size:13px;color:#475569;margin-bottom:10px';
    const body=document.createElement('div');body.className='arcana-live-body';
    pane.append(heading,body);
    field.insertAdjacentElement('afterend',pane);
    const update=()=>{body.innerHTML=renderMarkdown(field.value);};
    field.addEventListener('input',update);
    field.addEventListener('change',update);
    field._regresologArcanaPreviewUpdate=update;
    update();
  }
  window.regresologRefreshVisualPreview=function(id){const field=document.getElementById(id);if(field&&field._regresologArcanaPreviewUpdate)field._regresologArcanaPreviewUpdate();};
  const scan=()=>{attach('methodology-content');attach('ml-content');};
  const observer=new MutationObserver(scan);
  const start=()=>{observer.observe(document.body,{childList:true,subtree:true});scan();};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();

// TAROT_MAJOR_PICKER_V1_20261023
// Shared gallery for both methodology editors. Inserts a portable local image marker.
window.regresologInsertMajorArcana = async function(textarea, onInsert) {
  if (!textarea) return;
  const savedStart=textarea.selectionStart, savedEnd=textarea.selectionEnd; // TAROT_LAYOUT_PATCH_V1_20261023
  let cards;
  try {
    const response = await fetch('/api/methodology-library/tarot/major', {cache:'no-store'});
    if (!response.ok) throw new Error('HTTP '+response.status);
    const result = await response.json();
    cards = result.cards || [];
    if (!cards.length) throw new Error('Карти не знайдено у локальній бібліотеці');
  } catch(e) { alert('Не вдалося відкрити аркани: '+e.message); return; }
  const overlay = document.createElement('div');
  overlay.style.cssText='position:fixed;inset:0;z-index:100005;background:rgba(15,23,42,.8);display:flex;align-items:center;justify-content:center;padding:20px';
  const panel = document.createElement('div');
  panel.style.cssText='width:min(940px,100%);max-height:92vh;overflow:auto;background:#fff;color:#111827;padding:18px;border-radius:12px';
  const header=document.createElement('div');
  header.style.cssText='display:flex;justify-content:space-between;gap:12px;align-items:center';
  const title=document.createElement('h3');title.textContent='🃏 Вставити Старший Аркан';title.style.margin='0';
  const close=document.createElement('button');close.type='button';close.textContent='✕ Закрити';
  header.append(title,close);panel.append(header);
  const label=document.createElement('label');label.textContent='Розмір карти у PDF: ';
  const size=document.createElement('select');
  for(const [value,name] of [['small','Малий (44 мм)'],['medium','Середній (67 мм)'],['large','Великий (93 мм)']]) {
    const o=document.createElement('option');o.value=value;o.textContent=name;if(value==='medium')o.selected=true;size.append(o);
  }
  label.append(size);label.style.cssText='display:block;margin:14px 0';panel.append(label);
  // TAROT_LAYOUT_PATCH_V1_20261023: layout is saved in the Markdown marker.
  const alignLabel=document.createElement('label');alignLabel.textContent='Розташування карти: ';
  const align=document.createElement('select');
  for(const [value,name] of [['center','По центру'],['left','Ліворуч'],['right','Праворуч'],['wrap-left','Ліворуч · текст поруч'],['wrap-right','Праворуч · текст поруч']]) {
    const option=document.createElement('option');option.value=value;option.textContent=name;align.append(option);
  }
  alignLabel.append(align);alignLabel.style.cssText='display:block;margin:10px 0 16px';panel.append(alignLabel);
  const grid=document.createElement('div');
  grid.style.cssText='display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:12px';
  const dismiss=()=>overlay.remove();close.onclick=dismiss;
  overlay.addEventListener('click',e=>{if(e.target===overlay)dismiss();});
  overlay.addEventListener('keydown',e=>{if(e.key==='Escape')dismiss();});
  for(const card of cards) {
    const btn=document.createElement('button');btn.type='button';
    btn.style.cssText='background:#f8fafc;color:#111827;border:1px solid #cbd5e1;border-radius:8px;padding:8px;cursor:pointer';
    const img=document.createElement('img');img.src=card.url;img.alt=card.title;img.loading='lazy';
    img.style.cssText='width:100%;height:150px;object-fit:contain';
    const caption=document.createElement('div');caption.textContent=card.number+' · '+card.title;
    caption.style.cssText='font-size:12px;margin-top:6px';btn.append(img,caption);
    btn.onclick=()=>{
      const marker='\n\n!['+card.title+'](tarot://major/'+card.filename+'?width='+size.value+'&align='+align.value+')\n\n';
      textarea.setRangeText(marker,savedStart,savedEnd,'end');
      textarea.focus();textarea.dispatchEvent(new Event('input',{bubbles:true}));dismiss();if(onInsert)onInsert();
    };
    grid.append(btn);
  }
  panel.append(grid);overlay.append(panel);document.body.append(overlay);close.focus();
};

// TAROT_WRAP_FIX_V2_20261023


// CALC_ANIMATION_V1: independent animated calculation video tool
(function(){
  const ID='calc-animation-tool';
  function mount(){
    const target=document.getElementById('lesson-editor');
    if(!target||document.getElementById(ID))return;
    const panel=document.createElement('details');panel.id=ID;
    panel.style.cssText='border:1px solid #b7c7dd;border-radius:12px;padding:14px;margin:16px 0;background:#f8fafc';
    panel.innerHTML=`<summary style="cursor:pointer;font-weight:700">🎬 Анімація розрахунків — голос + формули → MP4</summary>
      <p style="font-size:13px">Завантаж аудіо лектора, синхронізуй кроки через AI, перевір час і формули, потім створи відео.</p>
      <label>Дата народження</label><input id="calc-date" value="25.04.1988" style="width:180px"/>
      <label>Текст методики та формули (обов’язково)</label><textarea id="calc-methodology" style="width:100%;min-height:220px;margin:8px 0" placeholder="Встав повний текст розрахунку: правила, формули, результати"></textarea>
      <label>Аудіо лектора</label><input id="calc-audio" type="file" accept="audio/*,video/mp4" />
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin:12px 0">
      <button type="button" id="calc-upload">1. Завантажити аудіо</button>
      <button type="button" id="calc-plan">2. AI-синхронізація</button>
      <button type="button" id="calc-plan-manual">Без AI (рівні інтервали)</button>
      <button type="button" id="calc-render">3. Створити MP4</button></div>
      <p id="calc-status" style="font-size:13px"></p>
      <label>Кроки анімації (JSON; можна змінити час, формули та назви)</label>
      <textarea id="calc-cues" style="width:100%;min-height:220px;font-family:monospace" placeholder="Спочатку натисни AI-синхронізація"></textarea>
      <div id="calc-output"></div>`;
    target.prepend(panel);
    const $=x=>panel.querySelector('#'+x),status=s=>$('calc-status').textContent=s;
    const context=()=>{
      const key=window.__calcCurrentCourseKey || (document.querySelector('[data-course-key].active')||{}).dataset?.courseKey;
      const n=window.__calcCurrentLessonNo || 1;
      if(!key)throw Error('Не знайдено ключ курсу. Перевідкрий курс.');
      return {course_key:key,lesson_no:n,date:$('calc-date').value.trim()};
    };
    async function post(url,body){const r=await fetch('/api/courses/animation/'+url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();if(!r.ok||!j.ok)throw Error(j.detail||j.error||'Помилка');return j;}
    $('calc-upload').onclick=async()=>{try{const f=$('calc-audio').files[0];if(!f)throw Error('Вибери аудіофайл');const c=context(),fd=new FormData();fd.append('course_key',c.course_key);fd.append('lesson_no',c.lesson_no);fd.append('file',f);status('Завантаження…');const r=await fetch('/api/courses/animation/upload-audio',{method:'POST',body:fd});const j=await r.json();if(!r.ok)throw Error(j.detail||'Помилка');status('✅ Аудіо завантажено');}catch(e){status('❌ '+e.message)}};
    async function plan(use_ai){try{status('Аналіз аудіо…');const r=await post('plan',{...context(),use_ai,methodology:$('calc-methodology').value});$('calc-cues').value=JSON.stringify(r.cues,null,2);status('✅ Кроки підготовлено. Перевір час та формули перед створенням MP4.'+(r.warnings?.length?' ⚠️ '+r.warnings.join(' | '):''));}catch(e){status('❌ '+e.message)}}
    $('calc-plan').onclick=()=>plan(true);$('calc-plan-manual').remove();
    $('calc-render').onclick=async()=>{try{status('Створюється відео, зачекай…');const r=await post('render',{...context(),cues:JSON.parse($('calc-cues').value)});const link=document.createElement('a');link.href=r.download_url;link.textContent='⬇️ Завантажити MP4';link.style.cssText='display:inline-block;margin:10px;font-weight:bold';$('calc-output').replaceChildren(link);status('✅ MP4 готовий. Переглянь перед публікацією в Telegram.');}catch(e){status('❌ '+e.message)}};
  }
  const observer=new MutationObserver(()=>{if(document.getElementById('lesson-editor')&&!document.getElementById(ID))mount()});
  document.addEventListener('DOMContentLoaded',()=>{mount();observer.observe(document.body,{childList:true,subtree:true})});
})();

// CALC_METHODOLOGY_V2


// UNIVERSAL_ANIMATION_V8_UI
(function(){
  function mount(){
    const date=document.getElementById('calc-date');
    if(!date||document.getElementById('v8-topic-label'))return;
    const label=document.createElement('label');label.id='v8-topic-label';
    label.textContent='Тема анімації (відображається у відео)';
    label.style.cssText='display:block;font-weight:600;margin:12px 0 5px';
    date.parentElement.insertBefore(label,date);
    date.placeholder='Наприклад: Енергетичні центри';
    date.style.width='min(100%,550px)';
    const old=date.parentElement.querySelectorAll('label');
    old.forEach(x=>{if(x!==label&&x.textContent.includes('Дата народження'))x.style.display='none'});
    const section=document.createElement('details');
    section.style.cssText='margin:14px 0;padding:12px;border:1px solid #ccd5e2;border-radius:9px';
    section.innerHTML=`<summary style="cursor:pointer;font-weight:600">🎨 Кольори та заголовок відео</summary>
      <p style="font-size:12px">Налаштування застосовуються під час наступного створення MP4. Кольори наразі спільні для всіх анімацій.</p>
      <label>Додатковий верхній заголовок <input id="v8-heading" style="width:100%" placeholder="Порожньо — без заголовка"></label>
      <div id="v8-colors" style="display:flex;flex-wrap:wrap;gap:12px;margin:12px 0"></div>
      <button type="button" id="v8-save" style="padding:8px 14px">Зберегти кольори</button>
      <span id="v8-status"></span>`;
    date.parentElement.appendChild(section);
    const names={background:'Фон',eyebrow:'Верхній текст',title:'Назва сцени',formula:'Формула / основний текст',result:'Результат',date:'Тема'};
    const defaults={background:'#09182f',eyebrow:'#c0c9d8',title:'#ffd166',formula:'#ffffff',result:'#ffd166',date:'#ffffff'};
    for(const [key,name] of Object.entries(names)){
      const l=document.createElement('label');l.style.cssText='display:flex;align-items:center;gap:6px';
      l.textContent=name;const inp=document.createElement('input');inp.type='color';inp.id='v8-'+key;inp.value=defaults[key];l.appendChild(inp);
      section.querySelector('#v8-colors').appendChild(l);
    }
    async function load(){try{
      const r=await fetch('/api/courses/animation/studio/style');if(!r.ok)return;
      const cfg=await r.json();section.querySelector('#v8-heading').value=cfg.heading||'';
      for(const key of Object.keys(names))if(/^#[0-9a-fA-F]{6}$/.test(cfg.colors?.[key]||''))section.querySelector('#v8-'+key).value=cfg.colors[key];
    }catch(e){}}
    section.querySelector('#v8-save').onclick=async()=>{
      const colors={};for(const key of Object.keys(names))colors[key]=section.querySelector('#v8-'+key).value;
      try{const r=await fetch('/api/courses/animation/studio/style',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({heading:section.querySelector('#v8-heading').value,colors})});
      if(!r.ok)throw Error(await r.text());section.querySelector('#v8-status').textContent=' ✅ Збережено';
      }catch(e){section.querySelector('#v8-status').textContent=' ❌ '+e.message}
    };load();
  }
  document.addEventListener('DOMContentLoaded',()=>{mount();new MutationObserver(mount).observe(document.body,{childList:true,subtree:true})});
})();


// CALC_STUDIO_V7: self-contained editor inside existing animation panel.
(function(){
  const css=`<style>
  .cs7-grid{display:grid;grid-template-columns:110px 1fr 1fr;gap:7px;margin:8px 0}
  .cs7-grid input,.cs7-grid textarea,.cs7-grid select{width:100%;box-sizing:border-box;padding:6px}
  .cs7-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
  .cs7-row label{font-size:12px}
  .cs7-row input[type=number]{width:80px}
  .cs7-btn{padding:7px 10px;cursor:pointer;border:1px solid #94a3b8;border-radius:6px}
  .cs7-card{border:1px solid #cbd5e1;border-radius:9px;padding:10px;margin:10px 0}
  .cs7-list{max-height:300px;overflow:auto}
  .cs7-list button{display:block;width:100%;text-align:left;padding:7px;margin:3px 0}
  </style>`;
  function mount(){
    const panel=document.getElementById('calc-animation-tool');
    if(!panel||panel.querySelector('#cs7-root'))return;
    const box=document.createElement('div');box.id='cs7-root';
    box.innerHTML=css+`<details class="cs7-card"><summary><b>🎛️ Редактор сцен і аудіо</b></summary>
      <p style="font-size:12px">Редагуй кроки, зберігай сценарій, обробляй звук і створюй MP4 без повторної AI-синхронізації.</p>
      <div class="cs7-row"><button class="cs7-btn" id="cs7-load">Завантажити збережений план</button>
      <button class="cs7-btn" id="cs7-import">Взяти JSON із поля вище</button>
      <button class="cs7-btn" id="cs7-add">+ Сцена</button><button class="cs7-btn" id="cs7-save">Зберегти сценарій</button></div>
      <div class="cs7-list" id="cs7-list"></div>
      <div class="cs7-card"><b>Редагування вибраної сцени</b>
      <div class="cs7-row"><label>Початок (сек) <input type="number" id="cs7-start" min="0" step="0.1"></label>
      <button class="cs7-btn" id="cs7-up">↑ Раніше</button><button class="cs7-btn" id="cs7-down">↓ Пізніше</button>
      <button class="cs7-btn" id="cs7-del">Видалити</button></div>
      <label>Заголовок <input id="cs7-title" style="width:100%"></label>
      <label>Формула <textarea id="cs7-formula" rows="2" style="width:100%"></textarea></label>
      <label>Результат <textarea id="cs7-result" rows="2" style="width:100%"></textarea></label>
      <div class="cs7-row"><button class="cs7-btn" id="cs7-apply">Застосувати до JSON</button></div></div>
      <div class="cs7-card"><b>🎙️ Аудіоредактор</b>
      <p style="font-size:12px">Час у секундах. «Вирізати» видаляє фрагмент усередині треку. Обробка створює резервну копію оригіналу.</p>
      <audio id="cs7-player" controls style="width:100%"></audio>
      <div class="cs7-row"><button class="cs7-btn" id="cs7-audio-load">Прослухати завантажене аудіо</button>
      <button class="cs7-btn" id="cs7-mark-a">Поточний час → початок вирізання</button>
      <button class="cs7-btn" id="cs7-mark-b">Поточний час → кінець вирізання</button></div>
      <div class="cs7-row">
      <label>Залишити від <input id="cs7-trim-a" type="number" value="0" min="0" step="0.1"></label>
      <label>До <input id="cs7-trim-b" type="number" value="0" min="0" step="0.1"></label>
      <label>Вирізати від <input id="cs7-cut-a" type="number" value="0" min="0" step="0.1"></label>
      <label>До <input id="cs7-cut-b" type="number" value="0" min="0" step="0.1"></label></div>
      <div class="cs7-row"><label><input id="cs7-hp" type="checkbox"> Фільтр низьких частот (гул)</label>
      <label><input id="cs7-comp" type="checkbox"> Компресор голосу</label></div>
      <div class="cs7-row"><label>Шумозаглушення 0–1 <input id="cs7-noise" type="number" min="0" max="1" step="0.1" value="0"></label>
      <label>Низькі dB <input id="cs7-low" type="number" min="-12" max="12" value="0"></label>
      <label>Середні dB <input id="cs7-mid" type="number" min="-12" max="12" value="0"></label>
      <label>Високі dB <input id="cs7-high" type="number" min="-12" max="12" value="0"></label></div>
      <button class="cs7-btn" id="cs7-process">Обробити аудіо</button>
      <p style="font-size:12px">Після вирізання або обрізання аудіо перевір часові позначки сцен — вони автоматично не зсуваються.</p></div>
      <p id="cs7-status"></p></details>`;
    panel.appendChild(box);
    const el=id=>box.querySelector('#'+id);
    const status=s=>el('cs7-status').textContent=s;
    let cues=[],selected=0;
    const context=()=>{
      const key=window.__calcCurrentCourseKey || document.querySelector('[data-course-key].active')?.dataset?.courseKey;
      const lesson=window.__calcCurrentLessonNo || 1;
      if(!key)throw Error('Не знайдено поточний курс');
      return {course_key:key,lesson_no:lesson,date:panel.querySelector('#calc-date')?.value||'25.04.1988'};
    };
    const getnum=id=>Number(el(id).value||0);
    async function post(endpoint,data){
      const r=await fetch('/api/courses/animation/studio/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      const j=await r.json();if(!r.ok||!j.ok)throw Error(j.detail||'Помилка');return j;
    }
    function readForm(){
      if(!cues.length)return;
      cues[selected]={start:getnum('cs7-start'),title:el('cs7-title').value,formula:el('cs7-formula').value,result:el('cs7-result').value};
    }
    function refresh(){
      el('cs7-list').replaceChildren();
      cues.forEach((cue,i)=>{
        const btn=document.createElement('button');btn.className='cs7-btn';
        btn.textContent=(i===selected?'● ':'')+`${i+1}. ${Number(cue.start).toFixed(1)} с — ${cue.title||'Без назви'}`;
        btn.onclick=()=>{readForm();selected=i;refresh()};el('cs7-list').appendChild(btn);
      });
      const c=cues[selected]||{start:0,title:'',formula:'',result:''};
      el('cs7-start').value=c.start;el('cs7-title').value=c.title||'';
      el('cs7-formula').value=c.formula||'';el('cs7-result').value=c.result||'';
    }
    function importJson(){
      const val=JSON.parse(panel.querySelector('#calc-cues').value);
      if(!Array.isArray(val))throw Error('Очікується масив сцен');
      cues=val;selected=0;refresh();
    }
    el('cs7-import').onclick=()=>{try{importJson();status('Сцени завантажені в редактор')}catch(e){status('❌ '+e.message)}};
    el('cs7-load').onclick=async()=>{
      try{const c=context();const r=await fetch(`/api/courses/animation/studio/plan/${encodeURIComponent(c.course_key)}/${c.lesson_no}`);
        const j=await r.json();if(!r.ok)throw Error(j.detail||'Помилка');
        cues=j.cues||[];selected=0;refresh();status('План завантажено')}
      catch(e){status('❌ '+e.message)}
    };
    el('cs7-add').onclick=()=>{readForm();cues.push({start:cues.length?Number(cues[cues.length-1].start)+5:0,title:'Нова сцена',formula:'',result:''});selected=cues.length-1;refresh()};
    el('cs7-del').onclick=()=>{if(!cues.length)return;cues.splice(selected,1);selected=Math.max(0,Math.min(selected,cues.length-1));refresh()};
    el('cs7-up').onclick=()=>{readForm();if(selected>0){[cues[selected-1],cues[selected]]=[cues[selected],cues[selected-1]];selected--;refresh()}};
    el('cs7-down').onclick=()=>{readForm();if(selected<cues.length-1){[cues[selected+1],cues[selected]]=[cues[selected],cues[selected+1]];selected++;refresh()}};
    el('cs7-apply').onclick=()=>{try{readForm();cues.sort((a,b)=>Number(a.start)-Number(b.start));selected=0;panel.querySelector('#calc-cues').value=JSON.stringify(cues,null,2);refresh();status('JSON оновлено. Натисни «Створити MP4»')}catch(e){status('❌ '+e.message)}};
    el('cs7-save').onclick=async()=>{
      try{readForm();cues.sort((a,b)=>Number(a.start)-Number(b.start));const j=await post('save-plan',{...context(),cues});
        panel.querySelector('#calc-cues').value=JSON.stringify(j.cues,null,2);selected=0;refresh();status('✅ Сценарій збережено, JSON оновлено')}
      catch(e){status('❌ '+e.message)}
    };
    function loadAudio(){
      const c=context();el('cs7-player').src=`/api/courses/animation/studio/audio/${encodeURIComponent(c.course_key)}/${c.lesson_no}?v=${Date.now()}`;
    }
    el('cs7-audio-load').onclick=()=>{try{loadAudio()}catch(e){status('❌ '+e.message)}};
    el('cs7-mark-a').onclick=()=>el('cs7-cut-a').value=el('cs7-player').currentTime.toFixed(1);
    el('cs7-mark-b').onclick=()=>el('cs7-cut-b').value=el('cs7-player').currentTime.toFixed(1);
    el('cs7-process').onclick=async()=>{
      try{
        if(!confirm('Обробити аудіо? Оригінал буде збережено як резервна копія.'))return;
        status('Обробка аудіо…');
        const r=await post('process-audio',{...context(),
          trim_start:getnum('cs7-trim-a'),trim_end:getnum('cs7-trim-b'),
          cut_start:getnum('cs7-cut-a'),cut_end:getnum('cs7-cut-b'),
          highpass:el('cs7-hp').checked,compressor:el('cs7-comp').checked,
          noise_reduction:getnum('cs7-noise'),eq_low:getnum('cs7-low'),
          eq_mid:getnum('cs7-mid'),eq_high:getnum('cs7-high')});
        loadAudio();
        status('✅ Аудіо оброблено. Оригінал: '+r.backup+(r.timing_changed?' ⚠️ Час сцен потрібно перевірити!':''));
      }catch(e){status('❌ '+e.message)}
    };
    // Keep the editor in sync with the existing AI JSON, without overwriting edits.
    const orig=panel.querySelector('#calc-plan');
    if(orig)orig.addEventListener('click',()=>{status('Після AI-синхронізації натисни «Взяти JSON із поля вище».')});
  }
  const observer=new MutationObserver(()=>{if(document.getElementById('calc-animation-tool')&&!document.getElementById('cs7-root'))mount()});
  document.addEventListener('DOMContentLoaded',()=>{mount();observer.observe(document.body,{childList:true,subtree:true})});
})();


// CALC_WAVEFORM_V10
(function(){
  'use strict';
  const instances=new WeakSet();
  function init(){
    const audio=document.getElementById('cs7-player');
    if(!audio||instances.has(audio))return;
    instances.add(audio);
    const holder=document.createElement('div');
    holder.className='calc-waveform-v10';
    holder.style.cssText='border:1px solid #cbd5e1;border-radius:9px;padding:10px;margin:12px 0;background:#f8fafc';
    holder.innerHTML=`
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        <strong>〰️ Звукова хвиля</strong>
        <button type="button" data-act="load">Показати хвилю</button>
        <button type="button" data-act="zoomout">− Масштаб</button>
        <button type="button" data-act="zoomin">+ Масштаб</button>
        <button type="button" data-act="full">Увесь трек</button>
        <button type="button" data-act="setcut">Виділення → вирізати</button>
        <button type="button" data-act="settrim">Виділення → залишити</button>
      </div>
      <canvas aria-label="Звукова хвиля: перетягни мишею, щоб вибрати фрагмент" style="width:100%;height:200px;display:block;border-radius:6px;cursor:crosshair;background:#0f172a;touch-action:none"></canvas>
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;margin-top:6px">
        <span data-role="view">Завантаж аудіо для побудови хвилі</span>
        <span data-role="selection">Виділення: немає</span>
      </div>
      <p style="font-size:12px;margin:7px 0 0">Клік — перейти до часу. Перетягування — виділити фрагмент. Масштаб змінює лише перегляд, не звук.</p>`;
    audio.insertAdjacentElement('afterend',holder);
    const canvas=holder.querySelector('canvas');
    const view=holder.querySelector('[data-role=view]');
    const selected=holder.querySelector('[data-role=selection]');
    let peaks=null,duration=0,windowStart=0,windowEnd=0,selA=null,selB=null,dragStart=null,dragging=false;
    let requestId=0;
    const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
    const fmt=n=>{n=Math.max(0,n);const m=Math.floor(n/60);return `${m}:${(n%60).toFixed(1).padStart(4,'0')}`};
    function rect(){return canvas.getBoundingClientRect()}
    function xToTime(x){const r=rect();return windowStart+clamp(x/r.width,0,1)*(windowEnd-windowStart)}
    function timeToX(t,w){return (t-windowStart)/(windowEnd-windowStart)*w}
    function draw(){
      const r=rect();if(r.width<1)return;
      const dpr=Math.min(2,window.devicePixelRatio||1);
      const w=Math.round(r.width*dpr),h=Math.round(200*dpr);
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
      const ctx=canvas.getContext('2d');if(!ctx)return;
      ctx.fillStyle='#0f172a';ctx.fillRect(0,0,w,h);
      const mid=h/2;
      ctx.strokeStyle='#475569';ctx.beginPath();ctx.moveTo(0,mid);ctx.lineTo(w,mid);ctx.stroke();
      if(!peaks||!duration)return;
      const a=windowStart/duration*peaks.length,b=windowEnd/duration*peaks.length;
      ctx.fillStyle='#7c83ff';
      for(let x=0;x<w;x++){
        const i0=Math.floor(a+(b-a)*x/w),i1=Math.max(i0+1,Math.ceil(a+(b-a)*(x+1)/w));
        let v=0;
        for(let i=i0;i<i1&&i<peaks.length;i++)v=Math.max(v,peaks[i]||0);
        const amp=Math.max(1,v*(h*.43));
        ctx.fillRect(x,mid-amp,1,amp*2);
      }
      if(selA!==null&&selB!==null){
        const left=clamp(timeToX(Math.min(selA,selB),w),0,w);
        const right=clamp(timeToX(Math.max(selA,selB),w),0,w);
        ctx.fillStyle='rgba(250,204,21,.24)';ctx.fillRect(left,0,right-left,h);
        ctx.strokeStyle='#facc15';ctx.lineWidth=2;
        for(const x of [left,right]){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}
      }
      const now=audio.currentTime||0;
      if(now>=windowStart&&now<=windowEnd){
        const x=timeToX(now,w);ctx.strokeStyle='#22d3ee';ctx.lineWidth=2;
        ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();
      }
      ctx.fillStyle='#cbd5e1';ctx.font=`${11*dpr}px sans-serif`;
      const tickCount=8;
      for(let i=0;i<=tickCount;i++){
        const t=windowStart+(windowEnd-windowStart)*i/tickCount;
        const x=w*i/tickCount;
        ctx.fillText(fmt(t),Math.min(w-55*dpr,x+3*dpr),14*dpr);
      }
      view.textContent=`Перегляд: ${fmt(windowStart)} – ${fmt(windowEnd)} / ${fmt(duration)}`;
      selected.textContent=selA===null?'Виділення: немає':`Виділення: ${fmt(Math.min(selA,selB))} – ${fmt(Math.max(selA,selB))}`;
    }
    async function load(){
      const src=audio.currentSrc||audio.src;
      if(!src)throw Error('Спочатку натисни «Прослухати завантажене аудіо»');
      const token=++requestId;
      view.textContent='Завантаження та аналіз звукової хвилі…';
      const response=await fetch(src,{credentials:'same-origin'});
      if(!response.ok)throw Error(`Не вдалося завантажити аудіо (${response.status})`);
      const bytes=await response.arrayBuffer();
      if(token!==requestId)return;
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC)throw Error('Браузер не підтримує Web Audio API');
      const ctx=new AC();
      let buffer;
      try{buffer=await ctx.decodeAudioData(bytes)}finally{await ctx.close()}
      if(token!==requestId)return;
      duration=buffer.duration;
      const bins=Math.min(120000,Math.max(2000,Math.ceil(duration*100)));
      const channelCount=buffer.numberOfChannels;
      const channels=Array.from({length:channelCount},(_,i)=>buffer.getChannelData(i));
      peaks=new Float32Array(bins);
      const step=buffer.length/bins;
      for(let i=0;i<bins;i++){
        const begin=Math.floor(i*step),end=Math.min(buffer.length,Math.ceil((i+1)*step));
        const stride=Math.max(1,Math.floor((end-begin)/24));
        let peak=0;
        for(let k=begin;k<end;k+=stride){
          for(const ch of channels)peak=Math.max(peak,Math.abs(ch[k]));
        }
        peaks[i]=peak;
      }
      windowStart=0;windowEnd=duration;selA=null;selB=null;draw();
    }
    function selection(){
      if(selA===null||selB===null||Math.abs(selB-selA)<.05)throw Error('Спочатку виділи фрагмент на хвилі');
      return [Math.min(selA,selB),Math.max(selA,selB)];
    }
    holder.querySelector('[data-act=load]').onclick=()=>load().catch(e=>view.textContent='❌ '+e.message);
    holder.querySelector('[data-act=full]').onclick=()=>{if(!duration)return;windowStart=0;windowEnd=duration;draw()};
    function zoom(factor){
      if(!duration)return;
      const center=clamp(audio.currentTime||((windowStart+windowEnd)/2),windowStart,windowEnd);
      const width=clamp((windowEnd-windowStart)*factor,Math.min(2,duration),duration);
      windowStart=clamp(center-width/2,0,Math.max(0,duration-width));
      windowEnd=windowStart+width;draw();
    }
    holder.querySelector('[data-act=zoomin]').onclick=()=>zoom(.5);
    holder.querySelector('[data-act=zoomout]').onclick=()=>zoom(2);
    holder.querySelector('[data-act=setcut]').onclick=()=>{
      try{const [a,b]=selection();document.getElementById('cs7-cut-a').value=a.toFixed(2);document.getElementById('cs7-cut-b').value=b.toFixed(2)}
      catch(e){selected.textContent='❌ '+e.message}
    };
    holder.querySelector('[data-act=settrim]').onclick=()=>{
      try{const [a,b]=selection();document.getElementById('cs7-trim-a').value=a.toFixed(2);document.getElementById('cs7-trim-b').value=b.toFixed(2)}
      catch(e){selected.textContent='❌ '+e.message}
    };
    canvas.addEventListener('pointerdown',e=>{
      if(!duration)return;
      canvas.setPointerCapture(e.pointerId);
      dragStart=xToTime(e.clientX-rect().left);selA=dragStart;selB=dragStart;dragging=true;draw();
    });
    canvas.addEventListener('pointermove',e=>{
      if(!dragging)return;
      selB=xToTime(e.clientX-rect().left);draw();
    });
    canvas.addEventListener('pointerup',e=>{
      if(!dragging)return;dragging=false;
      selB=xToTime(e.clientX-rect().left);
      if(Math.abs(selB-dragStart)<.10){audio.currentTime=selB;selA=null;selB=null}
      draw();
    });
    canvas.addEventListener('pointercancel',()=>{dragging=false;draw()});
    audio.addEventListener('timeupdate',draw);
    audio.addEventListener('loadedmetadata',()=>{
      if(!peaks&&audio.duration&&Number.isFinite(audio.duration)){duration=audio.duration;windowEnd=duration;draw()}
    });
    // A processed file changes the audio src: refresh waveform automatically.
    const obs=new MutationObserver(()=>{
      if(audio.src&&audio.src!==audio.dataset.waveformSrc){
        audio.dataset.waveformSrc=audio.src;peaks=null;duration=0;selA=null;selB=null;
        load().catch(e=>view.textContent='❌ '+e.message);
      }
    });
    obs.observe(audio,{attributes:true,attributeFilter:['src']});
    if(audio.src){audio.dataset.waveformSrc=audio.src;load().catch(e=>view.textContent='❌ '+e.message)}
    if(window.ResizeObserver)new ResizeObserver(draw).observe(canvas);
  }
  function boot(){
    init();
    const obs=new MutationObserver(()=>{if(document.getElementById('cs7-player')&&!document.querySelector('.calc-waveform-v10'))init()});
    obs.observe(document.body,{childList:true,subtree:true});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);
  else boot();
})();


// CALC_AUDIO_SPACE_TOGGLE_V11
(function () {
  'use strict';
  document.addEventListener('keydown', function (event) {
    if (event.code !== 'Space' || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const audio = document.getElementById('cs7-player');
    if (!audio || !audio.isConnected) return;
    const editor = document.getElementById('cs7-root');
    if (!editor || !editor.isConnected) return;
    // Never intercept typing, form controls, buttons or editable regions.
    const active = document.activeElement;
    if (active) {
      const tag = active.tagName ? active.tagName.toLowerCase() : '';
      if (['input', 'textarea', 'select', 'button', 'summary', 'audio', 'video'].includes(tag) || active.isContentEditable || active.closest('[contenteditable="true"], [role="textbox"], [role="button"], [role="slider"]')) return;
    }
    // Only while the audio editor is expanded/visible.
    const section = editor.closest('details');
    if (section && !section.open) return;
    if (!audio.currentSrc && !audio.src) return;
    event.preventDefault();
    if (audio.paused || audio.ended) {
      if (audio.ended) audio.currentTime = 0;
      const promise = audio.play();
      if (promise && typeof promise.catch === 'function') promise.catch(function (err) {
        const status = document.getElementById('cs7-status');
        if (status) status.textContent = '❌ Не вдалося запустити аудіо: ' + err.message;
      });
    } else {
      audio.pause();
    }
  });
})();


// CALC_CLIP_EDITOR_V12 — browser-based, non-destructive clip editing
(function(){
'use strict';
const initialized = new WeakSet();
function setup(){
 const player=document.getElementById('cs7-player');
 if(!player||initialized.has(player))return;
 initialized.add(player);
 const root=document.createElement('section');
 root.style.cssText='margin:14px 0;padding:14px;border:1px solid #b9c8dc;border-radius:10px;background:#f8fafc';
 root.innerHTML=`
 <h3 style="margin:0 0 8px">✂️ Монтаж аудіо — кліпи</h3>
 <p style="font-size:12px">Розрізай, видаляй, пересувай і склеюй фрагменти. Оригінал не змінюється. Спочатку натисни «Завантажити трек».</p>
 <div style="display:flex;gap:6px;flex-wrap:wrap;margin:10px 0">
  <button type="button" data-a="load">Завантажити трек</button>
  <button type="button" data-a="split">Розрізати в позиції</button>
  <button type="button" data-a="cut">Вирізати виділене</button>
  <button type="button" data-a="delete">Видалити кліп</button>
  <button type="button" data-a="left">← Кліп ліворуч</button>
  <button type="button" data-a="right">Кліп праворуч →</button>
  <button type="button" data-a="join">Склеїти всі</button>
  <button type="button" data-a="undo">↶ Скасувати</button>
  <button type="button" data-a="redo">↷ Повторити</button>
 </div>
 <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0">
  <label>Позиція, сек <input type="number" data-n="cursor" min="0" step="0.01" value="0" style="width:90px"></label>
  <label>Виділення від <input type="number" data-n="a" min="0" step="0.01" value="0" style="width:90px"></label>
  <label>до <input type="number" data-n="b" min="0" step="0.01" value="0" style="width:90px"></label>
  <button type="button" data-a="selection">Взяти виділення з хвилі</button>
 </div>
 <div style="overflow-x:auto"><canvas data-wave style="display:block;width:100%;height:180px;min-width:420px;background:#101c34;border-radius:6px;cursor:crosshair;touch-action:none"></canvas></div>
 <div data-clips style="display:flex;gap:5px;flex-wrap:wrap;margin:10px 0"></div>
 <div style="display:flex;gap:7px;flex-wrap:wrap;margin:10px 0">
  <button type="button" data-a="play">▶ Прослухати монтаж</button>
  <button type="button" data-a="pause">⏸ Пауза</button>
  <button type="button" data-a="stop">■ Стоп</button>
  <button type="button" data-a="export">⬇ Експортувати WAV</button>
 </div>
 <div data-status style="font-size:12px;color:#334155">Клік на хвилі — позиція. Перетягування — виділення.</div>
 <p style="font-size:12px">Після експорту WAV завантаж готовий файл через «Аудіо лектора» → «Завантажити аудіо», щоб використовувати його для MP4. Якщо тривалість змінилася, синхронізуй сцени повторно.</p>`;
 const target=document.querySelector('.calc-waveform-v10')||player;
 target.insertAdjacentElement('afterend',root);
 const q=s=>root.querySelector(s), btn=k=>q('[data-a="'+k+'"]'), num=k=>q('[data-n="'+k+'"]');
 const canvas=q('[data-wave]'), status=q('[data-status]');
 const ctx=canvas.getContext('2d');
 let source=null, sampleRate=44100, clips=[], active=0, undo=[], redo=[], drag=null;
 let preview=null, previewURL=null, playbackStart=0, playbackOffset=0, playing=false;
 const fmt=t=>Math.max(0,t).toFixed(2);
 const total=()=>clips.reduce((s,c)=>s+c.end-c.start,0);
 const length=c=>c.end-c.start;
 const snapshot=()=>clips.map(c=>({...c}));
 function commit(){undo.push(snapshot());if(undo.length>50)undo.shift();redo=[];stop();}
 function message(s){status.textContent=s;}
 function normalize(){active=Math.min(Math.max(active,0),Math.max(0,clips.length-1));draw();}
 function boundaries(){let at=0;return clips.map((c,i)=>{const o={i,begin:at,end:at+length(c)};at=o.end;return o})}
 function splitAt(time){
  if(time<=0||time>=total())return false;
  const b=boundaries().find(x=>time>x.begin+0.00001&&time<x.end-0.00001);
  if(!b)return false;
  const c=clips[b.i],point=c.start+(time-b.begin);
  clips.splice(b.i,1,{start:c.start,end:point},{start:point,end:c.end});return true;
 }
 function cut(a,b){
  a=Math.max(0,Math.min(total(),a));b=Math.max(0,Math.min(total(),b));
  if(b-a<0.02)throw Error('Спочатку виділи фрагмент на хвилі');
  commit();splitAt(b);splitAt(a);
  const bs=boundaries();clips=clips.filter((c,i)=>!(bs[i].begin>=a-0.00001&&bs[i].end<=b+0.00001));
  normalize();message('✅ Вирізано '+fmt(b-a)+' с. Натисни «Експортувати WAV» для збереження.');
 }
 function buildBuffer(){
  if(!source||!clips.length)throw Error('Немає кліпів для відтворення');
  const sr=source.sampleRate, n=source.numberOfChannels;
  const frames=clips.reduce((s,c)=>s+Math.max(0,Math.round(c.end*sr)-Math.round(c.start*sr)),0);
  if(!frames)throw Error('Порожній монтаж');
  const out=new AudioBuffer({length:frames,numberOfChannels:n,sampleRate:sr});
  for(let ch=0;ch<n;ch++){
   const dst=out.getChannelData(ch),src=source.getChannelData(ch);let offset=0;
   for(const c of clips){const from=Math.round(c.start*sr),to=Math.round(c.end*sr);const segment=src.subarray(from,to);dst.set(segment,offset);offset+=segment.length}
  }
  return out;
 }
 function stop(){if(preview){preview.pause();preview.currentTime=0;preview=null}if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null}playing=false;playbackOffset=0;}
 function wav(buffer){
  const channels=buffer.numberOfChannels,sr=buffer.sampleRate,frames=buffer.length;
  const bytes=44+frames*channels*2,ab=new ArrayBuffer(bytes),v=new DataView(ab);
  const str=(at,s)=>{for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i))};
  str(0,'RIFF');v.setUint32(4,bytes-8,true);str(8,'WAVE');str(12,'fmt ');
  v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,channels,true);
  v.setUint32(24,sr,true);v.setUint32(28,sr*channels*2,true);v.setUint16(32,channels*2,true);v.setUint16(34,16,true);
  str(36,'data');v.setUint32(40,frames*channels*2,true);
  const data=Array.from({length:channels},(_,i)=>buffer.getChannelData(i));let pos=44;
  for(let i=0;i<frames;i++)for(let ch=0;ch<channels;ch++){
   const s=Math.max(-1,Math.min(1,data[ch][i]));v.setInt16(pos,s<0?s*32768:s*32767,true);pos+=2;
  }
  return new Blob([ab],{type:'audio/wav'});
 }
 async function load(){
  const src=player.currentSrc||player.src;if(!src)throw Error('Спочатку завантаж аудіо лектора');
  message('Завантаження аудіо…');
  const response=await fetch(src,{credentials:'same-origin'});if(!response.ok)throw Error('Не вдалося прочитати аудіо: '+response.status);
  const bytes=await response.arrayBuffer();const AC=window.AudioContext||window.webkitAudioContext;
  if(!AC)throw Error('Web Audio API недоступний');
  const ac=new AC();try{source=await ac.decodeAudioData(bytes)}finally{await ac.close()}
  sampleRate=source.sampleRate;stop();clips=[{start:0,end:source.duration}];active=0;undo=[];redo=[];
  num('cursor').value=0;num('a').value=0;num('b').value=0;draw();message('✅ Завантажено '+fmt(source.duration)+' с. Оригінал не змінено.');
 }
 function draw(){
  const w=Math.max(420,Math.round(canvas.getBoundingClientRect().width||800)),h=180,dpr=Math.min(2,window.devicePixelRatio||1);
  canvas.width=Math.round(w*dpr);canvas.height=h*dpr;const W=canvas.width,H=canvas.height;
  ctx.fillStyle='#101c34';ctx.fillRect(0,0,W,H);
  if(!source||!clips.length){q('[data-clips]').replaceChildren();return}
  const sr=source.sampleRate,ch=source.getChannelData(0),bs=boundaries(),dur=total();
  ctx.fillStyle='#8b93ff';
  for(let x=0;x<W;x++){
   const t=dur*x/W, b=bs.find(b=>t>=b.begin&&t<b.end)||bs[bs.length-1];if(!b)continue;
   const c=clips[b.i],sample=Math.round((c.start+t-b.begin)*sr);
   const step=Math.max(1,Math.round(dur*sr/W/28));let peak=0;
   const end=Math.min(ch.length,sample+Math.round(dur*sr/W));
   for(let k=sample;k<end;k+=step)peak=Math.max(peak,Math.abs(ch[k]||0));
   const amp=Math.max(1,peak*H*.43);ctx.fillRect(x,H/2-amp,1,2*amp);
  }
  ctx.strokeStyle='#fbbf24';ctx.lineWidth=2;
  for(const b of bs.slice(1)){const x=b.begin/dur*W;ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,H);ctx.stroke()}
  const a=Number(num('a').value),b=Number(num('b').value);
  if(b>a){ctx.fillStyle='rgba(250,204,21,.23)';ctx.fillRect(a/dur*W,0,(b-a)/dur*W,H)}
  ctx.strokeStyle='#22d3ee';const cursor=Number(num('cursor').value)/dur*W;
  ctx.beginPath();ctx.moveTo(cursor,0);ctx.lineTo(cursor,H);ctx.stroke();
  ctx.fillStyle='#e2e8f0';ctx.font=`${12*dpr}px sans-serif`;
  for(let i=0;i<=8;i++){const t=dur*i/8;ctx.fillText(fmt(t)+'s',Math.min(W-58*dpr,W*i/8+3*dpr),15*dpr)}
  q('[data-clips]').replaceChildren();
  clips.forEach((c,i)=>{const b=document.createElement('button');b.type='button';b.style.cssText='padding:7px;border:1px solid '+(i===active?'#2563eb':'#94a3b8')+';border-radius:6px;background:'+(i===active?'#dbeafe':'white');b.textContent='Кліп '+(i+1)+' · '+fmt(length(c))+' с';b.onclick=()=>{active=i;draw()};q('[data-clips]').appendChild(b)});
 }
 const action=(name,fn)=>btn(name).addEventListener('click',()=>{try{const result=fn();if(result&&typeof result.catch==='function')result.catch(e=>message('❌ '+e.message))}catch(e){message('❌ '+e.message)}});
 action('load',load);
 action('split',()=>{if(!source)throw Error('Спочатку завантаж трек');commit();if(!splitAt(Number(num('cursor').value)))undo.pop();normalize();message('Розрізано в позиції '+num('cursor').value+' с')});
 action('cut',()=>{if(!source)throw Error('Спочатку завантаж трек');cut(Number(num('a').value),Number(num('b').value))});
 action('selection',()=>{const a=document.getElementById('cs7-cut-a'),b=document.getElementById('cs7-cut-b');if(!a||!b)throw Error('Не знайдено поля виділення');num('a').value=Number(a.value).toFixed(2);num('b').value=Number(b.value).toFixed(2);draw();message('Виділення перенесено з верхньої хвилі')});
 action('delete',()=>{if(!clips.length)throw Error('Немає кліпу');commit();clips.splice(active,1);normalize();message('Кліп видалено')});
 action('left',()=>{if(active<=0)return;commit();[clips[active-1],clips[active]]=[clips[active],clips[active-1]];active--;normalize()});
 action('right',()=>{if(active>=clips.length-1)return;commit();[clips[active+1],clips[active]]=[clips[active],clips[active+1]];active++;normalize()});
 action('join',()=>{if(!source||!clips.length)throw Error('Немає кліпів');message('✅ Кліпи автоматично склеюються без пауз під час прослуховування та експорту WAV.');});
 action('undo',()=>{if(!undo.length)return;redo.push(snapshot());clips=undo.pop();normalize();message('Скасовано')});
 action('redo',()=>{if(!redo.length)return;undo.push(snapshot());clips=redo.pop();normalize();message('Повторено')});
 action('play',()=>{if(!source||!clips.length)throw Error('Спочатку завантаж трек');stop();const blob=wav(buildBuffer());previewURL=URL.createObjectURL(blob);preview=new Audio(previewURL);preview.currentTime=Math.min(total()-.01,Math.max(0,Number(num('cursor').value)));preview.play().catch(e=>message('❌ '+e.message));playing=true;preview.addEventListener('ended',()=>{playing=false})});
 action('pause',()=>{if(!preview)return;if(preview.paused)preview.play();else preview.pause()});
 action('stop',stop);
 action('export',()=>{if(!source||!clips.length)throw Error('Немає кліпів');const blob=wav(buildBuffer());const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='lecture_edited.wav';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);message('✅ WAV експортовано. Завантаж його в поле «Аудіо лектора» та натисни «Завантажити аудіо».')});
 for(const n of ['cursor','a','b'])num(n).addEventListener('input',draw);
 function timeAt(e){const r=canvas.getBoundingClientRect();return Math.max(0,Math.min(total(),(e.clientX-r.left)/r.width*total()))}
 canvas.addEventListener('pointerdown',e=>{if(!source||!clips.length)return;drag=timeAt(e);canvas.setPointerCapture(e.pointerId);num('cursor').value=fmt(drag);num('a').value=fmt(drag);num('b').value=fmt(drag);draw()});
 canvas.addEventListener('pointermove',e=>{if(drag===null)return;num('a').value=fmt(Math.min(drag,timeAt(e)));num('b').value=fmt(Math.max(drag,timeAt(e)));draw()});
 canvas.addEventListener('pointerup',e=>{if(drag===null)return;const t=timeAt(e);num('a').value=fmt(Math.min(drag,t));num('b').value=fmt(Math.max(drag,t));drag=null;draw()});
 canvas.addEventListener('pointercancel',()=>{drag=null});
 if(window.ResizeObserver)new ResizeObserver(draw).observe(canvas);
}
function boot(){setup();new MutationObserver(()=>{if(document.getElementById('cs7-player')&&!document.querySelector('[data-wave]'))setup()}).observe(document.body,{childList:true,subtree:true})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();


// CALC_AUDIO_UNDO_V13
(function(){
  function boot(){
    const btn=document.getElementById('cs7-process');
    if(!btn||document.getElementById('calc-audio-undo-v13'))return;
    const box=document.createElement('div');box.id='calc-audio-undo-v13';
    box.style.cssText='display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0';
    box.innerHTML='<button type="button" id="calc-audio-restore-btn">↩ Скасувати обробку / відновити аудіо</button><select id="calc-audio-backups" aria-label="Резервні копії аудіо" style="max-width:340px;padding:6px"></select><button type="button" id="calc-audio-refresh-backups">Оновити список</button><span id="calc-audio-undo-status" style="font-size:12px"></span>';
    btn.insertAdjacentElement('afterend',box);
    const select=box.querySelector('#calc-audio-backups');
    const status=box.querySelector('#calc-audio-undo-status');
    const audio=document.getElementById('cs7-player');
    function context(){
      const panel=document.getElementById('calc-animation-tool');
      const key=window.__calcCurrentCourseKey||document.querySelector('[data-course-key].active')?.dataset?.courseKey;
      const lesson=window.__calcCurrentLessonNo||1;
      if(!key)throw Error('Не визначено поточний курс. Онови сторінку й вибери урок.');
      return {course_key:key,lesson_no:lesson};
    }
    async function refresh(){
      const c=context();
      const r=await fetch('/api/courses/animation/studio/audio-backups/'+encodeURIComponent(c.course_key)+'/'+c.lesson_no);
      const data=await r.json();if(!r.ok)throw Error(data.detail||'Не вдалося завантажити копії');
      select.replaceChildren();
      for(const f of data.backups){const o=document.createElement('option');o.value=f.name;o.textContent=f.name+' ('+(f.size/1048576).toFixed(1)+' МБ)';select.appendChild(o)}
      status.textContent=data.backups.length?'Знайдено копій: '+data.backups.length:'Резервних копій поки немає';
    }
    box.querySelector('#calc-audio-refresh-backups').onclick=()=>refresh().catch(e=>status.textContent='❌ '+e.message);
    box.querySelector('#calc-audio-restore-btn').onclick=async()=>{
      try{
        if(!select.value)await refresh();
        if(!select.value)throw Error('Немає резервної копії для відновлення');
        if(!confirm('Відновити '+select.value+'? Поточне аудіо буде збережене окремою резервною копією.'))return;
        const r=await fetch('/api/courses/animation/studio/audio-restore',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...context(),backup_name:select.value})});
        const data=await r.json();if(!r.ok)throw Error(data.detail||'Помилка відновлення');
        if(audio){audio.pause();audio.removeAttribute('src');audio.load();
          audio.src='/api/courses/animation/studio/audio/'+encodeURIComponent(context().course_key)+'/'+context().lesson_no+'?v='+Date.now();audio.load()}
        status.textContent='✅ Відновлено: '+data.restored+'. Перевір звук перед створенням MP4.';
        await refresh();
      }catch(e){status.textContent='❌ '+e.message}
    };
    refresh().catch(e=>status.textContent='❌ '+e.message);
  }
  function init(){boot();new MutationObserver(()=>{if(document.getElementById('cs7-process')&&!document.getElementById('calc-audio-undo-v13'))boot()}).observe(document.body,{childList:true,subtree:true})}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();


// CALC_PREVIEW_POST_V15
(function(){
  'use strict';
  const videoCache=new WeakMap();
  function init(){
    const panel=document.getElementById('calc-animation-tool');
    if(!panel||panel.querySelector('#calc-v15-preview'))return;
    const area=document.createElement('section');area.id='calc-v15-preview';
    area.style.cssText='border:1px solid #cbd5e1;border-radius:10px;padding:14px;margin:14px 0;background:#f8fafc';
    area.innerHTML=`<h3 style="margin:0 0 8px">🎬 Попередній перегляд анімації</h3>
    <p style="font-size:12px">Після створення MP4 переглянь відео зі звуком. Додавання до поста не публікує його в Telegram автоматично.</p>
    <video id="calc-v15-video" controls playsinline preload="metadata" style="width:100%;max-height:480px;background:#0b172b;border-radius:8px"></video>
    <div style="display:flex;flex-wrap:wrap;gap:9px;align-items:center;margin:10px 0">
      <button type="button" id="calc-v15-load">▶ Переглянути створене MP4</button>
      <a id="calc-v15-download" href="#" download="animation.mp4" style="display:none">⬇ Завантажити MP4</a>
    </div>
    <div style="border-top:1px solid #cbd5e1;padding-top:12px;margin-top:10px">
      <strong>📎 Додати анімацію до поста уроку</strong>
      <p style="font-size:12px">Курс і урок беруться з поточного редактора. Вкажи номер поста (частини) уроку.</p>
      <label>Номер поста <input id="calc-v15-part" type="number" min="1" max="100" value="1" style="width:75px;padding:5px"></label>
      <button type="button" id="calc-v15-attach">Додати відео до поста</button>
    </div>
    <p id="calc-v15-status" style="font-size:13px" aria-live="polite"></p>`;
    const output=panel.querySelector('#calc-output');
    if(output)output.insertAdjacentElement('afterend',area);else panel.appendChild(area);
    const el=id=>area.querySelector('#'+id);
    const status=t=>el('calc-v15-status').textContent=t;
    const context=()=>{
      const key=window.__calcCurrentCourseKey||document.querySelector('[data-course-key].active')?.dataset?.courseKey;
      const lesson=Number(window.__calcCurrentLessonNo||1);
      if(!key)throw Error('Не визначено курс. Перевідкрий урок.');
      if(!Number.isInteger(lesson)||lesson<1)throw Error('Некоректний номер уроку');
      return {key,lesson};
    };
    async function load(){
      const {key,lesson}=context();
      const url=`/api/courses/animation/video/${encodeURIComponent(key)}/${lesson}`;
      status('Завантажую MP4 для перегляду…');
      const res=await fetch(url,{credentials:'same-origin',cache:'no-store'});
      if(!res.ok){let msg='MP4 ще не створено';try{const j=await res.json();msg=j.detail||msg}catch(e){}throw Error(msg)}
      const blob=await res.blob();
      if(!blob.size)throw Error('Порожній MP4');
      const video=el('calc-v15-video');
      const prev=videoCache.get(video);if(prev)URL.revokeObjectURL(prev);
      const objectURL=URL.createObjectURL(blob);videoCache.set(video,objectURL);
      video.src=objectURL;video.load();
      const download=el('calc-v15-download');download.href=objectURL;download.download=`animation_lesson_${lesson}.mp4`;download.style.display='inline';
      status('✅ Відео готове до перегляду. Перевір звук, формули й переходи.');
      return blob;
    }
    el('calc-v15-load').onclick=()=>load().catch(e=>status('❌ '+e.message));
    el('calc-v15-attach').onclick=async()=>{
      const btn=el('calc-v15-attach');btn.disabled=true;
      try{
        const {key,lesson}=context();
        const part=Number(el('calc-v15-part').value);
        if(!Number.isInteger(part)||part<1||part>100)throw Error('Номер поста має бути 1–100');
        if(!confirm(`Додати створене MP4 до курсу «${key}», урок ${lesson}, пост ${part}? Це не публікує відео в Telegram.`))return;
        status('Завантажую готову анімацію в медіафайли поста…');
        const blob=await load();
        const form=new FormData();form.append('course_key',key);form.append('lesson_no',String(lesson));
        form.append('part_no',String(part));form.append('asset_type','video');
        form.append('file',new File([blob],`animation_lesson_${lesson}_${Date.now()}.mp4`,{type:'video/mp4'}));
        const res=await fetch('/api/courses/assets/upload',{method:'POST',body:form,credentials:'same-origin'});
        let data;try{data=await res.json()}catch(e){throw Error('Сервер повернув некоректну відповідь')}
        if(!res.ok||data.ok===false)throw Error(data.detail||data.error||`HTTP ${res.status}`);
        status(`✅ MP4 додано до уроку ${lesson}, поста ${part}. Онови редактор поста, щоб побачити відео. Telegram не змінено.`);
      }catch(e){status('❌ '+e.message)}finally{btn.disabled=false}
    };
    const render=panel.querySelector('#calc-render');
    if(render)render.addEventListener('click',()=>{
      status('Створення MP4 запущено. Після повідомлення «MP4 готовий» натисни «Переглянути створене MP4».');
    });
  }
  function boot(){init();const obs=new MutationObserver(()=>{if(document.getElementById('calc-animation-tool')&&!document.getElementById('calc-v15-preview'))init()});obs.observe(document.body,{childList:true,subtree:true})}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();


// CALC_SYNC_EDITOR_V16
(function(){
 'use strict';
 const style=document.createElement('style');style.textContent=`
 #calc-v16{margin:18px 0;padding:16px;border:1px solid #94a3b8;border-radius:12px;background:#f8fafc;color:#172033}
 #calc-v16 .v16-grid{display:grid;grid-template-columns:minmax(280px,1.5fr) minmax(230px,1fr);gap:12px}
 #calc-v16 .v16-stage{aspect-ratio:16/9;background:#101b31;color:#fff;border-radius:9px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:24px;overflow:hidden;gap:12px}
 #calc-v16 .v16-stage [data-part]{max-width:100%;overflow-wrap:anywhere;white-space:pre-wrap}
 #calc-v16 button{padding:7px 10px;cursor:pointer;margin:3px;border:1px solid #94a3b8;border-radius:6px;background:white;color:#172033}
 #calc-v16 input,#calc-v16 select,#calc-v16 textarea{width:100%;box-sizing:border-box;padding:6px;border:1px solid #94a3b8;border-radius:5px;background:white;color:#172033}
 #calc-v16 label{display:block;font-size:12px;margin:6px 0}#calc-v16 .v16-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
 #calc-v16 .v16-row>*{flex:1}#calc-v16 .v16-list{max-height:200px;overflow:auto}
 #calc-v16 .v16-list button{display:block;width:100%;text-align:left}
 @media(max-width:780px){#calc-v16 .v16-grid{grid-template-columns:1fr}}
 `;document.head.appendChild(style);
 function boot(){
 const panel=document.getElementById('calc-animation-tool');if(!panel||document.getElementById('calc-v16'))return;
 const root=document.createElement('section');root.id='calc-v16';root.innerHTML=`
 <h3>🎞️ V16 — відео + аудіо: синхронний редактор</h3>
 <p style="font-size:12px">Спочатку створи повний MP4. Тут можна переглядати звук і сцени разом, змінювати JSON та зберігати проєкт. Після редагування натисни «Створити MP4» у головному модулі.</p>
 <div class="v16-grid"><div>
 <div class="v16-stage" id="v16-stage"><div data-part="title" style="font-size:24px;font-weight:bold"></div><div data-part="formula" style="font-size:34px;font-weight:bold"></div><div data-part="result" style="font-size:24px"></div></div>
 <audio id="v16-audio" controls preload="metadata" style="width:100%;margin-top:10px"></audio>
 <div class="v16-row"><button id="v16-load" type="button">↻ Завантажити сцени + звук</button><button id="v16-play" type="button">▶ / ⏸</button><button id="v16-preview" type="button">▶ Сцена від початку</button></div>
 <label>Час <input id="v16-seek" type="range" min="0" max="100" value="0" step="0.05"></label><div id="v16-clock" style="font-size:12px">00:00 / 00:00</div>
 <h4>🎬 Готовий MP4 зі звуком</h4><video id="v16-video" controls playsinline preload="metadata" style="width:100%;background:#101b31;border-radius:8px"></video>
 <button id="v16-video-load" type="button">Відкрити згенероване MP4</button>
 </div><div><h4>Сцени JSON</h4><div id="v16-scenes" class="v16-list"></div>
 <label>Час початку, с <input id="v16-start" type="number" min="0" step="0.1"></label>
 <label>Заголовок <textarea id="v16-title" rows="2"></textarea></label>
 <label>Формула / основний текст <textarea id="v16-formula" rows="2"></textarea></label>
 <label>Результат <textarea id="v16-result" rows="2"></textarea></label>
 <div class="v16-row"><label>Колір заголовка <input id="v16-color-title" type="color" value="#ffffff"></label><label>Колір формули <input id="v16-color-formula" type="color" value="#f8ce65"></label></div>
 <div class="v16-row"><label>Колір результату <input id="v16-color-result" type="color" value="#ffffff"></label><label>Фон <input id="v16-bg" type="color" value="#101b31"></label></div>
 <label>Швидкість появи (прев'ю) <input id="v16-speed" type="range" min="0.1" max="3" step="0.1" value="1"></label>
 <div class="v16-row"><button id="v16-add" type="button">+ Сцена</button><button id="v16-remove" type="button">Видалити сцену</button></div>
 <button id="v16-save" type="button" style="font-weight:bold">💾 Зберегти JSON у проєкті</button>
 <button id="v16-render" type="button">🎬 Перейти до створення MP4</button>
 </div></div><p id="v16-status" aria-live="polite" style="font-size:13px"></p>`;
 panel.appendChild(root);
 const $=id=>root.querySelector('#'+id), status=s=>$('v16-status').textContent=s;
 const fields=['start','title','formula','result','color-title','color-formula','color-result','bg','speed'];
 let cues=[],selected=0,dirty=false,raf=0,sceneIndex=-1;
 const context=()=>{const key=window.__calcCurrentCourseKey||document.querySelector('[data-course-key].active')?.dataset?.courseKey;
 const lesson=Number(window.__calcCurrentLessonNo||1);if(!key)throw Error('Не визначено курс — відкрий потрібний урок');return {course_key:key,lesson_no:lesson,date:panel.querySelector('#calc-date')?.value||''}};
 const defaults={start:0,title:'',formula:'',result:'',color_title:'#ffffff',color_formula:'#f8ce65',color_result:'#ffffff',bg:'#101b31',speed:1};
 const get=(cue,key)=>cue?.[key]??defaults[key];
 function read(){if(!cues[selected])return;const c=cues[selected];for(const f of fields){const key=f.replace(/-/g,'_');c[key]=f==='start'||f==='speed'?Number($('v16-'+f).value):$('v16-'+f).value;}dirty=true;}
 function select(i){if(i<0||i>=cues.length)return;selected=i;const c=cues[i];for(const f of fields){const key=f.replace(/-/g,'_');$('v16-'+f).value=get(c,key)}renderList();show(c,true);}
 function renderList(){const list=$('v16-scenes');list.replaceChildren();cues.forEach((c,i)=>{const b=document.createElement('button');b.textContent=`${i===selected?'● ':' '}${i+1} · ${Number(c.start).toFixed(1)} с · ${c.title||'Сцена'}`;b.onclick=()=>{read();select(i)};list.appendChild(b)})}
 function show(c,animate=false){if(!c)return;const stage=$('v16-stage');stage.style.background=get(c,'bg');for(const f of ['title','formula','result']){const el=stage.querySelector('[data-part="'+f+'"]');el.textContent=c[f]||'';el.style.color=get(c,'color_'+f);if(animate){el.animate([{opacity:0,transform:'translateY(8px)'},{opacity:1,transform:'translateY(0)'}],{duration:Math.max(100,650/Number(get(c,'speed')||1)),fill:'both'})}}}
 function at(t){if(!cues.length)return;let i=0;for(let n=0;n<cues.length;n++)if(Number(cues[n].start)<=t)i=n;else break;if(i!==sceneIndex){sceneIndex=i;selected=i;const c=cues[i];for(const f of fields){const key=f.replace(/-/g,'_');$('v16-'+f).value=get(c,key)}renderList();show(c,true)}}
 function tick(){const audio=$('v16-audio');if(Number.isFinite(audio.duration)&&audio.duration>0){$('v16-seek').max=audio.duration;$('v16-seek').value=audio.currentTime;$('v16-clock').textContent=`${audio.currentTime.toFixed(1)} / ${audio.duration.toFixed(1)} с`;at(audio.currentTime)}raf=requestAnimationFrame(tick)}
 function importCues(){const json=panel.querySelector('#calc-cues')?.value||'[]';const arr=JSON.parse(json);if(!Array.isArray(arr))throw Error('JSON повинен бути масивом сцен');cues=arr.map(c=>({...defaults,...c})).sort((a,b)=>Number(a.start)-Number(b.start));selected=0;sceneIndex=-1;if(cues.length)select(0);else renderList();}
 async function load(){const c=context();const r=await fetch(`/api/courses/animation/studio/plan/${encodeURIComponent(c.course_key)}/${c.lesson_no}`);if(!r.ok)throw Error('Не вдалося завантажити JSON');const j=await r.json();if(Array.isArray(j.cues)&&j.cues.length){cues=j.cues.map(x=>({...defaults,...x}));cues.sort((a,b)=>Number(a.start)-Number(b.start));select(0)}else importCues();$('v16-audio').src=`/api/courses/animation/studio/audio/${encodeURIComponent(c.course_key)}/${c.lesson_no}?v=${Date.now()}`;$('v16-audio').load();dirty=false;status('✅ Сцени й аудіо завантажено. Програвай та редагуй.');}
 $('v16-load').onclick=()=>load().catch(e=>status('❌ '+e.message));
 $('v16-play').onclick=()=>{const a=$('v16-audio');if(a.paused)a.play().catch(e=>status('❌ '+e.message));else a.pause()};
 $('v16-preview').onclick=()=>{read();const a=$('v16-audio');a.currentTime=Number(cues[selected]?.start||0);sceneIndex=-1;at(a.currentTime);a.play().catch(e=>status('❌ '+e.message))};
 $('v16-seek').oninput=()=>{const a=$('v16-audio');a.currentTime=Number($('v16-seek').value);sceneIndex=-1;at(a.currentTime)};
 for(const f of fields){$('v16-'+f).addEventListener('input',()=>{read();show(cues[selected],true);renderList()})}
 $('v16-add').onclick=()=>{read();const t=$('v16-audio').currentTime||0;cues.push({...defaults,start:Math.round(t*10)/10,title:'Нова сцена'});cues.sort((a,b)=>a.start-b.start);select(cues.findIndex(c=>c.title==='Нова сцена'&&c.start===Math.round(t*10)/10));dirty=true};
 $('v16-remove').onclick=()=>{if(cues.length<=1){status('❌ Має залишитися щонайменше одна сцена');return}cues.splice(selected,1);select(Math.min(selected,cues.length-1));dirty=true};
 $('v16-save').onclick=async()=>{try{read();if(!cues.length)throw Error('Немає сцен');const c=context();const res=await fetch('/api/courses/animation/studio/v16/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...c,cues})});const data=await res.json();if(!res.ok||!data.ok)throw Error(data.detail||'Помилка збереження');cues=data.cues;const ta=panel.querySelector('#calc-cues');if(ta)ta.value=JSON.stringify(cues,null,2);dirty=false;status('✅ JSON збережено з резервною копією. Для оновлення MP4 запусти генерацію.')}catch(e){status('❌ '+e.message)}};
 $('v16-render').onclick=()=>{const ta=panel.querySelector('#calc-cues');if(ta){read();ta.value=JSON.stringify(cues,null,2)}const btn=panel.querySelector('#calc-render');if(btn){btn.scrollIntoView({behavior:'smooth',block:'center'});status('Збережи JSON, потім натисни основну кнопку генерації MP4.')}else status('Основну кнопку MP4 не знайдено.')};
 $('v16-video-load').onclick=async()=>{try{const c=context();const res=await fetch(`/api/courses/animation/video/${encodeURIComponent(c.course_key)}/${c.lesson_no}`,{cache:'no-store'});if(!res.ok)throw Error('MP4 ще не створено');const blob=await res.blob();const video=$('v16-video');if(video.dataset.objectUrl)URL.revokeObjectURL(video.dataset.objectUrl);const url=URL.createObjectURL(blob);video.dataset.objectUrl=url;video.src=url;video.load();status('✅ Готовий MP4 зі звуком завантажено.')}catch(e){status('❌ '+e.message)}};
 $('v16-audio').addEventListener('play',()=>{$('v16-video').pause()});$('v16-video').addEventListener('play',()=>{$('v16-audio').pause()});
 window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
 tick();
 }
 function start(){boot();new MutationObserver(()=>{if(document.getElementById('calc-animation-tool')&&!document.getElementById('calc-v16'))boot()}).observe(document.body,{childList:true,subtree:true})}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();


// CONTENT_AI_LIVE_PREVIEW_V17
(function(){
'use strict';
const ID='calc-live-preview-v17';
const css=document.createElement('style');
css.textContent=`#${ID}{padding:16px;margin:14px 0;border:2px solid #64748b;border-radius:12px;background:#f8fafc;color:#172033}
#${ID} .lp-layout{display:grid;grid-template-columns:minmax(300px,1.6fr) minmax(230px,1fr);gap:12px}
#${ID} .lp-screen{aspect-ratio:16/9;background:#101b31;color:white;border-radius:10px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:12px;text-align:center;padding:20px;overflow:hidden}
#${ID} .lp-screen>div{white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%}
#${ID} button{padding:8px;margin:3px;border:1px solid #94a3b8;border-radius:6px;cursor:pointer;background:white;color:#172033}
#${ID} input,#${ID} textarea{box-sizing:border-box;width:100%;padding:6px;border:1px solid #94a3b8;border-radius:5px}
#${ID} label{display:block;font-size:12px;margin:8px 0}#${ID} .lp-row{display:flex;gap:8px;flex-wrap:wrap}
#${ID} .lp-scenes{max-height:230px;overflow:auto}#${ID} .lp-scenes button{display:block;width:100%;text-align:left}
@media(max-width:850px){#${ID} .lp-layout{grid-template-columns:1fr}}`;
css.textContent+=`#${ID} .lp-v31-stage{width:100%;max-width:100%;min-width:0;transition:none;display:flex;flex-direction:column;gap:12px}
#${ID} .lp-v31-eyebrow{font-size:11px;font-weight:800;letter-spacing:2px;color:#67e8f9}
#${ID} .lp-v31-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(135px,100%),1fr));gap:10px;width:100%}
#${ID} .lp-v31-tile{min-width:0;background:linear-gradient(145deg,#233a57,#16283f);border:1px solid #3b5874;border-radius:13px;padding:15px;box-shadow:0 8px 22px #0003}
#${ID} .lp-v31-tile-no{color:#67e8f9;font-weight:900;font-size:13px;margin-bottom:8px}
#${ID} .lp-v31-tile-text{font-weight:700;font-size:clamp(13px,1.65vw,20px);overflow-wrap:anywhere;white-space:pre-wrap}
#${ID} .lp-v31-equation{padding:18px;background:#192e49;border:1px solid #486d8b;border-radius:14px;font-size:clamp(20px,3vw,34px);font-weight:900;letter-spacing:.3px;color:#f8ce65;overflow-wrap:anywhere;text-align:center}
#${ID} .lp-v31-answer{align-self:center;background:#155e75;color:#fff;padding:12px 24px;border-radius:999px;font-size:clamp(14px,1.8vw,22px);font-weight:800;overflow-wrap:anywhere;text-align:center}
#${ID} .lp-v31-timeline{display:flex;gap:9px;align-items:stretch;width:100%;position:relative}
#${ID} .lp-v31-milestone{flex:1;min-width:0;border-top:4px solid #67e8f9;background:#1b304a;border-radius:8px;padding:12px 8px}
#${ID} .lp-v31-number{font-size:14px;color:#f8ce65;font-weight:900;margin-bottom:7px}
#${ID} .lp-v31-mtext{font-size:clamp(12px,1.4vw,18px);font-weight:700;overflow-wrap:anywhere}
#${ID} .lp-v31-arcana-number{align-self:center;width:clamp(75px,13vw,130px);height:clamp(75px,13vw,130px);display:grid;place-items:center;border:3px solid #f8ce65;border-radius:50%;font-size:clamp(40px,6vw,70px);font-weight:900;color:#f8ce65;background:#24364d;box-shadow:0 0 0 8px #f8ce6512}
#${ID} .lp-v31-arcana-name{text-align:center;font-size:clamp(22px,3vw,36px);font-weight:900}
#${ID} .lp-v31-sub{text-align:center;font-size:14px;color:#cbd5e1}
#${ID} .lp-screen>div{max-width:100%}`;
css.textContent+=`#${ID} .lp-v32-stage{width:100%;height:100%;box-sizing:border-box;padding:3% 5%;font-family:Arial,sans-serif;color:#f4f8ff;display:flex;flex-direction:column}
#${ID} .lp32-head{display:flex;align-items:center;gap:10px;height:9%;color:#a3b9d1;font-size:clamp(9px,1.1vw,17px);letter-spacing:.04em}
#${ID} .lp32-accent{height:90%;width:8px;background:#f9c260;border-radius:4px;flex-shrink:0}
#${ID} .lp32-counter{margin-left:auto;white-space:nowrap}#${ID} .lp32-heading{font-size:clamp(17px,2.9vw,43px);font-weight:400;min-height:17%;display:flex;align-items:center}
#${ID} .lp32-rule{height:2px;background:#2c425f;width:100%}#${ID} .lp32-body{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;gap:4%;padding:3% 1%}
#${ID} .lp32-cards{display:flex;gap:2.5%;width:100%;height:72%;align-items:stretch}#${ID} .lp32-card{flex:1;min-width:0;background:#17324c;border:1px solid #39708c;border-radius:18px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:3%;box-sizing:border-box;text-align:center}
#${ID} .lp32-card-text{font-size:clamp(14px,2.3vw,32px);line-height:1.25;overflow-wrap:anywhere}#${ID} .lp32-card-no{font-size:clamp(11px,1.7vw,24px);color:#f9c260;margin-bottom:8px}
#${ID} .lp32-formula-panel{background:#14263f;border:1px solid #407091;border-radius:16px;min-height:48%;display:flex;flex-direction:column;justify-content:center;align-items:center;padding:3%}
#${ID} .lp32-eyebrow{font-size:clamp(10px,1.2vw,18px);color:#50d3d9;align-self:flex-start}#${ID} .lp32-equation{font-size:clamp(19px,3.2vw,46px);text-align:center;overflow-wrap:anywhere}
#${ID} .lp32-answer{background:#263e51;border:1px solid #f9c260;border-radius:15px;text-align:center;padding:2%;font-size:clamp(16px,2.1vw,31px);color:#f9c260}
#${ID} .lp32-age-line{display:flex;justify-content:space-around;position:relative;margin:8% 2% 0;height:22%}#${ID} .lp32-age-line:before{content:'';position:absolute;left:15%;right:15%;top:55%;height:5px;background:#3d6382}
#${ID} .lp32-age-point{z-index:1;display:flex;flex-direction:column;align-items:center;gap:9px;flex:1}#${ID} .lp32-age-label{font-size:clamp(14px,2vw,29px)}#${ID} .lp32-age-dot{background:#50d3d9;border-radius:50%;width:clamp(13px,3vw,38px);aspect-ratio:1}#${ID} .lp32-age-point.active .lp32-age-dot{background:#f9c260}
#${ID} .lp32-age-panel{background:#14263f;border-radius:14px;text-align:center;padding:3%;font-size:clamp(13px,2vw,28px)}#${ID} .lp32-age-result{color:#f9c260;margin-top:6px}
#${ID} .lp32-arcana-row{display:flex;gap:5%;align-items:stretch;height:78%}#${ID} .lp32-arcana-left{width:30%;border:2px solid #f9c260;border-radius:20px;display:grid;place-items:center;background:#122944}#${ID} .lp32-arcana-num{font-size:clamp(44px,8vw,110px);color:#f9c260}#${ID} .lp32-arcana-right{flex:1;display:flex;flex-direction:column;justify-content:center;gap:12%}#${ID} .lp32-arcana-desc{font-size:clamp(15px,2.2vw,32px)}#${ID} .lp32-arcana-result{font-size:clamp(20px,3vw,42px);color:#f9c260;background:#1d394f;border-radius:15px;padding:5%;text-align:center}
#${ID} .lp32-intro-panel{background:#19334e;border:1px solid #447295;border-radius:16px;padding:5%;font-size:clamp(18px,2.8vw,40px)}#${ID} .lp32-intro-result,#${ID} .lp32-overview-result{color:#f9c260;font-size:clamp(15px,2vw,30px);text-align:center}
#${ID} .lp32-overview-result{margin-top:8px}`;
css.textContent+=`#${ID} .lp-v32-stage{overflow:hidden;gap:0}#${ID} .lp32-head{flex:0 0 9%;min-height:0}#${ID} .lp32-brand:empty{display:none}#${ID} .lp32-heading{flex:0 0 auto;min-height:0;max-height:29%;line-height:1.12;font-size:clamp(17px,2.5vw,37px);padding:1.5% 0;overflow-wrap:anywhere}#${ID} .lp32-rule{flex:0 0 2px}#${ID} .lp32-body{flex:1 1 auto;min-height:0;overflow:hidden;gap:2%;padding:2% 1%}#${ID} .lp32-intro-panel{padding:3%;font-size:clamp(17px,2.35vw,34px);line-height:1.18}#${ID} .lp32-intro-result{font-size:clamp(15px,1.8vw,27px);line-height:1.15}`;
document.head.appendChild(css);
function mount(){
 const panel=document.getElementById('calc-animation-tool');
 if(!panel||document.getElementById(ID))return;
 const box=document.createElement('section');box.id=ID;
 box.innerHTML=`<h3>🎬 Живе прев'ю анімації зі звуком · V32</h3>
 <p style="font-size:12px">Після AI-синхронізації сцени автоматично з'являться тут. MP4 для прев'ю не потрібен.</p>
 <div class="lp-layout"><div>
 <div class="lp-screen" id="lp-screen"><div id="lp-title" style="font-size:25px;font-weight:bold"></div><div id="lp-formula" style="font-size:33px;font-weight:bold"></div><div id="lp-result" style="font-size:23px"></div></div>
 <audio id="lp-audio" controls style="width:100%;margin-top:10px"></audio>
 <div class="lp-row"><button type="button" id="lp-load">↻ Оновити JSON і звук</button><button type="button" id="lp-play">▶ / ⏸</button><button type="button" id="lp-from">▶ Від початку сцени</button></div>
 <input type="range" id="lp-seek" min="0" max="100" value="0" step=".05"><div id="lp-clock" style="font-size:12px">0.0 с</div>
 <p id="lp-status" style="font-size:12px"></p>
 </div><div><b>Сцени</b><div id="lp-scenes" class="lp-scenes"></div>
 <label>Початок сцени (сек) <input id="lp-start" type="number" min="0" step=".1"></label>
 <div class="lp-row" id="lp-timing-buttons"><button type="button" data-shift="-1">−1 с</button><button type="button" data-shift="-0.1">−0.1 с</button><button type="button" data-shift="0.1">+0.1 с</button><button type="button" data-shift="1">+1 с</button></div>
 <div class="lp-row"><button type="button" id="lp-time-here">📍 Початок = поточний час аудіо</button><button type="button" id="lp-time-jump">▶ Перейти до початку</button></div>
 <div id="lp-time-bounds" style="font-size:12px;color:#475569;margin:5px 0"></div>
 <label>Заголовок <textarea id="lp-title-edit" rows="2"></textarea></label>
 <label>Формула <textarea id="lp-formula-edit" rows="2"></textarea></label>
 <label>Результат <textarea id="lp-result-edit" rows="2"></textarea></label>
 <div class="lp-row"><label>Фон <input id="lp-bg" type="color" value="#101b31"></label><label>Заголовок <input id="lp-title-color" type="color" value="#ffffff"></label><label>Формула <input id="lp-formula-color" type="color" value="#f8ce65"></label><label>Результат <input id="lp-result-color" type="color" value="#ffffff"></label></div>
 <fieldset id="lp-block-editor" style="border:1px solid #94a3b8;border-radius:8px;padding:9px;margin:10px 0">
 <legend>▣ Виділення тексту блоками</legend>
 <label>Редагувати блок <select id="lp-block-target" style="width:100%;padding:6px"><option value="title">Заголовок</option><option value="formula">Формула</option><option value="result">Результат</option></select></label>
 <label><input id="lp-block-enabled" type="checkbox" style="width:auto"> Показувати підкладку під текстом</label>
 <div class="lp-row"><label>Колір підкладки <input id="lp-block-fill" type="color" value="#263958"></label>
 <label>Колір рамки <input id="lp-block-stroke" type="color" value="#64748b"></label></div>
 <label><input id="lp-block-border" type="checkbox" style="width:auto"> Показувати рамку</label>
 <label>Заокруглення <input id="lp-block-radius" type="range" min="0" max="36" step="1" value="14"></label>
 <label>Відступ усередині <input id="lp-block-padding" type="range" min="4" max="32" step="1" value="12"></label>
 <label>Ширина блоку, % <input id="lp-block-width" type="range" min="40" max="100" step="1" value="90"></label>
 <p style="font-size:11px">Зміни видно одразу. Для MP4 натисни «Застосувати до JSON».</p>
 </fieldset>
 <fieldset id="lp-motion-panel" style="border:1px solid #94a3b8;border-radius:8px;padding:10px;margin:10px 0">
 <legend>🎞 Анімація кожного блоку · V20</legend>
 <p style="font-size:11px">Час відраховується від початку сцени. Налаштуй порядок появи заголовка, формули й результату.</p>
 <label>Блок <select id="lp-motion-target"><option value="title">Заголовок</option><option value="formula">Формула</option><option value="result">Результат</option></select></label>
 <label>Ефект <select id="lp-motion-effect"><option value="fade-up">Плавна поява знизу</option><option value="fade">Плавна поява</option><option value="slide-right">Поява справа</option><option value="none">Без ефекту</option></select></label>
 <label>Затримка від початку сцени, сек <input id="lp-motion-delay" type="number" min="0" max="60" step=".1" value="0"></label>
 <label>Тривалість появи, сек <input id="lp-motion-duration" type="number" min=".1" max="10" step=".1" value=".65"></label>
 <div class="lp-row"><button type="button" id="lp-motion-test">▶ Переглянути появу блоків</button><button type="button" id="lp-motion-sequence">1 → 2 → 3 (авто)</button></div>
 </fieldset>
 <label>Швидкість появи <input id="lp-speed" type="range" min=".1" max="3" step=".1" value="1"></label>
 <button type="button" id="lp-apply">↳ Застосувати до JSON</button>
 <button type="button" id="lp-save">💾 Зберегти сценарій</button>
 </div></div>`;
 // Place immediately after the original JSON textarea and before the large audio editor.
 const cuesField=panel.querySelector('#calc-cues');
 if(cuesField){cuesField.insertAdjacentElement('afterend',box)}else panel.prepend(box);
 // Avoid showing two synchronized preview editors if V16 was installed.
 const old=document.getElementById('calc-v16');if(old)old.style.display='none';
 const $=id=>box.querySelector('#'+id);
 let cues=[],selected=0,dirty=false,lastIndex=-1;
 const status=t=>$('lp-status').textContent=t;
 const ctx=()=>({course_key:window.__calcCurrentCourseKey||document.querySelector('[data-course-key].active')?.dataset.courseKey,
 lesson_no:Number(window.__calcCurrentLessonNo||1)});
 function fieldsToCue(){
  const c=cues[selected];if(!c)return;
  // CONTENT_AI_EDITOR_SYNC_V50: manual edits become authoritative for every renderer.
  const oldTitle=String(c.title||''),oldFormula=String(c.formula||''),oldResult=String(c.result||'');
  c.title=$('lp-title-edit').value;
  c.formula=$('lp-formula-edit').value;c.result=$('lp-result-edit').value;
  if(c.title!==oldTitle||c.formula!==oldFormula||c.result!==oldResult){
   c.manual_content_override=true;
   c.design_items=[c.formula,c.result].filter(x=>String(x).trim());
   c.design_blocks=['title','formula','result'].filter(k=>String(c[k]||'').trim()).map(k=>({role:k,text:c[k]}));
  }
  c.bg=$('lp-bg').value;c.color_title=$('lp-title-color').value;
  c.color_formula=$('lp-formula-color').value;c.color_result=$('lp-result-color').value;
  c.speed=Number($('lp-speed').value)||1;
  // CONTENT_AI_BLOCKS_V19: persist the currently selected text block
  if($('lp-block-target')){
   const f=$('lp-block-target').value;
   c.blocks=c.blocks||{};
   c.blocks[f]={enabled:$('lp-block-enabled').checked,fill:$('lp-block-fill').value,
    stroke:$('lp-block-stroke').value,border:$('lp-block-border').checked,
    radius:Number($('lp-block-radius').value),padding:Number($('lp-block-padding').value),
    width:Number($('lp-block-width').value)};
  }
  c.block_motion=c.block_motion||{};
  const f=$('lp-motion-target').value;
  c.block_motion[f]={effect:$('lp-motion-effect').value,delay:Math.max(0,Number($('lp-motion-delay').value)||0),duration:Math.max(.1,Number($('lp-motion-duration').value)||.65)};
  dirty=true;
 }
 function scene(c,animated){
  if(!c)return;
  const screen=$('lp-screen'), title=$('lp-title'), formula=$('lp-formula'), result=$('lp-result');
  screen.style.background='#080f1e';screen.style.position='relative';screen.style.isolation='isolate';
  screen.style.display='block';screen.style.padding='0';screen.style.textAlign='left';
  title.style.display='none';formula.style.display='none';result.style.display='none';
  let stage=screen.querySelector('.lp-v32-stage');
  if(!stage){stage=document.createElement('div');stage.className='lp-v32-stage';screen.appendChild(stage)}
  const f=String(c.formula||''),r=String(c.result||''),heading=String(c.title||'');
  const kind=(()=>{const typ=String(c.scene_type||c.design_type||'').toLowerCase(),t=heading.toLowerCase();
   if(typ==='table'||typ==='matrix')return 'cards';
   if((/аркан/i.test(heading)||/аркан/i.test(f+' '+r)) && /(\d{1,2})\s*Аркан/i.test(f+' '+r)){if(!/підсум|схем/i.test(t))return 'arcana'}
   if(/підсум|загальна схема/i.test(t))return 'overview';
   if(/віков|початок третього/i.test(t)||typ==='timeline')return 'timeline';
   if(/\d\s*[+−\-×*/=]\s*\d/.test(f)||typ==='formula')return 'formula';
   if(/вступ/i.test(t))return 'intro';
   if(/дата народження|потрібна дата/i.test(t))return 'date';
   return 'cards';})();
  const raw=c.manual_content_override?[f,r].filter(Boolean):(Array.isArray(c.design_items)&&c.design_items.length?c.design_items.map(x=>typeof x==='object'?x.text:x):f.split(/\s*;\s*/).filter(Boolean));
  const items=raw.filter(Boolean).map(String);
  const signature=JSON.stringify([kind,heading,f,r,items,selected,cues.length]);
  if(stage.dataset.signature!==signature){
   stage.dataset.signature=signature;stage.replaceChildren();
   const add=(tag,cls,value,parent=stage)=>{const e=document.createElement(tag);e.className='lp32-'+cls;if(value!==null)e.textContent=String(value||'');parent.appendChild(e);return e};
   const head=add('div','head',null);
   add('div','accent','',head);add('div','brand',(document.getElementById('v8-heading')?.value||document.getElementById('calc-date')?.value||'').trim(),head);
   add('div','counter',`${String(selected+1).padStart(2,'0')} / ${String(cues.length).padStart(2,'0')}`,head);
   add('div','heading',heading);add('div','rule','');
   const body=add('div','body',null);
   if(kind==='formula'){
    const p=add('div','formula-panel',null,body);add('div','eyebrow','РОЗРАХУНОК',p);add('div','equation',f,p);
    if(r)add('div','answer',r,body);
   }else if(kind==='timeline'){
    const line=add('div','age-line',null,body);const labels=['0–37','38–47','48+'];
    const active=/перш/i.test(heading)?0:/друг/i.test(heading)?1:2;
    labels.forEach((v,i)=>{const point=add('div','age-point'+(i===active?' active':''),null,line);add('div','age-label',v,point);add('div','age-dot','',point)});
    const panel=add('div','age-panel',null,body);add('div','age-text',f,panel);add('div','age-result',r,panel);
   }else if(kind==='arcana'){
    const row=add('div','arcana-row',null,body);const left=add('div','arcana-left',null,row);
    const m=(f+' '+r).match(/(\d{1,2})\s*Аркан/i)|| (f+' '+r).match(/число\s*(\d{1,2})/i);
    add('div','arcana-num',m?m[1]:(f||r),left);const right=add('div','arcana-right',null,row);
    add('div','arcana-desc',f,right);add('div','arcana-result',r,right);
   }else if(kind==='intro'||kind==='date'){
    const p=add('div','intro-panel',null,body);if(kind==='date')add('div','eyebrow','ВИХІДНІ ДАНІ',p);
    add('div','intro-text',f,p);if(r)add('div','intro-result',r,body);
   }else{
    const vals=items.length?items.slice(0,6):[f];if(r&&!vals.includes(r)&&kind!=='overview')vals.push(r);
    const grid=add('div','cards',null,body);vals.forEach((v,i)=>{const card=add('div','card',null,grid);if(vals.length>2)add('div','card-no',String(i+1).padStart(2,'0'),card);add('div','card-text',v,card)});
    if(kind==='overview'&&r)add('div','overview-result',r,body);
   }
  }
  const audio=$('lp-audio');const t=Math.max(0,(audio?.currentTime||0)-Number(c.start||0));
  const next=cues[selected+1];const span=Math.max(1,(next?Number(next.start):Number(audio?.duration)||Number(c.start)+8)-Number(c.start));
  const p=Math.max(0,Math.min(1,t/Math.max(1,span*.55)));
  // CONTENT_AI_BLOCK_TIMING_V39: block_motion timing takes precedence.
  const motionAlpha=(role,fallback)=>{
   const m=c.block_motion?.[role];if(!m)return fallback;
   const delay=Math.max(0,Number(m.delay)||0),dur=Math.max(.1,Number(m.duration)||.65);
   if(m.effect==='none')return t>=delay?1:0;
   const x=Math.max(0,Math.min(1,(t-delay)/dur));return x*x*(3-2*x);
  };
  const headingNode=stage.querySelector('.lp32-heading');
  if(headingNode)headingNode.style.opacity=String(motionAlpha('title',1));
  const formulaNodes=stage.querySelectorAll('.lp32-equation,.lp32-intro-text,.lp32-arcana-desc,.lp32-age-text');
  formulaNodes.forEach(n=>n.style.opacity=String(motionAlpha('formula',1)));

  stage.querySelectorAll('.lp32-card,.lp32-answer,.lp32-intro-result,.lp32-arcana-result,.lp32-age-panel').forEach((node,i)=>{
   const k=Math.max(0,Math.min(1,(p*2.3-i*.25)));const role=node.classList.contains('lp32-card')?(node.textContent.trim()===r.trim() && r.trim()?'result':'formula'):'result';const opacity=motionAlpha(role,k*k*(3-2*k));node.style.opacity=String(opacity);const effect=c.block_motion?.[role]?.effect||'fade-up';node.style.transform=effect==='fade-up'?`translateY(${(1-opacity)*12}px)`:effect==='slide-right'?`translateX(${(1-opacity)*25}px)`:'none';
  });
 }

 function list(){
  $('lp-scenes').replaceChildren();
  cues.forEach((c,i)=>{const b=document.createElement('button');b.textContent=`${i===selected?'● ':' '}${i+1} · ${Number(c.start).toFixed(1)} с · ${c.title||'Сцена'}`;
   b.onclick=()=>{const a=$('lp-audio');a.pause();fieldsToCue();select(i);lastIndex=i;a.currentTime=Number(cues[i].start)||0;};$('lp-scenes').appendChild(b)});
 }
 function select(i){
  if(i<0||i>=cues.length)return;selected=i;const c=cues[i];
  for(const [id,key] of [['lp-start','start'],['lp-title-edit','title'],['lp-formula-edit','formula'],['lp-result-edit','result'],['lp-bg','bg'],['lp-title-color','color_title'],['lp-formula-color','color_formula'],['lp-result-color','color_result'],['lp-speed','speed']]){
   $(id).value=c[key]??({bg:'#101b31',color_title:'#ffffff',color_formula:'#f8ce65',color_result:'#ffffff',speed:1}[key]??'');
  }
  const f=$('lp-block-target')?.value||'title';
  const block=c.blocks?.[f]||{};
  $('lp-block-enabled').checked=!!block.enabled;
  $('lp-block-fill').value=block.fill||'#263958';
  $('lp-block-stroke').value=block.stroke||'#64748b';
  $('lp-block-border').checked=!!block.border;
  $('lp-block-radius').value=block.radius??14;
  $('lp-block-padding').value=block.padding??12;
  $('lp-block-width').value=block.width??90;
  const mf=$('lp-motion-target').value;
  const motion=c.block_motion?.[mf]||{};
  $('lp-motion-effect').value=motion.effect||'fade-up';
  $('lp-motion-delay').value=motion.delay??(mf==='formula'?.7:mf==='result'?1.4:0);
  $('lp-motion-duration').value=motion.duration??.65;
  scene(c,true);list();timingBounds();
 }
 function timingBounds(){
  const prev=cues[selected-1],next=cues[selected+1];
  const min=prev?Number(prev.start)+.1:0;
  const max=next?Number(next.start)-.1:Infinity;
  $('lp-time-bounds').textContent=`Межі: ${min.toFixed(1)} с — ${Number.isFinite(max)?max.toFixed(1)+' с':'кінець аудіо'}. Зміни застосовуються лише до вибраної сцени.`;
 }
 function setTiming(value){
  const c=cues[selected];if(!c)return;
  const t=Math.round(Number(value)*10)/10;
  const prev=cues[selected-1],next=cues[selected+1];
  const min=prev?Number(prev.start)+.1:0,max=next?Number(next.start)-.1:Infinity;
  const audioDuration=Number($('lp-audio').duration);
  if(!Number.isFinite(t)||t<min-1e-6||t>max+1e-6||(Number.isFinite(audioDuration)&&t>=audioDuration)){
   status(`❌ Час має бути між ${min.toFixed(1)} та ${Number.isFinite(max)?max.toFixed(1):'кінцем аудіо'} с. Сусідні сцени не змінені.`);
   $('lp-start').value=c.start;return;
  }
  c.start=t;$('lp-start').value=t.toFixed(1);dirty=true;list();timingBounds();
  status(`✏️ Сцена ${selected+1}: ${t.toFixed(1)} с. Натисни «Зберегти сценарій», щоб записати час.`);
 }
 $('lp-timing-buttons').querySelectorAll('[data-shift]').forEach(b=>b.addEventListener('click',()=>setTiming(Number(cues[selected]?.start||0)+Number(b.dataset.shift))));
 $('lp-time-here').onclick=()=>setTiming($('lp-audio').currentTime);
 $('lp-time-jump').onclick=()=>{const a=$('lp-audio');a.currentTime=Number(cues[selected]?.start)||0;a.pause();scene(cues[selected],false)};
 $('lp-start').addEventListener('change',()=>setTiming($('lp-start').value));
 function importJson(){
  const raw=cuesField?.value?.trim();if(!raw)return;
  const data=JSON.parse(raw);if(!Array.isArray(data))throw Error('JSON має бути масивом');
  cues=data.map(x=>({...x})).sort((a,b)=>Number(a.start)-Number(b.start));
  lastIndex=-1;if(cues.length)select(Math.min(Math.max(0,selected),cues.length-1));else status('JSON порожній');
 }
 function audioUrl(){
  const c=ctx();if(!c.course_key)throw Error('Не визначено курс');
  return `/api/courses/animation/studio/audio/${encodeURIComponent(c.course_key)}/${c.lesson_no}?v=${Date.now()}`;
 }
 function load(){
  importJson();$('lp-audio').src=audioUrl();$('lp-audio').load();dirty=false;
  status(`✅ Завантажено сцен: ${cues.length}. Натисни ▶ для синхронного перегляду.`);
 }
 $('lp-load').onclick=()=>{try{load()}catch(e){status('❌ '+e.message)}};
 $('lp-play').onclick=()=>{const a=$('lp-audio');if(a.paused)a.play().catch(e=>status('❌ '+e.message));else a.pause()};
 $('lp-from').onclick=()=>{fieldsToCue();const a=$('lp-audio');a.currentTime=Number(cues[selected]?.start)||0;a.play().catch(e=>status('❌ '+e.message))};
 $('lp-seek').oninput=()=>{$('lp-audio').currentTime=Number($('lp-seek').value)};
 for(const id of ['lp-title-edit','lp-formula-edit','lp-result-edit','lp-bg','lp-title-color','lp-formula-color','lp-result-color','lp-speed']){
  $(id).addEventListener('input',()=>{fieldsToCue();scene(cues[selected],true);list()});
 }
 // Switch block target without writing the previous target's values into the new target.
 let previousBlockTarget='title';
 $('lp-block-target').addEventListener('change',()=>{
  const c=cues[selected];if(!c)return;
  const f=$('lp-block-target').value;
  const block=c.blocks?.[f]||{};
  $('lp-block-enabled').checked=!!block.enabled;
  $('lp-block-fill').value=block.fill||'#263958';
  $('lp-block-stroke').value=block.stroke||'#64748b';
  $('lp-block-border').checked=!!block.border;
  $('lp-block-radius').value=block.radius??14;
  $('lp-block-padding').value=block.padding??12;
  $('lp-block-width').value=block.width??90;
  previousBlockTarget=f;
 });
 for(const id of ['lp-block-enabled','lp-block-fill','lp-block-stroke','lp-block-border','lp-block-radius','lp-block-padding','lp-block-width']){
  $(id).addEventListener('input',()=>{fieldsToCue();scene(cues[selected],false)});
 }
 $('lp-motion-target').addEventListener('change',()=>{
  const f=$('lp-motion-target').value,m=cues[selected]?.block_motion?.[f]||{};
  $('lp-motion-effect').value=m.effect||'fade-up';
  $('lp-motion-delay').value=m.delay??(f==='formula'?.7:f==='result'?1.4:0);
  $('lp-motion-duration').value=m.duration??.65;
 });
 for(const id of ['lp-motion-effect','lp-motion-delay','lp-motion-duration']){
  $(id).addEventListener('input',()=>{fieldsToCue();scene(cues[selected],false)});
 }
 $('lp-motion-test').onclick=()=>{fieldsToCue();const audio=$('lp-audio');audio.currentTime=Number(cues[selected]?.start)||0;audio.play().catch(e=>status('❌ '+e.message))};
 $('lp-motion-sequence').onclick=()=>{
  const c=cues[selected];if(!c)return;c.block_motion={title:{effect:'fade-up',delay:0,duration:.65},formula:{effect:'fade-up',delay:.8,duration:.65},result:{effect:'fade-up',delay:1.6,duration:.65}};
  const f=$('lp-motion-target').value,m=c.block_motion[f];$('lp-motion-effect').value=m.effect;$('lp-motion-delay').value=m.delay;$('lp-motion-duration').value=m.duration;
  dirty=true;scene(c,false);status('Порядок: заголовок → формула → результат. Натисни «Застосувати до JSON».');
 };

 // CONTENT_AI_APPLY_DESIGN_ALL_V21
 const applyAllDesignButton=document.createElement('button');
 applyAllDesignButton.type='button';
 applyAllDesignButton.id='lp-apply-design-all';
 applyAllDesignButton.textContent='🎨 Застосувати дизайн до всіх сцен';
 applyAllDesignButton.title='Копіює тільки оформлення та анімацію, не змінюючи тексти, формули, результати й часові позначки';
 $('lp-apply').insertAdjacentElement('afterend',applyAllDesignButton);
 applyAllDesignButton.addEventListener('click',()=>{
  try{
   if(!cues.length || !cues[selected])throw Error('Спочатку завантаж JSON-сцени');
   // Commit current scene's visible controls, including V19 blocks and V20 motion.
   fieldsToCue();
   const source=cues[selected];
   const copy=value=>JSON.parse(JSON.stringify(value));
   const visualKeys=['bg','color_title','color_formula','color_result','speed','blocks','block_motion'];
   const total=cues.length;
   if(!window.confirm(`Застосувати дизайн вибраної сцени до всіх ${total} сцен?\nТекст, формули, результати та час залишаться без змін.`))return;
   for(const cue of cues){
    if(cue===source)continue;
    for(const key of visualKeys){
     if(Object.prototype.hasOwnProperty.call(source,key))cue[key]=copy(source[key]);
     else delete cue[key];
    }
   }
   if(cuesField)cuesField.value=JSON.stringify(cues,null,2);
   dirty=true;
   scene(source,false);
   status(`✅ Дизайн застосовано до ${total} сцен. Натисни «Зберегти сценарій», щоб записати зміни на диск.`);
  }catch(e){status('❌ '+e.message)}
 });

 $('lp-apply').onclick=()=>{try{fieldsToCue();cues.sort((a,b)=>Number(a.start)-Number(b.start));if(cuesField)cuesField.value=JSON.stringify(cues,null,2);status('✅ JSON оновлено в полі вище.')}catch(e){status('❌ '+e.message)}};
 $('lp-save').onclick=async()=>{
  try{fieldsToCue();if(!cues.length)throw Error('Немає сцен');
   const c=ctx();if(!c.course_key)throw Error('Не визначено курс');
   const res=await fetch('/api/courses/animation/studio/v16/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...c,date:panel.querySelector('#calc-date')?.value||'',cues})});
   const j=await res.json();if(!res.ok||!j.ok)throw Error(j.detail||'Помилка API');
   if(Array.isArray(j.cues)){const selectedCue=cues[selected];const oldIndex=selected;cues=j.cues.map(x=>({...x}));selected=selectedCue?Math.max(0,Math.min(oldIndex,cues.length-1)):0;}if(cuesField)cuesField.value=JSON.stringify(cues,null,2);dirty=false;list();timingBounds();status('✅ Сценарій збережено з резервною копією. Для MP4 натисни «Створити MP4».');
  }catch(e){status('❌ '+e.message)}
 };
 function tick(){
  if(!box.isConnected)return;
  const a=$('lp-audio');
  if(Number.isFinite(a.duration)&&a.duration>0){
   $('lp-seek').max=a.duration;$('lp-seek').value=a.currentTime;
   $('lp-clock').textContent=`${a.currentTime.toFixed(1)} / ${a.duration.toFixed(1)} с`;
   if(cues.length){scene(cues[selected],false);let i=0;for(let n=0;n<cues.length;n++){if(Number(cues[n].start)<=a.currentTime)i=n;else break}
    if(!a.paused && !box.matches(':focus-within') && !document.body.classList.contains('bt39-drag') && !document.body.classList.contains('tl36-dragging') && i!==lastIndex){lastIndex=i; /* Playback must not change the editor's selected scene. */}}
  }
  requestAnimationFrame(tick);
 }
 tick();
 // React to successful AI synchronization by watching changes to the JSON textarea.
 if(cuesField){
  let previous=cuesField.value;
  const observer=new MutationObserver(()=>{}); // no polling of API, only field changes
  const watch=()=>{if(!box.isConnected)return;if(cuesField.value!==previous){if(dirty){requestAnimationFrame(watch);return;}const incoming=cuesField.value;previous=incoming;try{const incomingCues=JSON.parse(incoming);if(Array.isArray(incomingCues)&&JSON.stringify(incomingCues)===JSON.stringify(cues)){requestAnimationFrame(watch);return;}importJson();$('lp-audio').src=audioUrl();$('lp-audio').load();status('✅ AI-синхронізація: прев’ю оновлено автоматично.')}catch(e){status('❌ '+e.message)}}requestAnimationFrame(watch)};
  requestAnimationFrame(watch);
 }
 try{if(cuesField?.value.trim())load()}catch(e){status('Натисни «Оновити JSON і звук»: '+e.message)}
}
function start(){
 mount();
 new MutationObserver(()=>{if(document.getElementById('calc-animation-tool')&&!document.getElementById(ID))mount()}).observe(document.body,{childList:true,subtree:true});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();


// CONTENT_AI_V17_1_PREVIEW_VISIBILITY_FIX
(function () {
  'use strict';
  const id = 'calc-live-preview-v17';
  const css = document.createElement('style');
  css.textContent = `#${id} { display: block !important; visibility: visible !important; height: auto !important; min-height: 180px !important; opacity: 1 !important; overflow: visible !important; }`;
  (document.head || document.documentElement).appendChild(css);
  function show() {
    const p = document.getElementById(id);
    if (!p) return;
    p.style.setProperty('display', 'block', 'important');
    p.style.setProperty('visibility', 'visible', 'important');
    p.style.setProperty('height', 'auto', 'important');
    p.style.setProperty('min-height', '180px', 'important');
    p.style.setProperty('opacity', '1', 'important');
    p.style.setProperty('overflow', 'visible', 'important');
  }
  function boot() {
    show();
    const root = document.getElementById('course-editor') || document.body;
    if (!root) return;
    const observer = new MutationObserver(show);
    observer.observe(root, {childList: true, subtree: true});
    document.addEventListener('visibilitychange', show);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();


// CONTENT_AI_COLORS_IN_PREVIEW_V17_2
(function(){
  'use strict';
  let moving=false;
  function findColorsPanel(){
    const nodes=[...document.querySelectorAll('details,section,fieldset,div')];
    // Prefer the original collapsible section heading, not its outer ancestors.
    const heading=[...document.querySelectorAll('summary,h2,h3,h4,b,strong')].find(el=>
      /Кольори та заголовок відео/i.test(el.textContent||'') &&
      (el.textContent||'').trim().length<100 &&
      !el.closest('#calc-live-preview-v17'));
    if(!heading)return null;
    if(heading.tagName==='SUMMARY' && heading.parentElement?.tagName==='DETAILS')return heading.parentElement;
    let p=heading.parentElement;
    for(let i=0;i<4&&p;i++,p=p.parentElement){
      if(p.id==='calc-animation-tool'||p.id==='calc-live-preview-v17')break;
      const hasSave=[...p.querySelectorAll('button')].some(b=>/Зберегти кольори/i.test(b.textContent||''));
      if(hasSave && p.querySelectorAll('button').length<8)return p;
    }
    return null;
  }
  function move(){
    if(moving)return;
    const preview=document.getElementById('calc-live-preview-v17');
    if(!preview)return;
    const left=preview.querySelector('.lp-layout > div:first-child');
    if(!left)return;
    let panel=document.getElementById('calc-colors-in-preview-v17-2');
    if(!panel)panel=findColorsPanel();
    if(!panel || panel===preview || preview.contains(panel) && panel.parentElement===left)return;
    moving=true;
    panel.id='calc-colors-in-preview-v17-2';
    panel.style.setProperty('display','block','important');
    panel.style.setProperty('visibility','visible','important');
    panel.style.setProperty('height','auto','important');
    panel.style.setProperty('margin','16px 0 0','important');
    panel.style.setProperty('max-width','100%','important');
    panel.style.setProperty('box-sizing','border-box','important');
    if(panel.tagName==='DETAILS')panel.open=true;
    left.appendChild(panel);
    moving=false;
  }
  function init(){
    move();
    const root=document.getElementById('calc-animation-tool')||document.body;
    const observer=new MutationObserver(()=>{if(!moving)move()});
    observer.observe(root,{childList:true,subtree:true});
    document.addEventListener('click',e=>{
      if(e.target?.closest?.('#calc-animation-tool'))requestAnimationFrame(move);
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);
  else init();
})();

// CONTENT_AI_TIMELINE_V36 — resize adjacent scenes by dragging their shared boundary.
(function(){
'use strict';
const ID='lp-timeline-v36', COLORS=['#2563eb','#0d9488','#9333ea','#ea580c','#0891b2','#b45309','#be185d','#4f46e5'];
const css=document.createElement('style');
css.textContent=`
#${ID}{margin:12px 0 16px;font:12px system-ui,sans-serif;color:#172033;user-select:none}
#${ID} .tl36-title{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:0 0 8px;flex-wrap:wrap}
#${ID} .tl36-track{position:relative;display:flex;width:100%;height:78px;border:1px solid #94a3b8;border-radius:8px;overflow:hidden;background:#e2e8f0;touch-action:none}
#${ID} .tl36-block{position:relative;min-width:0;height:100%;box-sizing:border-box;border-right:1px solid #fff8;color:#fff;cursor:pointer;display:flex;flex-direction:column;justify-content:center;align-items:center;overflow:hidden;padding:2px}
#${ID} .tl36-block.active{box-shadow:inset 0 0 0 3px #fff,inset 0 0 0 5px #111827}
#${ID} .tl36-number{font-weight:800;font-size:13px;pointer-events:none}
#${ID} .tl36-name{font-size:10px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none}
#${ID} .tl36-handle{position:absolute;top:0;bottom:0;width:14px;transform:translateX(-50%);cursor:col-resize;z-index:5;touch-action:none}
#${ID} .tl36-handle:before{content:'';position:absolute;top:8px;bottom:8px;left:6px;width:3px;border-radius:4px;background:#fff;box-shadow:0 0 0 1px #172033,0 0 4px #000}
#${ID} .tl36-playhead{position:absolute;top:0;bottom:0;width:2px;background:#ffeb3b;z-index:7;pointer-events:none;box-shadow:0 0 0 1px #111827}
#${ID} .tl36-playhead:before{content:'';position:absolute;top:0;left:-5px;border-left:6px solid transparent;border-right:6px solid transparent;border-top:9px solid #ffeb3b}
#${ID} .tl36-ruler{position:relative;height:23px;border-bottom:1px solid #cbd5e1;margin-bottom:4px}
#${ID} .tl36-tick{position:absolute;top:0;transform:translateX(-50%);font-size:10px;white-space:nowrap}
#${ID} .tl36-tip{min-height:18px;margin-top:5px;color:#475569}
#${ID} .tl36-buttons{display:flex;gap:8px;align-items:center}
#${ID} button{font-size:11px;padding:4px 8px}
body.tl36-dragging,body.tl36-dragging *{cursor:col-resize!important;user-select:none!important}
`;
document.head.appendChild(css);
function boot(){
 const root=document.getElementById('calc-live-preview-v17');
 if(!root||root.querySelector('#'+ID))return;
 const screen=root.querySelector('#lp-screen'),audio=root.querySelector('#lp-audio'),list=root.querySelector('#lp-scenes');
 const start=root.querySelector('#lp-start');
 if(!screen||!audio||!list||!start)return;
 const wrap=document.createElement('div');wrap.id=ID;
 wrap.innerHTML='<div class="tl36-title"><strong>🎞 Таймлайн сцен — перетягуй межі блоків</strong><span id="tl36-duration"></span></div><div class="tl36-ruler" id="tl36-ruler"></div><div class="tl36-track" id="tl36-track"></div><div class="tl36-tip" id="tl36-tip">Перетягни край кольорового блоку: сусідня сцена змінить тривалість автоматично.</div>';
 screen.insertAdjacentElement('afterend',wrap);
 const track=wrap.querySelector('#tl36-track'),ruler=wrap.querySelector('#tl36-ruler'),tip=wrap.querySelector('#tl36-tip');
 // The previous tiny seek bar and sidebar time controls are redundant; retain the scene text editor.
 const seek=root.querySelector('#lp-seek'),clock=root.querySelector('#lp-clock');
 if(seek)seek.style.display='none';
 if(clock)clock.style.display='none';
 for(const id of ['lp-timing-buttons','lp-time-here','lp-time-jump','lp-time-bounds']){
   const e=root.querySelector('#'+id);if(e)e.style.display='none';
 }
 const startLabel=start.closest('label');if(startLabel)startLabel.style.display='none';
 let drag=null,lastSignature='',lastSelected=-1;
 function read(){
   return [...list.querySelectorAll('button')].map((b,i)=>{
     const m=b.textContent.match(/^\s*[●]?\s*(\d+)\s*·\s*([\d.,]+)\s*с\s*·\s*(.*)$/);
     return m?{index:i,start:Number(m[2].replace(',','.')),title:m[3],button:b}:null;
   }).filter(Boolean);
 }
 function duration(items){
   const d=Number(audio.duration);
   if(Number.isFinite(d)&&d>0)return Math.max(d,items.at(-1).start+.1);
   const raw=Number(root.querySelector('#lp-seek')?.max);
   return Math.max(Number.isFinite(raw)&&raw>0?raw:0,items.at(-1).start+10);
 }
 function selectedIndex(items){
   return items.findIndex(x=>x.button.textContent.trim().startsWith('●'));
 }
 function paint(items,total,selection){
   track.replaceChildren();ruler.replaceChildren();
   const count=items.length;
   for(let i=0;i<count;i++){
     const left=items[i].start,right=i+1<count?items[i+1].start:total;
     const block=document.createElement('div');block.className='tl36-block'+(i===selection?' active':'');
     block.style.width=((right-left)/total*100)+'%';block.style.background=COLORS[i%COLORS.length];
     block.title=`Сцена ${i+1}: ${items[i].title}\n${left.toFixed(1)}–${right.toFixed(1)} с`;
     const num=document.createElement('span');num.className='tl36-number';num.textContent=i+1;
     const name=document.createElement('span');name.className='tl36-name';name.textContent=items[i].title;
     block.append(num,name);block.addEventListener('click',()=>items[i].button.click());track.appendChild(block);
   }
   for(let i=1;i<count;i++){
     const handle=document.createElement('div');handle.className='tl36-handle';handle.style.left=(items[i].start/total*100)+'%';
     handle.title=`Межа сцен ${i} і ${i+1}: ${items[i].start.toFixed(1)} с`;
     handle.addEventListener('pointerdown',e=>{
       if(e.button!==0)return;
       const wasPlaying=!audio.paused;
       e.preventDefault();e.stopPropagation();
       drag={index:i,items:items.map(x=>({...x})),total,initialAudio:audio.currentTime,wasPlaying,value:items[i].start};
       audio.pause();document.body.classList.add('tl36-dragging');
       handle.setPointerCapture(e.pointerId);
       tip.textContent=`Межа ${i} / ${i+1}: ${drag.value.toFixed(1)} с`;
     });
     handle.addEventListener('pointermove',e=>{
       if(!drag||drag.index!==i)return;
       const rect=track.getBoundingClientRect();
       const raw=(e.clientX-rect.left)/rect.width*drag.total;
       const low=drag.items[i-1].start+.1;
       const high=(i+1<drag.items.length?drag.items[i+1].start:drag.total)-.1;
       drag.value=Math.round(Math.max(low,Math.min(high,raw))*10)/10;
       const old=drag.items[i].start;
       const blocks=track.querySelectorAll('.tl36-block');
       blocks[i-1].style.width=((drag.value-drag.items[i-1].start)/drag.total*100)+'%';
       blocks[i].style.width=(((i+1<drag.items.length?drag.items[i+1].start:drag.total)-drag.value)/drag.total*100)+'%';
       handle.style.left=(drag.value/drag.total*100)+'%';
       tip.textContent=`Сцена ${i}: ${(drag.value-drag.items[i-1].start).toFixed(1)} с  |  Сцена ${i+1}: ${((i+1<drag.items.length?drag.items[i+1].start:drag.total)-drag.value).toFixed(1)} с  |  Межа: ${drag.value.toFixed(1)} с`;
     });
     function finish(e){
       if(!drag||drag.index!==i)return;
       const d=drag;drag=null;document.body.classList.remove('tl36-dragging');
       if(Math.abs(d.value-d.items[i].start)>=.05){
         d.items[i].button.click(); // Select the right-hand scene, whose start controls this boundary.
         start.value=d.value.toFixed(1);
         start.dispatchEvent(new Event('change',{bubbles:true})); // Existing V32 validation + dirty state.
         tip.textContent=`✓ Межа змінена на ${d.value.toFixed(1)} с. Натисни «💾 Зберегти сценарій» у редакторі праворуч.`;
       }
       audio.currentTime=d.initialAudio;
       if(d.wasPlaying)audio.play().catch(()=>{});
       lastSignature='';refresh();
     }
     handle.addEventListener('pointerup',finish);
     handle.addEventListener('pointercancel',()=>{drag=null;document.body.classList.remove('tl36-dragging');lastSignature='';refresh()});
     track.appendChild(handle);
   }
   const playhead=document.createElement('div');playhead.className='tl36-playhead';playhead.id='tl36-playhead';track.appendChild(playhead);
   const steps=total<=90?15:total<=240?30:60;
   for(let t=0;t<=total;t+=steps){
     const tick=document.createElement('div');tick.className='tl36-tick';tick.style.left=(t/total*100)+'%';tick.textContent=`${Math.floor(t/60)}:${String(Math.floor(t%60)).padStart(2,'0')}`;ruler.appendChild(tick);
   }
   wrap.querySelector('#tl36-duration').textContent=`${count} сцен · ${total.toFixed(1)} с`;
 }
 function refresh(){
   if(!wrap.isConnected)return;
   if(!drag){
     const items=read();
     if(items.length){
       const total=duration(items),sel=selectedIndex(items);
       const sig=items.map(x=>x.start+':'+x.title).join('|')+'|'+total.toFixed(2)+'|'+sel;
       if(sig!==lastSignature){paint(items,total,sel);lastSignature=sig;}
       const marker=track.querySelector('#tl36-playhead');
       if(marker)marker.style.left=(Math.max(0,Math.min(total,audio.currentTime||0))/total*100)+'%';
     }
   }
   requestAnimationFrame(refresh);
 }
 refresh();
}
function start(){
 boot();
 new MutationObserver(()=>{if(document.getElementById('calc-live-preview-v17')&&!document.getElementById(ID))boot()}).observe(document.body,{childList:true,subtree:true});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();


// CONTENT_AI_BLOCK_TIMING_V39: timeline editor for appearance timing of three scene elements.
(function(){
'use strict';
const id='lp-block-timeline-v39';
const style=document.createElement('style');style.textContent=`#${id}{padding:10px 0;font:12px system-ui;color:#1e293b}#${id} .bt39-row{display:flex;align-items:center;gap:8px;margin:7px 0}#${id} .bt39-name{width:76px;flex:none;font-weight:700}#${id} .bt39-lane{height:34px;background:#e2e8f0;border-radius:5px;position:relative;flex:1;touch-action:none}#${id} .bt39-bar{height:26px;top:4px;position:absolute;border-radius:4px;cursor:grab;touch-action:none;min-width:3px}#${id} .bt39-edge{position:absolute;top:0;bottom:0;width:12px;cursor:ew-resize;background:#ffffff80}#${id} .bt39-edge.left{left:0}#${id} .bt39-edge.right{right:0}#${id} .bt39-bar span{pointer-events:none;color:white;display:block;text-align:center;white-space:nowrap;font-size:10px;padding-top:6px}#${id} .bt39-meta{font-size:11px;color:#475569}body.bt39-drag{user-select:none!important}`;document.head.appendChild(style);
function boot(){
 const root=document.getElementById('calc-live-preview-v17'),tl=document.getElementById('lp-timeline-v36');
 if(!root||!tl||document.getElementById(id))return;
 const audio=root.querySelector('#lp-audio'),list=root.querySelector('#lp-scenes');
 const panel=document.createElement('div');panel.id=id;
 panel.innerHTML='<strong>⏱ Поява елементів вибраної сцени</strong><p class="bt39-meta">Перетягни блок — зміниться час початку. Потягни правий край — зміниться тривалість появи. Зміни збережи кнопкою «Зберегти сценарій».</p><div id="bt39-rows"></div><div class="bt39-meta" id="bt39-status"></div>';
 tl.insertAdjacentElement('afterend',panel);
 const rows=panel.querySelector('#bt39-rows'),status=panel.querySelector('#bt39-status');
 const fields=[['title','Заголовок','#2563eb'],['formula','Формула','#eab308'],['result','Результат','#16a34a']];
 let drag=null,signature='';
 function scenes(){return [...list.querySelectorAll('button')].map(b=>{const m=b.textContent.match(/^\s*[●]?\s*(\d+)\s*·\s*([\d.,]+)\s*с/);return m?{start:Number(m[2].replace(',','.')),selected:b.textContent.trim().startsWith('●')}:null}).filter(Boolean)}
 function updateField(field,delay,duration){
   const sel=root.querySelector('#lp-motion-target'),d=root.querySelector('#lp-motion-delay'),len=root.querySelector('#lp-motion-duration');
   sel.value=field;sel.dispatchEvent(new Event('change',{bubbles:true}));
   d.value=delay.toFixed(2);d.dispatchEvent(new Event('input',{bubbles:true}));
   len.value=duration.toFixed(2);len.dispatchEvent(new Event('input',{bubbles:true}));
 }
 function render(){
   const ss=scenes(),idx=ss.findIndex(x=>x.selected);if(idx<0)return;
   const start=ss[idx].start,end=ss[idx+1]?.start||Number(audio.duration)||start+10;
   const span=Math.max(.2,end-start);
   const info=[idx,start,end,root.querySelector('#lp-title-edit')?.value,root.querySelector('#lp-formula-edit')?.value,root.querySelector('#lp-result-edit')?.value].join('|');
   if(drag||info===signature)return;signature=info;rows.replaceChildren();
   const originalTarget=root.querySelector('#lp-motion-target')?.value;
   fields.forEach(([field,label,color],i)=>{
     const row=document.createElement('div');row.className='bt39-row';const name=document.createElement('div');name.className='bt39-name';name.textContent=label;
     const lane=document.createElement('div');lane.className='bt39-lane';const bar=document.createElement('div');bar.className='bt39-bar';bar.style.background=color;
     // Read the current field by switching the existing editor (its change handler reads stored cue).
     const select=root.querySelector('#lp-motion-target');select.value=field;select.dispatchEvent(new Event('change',{bubbles:true}));
     const delay=Math.max(0,Number(root.querySelector('#lp-motion-delay').value)||0),duration=Math.max(.1,Number(root.querySelector('#lp-motion-duration').value)||.65);
     bar.style.left=Math.min(99,delay/span*100)+'%';bar.style.width=Math.min(100-delay/span*100,duration/span*100)+'%';
     const labelNode=document.createElement('span');labelNode.textContent=delay.toFixed(1)+' с';bar.append(labelNode);
     for(const edgeName of ['left','right']){const edge=document.createElement('div');edge.className='bt39-edge '+edgeName;edge.dataset.edge=edgeName;bar.append(edge)}
     bar.addEventListener('pointerdown',e=>{if(e.button!==0)return;e.preventDefault();drag={field,bar,lane,span,delay,duration,mode:e.target.dataset.edge||'move',x:e.clientX};bar.setPointerCapture(e.pointerId);document.body.classList.add('bt39-drag')});
     bar.addEventListener('pointermove',e=>{if(!drag||drag.bar!==bar)return;const delta=(e.clientX-drag.x)/lane.getBoundingClientRect().width*span;let a=drag.delay,b=drag.duration;
       if(drag.mode==='right')b=Math.max(.1,Math.min(span-a,drag.duration+delta));
       else if(drag.mode==='left'){a=Math.max(0,Math.min(drag.delay+drag.duration-.1,drag.delay+delta));b=Math.max(.1,drag.duration+drag.delay-a)}
       else a=Math.max(0,Math.min(span-b,drag.delay+delta));
       drag.next=[Math.round(a*100)/100,Math.round(b*100)/100];bar.style.left=(a/span*100)+'%';bar.style.width=(b/span*100)+'%';labelNode.textContent=a.toFixed(1)+' с';
     });
     bar.addEventListener('pointerup',()=>{if(!drag||drag.bar!==bar)return;const d=drag;drag=null;document.body.classList.remove('bt39-drag');if(d.next){updateField(field,...d.next);status.textContent=`${label}: початок ${d.next[0]} с, тривалість появи ${d.next[1]} с. Збережи сценарій.`}signature='';});
     bar.addEventListener('pointercancel',()=>{drag=null;document.body.classList.remove('bt39-drag');signature=''});
     lane.append(bar);row.append(name,lane);rows.append(row);
   });
   if(originalTarget){const select=root.querySelector('#lp-motion-target');select.value=originalTarget;select.dispatchEvent(new Event('change',{bubbles:true}));}
 }
 setInterval(()=>{if(!drag&&panel.isConnected)render()},350);
}
const observer=new MutationObserver(()=>{if(document.getElementById('lp-timeline-v36')&&!document.getElementById(id))boot()});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{boot();observer.observe(document.body,{childList:true,subtree:true})});else{boot();observer.observe(document.body,{childList:true,subtree:true})}
})();



// CONTENT_AI_V40_ROLE_AUTOSAVE: debounce saves only on user edits, never on AI imports.
(function(){
 'use strict';
 let timer=null, saving=false, pending=false;
 function boot(){
  const root=document.getElementById('calc-live-preview-v17');
  if(!root||root.dataset.v40Autosave)return;
  const save=root.querySelector('#lp-save'),status=root.querySelector('#lp-status');
  if(!save)return;
  root.dataset.v40Autosave='1';
  const state=document.createElement('div');state.id='lp-v40-save-status';state.style.cssText='font:12px system-ui;color:#166534;padding:5px 0';state.textContent='✓ Автозбереження ввімкнено';
  const tl=document.getElementById('lp-block-timeline-v39')||document.getElementById('lp-timeline-v36');
  if(tl)tl.insertAdjacentElement('afterend',state);else save.insertAdjacentElement('beforebegin',state);
  const wait=()=>{clearTimeout(timer);state.textContent='● Є незбережені зміни';timer=setTimeout(commit,750)};
  async function commit(){
   if(saving){pending=true;return;}
   saving=true;state.textContent='⏳ Збереження…';
   if(status)status.textContent='⏳ Автозбереження…';
   save.click();
   // The existing save handler performs an asynchronous fetch. Observe its status
   // instead of claiming success immediately.
   let ticks=0;
   const poll=setInterval(()=>{
    ticks++;
    const message=status?.textContent||'';
    if(message.startsWith('✅ Сценарій збережено')||message.startsWith('❌')||ticks>100){
     clearInterval(poll);saving=false;
     state.textContent=message.startsWith('✅')?'✓ Автоматично збережено':message.startsWith('❌')?'❌ Не збережено: '+message:'⚠️ Не вдалося підтвердити збереження';
     if(pending){pending=false;wait();}
    }
   },100);
  }
  // Input controls: the old editor already updates the live cue on input.
  for(const id of ['lp-motion-effect','lp-motion-delay','lp-motion-duration','lp-title-edit','lp-formula-edit','lp-result-edit','lp-bg','lp-title-color','lp-formula-color','lp-result-color','lp-speed','lp-block-enabled','lp-block-fill','lp-block-stroke','lp-block-border','lp-block-radius','lp-block-padding','lp-block-width']){
   const el=root.querySelector('#'+id);if(el)el.addEventListener('input',e=>{if(e.isTrusted)wait()});
  }
  // Drag changes are dispatched programmatically by V36/V39; pointerup is a real gesture.
  document.addEventListener('pointerup',e=>{
   if(e.target instanceof Element && e.target.closest('.bt39-bar, .tl36-handle')){
    // V39 updates fields synchronously on pointerup. Defer to after its handler.
    setTimeout(wait,0);
   }
  },false);
  const seq=root.querySelector('#lp-motion-sequence');if(seq)seq.addEventListener('click',wait);
  const apply=root.querySelector('#lp-apply-design-all');if(apply)apply.addEventListener('click',()=>setTimeout(wait,0));
 }
 const ob=new MutationObserver(boot);
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{boot();ob.observe(document.body,{childList:true,subtree:true})});
 else {boot();ob.observe(document.body,{childList:true,subtree:true})}
})();

// CONTENT_AI_PLAYHEAD_V41: shared draggable playhead on element lanes + Space play/pause.
(function(){
'use strict';
const ID='lp-playhead-controls-v41';
const style=document.createElement('style');
style.textContent=`
#${ID}{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin:9px 0;color:#334155;font:12px system-ui}
#${ID} button{background:#fff;border:1px solid #94a3b8;border-radius:6px;padding:7px 12px;cursor:pointer;font-weight:700}
#${ID} button:focus-visible{outline:2px solid #2563eb}
#lp-block-timeline-v39 .bt39-lane{--v41-pos:-100%;cursor:crosshair}
#lp-block-timeline-v39 .bt39-lane::after{content:"";position:absolute;top:-5px;bottom:-5px;left:var(--v41-pos);width:2px;background:#f43f5e;box-shadow:0 0 0 1px #fff,0 0 3px #881337;z-index:8;pointer-events:none}
#lp-block-timeline-v39 .bt39-lane::before{content:"";position:absolute;top:-9px;left:var(--v41-pos);transform:translateX(-5px);border-left:6px solid transparent;border-right:6px solid transparent;border-top:8px solid #f43f5e;z-index:9;pointer-events:none}
#lp-block-timeline-v39 .bt39-lane .bt39-bar{z-index:2}
`;
document.head.appendChild(style);
function boot(){
 const root=document.getElementById('calc-live-preview-v17');
 const timeline=document.getElementById('lp-block-timeline-v39');
 if(!root||!timeline||document.getElementById(ID))return;
 const audio=root.querySelector('#lp-audio'),list=root.querySelector('#lp-scenes');
 if(!audio||!list)return;
 const controls=document.createElement('div');controls.id=ID;
 const time=document.createElement('strong');time.textContent='0:00.0';
 const hint=document.createElement('span');hint.textContent='Перетягуй рожеву лінію по доріжках · Пробіл — Play/Pause';
 controls.append(time,hint);
 const rows=timeline.querySelector('#bt39-rows');
 timeline.insertBefore(controls,rows);
 function bounds(){
   const buttons=[...list.querySelectorAll('button')];
   let index=buttons.findIndex(b=>b.textContent.trim().startsWith('●'));
   if(index<0)index=0;
   const starts=buttons.map(b=>{
     const m=b.textContent.match(/^\s*[●]?\s*\d+\s*·\s*([\d.,]+)\s*с/);
     return m?Number(m[1].replace(',','.')):NaN;
   });
   const start=Number.isFinite(starts[index])?starts[index]:0;
   const end=Number.isFinite(starts[index+1])?starts[index+1]:(Number.isFinite(audio.duration)?audio.duration:start+10);
   return {start,end:Math.max(start+.1,end)};
 }
 function seek(e,lane){
   const {start,end}=bounds(),rect=lane.getBoundingClientRect();
   if(rect.width<=0)return;
   const ratio=Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width));
   audio.currentTime=Math.max(0,Math.min(Number.isFinite(audio.duration)?audio.duration:end,start+ratio*(end-start)));
 }
 let seeking=null;
 timeline.addEventListener('pointerdown',e=>{
   const lane=e.target.closest('.bt39-lane');
   if(!lane||e.target.closest('.bt39-bar')||e.button!==0)return;
   e.preventDefault();seeking=lane;lane.setPointerCapture(e.pointerId);seek(e,lane);
 });
 timeline.addEventListener('pointermove',e=>{if(seeking)seek(e,seeking)});
 function endSeek(){seeking=null}
 timeline.addEventListener('pointerup',endSeek);
 timeline.addEventListener('pointercancel',endSeek);
 function tick(){
   if(!controls.isConnected)return;
   const {start,end}=bounds();
   const t=Number(audio.currentTime)||0;
   const ratio=(t-start)/(end-start);
   const pos=(ratio>=0&&ratio<=1)?(ratio*100).toFixed(3)+'%':'-100%';
   for(const lane of timeline.querySelectorAll('.bt39-lane'))lane.style.setProperty('--v41-pos',pos);
   const mm=Math.floor(t/60),ss=(t%60).toFixed(1).padStart(4,'0');
   time.textContent=`${mm}:${ss} · у сцені ${Math.max(0,t-start).toFixed(1)} с`;
   requestAnimationFrame(tick);
 }
 tick();
}
function start(){
 boot();
 new MutationObserver(()=>{if(document.getElementById('lp-block-timeline-v39')&&!document.getElementById(ID))boot()}).observe(document.body,{childList:true,subtree:true});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();


// CONTENT_AI_SCENE_LOCK_V42
(function(){
  'use strict';
  function mount(){
    const root=document.getElementById('calc-live-preview-v17');
    const audio=root?.querySelector('#lp-audio');
    const timeline=document.getElementById('lp-block-timeline-v39');
    if(!audio||!timeline||timeline.dataset.v42Lock)return;
    timeline.dataset.v42Lock='1';
    // Editing a block must not cause the audio-follow loop to select another scene.
    timeline.addEventListener('pointerdown',e=>{
      if(e.target.closest('.bt39-bar'))audio.pause();
    },true);
    // Clicking a scene should pause playback first; the existing click handler seeks there.
    const list=root.querySelector('#lp-scenes');
    list?.addEventListener('click',e=>{if(e.target.closest('button'))audio.pause()},true);
  }
  function start(){
    mount();
    new MutationObserver(()=>mount()).observe(document.body,{subtree:true,childList:true});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();


// CONTENT_AI_SINGLE_PLAY_V43
(function(){
'use strict';
document.addEventListener('keydown',function(e){
 if(e.code!=='Space'||e.repeat||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
 const root=document.getElementById('calc-live-preview-v17');
 const audio=root?.querySelector('#lp-audio');
 const lower=root?.querySelector('#lp-play');
 if(!audio||!lower||!root.getClientRects().length)return;
 const active=document.activeElement;
 if(active?.closest?.('input,textarea,select,button,a,summary,audio,video,[contenteditable="true"],[role="textbox"],[role="slider"]'))return;
 if(!audio.currentSrc&&!audio.src)return;
 e.preventDefault();e.stopImmediatePropagation();lower.click();
},true);
})();


// CONTENT_AI_TIMELINE_STABILITY_V45
(function(){
 'use strict';
 function boot(){
  const root=document.getElementById('calc-live-preview-v17');
  if(!root||root.dataset.v45Stability)return;
  const audio=root.querySelector('#lp-audio');
  if(!audio)return;
  root.dataset.v45Stability='1';
  root.addEventListener('pointerdown',e=>{
   if(e.target instanceof Element && e.target.closest('.bt39-bar, .tl36-handle')){
    // Stop audio-follow before editing starts; do not seek or switch scenes.
    audio.pause();
   }
  },true);
 }
 const observer=new MutationObserver(boot);
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>{boot();observer.observe(document.body,{childList:true,subtree:true})});
 else{boot();observer.observe(document.body,{childList:true,subtree:true})}
})();
