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

  async function openCourse(courseKey) {
    try {
      currentCourseKey = courseKey;
      const data = await apiGet(API + "/" + encodeURIComponent(courseKey));
      currentCourse = data;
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
          <button id="lesson-add-btn">+ Додати урок</button>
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

    const firstLesson = lessons[0];
    currentLessonNo = firstLesson ? Number(firstLesson.lesson_no) : 1;
    currentPartNo = 1;
    renderLessonEditor(currentLessonNo);

    document.querySelectorAll("[data-lesson-no]").forEach(btn => {
      btn.addEventListener("click", () => {
        currentLessonNo = Number(btn.dataset.lessonNo);
        currentPartNo = 1;
        renderLessonEditor(currentLessonNo);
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


  function renderLessonsTabs(lessons) {
    if (!lessons.length) {
      return `<div class="muted">Уроків ще немає. Натисни “Додати урок”.</div>`;
    }

    return lessons.map(l => `
      <button class="lesson-tab ${Number(l.lesson_no) === currentLessonNo ? "active" : ""}"
              data-lesson-no="${l.lesson_no}">
        Урок ${l.lesson_no}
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
        `).join("")}

        <button
          type="button"
          id="lesson-part-add-btn"
          style="font-weight:700;"
        >
          + Додати пост до уроку
        </button>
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

        <div style="margin-top:14px;">
          <label>Смислові частини лекції для Telegram</label>
          <div id="lesson-lecture-parts"></div>
        </div>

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
          <button id="lesson-regenerate-parts-btn">🧩 Перегенерувати частини</button>
          <button id="lesson-publish-btn">📨 Відправити анонс у Telegram</button>
          <button id="lesson-excel-btn">📊 Створити Excel</button>
          <button id="lesson-tables-btn">📊 Таблиці уроку</button>
          <button id="lesson-upload-btn">📎 Upload файл</button>
          <button id="lesson-video-upload-btn">🎥 Upload відео</button>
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
    el("lesson-excel-btn").addEventListener(
      "click",
      createBlankLessonTable
    );
    el("lesson-tables-btn").addEventListener("click", openLessonTablesManager);
    el("lesson-upload-btn").addEventListener("click", () => el("lesson-file-input").click());
    el("lesson-file-input").addEventListener("change", uploadLessonFiles);
    el("lesson-video-upload-btn").addEventListener("click", () => el("lesson-video-input").click());
    el("lesson-video-input").addEventListener("change", uploadLessonVideos);
    el("lesson-image-upload-btn").addEventListener("click", () => el("lesson-image-input").click());
    el("lesson-image-input").addEventListener("change", uploadLessonImages);

    document.querySelectorAll("[data-part-no]").forEach(btn => {
      btn.addEventListener("click", () => {
        currentPartNo = Number(btn.dataset.partNo);
        renderLessonEditor(currentLessonNo);
      });
    });

    const addPartBtn = el("lesson-part-add-btn");
    if (addPartBtn) {
      addPartBtn.addEventListener("click", addLessonPart);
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
    if (!assets.length) return `<div class="muted">Файлів до поста ${currentPartNo} ще немає</div>`;

    return `
      <h4>Матеріали поста ${currentPartNo}</h4>
      <ul>
        ${assets.map(a => `
          <li>${safeText(a.asset_type)} · ${safeText(a.file_name)} · ${safeText(a.mime_type || "")} ${a.asset_type === "spreadsheet" ? `
            <button onclick="window.openExcelModal(${a.id})">📊 Відкрити</button>
            <button onclick="window.CoursesModule.deletePostSpreadsheet(${a.id})">🗑 Видалити</button>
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

            <div
              id="lesson-section-ai-before"
              style="
                max-height:180px;
                overflow:auto;
                white-space:pre-wrap;
                font-size:13px;
                line-height:1.5;
              "
            >${escapeHtml(data.currentText)}</div>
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

            <div
              id="lesson-section-ai-after"
              style="
                max-height:260px;
                overflow:auto;
                white-space:pre-wrap;
                font-size:13px;
                line-height:1.55;
              "
            >
              Після AI-редагування тут з’явиться нова версія.
            </div>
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


  function buildLessonHighlightedDiff(
    beforeText,
    afterText
  ) {
    const before =
      lessonDiffTokens(beforeText);

    const after =
      lessonDiffTokens(afterText);

    const n = before.length;
    const m = after.length;

    /*
     * Large text safeguard.
     * Do not build a huge LCS matrix.
     */
    if (
      n > 800
      || m > 800
      || n * m > 220000
    ) {
      return (
        '<mark style="' +
        'background:#fff19d;' +
        'padding:1px 2px;' +
        'border-radius:3px;' +
        '">' +
        escapeHtml(afterText) +
        '</mark>'
      );
    }

    const dp =
      Array.from(
        { length: n + 1 },
        () => new Uint16Array(m + 1)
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
        if (
          before[i] === after[j]
        ) {
          dp[i][j] =
            dp[i + 1][j + 1] + 1;

        } else {
          dp[i][j] =
            Math.max(
              dp[i + 1][j],
              dp[i][j + 1]
            );
        }
      }
    }

    let i = 0;
    let j = 0;

    let html = "";
    let changed = "";

    const flushChanged = () => {
      if (!changed) return;

      html +=
        '<mark style="' +
        'background:#fff19d;' +
        'padding:1px 2px;' +
        'border-radius:3px;' +
        '">' +
        escapeHtml(changed) +
        '</mark>';

      changed = "";
    };

    while (
      i < n
      && j < m
    ) {
      if (
        before[i] === after[j]
      ) {
        flushChanged();

        html +=
          escapeHtml(after[j]);

        i++;
        j++;

      } else if (
        dp[i + 1][j]
        >= dp[i][j + 1]
      ) {
        /*
         * Deleted token.
         * It is absent in "Стало".
         */
        i++;

      } else {
        changed +=
          after[j];

        j++;
      }
    }

    while (j < m) {
      changed +=
        after[j];

      j++;
    }

    flushChanged();

    return html;
  }



  // AI_MODAL_DIRECT_SAVE_V1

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
        beforeEl.textContent =
          beforeText;
      }

      if (afterEl) {
        afterEl.innerHTML =
          buildLessonHighlightedDiff(
            beforeText,
            newText
          );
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


  async function publishLesson() {
    const chatId = el("course-telegram-chat-id") ? el("course-telegram-chat-id").value.trim() : "";

    if (!chatId) {
      alert("Спочатку вибери Telegram канал у налаштуваннях курсу і збережи курс.");
      return;
    }

    // no confirm

    try {
      await saveLesson();

      const data = await apiPost(API + "/publish/lesson", {
        course_key: currentCourseKey,
        lesson_no: currentLessonNo,
        part_no: currentPartNo,
        telegram_chat_id: chatId
      });

      await openCourse(currentCourseKey);
      showStatus(
        "Пост " + currentPartNo +
        " — анонс відправлено у Telegram. message_id=" +
        (data.message_id || "")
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
      "lesson-publish-btn": publishLesson,
      "lesson-add-btn": addLesson,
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
