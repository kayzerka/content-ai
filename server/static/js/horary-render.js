import AstroNatalChart from '../vendor/astro-natal-chart.js';
// All engine/user values are inserted with textContent, never parsed as HTML.
export function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = String(text);
  if (className) element.className = className;
  return element;
}

const ukLabels = {
  question: 'Питання',
  datetime: 'Дата й час',
  timezone: 'Часовий пояс',
  latitude: 'Широта',
  longitude: 'Довгота',
  location_name: 'Місце',
  mode: 'Режим',
  radical_house: 'Радикальний дім',
  reference_house: 'Базовий дім',
  turned_house_number: 'Номер похідного дому',
  resolved_house: 'Визначений дім',
  querent: 'Кверент',
  quesited: 'Квезит',
  moon: 'Місяць',
  planet: 'Планета',
  cusp_sign: 'Знак куспіда',
  status: 'Статус',
  evidence: 'Докази',
  schema_version: 'Версія схеми',
  analysis_kind: 'Тип аналізу',
  analysis_sha256: 'SHA-256 аналізу',
};

const label = key => ukLabels[key] || key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());
const scalar = value => value === null || value === undefined ? 'Не вказано' : typeof value === 'boolean' ? (value ? 'Так' : 'Ні') : String(value);
function dataList(values) {
  const list = node('dl', undefined, 'data-list');
  for (const [key, value] of Object.entries(values)) {
    list.append(node('dt', label(key)), node('dd', scalar(value)));
  }
  return list;
}
function tree(value) {
  if (value === null || typeof value !== 'object') return node('p', scalar(value));
  const group = node('div');
  const values = {};
  for (const [key, item] of Object.entries(value)) {
    if (item !== null && typeof item === 'object') {
      const detail = node('details');
      detail.append(node('summary', `${label(key)}${Array.isArray(item) ? ` · ${item.length} entries` : ''}`), tree(item));
      group.append(detail);
    } else values[key] = item;
  }
  group.prepend(dataList(values));
  return group;
}

function calendarProjectionView(projection) {
  if (!projection || projection.status === 'PROJECTION_NOT_ELIGIBLE') {
    return node('p', 'Строк зараз не визначається, оскільки карта не має сертифікованого маршруту перфекції.', 'neutral-note');
  }
  if (projection.status !== 'PROJECTED_WINDOW') {
    return node('p', 'Період не можна безпечно визначити з наявних часових даних.', 'neutral-note');
  }
  const unit = {DAYS: 'днів', WEEKS: 'тижнів', MONTHS: 'місяців', YEARS: 'років'}[projection.symbolic_duration_unit] || '';
  const value = projection.symbolic_duration_value;
  const formatter = new Intl.DateTimeFormat('uk-UA', {month: 'long', year: 'numeric', timeZone: projection.timezone || 'UTC'});
  const start = projection.window_start_local ? formatter.format(new Date(projection.window_start_local)) : null;
  const end = projection.window_end_local ? formatter.format(new Date(projection.window_end_local)) : null;
  const period = start && end && start !== end ? `${start} — ${end}` : (start || end);
  const result = document.createElement('div');
  result.append(node('p', `Орієнтовний строк: близько ${value} ${unit}.`));
  if (period) result.append(node('p', `Орієнтовний період: ${period}.`));
  return result;
}

function calendarWindowNode(projection) {
  if (!projection || projection.status !== 'PROJECTED_WINDOW') return null;
  const formatter = new Intl.DateTimeFormat('uk-UA', {month: 'long', year: 'numeric', timeZone: projection.timezone || 'UTC'});
  const start = projection.window_start_local ? formatter.format(new Date(projection.window_start_local)) : null;
  const end = projection.window_end_local ? formatter.format(new Date(projection.window_end_local)) : null;
  const period = start && end && start !== end ? `${start} — ${end}` : (start || end);
  return period ? node('p', `Орієнтовний календарний період: ${period}.`) : null;
}

function judgmentAvailabilityText(analysis) {
  if (analysis?.final_judgment?.status) return null;
  const event = analysis?.event_contract || analysis?.proposition;
  if (event) {
    return 'Структура події та розрахунок доказів сформовані, але сертифікованого правила для остаточного судження цього типу питання немає.';
  }
  return 'Остаточне детерміноване судження поки недоступне: потрібна структурована пропозиція питання.';
}

const dualStatusText = (status, intent) => {
  if (intent === 'DURATION' || intent === 'REMAINING_DURATION') return 'Тривалість стану не сертифікована цим методом.';
  if (status === 'LILLY_TIMING_CERTIFIED' || status === 'FRAWLEY_TIMING_CERTIFIED') return '';
  if (status && status.includes('REQUIRES_JUDGMENT')) return 'Для цього методу потрібне додаткове структуроване судження астролога.';
  if (status && status.includes('NOT_ELIGIBLE')) return 'За цією картою немає сертифікованого маршруту перфекції для цього методу.';
  if (status && status.includes('DOCTRINE_UNRESOLVED')) return 'Для цього методу немає достатньо визначеного правила розрахунку.';
  return 'Строк не можна безпечно визначити з наявних Engine-даних.';
};
const timingReasonText = result => {
  const reason = Array.isArray(result?.reason_codes) ? result.reason_codes[0] : null;
  return ({
    JUDGMENT_REQUIRED: 'Для цього методу потрібне прийняте судження астролога.',
    LILLY_TIMING_REQUIRES_JUDGMENT: 'Для методу Вільяма Ліллі потрібне додаткове судження астролога.',
    FRAWLEY_TIMING_REQUIRES_JUDGMENT: 'Для методу Джона Фроулі потрібно прийняти планету, одиниці та волю.',
    VOLITION_TRANSFORMATION_REQUIRES_JUDGMENT: 'Стан волі не дає безпечного автоматичного висновку; потрібне судження астролога.',
    UNIT_RANGE_REQUIRES_ASTROLOGER_SELECTION: 'Потрібно явно обрати одну одиницю часу астрологом.',
    REQUIRED_INPUT_MISSING: 'Не заповнено всі обов’язкові структуровані поля.',
  }[reason] || null);
};

function dualTimingView(a, intent) {
  const rawStored = a.timing_system_results || {};
  // Keep the three-system surface stable even when the calculation did not
  // request timing or the Engine could not produce a certified route.
  const stored = {
    lilly: Array.isArray(rawStored.lilly) ? rawStored.lilly : [],
    frawley: Array.isArray(rawStored.frawley) ? rawStored.frawley : [],
  };
  const outer = card('Час реалізації');
  const labels = {lilly: 'Вільям Ліллі', frawley: 'Джон Фроулі'};
  for (const key of ['lilly', 'frawley']) {
    const section = card(`Система ${labels[key]}`);
    const records = stored[key];
    if (!records.length) {
      section.append(node('p', 'За цією картою система не має достатніх сертифікованих даних для визначення строку.', 'neutral-note'));
    }
    records.forEach((result, index) => {
      const block = node('div', undefined, 'timing-system-result');
      if (records.length > 1) block.append(node('h3', `Варіант ${index + 1}`));
      const status = result.status || 'UNKNOWN';
      const certified = status === 'LILLY_TIMING_CERTIFIED' || status === 'FRAWLEY_TIMING_CERTIFIED';
      if (!certified) {
        block.append(node('p', timingReasonText(result) || dualStatusText(status, intent), 'neutral-note'));
      } else {
        const value = result.symbolic_value ?? result.symbolic_duration_value;
        const unitMap = {DAYS: 'днів', WEEKS: 'тижнів', MONTHS: 'місяців', YEARS: 'років', HOURS: 'годин', MINUTES: 'хвилин'};
        const duration = `≈ ${value} ${unitMap[result.symbolic_unit || result.symbolic_duration_unit] || ''}`;
        const projection = result.calendar_projection;
        const durationFirst = intent === 'TIME_UNTIL';
        const durationNode = node('p', `Символічний строк: ${duration}.`);
        const projectionNode = calendarWindowNode(projection);
        if (durationFirst) {
          block.append(durationNode);
          if (projectionNode) block.append(projectionNode);
        } else {
          if (projectionNode) block.append(projectionNode);
          block.append(durationNode);
        }
        if (result.applying_planet) block.append(node('p', `Планета, що застосовується: ${result.applying_planet}.`));
      }
      const details = node('details');
      details.append(node('summary', 'Технічні дані'), tree(result));
      block.append(details);
      section.append(block);
    });
    outer.append(section);
  }
  // The canonical Horar Engine route is a third, independent result.  It is
  // sourced only from the immutable timing_answer/timing_candidates payload;
  // no date is inferred from either traditional-system branch.
  const engineSection = card('Система Horar Engine');
  const engineCandidates = Array.isArray(a.timing_candidates) ? a.timing_candidates : [];
  const engineAnswer = a.timing_answer || {};
  if (!engineCandidates.length) {
    engineSection.append(node('p', engineAnswer.status
      ? `Статус: ${engineAnswer.status}. Сертифікований результат Engine відсутній.`
      : 'Horar Engine не повернув сертифікованого часового результату.', 'neutral-note'));
  } else {
    engineCandidates.forEach((candidate, index) => {
      const block = node('div', undefined, 'timing-system-result');
      if (engineCandidates.length > 1) block.append(node('h3', `Маршрут ${index + 1}`));
      const symbolic = candidate.symbolic_timing || {};
      const projection = candidate.calendar_projection || {};
      const certified = symbolic.status === 'UNIT_CERTIFIED' &&
        ['PROJECTED_POINT', 'PROJECTED_WINDOW'].includes(projection.status);
      if (!certified) {
        block.append(node('p', `Статус: ${symbolic.status || projection.status || engineAnswer.status || 'NOT_EVALUABLE'}. Дата не сертифікована.`, 'neutral-note'));
      } else {
        block.append(calendarWindowNode(projection) || node('p', 'Сертифікований календарний результат відсутній.', 'neutral-note'));
        block.append(node('p', `Символічний строк: ≈ ${symbolic.symbolic_duration_value} ${symbolic.symbolic_duration_unit || ''}.`));
      }
      const details = node('details');
      details.append(node('summary', 'Технічні дані'), tree(candidate));
      block.append(details);
      engineSection.append(block);
    });
  }
  outer.append(engineSection);
  return outer;
}
function card(title) {
  const section = node('section', undefined, 'card');
  section.append(node('h2', title));
  return section;
}
function terminals(title, items) {
  const section = node('div');
  section.append(node('h3', `${title} · ${items.length} terminals`));
  if (!items.length) section.append(node('p', 'Engine не повернув термінальних механізмів.', 'hint'));
  items.forEach((item, index) => {
    const terminal = node('div', undefined, 'terminal');
    terminal.append(node('h4', `Terminal ${index + 1}`), node('span', item.status, 'status-tag'));
    if (item.evidence !== undefined) terminal.append(node('p', item.evidence));
    const details = node('details');
    details.append(node('summary', 'Усі поля термінального механізму'), tree(item));
    terminal.append(details);
    section.append(terminal);
  });
  return section;
}
const errorMessages = {
  REQUEST_VALIDATION_ERROR: 'Перевірте введені дані моменту питання та дому.',
  HORAR_PIPELINE_UNSUPPORTED_CANDIDATE_STATE: 'Карта досягла стану, який поточна версія детермінованого pipeline ще не підтримує.',
  HORAR_ANALYSIS_NOT_FOUND: 'Аналіз не знайдено.',
  HORAR_CAPACITY_EXHAUSTED: 'Обчислювальні ресурси хорарного модуля зараз зайняті. Спробуйте ще раз трохи пізніше.',
  HORAR_SERVICE_UNAVAILABLE: 'Хорарний сервіс не налаштований або тимчасово недоступний.',
  HORAR_CALCULATION_TIMEOUT: 'Розрахунок перевищив допустимий час виконання.',
  HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE: 'Збережений аналіз не пройшов перевірку цілісності та не може бути показаний.',
  HORAR_UNEXPECTED_ENGINE_FAILURE: 'Технічна помилка не дозволила завершити хорарний аналіз.',
  HORAR_PERSISTENCE_FAILURE: 'Не вдалося зберегти або отримати аналіз. Спробуйте пізніше.',
  HORAR_AUTH_REQUIRED: 'Operator access is required. Open the Horary page again to sign in.',
  HORAR_ACCESS_UNAVAILABLE: 'Operator access is not configured. Contact the operator administrator.',
  HORAR_CSRF_REJECTED: 'The submission failed the same-origin security check. Reload the workspace.',
  HORAR_ORIGIN_REJECTED: 'This workspace origin is not allowed. Use the configured operator address.',
  FINAL_JUDGMENT_REQUIRED: 'Спочатку потрібне детерміноване судження Horar Engine.',
  AI_EXPLANATION_PROVIDER_UNAVAILABLE: 'Провайдер АІ-пояснення наразі недоступний.',
  AI_EXPLANATION_SCHEMA_INVALID: 'Провайдер повернув пояснення у непідтримуваному форматі.',
  AI_EXPLANATION_UNSUPPORTED_FACT: 'Пояснення містить факт, якого немає у Grounding payload.',
  AI_EXPLANATION_STATUS_CONFLICT: 'Пояснення намагалося змінити статус Horar Engine.',
  AI_EXPLANATION_TIMING_HALLUCINATION: 'Пояснення містить непідтверджений час події.',
  AI_EXPLANATION_PROBABILITY_HALLUCINATION: 'Пояснення містить непідтверджену ймовірність.',
};
export function renderError(target, error) {
  target.replaceChildren(); target.hidden = false;
  const unsupported = error.code === 'HORAR_PIPELINE_UNSUPPORTED_CANDIDATE_STATE';
  target.append(node('strong', unsupported ? 'Обмеження Horar Engine' : 'Не вдалося завершити запит'),
    node('p', errorMessages[error.code] || 'Не вдалося виконати запит. Спробуйте ще раз.'));
  if (error.status === 422) {
    const detail = Array.isArray(error.detail) ? error.detail[0] : error.detail;
    const location = Array.isArray(detail?.loc) ? detail.loc.filter(item => item !== 'body').join(' → ') : null;
    const message = detail?.msg || error.message;
    if (message) target.append(node('p', location ? `Поле «${location}»: ${message}` : message));
    const technical = node('details');
    technical.append(node('summary', 'Технічні деталі'), node('code', `HTTP 422${location ? ` · ${location}` : ''}${detail?.type ? ` · ${detail.type}` : ''}`));
    target.append(technical);
  }
  if (unsupported && error.engine_candidate_status) {
    target.append(node('code', error.engine_candidate_status), node('p', 'Це не негативна відповідь і не остаточне хорарне судження.'));
  }
}

function canonicalChartWheel(chartData) {
  const shell = node('div', undefined, 'horary-chart-wheel');

  try {
    const chartHost = document.createElement('div');
    chartHost.className = 'horary-third-party-chart';
    shell.append(chartHost);

    const planets = Object.fromEntries(
      Object.entries(chartData.planets).map(([name, planet]) => [
        name,
        Number(planet.longitude)
      ])
    );

    new AstroNatalChart(chartHost, {
      cusps: chartData.cusps.map(Number),
      planets
    });
  } catch (error) {
    console.error('HORARY_SVG_RENDER_FAILED', error);

    shell.append(
      node(
        'p',
        'Візуалізацію карти не вдалося побудувати. Числові дані карти залишаються доступними нижче.',
        'neutral-note'
      )
    );
  }

  return shell;
}

export function renderAnalysis(target, envelope) {
  const a = envelope.analysis;
  target.replaceChildren(); target.hidden = false;
  const overview = card('Результат хорарного аналізу');
  overview.append(node('p', 'Розрахунок завершено', 'eyebrow'), node('p', a.question, 'result-question'));
  overview.append(node('h3', 'Хорарна карта побудована на'), dataList(a.event));
  target.append(overview);
  const house = card('Визначення дому'); house.append(dataList(a.house_resolution)); target.append(house);
  // HORAR_THREE_HOUSE_FRONTEND_V1
  const comparison = a.house_system_comparison;
  if (comparison) {
    const panel = card('Порівняння систем домів');
    const statusNames = {
      CONSISTENT: 'Висновки узгоджені',
      PARTIALLY_DIVERGENT: 'Є суттєві відмінності в домах або сигніфікаторах',
      FUNDAMENTALLY_DIVERGENT: 'Висновки систем різняться'
    };
    panel.append(node('p', 'Regiomontanus — основний хорарний висновок. Placidus і Whole Sign — порівняльні розрахунки.', 'neutral-note'));
    panel.append(node('p', statusNames[comparison.judgment_comparison] || comparison.judgment_comparison || 'Статус не визначено'));
    const labels = {REGIOMONTANUS:'Regiomontanus (основна)', PLACIDUS:'Placidus', WHOLE_SIGN:'Whole Sign'};
    for (const system of ['REGIOMONTANUS', 'PLACIDUS', 'WHOLE_SIGN']) {
      const item = comparison.systems?.[system];
      if (!item) {
        panel.append(node('p', labels[system] + ': немає підтвердженого розрахунку', 'neutral-note'));
        continue;
      }
      const detail = node('details');
      const summary = node('summary', labels[system] + ' — ' + (item.judgment?.status || 'Без судження'));
      detail.append(summary);
      detail.append(dataList({
        subject_significator: item.subject_significator,
        event_significator: item.event_significator,
        judgment: item.judgment?.status,
        perfection: item.perfection?.status,
        reception: item.reception?.status
      }));
      detail.append(node('h4', 'Куспіди та управителі'), tree({
        cusps: item.cusps,
        cusp_signs: item.cusp_signs,
        house_rulers: item.house_rulers
      }));
      panel.append(detail);
    }
    const changes = comparison.differences || [];
    if (changes.length) {
      const detail = node('details');
      detail.append(node('summary', 'Відмінності між системами (' + changes.length + ')'), tree(changes));
      panel.append(detail);
    }
    panel.append(node('p', 'Порівняння детерміноване; це не голосування систем і не незалежна перевірка прогнозу.', 'neutral-note'));
    target.append(panel);
  }
  const interpretation = card('Хорарне трактування');
  if (a.final_judgment && a.final_judgment.status) {
    interpretation.append(node('p', `Статус остаточного судження: ${a.final_judgment.status}.`, 'neutral-note'));
  } else {
    const message = judgmentAvailabilityText(a);
    if (message) interpretation.append(node('p', message, 'neutral-note'));
  }
  if (a.timing_answer && a.timing_answer.status !== 'TIMING_CERTIFIED') {
    interpretation.append(node('p', 'Час реалізації окремо не сертифікований для цієї карти.', 'neutral-note'));
  }
  if (a.proposition?.proposition_family === 'ARMED_CONTACT') {
    const evidence = a.proposition.armed_contact;
    if (evidence) {
      interpretation.append(node('h3', 'Спеціалізоване evidence armed-contact'));
      interpretation.append(tree(evidence));
    }
  }

  if (a.proposition?.proposition_family === 'DIRECTIONAL_PUBLIC_EVENT') {
    const evidence = a.proposition.directional_public_event;

    if (evidence) {
      interpretation.append(
        node('h3', 'Сторони та сигніфікатори події')
      );

      const defender = evidence.defender;
      const attacker = evidence.attacker;

      if (defender) {
        interpretation.append(
          node(
            'p',
            `${defender.entity}: H${defender.radical_house} → ${defender.ruler}` +
            `${defender.cusp_sign ? ` (куспід у ${defender.cusp_sign})` : ''}.`
          )
        );

        interpretation.append(
          node(
            'p',
            `Роль: держава / сторона, щодо якої поставлено питання. ` +
            `Швидкість сигніфікатора: ${defender.planet_speed}. ` +
            `Ретроградність: ${defender.retrograde ? 'так' : 'ні'}.`,
            'hint'
          )
        );
      }

      if (attacker) {
        interpretation.append(
          node(
            'p',
            `${attacker.entity}: H${attacker.radical_house} → ${attacker.ruler}` +
            `${attacker.cusp_sign ? ` (куспід у ${attacker.cusp_sign})` : ''}.`
          )
        );

        interpretation.append(
          node(
            'p',
            `Роль: відкрита протилежна сторона. ` +
            `Швидкість сигніфікатора: ${attacker.planet_speed}. ` +
            `Ретроградність: ${attacker.retrograde ? 'так' : 'ні'}.`,
            'hint'
          )
        );
      }

      interpretation.append(
        node(
          'p',
          'Маршрут питання: держава H10 ↔ відкрита протилежна сторона H7. ' +
          'Це сертифіковані сигніфікатори для аналізу доказів карти.',
          'neutral-note'
        )
      );

      interpretation.append(
        node(
          'p',
          'Остаточний висновок «так/ні» не підміняється автоматично: ' +
          'для цієї directional public-event доктрини фінальне судження ще не сертифіковане.',
          'neutral-note'
        )
      );
    }
  }
  target.append(interpretation);
  const significators = card('Сигніфікатори');
  const grid = node('div', undefined, 'summary-grid');
  const significatorData = a.significators || {};
  for (const role of ['querent', 'quesited', 'moon']) {
    const s = significatorData[role];
    if (!s) continue;
    const item = node('div', undefined, 'summary-item');
    item.append(node('span', label(role), 'hint'), node('strong', s.planet));
    if (s.cusp_sign != null) item.append(node('p', s.cusp_sign, 'hint'));
    if (s.radical_house != null) item.append(node('p', `Radical house ${s.radical_house}`, 'hint'));
    grid.append(item);
  }
  significators.append(grid); target.append(significators);
  const doctrineResults = [
    ['WILLIAM_LILLY', 'William Lilly', a.lilly],
    ['JOHN_FRAWLEY', 'John Frawley', a.frawley],
  ];
  if (doctrineResults.some(([, , value]) => value)) {
    const doctrineCard = card('Незалежні доктринальні розрахунки');
    for (const [, title, value] of doctrineResults) {
      if (!value) continue;
      const section = node('section', undefined, 'doctrine-engine-result');
      section.append(node('h3', title));
      const engine = value.engine_result || {};
      section.append(node('span', engine.status || 'UNAVAILABLE', 'status-tag'));
      section.append(node('p', `Дім суб’єкта: ${engine.subject_house ?? '—'}; дім події: ${engine.event_house ?? '—'}`));
      section.append(node('p', `Математичний розрахунок: ${engine.mathematical_calculation_allowed ? 'доступний' : 'недоступний'}`));
      section.append(node('p', `Інтерпретація події: ${engine.event_interpretation_allowed ? 'дозволена' : 'не сертифікована'}`));
      if (engine.reason) section.append(node('p', engine.reason, 'hint'));
      const aspect = engine.aspect_diagnostics;
      if (aspect) {
        section.append(node('h4', 'Астрономічний точний аспект'));
        section.append(node('p', aspect.astronomical_aspect_date
          ? `Точний ${aspect.aspect_name || 'аспект'}: ${aspect.astronomical_aspect_date} (локально ${aspect.astronomical_aspect_date_local || '—'}).`
          : `Точний аспект не знайдено: ${aspect.timing_rejection_reason || 'причина не вказана'}.`));
        section.append(node('p', `Перфекція допущена: ${aspect.perfection_admitted ? 'так' : 'ні'}.`));
        if (aspect.timing_rejection_reason) section.append(node('p', `Таймінг: ${aspect.timing_rejection_reason}.`, 'hint'));
      }
      if (engine.significators) { const details = node('details'); details.append(node('summary', 'Сигніфікатори та докази'), tree(engine.significators)); section.append(details); }
      if (engine.perfection) { const details = node('details'); details.append(node('summary', 'Перфекція'), tree(engine.perfection)); section.append(details); }
      const timing = value.timing_diagnostics;
      if (timing) { const details = node('details'); details.append(node('summary', 'Часові діагностики'), tree(timing)); section.append(details); }
      doctrineCard.append(section);
    }
    target.append(doctrineCard);
  }
  const perfection = card('Аналіз перфекції');
  const perfectionSummary = a.perfection_summary || {status: 'NOT_EVALUABLE', verified_mechanisms: []};
  const perfectionData = a.perfection || {};
  perfection.append(node('span', perfectionSummary.status, 'status-tag'));
  perfection.append(node('p', 'Статус перфекції описує перевірені астрологічні механізми та сам по собі не є остаточною відповіддю на питання.', 'neutral-note'));
  const verifiedMechanisms = Array.isArray(perfectionSummary.verified_mechanisms) ? perfectionSummary.verified_mechanisms : [];
  perfection.append(node('h3', 'Підтверджені механізми'), node('p', verifiedMechanisms.length ? verifiedMechanisms.join(', ') : 'Не підтверджено'));
  perfection.append(node('h3', 'Пряма перфекція'));
  if (perfectionData.direct) {
    const direct = perfectionData.direct;
    perfection.append(node('span', direct.status, 'status-tag'));
    if (direct.evidence !== undefined) perfection.append(node('p', direct.evidence));
    const details = node('details'); details.append(node('summary', 'Умови та докази прямої перфекції'), tree(direct)); perfection.append(details);
  }
  perfection.append(terminals('Передача світла', Array.isArray(perfectionData.translations) ? perfectionData.translations : []), terminals('Збирання світла', Array.isArray(perfectionData.collections) ? perfectionData.collections : []));
  perfection.append(node('p', 'Астрономічний час контакту є розрахунковим показником і не означає автоматично час реалізації події.', 'hint'));
  target.append(perfection);
  if (a.moon_chronology) {
    const moon = card('Хронологія Місяця');
    const chronology = a.moon_chronology;
    const contact = (title, item) => {
      const section = node('section', undefined, 'chronology-item');
      section.append(node('h3', title));
      if (!item) { section.append(node('p', 'Не вказано', 'hint')); return section; }
      const orb = item.orb_evidence || {};
      section.append(dataList({status: item.status, planet: item.planet, aspect: item.aspect,
        exact_datetime: item.exact_datetime, time_delta_from_chart_days: item.time_delta_from_chart_days,
        moon_longitude_at_exactness: item.moon_longitude_at_exactness,
        other_planet_longitude_at_exactness: item.other_planet_longitude_at_exactness,
        separating: item.separating, effective_orb: orb.effective_orb,
        deviation_from_exactness: orb.deviation_from_exactness,
        within_orb: orb.within_orb, orb_policy_version: orb.policy_version}));
      return section;
    };
    moon.append(contact('Останній завершений аспект', chronology.last_completed_aspect));
    moon.append(contact('Поточний аспект, від якого Місяць відділяється', chronology.current_separating_aspect));
    moon.append(contact('Поточний аспект, до якого Місяць наближається', chronology.current_applying_aspect));
    moon.append(contact('Наступний астрономічний контакт', chronology.next_astronomical_contact));
    moon.append(dataList({next_sign_ingress_datetime: chronology.next_sign_ingress_datetime,
      contact_before_sign_ingress: chronology.contact_before_sign_ingress,
      station_before_contact: chronology.station_before_contact,
      station_datetime: chronology.station_datetime,
      refranation_before_contact: chronology.refranation_before_contact,
      refranation_status: chronology.refranation_status}));
    moon.append(node('p', 'Наступний астрономічний контакт не є автоматично наступною хорарною перфекцією.', 'hint'));
    target.append(moon);
  }
  if (a.moon_void_of_course) {
    const voc = card('Місяць без курсу (VOC)');
    const evidence = a.moon_void_of_course;
    const vocLabel = evidence.is_void_of_course === true ? 'Так' :
      evidence.is_void_of_course === false ? 'Ні' : 'Не визначено';
    voc.append(dataList({status: evidence.status, 'Місяць без курсу': vocLabel,
      moon_sign: evidence.moon_sign,
      next_sign_ingress_datetime: evidence.next_sign_ingress_datetime,
      qualifying_planet: evidence.qualifying_planet,
      qualifying_aspect: evidence.qualifying_aspect,
      qualifying_exact_datetime: evidence.qualifying_exact_datetime,
      contact_before_ingress: evidence.contact_before_ingress,
      policy_version: evidence.policy_version}));
    target.append(voc);
  }
  if (a.next_moon_contact_evidence) {
    const next = card('Наступний контакт Місяця');
    const evidence = a.next_moon_contact_evidence;
    next.append(dataList({status: evidence.status,
      planet: evidence.planet, aspect: evidence.aspect,
      exact_datetime: evidence.exact_datetime,
      contact_time_relation: evidence.contact_time_relation,
      contacted_planet_role: evidence.contacted_planet_role,
      doctrinal_relevance: evidence.doctrinal_relevance,
      mechanism_owners: evidence.mechanism_owners,
      event_id: evidence.event_reference && evidence.event_reference.event_id}));
    next.append(node('p', 'Цей контакт може одночасно бути частиною іншого сертифікованого механізму. Це не створює окремого додаткового свідчення.', 'hint'));
    target.append(next);
  }
  const chart = card('Карта');
  chart.append(
    canonicalChartWheel(a.chart),
    dataList(
      Object.fromEntries(
        ['jd_ut', 'asc', 'mc']
          .filter(k => k in a.chart)
          .map(k => [k, a.chart[k]])
      )
    )
  );
  const wrap = node('div', undefined, 'table-wrap'); const table = node('table');
  const head = node('tr'); for (const name of ['Планета', 'Довгота', 'Широта', 'Відстань', 'Швидкість за довготою']) head.append(node('th', name));
  const thead = node('thead'); thead.append(head); table.append(thead);
  const tbody = node('tbody');
  for (const [planet, p] of Object.entries(a.chart.planets)) {
    const row = node('tr');
    for (const value of [planet, p.longitude, p.latitude, p.distance, p.speed_longitude]) row.append(node('td', value));
    tbody.append(row);
  }
  table.append(tbody); wrap.append(table); chart.append(wrap);
  const cusps = node('details'); cusps.append(node('summary', 'Довготи куспідів домів'), tree(a.chart.cusps)); chart.append(cusps); target.append(chart);
  if (a.proposition && a.proposition.proposition_family === 'MULTI_ROLE_DIRECTIONAL') {
    const proposition = card('Багатосигніфікаторна структура');
    proposition.append(node('p', 'Система зберегла окремі ролі; це не є одним рекомендованим домом.', 'neutral-note'));
    for (const role of (a.proposition.roles || [])) {
      proposition.append(node('p', `${role.role_type}: H${role.resulting_radical_house} → ${role.planet}`));
    }
    proposition.append(node('p', 'Остаточне судження для цієї багаторольової пропозиції ще не сертифіковане.', 'neutral-note'));
    target.append(proposition);
  }
  const capabilities = card('Можливості Horar Engine');
  const capabilityLabels = {chart: 'Розрахунок карти', significators: 'Сигніфікатори', perfection_analysis: 'Аналіз перфекції', final_judgment: 'Остаточне судження', outcome_timing: 'Час реалізації'};
  const capabilityList = node('dl', undefined, 'data-list');
  for (const [key, title] of Object.entries(capabilityLabels)) {
    const available = key === 'outcome_timing'
      ? Boolean(a.timing_answer && a.timing_answer.status === 'TIMING_CERTIFIED')
      : a.capabilities[key] === true;
    const label = key === 'outcome_timing' && !available && a.capabilities[key] === true
      ? 'Підтримується системою; для цієї карти результату немає'
      : (available ? 'Доступно' : 'Недоступно');
    capabilityList.append(node('dt', title), node('dd', label));
  }
  capabilities.append(capabilityList, node('h3', 'Остаточне судження'));
  if (!a.final_judgment) {
    const message = judgmentAvailabilityText(a);
    if (message) capabilities.append(node('p', message, 'neutral-note'));
  } else {
    const judgment = card('Детерміноване судження');
    judgment.append(node('span', a.final_judgment.status, 'status-tag'));
    judgment.append(node('p', `Пропозиція: ${scalar(a.final_judgment.proposition_type)}`));
    judgment.append(node('p', `Результат: ${scalar(a.final_judgment.outcome_status)}`));
    const judgmentDetails = node('details');
    judgmentDetails.append(node('summary', 'Структуровані підстави'), tree(a.final_judgment));
    judgment.append(judgmentDetails);
    capabilities.append(judgment);
  }
  const explanation = card('Відповідь на питання');
  explanation.append(node('p', 'АІ пояснює вже розраховані дані Horar Engine і не змінює детерміноване судження.', 'neutral-note'));
  const explanationOutput = node('div', undefined, 'horary-ai-explanation');
  const explainButton = node('button', a.final_judgment === null ? 'Показати безпечний підсумок' : 'Пояснити результат за даними Horar Engine');
    explainButton.type = 'button';
    explainButton.addEventListener('click', async () => {
      explainButton.disabled = true;
      explainButton.textContent = 'Готуємо пояснення…';
      try {
        const response = await fetch(`/api/horary/analyses/${encodeURIComponent(envelope.analysis_sha256)}/explanation`, {
          method: 'POST', headers: {'Accept': 'application/json'}, credentials: 'same-origin',
        });
        const body = await response.json();
        if (!response.ok) throw Object.assign(new Error(body.message || body.code || 'AI explanation failed'), {code: body.code, status: response.status});
        const fallbackNotice = body.validation_status === 'SAFE_FALLBACK'
          ? node('p', 'Показано безпечний підсумок із детермінованих даних Horar Engine; AI-пояснення не було підтверджено.', 'hint')
          : null;
        const userResult = body.user_result || {};
        const primary = userResult.answer_summary
          ? [
            node('h3', 'Відповідь'),
            node('p', userResult.answer_summary),
            node('h3', 'Чому'),
            node('p', userResult.judgment_reason || body.explanation.judgment_explanation),
            ...(userResult.timing && userResult.timing.requested
              ? [node('h3', 'Строк / дедлайн'), node('p', userResult.timing.deadline_text || userResult.timing.human_range)]
              : []),
            ...(userResult.technical_details
              ? [(() => { const d = node('details'); d.append(node('summary', 'Технічні деталі'), tree(userResult.technical_details)); return d; })()]
              : []),
          ]
          : [node('p', body.explanation.summary), node('p', body.explanation.judgment_explanation)];
        explanationOutput.replaceChildren(
          ...(fallbackNotice ? [fallbackNotice] : []),
          ...primary,
          node('details'),
        );
        const explanationDetails = explanationOutput.lastElementChild;
        explanationDetails.append(node('summary', 'Детальне пояснення'), node('p', body.explanation.summary), node('p', body.explanation.judgment_explanation));
        const explanationTechnical = node('details');
        explanationTechnical.append(node('summary', 'Технічні деталі'),
          node('p', `Статус Engine: ${body.engine_status}`),
          node('p', `Згенеровано: ${body.generated_at}`),
          node('code', `SHA-256: ${body.analysis_sha256}`));
        explanationOutput.append(explanationTechnical);
        explainButton.textContent = 'Згенерувати пояснення ще раз';
        explainButton.disabled = false;
      } catch (error) {
        const explanationErrors = {
          AI_EXPLANATION_PROVIDER_UNAVAILABLE: 'Провайдер AI-пояснення наразі недоступний.',
          AI_EXPLANATION_SCHEMA_INVALID: 'AI повернув відповідь у непідтримуваному форматі.',
          AI_EXPLANATION_UNSUPPORTED_FACT: 'AI-відповідь містила непідтверджене твердження.',
          AI_EXPLANATION_GROUNDING_REJECTED: 'AI-відповідь не пройшла перевірку Grounding.',
        };
        explanationOutput.replaceChildren(node('p', `Пояснення недоступне: ${explanationErrors[error.code] || error.message}`, 'hint'));
        explainButton.textContent = 'Спробувати ще раз';
        explainButton.disabled = false;
      }
    });
  explanation.append(explainButton);
  explanation.append(explanationOutput);
  capabilities.append(explanation);
  capabilities.append(node('h3', 'Час реалізації'), node('p', a.capabilities && a.capabilities.outcome_timing === true
    ? 'Підтримується системою за наявності сертифікованого маршруту перфекції.'
    : 'Поточна версія схеми не підтримує відображення часу реалізації.', 'neutral-note'));
  const intent = a.timing_intent || (a.timing_answer && a.timing_answer.intent) || 'NONE';
  const persistedDual = dualTimingView(a, intent);
  const hasPersistedDual = persistedDual !== null;
  if (persistedDual) capabilities.append(persistedDual);
  const dual = a.timing_comparison;
  if (!hasPersistedDual && intent !== 'NONE' && dual && dual.candidates) {
    const dualCard = card('Час реалізації');
    const systemLabel = {lilly: 'Система Вільяма Ліллі', frawley: 'Система Джона Фроулі'};
    const statusText = status => ({
      NOT_ELIGIBLE: 'Для цієї карти строк не визначено: немає сертифікованого маршруту перфекції.',
      DOCTRINE_UNRESOLVED: 'Результат не визначено: для цієї системи ще не заморожено окреме правило символічної одиниці.',
      INTENT_NOT_IMPLEMENTED: 'Цей часовий тип поки не реалізований.',
      UNIT_AMBIGUOUS: 'Часова одиниця залишається неоднозначною.',
      NOT_EVALUABLE: 'Строк не можна безпечно визначити з наявних даних.',
    }[status] || 'Строк не визначено.');
    dual.candidates.forEach(candidate => {
      const block = card(`${candidate.mechanism || 'Маршрут'} · ${systemLabel.lilly}`);
      for (const key of ['lilly', 'frawley']) {
        const result = candidate[key] || {};
        const section = document.createElement('section');
        section.append(node('h3', systemLabel[key]), node('p', result.status === 'CERTIFIED'
          ? `Символічний строк: близько ${result.symbolic_duration_value} ${result.symbolic_duration_unit}.`
          : statusText(result.status), 'neutral-note'));
        block.append(section);
      }
      dualCard.append(block);
    });
    capabilities.append(dualCard);
  }
  if (!hasPersistedDual && intent !== 'NONE' && intent !== 'DURATION' && intent !== 'REMAINING_DURATION' && a.calendar_projection) {
    const projection = card('Орієнтовний календарний період');
    projection.append(calendarProjectionView(a.calendar_projection));
    capabilities.append(projection);
  }
  const routeCandidates = (!hasPersistedDual && intent !== 'DURATION' && intent !== 'REMAINING_DURATION' && (a.timing_candidates || []).filter(item =>
    item.symbolic_timing && item.symbolic_timing.status === 'UNIT_CERTIFIED'
  )) || [];
  if (routeCandidates.length > 0) {
    const routes = card(routeCandidates.length === 1 ? 'Орієнтовний строк' : 'Можливі часові маршрути');
    routeCandidates.forEach(item => {
      const block = document.createElement('div'); block.className = 'terminal';
      const symbolic = item.symbolic_timing;
      const projection = item.calendar_projection;
      const unit = {DAYS: 'днів', WEEKS: 'тижнів', MONTHS: 'місяців', YEARS: 'років'}[symbolic.symbolic_duration_unit] || '';
      const symbolicLine = node('p', `Орієнтовний символічний термін: близько ${symbolic.symbolic_duration_value} ${unit}.`);
      if (intent === 'WHEN' && projection && projection.status === 'PROJECTED_WINDOW') block.append(calendarProjectionView(projection));
      block.append(symbolicLine);
      if (intent !== 'WHEN' && projection && projection.status === 'PROJECTED_WINDOW') block.append(calendarProjectionView(projection));
      block.append(node('p', `Механізм: ${item.mechanism === 'TRANSLATION' ? 'Передача світла' : 'Пряма перфекція'}.`));
      routes.append(block);
    });
    capabilities.append(routes);
  } else if (intent === 'DURATION' || intent === 'REMAINING_DURATION') {
    capabilities.append(card('Тривалість').appendChild(node('p', 'Наразі не визначається цим розрахунком.', 'neutral-note')).parentElement);
  } else if (intent === 'WHEN' || intent === 'TIME_UNTIL') {
    capabilities.append(node('p', 'Двигун не має сертифікованого механізму, з якого можна коректно визначити термін.', 'neutral-note'));
  }
  target.append(capabilities);
  const technical = card('Технічні деталі');
  const details = node('details'); details.append(node('summary', 'Ідентифікація Engine, hash, повні дані та JSON аналізу'));
  const hashRow = node('div', undefined, 'hash-row');
  const hash = node('code', envelope.analysis_sha256, 'hash-value'); hash.id = 'result-hash';
  const copy = node('button', 'Копіювати hash аналізу'); copy.type = 'button'; copy.id = 'copy-hash';
  const copied = node('span', '', 'copy-status'); copied.setAttribute('role', 'status');
  copy.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(envelope.analysis_sha256); copied.textContent = 'Hash скопійовано.'; }
    catch { copied.textContent = 'Виділіть і скопіюйте hash вище.'; }
  });
  hashRow.append(hash, copy, copied);
  details.append(node('h3', 'SHA-256 аналізу'), hashRow);
  details.append(dataList({schema_version: a.schema_version, analysis_kind: a.analysis_kind, analysis_sha256: envelope.analysis_sha256}), tree(a.engine));
  const evidence = node('details'); evidence.append(node('summary', 'Повні структуровані дані перфекції'), tree(a.perfection));
  details.append(evidence, node('h3', 'Обмеження'), tree(a.limitations));
  const raw = node('details'); raw.append(node('summary', 'JSON аналізу · формат відображення'), node('pre', JSON.stringify(a, null, 2)));
  details.append(raw); technical.append(details); target.append(technical);
  // The concise answer is primary; full Engine data remains below.
  target.prepend(explanation);
}
