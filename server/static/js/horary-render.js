// HORAR_SINGLE_NATIVE_RENDER_V10_R4

/* HORAR_MANUAL_ALTERNATIVES_V1 */
function horarManualAlternativesV1(target, data){
  if(data?.version!=='HORAR_MANUAL_ALTERNATIVES_V1')return;
  const panel=card('Альтернативні судження — Ліллі та Фроулі');
  panel.id='horary-manual-alternatives-v1';
  const labels={DETERMINATE:'Сформовано символічне судження',CONDITIONAL:'Умовне судження',
    INDETERMINATE:'Напрямок не визначено',MIXED:'Суперечливі свідчення',
    IMPLEMENTATION_LIMIT:'Межа реалізованої доктрини',INPUT_UNRESOLVED:'Ролі або намір не визначено',
    DESCRIPTIVE:'Символічний опис стану',CALCULATION_ERROR:'Помилка розрахунку'};
  const reasons={MANUAL_ADMITTED_ROUTE_TESTIMONY:'Є допущений маршрут контакту. Це не підтвердження події.',
    MANUAL_CONDITIONAL_ROUTE_TESTIMONY:'Є умовний маршрут; необхідно врахувати перешкоди.',
    MANUAL_NO_ADMITTED_DIRECTION:'Немає допущеного напрямку за перевіреними маршрутами.',
    MEDICAL_SYMBOLIC_DESCRIPTION_ONLY:'Лише символічний опис, без медичного прогнозу.',
    SHARED_RULER_POLICY_INCOMPLETE:'Спільний управитель; незалежні ролі не розділено.',
    PROPOSITION_SPECIFIC_POLICY_INCOMPLETE:'Для конкретного типу події немає повного правила судження.',
    BOUNDED_SEARCH_CANNOT_ESTABLISH_GLOBAL_NEGATIVE:'Відсутність контакту у вікні пошуку не означає «ні».',
    NO_ADMISSIBLE_CURRENT_BRANCH:'Контакти не пройшли правила допуску.',
    ROUTE_CONTEXT_UNRESOLVED:'Потрібно уточнити контекст маршрутів.',
    SOURCE_SCOPED_HISTORICAL_ROUTE:'Допущений маршрут за правилами автора.',
    MEDICAL_OR_MORTALITY_NO_EVENT_PREDICTION:'Медичний прогноз не формується.',
    TRUNCATED_CHRONOLOGY:'Хронологічний пошук неповний.'};
  const planets={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн'};
  const names={REGIOMONTANUS:'Регіомонтан',PLACIDUS:'Плацидус',WHOLE_SIGN:'Цілі знаки'};
  if(data.status==='CALCULATION_ERROR'){
    panel.append(node('p','Помилка альтернативного розрахунку. Основний MODERN_10 не змінено.','neutral-note'));
    target.append(panel);return;
  }
  panel.append(node('p','Ручні ролі: H'+data.subject_house+' → H'+data.matter_house+'. MODERN_10 залишається основною моделлю.','neutral-note'));
  // HORAR_MANUAL_ALTERNATIVES_CANONICAL_ORDER_V6
  for(const system of ['REGIOMONTANUS','PLACIDUS','WHOLE_SIGN']){
    const models=data.systems?.[system];if(!models)continue;
    panel.append(node('h4',names[system]||system));
    for(const [author,label] of [['LILLY','Вільям Ліллі'],['FRAWLEY','Джон Фроулі']]){
      const r=models[author];if(!r)continue;
      const status=r.manual_symbolic_status||r.status;
      const detail=node('details');
      detail.append(node('summary',label+' — '+(labels[status]||'Окреме символічне судження')));
      detail.append(node('p','Сигніфікатори: '+(r.pair||[]).map(x=>planets[x]||x).join(' / ')));
      detail.append(node('p',reasons[r.manual_symbolic_reason||r.reason]||'Детальні свідчення та причина наведені нижче.'));
      if(r.manual_route_counts)detail.append(node('p','Допущені маршрути: '+r.manual_route_counts.admitted+'; умовні: '+r.manual_route_counts.conditional+'.'));
      detail.append(tree(r));
      panel.append(detail);
    }
  }
  target.append(panel);
}


// HORAR_EXPERT_RESULT_MODE_V2
function horarServerSummaryBeforeV84(body,v){
  body.dataset.expertResultMode='server-summary';
  body.append(node('p','AI не надав перевіреного трактування. Нижче — резервне пояснення сервера, не відповідь DeepSeek.','neutral-note'));
  const sections=Array.isArray(v.sections)?v.sections:[];
  const trusted=sections.length>0&&sections.every(s=>s?.authority==='ARCHIVE_GROUNDED_SERVER'&&Array.isArray(s.paragraphs)&&s.paragraphs.every(p=>typeof p?.text==='string'&&(!p.authority||p.authority==='ARCHIVE_GROUNDED_SERVER')));
  if(trusted){
    for(const s of sections){
      if(s.title)body.append(node('h4',s.title));
      for(const p of s.paragraphs)if(p.text.trim())body.append(node('p',p.text));
    }
  }else{
    body.append(node('p','Резервний текст не відображено: не підтверджено його серверне походження.','neutral-note'));
  }
  const reasons=[v.diagnostic,v.reason,...(Array.isArray(v.expert_writer_history)?v.expert_writer_history.map(x=>x?.validation_error):[]),...(Array.isArray(v.scoped_attempt_history)?v.scoped_attempt_history.map(x=>x?.error):[])].filter(x=>typeof x==='string'&&x.trim());
  const d=node('details');d.open=true;
  d.append(node('summary','Причина відсутності AI-трактування'));
  for(const reason of new Set(reasons.length?reasons:['Сервер не передав причину відхилення.']))d.append(node('p',reason));
  body.append(d);
}

import {startTechnicalReport, fetchForReport, bootTechnicalReport, invalidateTechnicalReport} from './horary-techreport-v1.js?v=horar-pdf-identity-edit-20261211';
// One report instance: never import it independently in the entrypoint.
export {bootTechnicalReport, invalidateTechnicalReport};
const horaryExplanationCache = new Map();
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
function lazyDetailsV1(detail,build){
  let loaded=false;
  detail.addEventListener('toggle',()=>{
    if(!detail.open||loaded)return;
    loaded=true;detail.append(...build());
  });
  return detail;
}
function tree(value) {
  if (value === null || typeof value !== 'object') return node('p', scalar(value));
  const group = node('div');
  const values = {};
  for (const [key, item] of Object.entries(value)) {
    if (item !== null && typeof item === 'object') {
      const detail = node('details');
      detail.append(node('summary', `${label(key)}${Array.isArray(item) ? ` · ${item.length} записів` : ''}`));
      // Closed diagnostic branches must not allocate a recursive DOM tree.
      lazyDetailsV1(detail,()=>[tree(item)]);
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
  const engineSection = card(a.doctrine_comparison?.contextual_judgment_v78?.modern_primary ? 'Попередній традиційний таймінг (не MODERN_10)' : 'Система Horar Engine');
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



// HORAR_MODERN_VOC_UI_V1
function horarModernVocGate(a) {
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  const policy=m?.consultation_gate;
  if(policy?.policy==='MODERN_10_PLANETARY_VOC_STOP_V1')return policy;
  const states=new Set();
  for(const branch of Object.values(m?.systems?.REGIOMONTANUS||{})){
    const lunar=branch?.lunar||{},history=lunar.history||{};
    if(lunar.contacts?.length||history.exact_at_epoch?.length)states.add('NOT_VOC');
    else if(history.planetary_void_candidate===true&&history.no_future_planetary_major_contact===true&&Number.isFinite(lunar.sign_exit_jd))states.add('VOC');
  }
  if(states.size===1&&states.has('VOC'))return {blocked:true,status:'VOC',warning:'Місяць без курсу. За обраним правилом хорарної консультації на цей момент відповіді не визначено. Карту розраховано, автоматичне трактування зупинено.'};
  if(states.size===1&&states.has('NOT_VOC'))return {blocked:false,status:'NOT_VOC'};
  return {blocked:false,status:'UNKNOWN',warning:'Місяць без курсу: статус не підтверджено. Не вдалося завершити перевірку місячної хронології.'};
}
// HORAR_MANUAL_SYMBOLIC_JUDGMENT_VISIBLE_V1
function manualSymbolicContactV1(m,system='REGIOMONTANUS'){
  if(m?.primary_model!=='MODERN_10'||m.terminal_authority!==false||
     m.status==='CALCULATION_ERROR'||m.consultation_gate?.blocked===true||
     m.manual_intent_role_binding_v1?.status!=='MANUAL_EVENT_CONTACT_ONLY')return null;
  const n=m.systems?.[system]?.PRIMARY;
  const c=m.canonical_evidence_v3?.systems?.[system];
  const g=m.universal_role_graph_v1?.systems?.[system];
  const l=c?.synthesis?.manual_contact_result_v1;
  const j=l?.assessment;
  if(!j||l.contact_evaluation_status!=='EVALUATED'||l.event_status!=='NOT_AUTHORIZED'||
     l.event_judgment!==null||l.terminal_authority!==false||
     j.terminal_authority!==false||j.real_event_date!==null||
     l.contact_status!==j.status||!['YES','NO','CONDITIONAL','CONFLICTING','INDETERMINATE','SUPPORTING','OBSTRUCTIVE'].includes(j.status)||
     !uvjEqualV1(l.pair,n?.binding?.pair)||!uvjEqualV1(j,n?.manual_pair_contact_assessment)||
     !uvjEqualV1(l,g?.synthesis?.manual_contact_result_v1)||
     !uvjEqualV1(l,c?.branches?.PRIMARY?.manual_contact_result_v1))return null;
  return j;
}
function manualSymbolicNotesV1(j){
  if(!j)return [];
  const aspects={TRINE:'трин',SEXTILE:'секстиль',SQUARE:'квадрат',OPPOSITION:'опозиція',CONJUNCTION:'з’єднання'};
  const out=[],seen=new Set();
  for(const [key,label] of [['support','Сприятливий контакт'],['obstacles','Перешкода']]){
    for(const e of j[key]||[]){
      if(!Array.isArray(e.bodies)||e.bodies.length!==2)continue;
      const text=label+': '+e.bodies.map(uvjPlanetV1).join(' — ')+', '+(aspects[e.aspect]||e.aspect||'контакт')+'.';
      if(!seen.has(text)){seen.add(text);out.push(node('p',text,'neutral-note'));}
    }
  }
  out.push(node('p','Символічне судження щодо вибраної пари домів; не підтвердження фактичної події.','neutral-note'));
  return out;
}
// HORAR_ARCHIVED_SCOPED_READINESS_V1
function archivedScopedReadinessV1(m){
  const manual=manualSymbolicContactV1(m);
  if(manual)return {kind:'MANUAL_SYMBOLIC_CONTACT',headline:'Символічне судження сформовано',
    text:'MODERN_10: '+uvjLabelV1(manual.status)+'. Оцінка вибраних домів; фактична подія не підтверджена.'};
  if(m?.primary_model!=='MODERN_10'||m.terminal_authority!==false||m.judgment!=null||
     !['MODERN_SOURCE_BOUNDED_EVIDENCE','MODERN_MEDICAL_SYMBOLIC_GEOMETRY'].includes(m.status))return null;
  const rows=m.systems?.REGIOMONTANUS;
  if(!rows||!Object.keys(rows).length)return null;
  const joint=m.complex_symbolic_judgments?.REGIOMONTANUS;
  if(joint){
    const labels={CONFLICTING:'суперечливі свідчення',CONDITIONAL:'умовно сприятливі свідчення',
      OBSTRUCTIVE:'свідчення перешкод',INDETERMINATE:'недостатньо свідчень для визначеного висновку',
      DESCRIPTIVE:'описова оцінка',MIXED_CONTEXT:'подієві та описові оцінки',INDEPENDENT:'окремі незалежні оцінки'};
    if(joint.version!=='MODERN_COMPLEX_SYMBOLIC_JUDGMENT_V1'||joint.terminal_authority!==false||
       joint.real_event_date!==null||!labels[joint.status]||!joint.branch_statuses||
       Object.keys(joint.branch_statuses).length!==Object.keys(rows).length||
       !Object.entries(rows).every(([k,r])=>Object.hasOwn(joint.branch_statuses,k)&&
        joint.branch_statuses[k]===(r.consultation_judgment?.status??r.judgment?.status??null)))return null;
    return {kind:'COMPLEX',headline:'Комплексна символічна оцінка сформована',
      text:'Комплексна оцінка MODERN_10: '+labels[joint.status]+'. Це не підтверджений прогноз подій.'};
  }
  const r=rows.PRIMARY;
  if(Object.keys(rows).length!==1||!r||!['STATE','QUALITY','ADVISABILITY','BENEFIT_HARM','COMPARISON','OTHER'].includes(r.intent)||
     r.judgment!=null||r.consultation_judgment!=null||
     Object.keys(r.conditions||{}).length!==10||!Array.isArray(r.binding?.pair)||r.binding.pair.length!==2)return null;
  const ctx=m.named_partner_context;
  if(ctx){
    const pairs=ctx.systems?.REGIOMONTANUS?.pairs;
    if(ctx.prediction_scope!=='MEDICAL_OUTCOME_NOT_EVALUATED'||ctx.judgment!==null||
       !pairs||!['SUBJECT_CHILDBEARING','SUBJECT_PARTNER','CHILDBEARING_PARTNER'].every(k=>
          pairs[k]&&pairs[k].perfection===null&&pairs[k].event_prediction===null))return null;
    return {kind:'DESCRIPTIVE',headline:'Описова символічна оцінка сформована',
      text:'MODERN_10: розраховано описову оцінку та три міжрольові зв’язки H1/H5/H7. Медичний прогноз за картою не визначається.'};
  }
  return {kind:'DESCRIPTIVE',headline:'Описова символічна оцінка сформована',
    text:'MODERN_10: розраховано параметри стану та ролей. Подієвий прогноз не сформовано в межах цього типу оцінки.'};
}

// HORAR_PRIMARY_STATUS_CAPTION_V2
function primaryReportCaptionV2(modern,report){
  const manual=manualSymbolicContactV1(modern);
  if(manual)return {title:'Символічне судження MODERN_10',status:uvjLabelV1(manual.status),reason:null};
  const canonical=modern?.canonical_evidence_v3?.primary?.synthesis;
  if(canonical)return {title:'Символічна оцінка MODERN_10',status:uvjLabelV1(canonical.status),reason:null};
  const graph=uvjGraphV1(modern);
  if(graph)return {title:'Символічна оцінка MODERN_10',status:uvjLabelV1(graph.primary.synthesis.status),reason:null};
  if(modern?.primary_model!=='MODERN_10')return null;
  const scoped=archivedScopedReadinessV1(modern);
  const labels={YES:'Сприятливий символічний напрямок',NO:'Несприятливий символічний напрямок',
    CONDITIONAL:'Умовно сприятливі свідчення',OBSTRUCTIVE:'Свідчення перешкод',
    CONFLICTING:'Суперечливі свідчення',INDETERMINATE:'Напрямок не визначено',
    MIXED:'Змішані свідчення',NOT_EVALUABLE:'Не оцінено'};
  let status='Основна оцінка не встановлена';
  if(modern.status==='CALCULATION_ERROR')status='Помилка розрахунку основної моделі';
  else if(scoped)status=scoped.headline;
  else if(modern.judgment&&Object.hasOwn(labels,modern.judgment.status))status=labels[modern.judgment.status];
  return {title:'Символічна оцінка MODERN_10',status,reason:
    report?.primary_model==='MODERN_10'?null:'Основний звіт не підтверджено; традиційні дані не замінюють MODERN_10.'};
}

// HORAR_UNIVERSAL_VISIBLE_JUDGMENT_V1
const uvjVersionV1='MODERN_UNIVERSAL_ROLE_GRAPH_V1';
const uvjSystemsV1=['REGIOMONTANUS','PLACIDUS','WHOLE_SIGN'];
const uvjSystemNamesV1={REGIOMONTANUS:'Regiomontanus (основна)',PLACIDUS:'Placidus',WHOLE_SIGN:'Whole Sign'};
const uvjPlanetsV1={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн',Uranus:'Уран',Neptune:'Нептун',Pluto:'Плутон'};
const uvjStatusV1={CAUTION:'Потрібна обережність',SUPPORTING:'Сприятливі символічні свідчення',MIXED:'Змішані свідчення',UNRESOLVED:'Напрямок не визначено',INDEPENDENT:'Окремі незалежні оцінки',DESCRIPTIVE:'Описова оцінка',MIXED_CONTEXT:'Окремі подієві та описові оцінки',CONDITIONAL:'Умовні символічні свідчення',YES:'Символічно підтримано',NO:'Несприятливі символічні свідчення',INDETERMINATE:'Напрямок не визначено',CONFLICTING:'Суперечливі свідчення',OBSTRUCTIVE:'Свідчення перешкод',DETERMINATE:'Символічна оцінка сформована',NOT_EVALUABLE:'Не оцінено',IMPLEMENTATION_LIMIT:'Межа реалізованої доктрини',INPUT_UNRESOLVED:'Ролі або намір не визначено',CALCULATION_ERROR:'Помилка розрахунку',NO_UNIQUE_SYMBOLIC_PREFERENCE:'Однозначної переваги не встановлено',DOMICILE_RELATION_ONLY:'Лише контекст рецепції'};
const uvjFactorsV1={domicile:'обитель',exaltation:'екзальтація',triplicity:'трипліцитет',term:'терм',face:'фас',detriment:'вигнання',fall:'падіння'};
function uvjLabelV1(s){return uvjStatusV1[s]||s||'Не встановлено';}
function uvjPlanetV1(p){return uvjPlanetsV1[p]||p||'не встановлено';}
function uvjEqualV1(a,b){
  if(a===b)return true;
  if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
  const k=Object.keys(a);return k.length===Object.keys(b).length&&k.every(x=>Object.hasOwn(b,x)&&uvjEqualV1(a[x],b[x]));
}
function uvjGraphV1(modern){
  const g=modern?.universal_role_graph_v1;
  if(modern?.primary_model!=='MODERN_10'||modern.status==='CALCULATION_ERROR'||g?.version!==uvjVersionV1||
     g.terminal_authority!==false||g.real_world_recommendation!==null||g.real_event_date!==null||
     g.primary_system!=='REGIOMONTANUS'||!g.plan?.branches?.length||!g.systems?.REGIOMONTANUS||
     !uvjEqualV1(g.primary,g.systems.REGIOMONTANUS))return null;
  const ids=g.plan.branches.map(b=>b.id);
  if(new Set(ids).size!==ids.length)return null;
  for(const [name,row] of Object.entries(g.systems)){
    if(!uvjSystemsV1.includes(name)||!row.synthesis?.status||row.synthesis.terminal_authority!==false||
       row.synthesis.real_world_recommendation!==null||row.synthesis.real_event_date!==null||
       Object.keys(row.branches||{}).length!==ids.length||
       Object.keys(row.synthesis.branch_statuses||{}).length!==ids.length)return null;
    for(const id of ids){
      const b=row.branches[id];
      if(!b||b.spec?.id!==id||!Array.isArray(b.binding?.pair)||b.binding.pair.length!==2||
         !b.binding.roles?.subject?.planet||!b.binding.roles?.matter?.planet||
         b.status!==row.synthesis.branch_statuses[id])return null;
    }
  }
  return g;
}
function uvjEvidenceV1(s,graph){
  const out=[];
  for(const [kind,title] of [['support','Сприятливе свідчення'],['cautions','Застереження']]){
    for(const e of s[kind]||[]){
      const ids=e.component_ids||[e.component].filter(Boolean);
      const roleNames=ids.map(id=>graph.plan.branches.find(b=>b.id===id)?.label||id).join('; ');
      let detail;
      if(e.factor&&e.planet)detail=uvjPlanetV1(e.planet)+' — '+(uvjFactorsV1[e.factor]||e.factor);
      else if(e.event?.body_1&&e.event?.body_2)detail=uvjPlanetV1(e.event.body_1)+' — '+uvjPlanetV1(e.event.body_2)+', '+({TRINE:'трин',SEXTILE:'секстиль',SQUARE:'квадрат',OPPOSITION:'опозиція',CONJUNCTION:'з’єднання'}[e.event.aspect]||e.event.aspect||'контакт');
      else if(e.code==='MUTUAL_DOMICILE')detail='Взаємна рецепція за обителлю';
      else detail=e.code||'Свідчення';
      out.push(node('p',title+': '+detail+(roleNames?' · '+roleNames:''),'neutral-note'));
    }
  }
  return out;
}
function uvjBranchV1(b){
  const role=b.binding.roles, q=role.subject,m=role.matter;
  const detail=node('details');detail.dataset.branchId=b.spec.id;detail.dataset.status=b.status;
  detail.append(node('summary',(b.spec.label||'Предмет')+' · H'+q.radical_house+'/H'+m.radical_house+' · '+uvjLabelV1(b.status)));
  detail.append(node('p','Сигніфікатори: '+uvjPlanetV1(q.planet)+' / '+uvjPlanetV1(m.planet)));
  for(const [label,c] of [['Суб’єкт',b.subject_condition],['Предмет',b.matter_condition]]){
    if(!c)continue;
    const table=c.table||{};
    const pos=Object.keys(table).filter(k=>table[k]===true&&!['detriment','fall'].includes(k));
    const neg=['detriment','fall'].filter(k=>table[k]===true);
    const unknown=Object.keys(table).filter(k=>table[k]===null);
    detail.append(node('p',label+': '+uvjPlanetV1(c.planet)+' · '+(c.sign||'')+' · H'+c.occupied_house+' · '+({DIRECT:'прямий рух',RETROGRADE:'ретроградний рух',ZERO_SPEED:'нульова швидкість'}[c.motion]||c.motion||'рух не встановлено')));
    if(c.table_source==='MATCHED_NATIVE_V6'){
      detail.append(node('p','Афетика: '+(pos.map(k=>uvjFactorsV1[k]||k).join(', ')||'немає активних позитивних факторів')+'; '+(neg.map(k=>uvjFactorsV1[k]).join(', ')||'немає активних негативних факторів')+(unknown.length?'; не оцінено: '+unknown.map(k=>uvjFactorsV1[k]||k).join(', '):'')));
    }else{
      const maj=c.major_condition||{},active=['domicile','exaltation','detriment','fall'].filter(k=>maj[k]===true);
      detail.append(node('p','Повна таблиця афетики для цієї системи недоступна. Нативні основні фактори: '+(active.map(k=>uvjFactorsV1[k]).join(', ')||'активних основних факторів не встановлено')+'.','neutral-note'));
    }
  }
  const geo=b.advisory?.geometry;
  if(geo?.status==='BOUNDED_NATIVE_CONTACT_SEARCH')detail.append(node('p','Обмежений пошук прямих контактів: '+(geo.direct||[]).length+' кандидат(ів). Це не повний доказ відсутності всіх аспектів.'));
  else if(geo)detail.append(node('p','Пошук контактів: '+(geo.status||'не встановлено')));
  if(b.reception)detail.append(node('p','Взаємна рецепція за обителлю: '+(b.reception.mutual_domicile===true?'так':b.reception.mutual_domicile===false?'ні':'не оцінено')));
  if(b.canonical)detail.append(node('p','Покриття: '+({COMPLETE_CONFIGURED_CONDITION:'нативні фактори оцінено',PARTIAL_CONTACT_SEARCH:'пошук контактів неповний',IMPLEMENTATION_LIMIT:'частина правил не реалізована'}[b.canonical.coverage]||b.canonical.coverage)+' · '+uvjLabelV1(b.canonical.status),'neutral-note'));
  if(b.manual_pair_contact_assessment)detail.append(node('p','Локальна контактна оцінка: '+uvjLabelV1(b.manual_pair_contact_assessment.status)+'; не є прийнятим подієвим судженням.'));
  return detail;
}
function uvjAuthorPanelV1(report,graph,panel){
  const names={ENGINE:'Традиційний Engine',LILLY:'Ліллі',FRAWLEY:'Фроулі'};
  const manual=report.manual_alternative_context;
  const rows=[];
  for(const sys of uvjSystemsV1){
    const models=manual?.systems?.[sys]||report.systems?.[sys]?.models||(sys==='REGIOMONTANUS'?report.models:null);
    if(!models)continue;
    const items=Object.entries(models).filter(([id,v])=>Object.hasOwn(names,id)&&v&&typeof v.status==='string');
    if(items.length)rows.push([sys,items]);
  }
  if(!rows.length)return false;
  panel.replaceChildren(node('h2','Альтернативні контекстні оцінки — Engine, Ліллі та Фроулі'));
  panel.append(node('p','Окремі традиційні моделі. Їхні статуси не замінюють і не підсумовуються із судженням MODERN_10.','neutral-note'));
  for(const [sys,items] of rows){
    const detail=node('details');detail.open=sys==='REGIOMONTANUS';detail.dataset.system=sys;
    detail.append(node('summary',uvjSystemNamesV1[sys]));
    for(const [id,v] of items){
      const p=node('p',names[id]+' — '+uvjLabelV1(v.manual_symbolic_status||v.status)+(Array.isArray(v.pair)?' · '+v.pair.map(uvjPlanetV1).join(' / '):''));p.dataset.model=id;p.dataset.status=v.manual_symbolic_status||v.status;detail.append(p);
      if(v.symbolic_outcome==='SYMBOLIC_TRADEOFFS')detail.append(node('p','Символічні переваги та обмеження; фактичний результат не оцінено.','neutral-note'));
      if(v.reason&&v.reason!=='ACTION_CONTEXT_AND_REAL_WORLD_FACTS_REQUIRED'){
        const more=node('details');more.append(node('summary','Підстава'),node('p',v.reason));detail.append(more);
      }
    }
    panel.append(detail);
  }
  return true;
}
export function renderUniversalRoleGraphV1(target,envelope){
  const a=envelope?.analysis,report=a?.doctrine_comparison?.contextual_judgment_v78;
  const modern=report?.modern_primary,raw=uvjGraphV1(modern),g=uvjCanonicalGraphV3(modern,raw,envelope.primary_result);
  if(!g)return false;
  // Validate the actual projected result when supplied. Never silently
  // substitute an old traditional status or conflicting new projection.
  const projected=envelope.primary_result;
  if(projected&&(projected.model!=='MODERN_10'||projected.status==='CALCULATION_ERROR'||
      projected.decision_scope!==uvjVersionV1||projected.universal_symbolic_status!==g.primary.synthesis.status||
      !uvjEqualV1(projected.universal_role_graph,raw)))return false;
  const s=g.primary.synthesis;
  const manual=manualSymbolicContactV1(modern);
  // Canonical audit status is still validated above. Display the calculated
  // symbolic judgment, not the unrelated event-authorization status.
  if(manual&&projected&&(!uvjEqualV1(projected.symbolic_judgment,manual)||projected.judgment_kind!=='MANUAL_SYMBOLIC_CONTACT'))return false;
  const status=manual?.status||s.status,caption=uvjLabelV1(status);
  if(s.intent==='ADVISABILITY'&&projected&&['SINGLE','JOINT_DECISION'].includes(s.mode)&&projected.advisability_status!==status)return false;
  let compare=target.querySelector('#horary-house-comparison-v70');
  if(!compare){compare=card('Порівняння систем домів — MODERN_10');compare.id='horary-house-comparison-v70';target.prepend(compare);}
  if(compare.dataset.universalGraph==='1')return true;
  const legacy=Array.from(compare.children);
  compare.replaceChildren(node('h2','Порівняння систем домів — MODERN_10'));
  compare.dataset.universalGraph='1';compare.dataset.status=status;
  compare.append(node('p','Regiomontanus — основне судження. Інші системи — порівняльні оцінки; не голосування.','neutral-note'));
  const present=uvjSystemsV1.filter(k=>g.systems[k]);
  compare.append(node('p','Розраховано систем: '+present.length+' із 3. '+(present.length===3?(present.every(k=>(manualSymbolicContactV1(modern,k)?.status||g.systems[k].synthesis.status)===status)?'Статуси узгоджені.':'Статуси різняться.'):'Невибрані або відсутні системи не оцінюються.'),'neutral-note'));
  for(const sys of present){
    const row=g.systems[sys],judgment=row.synthesis;
    const local=manualSymbolicContactV1(modern,sys),visibleStatus=local?.status||judgment.status;
    const d=node('details');d.open=sys==='REGIOMONTANUS';d.dataset.system=sys;d.dataset.status=visibleStatus;
    d.append(node('summary',uvjSystemNamesV1[sys]+' — '+uvjLabelV1(visibleStatus)));
    d.append(...uvjEvidenceV1(judgment,g),...manualSymbolicNotesV1(local));
    if(modern.canonical_evidence_v3)d.append(...uvjCanonicalComparisonV3(judgment,g));
    for(const spec of g.plan.branches)d.append(uvjBranchV1(row.branches[spec.id]));
    compare.append(d);
  }
  const traditional=a.house_system_comparison;
  if(Object.keys(traditional?.systems||{}).length){
    const old=node('details');old.append(node('summary','Традиційне подієве порівняння (окремо)'));
    old.append(...legacy);compare.append(old);
  }else if(traditional?.status==='NOT_EVALUATED'){
    compare.append(node('p','Старе традиційне подієве порівняння не застосовується до цього типу питання. Це не відсутність розрахунку MODERN_10.','neutral-note'));
  }
  // Existing manual author card is kept at its existing location and id.
  let author=target.querySelector('#horary-manual-alternatives-v1');
  const existing=Boolean(author);
  if(!author){author=card('Альтернативні контекстні оцінки');author.id='horary-native-author-comparison-v1';}
  if(uvjAuthorPanelV1(report,g,author)&&!existing)compare.append(author);
  const primary=target.querySelector('#horary-modern-primary');
  const engine=target.querySelector('#horary-universal-engine-judgment-v1');
  for(const panel of [primary,engine]){
    if(!panel)continue;
    const old=Array.from(panel.children).find(e=>e.tagName==='P');
    const p=node('p','MODERN_10: '+caption+'.','status-tag');p.dataset.status=status;
    if(old)old.replaceWith(p);else panel.querySelector('h2')?.after(p);
    panel.dataset.status=status;
    if(panel===engine){
      // A compound question retains the individual statuses in the main view.
      const concise=node('div',undefined,'horar-primary-branches-v1');
      if(g.plan.branches.length>1){
        for(const spec of g.plan.branches){
          const b=g.primary.branches[spec.id],r=b.binding.roles;
          concise.append(node('p',spec.label+': H'+r.subject.radical_house+' → H'+r.matter.radical_house+
            ' · '+b.binding.pair.map(uvjPlanetV1).join(' / ')+' · '+uvjLabelV1(b.status)));
        }
      }
      const current=g.plan.branches.find(b=>b.topic==='HOME_LAND');
      const destination=g.plan.branches.find(b=>b.topic==='RELOCATION_DESTINATION');
      if(current&&destination&&g.plan.branches.length===2&&s.intent==='COMPARISON'){
        const comparison=s.existing_policy_result;
        // g is the already validated canonical projection. Never substitute
        // a generic older synthesis, a count of factors, or another system.
        const preferred=modern.canonical_evidence_v3&&comparison?.status==='SYMBOLIC_PREFERENCE'?comparison.selected:null;
        const message=preferred===current.id?'За оціненими умовами символічно переважає теперішнє житло.':
          preferred===destination.id?'За оціненими умовами символічно переважає нове житло.':
          'Однозначної символічної переваги одного житла не встановлено.';
        concise.append(node('p',message,'neutral-note'));
        for(const spec of [current,destination]){
          const b=g.primary.branches[spec.id],v=b.matter_condition;
          const table=v.table||{};
          if(v.table_source!=='MATCHED_NATIVE_V6')continue;
          const positive=Object.keys(table).filter(k=>table[k]===true&&!['detriment','fall'].includes(k));
          const negative=['detriment','fall'].filter(k=>table[k]===true);
          concise.append(node('p',spec.label+': '+uvjPlanetV1(v.planet)+' · H'+v.occupied_house+
            ' · достоїнства: '+(positive.map(k=>uvjFactorsV1[k]||k).join(', ')||'немає')+
            ' · слабкості: '+(negative.map(k=>uvjFactorsV1[k]||k).join(', ')||'немає')+
            ' · '+({DIRECT:'прямий рух',RETROGRADE:'ретроградний рух',ZERO_SPEED:'нульова швидкість'}[v.motion]||v.motion)));
        }
        concise.append(node('p','Символічна оцінка не визначає фактичну вартість, зручність або наслідки переїзду.','hint'));
      }
      const evidence=node('details');evidence.append(node('summary','Підстави основного судження'));
      lazyDetailsV1(evidence,()=>[...uvjEvidenceV1(s,g),...manualSymbolicNotesV1(manual)]);
      p.after(concise,evidence);
    }else{
      const evidence=node('details');evidence.append(node('summary','Підстави основного судження'));
      lazyDetailsV1(evidence,()=>[...uvjEvidenceV1(s,g),...manualSymbolicNotesV1(manual)]);p.after(evidence);
    }
  }
  // Change only the legacy calculation-status caption, not raw audit data,
  // technical reports, the actual doctrine status, or previous archives.
  for(const p of target.querySelectorAll('p,span,div')){
    if(p.children.length===0&&p.textContent.trim().startsWith('Стан розрахунку:')){
      p.textContent='Стан розрахунку: MODERN_10 — '+caption+' ('+status+').';
      p.dataset.status=status;
    }
  }
  return true;
}

function renderAnalysisBeforeUniversalV1(target, envelope) {
  const a = envelope.analysis;
  const modernVocGate=horarModernVocGate(a);
  const techReportV1 = startTechnicalReport(target, envelope);
  const modern = a.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  target.replaceChildren(); target.hidden = false;
  const overview = card('Результат хорарного аналізу');
  overview.append(node('p', 'Карту розраховано; статус трактування окремо', 'eyebrow'), node('p', a.question, 'result-question'));
  overview.append(node('h3', 'Хорарна карта побудована на'), dataList(a.event));
  target.append(overview);
  // HORAR_COMBINED_VOC_OVERVIEW_V1
  if(modernVocGate.blocked){
    const stop=node('p',modernVocGate.warning,'help-warning');
    stop.setAttribute('role','alert');
    stop.setAttribute('data-consultation-blocked','MOON_VOID_OF_COURSE');
    stop.style.cssText='padding:12px;border:2px solid #b91c1c;border-radius:8px;font-weight:600;';
    overview.append(stop);
  }
  if (modern) {
    const primary = card('Основна модель MODERN_10');
    primary.id = 'horary-modern-primary';
    const labels = {YES:'Символічно підтримано',NO:'Несприятливі символічні свідчення',CONDITIONAL:'Умовно підтримано',CONFLICTING:'Суперечливі свідчення',INDETERMINATE:'Не визначено',SUPPORTING:'Сприятливі свідчення',OBSTRUCTIVE:'Несприятливі свідчення'};
    primary.append(node('p', labels[modern.judgment?.status] || modern.status || 'Не визначено', 'status-tag'));
    primary.append(node('p','Основний висновок не замінюється традиційним. Символічне трактування не є науково підтвердженим прогнозом.', 'neutral-note'));
    if (!modern.terminal_authority) primary.append(node('p','Повна доктринальна сертифікація відсутня.', 'neutral-note'));
    for (const [system, branches] of Object.entries(modern.systems || {})) {
      const details = node('details');
      details.append(node('summary',system+' · MODERN_10'));
      for (const [id, branch] of Object.entries(branches)) {
        details.append(node('h4',id+' · '+(branch.binding?.pair || []).join(' / ')),tree({role_context:branch.role_context,judgment:branch.judgment,contact_synthesis:branch.contact_synthesis,contact_timing:branch.contact_timing,symbolic_timing_context:branch.symbolic_timing_context}));
      }
      if (modern.synthesis?.[system]) details.append(tree(modern.synthesis[system]));
      primary.append(details);
    }
    target.append(primary);
  }
  const house = card('Визначення дому'); house.append(dataList(a.house_resolution)); target.append(house);
  renderModernDynamicEvidenceV22(target,a);
  renderFinanceV80R2(target,a);
  // Historical medical roles are rendered at the common render exit.
  // HORAR_THREE_HOUSE_FRONTEND_V1
  const comparison = a.house_system_comparison;
  if (comparison) {
    const panel = card(modern ? 'Традиційне порівняння систем домів (альтернативне)' : 'Порівняння систем домів');
    panel.id='horary-house-comparison-v70';
    const statusNames = {
      CONSISTENT: 'Висновки узгоджені',
      PARTIALLY_DIVERGENT: 'Є суттєві відмінності в домах або сигніфікаторах',
      FUNDAMENTALLY_DIVERGENT: 'Висновки систем різняться'
    };
    panel.append(node('p', modern ? 'Це альтернативний традиційний розрахунок, не висновок MODERN_10.' : 'Regiomontanus — основний хорарний висновок. Placidus і Whole Sign — порівняльні розрахунки.', 'neutral-note'));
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
  // HORAR_AUTHOR_TERMINAL_V63
  const manualAuthorsV1 = a.doctrine_comparison?.contextual_judgment_v78?.manual_alternative_context;
  horarManualAlternativesV1(target,manualAuthorsV1);
  const historical = a.doctrine_comparison?.author_integration_v55?.author_terminal_v63;
  if (historical && !manualAuthorsV1) {
    const panel = card('Окремі авторські судження');
    panel.id = 'horary-author-terminal-v63';
    panel.append(node('p', 'Історичні астрологічні моделі, не науково підтверджений прогноз. Не замінюють формальне судження Engine.', 'neutral-note'));
    for (const [key,label] of [['lilly','Вільям Ліллі'],['frawley','Джон Фроулі']]) {
      const row = historical.results?.[key];
      if (!row) continue;
      const detail = node('details');
      detail.append(node('summary',label+' — '+row.historical_judgment));
      detail.append(tree(row));
      panel.append(detail);
    }
    target.append(panel);
  }
  const interpretation = card('Хорарне трактування');
  if (modern) {
    interpretation.append(node('p', archivedScopedReadinessV1(modern)?.text || `Основне символічне судження MODERN_10: ${modern.judgment?.status || 'INDETERMINATE'}.`, 'neutral-note'));
  } else if (a.final_judgment && a.final_judgment.status) {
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
    // HORAR_CONTEXT_EVIDENCE_V14
    const contextReport = a.doctrine_comparison?.context_evidence;
    if (contextReport?.contexts?.length) {
      const labels={GENERIC_QUERY:'Загальний контур',LILLY:'Ліллі — окрема пара',
                    FRAWLEY:'Фроулі — похідний дім',FRAWLEY_H8:'Фроулі — додатковий радикальний H8'};
      const planets={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',
                     Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн'};
      const dignity={domicile:'обитель',exaltation:'екзальтація',triplicity:'трипліцитет',term:'терм',face:'фас'};
      doctrineCard.append(node('h3','Порівняння окремих контекстів'),
        node('p','Історична таблиця Ліллі: п’ять родин гідностей. Одна таблиця для всіх пар; це не окрема доктрина рецепцій Фроулі та не судження про подію.','neutral-note'),
        node('p','Секта: '+(contextReport.sect?.sect==='NIGHT'?'нічна':contextReport.sect?.sect==='DAY'?'денна':'не визначено'),'hint'));
      for(const context of contextReport.contexts){
        const section=node('section',undefined,'doctrine-engine-result');
        const planet=p=>planets[p]||p||'—';
        section.append(node('h4',labels[context.context_id]||context.context_id),
          node('p',planet(context.subject_planet)+' (H'+context.subject_house+') — '+planet(context.event_planet)+' (H'+context.event_house+')'),
          node('p','Загальна перфекція цієї пари: '+(context.perfection_status||'не оцінено')),
          node('p','Прямий механізм: '+(context.direct_status||'не оцінено')));
        for(const row of context.reception?.directions||[]){
          section.append(node('p',planet(row.receiver)+' приймає '+planet(row.received)+': '+
             (row.reception_types?.length?row.reception_types.map(f=>dignity[f]||f).join(', '):'немає серед оцінених гідностей')));
        }
        section.append(node('p','Повнота рецепцій: '+(context.reception?.status||'не оцінено'),'hint'));
        const details=node('details');
        details.append(node('summary','Аспект, механізми та докази'),tree(context));
        section.append(details);doctrineCard.append(section);
      }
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
    const voc = card('Місяць без курсу — традиційний розрахунок (довідково)');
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
  const chart = card('Астрономічні дані карти');
  chart.append(dataList(
      Object.fromEntries(
        ['jd_ut', 'asc', 'mc']
          .filter(k => k in a.chart)
          .map(k => [k, a.chart[k]])
      )
    ));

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
  const capabilities = card(modern ? 'Можливості традиційного двигуна (альтернативні)' : 'Можливості Horar Engine');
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
    const judgment = card(modern ? 'Попереднє традиційне судження' : 'Детерміноване судження');
    judgment.append(node('span', a.final_judgment.status, 'status-tag'));
    judgment.append(node('p', `Пропозиція: ${scalar(a.final_judgment.proposition_type)}`));
    judgment.append(node('p', `Результат: ${scalar(a.final_judgment.outcome_status)}`));
    const judgmentDetails = node('details');
    judgmentDetails.append(node('summary', 'Структуровані підстави'), tree(a.final_judgment));
    judgment.append(judgmentDetails);
    capabilities.append(judgment);
  }
  const explanation = card('Відповідь на питання');
  explanation.id='horary-answer-main-v1';
  if(modernVocGate.status==='UNKNOWN'){
    const warning=node('p',modernVocGate.warning,'neutral-note');
    warning.setAttribute('role','status');explanation.append(warning);
  }
  explanation.append(node('p',a.question,'result-question'));
  explanation.append(node('p', a.question, 'result-question'), node('p', 'AI аналізує розраховані дані. Астрологічне трактування не є науково підтвердженим прогнозом.', 'neutral-note'));
  const explanationOutput = node('div', undefined, 'horary-ai-explanation');
  if (a.doctrine_status === 'UNRESOLVED' || a.doctrine_status === 'ERROR' || !a.final_judgment) {
    const reason = a.perfection_summary?.reason;
    explanation.append(node('p', 'Стан розрахунку: ' + (a.doctrine_status || 'без остаточного судження')
      + (reason ? ' · ' + reason : ''), 'neutral-note'));
  }
  const explainButton = node('button', !a.final_judgment ? 'Сформувати експертне трактування' : 'Пояснити результат за даними Horar Engine');
    explainButton.type = 'button';
    explainButton.addEventListener('click', async (event) => {
      if(modernVocGate.blocked)return;
      if(event.isTrusted)horaryExplanationCache.delete(envelope.analysis_sha256);
      explainButton.disabled = true;
      explainButton.textContent = 'Готуємо пояснення…';
      try {
        const hash = envelope.analysis_sha256;
        let pending = horaryExplanationCache.get(hash);
        if (!pending) {
          pending = (async () => {
            const response = await fetchForReport(techReportV1, 'explanation', `/api/horary/analyses/${encodeURIComponent(hash)}/explanation`, {
              method: 'POST', headers: {'Accept': 'application/json','Content-Type':'application/json','X-Horary-Request':'1'}, credentials: 'same-origin', body:'{}',
            });
            const body = await response.json();
            if (!response.ok) throw Object.assign(new Error(body.message || body.code || 'AI explanation failed'), {code:body.code,status:response.status});
            if (!body.explanation) throw new Error('Відсутній блок пояснення');
            return body;
          })();
          horaryExplanationCache.set(hash,pending);
          pending.catch(()=>{if(horaryExplanationCache.get(hash)===pending)horaryExplanationCache.delete(hash);});
        }
        const body = await pending;
        // HORAR_CHART_GROUNDING_V1
        const interpretation = body.chart_interpretation || {};
        const mode = interpretation.mode;
        const ex = body.explanation || {};
        // HORAR_CLAIM_RECOVERY_V2
        // HORAR_WAR_END_DIAGNOSTIC_V232
        const scopedAdvisory = ['AI_ADVISORY_REFERENCES','DETERMINISTIC_ADVISORY'].includes(mode);
        const expert = mode === 'EVIDENCE_BASED_EXPERT_INTERPRETATION' || scopedAdvisory;
        const localTrial = body.provider_quality_status === 'UNQUALIFIED_TRIAL';
        const source = mode === 'HYBRID_V3_SELECTED_FACTS'
          ? 'HYBRID V3 (тест): локальна модель вибрала докази; судження, строк і текст підсумку сформовані Engine. Якість моделі не сертифіковано.'
          : mode === 'AI_ADVISORY_REFERENCES'
          ? 'AI обрав акценти основної пари; трактування сформовано сервером із розрахованих факторів. Не є вільним AI-судженням.'
          : mode === 'DETERMINISTIC_ADVISORY'
          ? 'Предметний розбір сформовано сервером; перевірене AI-трактування не отримано або AI недоступний.'
          : expert && localTrial
          ? 'HYBRID V3 (тест): локальне експертне трактування пройшло автоматичні перевірки, але семантична якість моделі ще не сертифікована.'
          : expert
          ? 'Експертне астрологічне трактування AI за даними карти. Не є сертифікованим судженням Ліллі, Фроулі або Engine.'
          : mode === 'PROVIDER_UNAVAILABLE'
          ? 'AI-трактування недоступне. Нижче наведено розрахункові дані Engine.'
          : mode === 'INSUFFICIENT_EVIDENCE'
          ? 'Обґрунтоване експертне трактування не отримано. Нижче наведено доступні розрахункові дані.'
          : mode === 'AI_DIAGNOSTIC_REFERENCES'
          ? 'DeepSeek обрав діагностичні докази; текст сформовано Engine. Судження про завершення і строк відсутні.'
          : mode === 'AI_VALIDATED_SECTIONS'
          ? 'DeepSeek: перевірені частини трактування. Суперечливі фрагменти вилучено; статус і строк — із Engine.'
          : mode === 'AI_SELECTED_FACTS'
          ? 'DeepSeek визначив важливі факти; пояснення сформовано сервером із даних карти.'
          : body.validation_status === 'SAFE_FALLBACK'
            ? 'Пояснення за розрахованими даними Engine. Вільне AI-трактування не пройшло перевірку або недоступне.'
            : 'AI-трактування за збереженою картою; пройшло перевірку grounding.';
        const userResult=body.user_result||{};
        const content=[node('p',source,'neutral-note'),node('h3',expert?'Експертне трактування':'Висновок'),node('p',expert?(ex.summary||'—'):(userResult.answer_summary||ex.summary||'—'))];
        if(expert && userResult.answer_summary)content.push(node('h3','Окремий результат Engine'),node('p',userResult.answer_summary));
        if(!expert && ex.summary && ex.summary!==userResult.answer_summary)content.push(node('h3','Пояснення карти'),node('p',ex.summary));
        if(userResult.timing?.requested && (userResult.timing.deadline_text||userResult.timing.human_range)){
          content.push(node('h3','Розрахований строк'),node('p',userResult.timing.deadline_text||userResult.timing.human_range));
        }
        for (const [title,value] of [
          ['Обґрунтування судження',ex.judgment_explanation],
          ['Сигніфікатори',ex.significators_explanation],
          ['Рецепції',ex.reception_explanation],
          ['Місяць',ex.moon_explanation],
          ['Механізми',ex.mechanism_explanation],
          ['Перфекція',ex.perfection_explanation],
          ['Перешкоди',ex.blockers_explanation],
          ['Строк',ex.timing_explanation],
          ['Трактування',ex.practical_interpretation],
          ['Межі висновку',ex.confidence_note],
        ]) if(typeof value==='string' && value.trim() && (title!=='Строк'||userResult.timing?.requested) && !content.some(x=>x.textContent.trim()===value.trim()))content.push(node('h3',title),node('p',value));
        for(const [title,values] of [['Підтримувальні фактори',ex.supporting_factors],['Уточнювальні фактори',ex.qualifying_factors],['Обструктивні фактори',ex.blocking_factors],['Обмеження',ex.limitations]]){
          if(!Array.isArray(values)||!values.length)continue;
          const list=node('ul');for(const v of [...new Set(values)]){if(!content.some(x=>x.textContent.trim()===String(v).trim()||[...x.querySelectorAll('li')].some(y=>y.textContent.trim()===String(v).trim())))list.append(node('li',v));}if(list.children.length)content.push(node('h3',title),list);
        }
        // HORAR_EVENT_INTERPRETATION_V22: substantive sections before diagnostics.
        const v22=interpretation.event_interpretation_v22;
        if(Array.isArray(v22?.sections)&&v22.sections.length){
          const section=node('section',undefined,'hp-item');
          section.append(node('h3','Предметна інтерпретація'),
            node('p','AI вибрав акценти: '+v22.ai_selected_count+' / '+v22.expected_count+'. Текст сформовано з перевірених фактів Engine.','hint'));
          const labels={LILLY:'Ліллі',FRAWLEY:'Фроулі',COMPARISON:'Порівняння доктрин',TIMING:'Строк'};
          for(const row of v22.sections){
            section.append(node('h4',labels[row.section_id]||row.section_id),node('p',row.text),
              node('p',row.source==='AI_SELECTED_ENGINE_RENDERED'?'AI-акцент · перевірені факти Engine':'Engine · без підтвердженого AI-акценту','hint'));
          }
          content.push(section);
        }
        // HORAR_EVENT_DOCTRINE_V20: separate the historical report and event result.
        const eventDoctrine=interpretation.event_specific_doctrine;
        if(eventDoctrine){
          const section=node('section',undefined,'hp-item');
          section.append(node('h3','Предметний аналіз Engine'),node('p',scalar(eventDoctrine.summary)));
          // HORAR_SOURCE_RESEARCH_V23: show checked source scope and reproducibility.
          const research=eventDoctrine.source_research_v23;
          if(research){
            const d=node('details');
            d.append(node('summary','Джерела та незалежна перевірка контекстів'));
            for(const rule of research.rules||[]){
              d.append(node('p',rule.system+' · '+rule.finding));
              const link=node('a',rule.section||'Джерело');link.href=rule.source;link.target='_blank';link.rel='noopener noreferrer';d.append(link);
            }
            d.append(tree({independence:research.independence,alternatives:research.alternative_review,
              conflict:research.conflict_review,timing:research.timing_research}));
            section.append(d);
          }
          // HORAR_FRAWLEY_DIAGNOSTIC_V24: keep source-scoped results distinct.
          const f24=eventDoctrine.frawley_diagnostic_v24;
          if(f24){
            const d=node('details');
            d.append(node('summary','Фроулі V24 — окремі рецепції та контакти'),
              node('p','Історична діагностика, не судження або строк. Спільні ефемериди й числова таблиця; окремий алгоритм.','hint'));
            d.append(tree(f24));section.append(d);
          }
          // HORAR_ALTERNATIVE_RESEARCH_V25
          const v25=eventDoctrine.alternative_research_v25;
          if(v25&&v25.status!=='SPECIAL_SOURCE_SCOPE_NOT_APPLICABLE'){
            const d=node('details');
            d.append(node('summary','Фроулі V25 — перевірка альтернативних сигніфікаторів'),
                node('p','Історичні кандидати; без автоматичного вибору чи строку.','hint'),tree(v25));
            section.append(d);
          }
          // HORAR_INTEGRATION_V26_V29
          const v26=eventDoctrine.conflict_doctrine_v26;
          if(v26){
            const d=node('details');
            d.append(node('summary','V26 — окремі предметні докази конфлікту'),
              node('p','Історичні методи. Контакт сторін не підтверджує початок або завершення війни.','hint'),tree(v26));
            section.append(d);
          }
          for(const rule of eventDoctrine.rules||[]){
            section.append(node('h4',rule.system==='LILLY'?'Ліллі':'Фроулі'),node('p',scalar(rule.finding)));
            const link=node('a','Першоджерело');link.href=rule.source;link.target='_blank';link.rel='noopener noreferrer';
            section.append(link);
          }
          if(eventDoctrine.party_context){
            const d=node('details');d.append(node('summary','Окремий розрахунок сторін'),tree(eventDoctrine.party_context));section.append(d);
          }
          for(const check of eventDoctrine.frawley_contact_research||[]){
            const d=node('details');d.append(node('summary',check.context_id+' — астрономічна діагностика, не строк події'),tree(check));section.append(d);
          }
          for(const w of eventDoctrine.engine_symbolic_windows||[]){
            section.append(node('p','Символічне вікно Engine (не фактичний прогноз): '+scalar(w.start)+' — '+scalar(w.end)));
          }
          content.push(section);
        }
        // HORAR_CONTEXT_UI_V17: show every context independently of selected AI facts.
        const contextPanel=interpretation.context_explanations;
        if(Array.isArray(contextPanel?.contexts)&&contextPanel.contexts.length){
          const section=node('section');
          section.append(node('h3','Окремі розрахункові контексти'),
            node('p','Історична таблиця гідностей Ліллі застосована як спільна діагностика, не як окрема доктрина рецепцій Фроулі. Це не прогноз події.','hint'));
          const coverage=contextPanel.ai_coverage;
          if(coverage) section.append(node('p','Структуровані AI-дані: '+coverage.validated_context_ids.length+' / '+coverage.expected_context_ids.length,'hint'));
          const focusLabels={RECEPTION:'Рецепції',GEOMETRY:'Геометрія аспектів',MECHANISMS:'Механізми'};
          for(const row of contextPanel.contexts){
            const block=node('section',undefined,'hp-item');
            block.append(node('h3',row.label||row.context_id),
              node('p','H'+scalar(row.subject_house)+' · '+scalar(row.subject_planet)+' / H'+scalar(row.event_house)+' · '+scalar(row.event_planet)),
              node('p',row.ai_status==='AI_VALIDATED_STRUCTURED'?'AI-структура перевірена. Акцент: '+(focusLabels[row.ai_focus]||'—'):'Дані Engine: без підтвердженої AI-структури.','hint'));
            for(const direction of row.directions||[]){
              block.append(node('h4',scalar(direction.receiver)+' приймає '+scalar(direction.received)));
              const list=node('ul');
              for(const family of direction.families||[]) list.append(node('li',family.label+': '+family.text));
              block.append(list);
              if(direction.negative_dignities?.length) block.append(node('p','Негативні гідності: '+direction.negative_dignities.join(', ')));
            }
            block.append(node('p','Прямий механізм: '+scalar(row.direct_status)),
              node('p','Загальний статус механізмів: '+scalar(row.perfection_status)));
            for(const route of row.translations||[])block.append(node('p','Трансляція · '+scalar(route.planet)+': '+scalar(route.status)));
            for(const route of row.collections||[])block.append(node('p','Колекція · '+scalar(route.planet)+': '+scalar(route.status)));
            const details=node('details');
            details.append(node('summary','Геометрія, рух і джерело'),tree({aspect_geometry:row.aspect_geometry,aspect_motion:row.aspect_motion,
              reception_policy:row.reception_policy,source:row.source,fact_id:row.fact_id}));
            block.append(details,node('p',row.explanation,'hint'));
            section.append(block);
          }
          content.push(section);
        }
        if(Array.isArray(interpretation.items)&&interpretation.items.length){
          const facts=node('details');
          facts.append(node('summary','Розрахункові параметри карти (деталі)'));
          const seenV18=new Set();
          for(const fact of interpretation.items){
            const identity=JSON.stringify([fact.label,fact.value]);if(seenV18.has(identity))continue;seenV18.add(identity);
            const block=node('div',undefined,'hp-item');
            const tone=fact.priority==='negative'?'negative':fact.priority==='primary'?'quesited':fact.priority==='support'?'support':'neutral';
            block.append(node('span',fact.label,'hp-tag hp-'+tone),node('strong',typeof fact.value==='object'?JSON.stringify(fact.value):fact.value),node('p',fact.meaning,'hint'));
            if(fact.authority==='diagnostic')block.append(node('p','Довідковий показник, не доказ судження.','hint'));
            facts.append(block);
          }
          content.push(facts);
        }
        if(userResult.technical_details){
          const technical=node('details');
          technical.append(node('summary','Структуровані дані висновку'),tree(userResult.technical_details));
          content.push(technical);
        }
        if(mode==='AI_VALIDATED_SECTIONS' && interpretation.rejected_sections?.length){
          const names={summary:'Пояснення карти',judgment_explanation:'Судження',significators_explanation:'Сигніфікатори',reception_explanation:'Рецепції',moon_explanation:'Місяць',mechanism_explanation:'Механізми',perfection_explanation:'Перфекція',timing_explanation:'Строк',practical_interpretation:'Трактування',confidence_note:'Межі висновку'};
          const d=node('details');
          d.append(node('summary','Фрагменти, що не пройшли перевірку'),node('p',interpretation.rejected_sections.map(x=>names[x]||x).join(', '),'hint'));
          content.push(d);
        }
        if(body.fallback_reason)content.push(node('p','Причина резервного режиму: '+body.fallback_reason,'hint'));
        explanationOutput.replaceChildren(...content);
        const cv=interpretation.ai_coverage_v32;
        if(cv){
          const d=node('details');
          d.append(node('summary','V32 — валідація AI-тексту'),
            node('p',cv.full_prose_validated?'Повна валідація тексту':cv.diagnostic_references_only?'Валідовані діагностичні посилання, не AI-текст':cv.mode==='AI_VALIDATED_SECTIONS'?'Часткова валідація тексту':'Текст не підтверджено як повністю валідований','neutral-note'),tree(cv));
          explanationOutput.append(d);
        }
        const v36=interpretation.engine_evidence_v36;
        if(Array.isArray(v36)&&v36.length){
          const d=node('details');
          d.append(node('summary','V36 — окремі факти Engine'),
            node('p','Сформовано Engine, не відновлений або валідований AI-текст.','neutral-note'));
          for(const row of v36)d.append(node('p',row.text),node('code',row.source));
          explanationOutput.append(d);
        }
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
  // HORAR_CHRONOLOGY_V30_V32
  const chronology=a.doctrine_comparison?.frawley_chronology_v30;
  if(chronology){
    const block=card('Фроулі V30 — хронологія аспектів');
    block.append(node('p','Минулі, майбутні та повторні точні контакти. Це історична геометрія, не прогноз події.','neutral-note'));
    for(const c of chronology.contexts||[]){
      const d=node('details');
      d.append(node('summary',c.context_id+' — '+c.topology.pair.join(' / ')),tree(c));
      block.append(d);
    }
    const meta=node('details');
    meta.append(node('summary','Статус та межі пошуку'),tree(Object.fromEntries(Object.entries(chronology).filter(([k])=>k!=='contexts'))));
    block.append(meta);capabilities.append(block);
  }
  const gate=a.doctrine_comparison?.timing_gate_v31;
  if(gate){
    const block=card('V31 — допуск символічного таймінгу');
    block.append(node('p','Причина: '+String(gate.admission_reason||'UNAVAILABLE'),'neutral-note'),tree(gate));
    capabilities.append(block);
  }
  // HORAR_ROUTE_AUTHORITY_V37
  const v33=a.doctrine_comparison?.timing_admission_v33;
  if(v33){
    const block=card('V33 — причини допуску або блокування строку');
    block.append(node('p',v33.blocking_reasons?.join(', ')||'Немає додаткових блокувань у цьому звіті.','neutral-note'),tree(v33));
    capabilities.append(block);
  }
  const v34=a.doctrine_comparison?.author_timing_v34;
  if(v34){
    const block=card('V34 — авторські часові докази');
    block.append(node('p','Історичні шкали та прийняті рішення. Не календарний прогноз.','neutral-note'),tree(v34));
    capabilities.append(block);
  }
  // HORAR_WAR_SETTLEMENT_V38
  const settlement=a.doctrine_comparison?.event_specific_doctrine?.war_settlement_v38;
  if(settlement){
    const block=card('V38 — окреме судження щодо врегулювання конфлікту');
    const titles={RECONCILIATION_ATTEMPT:'Спроба примирення',MEDIATED_AGREEMENT:'Посередництво',
      NEGOTIATED_SETTLEMENT:'Переговорне врегулювання',CEASEFIRE:'Перемир’я',
      PEACE_AGREEMENT:'Мирна угода',DURABLE_TERMINATION:'Тривале завершення'};
    block.append(node('p','Історичні свідчення за джерелами; не підтверджений прогноз.','neutral-note'));
    for(const x of settlement.subevents||[]){
      const d=node('details');
      d.append(node('summary',(titles[x.id]||x.id)+' — '+x.status),tree(x));block.append(d);
    }
    block.append(node('p','Остаточне завершення: не визначено. Календарний строк не допущено.','neutral-note'));
    const d=node('details');
    d.append(node('summary','Ліллі, Фроулі, Бонатті, H4, джерела та межі'),tree(settlement));block.append(d);
    capabilities.append(block);
  }
  const v27=a.doctrine_comparison?.symbolic_timing_research_v27;
  if(v27){
    const block=card('Символічний таймінг — історичні методи');
    block.append(node('p',v27.text,'neutral-note'));
    const details=node('details');
    details.append(node('summary','V27 — правила й прийнятий контекст'),tree(v27));
    block.append(details);capabilities.append(block);
  }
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
  const raw = node('details'); raw.append(node('summary', 'JSON аналізу · формат відображення'));
  lazyDetailsV1(raw,()=>[node('pre', JSON.stringify(a, null, 2))]);
  details.append(raw); technical.append(details); target.append(technical);
  // Comparison and traditional model panels stay outside the main answer.
  // They are consolidated into the closed evidence archive below.

  // HORAR_JUDGMENT_READINESS_V72. This is a separate read-only archive
  // diagnostic, not another astronomical calculation or paid AI request.
  const readiness72=card('Готовність судження / ручна перевірка');
  readiness72.id='horary-judgment-readiness-v72';
  const state72=node('p','Перевіряється покриття правил…','neutral-note');
  readiness72.append(state72);
  target.append(readiness72);
  fetch('/api/horary/analyses/'+encodeURIComponent(envelope.analysis_sha256)+'/judgment-readiness')
    .then(async r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json();})
    .then(v=>{
      if(v.analysis_sha256!==envelope.analysis_sha256)throw Error('Невідповідність карти');
      const labels={
        CALCULATION_OR_DATA_ERROR:'Помилка розрахунку або неповні дані',
        INPUT_OR_BINDING_REQUIRED:'Потрібно перевірити вихідний контекст і прив’язку ролей',
        IMPLEMENTATION_LIMIT:'Обмеження реалізованих правил програми',
        CONFLICTING_CERTIFIED_EVIDENCE:'Конфлікт підтверджених свідчень',
        RESULT_WITHIN_IMPLEMENTED_POLICY:'Судження отримано в межах реалізованих правил',
        UNRESOLVED_WITH_PARTIAL_COVERAGE:'Результат не встановлено; повноту правил не підтверджено'
      };
      state72.textContent=labels[v.readiness]||'Статус невідомий — ручна перевірка';
      const archivedScopeV1=archivedScopedReadinessV1(envelope.analysis?.doctrine_comparison?.contextual_judgment_v78?.modern_primary);
      if(archivedScopeV1&&v.primary_result?.model==='MODERN_10'&&v.readiness!=='CALCULATION_OR_DATA_ERROR'){
        state72.textContent=archivedScopeV1.headline;
        readiness72.append(node('p',archivedScopeV1.text));
      }else{
        readiness72.append(node('p',(v.primary_result?.model==='MODERN_10'?'Основне символічне судження MODERN_10: ':'Формальне судження: ')+(v.canonical_status||'відсутнє')));
      }
      readiness72.append(node('p',v.manual_review_required?
        'Потрібна ручна перевірка астрологом. Невизначеність програми не означає відповідь «ні».':
        'Результат у межах реалізованих правил; це не науково підтверджений прогноз.','neutral-note'));
      if(v.implementation_gaps?.length){
        const d=node('details');d.append(node('summary','Обмеження коду'));lazyDetailsV1(d,()=>[tree(v.implementation_gaps)]);readiness72.append(d);
      }
      if(v.input_gaps?.length){
        const d=node('details');d.append(node('summary','Невирішені вихідні дані'));lazyDetailsV1(d,()=>[tree(v.input_gaps)]);readiness72.append(d);
      }

      // HORAR_UNIVERSAL_SYMBOLIC_V73: deterministic source-specific reading.
      // No new AI call, canonical overwrite or re-created chart.
      const reportModernV2=envelope.analysis?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
      const reportCaptionV2=primaryReportCaptionV2(reportModernV2,v.universal_symbolic_v73);
      const symbolic73=card(reportCaptionV2?.title||'Символічна оцінка за Ліллі та Фроулі');
      symbolic73.id='horary-universal-symbolic-v73';
      const results73=node('div');
      function draw73(result){
        results73.replaceChildren();
        const caption=primaryReportCaptionV2(reportModernV2,result);
        results73.append(node('p','Статус: '+(caption?.status||result?.status||'недоступно'),'neutral-note'));
        if(caption){
          if(caption.reason)results73.append(node('p',caption.reason,'neutral-note'));
        }else if(result?.reason)results73.append(node('p',result.reason,'neutral-note'));
        appendReadinessSectionsV1(results73,result?.sections||[]);
      }
      draw73(v.universal_symbolic_v73);
      symbolic73.append(results73);
      if(v.universal_symbolic_v73?.intent==='COMPARISON'){
        const controls=node('div');
        const selects=[];
        for(const label of ['Альтернатива A','Альтернатива B']){
          const wrap=node('label',label+' ');
          const select=node('select');
          select.append(new Option('Оберіть дім',''));
          for(let h=1;h<=12;h++)select.append(new Option('H'+h,String(h)));
          wrap.append(select);controls.append(wrap);selects.push(select);
        }
        const compare=node('button','Порівняти явно вибрані доми');compare.type='button';
        compare.addEventListener('click',async()=>{
          const [a,b]=selects.map(x=>Number(x.value));
          if(!a||!b||a===b){compare.textContent='Оберіть два різні доми';return;}
          compare.disabled=true;
          try{
            const r=await fetch('/api/horary/analyses/'+encodeURIComponent(envelope.analysis_sha256)+
              '/judgment-readiness?option_a='+a+'&option_b='+b);
            if(!r.ok)throw Error('HTTP '+r.status);
            const data=await r.json();
            if(data.analysis_sha256!==envelope.analysis_sha256)throw Error('Невідповідність карти');
            draw73(data.universal_symbolic_v73);
            compare.textContent='Порівняти явно вибрані доми';
          }catch(e){compare.textContent='Помилка: '+e.message;}
          finally{compare.disabled=false;}
        });
        controls.append(compare);symbolic73.append(controls);
      }
      readiness72.append(symbolic73);
      const d=node('details');d.append(node('summary','Свідчення, маршрути й обмеження для ручної перевірки'));
      lazyDetailsV1(d,()=>[tree(v)]);readiness72.append(d);
      const copy=node('button','Копіювати пакет перевірки');copy.type='button';
      copy.addEventListener('click',async()=>{
        try{await navigator.clipboard.writeText(JSON.stringify(v,null,2));copy.textContent='Пакет скопійовано';}
        catch{copy.textContent='Копіювання недоступне — відкрийте свідчення';}
      });readiness72.append(copy);
    }).catch(e=>{state72.textContent='Готовність судження не перевірено: '+String(e.message)+'. Не видавати результат за повністю перевірений.';});
  target.prepend(explanation);
  // HORAR_EXPERT_SYNTHESIS_V20_V21
  const questionsV21=[...explanation.querySelectorAll('.result-question')];
  const seenQuestionsV21=new Set();
  for(const q of questionsV21){const text=q.textContent.trim();if(seenQuestionsV21.has(text))q.remove();else seenQuestionsV21.add(text);}

  // HORAR_CLEAN_RESULT_V18
  const evidenceArchive=node('details');evidenceArchive.className='horar-result-evidence-v18';
  evidenceArchive.append(node('summary','Детальні розрахунки, порівняння та технічні дані'));
  for(const child of [...target.children])if(child!==explanation)evidenceArchive.append(child);
  target.append(evidenceArchive);

  // HORAR_RESULT_PIPELINE_V1: show the immutable result in the single chart panel.
  if (document.getElementById('horary-live-panel')) {
    document.dispatchEvent(new CustomEvent('horary:show-result-chart',{detail:a}));
  }
  // Start the existing grounded explanation pipeline after the result is in DOM.
  // A repeated render of the same snapshot reuses its in-flight or completed body.

  if(modernVocGate.blocked){
    const warning=node('p',modernVocGate.warning,'help-warning');
    warning.setAttribute('role','alert');
    warning.style.cssText='padding:12px;border:2px solid #b91c1c;border-radius:8px;font-weight:600;';
    explanation.replaceChildren(node('h3','Місяць без курсу — STOP'),node('p',a.question,'result-question'),warning);
    explanation.setAttribute('data-consultation-blocked','MOON_VOID_OF_COURSE');
    horarVocClientPanelV1(explanation,envelope);
    if(!explanation.isConnected)target.append(explanation);
    return;
  }
  // HORAR_EXPERT_INTERPRETATION_V22
  const expertV22=node('section');
  expertV22.append(node('h3','Експертне трактування карти'));
  const engineV22=card(modern ? 'Символічне судження MODERN_10' : 'Формальне судження Engine');
  engineV22.id='horary-universal-engine-judgment-v1';
  const manualV22=manualSymbolicContactV1(modern);
  const statusV22=modern ? (manualV22?.status||modern.judgment?.status) : a.final_judgment?.status;
  const labelsV22={YES:'Так',NO:'Ні',INDETERMINATE:'Не визначено',NOT_EVALUABLE:'Не оцінено',CONDITIONAL:'Умовно',MIXED:'Змішано'};
  engineV22.append(node('p',archivedScopedReadinessV1(modern)?.text||labelsV22[statusV22]||statusV22||'Судження відсутнє'));
  const bodyV22=node('div');
  const buttonV22=node('button','Згенерувати експертне трактування');buttonV22.type='button';
  expertV22.append(buttonV22,bodyV22);
  const oldV22=node('details');oldV22.id='horary-legacy-explanation-v1';
  oldV22.append(node('summary',modern ? 'Технічне пояснення попереднього традиційного Engine' : 'Технічне AI-пояснення Engine'),explainButton,explanationOutput);
  explanation.append(engineV22,expertV22,oldV22);
  // HORAR_EXPERT_ARCHIVE_PERSISTENCE_V1
  const loadExpertArchiveV1=async(restore=false)=>{
    if(buttonV22.disabled)return;
    const previousNodes=[...bodyV22.childNodes];
    let generationNotice='';

    buttonV22.disabled=true;bodyV22.replaceChildren(node('p','Аналізуємо свідчення карти…'));
    try{
      const response=await fetchForReport(techReportV1, 'expert_interpretation', '/api/horary/analyses/'+encodeURIComponent(envelope.analysis_sha256)+'/expert-interpretation',{
        method:restore?'GET':'POST',headers:{'Accept':'application/json','Content-Type':'application/json','X-Horary-Request':'1'},credentials:'same-origin',body:restore?undefined:'{}'});
      const data=await response.json();
      if(!response.ok||data.analysis_sha256!==envelope.analysis_sha256)throw Error(data.message||'Не вдалося завантажити трактування');
      const v=data.expert_interpretation;
      if(restore&&!v){bodyV22.replaceChildren(...previousNodes);return;}
      if(data.generation_attempt?.status==='REJECTED_PREVIOUS_RETAINED')
        generationNotice='Нова генерація не пройшла перевірку. Показано останнє збережене трактування.';

      bodyV22.replaceChildren();if(generationNotice)bodyV22.append(node('p',generationNotice,'neutral-note'));
      if(!v?.sections?.length){bodyV22.append(node('p','Експертне трактування не отримано. '+(v?.reason||'Недостатньо перевірених даних.'),'neutral-note'));if(v?.diagnostic){const d=node('details');d.append(node('summary','Причина відхилення'),node('p',v.diagnostic));bodyV22.append(d);}return;}
      if(v.mode==='SERVER_GROUNDED_CLIENT_SUMMARY'){horarServerSummaryV2(bodyV22,v);return;}
      if(v.mode==='AI_VALIDATED_SELECTION'){
        if(v.prose_contract!=='V78_ARCHIVE_CLAUSE_NARRATION'||!v.sections.some(s=>s.authority==='AI_VALIDATED_ARCHIVE_CLAUSE_SELECTION'))throw Error('Непідтримуваний формат добору свідчень');
        bodyV22.append(node('p','AI відібрав підтверджені свідчення з архіву. Це не вільне експертне трактування.','neutral-note'));
      }else if(v.mode!=='AI_VALIDATED_PROSE'){
        if(!['REJECTED','UNAVAILABLE'].includes(v.mode)||v.section_authority!=='ARCHIVE_GROUNDED_SERVER'||!v.sections.every(s=>s.authority==='ARCHIVE_GROUNDED_SERVER'))throw Error('Непідтримуваний формат експертного трактування');
        bodyV22.append(node('p','AI-трактування не підтверджено. Нижче — окремі перевірені серверні свідчення, не відповідь AI.','neutral-note'));
        if(v.reason)bodyV22.append(node('p',v.reason,'neutral-note'));
        if(v.diagnostic){const d=node('details');d.append(node('summary','Причина відхилення'),node('p',v.diagnostic));bodyV22.append(d);}
      }
      for(const section of v.sections){
        if(section.title)bodyV22.append(node('h4',section.title));
        for(const paragraph of section.paragraphs)bodyV22.append(node('p',paragraph.text));
      }
    }catch(error){bodyV22.replaceChildren(...previousNodes);bodyV22.append(node('p',error.message,'hint'));}
    finally{buttonV22.disabled=false;buttonV22.textContent='Згенерувати експертне трактування ще раз';}
  };
  buttonV22.addEventListener('click',()=>loadExpertArchiveV1(false));
  // HORAR_ARCHIVE_REPAIR_V2
  buttonV22.dataset.horarArchiveExpertV2='1';
  const restoredArchiveV2=Promise.resolve().then(()=>{if(buttonV22.isConnected)return loadExpertArchiveV1(true);});
  buttonV22.horarGenerateArchiveV2=async()=>{
    await restoredArchiveV2;
    if(buttonV22.isConnected&&!buttonV22.disabled)return loadExpertArchiveV1(false);
  };

}

function renderAnalysisBeforeHistoricalExitV1(target,envelope){
  const result=renderAnalysisBeforeUniversalV1(target,envelope);
  renderUniversalRoleGraphV1(target,envelope);
  return result;
}

// HORAR_CANONICAL_EVIDENCE_V3
function uvjCanonicalGraphBeforeFinanceV80R2(modern,raw,projected){
  if(!raw)return null;
  const packet=modern.canonical_evidence_v3;
  if(!packet)return raw;
  const v=projected?.canonical_judgment;
  if(projected?.canonical_decision_scope!=='MODERN_EVIDENCE_CORE_V3'||packet.version!=='MODERN_EVIDENCE_CORE_V3'||
     packet.terminal_authority!==false||packet.real_event_date!==null||packet.real_world_recommendation!==null||
     !v||v.version!==packet.version||v.epoch_jd!==packet.epoch_jd||v.primary_system!=='REGIOMONTANUS'||
     !uvjEqualV1(packet.primary,packet.systems?.REGIOMONTANUS)||
     Object.keys(v.systems||{}).length!==Object.keys(raw.systems).length)return null;
  const view=JSON.parse(JSON.stringify(raw));
  for(const [sys,r] of Object.entries(view.systems)){
    const c=packet.systems?.[sys],p=v.systems?.[sys],s=p?.synthesis;
    if(!c||!s||c.epoch_jd!==v.epoch_jd||Object.keys(p.branches||{}).length!==Object.keys(r.branches).length||
       !['status','reason','intent','mode','branch_statuses','support_ids','caution_ids','unresolved_branches','conflicting_witness_ids','existing_policy_result'].every(k=>uvjEqualV1(s[k],c.synthesis[k])))return null;
    // The projected rows are server-owned. Check their evidence identity
    // against the immutable registry before displaying them.
    for(const [kind,ids] of [['support',s.support_ids],['cautions',s.caution_ids]]){
      if(!Array.isArray(s[kind])||!uvjEqualV1(s[kind].map(x=>x.evidence_id),ids))return null;
      for(const x of s[kind]){
        const e=c.registry?.[x.evidence_id];
        if(!e)return null;
        if(e.kind==='DIGNITY'&&(e.data.value!==true||e.data.planet!==x.planet||e.data.factor!==x.factor))return null;
        if(e.kind==='CONTACT'&&!uvjEqualV1(e.data,x.event))return null;
      }
    }
    const previous=r.synthesis;
    r.synthesis={...previous,...s,terminal_authority:false,real_event_date:null,real_world_recommendation:null};
    if(s.intent==='EVENT'){
      // Existing native event witness display is not replaced by capacity.
      r.synthesis.support=previous.support||[];
      r.synthesis.cautions=previous.cautions||[];
    }
    for(const [bid,b] of Object.entries(r.branches)){
      const q=p.branches?.[bid],actual=c.branches?.[bid];
      if(!q||!actual||!uvjEqualV1(q.pair,b.binding.pair)||
         !['status','reason','capacity_status','coverage','contact_status','support_ids','caution_ids'].every(k=>uvjEqualV1(q[k],actual[k]))||
         s.branch_statuses[bid]!==q.status)return null;
      b.status=q.status;b.canonical=q;
      if(c.geometry?.[bid])b.advisory={...(b.advisory||{}),geometry:c.geometry[bid]};
    }
  }
  view.primary=view.systems.REGIOMONTANUS;
  return view;
}

Object.assign(uvjStatusV1,{DIRECTIONAL_CONTEXT:'Контекст впливу; причинний ефект не встановлено',SYMBOLIC_PREFERENCE:'Символічна перевага за вибраним критерієм',EQUAL_EVALUATED_AXIS:'Рівнозначні за вибраним критерієм'});
function uvjCanonicalComparisonV3(j,graph){
  const c=j.intent==='COMPARISON'?j.existing_policy_result:null;
  if(!c||!Array.isArray(c.pairs))return [];
  const labels={ESSENTIAL_CONDITION:'есенціальний стан',GEOMETRIC_POSITION:'положення в домі',MOTION:'рух',OWNER_RECEPTION:'рецепція',GENERAL_CONDITION:'сукупний стан'};
  const name=k=>graph.plan.branches.find(b=>b.id===k)?.label||k;
  const out=[node('p','Критерій: '+(labels[c.criterion]||'не підтверджено')+'. '+(c.selected?'Символічна перевага: '+name(c.selected)+'.':'Однозначний вибір не встановлено.'),'neutral-note')];
  for(const x of c.pairs)out.push(node('p',name(x.a)+' / '+name(x.b)+' — '+(x.order===1?name(x.a):x.order===-1?name(x.b):x.order===0?'рівнозначні':'непорівнювані за цим критерієм'),'neutral-note'));
  return out;
}


// HORAR_HISTORICAL_MEDICAL_ROLE_FORM_V3
function renderHistoricalMedicalGeometryV3(target,a,technical=false){
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  const g=m?.historical_role_geometry_v3;if(!g||g.scope!=='HISTORICAL_DESCRIPTIVE_ONLY'||g.medical_outcome_authorized!==false||g.terminal_authority!==false)return;
  const panel=card('Підтверджені історичні ролі · MODERN_10');
  panel.id='horary-historical-medical-result-v1';
  if(technical)panel.append(node('p','Нова технічна карта повторного питання. Ця таблиця не замінює попередній збережений результат.','neutral-note'));
  panel.append(node('p','Розраховані параметри карти, без медичних висновків або оцінювання ефективності лікування.','neutral-note'));
  if(a.event?.local_datetime)panel.append(node('p','Карта: '+a.event.local_datetime,'hint'));
  const names={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн',Uranus:'Уран',Neptune:'Нептун',Pluto:'Плутон'};
  for(const [system,rows] of Object.entries(g.systems||{})){
    panel.append(node('h4',system));
    const table=node('table'),head=node('tr'),thead=node('thead'),tbody=node('tbody');
    for(const label of ['Історична роль','Дім','Управитель','Положення управителя','Рух'])head.append(node('th',label));
    thead.append(head);table.append(thead);
    for(const r of rows){
      const row=node('tr');for(const v of [r.label,'H'+r.radical_house,names[r.planet]||r.planet,r.occupied_house?'H'+r.occupied_house:'—',r.motion||'—'])row.append(node('td',String(v)));
      tbody.append(row);
    }
    table.append(tbody);panel.append(table);
  }
  renderHistoricalSchoolReferenceV1(panel,m.historical_school_reference_v2||m.historical_school_reference_v1);
  target.append(panel);
}


// HORAR_HISTORICAL_SCHOOL_REFERENCE_V1
function renderHistoricalSchoolReferenceV1(panel,report){
  if(!report||report.scope!=='HISTORICAL_CHART_REFERENCE_ONLY'||report.terminal_authority!==false||report.medical_outcome_authorized!==false)return;
  const section=node('section');section.append(node('h3','Окремі історичні профілі: MODERN_10 / Ліллі / Фроулі'));
  section.append(node('p','Основний профіль і дві незалежні історичні довідки. Не є оцінкою лікування чи стану здоров’я.','neutral-note'));
  const names={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн',Uranus:'Уран',Neptune:'Нептун',Pluto:'Плутон'};
  for(const [system,profiles] of Object.entries(report.systems||{})){
    const group=node('details');group.open=system==='REGIOMONTANUS';group.append(node('summary',system));
    for(const school of ['MODERN_10','LILLY','FRAWLEY']){
      const p=profiles[school];if(!p)continue;
      group.append(node('h4',p.label),node('p',p.reference,'hint'));
      const wrap=node('div',undefined,'table-wrap');const table=node('table'),head=node('tr'),thead=node('thead'),tbody=node('tbody');
      for(const h of ['Історична роль','Дім','Управитель','Положення'])head.append(node('th',h));thead.append(head);
      for(const r of p.roles||[]){
        const tr=node('tr');
        for(const v of [r.label,r.radical_house?'H'+r.radical_house:'—',names[r.planet]||r.note||'—',r.occupied_house?'H'+r.occupied_house:'—'])tr.append(node('td',String(v)));
        tbody.append(tr);
      }
      table.append(thead,tbody);wrap.append(table);group.append(wrap);
    }
    section.append(group);
  }
  if(report.chart_reference){
    for(const [system,chart] of Object.entries(report.chart_reference)){
      const details=node('details');details.append(node('summary','Загальні параметри карти — '+system));
      for(const [key,caption] of [['MODERN_10','MODERN_10 — 10 планет'],['TRADITIONAL_7_COMMON_REFERENCE','Спільна історична довідка — 7 планет']]){
        const v=chart[key];if(!v)continue;
        details.append(node('h4',caption));
        const wrap=node('div',undefined,'table-wrap'),table=node('table'),thead=node('thead'),head=node('tr'),body=node('tbody');
        for(const h of ['Планета','Знак','Довгота','Дім','Диспозитор','Рух'])head.append(node('th',h));thead.append(head);
        for(const p of Object.values(v.planets||{})){
          const row=node('tr');
          for(const cell of [names[p.planet]||p.planet,p.sign,Number(p.longitude).toFixed(3)+'°','H'+p.occupied_house,names[p.dispositor]||p.dispositor,p.motion])row.append(node('td',String(cell)));
          body.append(row);
        }
        table.append(thead,body);wrap.append(table);details.append(wrap);
      }
      const geometry=node('p','45 геометричних відстаней для 10 планет; 21 для семи класичних. Це не встановлені аспекти чи подієві свідчення.','hint');
      details.append(geometry);section.append(details);
    }
  }
  panel.append(section);
}


// HORAR_MEDICAL_ROLE_RENDER_EXIT_V1
function historicalMedicalGeometryPresentV1(a){
  const g=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary?.historical_role_geometry_v3;
  return !!g&&g.scope==='HISTORICAL_DESCRIPTIVE_ONLY'&&g.medical_outcome_authorized===false&&g.terminal_authority===false;
}
function historicalMedicalRenderExitV1(target,envelope){
  // The canonical MODERN_10 branch can return before the legacy house card.
  // Mount after the complete existing renderer, regardless of that branch.
  const previous=target.querySelector('#horary-historical-medical-result-v1');
  if(previous)previous.remove();
  const technical=envelope?.historical_technical_analysis_v3;
  const useTechnical=historicalMedicalGeometryPresentV1(technical);
  const a=useTechnical?technical:envelope?.analysis;
  if(!historicalMedicalGeometryPresentV1(a))return;
  renderHistoricalMedicalGeometryV3(target,a,useTechnical);
  const panel=target.querySelector('#horary-historical-medical-result-v1');
  if(!panel)throw Error('Не відображено підтверджені історичні ролі.');
  const alternatives=target.querySelector('#horary-manual-alternatives-v1');
  if(alternatives?.parentElement===target)target.insertBefore(panel,alternatives);
}
export function renderAnalysis(target,envelope,...args){
  const result=renderAnalysisBeforeHistoricalExitV1(target,envelope,...args);
  historicalMedicalRenderExitV1(target,envelope);
  organizeResultDetailsV1(target);
  return result;
}


// HORAR_DYNAMIC_EVIDENCE_V22
function renderModernDynamicEvidenceV22(target,a){
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  const d=m?.modern_dynamic_evidence_v1;
  if(!d||d.version!=='MODERN_DYNAMIC_EVIDENCE_V1'||d.epoch_jd!==a?.chart?.jd_ut||d.terminal_authority!==false||d.medical_outcome_authorized!==false||d.event_prediction_certified!==false)return;
  const panel=card('Динаміка астрономічних свідчень · 35 днів');
  const restricted=m.status?.startsWith('MODERN_MEDICAL')||Boolean(m.historical_role_geometry_v3);
  const factorScope=d.scope==='CONFIGURED_FACTOR_DYNAMICS'&&!restricted;
  panel.append(node('p','Від моменту цієї карти. Астрономічна хронологія, не дати фактичних подій. Не оцінює здоров’я, лікування або клінічний прогноз.','neutral-note'));
  const dynamicAvailable=d.status==='AVAILABLE';
  const names={Sun:'Сонце',Moon:'Місяць',Mercury:'Меркурій',Venus:'Венера',Mars:'Марс',Jupiter:'Юпітер',Saturn:'Сатурн',Uranus:'Уран',Neptune:'Нептун',Pluto:'Плутон'};
  const signs={Aries:'Овен',Taurus:'Телець',Gemini:'Близнюки',Cancer:'Рак',Leo:'Лев',Virgo:'Діва',Libra:'Терези',Scorpio:'Скорпіон',Sagittarius:'Стрілець',Capricorn:'Козоріг',Aquarius:'Водолій',Pisces:'Риби'};
  const angles={CONJUNCTION:'З’єднання',SEXTILE:'Секстиль',SQUARE:'Квадрат',TRINE:'Трин',OPPOSITION:'Опозиція'};
  const motions={DIRECT:'D',RETROGRADE:'R',STATIONARY:'S'};
  const trends={PROGRESS:'Посилення налаштованих факторів',REGRESS:'Послаблення налаштованих факторів',STABLE:'Без зміни балансу',MIXED:'Різноспрямовані зміни',INCOMPLETE_FACTORS:'Не всі фактори оцінені'};
  function name(p){return names[p]||p;}
  function table(headers,rows){const t=node('table'),h=node('thead'),r=node('tr'),b=node('tbody');for(const x of headers)r.append(node('th',x));h.append(r);t.append(h);for(const cells of rows){const row=node('tr');for(const x of cells)row.append(node('td',String(x??'—')));b.append(row);}t.append(b);return t;}
  function block(title,content){const e=node('details');e.append(node('summary',title),content);panel.append(e);}
  if(factorScope&&dynamicAvailable){
    panel.append(node('p','Есенціальні фактори V6: порівняння дня 0 з днем 35 за незмінної секти вихідної карти. Це не прогноз результату; проміжні зміни можуть бути іншими.','hint'));
    const rows=Object.entries(d.endpoint_comparison||{}).map(([p,v])=>[name(p),v.positive_delta,v.negative_delta,trends[v.status]||'—']);
    panel.append(table(['Планета','Δ позитивних','Δ негативних','Зміна факторів'],rows));
  }
  const md=m.medical_chart_pattern_v22;
  const pattern=md?.symbolic_judgment;
  if(restricted&&md?.clinical_judgment===null&&md.medical_outcome_authorized===false&&pattern?.scope==='CHART_WIDE_CONFIGURED_FACTOR_PATTERN_ONLY'){
    panel.append(node('h4','Символічна структура всієї карти — не медичне судження'));
    const title=pattern.status==='MIXED'?'У карті одночасно присутні позитивні та негативні фактори налаштованої афетики.':pattern.status==='IMPLEMENTATION_LIMIT'?'Не всі технічні дані доступні.':'Опис розрахованих факторів без оцінки результату.';
    panel.append(node('p',md.technical_statement_uk||title,'neutral-note'));
    if(md.conditions){
      const rows=Object.entries(md.conditions).map(([p,c])=>[name(p),c.strength.positive,c.strength.negative,c.strength.unknown.join(', ')||'—',name(c.dispositor)]);
      panel.append(table(['Планета','+ (афетика)','− (афетика)','Не оцінено','Диспозитор'],rows));
    }
    const phase={ANGULAR_ERROR_DECREASING:'Відхилення зменшується',ANGULAR_ERROR_INCREASING:'Відхилення зростає',EXACT_GEOMETRY:'Точна геометрія',UNRESOLVED_GEOMETRY:'Не визначено'};
    const roles=[];
    for(const [system,rows] of Object.entries(md.historical_role_systems||{}))for(const r of rows)
      roles.push([system,r.label,'H'+r.radical_house,name(r.planet),'H'+r.occupied_house,motions[r.motion]||r.motion]);
    if(roles.length)block('Підтверджені історичні ролі окремо за системами домів',table(['Система','Роль','Дім ролі','Планета','Положення','Рух'],roles));
    const rec=(md.domicile_reception||[]).filter(x=>x.a_hosts_b||x.b_hosts_a).map(x=>[name(x.planet_a),name(x.planet_b),x.a_hosts_b?'Так':'Ні',x.b_hosts_a?'Так':'Ні',x.mutual_domicile?'Так':'Ні']);
    block('Встановлені рецепції за обителлю (інші пари у технічному архіві)',table(['A','B','A приймає B','B приймає A','Взаємна'],rec));
    const geo=(md.nearest_geometry||[]).map(x=>[name(x.planet_a),name(x.planet_b),angles[x.geometry.aspect_name]||x.geometry.aspect_name,
      Number(x.geometry.absolute_delta_deg).toFixed(3)+'°',phase[x.geometric_phase]||'—',x.aspect_accepted===true?'Так':x.aspect_accepted===false?'Ні':'Не оцінено']);
    block('Усі 45 найближчих геометрій (не підтверджені аспекти)',table(['A','B','Найближчий кут','Відхилення','Геометрична фаза','Допущений аспект'],geo));
    const pts=(md.fixed_point_geometry||[]).map(x=>[name(x.planet),x.point,angles[x.aspect]||x.aspect,Number(x.orb_deg).toFixed(3)+'°',x.phase]);
    if(pts.length)block('Геометрія фіксованих точок (кути, вузли, інші)',table(['Планета','Точка','Кут','Відхилення','Фаза'],pts));
    const obs=md.technical_observations;
    if(obs){
      const data=[];
      for(const row of obs.samples||[])for(const [p,v] of Object.entries(row.planets||{})){
        const active=Object.entries(v.own||{}).filter(([k,x])=>x===true).map(([k])=>k).join(', ');
        const unknown=Object.entries(v.own||{}).filter(([k,x])=>x===null).map(([k])=>k).join(', ');
        data.push([row.day,name(p),active||'—',unknown||'—',name(v.dispositor)]);
      }
      block('Технічні зрізи факторів усіх планет (без прогнозу)',table(['День','Планета','Активні','Не оцінено','Диспозитор'],data));
      const flag=x=>x===true?'Активний':x===false?'Неактивний':'Не оцінено';
      const changed=(md.flag_transitions||[]).map(x=>[name(x.planet),x.from_day+' → '+x.to_day,x.flag_changes.map(f=>f.factor+': '+flag(f.before)+' → '+flag(f.after)).join('; ')||'—',name(x.dispositor_before)+' → '+name(x.dispositor_after)]);
      block('Зміни технічних прапорців між зрізами',table(['Планета','Дні','Зміна прапорця','Диспозитор'],changed));
    }
    panel.append(node('p','Ці характеристики не дозволяють встановити стан здоров’я, результат лікування чи прогноз самопочуття.','hint'));
  }
  if(!dynamicAvailable){panel.append(node('p','Додаткову хронологію не вдалося обчислити. Статичні дані та основне судження збережені.','hint'));target.append(panel);return;}
  const sr=[];
  for(const s of d.samples||[])for(const [p,v] of Object.entries(s.planets||{})){
    const row=[s.day,name(p),signs[v.sign]||v.sign,Number(v.longitude%30).toFixed(2)+'°',motions[v.motion]||v.motion];
    if(factorScope)row.push(v.strength?.positive??'—',v.strength?.negative??'—',v.strength?.complete===true?'Повна':'Неповна',name(v.dispositor));
    sr.push(row);
  }
  block('Положення планет · контрольні зрізи',table(['День','Планета','Знак','Градус у знаку','Рух',...(factorScope?['+','−','Оцінка','Диспозитор']:[])],sr));
  const er=[];
  for(const e of d.events||[]){
    const dt=new Date((e.jd_ut-2440587.5)*86400000);
    const stamp=Number.isFinite(dt.getTime())?dt.toISOString().slice(0,16).replace('T',' ')+' UTC':'—';
    let desc='—';if(e.kind==='ASPECT')desc=name(e.planet_a)+' — '+(angles[e.aspect]||e.aspect)+' — '+name(e.planet_b);
    else if(e.kind==='INGRESS')desc=name(e.planet)+': '+(signs[e.from_sign]||e.from_sign)+' → '+(signs[e.to_sign]||e.to_sign);
    else if(e.kind==='STATION')desc=name(e.planet)+': '+(motions[e.direction_before]||e.direction_before)+' → '+(motions[e.direction_after]||e.direction_after);
    er.push([stamp,desc]);
  }
  block('Точні аспекти, інгресії та станції ('+er.length+')',table(['Час UTC','Астрономічний контакт / зміна'],er));
  panel.append(node('p','Обмежений чисельний пошук; не гарантує повноти всіх контактів. Зрізи не є суцільним пошуком термів/фасів. Майбутні доми не розраховані.','hint'));
  if((d.truncated_routes||[]).length)panel.append(node('p','Маршрути з обмеженням пошуку: '+d.truncated_routes.length,'hint'));
  target.append(panel);
}

// HORAR_VOC_CLIENT_EXPLANATION_V1
function horarVocClientPanelV1(target,envelope){
  const hash=envelope?.analysis_sha256;
  if(!/^[a-f0-9]{64}$/.test(hash||'')||target.querySelector('[data-voc-client-v1]'))return;
  const panel=node('div','');panel.dataset.vocClientV1='1';
  const text=node('p','Місяць без курсу: однозначного астрологічного прогнозу не сформовано. Це не негативна відповідь.');
  const info=node('p','');const button=node('button','Пояснити Місяць без курсу за допомогою DeepSeek');button.type='button';
  panel.append(text,button,info);target.append(panel);
  const current=()=>panel.isConnected&&globalThis.__horarFixedV7?.owner?.hash===hash;
  let busy=false;
  async function load(method){
    if(busy||!current())return;busy=true;button.disabled=true;
    if(method==='POST')info.textContent='Формуємо пояснення…';
    try{
      const response=await fetch('/api/horary/analyses/'+encodeURIComponent(hash)+'/voc-explanation',{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-Horary-Request':'1'},...(method==='POST'?{body:'{}'}:{})});
      const data=await response.json();if(!current())return;
      if(!response.ok||data.analysis_sha256!==hash)throw Error('Пояснення AI недоступне');
      if(!['AI_VOC_VALIDATED_SELECTION','SERVER_VOC_EXPLANATION'].includes(data.mode)||typeof data.explanation!=='string')throw Error('Непідтверджена відповідь');
      text.textContent=data.explanation;
      info.textContent=data.mode==='AI_VOC_VALIDATED_SELECTION'?(data.generation_attempt?'Показано попереднє збережене пояснення.':'Пояснення DeepSeek збережено.'): 'Пояснення сервера.';
    }catch(e){if(current())info.textContent=e.message;}finally{busy=false;if(current())button.disabled=false;}
  }
  button.addEventListener('click',()=>load('POST'));queueMicrotask(()=>load('GET'));
}

// HORAR_FINANCIAL_COMPARISON_V80_R2
const financialV80R2Labels={VOC_STOP:'Місяць без курсу — STOP',VOC_STATUS_UNVERIFIED:'Статус Місяця не підтверджено',NEXT_OFFER_NOT_IDENTIFIED:'Немає конкретної нової пропозиції',FINANCIAL_CRITERION_NOT_MAPPED:'Окрема фінансова модель не реалізована',FINANCIAL_EVIDENCE_UNAVAILABLE:'Фінансові свідчення недоступні',SHARED_FINANCIAL_RULER:'Спільний фінансовий сигніфікатор',NO_UNIQUE_FINANCIAL_PREFERENCE:'Однозначної символічної переваги немає',SYMBOLIC_CHANGE_FAVORED:'Сприятливіший символічний контекст нової пропозиції',SYMBOLIC_STAY_FAVORED:'Сприятливіший символічний контекст теперішнього становища'};
Object.assign(uvjStatusV1,financialV80R2Labels);
function uvjCanonicalGraphV3(modern,raw,projected){
  const view=uvjCanonicalGraphBeforeFinanceV80R2(modern,raw,projected);
  const p=modern?.financial_comparison_v80_r2;
  if(!view||!p)return view;
  if(projected?.financial_comparison_scope!==p.version||projected.consultation_status!==p.status||!uvjEqualV1(projected.financial_comparison,p)||p.terminal_authority!==false||p.real_world_winner!==null)return null;
  for(const [sys,r] of Object.entries(view.systems)){
    const row=p.systems?.[sys];
    const status=row?.status||p.status;
    r.synthesis={...r.synthesis,status,reason:null,existing_policy_result:null};
  }
  view.primary=view.systems.REGIOMONTANUS;
  return view;
}
function renderFinanceV80R2(target,a){
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary,p=m?.financial_comparison_v80_r2;
  if(!p||p.version!=='HORAR_FINANCIAL_COMPARISON_V80_R2')return;
  const section=card('Фінансове порівняння');
  section.append(node('p',p.label_uk,'neutral-note'),node('p','Критерій: '+p.criterion));
  if(p.status==='VOC_STOP'){section.append(node('p','Автоматичне судження зупинено. Нижче лише технічний контекст.','help-warning'));}
  const row=p.systems?.REGIOMONTANUS;
  const labels={SUPPORT:'сприятливий контакт',CAUTION:'напружений контакт',CONTEXT_ONLY:'геометричний контекст',NO_CONTACT_IN_WINDOW:'точного контакту до зміни ролі не виявлено',UNAVAILABLE:'недоступно',TRUNCATED:'пошук неповний',SHARED_RULER:'спільний управитель'};
  for(const v of [row?.current,row?.offer]){
    if(!v)continue;
    const label=p.alternatives.find(x=>x.id===v.option_id)?.label||'Варіант';
    section.append(node('h4',label));
    for(const [title,link] of [['Робота — фінансові ресурси',v.career_money],['Кверент — фінансові ресурси',v.querent_money]]){
      const e=link.event;
      section.append(node('p',title+': '+link.pair.join(' / ')+' — '+(labels[link.status]||link.status)+(e?' · '+e.aspect:'')));
    }
  }
  section.append(node('p','Це символічні фінансові контексти, не розрахунок фактичної зарплати і не рекомендація щодо працевлаштування.','hint'));
  target.append(section);
}

// HORAR_CLIENT_DELIVERY_V84
function horarServerSummaryV2(body,v){
  body.dataset.expertResultMode='server-summary';
  body.append(node('p','Перевірене трактування DeepSeek недоступне. Нижче — резервний висновок карти, а не відповідь AI.','neutral-note'));
  if(v.client_answer_contract==='HORAR_CLIENT_FALLBACK_V84'&&typeof v.client_answer==='string'&&v.client_answer.length<=270){
    body.append(node('p',v.client_answer));
  }
  const audit=node('details');
  audit.append(node('summary','Технічні дані для астролога та причина відхилення'));
  horarServerSummaryBeforeV84(audit,v);
  body.append(audit);
}


// HORAR_RESULT_LAYOUT_V1. Keep all original evidence and event listeners.
function closedGroupV1(title,key){
  const d=node('details');d.dataset.horarResultGroup=key;
  d.append(node('summary',title));return d;
}
export function appendReadinessSectionsV1(root,sections){
  const groups=new Map();
  const labels={primary:'Основна модель MODERN_10',comparison:'Порівняння систем MODERN_10',
    REGIOMONTANUS:'Альтернативні школи · Regiomontanus',PLACIDUS:'Альтернативні школи · Placidus',
    WHOLE_SIGN:'Альтернативні школи · Whole Sign',other:'Інші альтернативні оцінки'};
  for(const section of sections){
    const title=String(section.title||'Свідчення');
    const key=title.startsWith('MODERN_10')?(/порівняння/i.test(title)?'comparison':'primary'):
      (['REGIOMONTANUS','PLACIDUS','WHOLE_SIGN'].find(k=>title.includes(k))||'other');
    if(!groups.has(key))groups.set(key,closedGroupV1(labels[key],key));
    const d=node('details');d.append(node('summary',title));
    lazyDetailsV1(d,()=>Array.from(section.paragraphs||[],p=>node('p',p)));
    groups.get(key).append(d);
  }
  for(const key of Object.keys(labels))if(groups.has(key))root.append(groups.get(key));
}
export function organizeResultDetailsV1(target){
  const main=target.querySelector('#horary-answer-main-v1');
  const archive=Array.from(target.children).find(e=>e.classList.contains('horar-result-evidence-v18'));
  if(!archive||archive.dataset.horarOrganized==='1')return;
  archive.dataset.horarOrganized='1';archive.open=false;
  const labels={primary:'01 · Основна модель та ролі',systems:'02 · Порівняння систем домів',
    schools:'03 · Альтернативні доктрини',calculation:'04 · Карта, афетика, аспекти та хронологія',
    audit:'05 · Перевірка готовності, обмеження та повний JSON'};
  const groups=Object.fromEntries(Object.entries(labels).map(([k,v])=>[k,closedGroupV1(v,k)]));
  // Older explanation controls belong to the same immutable snapshot.
  // Move, rather than clone, so their original closures and IDs survive.
  const legacy=main?.querySelector('#horary-legacy-explanation-v1');
  if(legacy)archive.append(legacy);
  for(const id of ['horary-house-comparison-v70','horary-author-terminal-v63','horary-manual-alternatives-v1','horary-native-author-comparison-v1']){
    const panel=target.querySelector('#'+id);
    if(panel&&panel.parentElement!==archive)archive.append(panel);
  }
  for(const child of Array.from(target.children)){
    if(child!==main&&child!==archive&&child.id!=='horary-historical-medical-result-v1')archive.append(child);
  }
  for(const child of Array.from(archive.children)){
    if(child.tagName==='SUMMARY')continue;
    const title=child.querySelector('h2,h3,summary')?.textContent||'';
    const id=child.id;
    const key=id==='horary-house-comparison-v70'?'systems':
      ['horary-author-terminal-v63','horary-manual-alternatives-v1','horary-native-author-comparison-v1'].includes(id)?'schools':
      ['horary-judgment-readiness-v72','horary-legacy-explanation-v1'].includes(id)||/Технічні деталі|Готовність судження/.test(title)?'audit':
      id==='horary-modern-primary'||/^(Результат хорарного аналізу|Визначення дому|Сигніфікатори)/.test(title)?'primary':
      'calculation';
    groups[key].append(child);
  }
  for(const key of Object.keys(labels))if(groups[key].children.length>1)archive.append(groups[key]);
  // Comparison and readiness may append their async children later; their
  // parent remains inside the collapsed archive. No observer or reparent loop.
  target.append(archive);
}
