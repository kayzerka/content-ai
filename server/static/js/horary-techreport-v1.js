// HORAR_FIXED_CHART_SYNC_V7

// HORAR_TECHREPORT_V1
let session = null;
let bar = null;
let button = null;
let clientPdfButton = null;
let clientPdfBusy = false;
let clientDraft = null;
let status = null;
let fallback = null;
let observed = false;
let copiedSession = null;
let copiedAttempts = 0;
let scheduled = false;
const hashPattern = /^[a-f0-9]{64}$/i;
const secretKey = /^(api[_-]?key|authorization|access[_-]?token|refresh[_-]?token|password|passwd|secret|client[_-]?secret|cookie|set[_-]?cookie|credentials|private[_-]?key|bearer[_-]?token)$/i;
const serialise = value => JSON.stringify(value, (key, val) => secretKey.test(key) ? '[REDACTED]' : val, 2);
const clone = value => JSON.parse(serialise(value));

// Compare existing rendered coordinate metadata with the frozen chart.
// No positions are computed or guessed by the export.
export function compareGraphicGeometry(chart, planets, cusps) {
  const expectedPlanets = Object.fromEntries(Object.entries(chart?.planets || {})
    .map(([name,value])=>[name.toLowerCase(),value?.longitude]));
  const expectedCusps = Array.isArray(chart?.cusps) ? chart.cusps : [];
  const valid = value => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value));
  const delta = (a,b) => Math.abs((((Number(a)-Number(b))%360)+540)%360-180);
  const check = (actual, expected) => {
    if (!valid(actual) || !valid(expected)) return {status:'NOT_COMPARABLE', actual, expected};
    const difference_deg = delta(actual,expected);
    return {status:difference_deg <= 1e-6 ? 'MATCH' : 'MISMATCH', actual, expected, difference_deg};
  };
  const planetChecks = planets.map(p=>({planet:p.planet,...check(p.longitude,expectedPlanets[String(p.planet).toLowerCase()])}));
  const cuspChecks = cusps.map(c=>({house:c.house,...check(c.longitude,expectedCusps[Number(c.house)-1])}));
  const checks = [...planetChecks,...cuspChecks];
  const matchedNames = new Set(planetChecks.filter(p=>p.status==='MATCH').map(p=>p.planet.toLowerCase()));
  const matchedHouses = new Set(cuspChecks.filter(c=>c.status==='MATCH').map(c=>Number(c.house)));
  const expectedNames = Object.keys(expectedPlanets);
  const complete = expectedNames.length > 0 && expectedNames.every(n=>matchedNames.has(n)) &&
    expectedCusps.length===12 && Array.from({length:12},(_,i)=>i+1).every(i=>matchedHouses.has(i));
  const status = checks.some(c=>c.status==='MISMATCH') ? 'GEOMETRY_MISMATCH'
    : complete ? 'FULL_GEOMETRY_MATCH'
    : checks.some(c=>c.status==='MATCH') ? 'PARTIAL_GEOMETRY_MATCH'
    : 'RENDERED_GEOMETRY_NOT_INDEPENDENTLY_VERIFIED';
  return {status, tolerance_deg:1e-6, planet_checks:planetChecks, cusp_checks:cuspChecks};
}

function markup(element) {
  // Serialize a detached copy; never change the actual view.
  const copy = element.cloneNode(true);
  for (const bad of copy.querySelectorAll('script, iframe, object, embed, foreignObject')) bad.remove();
  for (const el of [copy,...copy.querySelectorAll('*')]) {
    for (const attr of [...el.attributes]) {
      if (/^on/i.test(attr.name) || /^(src|href|xlink:href)$/i.test(attr.name) && !attr.value.startsWith('#')) el.removeAttribute(attr.name);
    }
  }
  if (copy.namespaceURI==='http://www.w3.org/2000/svg') {
    // XMLSerializer adds the SVG namespace when needed.
    return new XMLSerializer().serializeToString(copy);
  }
  return copy.outerHTML;
}
function visibleCell(cell) {
  const computed = typeof getComputedStyle==='function' ? getComputedStyle(cell) : null;
  return {text:cell.innerText ?? cell.textContent ?? '', title:cell.getAttribute('title'),
    class_name:cell.className || '', color:computed?.color ?? null,
    background_color:computed?.backgroundColor ?? null,
    colspan:cell.colSpan, rowspan:cell.rowSpan};
}
export function captureVisualEvidence(snapshot, root) {
  const result = {
    captured_at:new Date().toISOString(),
    analysis_sha256:snapshot.hash,
    source:'ACTUAL_CURRENT_BROWSER_DOM_AT_COPY',
    chart_svg:{status:'NOT_FOUND', format:'image/svg+xml', svg:null},
    affetics_table:{status:'NOT_FOUND', tables:[], angles_text:null, expanded_engine_conditions:null}
  };
  if (!root) return result;
  const wheel = root.querySelector('#horary-live-wheel-host');
  const svg = wheel?.querySelector('svg.horary-chart-svg') ||
    wheel?.querySelector('svg[viewBox]') || wheel?.querySelector('svg') ||
    root.querySelector('svg.horary-chart-svg');
  if (svg) {
    try {
      const planets = [...svg.querySelectorAll('[data-planet][data-longitude]')].map(e=>({planet:e.dataset.planet,longitude:e.dataset.longitude}));
      const cusps = [...svg.querySelectorAll('[data-house][data-longitude]')].map(e=>({house:e.dataset.house,longitude:e.dataset.longitude}));
      const chart = snapshot.envelope?.analysis?.chart;
      const geometry = compareGraphicGeometry(chart,planets,cusps);
      const rect = svg.getBoundingClientRect();
      result.chart_svg = {status:'CAPTURED',format:'image/svg+xml',
        svg:markup(svg),view_box:svg.getAttribute('viewBox'),
        rendered_width_px:rect.width,rendered_height_px:rect.height,
        rendered_text:[...svg.querySelectorAll('text')].map(t=>t.textContent),
        geometry_check:geometry,
        note:'The SVG is the displayed UI evidence; an unverified or mismatched graphic is not certified Engine geometry.'};
    } catch (error) {result.chart_svg.status='CAPTURE_ERROR';result.chart_svg.error=String(error?.message||error);}
  }
  const panel = root.querySelector('#horary-engine-native-v2');
  if (panel) {
    try {
      const tables = [...panel.querySelectorAll('table')].filter(t=>t.getClientRects().length>0);
      result.affetics_table = {
        status:tables.length?'CAPTURED':'NO_VISIBLE_TABLE',
        source:'VISIBLE_AFFETICS_PANEL',
        identity_status:'UI_EVIDENCE_NOT_INDEPENDENTLY_CERTIFIED',
        tables:tables.map(table=>({html:markup(table),rows:[...table.rows].map(row=>[...row.cells].map(visibleCell))})),
        angles_text:panel.querySelector('.he-angles-v12')?.textContent ?? null,
        expanded_engine_conditions:null
      };
      // The conditions disclosure can be closed; preserve its structured
      // payload separately from the actually visible table.
      const raw = panel.querySelector('details pre');
      if (raw?.textContent) {
        try {result.affetics_table.expanded_engine_conditions=clone(JSON.parse(raw.textContent));}
        catch {result.affetics_table.expanded_engine_conditions_status='NON_JSON_DISCLOSURE';}
      }
    } catch(error) {result.affetics_table.status='CAPTURE_ERROR';result.affetics_table.error=String(error?.message||error);}
  }
  return result;
}

export function makeReport(snapshot, now = new Date().toISOString(), visual = null) {
  if (!snapshot || !hashPattern.test(snapshot.hash)) throw Error('Invalid analysis identity');
  return {
    schema: 'HORAR_TECHNICAL_REPORT_V2',
    exported_at: now,
    analysis_sha256: snapshot.hash,
    engine: snapshot.envelope,
    visual_evidence: visual || {status:'NOT_CAPTURED'},
    ai: {
      state: snapshot.attempts.length ? snapshot.attempts[snapshot.attempts.length - 1].status : 'NO_SEPARATE_AI_RESPONSE_CAPTURED',
      note: 'AI results already contained in the saved analysis remain in engine. No AI request is made by export.',
      attempts: snapshot.attempts
    }
  };
}

function validSession() {
  // HORAR_EXPORT_RECOVERY_V2: repair only a lost presentation marker, never
  // adopt a different analysis or a pending live preview.
  if (!session || !session.target?.isConnected) return false;
  if (session.target.hidden || session.target.getAttribute('aria-busy') === 'true') return false;
  const active = new URLSearchParams(location.search).get('analysis');
  if (active !== session.hash) return false;
  const fixed = globalThis.__horarFixedV7?.owner;
  if (fixed && fixed.hash !== session.hash) return false;
  if (!session.marker || session.marker.parentNode !== session.target) {
    if (!fixed || fixed.hash !== session.hash) return false;
    session.marker?.remove();
    const marker = document.createElement('span');
    marker.hidden = true;
    marker.setAttribute('data-horar-techreport-owner',session.hash);
    session.target.append(marker);
    session.marker=marker;
  }
  return true;
}
function setStatus(text) {
  if (status && status.textContent !== text) status.textContent = text;
}
function hideFallback() {
  if (fallback && (!fallback.hidden || fallback.value)) { fallback.hidden = true; fallback.value = ''; }
}
function refresh() {
  if (!button) return;
  const ok = validSession();
  button.disabled = !ok;
  if (clientPdfButton) clientPdfButton.disabled = !ok || clientPdfBusy;
  if (!ok) {
    hideFallback();
    setStatus('Доступно після завершення розрахунку карти.');
    return;
  }
  const last = session.attempts[session.attempts.length - 1];
  if (copiedSession === session && copiedAttempts === session.attempts.length && last?.status !== 'PENDING') return;
  // Status persists until explicit new session or user action.
}

export function startTechnicalReport(target, envelope) {
  const hash = envelope?.analysis_sha256;
  if (!hashPattern.test(hash || '') || !envelope?.analysis) {
    session = null;
    queueMicrotask(refresh);
    return null;
  }
  const previous = session;
  previous?.marker?.remove();
  const draft = clientDraft; clientDraft = null;
  const owner = {hash, target, envelope: clone(envelope), attempts: [], marker: null,
    client: draft && draft.question === envelope.analysis.question ? draft : null};
  session = owner;
  setStatus('');
  hideFallback();
  copiedSession = null;
  // The renderer replaces children synchronously. Attach a hidden identity
  // marker after it finishes; later replacement invalidates the export.
  queueMicrotask(() => {
    if (session !== owner) return;
    if (target?.isConnected && typeof document.createElement === 'function') {
      owner.marker = document.createElement('span');
      owner.marker.hidden = true;
      owner.marker.setAttribute('data-horar-techreport-owner', hash);
      target.append(owner.marker);
    }
    refresh();
  });
  if (typeof MutationObserver !== 'undefined') bootTechnicalReport();
  return session;
}

export function invalidateTechnicalReport() {
  const previous = session;
  session = null; copiedSession = null;
  previous?.marker?.remove();
  hideFallback(); refresh();
}

export async function fetchForReport(owner, kind, ...args) {
  if (!owner) return fetch(...args);
  const attempt = {kind, analysis_sha256: owner.hash, requested_at: new Date().toISOString(), status: 'PENDING'};
  owner.attempts.push(attempt);
  if (session === owner) refresh();
  try {
    const response = await fetch(...args);
    attempt.http_status = response.status;
    try {
      const data = await response.clone().json();
      if (data?.analysis_sha256 === owner.hash) {
        attempt.status = response.ok ? 'RECEIVED' : 'HTTP_ERROR';
        attempt.response = clone(data);
      } else if (!response.ok && !data?.analysis_sha256) {
        attempt.status = 'HTTP_ERROR';
        attempt.response = clone(data);
      } else {
        attempt.status = 'IDENTITY_MISMATCH_OR_MISSING';
        // Never attach a response belonging to a different chart.
      }
    } catch {
      attempt.status = 'NON_JSON_RESPONSE';
    }
    return response;
  } catch (error) {
    attempt.status = 'NETWORK_ERROR';
    attempt.error = String(error?.message || error);
    throw error;
  } finally {
    attempt.completed_at = new Date().toISOString();
    if (session === owner) refresh();
  }
}

function manualCopy(text) {
  fallback.hidden = false;
  fallback.value = text;
  fallback.focus();
  fallback.select();
  try {
    if (typeof document.execCommand === 'function' && document.execCommand('copy')) {
      hideFallback();
      return true;
    }
  } catch {}
  return false;
}
function horarDiagnosticVisualV2(owner,visual,root,guard=validateFixedVisualV7){
  let reason;
  try { reason=guard(owner,root,visual); }
  catch(e) { reason='Помилка перевірки візуальних даних: '+String(e?.message||e); }
  if(!reason)return visual;
  // A diagnostic report must remain available precisely when rendering fails.
  // Never attach unverified/stale chart SVG or table contents as evidence.
  const wheel=root?.querySelector('#horary-live-wheel-host');
  const panel=root?.querySelector('#horary-engine-native-v2');
  return {
    captured_at:new Date().toISOString(),
    analysis_sha256:owner.hash,
    source:'ENGINE_ONLY_VISUAL_IDENTITY_UNVERIFIED',
    status:'VISUAL_EVIDENCE_WITHHELD',
    reason:String(reason),
    chart_svg:{status:'WITHHELD_UNVERIFIED',format:'image/svg+xml',svg:null},
    affetics_table:{status:'WITHHELD_UNVERIFIED',tables:[],angles_text:null,expanded_engine_conditions:null},
    visual_diagnostic:{
      expected_hash:owner.hash,
      expected_jd_ut:owner.envelope?.analysis?.chart?.jd_ut??null,
      wheel_hash:wheel?.dataset.horarFixedHash||null,
      wheel_epoch:wheel?.dataset.horarFixedEpoch||null,
      table_hash:panel?.dataset.affeticsHash||null,
      table_epoch:panel?.dataset.affeticsEpoch||null,
      table_status:panel?.dataset.affeticsStatus||null,
      planet_rows:panel?.querySelectorAll('tr[data-planet]').length??0,
      point_rows:panel?.querySelectorAll('tr[data-point]').length??0,
      geometry_status:visual?.chart_svg?.geometry_check?.status||null,
      // Diagnostic reason from the current panel is text only, not a row.
      panel_reason:panel?.dataset.affeticsStatus==='UNAVAILABLE'?(panel.querySelector('details pre')?.textContent||'').slice(0,500):null
    }
  };
}
async function copyCurrentReport() {
  if (!validSession()) { refresh(); return; }
  const owner = session;
  const visual = captureVisualEvidence(owner, document.getElementById('horary-live-panel'));
  const safeVisual = horarDiagnosticVisualV2(owner,visual,document.getElementById('horary-live-panel'));
  const text = serialise(makeReport(owner, new Date().toISOString(), safeVisual));
  let copied = false;
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(text); copied = true; } catch {}
  }
  if (!copied && session === owner && validSession()) copied = manualCopy(text);
  // Do not change another chart's UI after an asynchronous clipboard call.
  if (session !== owner || !validSession()) return;
  if (copied) {
    hideFallback();
    copiedSession = owner; copiedAttempts = owner.attempts.length;
    setStatus((safeVisual.status==='VISUAL_EVIDENCE_WITHHELD'?'Діагностичний звіт скопійовано (графіка не підтверджена) · ':'Технічний звіт скопійовано · ') + owner.hash.slice(0, 12));
  } else {
    setStatus('Автоматичне копіювання недоступне. Звіт виділено — натисніть Ctrl+C або Cmd+C.');
  }
}


// HORAR_CLIENT_PDF_V7 — standalone, offline browser PDF generation.
// The report layout is a reusable SVG template, populated only with the
// current saved chart and its displayed affetics. No provider is called.
const clientColors = {ink:'#201d20',muted:'#625d5b',wine:'#801d2b',line:'#d9d0cc',paper:'#ffffff',tint:'#f7f3f0',gold:'#ae9981'};
const planetNames = {sun:'Сонце',moon:'Місяць',mercury:'Меркурій',venus:'Венера',mars:'Марс',jupiter:'Юпітер',saturn:'Сатурн',uranus:'Уран',neptune:'Нептун',pluto:'Плутон'};
const aspectNames = {CONJUNCTION:'з’єднання',SEXTILE:'секстиль',SQUARE:'квадрат',TRINE:'трин',OPPOSITION:'опозиція'};
const signNames = {Aries:'Овен',Taurus:'Телець',Gemini:'Близнюки',Cancer:'Рак',Leo:'Лев',Virgo:'Діва',Libra:'Терези',Scorpio:'Скорпіон',Sagittarius:'Стрілець',Capricorn:'Козоріг',Aquarius:'Водолій',Pisces:'Риби'};
const clean = v => typeof v==='string' ? v.replace(/[\u0000-\u001f\u007f]/g,' ').replace(/\s+/g,' ').trim() : '';
const esc = v => String(v ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&apos;');
const internalWords = /\b(?:AI|API|LLM|Engine|DeepSeek|provider|JSON|MODERN_10|TRADITIONAL_7|[A-Z]{3,}(?:_[A-Z0-9]+)+)\b|штучн(?:ий|ого|им)\s+інтелект|нейромереж|мовн(?:а|ої)\s+модел/iu;
const planetLabel = p => planetNames[String(p || '').toLowerCase()] || '';
function usableName(value) {
  const x = clean(value);
  return x && !/^(?:не вказано|клієнт без імені|особистий хорар|unknown|none|—)$/iu.test(x) ? x : '';
}
export function clientIdentity(owner) {
  const e=owner.envelope || {}, a=e.analysis || {};
  const name=usableName(e.client_name || e.client?.name || a.client_name || a.client?.name || owner.client?.name);
  const city=usableName(e.client_city || e.client?.city || a.client_city || a.client?.city || owner.client?.city);
  return {name,city};
}
export function clientFileName(identity) {
  const person=[identity.name,identity.city].filter(Boolean).join(' ');
  return ('Карта питання'+(person?' для '+person:''))
    .replace(/[\\/:*?"<>|\u0000-\u001f]/g,' ').replace(/\s+/g,' ').trim().slice(0,150)+'.pdf';
}
function getPrimaryClientJudgment(envelope) {
  const a=envelope.analysis || {};
  const p=envelope.primary_result || a.primary_result;
  const context=a.doctrine_comparison?.contextual_judgment_v78;
  if (p && (p.model==='MODERN_10' || p.primary_model==='MODERN_10' || p.doctrine_id==='MODERN_10')) {
    return {modern:true, judgment:p.judgment || null, modernEvidence:context?.modern_primary};
  }
  if (context && Object.prototype.hasOwnProperty.call(context,'modern_primary')) {
    const m=context.modern_primary;
    return {modern:true,judgment:m?.primary_model==='MODERN_10'&&m.status==='MODERN_SOURCE_BOUNDED_JUDGMENT' ? m.judgment : null,modernEvidence:m};
  }
  // Old archives without a modern primary result preserve their own
  // historical judgment. A modern result with no judgment never falls back.
  if(p && p.model && p.model!=='TRADITIONAL_7' && p.model!=='TRADITIONAL_7_LEGACY_ENGINE') return {modern:true,judgment:null};
  return {modern:false,judgment:a.final_judgment || null};
}
const reasonMap = {
  VERIFIED_PERFECTION_WITHOUT_INTERFERENCE:'Підтверджений контакт сигніфікаторів без встановленої перешкоди.',
  VERIFIED_PERFECTION_AND_INTERFERENCE:'Є зв’язок сигніфікаторів, але також показники перешкод.',
  NO_VERIFIED_TERMINAL_OUTCOME:'Немає достатньо підтверджених свідчень реалізації.',
  VERIFIED_ROUTES_BLOCKED:'Перевірені шляхи реалізації мають перешкоди.',
  CANONICAL_MATRIX_CLOSED_ROUTE_AGREEMENT:'Свідчення вказують на перешкоди для реалізації.',
  CANONICAL_MATRIX_ROUTE_AGREEMENT:'Свідчення щодо можливості реалізації узгоджуються.',
  NO_ADMISSIBLE_CURRENT_BRANCH:'Наявних свідчень недостатньо для однозначного висновку.',
  CONFLICTING_ROUTE_TESTIMONY:'Свідчення карти суперечливі.',
  NO_VERIFIED_PERFECTION:'Прямого підтвердження реалізації не встановлено.'
};
function conditionsOf(owner,visual) {
  return visual?.affetics_table?.expanded_engine_conditions ||
    owner.envelope.analysis?.engine_planet_conditions || {};
}
function conditionFor(conditions,planet) {
  if(!planet)return null;
  return conditions[String(planet).toLowerCase()] || conditions[planet] || null;
}
function strengthObservation(conditions, planet) {
  const name=planetLabel(planet);
  const row=conditionFor(conditions,planet);
  const d=row?.essential?.dignity || row?.essential;
  if(!name || d?.availability!=='CERTIFIED')return null;
  const neg=Array.isArray(d.essential_debilities)?d.essential_debilities:[];
  const pos=Array.isArray(d.essential_dignities)?d.essential_dignities:[];
  const state=neg.includes('fall')?'у падінні':neg.includes('detriment')?'у вигнанні':pos.includes('domicile')?'у власній обителі':pos.includes('exaltation')?'в екзальтації':pos.includes('triplicity')?'у своєму трипліцитеті':null;
  return state?name+' '+state+'.':null;
}
function legacyClientSummary(owner,visual) {
  const a=owner.envelope.analysis || {};
  const {modern,judgment:j,modernEvidence:m}=getPrimaryClientJudgment(owner.envelope);
  const raw=j?.status;
  // Do not turn a missing mechanism or a purely descriptive assessment into NO.
  const legacyOutcome=!modern && raw==='DETERMINATE' ? j?.outcome_status : null;
  const code=legacyOutcome==='PERFECTION_SUPPORTED'?'YES':legacyOutcome==='VERIFIED_ROUTES_BLOCKED'?'NO':raw;
  const positive=code==='YES', negative=code==='NO';
  const label=positive?'Так':negative?'Ні':code==='CONDITIONAL'?'Умовно':code==='MIXED'?'Неоднозначно':'Однозначної відповіді немає';
  const reasons=[];
  const add=t=>{t=clean(t);if(t&&!internalWords.test(t)&&!reasons.includes(t))reasons.push(t);};
  const reasonCodes=[...(Array.isArray(j?.reason_codes)?j.reason_codes:[]),j?.reason,j?.outcome_status];
  for(const key of reasonCodes)if(reasonMap[key])add(reasonMap[key]);
  // Use only clearly admitted modern role contacts, not mere future aspects.
  const branch=m?.systems?.REGIOMONTANUS?.PRIMARY;
  if(modern && (positive||negative) && Array.isArray(branch?.direct)){
    const evidence=branch.direct.find(v=>v?.testimony===(positive?'SUPPORT':'OBSTRUCTION')&&!v.intervening_context);
    const ev=evidence?.event;
    const aspect=aspectNames[ev?.aspect];
    const p1=planetLabel(ev?.planet_a || ev?.first_planet || ev?.source_planet);
    const p2=planetLabel(ev?.planet_b || ev?.second_planet || ev?.target_planet);
    if(aspect && p1 && p2)add('Рольовий контакт: '+p1+' — '+p2+' ('+aspect+').');
  }
  if(!modern){
    if(a.perfection_summary?.status==='NO_VERIFIED_PERFECTION' && !positive && !negative)
      add('Підтвердженого зв’язку, достатнього для висновку про реалізацію, не встановлено.');
  }
  // A bounded, already-grounded short reason can be used if the recorded
  // judgment contains ordinary Ukrainian prose rather than internal codes.
  if(typeof j?.reason==='string' && j.reason.length<=180 && /[іїєґа-я]/iu.test(j.reason))add(j.reason);
  const conditionRows=conditionsOf(owner,visual);
  const role=a.significators?.quesited?.planet;
  const observations=[strengthObservation(conditionRows,'Moon'),strengthObservation(conditionRows,role)].filter(Boolean);
  if(!reasons.length){
    add(positive?'За хорарним трактуванням свідчення сприятливі для реалізації.':
      negative?'За хорарним трактуванням переважають несприятливі свідчення.':
      code==='CONDITIONAL'?'Реалізація залежить від додаткових умов.':
      code==='MIXED'?'Є як сприятливі, так і несприятливі свідчення.':
      'Наявних свідчень недостатньо для певного висновку.');
  }
  // Traditional affetics are observations, not proof of the modern verdict.
  if(observations.length && reasons.length<2)add('Додатково: '+[...new Set(observations)].join(' '));
  return {label,explanation:reasons.slice(0,2).join(' '),code:positive?'YES':negative?'NO':code==='CONDITIONAL'?'CONDITIONAL':code==='MIXED'?'MIXED':'INDETERMINATE'};
}

// HORAR_CLIENT_SHORT_EXPERT_V12 — existing PDF editor, not a second model.
// The primary outcome is never inferred from free prose or an alternative.
const shortLabels={
  YES:'Сприятливі свідчення', NO:'Несприятливі свідчення',
  CONDITIONAL:'Залежить від умов', MIXED:'Неоднозначно',
  CONFLICTING:'Неоднозначно', SUPPORTING:'Є сприятливі ознаки',
  OBSTRUCTIVE:'Є перешкоди', INDETERMINATE:'Відповідь не визначено'
};
const shortFallback={
  YES:'За символічною оцінкою карти є свідчення на користь реалізації запитаного.',
  NO:'За символічною оцінкою карти свідчення несприятливі для реалізації запитаного.',
  CONDITIONAL:'Можливість реалізації залежить від додаткових умов; остаточний результат не визначено.',
  MIXED:'Є як сприятливі, так і несприятливі свідчення; однозначний результат не визначено.',
  CONFLICTING:'Свідчення суперечливі; однозначний результат не визначено.',
  SUPPORTING:'Є сприятливі ознаки, але їх недостатньо для певного висновку.',
  OBSTRUCTIVE:'Карта вказує на можливі труднощі. Це не означає категоричної відмови чи неможливості реалізації.',
  INDETERMINATE:'Наявних свідчень недостатньо для певного висновку.'
};
const vocShort=()=>({label:'Місяць без курсу — STOP',explanation:'На цей момент відповідь не визначено. Карту розраховано; трактування за обраним правилом зупинено.',code:'VOC',source:'VOC_STOP'});
function modernContext(owner){
  return owner.envelope?.analysis?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
}
export function clientVocBlocked(owner){
  const m=modernContext(owner);
  if(m?.primary_model!=='MODERN_10')return false;
  const g=m.consultation_gate;
  if(g?.policy==='MODERN_10_PLANETARY_VOC_STOP_V1')return g.status==='VOC';
  const states=new Set();
  for(const branch of Object.values(m.systems?.REGIOMONTANUS||{})){
    const l=branch?.lunar||{},h=l.history||{};
    if(l.contacts?.length||h.exact_at_epoch?.length)states.add('NOT_VOC');
    else if(h.planetary_void_candidate===true&&h.no_future_planetary_major_contact===true&&Number.isFinite(l.sign_exit_jd))states.add('VOC');
  }
  return (states.size===1&&states.has('VOC')) || (owner.attempts||[]).some(a=>
    a.analysis_sha256===owner.hash&&a.kind==='expert_interpretation'&&a.status==='HTTP_ERROR'&&a.http_status===409&&
    a.response?.code==='MOON_VOID_OF_COURSE'&&a.response?.consultation_gate?.status==='VOC');
}
function modernJudgment(owner){
  const m=modernContext(owner);
  if(m?.primary_model==='MODERN_10')return m.judgment||null;
  const p=owner.envelope?.primary_result||owner.envelope?.analysis?.primary_result;
  return p?.model==='MODERN_10'||p?.primary_model==='MODERN_10'||p?.doctrine_id==='MODERN_10'?p.judgment||null:null;
}
function modernCode(owner){
  const status=modernJudgment(owner)?.status;
  return Object.prototype.hasOwnProperty.call(shortLabels,status)?status:'INDETERMINATE';
}

// HORAR_COMPLETION_PDF_V1: non-event/compound result is not an event verdict.
function scopedKind(owner){
  const v=owner.envelope?.analysis?.doctrine_comparison?.contextual_judgment_v78;
  const m=modernContext(owner),rows=m?.systems?.REGIOMONTANUS;
  if(m?.primary_model!=='MODERN_10'||m.judgment||!rows||!Object.keys(rows).length)return null;
  const semantic=owner.envelope?.analysis?.semantic_metadata?.semantic_contract_v75;
  if(v?.complex||semantic?.status==='COMPLEX_ROLE_GRAPH_SYMBOLIC')return 'COMPLEX';
  const branch=rows.PRIMARY;
  if(!branch||Object.keys(rows).length!==1)return null;
  return branch.intent==='EVENT'?'SINGLE_EVENT':'DESCRIPTIVE';
}
function acceptedScopedClientExpert(owner){
  const kind=scopedKind(owner);
  if(!kind||clientVocBlocked(owner))return null;
  const m=modernContext(owner);
  for(const a of [...(owner.attempts||[])].reverse()){
    const response=a.response,e=response?.expert_interpretation;
    if(a.kind!=='expert_interpretation'||a.status!=='RECEIVED'||a.http_status!==200||
       a.analysis_sha256!==owner.hash||response?.analysis_sha256!==owner.hash)continue;
    if(e?.mode!=='AI_VALIDATED_PROSE'||e.prose_contract!=='MODERN_SCOPED_EXPERT_V1'||
       e.scope_contract!=='MODERN_COMPLETION_V1'||e.scope_kind!==kind||
       e.primary_status!=='INDETERMINATE'||e.expert_draft?.primary_status!=='INDETERMINATE'||
       e.factual_authority!=='ARCHIVE_GROUNDED_SERVER'||e.narrative_authority!=='AI_REVIEWED_SYMBOLIC_INTERPRETATION'||
       e.expert_review?.accepted!==true||!Array.isArray(e.expert_review?.issues)||e.expert_review.issues.length)continue;
    const c=e.completion_evidence,real=m.systems.REGIOMONTANUS,reported=c?.systems?.REGIOMONTANUS;
    if(c?.version!=='MODERN_COMPLETION_V1'||c.scope!==kind||c.combined_judgment!==null||c.real_event_date!==null||
       c.epoch_jd!==owner.envelope.analysis.chart?.jd_ut||!reported||
       Object.keys(real).length!==Object.keys(reported).length)continue;
    if(!Object.entries(real).every(([k,r])=>['subject','matter'].every(role=>{
      const x=r.binding?.roles?.[role],y=reported[k]?.roles?.[role];
      return x&&y&&x.planet===y.planet&&x.radical_house===y.house;
    })))continue;
    const answer=e.expert_draft?.paragraphs?.find(p=>p.section==='ANSWER');
    if(!answer||!Array.isArray(answer.fact_ids)||
       !['PARAM:MODERN_EXPERT:QUESTION','PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT','PARAM:MODERN_EXPERT:COMPLETION'].every(x=>answer.fact_ids.includes(x)))continue;
    const text=clean(answer.text);
    if(!text||internalWords.test(text))continue;
    return {text,expert:e};
  }
  return null;
}
export function acceptedClientExpert(owner){
  const m=modernContext(owner);
  if(m?.primary_model!=='MODERN_10'||clientVocBlocked(owner))return null;
  const j=modernJudgment(owner);
  if(!j)return acceptedScopedClientExpert(owner);
  for(const a of [...(owner.attempts||[])].reverse()){
    const response=a.response,e=response?.expert_interpretation;
    if(a.kind!=='expert_interpretation'||a.status!=='RECEIVED'||a.http_status!==200||
       a.analysis_sha256!==owner.hash||response?.analysis_sha256!==owner.hash)continue;
    if(e?.mode!=='AI_VALIDATED_PROSE'||!['MODERN_EXPERT_PROSE_V4_1','MODERN_EXPERT_PROSE_V5_NOTES'].includes(e.prose_contract)||
       e.primary_status!==j.status||e.expert_draft?.primary_status!==j.status||
       e.factual_authority!=='ARCHIVE_GROUNDED_SERVER'||e.narrative_authority!=='AI_REVIEWED_SYMBOLIC_INTERPRETATION'||
       e.expert_review?.accepted!==true||!Array.isArray(e.expert_review?.issues)||e.expert_review.issues.length)continue;
    const answer=e.expert_draft?.paragraphs?.find(p=>p.section==='ANSWER');
    if(!answer||!Array.isArray(answer.fact_ids)||
       !['PARAM:MODERN_EXPERT:QUESTION','PARAM:MODERN_EXPERT:PRIMARY_JUDGMENT'].every(x=>answer.fact_ids.includes(x)))continue;
    const text=clean(answer.text);
    if(!text||internalWords.test(text))continue;
    return {text,expert:e};
  }
  return null;
}
function shortAnswer(text){
  // Keep complete sentences, never cut a conclusion halfway. One concise
  // sentence is enough; the outcome label conveys the authoritative direction.
  const chunks=text.match(/[^.!?]+(?:[.!?]+(?=\s|$)|$)/gu)||[];
  const sentence=clean(chunks[0]||'');
  return sentence.length>=35&&sentence.length<=270&&!internalWords.test(sentence)?sentence:'';
}
function baseRelationshipClientSummary(owner,visual){
  if(clientVocBlocked(owner))return vocShort();
  const p=owner.envelope?.primary_result||owner.envelope?.analysis?.primary_result;
  const m=modernContext(owner);
  if(m?.primary_model!=='MODERN_10'&&p?.model!=='MODERN_10'&&p?.primary_model!=='MODERN_10'&&p?.doctrine_id!=='MODERN_10')
    return legacyClientSummary(owner,visual);
  const code=modernCode(owner),accepted=acceptedClientExpert(owner);
  const sentence=accepted?shortAnswer(accepted.text):'';
  const kind=scopedKind(owner);
  if(kind)return {label:kind==='COMPLEX'?'Складена символічна оцінка':'Символічна оцінка',
    explanation:sentence||'Окреме судження про здійснення події не встановлено. Перевірте опис ролей та умов перед збереженням.',
    code:'INDETERMINATE',source:sentence?'VERIFIED_EXPERT_ANSWER':'PRIMARY_SYMBOLIC_SUMMARY'};
  return {label:shortLabels[code],explanation:sentence||shortFallback[code],code,
          source:sentence?'VERIFIED_EXPERT_ANSWER':'PRIMARY_SYMBOLIC_SUMMARY'};
}
async function previousArchiveEnsureClientSummaryV1(owner,visual,isCurrent=()=>true){
  if(clientVocBlocked(owner)||!isCurrent())return clientSummary(owner,visual);
  const j=modernJudgment(owner);
  if((!scopedKind(owner)&&(!j||!Object.prototype.hasOwnProperty.call(shortLabels,j.status)))||acceptedClientExpert(owner))
    return clientSummary(owner,visual);
  // A report click may request the normal Expert endpoint once, but never
  // duplicate an existing in-flight request or retry a failed one silently.
  const attempts=(owner.attempts||[]).filter(a=>a.kind==='expert_interpretation');
  if(attempts.some(a=>a.status==='PENDING'))throw Error('Трактування ще формується. Відкрийте звіт після його завершення.');
  if(!attempts.length){
    if(!isCurrent())return clientSummary(owner,visual);
    try{
      await fetchForReport(owner,'expert_interpretation','/api/horary/analyses/'+encodeURIComponent(owner.hash)+'/expert-interpretation',{
        method:'POST',credentials:'same-origin',cache:'no-store',
        headers:{'Accept':'application/json','Content-Type':'application/json','X-Horary-Request':'1'},body:'{}'
      });
    }catch(error){/* Explicit source note in editor; never invent an AI result. */}
  }
  return clientSummary(owner,visual);
}
function clientCellText(cell) {
  let text=clean(cell?.innerText ?? cell?.textContent ?? '');
  const meters=[...cell.querySelectorAll('meter')];
  if(meters.length>=2){
    const v=meters.map(x=>Number(x.value));
    if(v.every(Number.isFinite))text='+'+v[0]+' / −'+Math.abs(v[1]);
  }
  for(const [key,value] of Object.entries(signNames))text=text.replace(new RegExp('\\b'+key+'\\b','g'),value);
  text=text.replace(/\bDIRECT\b/g,'Прямий').replace(/\bRETROGRADE\b/g,'Ретр.').replace(/\bSTATIONARY\b/g,'Стац.');
  return internalWords.test(text)?'—':text||'—';
}
export function readClientAffetics(root,owner,visual) {
  const native=root?.querySelector('#horary-engine-native-v2');
  const table=native?.querySelector('table.he-zet') || [...(native?.querySelectorAll('table') || [])].find(t=>t.getClientRects().length);
  if(!table)return null;
  const header=table.tHead?.rows?.[0] || table.rows[0];
  if(!header)return null;
  const headers=[...header.cells].map(c=>clientCellText(c));
  const rows=[];
  for(const row of table.rows){
    if(row===header || !row.getClientRects().length || row.cells.length!==headers.length)continue;
    const cells=[...row.cells].map(c=>{
      const text=clientCellText(c);
      const cls=String(c.className||'');
      return {text,tone:/he-positive/.test(cls)?'positive':/he-negative/.test(cls)?'negative':'neutral'};
    });
    const strength=pdfNativeStrengthV20(row,table,headers,owner,visual);
    if(strength)cells[headers.indexOf('±')]={text:'',tone:'neutral',strength};
    if(cells[0]?.text!=='—')rows.push(cells);
  }
  verifyPdfNativeRowsV20(table,headers,rows,owner);
  return rows.length?{headers,rows}:null;
}
function displayMoment(event) {
  const e=event||{};
  const local=clean(e.local_datetime||e.datetime);
  const utc=clean(e.utc_datetime);
  const tz=clean(e.timezone||e.timezone_name);
  let when=local || utc;
  if(local){
    const m=local.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})(?::(\d{2}))?/);
    if(m)when=m[3]+'.'+m[2]+'.'+m[1]+' '+m[4]+(m[5]?':'+m[5]:'');
  } else if(utc){
    try{when=new Intl.DateTimeFormat('uk-UA',{dateStyle:'short',timeStyle:'medium',timeZone:tz||'UTC'}).format(new Date(utc));}catch{}
  }
  return [when,clean(e.location_name||e.location),tz].filter(Boolean).join('  ·  ');
}
function canvasMeasure(){
  const ctx=document.createElement('canvas').getContext('2d');
  return (value,size=20,bold=false,serif=false)=>{
    ctx.font=(bold?'700 ':'400 ')+size+'px '+(serif?'Georgia, serif':'Arial, sans-serif');
    return ctx.measureText(value).width;
  };
}
function wrapText(text,width,size,measure,bold=false,serif=false){
  const words=clean(text).split(/\s+/).filter(Boolean);
  const lines=[];let line='';
  for(let word of words){
    if(measure(word,size,bold,serif)>width){
      if(line){lines.push(line);line='';}
      let part='';
      for(const ch of word){
        if(part&&measure(part+ch,size,bold,serif)>width){lines.push(part);part='';}
        part+=ch;
      }
      line=part;continue;
    }
    const next=line?line+' '+word:word;
    if(line&&measure(next,size,bold,serif)>width){lines.push(line);line=word;}else line=next;
  }
  if(line)lines.push(line);
  return lines.length?lines:['—'];
}
const PW=1000,PH=1414,M=52,CW=PW-2*M;
function svgPage(parts) {
  return '<svg xmlns="http://www.w3.org/2000/svg" width="'+PW+'" height="'+PH+'" viewBox="0 0 '+PW+' '+PH+'">'+
    '<rect width="100%" height="100%" fill="#fff"/><rect x="18" y="18" width="964" height="1378" rx="8" fill="none" stroke="'+clientColors.line+'"/>'+
    parts.join('')+'</svg>';
}
function textSvg(x,y,text,size=20,opts={}) {
  return '<text x="'+x+'" y="'+y+'" font-family="'+(opts.serif?'Georgia, serif':'Arial, sans-serif')+'" font-size="'+size+'" font-weight="'+(opts.bold?'700':'400')+'" fill="'+(opts.color||clientColors.ink)+'"'+(opts.center?' text-anchor="middle"':'')+'>'+esc(text)+'</text>';
}
function linesSvg(parts,lines,x,y,size,step,opts={}){
  for(const line of lines){parts.push(textSvg(x,y,line,size,opts));y+=step;}
  return y;
}
function rule(parts,y,x=M,width=CW){parts.push('<path d="M'+x+' '+y+'h'+width+'" stroke="'+clientColors.line+'" stroke-width="1"/>');}
function cardRect(parts,x,y,w,h,fill=clientColors.tint){
  parts.push('<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="12" fill="'+fill+'"/>');
}
function footer(parts,index,total){
  // HORAR_CLIENT_PDF_NO_FOOTER_V1
}
function pageHeader(parts,secondary=false){
  if(secondary){parts.push(textSvg(M,70,'ХОРАРНА КАРТА  /  АФЕТИКА',24,{bold:true,color:clientColors.wine}));rule(parts,88);return 110;}
  parts.push('<path d="M270 65H434 M566 65H730" stroke="'+clientColors.gold+'" stroke-width="1.5"/>');
  parts.push('<circle cx="500" cy="65" r="20" fill="'+clientColors.gold+'"/><path d="M464 48a20 20 0 1 0 0 34a25 25 0 0 1 0-34M536 48a20 20 0 1 1 0 34a25 25 0 0 0 0-34" fill="'+clientColors.gold+'"/>');
  parts.push(textSvg(500,132,'ХОРАРНА КАРТА',45,{bold:true,serif:true,center:true}));
  parts.push(textSvg(500,161,'ВІДПОВІДЬ НА КОНКРЕТНЕ ПИТАННЯ',15,{center:true,color:clientColors.muted}));
  return 184;
}
// SVG template: repeated page header, question, answer, chart slot,
// exact table values with line wrapping, and footer. Pagination is based
// on measured row height; no fixed clipping or missing rows.
// V11: single A4 page, editorial two-column composition and intact affetics.
export function buildClientReportPages(model,measure){
  const parts=[];
  let y=pageHeader(parts);
  const title='Карта питання'+(model.identity.name?' для '+model.identity.name:'')+(model.identity.city?', '+model.identity.city:'');
  const titleLines=wrapText(title,CW-36,29,measure,true,true);
  cardRect(parts,M,y,CW,titleLines.length*37+24);
  y=linesSvg(parts,titleLines,500,y+39,29,37,{center:true,bold:true,serif:true,color:clientColors.wine})-37+29;
  y=linesSvg(parts,wrapText(model.moment||'Момент карти не вказано',CW,16,measure),M,y+25,16,21,{color:clientColors.muted})+7;
  const questionLines=wrapText(model.question||'Питання не вказано',CW-42,23,measure,true);
  const questionH=questionLines.length*29+53;
  cardRect(parts,M,y,CW,questionH);
  parts.push(textSvg(M+21,y+24,'ПИТАННЯ',14,{bold:true,color:clientColors.wine}));
  linesSvg(parts,questionLines,M+21,y+51,23,29,{bold:true});y+=questionH+25;
  const bodyY=y;
  const leftW=430,rightX=M+456,rightW=CW-456;
  parts.push(textSvg(M,bodyY+16,'КАРТА ПИТАННЯ',15,{bold:true,color:clientColors.wine}));
  const chartSlot={x:M,y:bodyY+30,w:leftW,h:410};
  const answer=wrapText(model.summary.label,rightW-42,30,measure,true,true);
  const explain=wrapText(model.summary.explanation,rightW-42,20,measure);
  const answerH=answer.length*36+explain.length*27+90;
  cardRect(parts,rightX,bodyY,rightW,Math.max(260,answerH),'#fbf5f4');
  parts.push('<rect x="'+rightX+'" y="'+bodyY+'" width="'+rightW+'" height="'+Math.max(260,answerH)+'" rx="12" stroke="#dac0c1" fill="none"/>');
  parts.push(textSvg(rightX+21,bodyY+29,'ВІДПОВІДЬ',15,{bold:true,color:clientColors.wine}));
  let ay=linesSvg(parts,answer,rightX+21,bodyY+68,30,36,{bold:true,serif:true,color:clientColors.wine});
  rule(parts,ay-17,rightX+21,rightW-42);
  linesSvg(parts,explain,rightX+21,ay+9,20,27);
  // A small decorative ornament occupies only genuinely unused space.
  if(answerH<340){
    const cy=bodyY+390,cx=rightX+rightW/2;
    parts.push('<circle cx="'+cx+'" cy="'+cy+'" r="27" stroke="#c3b19c" fill="none"/><path d="M'+(cx-57)+' '+cy+'h34m46 0h34" stroke="#c3b19c"/><path d="M'+cx+' '+(cy-18)+'l4 14 14 4-14 4-4 14-4-14-14-4 14-4z" fill="#b29a7d"/>');
  }
  y=bodyY+Math.max(456,answerH+22);
  const table=model.table;
  if(table?.headers?.length&&table.rows.length){
    const n=table.headers.length;
    const weights=table.headers.map((v,i)=>i===0?2.45:v==='±'?1.25:/^(?:R|E|T|t|f|D|F|[+\-])$/.test(v)?0.67:/Пози|Полож|Рух|Дім|Стан|°/i.test(v)?1.45:1);
    const sum=weights.reduce((a,b)=>a+b,0),widths=weights.map(w=>CW*w/sum);
    const font=n>12?13:n>8?15:17,step=font+4;
    const calc=cells=>cells.map((v,i)=>wrapText(typeof v==='string'?v:v.text,Math.max(14,widths[i]-9),font,measure));
    const head=calc(table.headers),headerH=Math.max(29,...head.map(v=>v.length*step+9));
    parts.push(textSvg(M,y+17,'АФЕТИКА · ПОКАЗНИКИ ПЛАНЕТ',19,{bold:true,serif:true,color:clientColors.wine}));y+=29;
    let x=M;parts.push('<rect x="'+M+'" y="'+y+'" width="'+CW+'" height="'+headerH+'" fill="'+clientColors.tint+'"/>');
    head.forEach((ls,i)=>{linesSvg(parts,ls,x+4,y+font+4,font,step,{bold:true});x+=widths[i];});y+=headerH;
    for(const row of table.rows){
      const ls=calc(row),rh=Math.max(27,...ls.map(v=>v.length*step+8));x=M;
      for(let i=0;i<n;i++){
        const tone=row[i]?.tone;
        if(tone==='positive'||tone==='negative')parts.push('<rect x="'+x+'" y="'+y+'" width="'+widths[i]+'" height="'+rh+'" fill="'+(tone==='positive'?'#eaf3eb':'#f9ebed')+'"/>');
        if(row[i]?.strength)pdfStrengthSvgV20(parts,row[i].strength,x,y,widths[i],rh);
        else linesSvg(parts,ls[i],x+4,y+font+3,font,step,{color:tone==='positive'?'#24633f':tone==='negative'?clientColors.wine:clientColors.ink});
        x+=widths[i];
      }
      rule(parts,y+rh);y+=rh;
    }
    const legend='R — обитель, E — екзальтація, T — трипліцитет, t — терм, f — фас, D — вигнання, F — падіння. Зелений: гідність; бордовий: слабкість.';
    y=linesSvg(parts,wrapText(legend,CW,14,measure),M,y+20,14,18,{color:clientColors.muted});
  }
  // Uniform fit preserves geometry, all rows and all text. Refuse an
  // unusually long draft rather than emit an unreadably tiny document.
  const scale=Math.min(1,(PH-110-38)/Math.max(1,y-38));
  if(scale<0.73)throw Error('Документ завеликий для однієї читабельної сторінки A4. Скоротіть запитання або пояснення.');
  const dx=(PW-PW*scale)/2,dy=38*(1-scale);
  const fitted=['<g transform="translate('+dx+' '+dy+') scale('+scale+')">'+parts.join('')+'</g>'];
  footer(fitted,1,1);
  return [{svg:svgPage(fitted),chartSlot:{x:dx+chartSlot.x*scale,y:dy+chartSlot.y*scale,w:chartSlot.w*scale,h:chartSlot.h*scale},scale}];
}
// V10: XML verification + two independent URL transports. Blob-only
// decoding is not reliable under all browser content security policies.
export function svgDataUrl(svg){
  return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
}
function parseSvg(svg,kind='SVG'){
  const value=String(svg||'').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'');
  const doc=new DOMParser().parseFromString(value,'image/svg+xml');
  if(doc.querySelector('parsererror') || doc.documentElement.localName!=='svg' || doc.documentElement.namespaceURI!=='http://www.w3.org/2000/svg'){
    throw Error(kind+': некоректна структура SVG.');
  }
  const root=doc.documentElement;
  for(const node of root.querySelectorAll('script,iframe,object,embed,foreignObject'))node.remove();
  for(const node of [root,...root.querySelectorAll('*')]){
    for(const attr of [...node.attributes]){
      if(/^on/i.test(attr.name)||(/^(?:href|xlink:href|src)$/i.test(attr.name)&&!attr.value.startsWith('#')))node.removeAttributeNode(attr);
    }
  }
  const box=root.getAttribute('viewBox')?.trim().split(/[\s,]+/).map(Number);
  if(box?.length===4&&box.every(Number.isFinite)&&box[2]>0&&box[3]>0){
    root.setAttribute('width',String(box[2]));root.setAttribute('height',String(box[3]));
  }
  return root;
}
async function loadSvgUrl(url){
  const img=new Image();
  await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Перевищено час завантаження SVG.')),10000);
    img.onload=()=>{clearTimeout(timer);resolve();};
    img.onerror=()=>{clearTimeout(timer);reject(Error('Браузер відхилив зображення SVG.'));};
    img.src=url;
  });
  if(!img.naturalWidth||!img.naturalHeight)throw Error('SVG не має розмірів.');
  return img;
}
async function svgImage(svg,kind='Сторінка PDF'){
  const root=parseSvg(svg,kind);
  const xml=new XMLSerializer().serializeToString(root);
  const errors=[];
  try{return await loadSvgUrl(svgDataUrl(xml));}catch(e){errors.push('data: '+e.message);}
  const url=URL.createObjectURL(new Blob([xml],{type:'image/svg+xml;charset=utf-8'}));
  try{return await loadSvgUrl(url);}catch(e){errors.push('blob: '+e.message);}
  finally{URL.revokeObjectURL(url);}
  // A local same-origin image URL avoids img-src data/blob restrictions.
  // The server holds only a short-lived sanitized SVG in memory.
  try{
    const response=await fetch('/api/horary/client-report-svg',{
      method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{'Content-Type':'application/json','X-Horary-Request':'1'},
      body:JSON.stringify({svg:xml})
    });
    const data=await response.json().catch(()=>({}));
    if(!response.ok||!/^[a-f0-9]{64}$/.test(data.token||''))throw Error(data.message||'Локальний рендерер недоступний (HTTP '+response.status+').');
    return await loadSvgUrl('/api/horary/client-report-svg/'+data.token);
  }catch(e){errors.push('local: '+e.message);}
  throw Error(kind+': '+errors.join(' / '));
}
function chooseChartSvg(chart){
  const errors=[];
  for(const value of [...new Set([chart.styled,chart.raw].filter(Boolean))]){
    try{return new XMLSerializer().serializeToString(parseSvg(value,'Карта'));}catch(e){errors.push(e.message);}
  }
  throw Error(errors.join(' / ')||'Графічна карта відсутня.');
}
// Inline DOM preview never depends on img-src blob: or data: permissions.
// Use a shadow root so the page's SVG IDs and styles remain isolated.
function inlineClientPages(pages,chartXml){
  const fragment=document.createDocumentFragment();
  for(const [i,page] of pages.entries()){
    const host=document.createElement('div');host.className='hce-page';
    host.setAttribute('role','img');host.setAttribute('aria-label','Сторінка '+(i+1)+' з '+pages.length);
    const shadow=host.attachShadow({mode:'open'});
    const svg=document.importNode(parseSvg(page.svg),true);
    svg.style.display='block';svg.style.width='100%';svg.style.height='auto';
    if(page.chartSlot&&chartXml){
      const q=page.chartSlot,chart=document.importNode(parseSvg(chartXml,'Карта'),true);
      chart.setAttribute('x',String(q.x));chart.setAttribute('y',String(q.y));chart.setAttribute('width',String(q.w));chart.setAttribute('height',String(q.h));chart.setAttribute('preserveAspectRatio','xMidYMid meet');
      chart.style.removeProperty('width');chart.style.removeProperty('height');
      svg.append(chart);
    }
    shadow.append(svg);fragment.append(host);
  }
  return fragment;
}
function styledChartSvg(root){
  const host=root?.querySelector('#horary-live-wheel-host');
  const source=host?.querySelector('svg.horary-chart-svg')||host?.querySelector('svg[viewBox]')||host?.querySelector('svg')||root?.querySelector('svg.horary-chart-svg');
  if(!source)return null;
  const copy=source.cloneNode(true);
  const originals=[source,...source.querySelectorAll('*')],copies=[copy,...copy.querySelectorAll('*')];
  const props=['color','fill','fill-opacity','stroke','stroke-width','stroke-opacity','stroke-dasharray','stroke-linecap','stroke-linejoin','opacity','font-family','font-size','font-weight','font-style','text-anchor','dominant-baseline','visibility','display'];
  originals.forEach((el,i)=>{
    const dst=copies[i],cs=getComputedStyle(el);
    if(!dst?.style)return;
    for(const prop of props){const v=cs.getPropertyValue(prop);if(v&&!/url\((?!["']?#)/i.test(v))dst.style.setProperty(prop,v);}
  });
  const box=source.viewBox?.baseVal;
  if(box?.width>0&&box?.height>0){copy.setAttribute('width',String(box.width));copy.setAttribute('height',String(box.height));}
  return markup(copy);
}
async function rasterPage(page,chartImage){
  const img=await svgImage(page.svg,'Макет PDF');
  const scale=3;
  const canvas=document.createElement('canvas');canvas.width=PW*scale;canvas.height=PH*scale;
  const ctx=canvas.getContext('2d');ctx.scale(scale,scale);
  ctx.fillStyle='#fff';ctx.fillRect(0,0,PW,PH);ctx.drawImage(img,0,0,PW,PH);
  if(page.chartSlot){
    const q=page.chartSlot,ratio=Math.min(q.w/chartImage.naturalWidth,q.h/chartImage.naturalHeight);
    const w=chartImage.naturalWidth*ratio,h=chartImage.naturalHeight*ratio;
    ctx.drawImage(chartImage,q.x+(q.w-w)/2,q.y+(q.h-h)/2,w,h);
  }
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',0.96));
  if(!blob)throw Error('Не вдалося сформувати сторінку PDF.');
  return {width:canvas.width,height:canvas.height,bytes:new Uint8Array(await blob.arrayBuffer()),canvas};
}
// Minimal standards-based PDF writer. JPEG page images are embedded directly;
// no remote fonts, PDF libraries, print dialog or network request is needed.
export function pdfFromJpegs(images){
  if(!images.length)throw Error('No PDF pages');
  const enc=new TextEncoder(),chunks=[],offsets=[0];let length=0;
  const add=v=>{const b=typeof v==='string'?enc.encode(v):v;chunks.push(b);length+=b.length;};
  const object=(id,head,body=null)=>{offsets[id]=length;add(id+' 0 obj\n'+head);if(body){add('\nstream\n');add(body);add('\nendstream');}add('\nendobj\n');};
  add('%PDF-1.4\n');add(new Uint8Array([37,226,227,207,211,10]));
  object(1,'<< /Type /Catalog /Pages 2 0 R >>');
  object(2,'<< /Type /Pages /Count '+images.length+' /Kids ['+images.map((_,i)=>(3+i*3)+' 0 R').join(' ')+'] >>');
  images.forEach((im,i)=>{
    const page=3+i*3,image=page+1,content=page+2;
    object(page,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.276 841.89] /Resources << /XObject << /Im0 '+image+' 0 R >> >> /Contents '+content+' 0 R >>');
    object(image,'<< /Type /XObject /Subtype /Image /Width '+im.width+' /Height '+im.height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+im.bytes.length+' >>',im.bytes);
    const stream=enc.encode('q\n595.276 0 0 841.89 0 0 cm\n/Im0 Do\nQ\n');
    object(content,'<< /Length '+stream.length+' >>',stream);
  });
  const xref=length,count=3+images.length*3;
  add('xref\n0 '+count+'\n0000000000 65535 f \n');
  for(let i=1;i<count;i++)add(String(offsets[i]).padStart(10,'0')+' 00000 n \n');
  add('trailer\n<< /Size '+count+' /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
  const bytes=new Uint8Array(length);let off=0;for(const c of chunks){bytes.set(c,off);off+=c.length;}return bytes;
}
// HORAR_CLIENT_PDF_EDITOR_V9
export function validateClientDraft(draft){
  const name=usableName(draft.identity?.name),city=usableName(draft.identity?.city);
  const question=clean(draft.question),label=clean(draft.summary?.label),explanation=clean(draft.summary?.explanation);
  if(!name||!city)return 'Вкажіть ім’я та місто клієнта.';
  if(name.length>80||city.length>80)return 'Ім’я та місто мають містити не більше 80 символів.';
  if(!question||!label||!explanation)return 'Заповніть запитання, відповідь і пояснення.';
  if(question.length>1000||label.length>100||explanation.length>800)return 'Скоротіть текст до дозволеного обсягу.';
  if([name,city,question,label,explanation].some(t=>internalWords.test(t)))return 'Приберіть службові терміни з тексту клієнтського документа.';
  return '';
}
async function archiveClientPdf(owner,identity,bytes,archiveIdentity=null){
  let binary='';
  for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));
  const response=await fetch('/api/horary/analyses/'+encodeURIComponent(owner.hash)+'/client-report',{
    method:'POST',credentials:'same-origin',cache:'no-store',
    headers:{'Content-Type':'application/json','X-Horary-Request':'1'},
    body:JSON.stringify({name:identity.name,city:identity.city,pdf_base64:btoa(binary),...(archiveIdentity?{archive_identity:archiveIdentity}:{})})
  });
  const data=await response.json().catch(()=>({}));
  if(!response.ok||data.status!=='SAVED')throw Error(data.message||'Не вдалося зберегти PDF у папці звітів.');
  return data;
}
function openClientEditor(owner,model,chart,identityLocked){
  return new Promise(resolve=>{
    const dlg=document.createElement('dialog');
    dlg.id='horar-client-editor-v9';
    dlg.setAttribute('aria-labelledby','horar-client-editor-title');
    const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
    const makeButton=(text,cls)=>{const b=el('button',cls,text);b.type='button';return b;};
    const header=el('header','hce-header');
    const heading=el('h2','', 'Звіт для клієнта');
    heading.id='horar-client-editor-title';
    const close=makeButton('Закрити','hce-close');
    header.append(heading,close);
    const layout=el('div','hce-layout'),form=el('div','hce-form'),preview=el('div','hce-preview');
    const previewTitle=el('div','hce-preview-title','Попередній перегляд PDF');
    const sheets=el('div','hce-sheets');
    preview.append(previewTitle,sheets);
    const fields=[];
    function field(title,value,max,multi=false,readOnly=false){
      const label=el('label','hce-field');
      const caption=el('span','',title);
      const input=el(multi?'textarea':'input');
      input.value=value||'';input.maxLength=max;input.readOnly=readOnly;
      if(multi)input.rows=title==='Пояснення'?5:3;
      else input.type='text';
      label.append(caption,input);form.append(label);fields.push(input);
      return input;
    }
    const archiveIdentity=identityLocked?{name:model.identity.name,city:model.identity.city}:null;
    const name=field('Ім’я клієнта',model.identity.name,80,false);
    const city=field('Місто',model.identity.city,80,false);
    if(identityLocked)form.append(el('p','hce-note','Ім’я та місто можна виправити для PDF. Прив’язка карти до клієнта в базі не змінюється.'));
    const question=field('Запитання',model.question,1000,true);
    const blocked=model.summary.code==='VOC';
    const answer=field('Коротка відповідь',model.summary.label,100,false,false);
    const explanation=field('Пояснення',model.summary.explanation,800,true,false);
    if(blocked)form.append(el('p','hce-note','Прогноз зупинено через Місяць без курсу. Текст документа можна редагувати.'));
    else if(model.summary.source==='PRIMARY_SYMBOLIC_SUMMARY')form.append(el('p','hce-note','Показано короткий висновок карти. Перевірене трактування недоступне; перевірте текст перед збереженням.'));
    else if(model.summary.source==='VERIFIED_EXPERT_ANSWER')form.append(el('p','hce-note','Коротку відповідь перенесено з перевіреного трактування цієї карти.'));
    const moment=el('p','hce-note','Момент карти: '+(model.moment||'не вказано'));
    form.append(moment,el('p','hce-note','Карта й таблиця афетики залишаються без змін. Правки тексту стосуються лише цього документа.'));
    const footer=el('footer','hce-footer'),message=el('p','hce-message','');
    message.setAttribute('role','status');message.setAttribute('aria-live','polite');
    const actions=el('div','hce-actions');
    const reset=makeButton('Відновити текст'),update=makeButton('Оновити перегляд'),save=makeButton('Зберегти PDF');
    save.disabled=true;actions.append(reset,update,save);
    footer.append(message,actions);
    layout.append(form,preview);dlg.append(header,layout,footer);document.body.append(dlg);
    let revision=0,rendered=null,urls=[],timer=null,closed=false,saving=false,rendering=false;
    const valid=()=>!closed&&session===owner&&validSession();
    function read(){return {...model,identity:{name:clean(name.value),city:clean(city.value)},question:clean(question.value),summary:{...model.summary,label:clean(answer.value),explanation:clean(explanation.value)}};}
    let draftSignature=JSON.stringify(read());
    function clearUrls(){for(const url of urls)URL.revokeObjectURL(url);urls=[];}
    function setBusy(b){saving=b;close.disabled=b;reset.disabled=b;update.disabled=b;for(const f of fields)f.disabled=b;save.disabled=b||!rendered||rendered.revision!==revision;}
    function finish(){
      if(closed)return;
      closed=true;revision++;clearTimeout(timer);clearUrls();
      if(dlg.open)dlg.close();dlg.remove();resolve();
    }
    // HORAR_CLIENT_DELIVERY_V84: the visible draft is independent of the
    // save validator and of an older asynchronous raster job.
    function paintDraftV84(draft){
      try{
        const pages=buildClientReportPages(draft,canvasMeasure());
        let xml=null;
        try{xml=chooseChartSvg(chart);}catch(e){/* text preview remains visible */}
        sheets.replaceChildren(inlineClientPages(pages,xml));clearUrls();
        previewTitle.textContent='Попередній перегляд PDF · чернетка';
        return '';
      }catch(err){
        // Never leave an old canvas looking like the new edited document.
        sheets.replaceChildren(el('p','hce-note','Поточна чернетка не поміщається або не може бути відображена.'));
        clearUrls();
        previewTitle.textContent='Попередній перегляд PDF · чернетка не готова';
        return err?.message||'Не вдалося побудувати поточну чернетку.';
      }
    }
    function dirty(){
      if(closed||saving)return;
      const draft=read(),signature=JSON.stringify(draft);
      // Text inputs emit change again on blur. Clicking Save must not
      // invalidate the already-rendered revision for the same draft.
      if(signature===draftSignature)return;
      draftSignature=signature;
      revision++;rendered=null;save.disabled=true;
      const layoutError=paintDraftV84(draft);
      const error=validateClientDraft(draft);
      message.textContent=layoutError||error||'Є незбережені зміни. Оновлюємо перегляд…';
      clearTimeout(timer);timer=setTimeout(renderPreview,350);
    }
    let chartImageCache=null;
    async function getChartImage(chartXml){
      if(chartImageCache?.xml===chartXml)return chartImageCache.image;
      try{const image=await svgImage(chartXml,'Графічна карта');chartImageCache={xml:chartXml,image};return image;}
      catch(error){
        if(chart.raw && chart.raw!==chartXml){
          const raw=new XMLSerializer().serializeToString(parseSvg(chart.raw,'Карта'));
          if(raw!==chartXml){const image=await svgImage(raw,'Оригінальна карта');chartImageCache={xml:raw,image};return image;}
        }
        throw error;
      }
    }
    async function renderPreview(){
      clearTimeout(timer);
      if(!valid()){finish();return;}
      if(saving||rendering)return;
      const token=revision,draft=read();
      // Missing identity is allowed for preview, but never for saving.
      const error=validateClientDraft(draft);
      const missingIdentity=!usableName(draft.identity.name)||!usableName(draft.identity.city);
      const otherError=validateClientDraft({...draft,identity:{name:usableName(draft.identity.name)||'Клієнт',city:usableName(draft.identity.city)||'Місто'}});
      if(otherError){rendered=null;save.disabled=true;const layoutError=paintDraftV84(draft);message.textContent=layoutError||otherError;return;}
      rendering=true;save.disabled=true;message.textContent='Формування попереднього перегляду…';
      const nextUrls=[];
      try{
        const pages=buildClientReportPages(draft,canvasMeasure());
        let chartXml=null,chartError=null;
        try{chartXml=chooseChartSvg(chart);}catch(err){chartError=err;}
        sheets.replaceChildren(inlineClientPages(pages,chartXml));clearUrls();
        previewTitle.textContent='Попередній перегляд PDF · '+pages.length+' стор.';
        if(chartError)throw chartError;
        const chartImage=await getChartImage(chartXml);
        const images=[];
        for(const page of pages){
          if(!valid()||token!==revision)return;
          images.push(await rasterPage(page,chartImage));
        }
        if(!valid()||token!==revision)return;
        const fragment=document.createDocumentFragment();
        images.forEach((image,i)=>{
          const canvas=image.canvas;canvas.className='hce-page';
          canvas.setAttribute('role','img');canvas.setAttribute('aria-label','Сторінка '+(i+1)+' з '+images.length);fragment.append(canvas);
        });
        sheets.replaceChildren(fragment);clearUrls();urls=nextUrls.splice(0);
        rendered={revision:token,draft,bytes:pdfFromJpegs(images)};
        save.disabled=Boolean(error)||missingIdentity;
        previewTitle.textContent='Попередній перегляд PDF · '+pages.length+' стор.';
        message.textContent=error||'Перевірте документ і натисніть «Зберегти PDF».';
      }catch(err){
        if(valid()&&token===revision){rendered=null;save.disabled=true;paintDraftV84(draft);message.textContent=err?.message||'Не вдалося сформувати перегляд.';}
      }finally{
        for(const url of nextUrls)URL.revokeObjectURL(url);
        rendering=false;
        if(!valid()){finish();return;}
        if(token!==revision&&!saving)void renderPreview();
      }
    }
    if(blocked){
      const generate=makeButton('Пояснення DeepSeek');form.append(generate);
      generate.addEventListener('click',async()=>{
        if(!valid()||generate.disabled||saving)return;
        generate.disabled=true;const originalRevision=revision;
        message.textContent='Формуємо пояснення Місяця без курсу…';
        try{
          const data=await requestVocClientV1(owner,'POST');
          if(!valid())return;
          const summary=vocSummaryV1(data,owner.hash,owner);if(!summary)throw Error('Пояснення не підтверджено.');
          model.summary=summary;
          if(revision===originalRevision){answer.value=summary.label;explanation.value=summary.explanation;dirty();}
          else message.textContent='Пояснення збережено. Ваші правки залишено; «Відновити текст» завантажить збережений текст.';
        }catch(e){if(valid())message.textContent=e.message;}
        finally{if(valid())generate.disabled=false;}
      });
    }
    fields.forEach(f=>{f.addEventListener('input',dirty);f.addEventListener('change',dirty);});
    reset.addEventListener('click',()=>{
      question.value=model.question;answer.value=model.summary.label;explanation.value=model.summary.explanation;
      dirty();
    });
    update.addEventListener('click',()=>{dirty();clearTimeout(timer);void renderPreview();});
    close.addEventListener('click',()=>{if(!saving)finish();});
    dlg.addEventListener('cancel',e=>{e.preventDefault();if(!saving)finish();});
    dlg.addEventListener('close',finish);
    save.addEventListener('click',async()=>{
      if(saving||rendering||!valid()||!rendered||rendered.revision!==revision)return;
      const checked=validateClientDraft(read());
      if(checked){message.textContent=checked;return;}
      const approved=rendered;
      if(JSON.stringify(read())!==JSON.stringify(approved.draft)){dirty();return;}
      setBusy(true);message.textContent='Збереження PDF…';
      try{
        // Persist exactly the PDF bytes represented by the displayed pages.
        const result=await archiveClientPdf(owner,approved.draft.identity,approved.bytes,archiveIdentity);
        finish();window.alert('Звіт збережено:\n'+result.path);
      }catch(err){if(!closed)message.textContent=err?.message||'Не вдалося зберегти документ.';}
      finally{if(!closed)setBusy(false);}
    });
    try{dlg.showModal();}catch(err){finish();throw err;}
    void renderPreview();
  });
}
async function downloadClientPdf(){
  if(!validSession()||clientPdfBusy)return;
  const owner=session,root=document.getElementById('horary-live-panel');
  clientPdfBusy=true;refresh();
  try{
    globalThis.__horarPdfRestoreWheelV3?.(owner.hash);
    const visual=captureVisualEvidence(owner,root);
    if(visual.chart_svg.status!=='CAPTURED')throw Error('Графічна карта ще не завантажена.');
    if(visual.chart_svg.geometry_check?.status==='GEOMETRY_MISMATCH')throw Error('Графічна карта не відповідає поточному розрахунку. Відкрийте карту повторно.');
    const mismatchV20=validateFixedVisualV7(owner,root,visual);
    if(mismatchV20)throw Error('PDF: '+mismatchV20);
    const table=readClientAffetics(root,owner,visual);
    if(!table)throw Error('Таблиця афетики ще не завантажена.');
    const chart={styled:styledChartSvg(root),raw:visual.chart_svg.svg};
    let identity=clientIdentity(owner);
    const identityResponse=await fetch('/api/horary/analyses/'+encodeURIComponent(owner.hash)+'/client-report-identity',{
      credentials:'same-origin',cache:'no-store',headers:{'X-Horary-Request':'1'}
    });
    if(!identityResponse.ok)throw Error('Не вдалося перевірити клієнта у збереженому аналізі.');
    const savedIdentity=await identityResponse.json();
    if(savedIdentity.identity)identity=savedIdentity.identity;
    if(savedIdentity.ambiguous)identity={name:'',city:''};
    if(session!==owner||!validSession())return;
    const a=owner.envelope.analysis;
    setStatus('Підготовка короткої відповіді для документа…');
    const summary=await ensureClientSummary(owner,visual,()=>session===owner&&validSession());
    if(session!==owner||!validSession())return;
    const model={identity,question:clean(a.question),moment:displayMoment(a.event||a.chart?.event),summary,table};
    await openClientEditor(owner,model,chart,Boolean(savedIdentity.identity&&!savedIdentity.ambiguous));
  }catch(error){if(session===owner)window.alert(error?.message||'Не вдалося відкрити звіт.');}
  finally{clientPdfBusy=false;refresh();}
}

function ensureBar() {
  if (bar) return;
  bar = document.createElement('section'); bar.id = 'horar-techreport-v1';
  button = document.createElement('button'); button.type = 'button';
  button.textContent = 'Технічний звіт · копіювати';
  button.id = 'horar-techreport-copy-v1';
  button.addEventListener('click', copyCurrentReport);
  status = document.createElement('p'); status.className = 'hint';
  status.setAttribute('role', 'status');
  fallback = document.createElement('textarea'); fallback.readOnly = true; fallback.hidden = true;
  fallback.setAttribute('aria-label', 'Технічний звіт для ручного копіювання');
  fallback.rows = 7;
  clientPdfButton = document.createElement('button'); clientPdfButton.type = 'button';
  clientPdfButton.id = 'horar-client-pdf-v7'; clientPdfButton.textContent = 'Звіт для клієнта · PDF';
  clientPdfButton.addEventListener('click', downloadClientPdf);
  bar.append(clientPdfButton, button, status, fallback);
}
export function coordinateTables(root) {
  return [...root.querySelectorAll('table')].filter(table => {
    const row = table.querySelector('thead tr') || table.querySelector('tr');
    const headers = [...(row?.querySelectorAll('th') || [])]
      .map(h => h.textContent.trim().replace(/\s+/g,' '));
    return headers.length === 3 && headers[0] === 'Планета' &&
      headers[1] === 'Положення' && headers[2] === 'R';
  });
}
function reconcileReport() {
  const root = document.getElementById('horary-live-panel');
  if (!root) return;
  const native = root.querySelector('#horary-engine-native-v2');
  const side = root.querySelector('#horary-engine-side-v6');
  const tables = coordinateTables(root).filter(t => !native?.contains(t));
  let old = tables[0];
  if (!native && !old && !side) return;
  ensureBar();
  for (const table of tables) {
    const wrapper = table.closest('.horar-duplicate-coordinates-v12');
    const obsolete = wrapper && (!native || !wrapper.contains(native)) && !wrapper.contains(bar) ? wrapper : table;
    if (!obsolete.classList.contains('horar-techreport-replaced-v1')) obsolete.classList.add('horar-techreport-replaced-v1');
  }
  // Stable placement next to the native affetics panel; independent of
  // whether the legacy coordinate table has rows or is regenerated.
  if (native?.parentElement) {
    if (native.nextElementSibling !== bar) native.after(bar);
  } else if (old?.parentElement) {
    if (bar.nextElementSibling !== old) old.before(bar);
  } else if (side && bar.parentElement !== side) {
    side.append(bar);
  }
  refresh();
}
function scheduleReport() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => { scheduled = false; reconcileReport(); });
}
export function bootTechnicalReport() {
  if (observed || typeof document === 'undefined' || !document.documentElement) return;
  observed = true;
  const observer = new MutationObserver(scheduleReport);
  observer.observe(document.documentElement, {
    childList:true, subtree:true, attributes:true,
    attributeFilter:['data-horar-view-mode','data-horar-view-epoch','aria-busy','hidden']
  });
  window.addEventListener('popstate', () => {
    if (session && new URLSearchParams(location.search).get('analysis') !== session.hash) invalidateTechnicalReport();
    scheduleReport();
  });
  document.addEventListener('click', event => {
    const b = event.target?.closest?.('button');
    if (!b) return;
    if (['new-tab','new-chart-question','calculate','load-analysis'].includes(b.id) || b.textContent.trim() === 'Повернутися до живої карти') {
      invalidateTechnicalReport(); clientDraft = null;
      if (b.id === 'calculate') {
        const value = id => document.getElementById(id)?.value?.trim() || '';
        clientDraft = {name:value('client-name'),city:value('client-city'),question:value('question')};
      }
    }
  }, true);
  scheduleReport();
}
export function mountTechnicalReport(_legacy) {
  bootTechnicalReport();
  scheduleReport();
}



// MODERN_RELATIONSHIP_CLIENT_V1
function previousArchiveClientSummaryV1(owner,visual){
  const summary=baseRelationshipClientSummary(owner,visual);
  if(clientVocBlocked(owner))return summary;
  const accepted=acceptedClientExpert(owner),e=accepted?.expert;
  if(e?.client_presentation_contract!=='MODERN_RELATIONSHIP_CLIENT_V1')return summary;
  const p=e.expert_draft?.paragraphs?.find(row=>row.section==='CLIENT_EXPLANATION');
  const required=e.expert_evidence?.sections?.CLIENT_EXPLANATION;
  if(!p||!Array.isArray(required)||!Array.isArray(p.fact_ids)||
     !required.every(id=>p.fact_ids.includes(id)))return summary;
  const text=clean(p.text);
  if(text.length<35||text.length>270||internalWords.test(text)||
     e.client_answer!==text||e.client_explanation?.text!==text)return summary;
  return {...summary,explanation:text,source:'VERIFIED_EXPERT_ANSWER'};
}

export function validateFixedVisualV7(snapshot,root,visual){
  // HORAR_PDF_VISUAL_BINDING_V3: current native packet, not only V31.
  const a=snapshot?.envelope?.analysis,chart=a?.chart;
  const table=visual?.affetics_table,raw=table?.expanded_engine_conditions;
  const panel=root?.querySelector('#horary-engine-native-v2');
  const wheel=root?.querySelector('#horary-live-wheel-host');
  const svg=wheel?.querySelector('svg.horary-chart-svg')||wheel?.querySelector('svg[viewBox]')||wheel?.querySelector('svg');
  const names=['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Uranus','Neptune','Pluto'];
  const finite=x=>typeof x==='number'&&Number.isFinite(x);
  const near=(x,y)=>finite(x)&&finite(y)&&Math.abs(x-y)<1e-7;
  const lon=(x,y)=>finite(x)&&finite(y)&&Math.abs(((x-y+540)%360)-180)<1e-6;
  const cusps=(x,y)=>Array.isArray(x)&&Array.isArray(y)&&x.length===12&&y.length===12&&x.every((v,i)=>lon(v,y[i]));
  const exact=rows=>rows&&Object.keys(rows).length===10&&names.every(p=>rows[p]?.planet===p&&finite(rows[p].longitude)&&finite(rows[p].speed_longitude));
  const agree=(x,y)=>exact(x)&&exact(y)&&names.every(p=>lon(x[p].longitude,y[p].longitude)&&near(x[p].speed_longitude,y[p].speed_longitude));
  if(!chart)return 'Відсутній розрахунок карти.';
  if(!panel||!raw)return 'Не отримано повні дані афетики поточної карти.';
  if(!wheel||!svg)return 'Графік поточної карти ще не відновлено.';
  if(panel.dataset.affeticsHash!==snapshot.hash||wheel.dataset.horarFixedHash!==snapshot.hash||svg.dataset.horarFixedHash!==snapshot.hash||
     !near(Number(wheel.dataset.horarFixedEpoch),chart.jd_ut)||!near(raw.jd_ut,chart.jd_ut))return 'Карта і таблиця належать різним моментам або аналізам.';
  if(!cusps(raw.cusps,chart.cusps))return 'Не збігаються куспіди.';
  if(!exact(raw.rows)||!names.slice(0,7).every(p=>chart.planets?.[p])||
     !Object.entries(chart.planets).filter(([p])=>names.includes(p)).every(([p,v])=>lon(v.longitude,raw.rows[p].longitude)&&near(v.speed_longitude,raw.rows[p].speed_longitude))||
     !names.every(p=>raw.rows[p].native_affetics?.version==='MODERN_10_AFFETICS_V6'&&lon(raw.rows[p].native_affetics?.longitude,raw.rows[p].longitude)))return 'Невідповідність десяти планет або афетика не завантажена.';
  const dc=a.doctrine_comparison||{};
  const old=dc.profile_evidence_v31?.systems?.REGIOMONTANUS,fresh=dc.native_visual_v8;
  const archiveOK=g=>g&&cusps(g.cusps,chart.cusps)&&agree(g.planet_facts,raw.rows)&&
    names.every(p=>g.planet_facts[p].doctrine_id==='MODERN_10'&&near(g.planet_facts[p].jd_ut,chart.jd_ut)&&
      JSON.stringify(g.native_affetics_v6?.rows?.[p])===JSON.stringify(raw.rows[p].native_affetics));
  const archive=archiveOK(old)||(fresh?.version==='HORAR_NATIVE_VISUAL_V8'&&fresh.status==='READY'&&fresh.terminal_authority===false&&archiveOK(fresh));
  const owner=globalThis.__horarFixedV7?.owner,proof=owner?.pdfVisualV3;
  const hydrated=owner?.hash===snapshot.hash&&proof?.hash===snapshot.hash&&proof.analysis===owner.analysis&&
    JSON.stringify(owner.analysis)===JSON.stringify(a)&&
    proof.authority==='VERIFIED_EXACT_MOMENT_PREVIEW'&&near(proof.source.jd_ut,chart.jd_ut)&&
    cusps(proof.source.cusps,raw.cusps)&&agree(proof.source.rows,raw.rows)&&
    names.every(p=>JSON.stringify(proof.source.rows[p].native_affetics)===JSON.stringify(raw.rows[p].native_affetics));
  if(!archive&&!hydrated)return 'Немає підтвердженого пакета десяти планет для експорту.';
  if(panel.querySelectorAll('tr[data-planet]').length!==10||panel.querySelectorAll('tr[data-point]').length!==7||
    !svg.children.length||visual.chart_svg?.status!=='CAPTURED'||visual.chart_svg?.geometry_check?.status==='GEOMETRY_MISMATCH')return 'Візуальні дані не збігаються або ще не готові.';
  table.identity_status=archive?'ARCHIVE_EPOCH_AND_TEN_PLANETS_MATCH':'VERIFIED_EXACT_MOMENT_PREVIEW';
  visual.chart_svg.source_binding={analysis_sha256:snapshot.hash,jd_ut:chart.jd_ut,source:archive?'COMPLETED_ARCHIVE_RENDER':'VERIFIED_EXACT_MOMENT_PREVIEW'};
  return null;
}

// HORAR_EXPERT_ARCHIVE_PERSISTENCE_V1
function savedExpertClientV1(owner){
  if(clientVocBlocked(owner))return null;
  for(const a of [...(owner.attempts||[])].reverse()){
    const response=a.response,e=response?.expert_interpretation;
    if(a.kind!=='expert_interpretation'||a.status!=='RECEIVED'||a.http_status!==200||
       a.analysis_sha256!==owner.hash||response?.analysis_sha256!==owner.hash||
       e?.mode!=='AI_VALIDATED_PROSE'||e.expert_review?.accepted!==true||
       !Array.isArray(e.expert_review.issues)||e.expert_review.issues.length||
       !response.expert_generation?.generation_id||
       !e.primary_status||e.expert_draft?.primary_status!==e.primary_status)continue;
    const row=e.expert_draft?.paragraphs?.find(r=>r.section==='CLIENT_EXPLANATION');
    const required=e.expert_evidence?.sections?.CLIENT_EXPLANATION;
    if(!row||!Array.isArray(required)||!Array.isArray(row.fact_ids)||
       !required.every(id=>row.fact_ids.includes(id)))continue;
    const t=row.text?.trim();
    if(typeof t!=='string'||t.length<35||t.length>270||internalWords.test(t)||
       t!==e.client_answer||t!==e.client_explanation?.text)continue;
    return t;
  }
  return null;
}
function clientSummaryBeforeV20(owner,visual){
  const summary=previousArchiveClientSummaryV1(owner,visual),text=savedExpertClientV1(owner);
  return text?{...summary,explanation:text,source:'VERIFIED_EXPERT_ANSWER'}:summary;
}
async function ensureClientSummaryBeforeVocV1(owner,visual,isCurrent=()=>true){
  if(clientVocBlocked(owner)||!isCurrent())return clientSummary(owner,visual);
  if((owner.attempts||[]).some(a=>a.kind==='expert_interpretation'&&a.status==='PENDING'))
    throw Error('Трактування ще завантажується. Відкрийте звіт після завершення.');
  await fetchForReport(owner,'expert_interpretation','/api/horary/analyses/'+encodeURIComponent(owner.hash)+'/expert-interpretation',{
    method:'GET',credentials:'same-origin',cache:'no-store',headers:{'Accept':'application/json','X-Horary-Request':'1'}
  });
  return clientSummary(owner,visual);
}


// HORAR_CLIENT_WORDING_AND_PDF_BARS_V20
function pdfNativeStrengthV20(row,table,headers,owner,visual){
  const idx=headers.indexOf('±');
  if(idx<0||table.dataset.doctrine!=='MODERN_10')return null;
  const name=row.dataset.planet;
  const tracks=[...row.cells[idx].querySelectorAll('.he-strength-track-v4')];
  if(!name){
    if(tracks.length)throw Error('Точка карти не має власної планетарної шкали.');
    return null;
  }
  // HORAR_PDF_NATIVE_SCALE_BINDING_V4
  // The full V3 visual guard has already certified every row against the
  // current immutable archive or the verified exact-moment native preview.
  // Read only that certified payload; do not independently select a stale V31.
  const a=owner?.envelope?.analysis;
  const visualTable=visual?.affetics_table;
  const visible=visualTable?.expanded_engine_conditions;
  const binding=visual?.chart_svg?.source_binding;
  const mode=visualTable?.identity_status;
  const near=(x,y)=>typeof x==='number'&&typeof y==='number'&&Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<1e-7;
  const lon=(x,y)=>typeof x==='number'&&typeof y==='number'&&Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(((x-y+540)%360)-180)<1e-6;
  const current=globalThis.__horarFixedV7?.owner;
  const certified=mode==='ARCHIVE_EPOCH_AND_TEN_PLANETS_MATCH'&&binding?.source==='COMPLETED_ARCHIVE_RENDER'||
    mode==='VERIFIED_EXACT_MOMENT_PREVIEW'&&binding?.source==='VERIFIED_EXACT_MOMENT_PREVIEW';
  const native=visible?.rows?.[name]?.native_affetics;
  if(!certified||current?.hash!==owner?.hash||
     binding?.analysis_sha256!==owner?.hash||!near(binding?.jd_ut,a?.chart?.jd_ut)||
     !near(visible?.jd_ut,a?.chart?.jd_ut)||visible?.rows?.[name]?.planet!==name||
     !native||native.version!=='MODERN_10_AFFETICS_V6'||
     !lon(native.longitude,visible.rows[name].longitude))
    throw Error('Немає підтвердженої нативної шкали для '+name+'.');
  const st=native.strength;
  const pair=[st?.positive,st?.negative],max=[st?.positive_max,st?.negative_max];
  if(max[0]!==15||max[1]!==9||!pair.every((v,i)=>Number.isInteger(v)&&v>=0&&v<=max[i])||
     tracks.length!==2||!tracks[0].querySelector('.he-strength-positive-v4')||!tracks[1].querySelector('.he-strength-negative-v4')||
     tracks.some((t,i)=>t.dataset.value===undefined||t.dataset.value===''||Number(t.dataset.value)!==pair[i]))
    throw Error('Шкала афетики не відповідає нативним даним: '+name+'.');
  return {version:'MODERN_10_AFFETICS_V6',planet:name,positive:pair[0],negative:pair[1],positive_max:15,negative_max:9,
          complete:st.complete===true,unknown:Array.isArray(st.unknown)?[...st.unknown]:[]};
}
function verifyPdfNativeRowsV20(table,headers,rows,owner){
  const m=owner?.envelope?.analysis?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  if(table.dataset.doctrine!=='MODERN_10'){
    if(m?.primary_model==='MODERN_10')throw Error('PDF: таблиця MODERN_10 не завантажена.');
    return;
  }
  const i=headers.indexOf('±');
  const expected=['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Uranus','Neptune','Pluto'];
  const points=['NORTH_NODE','SOUTH_NODE','LILITH','ASC','IC','DSC','MC'];
  const visible=[...table.rows].filter(r=>r.getClientRects().length&&r.cells.length===headers.length);
  const actualPoints=visible.filter(r=>r.dataset.point).map(r=>r.dataset.point);
  const scales=i>=0?rows.map(r=>r[i]?.strength).filter(Boolean):[];
  const names=scales.map(x=>x.planet);
  if(i<0||rows.length!==17||names.length!==10||new Set(names).size!==10||!expected.every(x=>names.includes(x))||
     actualPoints.length!==7||new Set(actualPoints).size!==7||!points.every(x=>actualPoints.includes(x)))
    throw Error('PDF: неповна нативна афетика (рядки '+rows.length+'/17, шкали '+scales.length+'/10, точки '+actualPoints.length+'/7).');
}
function pdfStrengthSvgV20(parts,s,x,y,w,h){
  if(s.version!=='MODERN_10_AFFETICS_V6'||s.positive_max!==15||s.negative_max!==9||
     !Number.isInteger(s.positive)||s.positive<0||s.positive>15||!Number.isInteger(s.negative)||s.negative<0||s.negative>9)
    throw Error('Некоректна нативна шкала PDF.');
  const pad=5,tw=Math.max(1,w-2*pad),th=5,gap=3,top=y+(h-(2*th+gap))/2;
  for(const [i,v,max,color,kind] of [[0,s.positive,15,'#218746','positive'],[1,s.negative,9,'#c0393e','negative']]){
    const ty=top+i*(th+gap);
    parts.push('<rect data-horar-pdf-track="'+kind+'" x="'+(x+pad)+'" y="'+ty+'" width="'+tw+'" height="'+th+'" rx="2.5" fill="#d8dde3"/>');
    parts.push('<rect data-horar-pdf-strength="'+kind+'" data-planet="'+esc(s.planet)+'" data-value="'+v+'" data-max="'+max+'" x="'+(x+pad)+'" y="'+ty+'" width="'+(tw*v/max)+'" height="'+th+'" rx="2.5" fill="'+color+'"><title>'+esc((kind==='positive'?'+':'−')+v+' / '+max+(s.complete?'':' · часткова шкала'))+'</title></rect>');
  }
}
export function canonicalClientLabelV20(owner,result){
  if(!result||result.code==='VOC')return result;
  const a=owner?.envelope?.analysis,p=owner?.envelope?.primary_result;
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  const e=m?.canonical_evidence_v3,s=e?.primary?.synthesis;
  const projected=p?.canonical_judgment?.systems?.REGIOMONTANUS?.synthesis;
  if(e?.version!=='MODERN_EVIDENCE_CORE_V3'||p?.canonical_decision_scope!==e.version||
     e.epoch_jd!==a?.chart?.jd_ut||!s||!projected||s.status!==projected.status||s.status!==p.universal_symbolic_status||
     s.intent!==projected.intent||!['ADVISABILITY','BENEFIT_HARM','QUALITY'].includes(s.intent)||!['SINGLE','JOINT_DECISION'].includes(s.mode))return result;
  const labels={MIXED:'Сприятливість неоднозначна',SUPPORTING:'Є сприятливі ознаки',CAUTION:'Є суттєві застереження',
    UNRESOLVED:'Недостатньо свідчень',IMPLEMENTATION_LIMIT:'Оцінка обмежена',INPUT_UNRESOLVED:'Потрібне уточнення'};
  return labels[s.status]?{...result,label:labels[s.status],code:s.status}:result;
}
function clientSummaryBeforeMedicalBoundaryV1(owner,visual){
  return canonicalClientLabelV20(owner,clientSummaryBeforeV20(owner,visual));
}


// HORAR_MEDICAL_CLIENT_BOUNDARY_V1
const medicalBoundaryV1='Це символічне астрологічне трактування, не медичний висновок і не оцінка клінічної ефективності лікування. Рішення щодо лікування узгоджуйте з лікарем.';
const medicalRoleBodyV1='У карті окремо розглянуто історичні ролі пацієнта, лікаря та лікування.';
const medicalFallbackBodyV1='Розрахунок описує символічні параметри карти, а не дію призначеної терапії.';
function medicalClientReferenceV1(owner){
  const a=owner?.envelope?.analysis;
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  if(m?.primary_model!=='MODERN_10'||m?.status!=='MODERN_MEDICAL_SYMBOLIC_GEOMETRY')return null;
  const ctx=m.manual_semantic_context||{},g=m.historical_role_geometry_v3;
  const isTreatment=!!g||ctx.advisory_semantic_fields?.matter_code==='MEDICAL_TREATMENT'||
     (Array.isArray(ctx.restricted_matter_codes)&&ctx.restricted_matter_codes.includes('MEDICAL_TREATMENT'));
  if(!isTreatment)return null;
  if(a.final_judgment!==null||m.judgment!==null||m.combined_judgment!==null||
     m.terminal_authority!==false||m.event_prediction_certified!==false)throw Error('Некоректна межа описового трактування.');
  if(g&&(g.scope!=='HISTORICAL_DESCRIPTIVE_ONLY'||g.medical_outcome_authorized!==false))throw Error('Некоректні історичні ролі.');
  const ids=new Set((g?.systems?.REGIOMONTANUS||[]).map(r=>r.id));
  const body=['PATIENT','PRACTITIONER','TREATMENT'].every(x=>ids.has(x))?medicalRoleBodyV1:medicalFallbackBodyV1;
  return body+' '+medicalBoundaryV1;
}
function clientSummaryBeforeVocV1(owner,visual){
  const original=clientSummaryBeforeMedicalBoundaryV1(owner,visual);
  const text=medicalClientReferenceV1(owner);
  if(text===null)return original;
  if(original?.code==='VOC')return {...original,explanation:'Трактування зупинено: Місяць без курсу. '+medicalBoundaryV1};
  return {...original,label:'Символічний опис',code:'INDETERMINATE',explanation:text,source:'SERVER_HISTORICAL_DESCRIPTION'};
}

// HORAR_VOC_CLIENT_EXPLANATION_V1
// HORAR_VOC_WARNING_V1_R2
const vocClientDefaultV1={label:'Місяць без курсу — STOP',explanation:'На момент постановки питання Місяць перебуває без курсу: до виходу з поточного знака він не утворить жодного нового точного основного аспекту з іншими планетами. За обраним методом хорарної астрології це є підставою не робити однозначного прогнозу щодо вашого питання. Це не відповідь «ні» і не означає, що бажаний результат неможливий.',code:'VOC',source:'SERVER_VOC_EXPLANATION'};
function vocSummaryV1(data,hash,owner=null){
  if(data?.analysis_sha256!==hash||data?.mode!=='AI_VOC_VALIDATED_SELECTION'||!data.generation_id||typeof data.explanation!=='string'||data.explanation.length>800)return null;
  return vocIntervalSummaryV1({...vocClientDefaultV1,explanation:data.explanation,source:'AI_VOC_VALIDATED_SELECTION'},owner);
}
function clientSummaryBeforeV84(owner,visual){
  if(!clientVocBlocked(owner))return clientSummaryBeforeVocV1(owner,visual);
  for(const a of [...(owner.attempts||[])].reverse()){
    if(a.kind==='voc_explanation'&&a.status==='RECEIVED'&&a.http_status===200&&a.analysis_sha256===owner.hash){
      const s=vocSummaryV1(a.response,owner.hash,owner);if(s)return s;
    }
  }
  return vocIntervalSummaryV1({...vocClientDefaultV1},owner);
}
async function requestVocClientV1(owner,method){
  const response=await fetchForReport(owner,'voc_explanation','/api/horary/analyses/'+encodeURIComponent(owner.hash)+'/voc-explanation',{
    method,credentials:'same-origin',cache:'no-store',headers:{'Accept':'application/json','Content-Type':'application/json','X-Horary-Request':'1'},...(method==='POST'?{body:'{}'}:{})
  });
  const data=await response.json();
  if(!response.ok||data.analysis_sha256!==owner.hash)throw Error('Не вдалося отримати пояснення AI.');
  if(method==='POST'&&!vocSummaryV1(data,owner.hash,owner))throw Error('Пояснення AI не пройшло перевірку.');
  return data;
}
export async function ensureClientSummary(owner,visual,isCurrent=()=>true){
  if(!clientVocBlocked(owner))return ensureClientSummaryBeforeVocV1(owner,visual,isCurrent);
  if(isCurrent()){
    try{await requestVocClientV1(owner,'GET');}catch(e){/* accurate server default */}
  }
  return clientSummary(owner,visual);
}

// HORAR_VOC_INTERVAL_V1
function vocIntervalSummaryV1(summary,owner){
  const g=owner?.envelope?.analysis?.doctrine_comparison?.contextual_judgment_v78?.modern_primary?.consultation_gate;
  const i=g?.evidence?.interval_v1;
  if(summary?.code!=='VOC'||g?.status!=='VOC'||g.blocked!==true||i?.version!=='HORAR_VOC_INTERVAL_V1'||i.status!=='VERIFIED_BOUNDED'||typeof i.display_text!=='string')return summary;
  if(i.epoch_jd!==owner.envelope.analysis.chart?.jd_ut||i.epoch_jd!==g.evidence.epoch_jd||i.end_jd!==g.evidence.sign_exit_jd||!(i.start_jd<i.epoch_jd&&i.epoch_jd<i.end_jd))return summary;
  const text=i.display_text;
  if(summary.explanation.includes(text)||summary.explanation.length+1+text.length>800)return summary;
  return {...summary,explanation:summary.explanation+' '+text};
}

// HORAR_CLIENT_DELIVERY_V84
const financeFidV84='PARAM:MODERN_EXPERT:FINANCIAL_COMPARISON_V80_R2';
function equalJsonV84(a,b){
  if(a===b)return true;
  if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
  const ka=Object.keys(a).sort(),kb=Object.keys(b).sort();
  return ka.length===kb.length&&ka.every((k,i)=>k===kb[i]&&equalJsonV84(a[k],b[k]));
}
function verifiedFinanceV84(owner){
  const a=owner?.envelope?.analysis,p=owner?.envelope?.primary_result;
  const m=a?.doctrine_comparison?.contextual_judgment_v78?.modern_primary;
  const d=p?.financial_comparison;
  if(p?.model!=='MODERN_10'||d?.version!=='HORAR_FINANCIAL_COMPARISON_V80_R2'||
     d.epoch_jd!==a?.chart?.jd_ut||d.status!==p.financial_symbolic_status||
     d.terminal_authority!==false||d.real_world_winner!==null||
     !equalJsonV84(d,m?.financial_comparison_v80_r2))return null;
  return d;
}
function financeClientTextV84(owner,d){
  // Use only the exact independently reviewed final client paragraph
  // from the same immutable analysis and finance packet.
  for(const a of [...(owner.attempts||[])].reverse()){
    const response=a.response,e=response?.expert_interpretation;
    if(a.kind!=='expert_interpretation'||a.status!=='RECEIVED'||a.http_status!==200||
       a.analysis_sha256!==owner.hash||response?.analysis_sha256!==owner.hash||
       e?.mode!=='AI_VALIDATED_PROSE'||e.factual_authority!=='ARCHIVE_GROUNDED_SERVER'||
       e.narrative_authority!=='AI_REVIEWED_SYMBOLIC_INTERPRETATION'||
       e.expert_review?.accepted!==true||!Array.isArray(e.expert_review?.issues)||e.expert_review.issues.length||
       e.client_summary_contract!=='HORAR_FINAL_CLIENT_SUMMARY_V10'||e.client_summary_review?.accepted!==true||
       !equalJsonV84(e.expert_evidence?.facts?.[financeFidV84],d))continue;
    const row=e.expert_draft?.paragraphs?.find(x=>x.section==='CLIENT_EXPLANATION');
    const t=e.client_answer;
    if(typeof t!=='string'||row?.text!==t||e.client_explanation?.text!==t||
       !row.fact_ids?.includes(financeFidV84)||t.length<35||t.length>270||internalWords.test(t))continue;
    return t;
  }
  return '';
}
export function clientSummary(owner,visual){
  const base=clientSummaryBeforeV84(owner,visual);
  if(clientVocBlocked(owner)||base?.code==='VOC')return base;
  const d=verifiedFinanceV84(owner);
  if(!d)return base;
  const labels={
    NO_UNIQUE_FINANCIAL_PREFERENCE:'Фінансова перевага не встановлена',
    SYMBOLIC_CHANGE_FAVORED:'Сприятливіший контекст нової пропозиції',
    SYMBOLIC_STAY_FAVORED:'Сприятливіший контекст теперішньої роботи',
    NEXT_OFFER_NOT_IDENTIFIED:'Потрібна конкретна пропозиція',
    SHARED_FINANCIAL_RULER:'Однозначна перевага не встановлена',
    FINANCIAL_CRITERION_NOT_MAPPED:'Фінансову перевагу не оцінено',
    FINANCIAL_EVIDENCE_UNAVAILABLE:'Фінансових свідчень недостатньо',
    VOC_STATUS_UNVERIFIED:'Оцінка обмежена'
  };
  if(!labels[d.status])return base;
  const text=financeClientTextV84(owner,d);
  // Never import a long technical fallback or an unreviewed provider draft.
  const fallback={
    NO_UNIQUE_FINANCIAL_PREFERENCE:'За картою не встановлено, який варіант роботи фінансово вигідніший. Підстав для однозначного висновку недостатньо.',
    SYMBOLIC_CHANGE_FAVORED:'Символічний контекст нової пропозиції сприятливіший. Фактичне збільшення доходу не встановлено.',
    SYMBOLIC_STAY_FAVORED:'Символічний контекст теперішньої роботи сприятливіший. Фактична фінансова перевага не встановлена.',
    NEXT_OFFER_NOT_IDENTIFIED:'Без конкретної пропозиції окрему фінансову перевагу майбутньої роботи не встановлено.'
  }[d.status]||'Даних для однозначної фінансової оцінки недостатньо.';
  return {label:labels[d.status],explanation:text||fallback,code:d.status,
          source:text?'VERIFIED_EXPERT_ANSWER':'PRIMARY_SYMBOLIC_SUMMARY'};
}
