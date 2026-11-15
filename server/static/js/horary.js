import {resolveLocalTime} from './horary-time.js';
import {node, renderAnalysis, renderError} from './horary-render.js';

const byId = id => document.getElementById(id);
const hashPattern = /^[0-9a-f]{64}$/;
let busy = false;
let occurrences = [];
let timeError = '';
let resolvedLocation = null;
let openCaseId = null;
let pendingDeleteCase = null;
let deletingCase = false;
let houseAssistantRecommendation = null;
let houseAssistantStale = false;
let houseAssistantRequestContext = null;
let houseAssistantRequestSequence = 0;
let houseClarificationBusy = false;
let appliedClarifiedQuestion = null;
let houseSelectionSource = 'MANUAL';
let acceptedMultiRoleHouseBinding = null;
let naturalScaleRecommendation = null;
let naturalScaleSource = null;
// C147C: the API returns the stable client identity created for a saved
// matter. Reusing it is required for deterministic cross-submission lookup;
// it is cleared when the operator edits the client identity.
let activeClientId = null;
let pendingMatterIdentityChoice = null;

const error = byId('error');

function localError(message) {
  error.replaceChildren(node('strong', 'Перевірте введені дані'), node('p', message)); error.hidden = false;
}
function updateTime() {
  occurrences = []; timeError = '';
  byId('occurrence-panel').hidden = true;
  byId('occurrence').replaceChildren(node('option', 'Виберіть зміщення UTC…'));
  byId('occurrence').firstChild.value = '';
  const date = byId('event-date').value, time = byId('event-time').value, zone = byId('timezone').value.trim();
  if (!date || !time || !zone) { byId('time-status').textContent = 'Виберіть дату, час і часовий пояс.'; return; }
  try {
    occurrences = resolveLocalTime(date, time, zone);
    if (!occurrences.length) throw new Error('Цього місцевого часу не існує у вибраному часовому поясі. Виберіть інший час.');
    if (occurrences.length > 1) {
      byId('occurrence-panel').hidden = false;
      occurrences.forEach((item, index) => {
        const option = node('option', `${index === 0 ? 'Раніший' : 'Пізніший'} occurrence · UTC${item.offset} · ${item.utc}`);
        option.value = item.datetime; byId('occurrence').append(option);
      });
      byId('time-status').textContent = 'Цей місцевий час повторюється. Необхідно вибрати конкретне зміщення UTC.';
    } else byId('time-status').textContent = `UTC${occurrences[0].offset} · ${occurrences[0].utc}`;
  } catch (e) { timeError = e.message; byId('time-status').textContent = timeError; }
}
function timeSource() { return document.querySelector('[name="chart-time-source"]:checked').value; }
function setTimeSource() {
  const manual = timeSource() === 'MANUAL';
  byId('manual-time-controls').hidden = !manual;
  byId('event-date').disabled = !manual;
  byId('event-time').disabled = !manual;
  byId('understood-at').disabled = !manual;
  byId('event-date').required = manual;
  byId('event-time').required = manual;
  byId('understood-at').required = manual;
  if (!manual) { occurrences = []; timeError = ''; byId('occurrence-panel').hidden = true; }
}
function setHorizonMode(mode = byId('horizon-mode').value) {
  const relative = mode === 'RELATIVE';
  const deadline = mode === 'DEADLINE';
  byId('relative-horizon-controls').hidden = !relative;
  byId('horizon-amount').disabled = !relative;
  byId('horizon-unit').disabled = !relative;
  byId('horizon-amount').required = relative;
  byId('horizon-unit').required = relative;
  byId('horizon-deadline').hidden = !deadline;
  byId('horizon-deadline').disabled = !deadline;
  byId('horizon-deadline').required = deadline;
}
function serverLocalPlaceholder(zone) {
  const parts = new Intl.DateTimeFormat('en-CA', {timeZone: zone, year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'}).formatToParts(new Date());
  const values = Object.fromEntries(parts.filter(p => p.type !== 'literal').map(p => [p.type, p.value]));
  const local = `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}:${values.second}`;
  const resolved = resolveLocalTime(local.slice(0, 10), local.slice(11), zone);
  if (!resolved.length) throw new Error('Не вдалося підготувати момент карти.');
  return resolved[0].datetime;
}
function invalidateLocation() {
  resolvedLocation = null;
  byId('location').value = '';
  byId('latitude').value = '';
  byId('longitude').value = '';
  byId('timezone').value = '';
  byId('location-candidates').replaceChildren();
  byId('location-candidates').hidden = true;
  byId('location-status').textContent = 'Місце змінено. Знайдіть координати ще раз.';
  updateTime();
}
function applyLocation(candidate) {
  resolvedLocation = candidate;
  byId('location').value = candidate.display_name;
  byId('latitude').value = candidate.latitude;
  byId('longitude').value = candidate.longitude;
  byId('timezone').value = candidate.timezone;
  byId('location-status').textContent = `✓ ${candidate.display_name} · ${candidate.latitude.toFixed(5)}°, ${candidate.longitude.toFixed(5)}° · ${candidate.timezone}`;
  try { localStorage.setItem('horary-astrologer-location', JSON.stringify(candidate)); } catch {}
  byId('location-candidates').hidden = true;
  updateTime();
}
async function resolveLocation() {
  const country = byId('chart-country').value.trim(), place = byId('chart-city').value.trim();
  if (!country || !place) { localError('Вкажіть країну та місто хорарного запиту.'); return; }
  const status = byId('location-status'); status.textContent = 'Визначаємо координати…';
  try {
    const data = await api('/api/horary/locations/resolve', {method:'POST', headers:{'Content-Type':'application/json','X-Horary-Request':'1'}, body: JSON.stringify({country, place})});
    const candidates = data.candidates || [];
    if (candidates.length === 1) { applyLocation(candidates[0]); return; }
    if (!candidates.length) { invalidateLocation(); localError('Місто не знайдено. Уточніть назву міста та країну.'); return; }
    const chooser = byId('location-candidates'); chooser.replaceChildren(); chooser.hidden = false;
    chooser.append(node('p', 'Виберіть потрібне місце:'));
    candidates.forEach(candidate => { const button = node('button', candidate.display_name); button.type='button'; button.addEventListener('click', () => applyLocation(candidate)); chooser.append(button); });
    status.textContent = 'Знайдено кілька варіантів.';
  } catch (e) { invalidateLocation(); localError('Не вдалося визначити координати місця хорарного запиту. Уточніть місто та країну.'); }
}
function houseMode() {
  const turned = document.querySelector('[name="house-mode"]:checked').value === 'TURNED';
  byId('radical-controls').hidden = turned; byId('turned-controls').hidden = !turned;
  byId('radical-house').disabled = turned;
  byId('reference-house').disabled = byId('turned-house').disabled = !turned;
  if (turned) byId('radical-house').value = '';
  else { byId('reference-house').value = ''; byId('turned-house').value = ''; }
}
function selectedHousePayload() {
  if (acceptedMultiRoleHouseBinding) return null;

  const mode = document.querySelector('[name="house-mode"]:checked').value;
  return mode === 'RADICAL'
    ? {mode, radical_house: Number(byId('radical-house').value)}
    : {mode, reference_house: Number(byId('reference-house').value), turned_house_number: Number(byId('turned-house').value)};
}

// A certified multi-role binding contains independent radical houses for the
// event principals. It must never be encoded as a TURNED pair: TURNED means
// "the Nth house from a reference house" and would reinterpret the role graph.
// The semantic contract carries the actual role houses; this neutral radical
// value only satisfies the chart request envelope and is not an event role.
function acceptedMultiRoleCalculationHouse() {
  if (!acceptedMultiRoleHouseBinding) return null;
  const bindings = Array.isArray(acceptedMultiRoleHouseBinding.bindings)
    ? acceptedMultiRoleHouseBinding.bindings
    : [];
  if (bindings.length !== 2) return null;
  const validBindings = bindings.every(binding => {
    const house = Number(binding?.house);
    return Number.isInteger(house) && house >= 1 && house <= 12;
  });
  if (!validBindings) return null;
  return {mode: 'RADICAL', radical_house: 1};
}

function houseSelectionReady() {
  if (acceptedMultiRoleHouseBinding) return true;

  const mode = document.querySelector('[name="house-mode"]:checked')?.value;
  if (mode === 'RADICAL') return Boolean(byId('radical-house').value);
  return Boolean(byId('reference-house').value && byId('turned-house').value);
}
function requireHouseSelection() {
  if (houseSelectionReady()) return true;

  const doctrineUnresolved = houseAssistantRecommendation && !houseAssistantStale
    && houseAssistantRecommendation.semantic_status === 'HOUSE_DOCTRINE_UNRESOLVED';
  const message = doctrineUnresolved
    ? 'Питання розпізнано, але дім не визначено автоматично. Виберіть радикальний або похідний дім вручну, щоб виконати розрахунок.'
    : 'Щоб виконати розрахунок, виберіть структуру дому вручну або застосуйте підтримувану рекомендацію House Assistant.';
  byId('house-resolution-summary').textContent = message;
  byId('house-assistant-status').textContent = message;
  byId('house-assistant-status').hidden = false;
  byId('house-advanced').open = true;
  const mode = document.querySelector('[name="house-mode"]:checked')?.value;
  byId(mode === 'TURNED' ? 'reference-house' : 'radical-house').focus();
  return false;
}
function showHouseAssistantStatus(message, hidden = false) {
  const status = byId('house-assistant-status');
  status.textContent = message || ''; status.hidden = hidden;
}
let armedContactHomeSide = null;

function armedContactPerspectivePayload() {
  return armedContactHomeSide || null;
}

function clearArmedContactPerspective() {
  armedContactHomeSide = null;
  const box = byId('armed-contact-perspective');
  const options = byId('armed-contact-perspective-options');
  if (box) box.hidden = true;
  if (options) options.replaceChildren();
}

function renderArmedContactPerspective(rec) {
  const box = byId('armed-contact-perspective');
  const options = byId('armed-contact-perspective-options');
  if (!box || !options) return;

  const isArmedContact =
    rec?.matter_role === 'ARMED_CONFLICT' ||
    rec?.matter === 'ARMED_CONFLICT' ||
    rec?.reason_codes?.includes('ARMED_CONTACT_PROPOSITION');

  const needsPerspective =
    rec?.semantic_status === 'PERSPECTIVE_REQUIRED' ||
    rec?.reason_codes?.includes('PERSPECTIVE_REQUIRED');

  if (!isArmedContact || !needsPerspective) {
    box.hidden = true;
    options.replaceChildren();
    return;
  }

  // C42: perspective choices are backend-owned semantic output.
  // The frontend must consume them directly and must not maintain
  // its own country/entity recognition policy.
  const perspectiveOptions = Array.isArray(rec?.perspective_options)
    ? rec.perspective_options
        .filter(name => typeof name === 'string' && name.trim())
        .map(name => name.trim())
    : [];

  // Compatibility fallback only for older backend responses.
  // This does not classify or recognize countries in the frontend.
  const primary =
    rec?.subject_entity_v21?.primary_subject?.name ||
    rec?.primary_subject?.name ||
    rec?.subject_perspective?.primary_subject?.name ||
    null;

  const counterparty =
    rec?.subject_entity_v21?.counterparty?.name ||
    rec?.counterparty?.name ||
    rec?.subject_perspective?.counterparty?.name ||
    null;

  const legacyNames = [primary, counterparty].filter(Boolean);

  const names = [
    ...new Set(
      (perspectiveOptions.length ? perspectiveOptions : legacyNames)
    )
  ];

  options.replaceChildren();

  if (names.length !== 2) {
    options.append(node(
      'p',
      'Сторони конфлікту не вдалося однозначно отримати з семантичної структури. Уточніть питання.',
      'hint'
    ));
    box.hidden = false;
    return;
  }

  for (const name of names) {
    const label = document.createElement('label');
    const input = document.createElement('input');

    input.type = 'radio';
    input.name = 'armed-contact-home-side';
    input.value = name;
    input.checked = armedContactHomeSide === name;

    input.addEventListener('change', async () => {
      armedContactHomeSide = name;
      invalidateSubjectRecommendation();
      await requestHouseRecommendation();
    });

    label.append(
      input,
      document.createTextNode(` ${name} — сторона кверента / HOME_SIDE`)
    );

    options.append(label);
  }

  box.hidden = false;
}

function armedContactHouseBinding(rec) {
  if (!rec) return null;

  const bindings = Array.isArray(rec.evidence_role_bindings)
    ? rec.evidence_role_bindings
    : null;

  if (!bindings) return null;

  const values = Array.isArray(bindings)
    ? bindings
    : Object.values(bindings);

  const normalized = values
    .filter(Boolean)
    .map(binding => ({
      entity: binding.entity || null,
      role:
        binding.role ||
        binding.subject_role ||
        binding.entity_role ||
        null,
      house: Number(
        binding.house ??
        binding.radical_house ??
        binding.resulting_radical_house ??
        0
      ),
    }));

  const h1 = normalized.find(binding =>
    binding.house === 1 &&
    ['HOME_SIDE', 'CONFLICT_SIDE', 'QUERENT_SIDE'].includes(binding.role)
  );

  const h7 = normalized.find(binding =>
    binding.house === 7 &&
    ['OPPOSING_SIDE', 'COUNTERPARTY_SIDE', 'ADVERSARY_SIDE'].includes(binding.role)
  );

  if (!h1 || !h7) return null;

  return {
    h1,
    h7,
    source: 'BACKEND_CERTIFIED_MULTI_ROLE_BINDING',
  };
}

function certifiedMultiRoleHouseBinding(rec) {
  if (!rec || rec.semantic_status !== 'HOUSE_BINDING_READY') return null;
  if (rec.proposition_type === 'ARMED_CONTACT_BETWEEN_SIDES') return null;
  if (Array.isArray(rec.evidence_role_bindings) && rec.evidence_role_bindings.length) return null;
  if (Array.isArray(rec.supporting_role_bindings) && rec.supporting_role_bindings.length) return null;

  const bindings = Array.isArray(rec.role_bindings) ? rec.role_bindings : [];
  if (bindings.length < 2) return null;
  if (bindings.some(binding => binding?.binding_scope && binding.binding_scope !== 'FORM')) return null;

  const normalized = [];

  for (const binding of bindings) {
    if (!binding || typeof binding !== 'object') return null;

    const house = Number(binding.radical_house || binding.house);
    if (!Number.isInteger(house) || house < 1 || house > 12) return null;

    const entity = String(binding.entity || '').trim();
    const role = String(binding.role || '').trim();

    if (!entity && !role) return null;

    normalized.push({
      ...binding,
      house,
    });
  }

  return {
    bindings: normalized,
    source: 'BACKEND_CERTIFIED_MULTI_ROLE_BINDING',
  };
}

function houseRecommendationReady(rec) {
  if (rec.confidence_class === 'AMBIGUOUS') return false;
  if (rec.clarification && rec.clarification.status !== 'RESOLVED') return false;

  return !rec.semantic_status
    || rec.semantic_status === 'HOUSE_RECOMMENDATION_READY'
    || (
      rec.semantic_status === 'HOUSE_BINDING_READY'
      && (
        Boolean(certifiedMultiRoleHouseBinding(rec))
        || Boolean(armedContactHouseBinding(rec))
        || rec.house_source === 'RADICAL'
      )
    );
}

function renderHouseClarification(rec) {
  const box = byId('house-clarification');
  const conversation = rec.clarification;
  box.hidden = !conversation;
  if (!conversation) return;
  const history = byId('house-clarification-history');
  history.replaceChildren();
  for (const message of conversation.messages) {
    const row = node('div', undefined, `clarification-message clarification-${message.role}`);
    row.append(node('strong', message.role === 'user' ? 'Ви' : 'AI'), node('p', message.text));
    history.append(row);
  }
  history.scrollTop = history.scrollHeight;
  const canContinue = conversation.status === 'REQUIRED' && Boolean(conversation.continuation_token);
  byId('house-clarification-controls').hidden = !canContinue;
  byId('house-clarification-input').disabled = !canContinue || houseClarificationBusy;
  byId('house-clarification-send').disabled = !canContinue || houseClarificationBusy;
  byId('house-clarification-send').textContent = houseClarificationBusy ? 'Уточнюємо…' : 'Надіслати';
  box.setAttribute('aria-busy', String(houseClarificationBusy));
  byId('house-clarification-error').textContent = '';
  byId('house-clarification-progress').textContent = `Відповідей: ${conversation.turn_count} із ${conversation.max_turns}`;
}

async function submitHouseClarification() {
  const rec = houseAssistantRecommendation;
  if (houseClarificationBusy || houseAssistantStale || !houseAssistantRequestContext || rec?.clarification?.status !== 'REQUIRED') return;
  const input = byId('house-clarification-input');
  const text = input.value.trim();
  if (!text || text.length > 2000) {
    byId('house-clarification-error').textContent = 'Введіть уточнення від 1 до 2000 символів.';
    input.focus(); return;
  }
  const sequence = ++houseAssistantRequestSequence;
  const context = houseAssistantRequestContext;
  houseClarificationBusy = true;
  renderHouseRecommendation(rec);
  try {
    const updated = await api('/api/horary/house-assistant', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Horary-Request': '1'},
      body: JSON.stringify({...JSON.parse(context), clarification: {text, continuation_token: rec.clarification.continuation_token}}),
    });
    if (sequence !== houseAssistantRequestSequence || houseAssistantStale || context !== houseAssistantRequestContext) return;
    houseClarificationBusy = false;
    houseAssistantRecommendation = updated;
    input.value = '';
    renderHouseRecommendation(updated);
    showHouseAssistantStatus(updated.clarification?.status === 'RESOLVED'
      ? 'Уточнення враховано. Перевірте оновлену рекомендацію перед застосуванням.'
      : updated.clarification?.status === 'REQUIRED' ? 'Потрібне наступне уточнення.' : 'Автоматичне застосування недоступне.');
    if (updated.clarification?.status === 'REQUIRED') input.focus();
  } catch (error) {
    if (sequence !== houseAssistantRequestSequence || houseAssistantStale) return;
    houseClarificationBusy = false;
    renderHouseRecommendation(rec);
    byId('house-clarification-error').textContent = error.message || 'Не вдалося надіслати уточнення. Спробуйте ще раз.';
    input.focus();
  }
}

function renderHouseRecommendation(rec) {
  const card = byId('house-assistant-card'), output = byId('house-assistant-recommendation');
  output.replaceChildren(); card.hidden = false;

  const propositionLabels = {
    PROFIT_OR_GAIN: 'Прибуток / фінансова вигода',
    SUCCESS_OF_ACTION: 'Успіх дії або професійної справи',
    RELATIONSHIP_UNION: 'Стосунки / союз',
    ACQUISITION: 'Отримання або придбання',
    RECOVERY: 'Повернення / відновлення',
    EVENT_OCCURRENCE: 'Подія',
    LOSS_OR_DAMAGE: 'Втрата або шкода',
    AMBIGUOUS: 'Потрібне уточнення',
    UNSUPPORTED_PROPOSITION: 'Непідтримуваний тип питання',
  };
  const sourceLabels = { RADICAL: 'Радикальний дім', DERIVED: 'Похідний дім', AMBIGUOUS: 'Потрібне уточнення', UNSUPPORTED: 'Потрібен вибір або уточнення' };
  const confidenceLabels = { DETERMINISTIC: 'Визначено політикою', HIGH: 'Висока', AMBIGUOUS: 'Потрібне уточнення', UNSUPPORTED: 'Не підтримується' };
  const fields = [
    ['Предмет', rec.matter_role && rec.matter_role !== 'unsupported' ? rec.matter_role : propositionLabels[rec.proposition_type] || 'Не визначено'],
    ['Структура', sourceLabels[rec.house_source] || 'Потрібне уточнення'],
    ['Базовий дім', rec.base_house ? `H${rec.base_house}` : null],
    ['Похідний дім', rec.turned_house ? `${rec.turned_house}-й від базового` : null],
    ['Результат', rec.resulting_radical_house ? `радикальний H${rec.resulting_radical_house}` : (rec.radical_house ? `радикальний H${rec.radical_house}` : null)],
    ['Суб’єкт', rec.semantic_result?.primary_subject?.name || rec.subject_perspective?.subject_name || rec.entity_type],
    ['Контрагент', rec.semantic_result?.counterparty?.name || rec.semantic_result?.counterparty?.role || null],
  ];
  fields.forEach(([title, value]) => { if (value !== null && value !== undefined) output.append(node('p', `${title}: ${value}`)); });
  const doctrineChoices = [
    ['WILLIAM_LILLY', 'Вільям Ліллі — основна доктрина', rec.lilly_house_recommendation],
    ['JOHN_FRAWLEY', 'Джон Фроулі — контрольна доктрина', rec.frawley_house_recommendation],
  ];
  if (rec.lilly_house_recommendation || rec.frawley_house_recommendation) {
    const doctrineBox = node('section', undefined, 'doctrine-recommendations');
    doctrineBox.append(node('h3', 'Окремі доктринальні рекомендації', 'subheading'));
    for (const [key, label, result] of doctrineChoices) {
      if (!result || typeof result !== 'object') continue;
      const block = node('div', undefined, 'doctrine-recommendation');
      block.append(node('h4', label));
      block.append(node('p', `Статус: ${result.status || 'UNRESOLVED'}`));
      if (result.base_house) block.append(node('p', `База H${result.base_house}; ${result.turned_house || 8}-й від неї → H${result.radical_house ? `H${result.radical_house}` : '—'}.`));
      if (result.explanation) block.append(node('p', result.explanation, 'hint'));
      if (result.rule_identifier) block.append(node('p', `Правило: ${result.rule_identifier}`, 'hint'));
      const choose = node('button', key === (rec.selected_frontend_doctrine || 'WILLIAM_LILLY') ? 'Обрано' : 'Вибрати', 'secondary-action');
      choose.type = 'button'; choose.disabled = key === (rec.selected_frontend_doctrine || 'WILLIAM_LILLY') || result.apply_allowed === false;
      choose.addEventListener('click', () => {
        houseAssistantRecommendation = {...houseAssistantRecommendation, selected_frontend_doctrine: key, manual_override: key !== 'WILLIAM_LILLY'};
        renderHouseRecommendation(houseAssistantRecommendation);
      });
      block.append(choose); doctrineBox.append(block);
    }
    output.append(doctrineBox);
  }
  const formBindings = rec.proposition_type === 'ARMED_CONTACT_BETWEEN_SIDES'
    ? []
    : (rec.role_bindings || []);
  for (const binding of formBindings) {
    if (binding?.binding_scope && binding.binding_scope !== 'FORM') continue;
    const house = binding.radical_house || binding.house;
    if (house && binding.entity) output.append(node('p', `${binding.entity}: радикальний H${house}`));
  }
  for (const binding of rec.supporting_role_bindings || []) {
    const house = binding.radical_house || binding.house;
    if (house && binding.entity) output.append(node('p', `${binding.entity}: підтримувальний радикальний H${house}`));
  }
  if (rec.doctrine_fallback_triggered) {
    output.append(node('p', 'DOCTRINE PROPOSAL — NOT CERTIFIED', 'hint'));
    for (const binding of rec.doctrine_proposal_bindings || []) {
      if (binding.house) output.append(node('p', `${binding.role || 'Роль'}: ${binding.entity || '—'} → радикальний H${binding.house}`));
    }
    if (rec.doctrine_proposal_sources?.length) {
      output.append(node('p', `Джерела для review: ${rec.doctrine_proposal_sources.join(', ')}`, 'hint'));
    }
  }
  if (rec.explanation) output.append(node('p', rec.explanation));
  if (rec.ambiguity_notes && rec.ambiguity_notes.length) output.append(node('p', rec.ambiguity_notes.join(' '), 'hint'));
  if (Array.isArray(rec.alternatives) && rec.alternatives.length) {
    output.append(node('h3', 'Допустимі варіанти структури', 'subheading'));
    for (const alternative of rec.alternatives) {
      if (!alternative || typeof alternative !== 'object') continue;
      const label = alternative.label || alternative.id || 'Варіант';
      const status = alternative.status ? ` [${alternative.status}]` : '';
      const houses = alternative.base_house
        ? ` База H${alternative.base_house}; ${alternative.turned_house || 8}-й від неї → H${alternative.resulting_radical_house ? `H${alternative.resulting_radical_house}` : '—'}.`
        : '';
      const approval = alternative.requires_owner_approval ? ' Потрібне окреме підтвердження; автоматичне застосування вимкнене.' : '';
      output.append(node('p', `${label}${status}.${houses}${approval}`, 'hint'));
    }
  }
  const selectedMode = document.querySelector('[name="house-mode"]:checked')?.value;
  const selectedHouse = selectedMode === 'TURNED'
    ? (Number(byId('reference-house').value) && Number(byId('turned-house').value) ? `H${byId('reference-house').value} → ${byId('turned-house').value}-й` : null)
    : (byId('radical-house').value ? `H${byId('radical-house').value}` : null);
  const recommendedHouse = rec.resulting_radical_house ? `H${rec.resulting_radical_house}` : rec.radical_house ? `H${rec.radical_house}` : null;
  if (houseSelectionSource === 'MANUAL' && selectedHouse && recommendedHouse && selectedHouse !== recommendedHouse) {
    output.append(node('p', `Ви вручну обрали ${selectedHouse}. AI рекомендує ${recommendedHouse}; ручний вибір не змінено.`, 'hint'));
  }
  renderHouseClarification(rec);
  const armedContactBinding = armedContactHouseBinding(rec);
  const certifiedMultiRoleBinding = certifiedMultiRoleHouseBinding(rec);

  const applicable = houseRecommendationReady(rec) && (
    rec.house_source === 'RADICAL' ||
    rec.house_source === 'DERIVED' ||
    Boolean(certifiedMultiRoleBinding) ||
    Boolean(armedContactBinding)
  );

  const apply = byId('house-assistant-apply');

  // A backend-certified multi-role result may contain several radical
  // houses and therefore has no single top-level radical house to copy
  // into the manual selector. The frontend accepts the certified binding
  // as a whole and does not invent or collapse its houses.
  const multiRoleBindingReady = Boolean(certifiedMultiRoleBinding);

  apply.disabled = !applicable || houseAssistantStale || houseClarificationBusy;
  apply.hidden = !applicable && !rec.clarification;
  byId('house-assistant-reject').textContent = applicable ? 'Не застосовувати' : 'Закрити';
  naturalScaleRecommendation = rec.recommended_natural_scale || null;
  const semanticStatus = rec.semantic_status || (rec.house_source === 'AMBIGUOUS' ? 'SEMANTICALLY_UNCLEAR' : 'HOUSE_RECOMMENDATION_READY');
  const providerRejected = rec.reason_codes?.includes('PROVIDER_RESPONSE_REJECTED');
  const semanticMessage = providerRejected
    ? 'Відповідь AI не пройшла перевірку безпеки. Детерміновані дані не змінено; виберіть дім вручну.'
    : rec.doctrine_fallback_triggered
    ? 'Семантичну структуру визначено, але сертифікованої доктрини будинку ще немає. Пропозиція доступна лише для review; Apply вимкнено.'
    : semanticStatus === 'HOUSE_DOCTRINE_UNRESOLVED'
    ? 'Предмет питання розпізнано, але поточна доктрина не має сертифікованого правила автоматичного вибору дому. Виберіть дім вручну або доповніть доктрину.'
    : semanticStatus === 'PERSPECTIVE_REQUIRED'
      ? 'Потрібно визначити, з позиції якої сторони поставлено питання.'
      : semanticStatus === 'HOUSE_BINDING_READY'
        ? (certifiedMultiRoleBinding
            ? 'Сертифіковане рольове зв’язування домів готове до застосування.'
            : 'Рольове зв’язування домів визначено, але воно недоступне для автоматичного застосування.')
      : semanticStatus === 'SEMANTICALLY_UNCLEAR'
        ? 'Потрібно уточнити предмет питання.'
        : '';
  byId('house-resolution-summary').textContent = armedContactBinding
    ? 'H1/H7 збережено як evidence для armed-contact evaluator; вони не є form bindings і не застосовуються до полів дому.'
    : certifiedMultiRoleBinding
      ? 'Backend повернув сертифіковане рольове зв’язування кількох домів. Воно застосовується без зведення до одного вигаданого радикального дому.'
    : rec.house_source === 'DERIVED'
      ? `${rec.matter_role || 'Предмет'}: базовий дім H${rec.base_house}, ${rec.turned_house}-й від нього → радикальний H${rec.resulting_radical_house}.`
      : rec.house_source === 'RADICAL'
        ? `${rec.matter_role || 'Предмет'} → радикальний H${rec.resulting_radical_house}.`
        : semanticMessage;
  byId('semantic-status').textContent = `Timing intent: ${rec.timing_intent}. ${semanticMessage || 'Структуру визначено за поточною policy.'}`;
  const scaleBox = byId('natural-scale-recommendation');
  const scaleApply = byId('natural-scale-apply');
  if (naturalScaleRecommendation && rec.timing_requested) {
    const labels = {VERY_SHORT:'Дуже коротка справа', SHORT:'Коротка справа', MEDIUM:'Середня за тривалістю справа', LONG:'Тривала справа', VERY_LONG:'Дуже тривала справа'};
    scaleBox.textContent = `Рекомендований природний масштаб: ${labels[naturalScaleRecommendation]}. ${rec.natural_scale_reason || ''} Рекомендація не застосовується автоматично.`;
    scaleBox.hidden = false; scaleApply.hidden = false;
  } else { scaleBox.hidden = true; scaleApply.hidden = true; }

  renderArmedContactPerspective(rec);
}
let subjectHousePolicy = {};
// Keep the operator-controlled base-house selector usable even when the
// relationship policy is loaded asynchronously or the form is revisited.
// The value is deliberately preserved; no house is inferred here.
function ensureSubjectBaseHouseOptions() {
  const select = byId('subject-base-house');
  if (!select || typeof select.append !== 'function') return;
  const existing = new Set([...select.options || []].map(option => String(option.value)));
  for (let house = 1; house <= 12; house++) {
    if (existing.has(String(house))) continue;
    const option = node('option', `H${house}`);
    option.value = String(house);
    select.append(option);
  }
}
api('/api/horary/subject-relationships').then(policy => { subjectHousePolicy = policy; updateSubjectControls(); }).catch(() => {});
function updateSubjectControls() {
  ensureSubjectBaseHouseOptions();
  const perspective = byId('questioner-perspective').value;
  const selectedSubjectMode = document.querySelector('[name="subject-mode"]:checked')?.value;
  const otherPerson = selectedSubjectMode
    ? selectedSubjectMode === 'OTHER_PERSON'
    : Boolean(byId('subject-enabled').checked) || perspective === 'THIRD_PERSON_SUBJECT';
  const nonPerson = selectedSubjectMode === 'OTHER';
  const other = otherPerson;
  byId('subject-enabled').checked = otherPerson;
  byId('subject-enabled').disabled = true;
  byId('subject-section').hidden = false;
  byId('subject-controls').hidden = !other;
  byId('subject-entity-hint-wrap').hidden = !nonPerson;
  byId('subject-entity-hint').disabled = !nonPerson;
  byId('subject-mode-querent').checked = !other;
  byId('subject-mode-other').checked = otherPerson;
  byId('subject-mode-nonperson').checked = nonPerson;
  const role = byId('subject-querent-role');
  role.disabled = true;
  if (perspective === 'CLIENT_IS_QUERENT') role.value = 'CLIENT';
  if (perspective === 'ASTROLOGER_IS_QUERENT') role.value = 'ASTROLOGER';
  const mapped = subjectHousePolicy[byId('subject-relationship').value];
  byId('subject-name').disabled = !otherPerson;
  byId('subject-relationship').disabled = !otherPerson;
  byId('subject-base-house').disabled = !otherPerson || Boolean(mapped);
  byId('subject-querent-role').required = false;
  // These fields establish doctrine readiness, not chart input validity.
  byId('subject-name').required = false;
  byId('subject-relationship').required = false;
  byId('subject-base-house').required = false;
  if (!other) {
    byId('subject-name').value = '';
    byId('subject-relationship').value = '';
    byId('subject-base-house').value = '';
  }
  if (otherPerson && mapped) byId('subject-base-house').value = String(mapped);
  byId('subject-base-house-wrap').hidden = !otherPerson || Boolean(mapped);
  updateQuerentLabel();
}
function updateQuerentLabel() {
  const label = byId('querent-name-label');
  if (!label) return;
  const role = byId('questioner-perspective').value;
  const title = role === 'CLIENT_IS_QUERENT'
    ? 'Ім’я людини, яка ставить питання (ім’я клієнта)'
    : role === 'ASTROLOGER_IS_QUERENT'
      ? 'Ім’я людини, яка ставить питання (ім’я астролога)'
      : 'Ім’я людини, яка ставить питання';
  label.textContent = title;
}
function selectedSubjectMode() {
  const value = document.querySelector('[name="subject-mode"]:checked')?.value;
  return value === 'QUERENT' ? 'SELF' : (value || 'SELF');
}
function showSubjectClarification() {
  byId('subject-mode-other').checked = true;
  byId('subject-mode-nonperson').checked = false;
  byId('subject-querent-role').value = byId('questioner-perspective').value === 'CLIENT_IS_QUERENT' ? 'CLIENT' : 'ASTROLOGER';
  updateSubjectControls();
  byId('subject-name').focus();
}
function looksLikeUnresolvedSubject(question) {
  const temporal = new Set(['Коли', 'Через', 'Скільки', 'Як', 'Чи', 'На', 'Протягом', 'За', 'У', 'В']);
  const named = [...question.matchAll(/\b[А-ЯІЇЄҐA-Z][а-яіїєґa-z]+\b/g)].some(match => !temporal.has(match[0]));
  return named || /\b(?:він|вона|вони|партнер|клієнт|дружина|чоловік|дитина)\b/i.test(question);
}
function subjectPerspective() {
  const selectedMode = selectedSubjectMode();
  const namedPerson = Boolean(byId('subject-name')?.value.trim());
  const mode = selectedMode === 'OTHER' && namedPerson
    ? 'OTHER_PERSON'
    : selectedMode;
  if (mode === 'OTHER') return null;
  const other = mode === 'OTHER_PERSON';
  const perspective = byId('questioner-perspective').value;
  const role = {CLIENT_IS_QUERENT: 'CLIENT', ASTROLOGER_IS_QUERENT: 'ASTROLOGER'}[perspective]
    || (perspective === 'THIRD_PERSON_SUBJECT' ? byId('subject-querent-role').value : 'UNRESOLVED');
  const querentName = byId('querent-name').value.trim() || (role === 'CLIENT' ? byId('client-name').value.trim() : null);
  if (!other) return {
    questioner_perspective: byId('questioner-perspective').value,
    querent_role: role, querent_name: querentName || null, subject_name: querentName || null,
    relationship: null, subject_base_house: 1, source: 'QUESTIONER_PERSPECTIVE', explicit: true,
    accepted: role !== 'UNRESOLVED', reason: 'Питання явно належить самому кверенту.',
  };
  const baseField = byId('subject-base-house');
  const rawBase = String(baseField?.value || '').trim();
  const parsedBase = rawBase === '' ? null : Number(rawBase);
  const validBase = Number.isInteger(parsedBase) && parsedBase >= 1 && parsedBase <= 12;
  const base = validBase ? parsedBase : null;
  if (rawBase !== '' && !validBase) {
    console.error('C154-F41 INVALID SUBJECT BASE HOUSE', {
      value: rawBase,
      selectedSubjectMode: mode,
    });
  }
  const subjectName = byId('subject-name').value.trim() || null;
  const relationship = byId('subject-relationship').value || null;
  return {
    questioner_perspective: byId('questioner-perspective').value,
    querent_role: role, querent_name: querentName || null,
    subject_name: subjectName,
    // OTHER is an explicit form distinction from the querent, not a
    // relationship inference. It keeps identity authoritative while leaving
    // house doctrine unresolved until a certified relationship/base is given.
    relationship: relationship || (subjectName ? 'OTHER' : null), subject_base_house: base, base_house_source: base ? 'EXPLICIT_BASE_HOUSE' : null,
    source: 'EXPLICIT_ASTROLOGER_SELECTION', explicit: true,
    accepted: Boolean(base && role !== 'UNRESOLVED' && subjectName),
    perspective_resolved: Boolean(role !== 'UNRESOLVED' && subjectName),
    reason: base === null
      ? (rawBase === '' ? 'BASE_HOUSE_NOT_SELECTED' : 'INVALID_BASE_HOUSE')
      : 'Особу та базовий дім явно визначено астрологом.',
  };
}
function invalidateSubjectRecommendation() {
  houseAssistantRequestSequence++;
  houseAssistantRequestContext = null;
  houseClarificationBusy = false;
  if (appliedClarifiedQuestion && byId('clarified-question').value === appliedClarifiedQuestion) byId('clarified-question').value = '';
  appliedClarifiedQuestion = null;
  houseAssistantStale = true; houseAssistantRecommendation = null;
  houseSelectionSource = 'MANUAL';
  byId('house-assistant-apply').disabled = true;
  byId('house-assistant-card').hidden = true;
}

function activeSubjectEntityHint() {
  return selectedSubjectMode() === 'OTHER'
    ? (byId('subject-entity-hint').value.trim() || null)
    : null;
}
for (const id of ['questioner-perspective', 'subject-enabled', 'subject-mode-querent', 'subject-mode-other', 'subject-mode-nonperson', 'subject-querent-role', 'querent-name', 'subject-name', 'subject-relationship', 'subject-base-house', 'subject-entity-hint', 'client-name']) {
  const handleSubjectStateChange = () => {
    if (id === 'subject-relationship') byId('subject-base-house').value = '';
    updateSubjectControls(); invalidateSubjectRecommendation();
  };
  byId(id).addEventListener('input', handleSubjectStateChange);
  // Native selects reliably emit `change`; retaining `input` supports the
  // existing test harness and browsers that emit both events.
  if (id === 'subject-base-house' || id === 'subject-relationship') {
    byId(id).addEventListener('change', handleSubjectStateChange);
  }
}
for (const id of ['client-name', 'client-city', 'client-country']) {
  byId(id)?.addEventListener('input', () => { activeClientId = null; });
}
for (const id of ['subject-mode-querent', 'subject-mode-other', 'subject-mode-nonperson']) byId(id).addEventListener('change', () => {
  updateSubjectControls(); invalidateSubjectRecommendation();
});
updateSubjectControls();

byId('question').addEventListener('input', () => {
  clearArmedContactPerspective();
  invalidateSubjectRecommendation();
});

async function requestHouseRecommendation() {
  const question = byId('question').value.trim();
  if (!question) { localError('Спочатку введіть хорарне питання.'); return; }
  const selectedMode = selectedSubjectMode();
  const relationship = byId('subject-relationship')?.value || '';
  const subjectName = byId('subject-name')?.value.trim() || '';
  const selectedBaseHouse = Number(byId('subject-base-house')?.value) || null;
  // Let House Assistant inspect unrelated named people before requiring an
  // optional expert house override. Backend doctrine gates remain authoritative.
  const requestIdentity = JSON.stringify({question, questioner_perspective: byId('questioner-perspective').value, subject_mode: (selectedSubjectMode() === 'OTHER' && byId('subject-name')?.value.trim() ? 'OTHER_PERSON' : selectedSubjectMode()), subject_perspective: subjectPerspective(), subject_entity_hint: activeSubjectEntityHint(), armed_contact_home_side: armedContactHomeSide || null, known_subject_role: ['RULER','FOREIGN_RULER','UNRELATED_NAMED_PERSON'].includes(relationship) ? relationship : null});
  const sequence = ++houseAssistantRequestSequence;
  houseAssistantRequestContext = requestIdentity;
  houseClarificationBusy = false;
  byId('house-clarification-input').value = '';
  houseAssistantStale = false; houseAssistantRecommendation = null;
  byId('house-assistant-card').hidden = true; showHouseAssistantStatus('Аналізуємо структуру питання…');
  try {
    const rec = await api('/api/horary/house-assistant', {method:'POST', headers:{'Content-Type':'application/json','X-Horary-Request':'1'}, body: requestIdentity});
  if (sequence !== houseAssistantRequestSequence || houseAssistantStale || requestIdentity !== JSON.stringify({question: byId('question').value.trim(), questioner_perspective: byId('questioner-perspective').value, subject_mode: (selectedSubjectMode() === 'OTHER' && byId('subject-name')?.value.trim() ? 'OTHER_PERSON' : selectedSubjectMode()), subject_perspective: subjectPerspective(), subject_entity_hint: activeSubjectEntityHint(), armed_contact_home_side: armedContactHomeSide || null, known_subject_role: ['RULER','FOREIGN_RULER','UNRELATED_NAMED_PERSON'].includes(byId('subject-relationship').value) ? byId('subject-relationship').value : null})) return;
    houseAssistantRecommendation = rec; renderHouseRecommendation(rec);
    // C89: a complete certified multi-role binding is deterministic input,
    // not a request for another user confirmation. Apply the existing
    // binding path immediately; it preserves all role-owned houses.
    if (!rec.clarification && rec.clarification_required === false && certifiedMultiRoleHouseBinding(rec)) {
      applyHouseRecommendation();
    }
    const semanticStatus = rec.semantic_status || (rec.house_source === 'AMBIGUOUS' ? 'SEMANTICALLY_UNCLEAR' : 'HOUSE_RECOMMENDATION_READY');
    showHouseAssistantStatus(
      rec.reason_codes?.includes('PROVIDER_RESPONSE_REJECTED')
        ? 'Відповідь AI не пройшла перевірку безпеки. Виберіть дім вручну.'
        : semanticStatus === 'HOUSE_DOCTRINE_UNRESOLVED'
        ? 'Предмет питання розпізнано, але для нього немає сертифікованого автоматичного правила дому.'
        : semanticStatus === 'PERSPECTIVE_REQUIRED'
          ? 'Потрібно уточнити perspective: хто є кверентом або фізичним суб’єктом питання.'
          : semanticStatus === 'SEMANTICALLY_UNCLEAR'
            ? 'Потрібно уточнити предмет питання.'
        : rec.house_source === 'UNSUPPORTED'
          ? 'АІ не може сформувати підтримувану структуру дому для цього питання.'
          : 'Перевірте рекомендацію перед застосуванням.'
    );
    if (!rec.clarification && rec.house_source === 'AMBIGUOUS' && rec.reason_codes?.includes('PERSPECTIVE_REQUIRED')) showSubjectClarification();
    return rec;
  } catch (e) {
    if (sequence !== houseAssistantRequestSequence || houseAssistantStale) return null;
    byId('house-assistant-card').hidden = true;
    if (e.code === 'PERSPECTIVE_REQUIRED') {
      showSubjectClarification();
      showHouseAssistantStatus('Потрібно уточнити особу або предмет питання. Система не вгадує дім за іменем.');
    } else if (e.code === 'AI_EXPLANATION_PROVIDER_UNAVAILABLE') {
      showHouseAssistantStatus('House Assistant наразі недоступний. Ви можете продовжити з ручним вибором дому.');
    } else {
      byId('house-advanced').open = true;
      showHouseAssistantStatus(`Помилка House Assistant: ${String(e.code || 'UNKNOWN_ERROR')}. ${String(e.message || '')} Ручний вибір дому залишається доступним.`);
    }
    return null;
  }
}
function applyHouseRecommendation() {
  const rec = houseAssistantRecommendation;

  if (!rec || houseAssistantStale || houseClarificationBusy || !houseRecommendationReady(rec)) return;

  if (rec.clarification?.clarified_question) {
    appliedClarifiedQuestion = rec.clarification.clarified_question;
    byId('clarified-question').value = appliedClarifiedQuestion;
  }

  const multiRoleBinding = certifiedMultiRoleHouseBinding(rec);

  const conflictBinding = armedContactHouseBinding(rec);
  if (conflictBinding) {
    acceptedMultiRoleHouseBinding = {
      bindings: [conflictBinding.h1, conflictBinding.h7],
      source: 'BACKEND_CERTIFIED_CONFLICT_SIDE_BINDING',
    };
    houseSelectionSource = 'AI_RECOMMENDED_ACCEPTED';
    // Commit the certified role bindings to the same visible form state used
    // by the calculation request.  The binding itself remains authoritative;
    // this only mirrors its already-certified houses into the UI controls.
    const turnedMode = document.querySelector(
      '[name="house-mode"][value="TURNED"]'
    );
    if (!turnedMode) return;
    turnedMode.checked = true;
    houseMode();
    byId('reference-house').value = String(conflictBinding.h1.house);
    byId('turned-house').value = String(conflictBinding.h7.house);
    byId('reference-house').dispatchEvent(new Event('input', {bubbles: true}));
    byId('turned-house').dispatchEvent(new Event('input', {bubbles: true}));
    byId('house-resolution-summary').textContent =
      `Застосовано рольові доми: ${conflictBinding.h1.entity || 'HOME_SIDE'} → H1 · ${conflictBinding.h7.entity || 'OPPOSING_SIDE'} → H7`;
    showHouseAssistantStatus('Рекомендацію застосовано. HOME_SIDE та OPPOSING_SIDE передано як H1/H7.');
    return;
  }

  if (multiRoleBinding) {
    acceptedMultiRoleHouseBinding = multiRoleBinding;
    houseSelectionSource = 'AI_RECOMMENDED_ACCEPTED';

    const bindings = Array.isArray(multiRoleBinding.bindings)
      ? multiRoleBinding.bindings
      : [];

    if (bindings.length !== 2) {
      acceptedMultiRoleHouseBinding = null;
      showHouseAssistantStatus(
        'Сертифіковане рольове зв’язування не містить рівно двох домів. Автоматичне застосування зупинено.'
      );
      return;
    }

    const firstHouse = Number(bindings[0]?.house);
    const secondHouse = Number(bindings[1]?.house);

    if (
      !Number.isInteger(firstHouse) || firstHouse < 1 || firstHouse > 12 ||
      !Number.isInteger(secondHouse) || secondHouse < 1 || secondHouse > 12
    ) {
      acceptedMultiRoleHouseBinding = null;
      showHouseAssistantStatus(
        'Сертифіковані рольові доми мають некоректні значення. Автоматичне застосування зупинено.'
      );
      return;
    }

    const radicalMode = document.querySelector(
      '[name="house-mode"][value="RADICAL"]'
    );
    radicalMode.checked = true;
    houseMode();
    // The role bindings are independent radical houses and are transported in
    // subject_entity_v2_1. Do not mirror them into TURNED controls, which would
    // change their meaning to a derived-house calculation.
    byId('radical-house').value = '1';
    byId('radical-house').dispatchEvent(new Event('input', {bubbles: true}));

    const summary = bindings
      .map(binding => `${binding.entity || binding.role || 'ROLE'} → H${binding.house}`)
      .join(' · ');

    byId('house-resolution-summary').textContent =
      `Застосовано рольові доми: ${summary}`;

    showHouseAssistantStatus(
      'Рекомендацію застосовано. Незалежні рольові доми передано разом із семантичною пропозицією.'
    );
    return;
  }

  if (!['RADICAL', 'DERIVED'].includes(rec.house_source)) return;

  acceptedMultiRoleHouseBinding = null;
  document.querySelector(`[name="house-mode"][value="${rec.house_source === 'DERIVED' ? 'TURNED' : 'RADICAL'}"]`).checked = true;
  houseMode();
  if (rec.house_source === 'RADICAL') byId('radical-house').value = String(rec.radical_house);
  else { byId('reference-house').value = String(rec.base_house); byId('turned-house').value = String(rec.turned_house); }
  houseSelectionSource = 'AI_RECOMMENDED_ACCEPTED';
  showHouseAssistantStatus('Рекомендацію застосовано. Ви можете змінити поля вручну.');
}
function inferHorizon(question) {
  const text = question.toLocaleLowerCase('uk');
  const year = text.match(/(?:у|в|до)\s+(20\d{2})\s+роц/);
  if (year) return {mode: 'DEADLINE', deadline: `${year[1]}-12-31T23:59:59`, label: `до кінця ${year[1]} року`};
  if (/(?:до\s+кінця\s+року|цього\s+року|наступного\s+року|до\s+(?:грудня|січня|п'ятниці|завтра|літа)|завтра)/.test(text)) return {mode: 'DEADLINE', deadline: null, label: 'У питанні є явний дедлайн.'};
  const relative = text.match(/(?:протягом|у\s+межах)\s+(\d+(?:[.,]\d+)?)\s+(дн\w*|тиж\w*|місяц\w*|рок\w*)/);
  if (relative) {
    const unit = /дн/.test(relative[2]) ? 'DAY' : /тиж/.test(relative[2]) ? 'WEEK' : null;
    if (unit) return {mode: 'RELATIVE', amount: Number(relative[1].replace(',', '.')), unit, label: `протягом ${relative[1]} ${relative[2]}`};
  }
  return {mode: 'NONE', amount: null, unit: null, deadline: null, label: 'Горизонт у питанні не визначено.'};
}
function updateHorizonFromQuestion(question) {
  const inferred = inferHorizon(question);
  byId('horizon-summary').textContent = inferred.label;
  byId('horizon-mode').value = inferred.mode;
  if (inferred.mode === 'DEADLINE' && inferred.deadline) {
    byId('horizon-deadline').value = inferred.deadline;
  } else if (inferred.mode !== 'DEADLINE') {
    byId('horizon-deadline').value = '';
  }
  if (inferred.mode === 'RELATIVE') {
    byId('horizon-amount').value = inferred.amount;
    byId('horizon-unit').value = inferred.unit;
  } else {
    byId('horizon-amount').value = '';
  }
  setHorizonMode(byId('horizon-mode').value);
  if (inferred.mode === 'DEADLINE' && !inferred.deadline) byId('horizon-deadline').required = false;
  return inferred;
}
byId('house-assistant-open').addEventListener('click', event => { event.preventDefault(); requestHouseRecommendation(); });
byId('house-assistant-apply').addEventListener('click', applyHouseRecommendation);
byId('house-clarification-send').addEventListener('click', submitHouseClarification);
byId('house-clarification-input').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault(); submitHouseClarification();
  }
});
byId('house-assistant-reject').addEventListener('click', () => { byId('house-assistant-card').hidden = true; showHouseAssistantStatus('Рекомендацію не застосовано.'); });
byId('change-moment').addEventListener('click', () => {
  const details = byId('moment-details'); details.open = !details.open;
  if (details.open) byId('chart-city').focus();
});
byId('frawley-preset').addEventListener('change', () => {
  const values = byId('frawley-preset').value.split(',');
  if (values.length !== 3) return;
  ['frawley-short', 'frawley-middle', 'frawley-long'].forEach((id, index) => { byId(id).value = values[index]; });
});
byId('natural-scale-apply').addEventListener('click', () => {
  if (!naturalScaleRecommendation) return;
  byId('natural-scale').value = naturalScaleRecommendation;
  naturalScaleSource = 'ACCEPTED_AI_RECOMMENDATION';
  byId('natural-scale-recommendation').textContent += ' Застосовано.';
});
byId('natural-scale').addEventListener('change', () => {
  naturalScaleSource = byId('natural-scale').value ? 'EXPLICIT_ASTROLOGER_SELECTION' : null;
});
byId('question').addEventListener('input', () => {
  updateHorizonFromQuestion(byId('question').value);
  if (naturalScaleSource === 'ACCEPTED_AI_RECOMMENDATION') { byId('natural-scale').value = ''; naturalScaleSource = null; }
  if (!houseAssistantRecommendation) return;
  houseAssistantStale = true; byId('house-assistant-apply').disabled = true;
  if (houseSelectionSource === 'AI_RECOMMENDED_ACCEPTED') houseSelectionSource = 'MANUAL';
  showHouseAssistantStatus('Питання змінено. Попередня рекомендація застаріла; запустіть аналіз ще раз.');
});
for (const id of ['radical-house', 'reference-house', 'turned-house']) byId(id).addEventListener('change', () => {
  // A manual house edit supersedes any earlier House Assistant response.
  // Retaining that response would send stale HOUSE_DOCTRINE_UNRESOLVED or
  // certified role bindings into calculate() and mask the Engine diagnostics.
  houseSelectionSource = 'MANUAL';
  houseAssistantStale = true;
  houseAssistantRecommendation = null;
  acceptedMultiRoleHouseBinding = null;
  byId('house-assistant-apply').disabled = true;
});
for (const radio of document.querySelectorAll('[name="house-mode"]')) radio.addEventListener('change', () => {
  houseMode();
  houseSelectionSource = 'MANUAL';
  houseAssistantStale = true;
  houseAssistantRecommendation = null;
  acceptedMultiRoleHouseBinding = null;
  byId('house-assistant-apply').disabled = true;
});
function tab(mode, focus = false) {
  for (const key of ['new', 'retrieve']) {
    const active = key === mode;
    byId(`${key}-tab`).setAttribute('aria-selected', String(active));
    byId(`${key}-tab`).tabIndex = active ? 0 : -1;
    byId(`${key}-panel`).hidden = !active;
  }
  if (focus) byId(`${mode}-tab`).focus();
}
async function api(path, options = {}) {
  const response = await fetch(path, {credentials: 'same-origin', cache: 'no-store', ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw {
    code: data.code || (response.status === 401 ? 'HORAR_AUTH_REQUIRED' : 'UNKNOWN'),
    status: response.status, message: data.message, detail: data.detail || data.errors,
    engine_candidate_status: data.engine_candidate_status,
  };
  return data;
}
function updateTimingJudgmentVisibility(analysis) {
  const section = byId('timing-judgment-section');
  if (!section) return;
  const branches = analysis?.timing_system_results || {};
  const records = [...(branches.lilly || []), ...(branches.frawley || [])];
  const needs = records.some(item => String(item.status || '').includes('REQUIRES_JUDGMENT'))
    || String(analysis?.timing_answer?.status || '').includes('REQUIRES_JUDGMENT');
  section.hidden = !needs;
  if (needs) {
    const labels = records.filter(item => String(item.status || '').includes('REQUIRES_JUDGMENT'))
      .map(item => item.system === 'LILLY' ? 'Ліллі' : item.system === 'FRAWLEY' ? 'Фроулі' : item.system)
      .filter(Boolean);
    section.querySelector('legend').textContent = `06 · Потрібне уточнення: ${[...new Set(labels)].join(' та ')}`;
  }
}
async function run(action, progress) {
  if (busy) return;
  busy = true; byId('calculate').disabled = byId('load-analysis').disabled = true;
  byId('progress').hidden = false; byId('progress-text').textContent = progress;
  error.hidden = true; byId('result').hidden = true; byId('empty-state').hidden = true;
  byId('result').setAttribute('aria-busy', 'true');
  try {
    const response = await action();
    if (response.client_id) activeClientId = response.client_id;
    if (response.question_status !== 'CANNOT_DETERMINE') pendingMatterIdentityChoice = null;
    if (response.question_status === 'CANNOT_DETERMINE' && response.clarification?.question) {
      // A pending identity has no authoritative judgment. Keep the raw chart
      // in the API/debug response, but never render it as the primary answer.
      const notice = node('p', response.clarification.question);
      notice.className = 'neutral-note';
      const choices = document.createElement('select');
      choices.id = 'matter-identity-choice';
      choices.setAttribute('aria-label', 'Стан питання');
      const labels = {
        SAME_UNCHANGED_MATTER: 'Те саме питання, обставини не змінилися',
        CHANGED_CIRCUMSTANCES: 'Обставини змінилися / нова спроба',
        DIFFERENT_EXAM: 'Інший іспит', NOT_SURE: 'Не впевнена / не впевнений',
      };
      for (const choice of (response.clarification.choices || [])) {
        const option = node('option', labels[choice] || choice); option.value = choice; choices.append(option);
      }
      choices.addEventListener('change', () => { pendingMatterIdentityChoice = choices.value; });
      pendingMatterIdentityChoice = choices.value || null;
      const wrap = document.createElement('div'); wrap.className = 'matter-identity-clarification';
      wrap.append(notice, choices);
      byId('result').replaceChildren(wrap);
      byId('result').hidden = false;
      return;
    }
    // C147B separates a mathematically valid repeat calculation from the
    // authoritative matter judgment.  Render the predecessor as the primary
    // answer while retaining the new raw response in the API payload.
    const repeatedSnapshot = response.question_status === 'REPEATED_SAME_MATTER'
      ? response.authoritative_judgment?.snapshot : null;
    const result = repeatedSnapshot || response.analysis || response;
    if (result.status !== 'COMPLETED_ANALYSIS' || !hashPattern.test(result.analysis_sha256) || result.analysis.schema_version !== '1.0') throw {code: 'UNKNOWN'};
    renderAnalysis(byId('result'), result);
    if (response.question_status === 'REPEATED_SAME_MATTER') {
      const notice = node('p', 'Це питання визначено як те саме незмінене хорарне питання. Показано попереднє авторитетне судження; новий розрахунок збережено лише як технічний.');
      notice.className = 'neutral-note';
      byId('result').prepend(notice);
    }
    updateTimingJudgmentVisibility(result.analysis);
    const timingBranches = result.analysis && result.analysis.timing_system_results;
    const firstRoute = timingBranches && timingBranches.lilly && timingBranches.lilly[0] && timingBranches.lilly[0].route_id;
    if (firstRoute && !byId('timing-route-id').value) byId('timing-route-id').value = firstRoute;
    if (timingBranches) byId('calculate').textContent = 'Перерахувати з цими судженнями';
    byId('analysis-hash').value = result.analysis_sha256;
    history.replaceState(null, '', `/horary?analysis=${result.analysis_sha256}`);
  } catch (e) {
    if (e.code === 'HORAR_ANALYSIS_NOT_FOUND' && new URLSearchParams(location.search).has('analysis')) {
      history.replaceState(null, '', '/horary');
      tab('new');
    }
    renderError(error, e);
  }
  finally {
    busy = false; byId('calculate').disabled = byId('load-analysis').disabled = false;
    byId('progress').hidden = true; byId('result').setAttribute('aria-busy', 'false');
  }
}
// HORAR_THREE_HOUSE_FRONTEND_V1
// Optional control, inserted into the existing form without changing its template.
const houseComparisonControl = document.createElement('label');
houseComparisonControl.className = 'neutral-note';
const houseComparisonCheckbox = document.createElement('input');
houseComparisonCheckbox.type = 'checkbox';
houseComparisonCheckbox.id = 'include-house-system-comparison';
houseComparisonCheckbox.checked = false;
houseComparisonControl.append(
  houseComparisonCheckbox,
  document.createTextNode(' Порівняти Regiomontanus, Placidus і Whole Sign')
);
const horaryCalculateButton = byId('calculate');
horaryCalculateButton.parentNode.insertBefore(houseComparisonControl, horaryCalculateButton);
byId('analysis-form').addEventListener('submit', async event => {
  event.preventDefault(); if (busy) return;
  if (!event.currentTarget.reportValidity()) { localError('Перевірте дані клієнта, моменту питання та дому.'); return; }
  if (!byId('question').value.trim()) { localError('Введіть ваше хорарне питання.'); return; }
  updateHorizonFromQuestion(byId('question').value.trim());
  if (timeSource() === 'MANUAL' && (timeError || !occurrences.length)) { localError(timeError || 'Введіть повні дату, час і часовий пояс питання.'); return; }
  if (!resolvedLocation || !byId('latitude').value || !byId('longitude').value || !byId('timezone').value) { localError('Не вдалося визначити координати місця хорарного запиту. Уточніть місто та країну.'); return; }
  if (!requireHouseSelection()) return;
  let selected;
  try {
    selected = timeSource() === 'SERVER_NOW' ? serverLocalPlaceholder(byId('timezone').value.trim()) : (occurrences.length === 1 ? occurrences[0].datetime : byId('occurrence').value);
  } catch (e) { localError(e.message); return; }
  if (!selected) { localError('Виберіть раніший або пізніший варіант цього повторюваного місцевого часу.'); return; }
  const house = selectedHousePayload() || acceptedMultiRoleCalculationHouse();

  // The semantic result is the authoritative identity for an accepted
  // multi-role recommendation. Do not gate transport on a particular
  // readiness label: HOUSE_BINDING_READY is a valid resolved state too.
  const acceptedSubjectEntityV21 =
    houseSelectionSource === 'AI_RECOMMENDED_ACCEPTED'
    && !houseAssistantStale
    && acceptedMultiRoleHouseBinding
      ? (houseAssistantRecommendation?.semantic_result
        || houseAssistantRecommendation?.subject_entity_v2_1
        || null)
      : null;

  const isoOptional = id => byId(id).value ? new Date(byId(id).value).toISOString() : null;
  const routeIds = byId('timing-route-id').value.split(',').map(value => value.trim()).filter(Boolean);
  const timingUnit = id => byId(id).value || null;
  const lillyTiming = routeIds.length && (byId('lilly-accepted').checked || byId('lilly-unit').value || byId('lilly-matter-scale').value) ? routeIds.map(routeId => ({
    route_id: routeId,
    matter_scale: byId('lilly-matter-scale').value.trim() || null,
    selected_unit: timingUnit('lilly-unit'),
    selected_range: [],
    mixed_indicator_judgment: byId('lilly-mixed').value.trim() || null,
    source: 'ASTROLOGER_JUDGMENT', accepted: byId('lilly-accepted').checked,
    reason: byId('lilly-reason').value.trim(), doctrine_version: 'HORAR_LILLY_TIMING_DOCTRINE_V1',
  })) : [];
  const frawleyFilled = routeIds.length && (byId('frawley-accepted').checked || byId('frawley-planet').value || byId('frawley-short').value || byId('frawley-middle').value || byId('frawley-long').value);
  const frawleyTiming = frawleyFilled ? routeIds.map(routeId => ({
    route_id: routeId,
    applying_planet: byId('frawley-planet').value.trim() || null,
    applying_planet_source: 'ASTROLOGER_JUDGMENT', applying_planet_accepted: byId('frawley-accepted').checked,
    applying_planet_reason: byId('frawley-reason').value.trim(),
    candidate_unit_range: (byId('frawley-short').value && byId('frawley-middle').value && byId('frawley-long').value) ? {
      short_unit: byId('frawley-short').value, middle_unit: byId('frawley-middle').value, long_unit: byId('frawley-long').value,
      source: 'ASTROLOGER_JUDGMENT', accepted: byId('frawley-accepted').checked, reason: byId('frawley-reason').value.trim(), doctrine_version: 'HORAR_FRAWLEY_TIMING_DOCTRINE_V1',
    } : null,
    volition: {state: byId('frawley-volition').value, source: 'ASTROLOGER_JUDGMENT', accepted: byId('frawley-accepted').checked, reason: byId('frawley-reason').value.trim(), reception_evidence: []},
  })) : [];
  const inferredHorizon = inferHorizon(byId('question').value);
  const perspective = byId('questioner-perspective').value;
  const rawSubjectMode = document.querySelector('[name="subject-mode"]:checked')?.value;
  const subjectMode = rawSubjectMode === 'QUERENT' ? 'SELF' : (rawSubjectMode || 'SELF');
  const subjectEntityV2 = houseAssistantRecommendation && !houseAssistantStale
    && !houseAssistantRecommendation.semantic_result ? {
    schema_version: 'SUBJECT_ENTITY_V2',
    questioner: { role: perspective, perspective },
    subject_kind: houseAssistantRecommendation.entity_type || (subjectMode === 'SELF' ? 'PERSON' : 'OTHER'),
    subject_name: subjectPerspective()?.subject_name || (subjectMode === 'SELF'
      ? (byId('client-name').value.trim() || null)
      : subjectMode === 'OTHER_PERSON'
        ? (byId('subject-name')?.value.trim() || null)
        : activeSubjectEntityHint()),
    subject_role: houseAssistantRecommendation.subject_role || null,
    relationship_to_questioner: subjectPerspective()?.relationship || null,
    entity_scope: null, entity_reference: null,
    matter: houseAssistantRecommendation.matter_role || 'UNRESOLVED',
    proposition_type: houseAssistantRecommendation.proposition_type || 'OUTCOME',
    timing_intent: houseAssistantRecommendation.timing_intent || 'NONE',
    timing_qualifier: null, explicit: true,
    source: 'HOUSE_ASSISTANT_SEMANTIC_CLASSIFICATION',
    confidence_class: houseAssistantRecommendation.confidence_class || 'AMBIGUOUS',
    reason_codes: houseAssistantRecommendation.reason_codes || [],
    semantic_status: houseAssistantRecommendation.semantic_status || 'HOUSE_DOCTRINE_UNRESOLVED',
    context: [],
  } : null;
  const payload = {question: byId('question').value,
    ...(activeClientId ? {client_id: activeClientId} : {}),
    ...(pendingMatterIdentityChoice ? {matter_identity_choice: pendingMatterIdentityChoice} : {}),
    timing_requested: Boolean(houseAssistantRecommendation && !houseAssistantStale && houseAssistantRecommendation.timing_requested) || /\b(коли|через скільки|як скоро|скільки часу|як довго|протягом якого часу|до\s+\d)\b/i.test(byId('question').value),
    natural_scale_decision: byId('natural-scale').value && naturalScaleSource ? {scale: byId('natural-scale').value, source: naturalScaleSource, accepted: true, reason: naturalScaleSource === 'EXPLICIT_ASTROLOGER_SELECTION' ? 'Обрано астрологом.' : (houseAssistantRecommendation?.natural_scale_reason || '')} : null,
    questioner_perspective: byId('questioner-perspective').value,
    subject_mode: subjectMode,
    subject_perspective: subjectPerspective(),
    semantic_metadata: {house_assistant: houseAssistantRecommendation && !houseAssistantStale ? houseAssistantRecommendation : null},
    proposition_type: houseAssistantRecommendation && !houseAssistantStale ? houseAssistantRecommendation.proposition_type : null,
    house_selection_source: houseSelectionSource,
    house_assistant_version: houseAssistantRecommendation && !houseAssistantStale ? houseAssistantRecommendation.assistant_version : null,
    house_recommendation_hash: houseAssistantRecommendation && !houseAssistantStale ? houseAssistantRecommendation.recommendation_hash : null,
    subject_entity_v2: subjectEntityV2,
    ...(acceptedSubjectEntityV21
      ? {subject_entity_v2_1: acceptedSubjectEntityV21}
      : (
          !houseAssistantStale && houseAssistantRecommendation?.semantic_result
            ? {subject_entity_v2_1: houseAssistantRecommendation.semantic_result}
            : {}
        )),
    client_name: byId('client-name').value.trim() || (perspective === 'CLIENT_IS_QUERENT' ? 'Клієнт без імені' : 'Особистий хорар'),
    client_city: byId('client-city').value.trim() || 'Не вказано', client_country: byId('client-country').value.trim() || 'Не вказано',
    question_channel: byId('question-channel').value, message_sent_at: isoOptional('message-sent-at'),
    question_first_seen_at: isoOptional('first-seen-at'), question_understood_at: timeSource() === 'MANUAL' ? selected : null,
    chart_time_source: timeSource(),
    clarified_question: byId('clarified-question').value.trim() || null,
    trigger_event_at: isoOptional('trigger-event-at'), client_learned_event_at: isoOptional('learned-event-at'),
    is_first_asking_this_question: byId('first-asking').value, previous_question_reference: byId('previous-reference').value.trim() || null,
    horizon_mode: byId('horizon-mode').value !== 'NONE' ? byId('horizon-mode').value : inferredHorizon.mode,
    horizon_amount: byId('horizon-mode').value === 'RELATIVE' ? Number(byId('horizon-amount').value) : inferredHorizon.amount,
    horizon_unit: byId('horizon-mode').value === 'RELATIVE' ? byId('horizon-unit').value : inferredHorizon.unit,
    horizon_deadline: byId('horizon-mode').value === 'DEADLINE' ? isoOptional('horizon-deadline') : (inferredHorizon.deadline ? new Date(inferredHorizon.deadline).toISOString() : null),
    lilly_timing_inputs: lillyTiming,
    frawley_timing_inputs: frawleyTiming,
    chart_input_country: byId('chart-country').value.trim(), chart_input_place: byId('chart-city').value.trim(),
    event: {
    datetime: selected, timezone: byId('timezone').value.trim(), latitude: Number(byId('latitude').value),
    longitude: Number(byId('longitude').value), location_name: byId('location').value || null,
  }, ...(house ? {house} : {})};

  if (acceptedMultiRoleHouseBinding && !payload.subject_entity_v2_1) {
    localError(
      'Multi-role рекомендацію застосовано, але semantic contract SUBJECT_ENTITY_V2_1 відсутній. Розрахунок зупинено без підміни одним домом.'
    );
    return;
  }

  // HORAR_THREE_HOUSE_FRONTEND_V1: opt-in only; legacy JSON stays unchanged.
  if (houseComparisonCheckbox.checked) payload.include_house_system_comparison = true;
  run(() => api('/api/horary/cases/calculate', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Horary-Request': '1'}, body: JSON.stringify(payload)}), 'Розраховуємо і зберігаємо хорарну карту…');
});
for (const radio of document.querySelectorAll('[name="chart-time-source"]')) radio.addEventListener('change', setTimeSource);
byId('horizon-mode').addEventListener('change', () => {
  const mode = byId('horizon-mode').value;
  setHorizonMode(mode);
});
byId('resolve-location').addEventListener('click', resolveLocation);
for (const id of ['chart-country', 'chart-city']) byId(id).addEventListener('input', invalidateLocation);
byId('understood-at').addEventListener('input', () => {
  if (timeSource() !== 'MANUAL' || !byId('understood-at').value) return;
  const value = byId('understood-at').value;
  byId('event-date').value = value.slice(0, 10);
  byId('event-time').value = value.slice(11, 19);
  updateTime();
});
for (const id of ['event-date', 'event-time']) byId(id).addEventListener('input', () => {
  if (timeSource() === 'MANUAL' && byId('event-date').value && byId('event-time').value) {
    byId('understood-at').value = `${byId('event-date').value}T${byId('event-time').value}`;
  }
});
const display = value => value === null || value === undefined || value === '' ? '—' : String(value);
const dateText = value => value ? new Date(value).toLocaleString('uk-UA') : '—';
function addField(parent, label, value) {
  const line = node('p'); line.append(node('strong', `${label}: `), document.createTextNode(display(value))); parent.append(line);
}
function detailSection(title, fields) {
  const section = document.createElement('section'); section.append(node('h3', title));
  for (const [label, value] of fields) addField(section, label, value);
  return section;
}
function statusLabel(value) {
  return ({WAITING:'Очікує',DUE_FOR_REVIEW:'Потребує перевірки',FULFILLED:'Подія відбулася',NOT_FULFILLED:'Не відбулася',UNKNOWN:'Невідомо',CANCELLED:'Скасовано'})[value] || display(value);
}
function renderSavedRows(items) {
  const list = byId('saved-list'); list.replaceChildren();
  if (!items.length) { list.append(node('p', 'Збережених розрахунків не знайдено.')); return; }
  const header = document.createElement('div'); header.className = 'saved-row';
  ['Дата','Клієнт','Питання','Карта','Результат','Моніторинг'].forEach(v => header.append(node('strong', v))); list.append(header);
  for (const item of items) {
    const row = document.createElement('div'); row.className = 'saved-row';
    row.append(node('span', dateText(item.calculated_at)), node('span', `${display(item.client_name)}\n${display(item.client_city)}`),
      node('span', item.original_question_text || '—'), node('span', dateText(item.chart_datetime)),
      node('span', display(item.judgment_status)), node('span', statusLabel(item.monitor_status || 'WAITING')));
    const open = node('button', 'Відкрити'); open.type = 'button'; open.addEventListener('click', () => openCase(item.id)); row.append(open); list.append(row);
    const remove = node('button', 'Видалити'); remove.type = 'button'; remove.className = 'danger subtle-danger'; remove.addEventListener('click', () => requestDeleteCase(item)); row.append(remove);
  }
}
function requestDeleteCase(item) {
  pendingDeleteCase = item;
  byId('delete-case-summary').replaceChildren(
    node('p', `Клієнт: ${display(item.client_name)}`),
    node('p', `Питання: ${display(item.original_question_text)}`),
    node('p', `Карта: ${dateText(item.chart_datetime)}`),
  );
  byId('delete-case-error').hidden = true;
  byId('delete-case-confirm').disabled = false;
  byId('delete-case-confirm').textContent = 'Видалити назавжди';
  byId('delete-case-panel').hidden = false;
}
function closeDeleteCase() {
  if (deletingCase) return;
  pendingDeleteCase = null;
  byId('delete-case-panel').hidden = true;
}
async function confirmDeleteCase() {
  if (!pendingDeleteCase || deletingCase) return;
  deletingCase = true;
  const button = byId('delete-case-confirm'); button.disabled = true; button.textContent = 'Видалення…';
  try {
    await api(`/api/horary/cases/${encodeURIComponent(pendingDeleteCase.id)}`, {method:'DELETE', headers:{'X-Horary-Request':'1'}});
    const deletedId = pendingDeleteCase.id;
    pendingDeleteCase = null;
    byId('delete-case-panel').hidden = true;
    if (openCaseId === deletedId) { openCaseId = null; byId('case-detail').hidden = true; byId('case-detail').replaceChildren(); }
    await loadSaved();
    const status = byId('saved-status'); status.textContent = 'Розрахунок видалено.'; status.hidden = false;
  } catch (e) {
    const failure = byId('delete-case-error'); failure.textContent = 'Не вдалося видалити розрахунок. Спробуйте ще раз.'; failure.hidden = false;
    button.disabled = false; button.textContent = 'Видалити назавжди';
  } finally { deletingCase = false; }
}
async function loadSaved(forceDue = false) {
  const params = new URLSearchParams({q: byId('saved-search').value});
  const status = byId('saved-monitor-filter').value;
  if (forceDue) params.set('due', 'true'); else if (status) params.set('monitor_status', status);
  try { renderSavedRows((await api(`/api/horary/cases?${params}`)).cases || []); }
  catch (e) { byId('saved-list').replaceChildren(node('p', `Не вдалося завантажити: ${display(e.code)}`)); }
}
async function openCase(caseId) {
  openCaseId = caseId;
  const detail = await api(`/api/horary/cases/${encodeURIComponent(caseId)}`);
  const panel = byId('case-detail'); panel.hidden = false; panel.replaceChildren();
  const c = detail.case;
  const heading = document.createElement('div'); heading.className = 'case-detail-header'; heading.append(node('h2', 'Деталі розрахунку'), node('button', 'Закрити деталі'));
  heading.lastChild.type = 'button'; heading.lastChild.addEventListener('click', () => { panel.hidden = true; openCaseId = null; }); panel.append(heading);
  panel.append(detailSection('КЛІЄНТ', [['Ім’я', c.client_name], ['Місто', c.client_city], ['Країна', c.client_country], ['Телефон', c.phone], ['Email', c.email]]));
  panel.append(detailSection('ПИТАННЯ', [['Оригінал', c.original_question_text], ['Уточнене', c.clarified_question_text], ['Канал', c.question_channel], ['Надіслано', dateText(c.message_sent_at)], ['Вперше побачено', dateText(c.question_first_seen_at)], ['Зрозуміло', dateText(c.question_understood_at)], ['Перше запитання', c.is_first_asking_this_question], ['Попереднє посилання', c.previous_question_reference]]));
  panel.append(detailSection('КОНТЕКСТ', [['Подія, що спричинила питання', dateText(c.trigger_event_at)], ['Клієнт дізнався', dateText(c.client_learned_event_at)]]));
  panel.append(detailSection('ХОРАРНА КАРТА', [['Момент карти', dateText(c.chart_datetime)], ['Введена країна', c.chart_input_country], ['Введене місто', c.chart_input_place], ['Канонічне місце', c.chart_location], ['Часовий пояс', c.chart_timezone], ['Координати', `${display(c.chart_latitude)}, ${display(c.chart_longitude)}`], ['Політика', c.chart_origin_policy]]));
  const predictions = document.createElement('section'); predictions.append(node('h3', 'ПРОГНОЗИ / ФАКТИЧНІ РЕЗУЛЬТАТИ'));
  for (const p of detail.predictions || []) {
    const block = document.createElement('div'); block.className = 'terminal';
    block.append(node('h4', `Розрахунок ${dateText(p.created_at)} · engine ${display(p.engine_version)}`));
    addField(block, 'Результат', p.judgment_status); addField(block, 'Механізм', p.perfection_mechanism); addField(block, 'Статус часу', p.timing_status);
    try {
      const snapshot = JSON.parse(p.snapshot_json || '{}');
      const analysis = snapshot.analysis || snapshot;
      addField(block, 'Сигніфікатори', analysis.significators ? JSON.stringify(analysis.significators) : null);
    } catch { addField(block, 'Сигніфікатори', null); }
    addField(block, 'Прогнозована тривалість', p.predicted_duration ? `${p.predicted_duration} ${display(p.predicted_unit)}` : null);
    addField(block, 'Прогнозована дата', p.predicted_datetime); addField(block, 'Горизонт', p.horizon_relation); addField(block, 'Моніторинг', statusLabel(p.monitor_status || 'WAITING'));
    addField(block, 'Фактичний результат', p.actual_outcome_text); addField(block, 'Фактична дата', p.actual_event_at); addField(block, 'Нотатки', p.notes);
    if (p.predicted_datetime && p.actual_event_at) {
      const hours = (new Date(p.actual_event_at) - new Date(p.predicted_datetime)) / 3600000;
      if (Number.isFinite(hours)) addField(block, 'Різниця часу (години)', hours.toFixed(2));
    }
    const form = document.createElement('form'); form.className = 'outcome-form';
    const select = document.createElement('select'); ['WAITING','DUE_FOR_REVIEW','FULFILLED','NOT_FULFILLED','UNKNOWN','CANCELLED'].forEach(v => { const o=node('option',statusLabel(v)); o.value=v; o.selected=v===(p.monitor_status||'WAITING'); select.append(o); });
    const at = document.createElement('input'); at.type='datetime-local'; at.value = p.actual_event_at ? p.actual_event_at.slice(0,16) : ''; at.setAttribute('aria-label','Фактична дата події');
    const notes = document.createElement('textarea'); notes.placeholder='Нотатки про результат'; notes.value=p.notes||'';
    const save = node('button','Зберегти фактичний результат'); save.type='submit'; form.append(select,at,notes,save);
    form.addEventListener('submit', async event => { event.preventDefault(); const iso=at.value ? new Date(at.value).toISOString() : null; const body={prediction_id:p.id,monitor_status:select.value,actual_event_at:iso,actual_outcome_text:statusLabel(select.value),notes:notes.value||null}; await api(`/api/horary/cases/${encodeURIComponent(c.id)}/outcome`, {method:'POST',headers:{'Content-Type':'application/json','X-Horary-Request':'1'},body:JSON.stringify(body)}); try { const snapshot=JSON.parse(p.snapshot_json||'{}'); const analysis=snapshot.analysis||snapshot; if (analysis.analysis_sha256) await api(`/api/horary/cases/${encodeURIComponent(c.id)}/outcome-verification`, {method:'POST',headers:{'Content-Type':'application/json','X-Horary-Request':'1'},body:JSON.stringify({analysis_sha256:analysis.analysis_sha256,event_semantics:analysis.event_semantics||'UNKNOWN',actual_status:select.value==='FULFILLED'?'OCCURRED':select.value==='NOT_FULFILLED'?'DID_NOT_OCCUR':'UNKNOWN',precision:iso?'EXACT_DATETIME':'UNKNOWN',actual_event_datetime:iso,source:'USER',notes:notes.value||null})}); } catch (_) {} await openCase(c.id); await loadSaved(); });
    block.append(form); predictions.append(block);
  }
  panel.append(predictions);
  const history = await api(`/api/horary/clients/${encodeURIComponent(c.client_id)}/history`);
  const historySection = document.createElement('section'); historySection.append(node('h3','УСІ РОЗРАХУНКИ КЛІЄНТА'));
  const ul=document.createElement('ul'); ul.className='history-list'; for (const item of history.history || []) { const li=node('li',`${dateText(item.calculated_at)} · ${display(item.original_question_text)} · ${statusLabel(item.monitor_status||'WAITING')}`); ul.append(li); } historySection.append(ul); panel.append(historySection);
}
byId('saved-calculations').addEventListener('click', () => { byId('saved-panel').hidden = false; loadSaved(); });
byId('saved-close').addEventListener('click', () => { byId('saved-panel').hidden = true; byId('case-detail').hidden = true; });
byId('saved-refresh').addEventListener('click', () => loadSaved());
byId('saved-due').addEventListener('click', () => loadSaved(true));
byId('house-help-open').addEventListener('click', () => { byId('house-help-panel').hidden = false; });
byId('house-help-close').addEventListener('click', () => { byId('house-help-panel').hidden = true; });
byId('house-help-panel').addEventListener('click', event => { if (event.target === byId('house-help-panel')) byId('house-help-panel').hidden = true; });
byId('delete-case-close').addEventListener('click', closeDeleteCase);
byId('delete-case-cancel').addEventListener('click', closeDeleteCase);
byId('delete-case-confirm').addEventListener('click', confirmDeleteCase);
byId('delete-case-panel').addEventListener('click', event => { if (event.target === byId('delete-case-panel')) closeDeleteCase(); });
document.addEventListener('keydown', event => { if (event.key === 'Escape' && !byId('house-help-panel').hidden) { byId('house-help-panel').hidden = true; byId('house-help-open').focus(); } });
byId('saved-search').addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); loadSaved(); } });
function retrieve(hash) {
  if (!hashPattern.test(hash)) { localError('Введіть рівно 64 шістнадцяткові символи нижнього регістру.'); return; }
  return run(() => api(`/api/horary/analyses/${hash}`), 'Завантажуємо та перевіряємо збережений аналіз…');
}
byId('retrieve-form').addEventListener('submit', event => {event.preventDefault(); retrieve(byId('analysis-hash').value.trim());});
for (const id of ['event-date', 'event-time', 'timezone']) byId(id).addEventListener('input', updateTime);
for (const mode of ['new', 'retrieve']) {
  byId(`${mode}-tab`).addEventListener('click', () => tab(mode));
  byId(`${mode}-tab`).addEventListener('keydown', e => {
    if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {e.preventDefault(); tab(e.key === 'Home' ? 'new' : e.key === 'End' ? 'retrieve' : mode === 'new' ? 'retrieve' : 'new', true);}
  });
}
for (const select of document.querySelectorAll('[data-house-select]')) for (let i = 1; i <= 12; i++) {
  if ([...select.options || []].some(option => String(option.value) === String(i))) continue;
  const option = node('option', `H${i}`); option.value = String(i); select.append(option);
}
try {
  for (const zone of Intl.supportedValuesOf('timeZone')) {const option = node('option'); option.value = zone; byId('timezones').append(option);}
} catch { /* Timezone input remains fully editable on older browsers. */ }
try {
  const saved = JSON.parse(localStorage.getItem('horary-astrologer-location') || 'null');
  if (saved && saved.display_name && saved.timezone) applyLocation(saved);
} catch { /* Saved location is an optional convenience, never a chart authority. */ }
houseMode();
setTimeSource();
setHorizonMode();
function loadURL() {
  const hash = new URLSearchParams(location.search).get('analysis');
  if (hash !== null) {tab('retrieve'); byId('analysis-hash').value = hash; retrieve(hash);}
}
window.addEventListener('popstate', loadURL);
loadURL();
