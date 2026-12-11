// HORAR_SINGLE_NATIVE_RENDER_V10_R4
// HORAR_FIXED_CHART_SYNC_V7
function horarFixedStateV7(){
  return globalThis.__horarFixedV7 ||= {generation:0,owner:null};
}
function horarFixedSetV7(envelope){
  const s=horarFixedStateV7(),hash=envelope?.analysis_sha256,a=envelope?.analysis;
  if(!/^[a-f0-9]{64}$/i.test(hash||'')||!a?.chart)throw Error('Missing completed chart identity');
  s.generation++;s.owner={hash,analysis:a};
  document.documentElement.dataset.horarViewMode='ARCHIVE';
  document.documentElement.dataset.horarViewEpoch=String(Number(document.documentElement.dataset.horarViewEpoch||0)+1);
  // Remove stale visuals immediately; saved renderer mounts the same
  // wheel/side layout synchronously from the completed result.
  document.getElementById('horary-engine-native-v2')?.remove();
  const host=document.getElementById('horary-live-wheel-host');
  if(host){delete host.dataset.horarFixedHash;delete host.dataset.horarFixedEpoch;host.replaceChildren();}
}
function horarFixedReleaseV7(){
  // HORAR_NATIVE_VISUAL_V8
  const s=horarFixedStateV7(),hadOwner=!!s.owner;s.generation++;s.owner=null;
  if(hadOwner){
    const panel=document.getElementById('horary-live-panel');if(panel)delete panel.dataset.engineSavedToken;
    document.getElementById('horary-engine-native-v2')?.remove();
    const host=document.getElementById('horary-live-wheel-host');if(host){delete host.dataset.horarFixedHash;delete host.dataset.horarFixedEpoch;host.replaceChildren();}
  }
  const d=document.documentElement.dataset;
  if(d.horarViewMode==='ARCHIVE'){d.horarViewMode='LIVE';d.horarViewEpoch=String(Number(d.horarViewEpoch||0)+1);}
}


// HORAR_RESTORE_ANALYSIS_V7
const horarRestoreKey='horary.last-analysis.v7';
let horarRestoring=false;
function horarRememberHash(hash){
  try{sessionStorage.setItem(horarRestoreKey,hash);}catch{}
}
function horarForgetHash(){
  horarFixedReleaseV7();
  try{sessionStorage.removeItem(horarRestoreKey);}catch{}
  const url=new URL(location.href);url.searchParams.delete('analysis');url.searchParams.delete('case');
  history.replaceState(null,'',url.pathname+url.search+url.hash);
}
function horarReadHash(){
  const url=new URL(location.href);
  if(url.searchParams.has('analysis'))return url.searchParams.get('analysis');
  try{return sessionStorage.getItem(horarRestoreKey);}catch{return null;}
}

import {startLiveChart} from './horary-live-chart.js?v=horar-client-preview-v84-20261211';
import {resolveLocalTime} from './horary-time.js?v=horar-career-location-v81-2b9fc4a376021cf3';
// The renderer owns the only versioned report import. Both callers share its state.
import {node, renderAnalysis, renderError, bootTechnicalReport, invalidateTechnicalReport} from './horary-render.js?v=horar-relocation-comparison-20261211';
import {mountAuthorContextV64} from './horary-author-context-v64.js?v=horar-career-location-v81-2b9fc4a376021cf3';

const byId = id => document.getElementById(id);
const hashPattern = /^[0-9a-f]{64}$/;
let busy = false;
let sharedChart = null, questionChart = null, questionChartKey = null, capturingChart = false;
const currentQuestion = () => byId('question').value.trim();
function retainedChart() { return sharedChart || (questionChartKey === currentQuestion() ? questionChart : null); }
function chartEvent(datetime) { return {datetime, timezone:byId('timezone').value.trim(), latitude:Number(byId('latitude').value), longitude:Number(byId('longitude').value), location_name:byId('location').value||null}; }
function matchingChart(event) { return Boolean(resolvedLocation && event.timezone===byId('timezone').value.trim() && event.latitude===Number(byId('latitude').value) && event.longitude===Number(byId('longitude').value)); }
function manualMoment() { return occurrences.length===1 ? occurrences[0].datetime : byId('occurrence').value; }
function clockParts(instant, zone) { return Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'longOffset'}).formatToParts(instant).filter(p=>p.type!=='literal').map(p=>[p.type,p.value])); }
function paintChartClock() {
  const archivedMomentV1=horarArchivedMomentV1();
  const event=archivedMomentV1||retainedChart(), zone=event?.timezone||byId('timezone').value.trim();
  const manual=timeSource()==='MANUAL';
  byId('lock-chart-moment').disabled=Boolean(sharedChart)||busy||capturingChart||!resolvedLocation;
  byId('unlock-chart-moment').hidden=!event;
  byId('new-chart-question').disabled=busy||capturingChart;
  if(sharedChart){for(const id of ['event-date','event-time','understood-at','occurrence'])if(byId(id))byId(id).disabled=true;}else{for(const id of ['event-date','event-time','understood-at'])if(byId(id))byId(id).disabled=!manual;if(byId('occurrence'))byId('occurrence').disabled=false;}
  for(const radio of document.querySelectorAll('[name="chart-time-source"]'))radio.disabled=Boolean(sharedChart)||capturingChart;
  for(const id of ['chart-country','chart-city','resolve-location'])byId(id).disabled=Boolean(sharedChart)||capturingChart;
  if(!zone){byId('chart-clock-time').textContent='--:--:--';byId('chart-clock-date').textContent='—';byId('chart-clock-zone').textContent='Визначте місце карти';return;}
  try {
    const stamp=event?.datetime||(manual?manualMoment():null);
    if(manual&&!stamp){byId('chart-clock-time').textContent=byId('event-time').value||'--:--:--';byId('chart-clock-date').textContent=byId('event-date').value||'—';byId('chart-clock-zone').textContent=zone+' · потрібен коректний момент';return;}
    const instant=stamp?new Date(stamp):new Date(), p=clockParts(instant,zone);
    byId('chart-clock-time').textContent=p.hour+':'+p.minute+':'+p.second;
    byId('chart-clock-date').textContent=p.day+'.'+p.month+'.'+p.year;
    byId('chart-clock-zone').textContent=zone+' · '+p.timeZoneName.replace('GMT','UTC')+' · UTC '+instant.toISOString().slice(11,19);
    byId('chart-clock-mode').textContent=archivedMomentV1?'Зафіксований момент розрахованої карти':sharedChart?'Зафіксовано для кількох питань':event?'Момент питання зафіксовано':manual?'Ручний момент':'Поточний час · автоматично';
    if(!manual&&!event){byId('event-date').value=p.year+'-'+p.month+'-'+p.day;byId('event-time').value=p.hour+':'+p.minute+':'+p.second;}
  }catch(e){byId('chart-clock-zone').textContent='Помилка часового поясу';}
}
async function lockChartMoment(){
  if(busy||capturingChart||sharedChart||!resolvedLocation)return;
  capturingChart=true;paintChartClock();
  try {
    const previous=retainedChart(), location=chartEvent(null);
    const datetime=previous?.datetime||(timeSource()==='MANUAL'?manualMoment():(await api('/api/horary/chart-moment?zone='+encodeURIComponent(location.timezone))).datetime);
    if(!datetime||!matchingChart(location)||(previous&&!matchingChart(previous)))throw Error('Перевірте момент і місце карти.');
    sharedChart={...location,datetime};
  }catch(e){localError(e.message||'Не вдалося зафіксувати момент.');}finally{capturingChart=false;paintChartClock();}
}
function clearQuestionChart(){questionChart=null;questionChartKey=null;}
function resetChartTiming(){
  for(const id of ['timing-route-id','lilly-unit','lilly-matter-scale','lilly-mixed','lilly-reason','frawley-planet','frawley-short','frawley-middle','frawley-long','frawley-reason'])byId(id).value='';
  for(const id of ['lilly-accepted','frawley-accepted'])byId(id).checked=false;
  byId('frawley-volition').value='UNKNOWN';byId('timing-judgment-section').hidden=true;
  byId('calculate').textContent='Розрахувати і зберегти';
}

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
let openHouseOperatorConfirmed = false;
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
// HORAR_MOMENT_VALIDITY_V353
function horarRevealInvalidMomentV353(event){
  const field=event.target;
  if(!['understood-at','event-date','event-time','occurrence','timezone'].includes(field?.id))return;
  const details=document.getElementById('moment-details');
  if(details)details.open=true;
  // Do not suppress native validation or fabricate a valid timestamp.
  // Hidden legacy fields are mirrored by understood-at.
  if(['event-date','event-time'].includes(field.id)&&field.getClientRects().length===0){
    const visible=document.getElementById('understood-at');
    if(visible&&!visible.disabled&&visible.getClientRects().length){
      event.preventDefault();
      visible.focus();
      localError('Перевірте дату і час розуміння питання.');
    }
  }
}

document.getElementById('analysis-form').addEventListener('invalid',horarRevealInvalidMomentV353,true);
function setTimeSource() {
  const manual = timeSource() === 'MANUAL';
  byId('manual-time-controls').hidden = !manual;
  byId('event-date').disabled = !manual;
  byId('event-time').disabled = !manual;
  byId('understood-at').disabled = !manual;
  byId('event-date').required = manual;
  byId('event-time').required = manual;
  byId('understood-at').required = manual;
  byId('understood-at').step = '1';
  byId('event-time').step = '1';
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
  const instant = Date.now();
  return resolved.reduce((best,item)=>Math.abs(Date.parse(item.utc)-instant)<Math.abs(Date.parse(best.utc)-instant)?item:best).datetime;
}

// HORAR_LOCATION_AUTO_V3
let locationSequence = 0;
let locationPending = null;
let locationChangeTimer = null;
function locationIdentity() {
  return JSON.stringify([byId('chart-country').value.trim(), byId('chart-city').value.trim()]);
}
function validLocation(candidate) {
  if (!candidate || !candidate.display_name || typeof candidate.timezone !== 'string'
      || !Number.isFinite(candidate.latitude) || Math.abs(candidate.latitude)>90
      || !Number.isFinite(candidate.longitude) || Math.abs(candidate.longitude)>180) return false;
  try {new Intl.DateTimeFormat('en',{timeZone:candidate.timezone});return true;} catch {return false;}
}
function invalidateLocation() {
  locationSequence++;
  locationPending=null;
  clearTimeout(locationChangeTimer);
  resolvedLocation=null;
  for (const id of ['location','latitude','longitude','timezone']) byId(id).value='';
  byId('location-candidates').replaceChildren();
  byId('location-candidates').hidden=true;
  byId('location-status').textContent='Місце змінено. Координати оновляться після завершення введення.';
  updateTime();
}
function applyLocation(candidate) {
  if (!validLocation(candidate)) throw new Error('Некоректні координати або часовий пояс');
  resolvedLocation=candidate;
  if(candidate.country)byId('chart-country').value=candidate.country;
  if(candidate.city)byId('chart-city').value=candidate.city;
  byId('location').value=candidate.display_name;
  byId('latitude').value=candidate.latitude;
  byId('longitude').value=candidate.longitude;
  byId('timezone').value=candidate.timezone;
  byId('location-status').textContent='✓ '+candidate.display_name+' · '+candidate.latitude.toFixed(5)+'°, '+candidate.longitude.toFixed(5)+'° · '+candidate.timezone;
  try {localStorage.setItem('horary-astrologer-location-settlement-v2',JSON.stringify(candidate));} catch {}
  byId('location-candidates').hidden=true;
  updateTime();
}
async function resolveLocation() {
  const country=byId('chart-country').value.trim(), place=byId('chart-city').value.trim();
  const status=byId('location-status');
  if(!country || !place){status.textContent='Вкажіть країну та місто.';return;}
  const identity=locationIdentity();
  if(locationPending===identity)return;
  locationPending=identity;
  const sequence=++locationSequence;
  status.textContent='Визначаємо координати…';
  try {
    const data=await api('/api/horary/locations/resolve',{
      method:'POST',headers:{'Content-Type':'application/json','X-Horary-Request':'1'},
      body:JSON.stringify({country,place})
    });
    if(sequence!==locationSequence || identity!==locationIdentity())return;
    const candidates=(data.candidates||[]).filter(validLocation);
    const norm=s=>String(s||'').trim().normalize('NFKC').toLocaleLowerCase();
    const exact=candidates.filter(c=>norm(c.city)===norm(place));
    const unique=candidates.length===1?candidates[0]:null;
    if(unique){applyLocation(unique);return;}
    if(!candidates.length){status.textContent='Місто не знайдено. Перевірте країну та назву.';return;}
    const chooser=byId('location-candidates');
    chooser.replaceChildren();chooser.hidden=false;
    chooser.append(node('p','Знайдено кілька місць. Оберіть потрібне:'));
    for(const candidate of candidates){
      const button=node('button',candidate.display_name+' · '+candidate.latitude.toFixed(5)+'°, '+candidate.longitude.toFixed(5)+'°');button.type='button';
      button.addEventListener('click',()=>{if(sequence===locationSequence&&identity===locationIdentity())applyLocation(candidate);});
      chooser.append(button);
    }
    status.textContent='Знайдено кілька варіантів. Потрібен вибір міста.';
  }catch(e){
    if(sequence!==locationSequence||identity!==locationIdentity())return;
    status.textContent='Не вдалося отримати координати ('+(e.code||e.message||'мережева помилка')+'). Натисніть «Знайти місце» для повтору.';
  }finally{if(sequence===locationSequence)locationPending=null;}
}
function scheduleLocationResolution() {
  clearTimeout(locationChangeTimer);
  if(!byId('chart-country').value.trim()||!byId('chart-city').value.trim())return;
  locationChangeTimer=setTimeout(()=>{if(!resolvedLocation)resolveLocation();},250);
}
function initializeLocation() {
  try {
    const saved=JSON.parse(localStorage.getItem('horary-astrologer-location-settlement-v2')||'null');
    if(validLocation(saved)){applyLocation(saved);return;}
  }catch{}
  // User's existing starter city, not device geolocation.
  if(!byId('chart-country').value.trim())byId('chart-country').value='Germany';
  if(!byId('chart-city').value.trim())byId('chart-city').value='Wesel';
  resolveLocation();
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
function requireHouseSelectionBeforeDecisionV80() {
  if(histActiveV3()&&!histCurrentV3()){histStatusV3('Підтвердьте актуальну історичну структуру.');localError('Історична структура не підтверджена.');return false;}
  if(mmrActiveV1()&&!mmrCurrentV1()){mmrStatusV1('Підтвердьте актуальну структуру ролей.');localError('Ручна багаторольова структура не підтверджена.');return false;}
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
  if (rec.primary_doctrine === 'MODERN_10' && rec.modern_house_recommendation?.apply_allowed !== true) return false;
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
        || (rec.house_source === 'DERIVED'
          && [rec.base_house, rec.turned_house, rec.resulting_radical_house]
            .every(h => Number.isInteger(h) && h >= 1 && h <= 12)
          && ((rec.base_house + rec.turned_house - 2) % 12) + 1 === rec.resulting_radical_house)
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

function renderHouseRecommendationBeforeDecisionV80(rec) {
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
    // HORAR_MODERN_HOUSE_PRIMARY_V1
    ['MODERN_10', 'MODERN_10 — основна доктрина', rec.modern_house_recommendation],
    ['WILLIAM_LILLY', 'Вільям Ліллі — альтернативна доктрина', rec.lilly_house_recommendation],
    ['JOHN_FRAWLEY', 'Джон Фроулі — альтернативна доктрина', rec.frawley_house_recommendation],
  ];
  if (rec.modern_house_recommendation || rec.lilly_house_recommendation || rec.frawley_house_recommendation) {
    const doctrineBox = node('section', undefined, 'doctrine-recommendations');
    doctrineBox.append(node('h3', 'Окремі доктринальні рекомендації', 'subheading'));
    for (const [key, label, result] of doctrineChoices) {
      if (!result || typeof result !== 'object') continue;
      const block = node('div', undefined, 'doctrine-recommendation');
      block.append(node('h4', label));
      block.append(node('p', `Статус: ${result.status || 'UNRESOLVED'}`));
      if (result.base_house) block.append(node('p', `База H${result.base_house}; ${result.turned_house || 8}-й від неї → ${result.radical_house ? `H${result.radical_house}` : '—'}.`));
      if (result.explanation) block.append(node('p', result.explanation, 'hint'));
      if (result.rule_identifier) block.append(node('p', `Правило: ${result.rule_identifier}`, 'hint'));
      block.append(node('p', key === 'MODERN_10' ? 'Основна модель розрахунку' : 'Альтернативне судження', 'hint'));
      doctrineBox.append(block);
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
        ? ` База H${alternative.base_house}; ${alternative.turned_house || 8}-й від неї → ${alternative.resulting_radical_house ? `H${alternative.resulting_radical_house}` : '—'}.`
        : '';
      const approval = alternative.requires_owner_approval ? ' Потрібне окреме підтвердження; автоматичне застосування вимкнене.' : '';
      output.append(node('p', `${label}${status}.${houses}${approval}`, 'hint'));
      if (Array.isArray(alternative.composition?.trace)) {
        output.append(node('p', alternative.composition.trace.map(s => `H${s.base_house} → ${s.relative_house}-й → H${s.radical_house}`).join(' · '), 'hint'));
      }
      if (alternative.id === 'OPEN_HOUSE_ADVISORY_V1' && alternative.status === 'ADVISORY_NOT_CERTIFIED') {
        const valid = value => Number.isInteger(value) && value >= 1 && value <= 12;
        const derived = alternative.house_source === 'DERIVED';
        const radical = alternative.house_source === 'RADICAL';
        const candidate = alternative.resulting_radical_house;
        if (valid(candidate) && ((derived && valid(alternative.base_house) &&
            valid(alternative.turned_house) && ((alternative.base_house + alternative.turned_house - 2) % 12 + 1) === candidate)
            || (radical && alternative.radical_house === candidate))) {
          if (radical) output.append(node('p', `Запропонований радикальний H${candidate}`, 'hint'));
          const complex = alternative.complex_role_graph;
          if (complex && Array.isArray(complex.branches)) {
            output.append(node('p', 'Незалежні гілки питання (поле дому — транспорт карти):', 'hint'));
            const logicNames = {ALL:'Усі події',ANY:'Принаймні одна подія',SEQUENCE:'Послідовність',DEPENDENCY:'Умовна залежність',INDEPENDENT:'Окремі оцінки'};
            if (complex.logic) output.append(node('p', 'Логіка: ' + (logicNames[complex.logic] || complex.logic), 'hint'));
            if (Array.isArray(complex.order) && complex.order.length) {
              output.append(node('p', 'Порядок: ' + complex.order.map(id => complex.branches.find(b => b.id === id)?.label || id).join(' → '), 'hint'));
            }
            if (complex.criterion) output.append(node('p', 'Критерій: ' + complex.criterion, 'hint'));
            for (const branch of complex.branches) {
              output.append(node('p', branch.label + ': H' + branch.subject_house + ' → H' + branch.matter_house + (branch.intent ? ' · ' + branch.intent + (branch.intent === 'EVENT' ? ' / ' + branch.event_kind : '') : ''), 'hint'));
            }
          }
          const confirm = node('button', complex ? 'Підтвердити весь граф ролей' : 'Підтвердити запропонований дім', 'secondary-action');
          confirm.type = 'button';
          confirm.addEventListener('click', () => {
            if (houseAssistantStale || houseClarificationBusy || houseAssistantRecommendation !== rec) return;
            acceptedMultiRoleHouseBinding = null;
            document.querySelector(`[name="house-mode"][value="${derived ? 'TURNED' : 'RADICAL'}"]`).checked = true;
            houseMode();
            if (derived) {
              byId('reference-house').value = String(alternative.base_house);
              byId('turned-house').value = String(alternative.turned_house);
            } else {
              byId('radical-house').value = String(candidate);
            }
            houseSelectionSource = 'MANUAL';
            openHouseOperatorConfirmed = true;
            byId('house-resolution-summary').textContent = `Підтверджений астрологом дім H${candidate} (експертний вибір)`;
            if (complex) byId('house-resolution-summary').textContent = complex.branches.map(b => b.label + ': H' + b.subject_house + ' → H' + b.matter_house).join(' · ');
            showHouseAssistantStatus(complex ? 'Граф ролей підтверджено. Можна розрахувати карту.' : 'Експертний дім підтверджено. Можна розрахувати карту.');
            card.hidden = true;
          });
          output.append(confirm);
        }
      }
    }
  }
  const rulerCandidate = ['HOUSE_DOCTRINE_UNRESOLVED','SEMANTICALLY_UNCLEAR'].includes(rec.semantic_status)
    && (rec.matter_role === 'DEATH_MATTER_OF_PERSON'
      || (rec.alternatives || []).some(x => String(x.id || '').includes('RULER')))
    && selectedSubjectMode() === 'OTHER_PERSON'
    && Boolean(byId('subject-name')?.value.trim())
    && !['RULER','FOREIGN_RULER'].includes(byId('subject-relationship')?.value);
  if (rulerCandidate) {
    const row = node('div', undefined, 'neutral-note');
    row.append(node('p','Якщо ця особа є правителем, підтвердьте її роль. Система сама розрахує похідний дім за наявною доктриною.'));
    for (const [role,label] of [['RULER','Підтвердити: правитель'],['FOREIGN_RULER','Підтвердити: іноземний правитель']]) {
      const button = node('button',label,'secondary-action');
      button.type='button';
      button.addEventListener('click', () => {
        const select=byId('subject-relationship');
        select.value=role;
        select.dispatchEvent(new Event('change',{bubbles:true}));
        requestHouseRecommendation();
      });
      row.append(button);
    }
    output.append(row);
  }
  const selectedMode = document.querySelector('[name="house-mode"]:checked')?.value;
  const selectedHouse = selectedMode === 'TURNED'
    ? (Number(byId('reference-house').value) && Number(byId('turned-house').value) ? `H${byId('reference-house').value} → ${byId('turned-house').value}-й` : null)
    : (byId('radical-house').value ? `H${byId('radical-house').value}` : null);
  const recommendedHouse = rec.resulting_radical_house ? `H${rec.resulting_radical_house}` : rec.radical_house ? `H${rec.radical_house}` : null;
  if (houseSelectionSource === 'MANUAL' && selectedHouse && recommendedHouse && selectedHouse !== recommendedHouse) {
    output.append(node('p', `Ви вручну обрали ${selectedHouse}. AI рекомендує ${recommendedHouse}; ручний вибір не змінено.`, 'hint'));
  }
  renderHouseExpertAdvisoryV1(rec,output);
  renderManualMultiRoleEntryV2(rec,output);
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
    : rec.reason_codes?.includes('OPEN_HOUSE_ADVISORY_V1')
    ? 'Перевірте запропоновану структуру та підтвердьте її.'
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
const SUBJECT_POLICY_V85=Object.freeze({"SPOUSE":7,"CHILD":5,"MOTHER":10,"FATHER":4,"BROTHER":3,"SISTER":3,"SIBLING":3,"FRIEND":11,"BUSINESS_PARTNER":7,"EMPLOYEE":6,"EMPLOYER":10});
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
  const mapped = certifiedBaseV85(byId('subject-relationship').value);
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
  byId('subject-base-house-wrap').hidden = !otherPerson;
  syncSubjectReferenceV85();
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
function subjectPerspectiveBeforeV85() {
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
  const rawRelationship = byId('subject-relationship').value || null;
  const allowedRelationships = new Set([
    'SPOUSE', 'CHILD', 'PARENT', 'MOTHER', 'FATHER',
    'SIBLING', 'BROTHER', 'SISTER', 'FRIEND',
    'BUSINESS_PARTNER', 'EMPLOYEE', 'EMPLOYER', 'OTHER'
  ]);
  const relationship = allowedRelationships.has(rawRelationship)
    ? rawRelationship
    : null;
  return {
    questioner_perspective: byId('questioner-perspective').value,
    querent_role: role, querent_name: querentName || null,
    subject_name: subjectName,
    // OTHER is an explicit form distinction from the querent, not a
    // relationship inference. It keeps identity authoritative while leaving
    // house doctrine unresolved until a certified relationship/base is given.
    relationship: (
      ['SPOUSE','CHILD','PARENT','MOTHER','FATHER',
       'SIBLING','BROTHER','SISTER','FRIEND',
       'BUSINESS_PARTNER','EMPLOYEE','EMPLOYER','OTHER']
      .includes(relationship) ? relationship : (subjectName ? 'OTHER' : null)
    ), subject_base_house: base, base_house_source: base ? 'EXPLICIT_BASE_HOUSE' : null,
    source: 'EXPLICIT_ASTROLOGER_SELECTION', explicit: true,
    accepted: Boolean(base && role !== 'UNRESOLVED' && subjectName),
    perspective_resolved: Boolean(role !== 'UNRESOLVED' && subjectName),
    reason: base === null
      ? (rawBase === '' ? 'BASE_HOUSE_NOT_SELECTED' : 'INVALID_BASE_HOUSE')
      : 'Особу та базовий дім явно визначено астрологом.',
  };
}
function clearAcceptedHouseSelection() {
  if (houseSelectionSource !== 'AI_RECOMMENDED_ACCEPTED' && !acceptedMultiRoleHouseBinding) return;
  acceptedMultiRoleHouseBinding = null;
  for (const id of ['radical-house', 'reference-house', 'turned-house']) byId(id).value = '';
  houseSelectionSource = 'MANUAL';
  byId('house-resolution-summary').textContent = 'Для актуального питання доми ще не визначено.';
}
function invalidateSubjectRecommendation() {
  clearAcceptedHouseSelection();
  openHouseOperatorConfirmed = false;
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

// HORAR_AUTO_APPLY_V3_20261203
function assistantSubjectPerspective() {
  const perspective = subjectPerspective();
  return selectedSubjectMode() === 'SELF' && perspective?.relationship == null
    && perspective?.subject_base_house === 1 ? null : perspective;
}

async function requestHouseRecommendationOriginalV1() {
  const question = byId('question').value.trim();
  if (!question) { localError('Спочатку введіть хорарне питання.'); return; }
  const relationship = byId('subject-relationship')?.value || '';
  // Let House Assistant inspect unrelated named people before requiring an
  // optional expert house override. Backend doctrine gates remain authoritative.
  const requestIdentity = JSON.stringify({question, questioner_perspective: byId('questioner-perspective').value, subject_mode: (selectedSubjectMode() === 'OTHER' && byId('subject-name')?.value.trim() ? 'OTHER_PERSON' : selectedSubjectMode()), subject_perspective: assistantSubjectPerspective(), subject_entity_hint: activeSubjectEntityHint(), armed_contact_home_side: armedContactHomeSide || null, known_subject_role: ['RULER','FOREIGN_RULER','UNRELATED_NAMED_PERSON'].includes(relationship) ? relationship : null});
  // A fresh recommendation must not inherit accepted houses from an earlier
  // response. Keep an explicit manual fallback intact until a new binding applies.
  clearAcceptedHouseSelection();
  const sequence = ++houseAssistantRequestSequence;
  openHouseOperatorConfirmed = false;
  houseAssistantRequestContext = requestIdentity;
  houseClarificationBusy = false;
  byId('house-clarification-input').value = '';
  houseAssistantStale = false; houseAssistantRecommendation = null;
  byId('house-assistant-card').hidden = true; showHouseAssistantStatus('Аналізуємо структуру питання…');
  try {
    const rec = await api('/api/horary/house-assistant', {method:'POST', headers:{'Content-Type':'application/json','X-Horary-Request':'1'}, body: requestIdentity});
  if (sequence !== houseAssistantRequestSequence || houseAssistantStale || requestIdentity !== JSON.stringify({question: byId('question').value.trim(), questioner_perspective: byId('questioner-perspective').value, subject_mode: (selectedSubjectMode() === 'OTHER' && byId('subject-name')?.value.trim() ? 'OTHER_PERSON' : selectedSubjectMode()), subject_perspective: assistantSubjectPerspective(), subject_entity_hint: activeSubjectEntityHint(), armed_contact_home_side: armedContactHomeSide || null, known_subject_role: ['RULER','FOREIGN_RULER','UNRELATED_NAMED_PERSON'].includes(byId('subject-relationship').value) ? byId('subject-relationship').value : null})) return;
    houseAssistantRecommendation = rec; renderHouseRecommendation(rec);
    // C89: a complete certified multi-role binding is deterministic input,
    // not a request for another user confirmation. Apply the existing
    // binding path immediately; it preserves all role-owned houses.
    const autoApply = !rec.clarification && rec.clarification_required === false
      && houseRecommendationReady(rec)
      && (['RADICAL','DERIVED'].includes(rec.house_source) || certifiedMultiRoleHouseBinding(rec));
    if (autoApply) {
      applyHouseRecommendation();
      renderHouseRecommendation(rec);
    }
    const appliedAutomatically = autoApply && houseSelectionSource === 'AI_RECOMMENDED_ACCEPTED' && !houseAssistantStale;
    const semanticStatus = rec.semantic_status || (rec.house_source === 'AMBIGUOUS' ? 'SEMANTICALLY_UNCLEAR' : 'HOUSE_RECOMMENDATION_READY');
    showHouseAssistantStatus(
      rec.reason_codes?.includes('PROVIDER_RESPONSE_REJECTED')
        ? 'Відповідь AI не пройшла перевірку безпеки. Виберіть дім вручну.'
        : rec.reason_codes?.includes('OPEN_HOUSE_ADVISORY_V1')
        ? 'Перевірте запропоновану структуру та підтвердьте її.'
        : semanticStatus === 'HOUSE_DOCTRINE_UNRESOLVED'
        ? 'Предмет питання розпізнано, але для нього немає сертифікованого автоматичного правила дому.'
        : semanticStatus === 'PERSPECTIVE_REQUIRED'
          ? 'Потрібно уточнити perspective: хто є кверентом або фізичним суб’єктом питання.'
          : semanticStatus === 'SEMANTICALLY_UNCLEAR'
            ? 'Потрібно уточнити предмет питання.'
        : rec.house_source === 'UNSUPPORTED'
          ? 'АІ не може сформувати підтримувану структуру дому для цього питання.'
          : appliedAutomatically ? 'Доми визначено та застосовано автоматично.' : 'Перевірте рекомендацію перед застосуванням.'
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
  if (selectedSubjectMode() === 'OTHER_PERSON' && rec.house_source === 'RADICAL' &&
      byId('subject-name').value.trim()) {
    showHouseAssistantStatus('Радикальний дім не застосовано: перевірте власника предмета питання.');
    return;
  }

  acceptedMultiRoleHouseBinding = null;
  document.querySelector(`[name="house-mode"][value="${rec.house_source === 'DERIVED' ? 'TURNED' : 'RADICAL'}"]`).checked = true;
  houseMode();
  if (rec.house_source === 'RADICAL') byId('radical-house').value = String(rec.radical_house);
  else {
    // HORAR_DERIVED_OWNER_V65: mirror server-certified ownership to the form.
    const subject = rec.subject_perspective;
    if (subject?.accepted && selectedSubjectMode() === 'OTHER_PERSON' &&
        subject.subject_name === byId('subject-name').value.trim() &&
        subject.relationship === byId('subject-relationship').value &&
        Number(subject.subject_base_house) === Number(rec.base_house)) {
      byId('subject-base-house').value = String(subject.subject_base_house);
    }
    byId('reference-house').value = String(rec.base_house);
    byId('turned-house').value = String(rec.turned_house);
    byId('house-resolution-summary').textContent =
      'H' + rec.base_house + ' → ' + rec.turned_house + '-й похідний → H' + rec.resulting_radical_house;
  }
  houseSelectionSource = 'AI_RECOMMENDED_ACCEPTED';
  showHouseAssistantStatus('Рекомендацію застосовано. Ви можете змінити поля вручну.');
}
function inferHorizon(question) {
  const text = question.toLocaleLowerCase('uk');
  const year = text.match(/(?:у|в|до)\s+(20\d{2})\s*роц/);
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
  if(mode==='new'&&focus&&!busy&&globalThis.__horarFixedV7?.owner)horarForgetHash();
  for (const key of ['new', 'retrieve']) {
    const active = key === mode;
    byId(`${key}-tab`).setAttribute('aria-selected', String(active));
    byId(`${key}-tab`).tabIndex = active ? 0 : -1;
    byId(`${key}-panel`).hidden = !active;
  }
  if (focus) byId(`${mode}-tab`).focus();
}
async function horarHouseApiOriginalV1(path, options = {}) {
  options=manualMultiRoleOptionsV1(path,manualCalculationOptionsV3(path,options));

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

// HORAR_CHART_CAPTION_V1: the displayed question belongs to the immutable
// envelope, never to the editable form. Client identity is separately stored.
const horarCaptionHashV1=/^[0-9a-f]{64}$/;
let horarCaptionSerialV1=0;
function horarCaptionTextV1(value){return typeof value==='string'?value.trim():'';}
function horarCaptionIdentityV1(identity){
  const name=horarCaptionTextV1(identity?.name);
  const city=horarCaptionTextV1(identity?.city);
  return name?[name,city].filter(v=>v&&v!=='Не вказано').join(', '):'';
}
function horarCaptionCaseV1(detail,hash,caseId){
  if(String(detail?.case?.id)!==String(caseId)||!Array.isArray(detail?.predictions))return null;
  const matches=detail.predictions.some(p=>{
    let s=null;try{s=typeof p.snapshot_json==='string'?JSON.parse(p.snapshot_json):p.snapshot_json;}catch{return false;}
    const stored=s?.analysis_sha256||s?.analysis?.analysis_sha256;
    return stored===hash && (!p.analysis_sha256||p.analysis_sha256===hash);
  });
  return matches?{name:detail.case.client_name,city:detail.case.client_city}:null;
}
async function horarCaptionReadV1(path,signal){
  const response=await fetch(path,{credentials:'same-origin',cache:'no-store',signal,headers:{'X-Horary-Request':'1'}});
  if(!response.ok)throw Error('HTTP '+response.status);
  return response.json();
}
async function horarSetChartCaptionV1(envelope,caseId=null){
  const title=document.getElementById('horary-live-title');
  const hash=envelope?.analysis_sha256;
  if(!title||title.dataset.chartCaptionState!=='saved'||!horarCaptionHashV1.test(hash||''))return;
  const question=horarCaptionTextV1(envelope.analysis?.question)||'Запитання не збережено';
  const serial=String(++horarCaptionSerialV1);
  title.dataset.chartCaptionSerial=serial;title.dataset.chartCaptionHash=hash;
  const current=()=>title.dataset.chartCaptionState==='saved'&&title.dataset.chartCaptionSerial===serial&&title.dataset.chartCaptionHash===hash;
  const paint=(person,state)=>{
    if(!current())return;
    title.textContent=person+' — '+question;
    title.dataset.chartCaptionIdentity=state;
  };
  paint('Клієнт: завантаження…','loading');
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),10000);
  try{
    // A calculation or archive row supplies a case ID. Verify that case
    // actually owns the displayed snapshot before using the client name.
    if(caseId&&String(caseId).length<=128){
      try{
        const detail=await horarCaptionReadV1('/api/horary/cases/'+encodeURIComponent(caseId),controller.signal);
        const person=horarCaptionIdentityV1(horarCaptionCaseV1(detail,hash,caseId));
        if(!current())return;
        if(person){
          paint(person,'verified-case');
          const url=new URL(location.href);
          if(url.searchParams.get('analysis')===hash){
            url.searchParams.set('case',String(caseId));
            history.replaceState(null,'',url.pathname+url.search+url.hash);
          }
          return;
        }
      }catch(error){if(controller.signal.aborted)throw error;}
    }
    const data=await horarCaptionReadV1('/api/horary/analyses/'+hash+'/client-report-identity',controller.signal);
    if(!current())return;
    if(data.ambiguous===true){paint('Клієнт: кілька записів, відкрийте потрібний з архіву','ambiguous');return;}
    const person=horarCaptionIdentityV1(data.identity);
    paint(person||'Клієнт не вказаний',person?'verified-hash':'missing');
  }catch(error){paint('Клієнт: не вдалося завантажити','unavailable');}
  finally{clearTimeout(timer);}
}

async function run(action, progress, submittedQuestion = null, captionCaseId = null) {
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
    const result = repeatedSnapshot || (response.status === "COMPLETED_ANALYSIS" ? response : response.analysis || response);
    if (result.status !== 'COMPLETED_ANALYSIS' || !hashPattern.test(result.analysis_sha256) || result.analysis.schema_version !== '1.0') throw {code: 'UNKNOWN'};
    horarFixedSetV7(result);
    renderAnalysis(byId('result'), repeatedSnapshot ? {...result, historical_technical_analysis_v3:response.analysis?.analysis} : result);
    horarRetainAuthoritativeMomentV1(result,submittedQuestion);
    horarMomentResultV1(result);
    placeManualAlternativesV4(byId('result'),result);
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
    queueMicrotask(()=>horarBindArchiveRepairV2(result));
    horarRememberHash(result.analysis_sha256);
    history.replaceState(null, '', `/horary?analysis=${result.analysis_sha256}`);
    void horarSetChartCaptionV1(result, response.case_id || captionCaseId);
  } catch (e) {
    if (e.code === 'HORAR_ANALYSIS_NOT_FOUND' && new URLSearchParams(location.search).has('analysis')) {
      horarForgetHash();
      tab('new');
    }
    renderError(error, e);
    console.error('HORAR_ANALYSIS_LOAD', {code:e?.code,status:e?.status,message:e?.message,detail:e?.detail}, e);
    if(e?.message||e?.code||e?.status){
      const diagnostic=document.createElement('p');
      diagnostic.textContent=[e.code,e.status?'HTTP '+e.status:null,e.message].filter(Boolean).join(' · ');
      error.append(diagnostic);
    }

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
// HORAR_COMPARISON_PROFILES_V25
const doctrineComparisonControl=document.createElement('label');
doctrineComparisonControl.className='neutral-note';
const doctrineComparisonCheckbox=document.createElement('input');
doctrineComparisonCheckbox.type='checkbox';
doctrineComparisonCheckbox.id='include-doctrine-comparison';
doctrineComparisonCheckbox.checked=false;
doctrineComparisonControl.append(doctrineComparisonCheckbox,document.createTextNode(' Порівняти контексти Engine, Ліллі та Фроулі'));
horaryCalculateButton.parentNode.insertBefore(doctrineComparisonControl,horaryCalculateButton);
horaryCalculateButton.parentNode.insertBefore(houseComparisonControl, horaryCalculateButton);
const authorContextV64 = mountAuthorContextV64(horaryCalculateButton); // HORAR_FINAL_V64
for (const id of ['question','questioner-perspective','subject-mode-querent','subject-mode-other',
  'subject-mode-nonperson','subject-name','subject-relationship','subject-base-house',
  'subject-entity-hint','client-name','querent-name','radical-house','reference-house','turned-house',
  'house-assistant-apply','house-assistant-reject']) {
  for (const event of ['input','change','click']) byId(id)?.addEventListener(event,()=>{
    if(event!=='click'||id.startsWith('house-assistant-')) authorContextV64.reset();
  });
}
for (const radio of document.querySelectorAll('[name="house-mode"]')) radio.addEventListener('change',authorContextV64.reset);
byId('analysis-form').addEventListener('submit', async event => {
  event.preventDefault(); if (busy || capturingChart || horarHouseRequestBusyV1) return;
  const retained=retainedChart();
  if(retained&&!matchingChart(retained)){localError('Місце зафіксованої карти змінено. Скасуйте фіксацію або відновіть місце.');return;}
  if (!event.currentTarget.reportValidity()) { localError('Перевірте дані клієнта, моменту питання та дому.'); return; }
  if (!byId('question').value.trim()) { localError('Введіть ваше хорарне питання.'); return; }
  if(byId('horizon-mode').value==='NONE') updateHorizonFromQuestion(byId('question').value.trim());
  if (!retained && timeSource() === 'MANUAL' && (timeError || !occurrences.length)) { localError(timeError || 'Введіть повні дату, час і часовий пояс питання.'); return; }
  if (!resolvedLocation || !byId('latitude').value || !byId('longitude').value || !byId('timezone').value) { localError('Не вдалося визначити координати місця хорарного запиту. Уточніть місто та країну.'); return; }
  syncSubjectReferenceV85();
  if (!houseSelectionReady() && !histActiveV3() && !mmrActiveV1()
      && (!houseAssistantRecommendation || houseAssistantStale)) {
    const form = event.currentTarget;
    const recommendation = await requestHouseRecommendation();
    // Re-enter the normal submit path to revalidate current chart, identity,
    // location and timing after the asynchronous recommendation request.
    if (recommendation && houseSelectionSource === 'AI_RECOMMENDED_ACCEPTED'
        && !houseAssistantStale && houseSelectionReady()) form.requestSubmit();
    else if (!houseSelectionReady()) requireHouseSelection();
    return;
  }
  if (!requireHouseSelection()) return;
  let selected;
  try {
    selected = retained ? retained.datetime : timeSource() === 'SERVER_NOW' ? serverLocalPlaceholder(byId('timezone').value.trim()) : (occurrences.length === 1 ? occurrences[0].datetime : byId('occurrence').value);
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
  const subjectMode = rawSubjectMode === 'QUERENT' ? 'SELF' : (rawSubjectMode === 'OTHER' && byId('subject-name')?.value.trim() ? 'OTHER_PERSON' : (rawSubjectMode || 'SELF'));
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
    ...(houseAssistantRecommendation && !houseAssistantStale ? {
      timing_intent: houseAssistantRecommendation.timing_intent,
      event_semantics: houseAssistantRecommendation.event_semantics,
    } : {}),
    questioner_perspective: byId('questioner-perspective').value,
    subject_mode: subjectMode,
    subject_perspective: subjectPerspective(),
    semantic_metadata: {open_house_operator_confirmed: openHouseOperatorConfirmed && !houseAssistantStale,
      house_assistant: houseAssistantRecommendation && !houseAssistantStale ? houseAssistantRecommendation : null,
      operator_subject_role: ['RULER','FOREIGN_RULER'].includes(byId('subject-relationship')?.value) ? byId('subject-relationship').value : null}, // HORAR_RESULT_PIPELINE_V1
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
    question_first_seen_at: isoOptional('first-seen-at'), question_understood_at: retained || timeSource() === 'MANUAL' ? selected : null,
    chart_time_source: retained ? 'MANUAL' : timeSource(),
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
  payload.semantic_metadata={...(payload.semantic_metadata||{}),chart_moment_ui_mode:sharedChart?'LOCKED':retained?'RETAINED_QUESTION':timeSource()==='MANUAL'?'MANUAL':'AUTO_SERVER_REQUEST'};
  try {
    Object.assign(payload,authorContextV64.payload({
      subject:payload.subject_perspective,house:payload.house,proposition:payload.proposition_type,
      multiRole:Boolean(acceptedMultiRoleHouseBinding)
    }));
  } catch (error) { localError(error.message); return; }
  if (doctrineComparisonCheckbox.checked) payload.include_doctrine_comparison = true;
  const subjectError = subjectErrorV85(payload);
  if(subjectError){localError(subjectError);return;}
  run(() => api('/api/horary/cases/calculate', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Horary-Request': '1'}, body: JSON.stringify(payload)}), 'Розраховуємо і зберігаємо хорарну карту…', currentQuestion());
});
byId('lock-chart-moment').addEventListener('click',lockChartMoment);
byId('unlock-chart-moment').addEventListener('click',()=>{if(busy||capturingChart)return;sharedChart=null;clearQuestionChart();document.querySelector('[name="chart-time-source"][value="SERVER_NOW"]').checked=true;setTimeSource();paintChartClock();});
byId('new-chart-question').addEventListener('click',()=>{if(busy||capturingChart)return;clearQuestionChart();resetChartTiming();byId('question').value='';byId('question').dispatchEvent(new Event('input'));byId('question').focus();if(!sharedChart){document.querySelector('[name="chart-time-source"][value="SERVER_NOW"]').checked=true;setTimeSource();}paintChartClock();byId('horary-live-refresh')?.click();});
byId('question').addEventListener('input',()=>{if(questionChartKey!==null&&questionChartKey!==currentQuestion()){clearQuestionChart();resetChartTiming();}paintChartClock();});
for(const id of ['client-name','client-city','client-country'])byId(id).addEventListener('input',()=>{sharedChart=null;clearQuestionChart();paintChartClock();});
for (const radio of document.querySelectorAll('[name="chart-time-source"]')) radio.addEventListener('change',()=>{if(!sharedChart)clearQuestionChart();setTimeSource();if(timeSource()==='MANUAL'){byId('understood-at').value=byId('event-date').value+'T'+byId('event-time').value;updateTime();}paintChartClock();});
byId('horizon-mode').addEventListener('change', () => {
  const mode = byId('horizon-mode').value;
  setHorizonMode(mode);
});
byId('resolve-location').addEventListener('click', resolveLocation);
for (const id of ['chart-country', 'chart-city']) byId(id).addEventListener('input', invalidateLocation);
for (const id of ['chart-country', 'chart-city']) byId(id).addEventListener('change', scheduleLocationResolution);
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
function retrieve(hash, captionCaseId = null) {
  if (!hashPattern.test(hash)) { localError('Введіть рівно 64 шістнадцяткові символи нижнього регістру.'); return; }
  return run(() => api(`/api/horary/analyses/${hash}/archive-current`), 'Завантажуємо та перевіряємо збережений аналіз…', null, captionCaseId);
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
initializeLocation();
houseMode();
setTimeSource();
paintChartClock();
setInterval(paintChartClock,1000);
setHorizonMode();
/* HORAR_LIVE_CHART_V1: reuse the existing form and accepted AI house state. */
horarRestoring=hashPattern.test(horarReadHash()||'');
startLiveChart(() => {
  if(horarRestoring)return null;
  // HORAR_LIVE_STARTUP_V2: city-level starter is for preview only.
  const confirmed = Boolean(resolvedLocation && byId('timezone').value.trim() && Number.isFinite(resolvedLocation.latitude) && Number.isFinite(resolvedLocation.longitude));
  const city = byId('chart-city').value.trim();
  const country = byId('chart-country').value.trim();
  const startupCity = !city || city.toLocaleLowerCase() === 'wesel';
  const startupCountry = !country || ['germany','deutschland','німеччина'].includes(country.toLocaleLowerCase());
  if (!confirmed && (!startupCity || !startupCountry || timeSource() === 'MANUAL')) return null;
  const retained=retainedChart();
  if(retained&&!matchingChart(retained))return null;
  const zone=confirmed ? byId('timezone').value.trim() : 'Europe/Berlin', mode=retained?'MANUAL':timeSource();
  let selected;
  if(retained){selected=retained.datetime;} else if (mode==='MANUAL') {
    if(timeError || !occurrences.length)return null;
    selected=occurrences.length===1?occurrences[0].datetime:byId('occurrence').value;
  } else {
    selected=serverLocalPlaceholder(zone);
  }
  if(!selected)return null;
  // HORAR_REACTIVE_PREVIEW_V1: explicit roles, never infer an unresolved house.
  const context=subjectPerspective();
  const base=Number(context?.subject_base_house);
  const subjectHouse=selectedSubjectMode()==='OTHER_PERSON' && Number.isInteger(base) && base>=1 && base<=12 ? base : null;
  const preview_context={perspective:byId('questioner-perspective').value,subject_mode:selectedSubjectMode(),subject_house:subjectHouse,querent_role:context?.querent_role||null};
  const house=houseSelectionReady()?selectedHousePayload():null;
  const role_houses=acceptedMultiRoleHouseBinding
    ?(acceptedMultiRoleHouseBinding.bindings||[]).map(x=>Number(x.house)).filter(h=>Number.isInteger(h)&&h>=1&&h<=12):[];
  return {preview_context,chart_time_source:mode,event:{datetime:selected,timezone:zone,
    latitude:confirmed ? resolvedLocation.latitude : 51.66,
    longitude:confirmed ? resolvedLocation.longitude : 6.62,
    location_name:confirmed ? (byId('location').value||null) : 'Wesel, Germany · початкове місце (не підтверджено)'},house,role_houses};
});

async function loadURL(){
  const hash=horarReadHash();
  if(!hashPattern.test(hash||''))return;
  horarRestoring=true;
  try{
    tab('retrieve');
    byId('analysis-hash').value=hash;
    await retrieve(hash, new URL(location.href).searchParams.get('analysis')===hash ? new URL(location.href).searchParams.get('case') : null);
  }finally{horarRestoring=false;}
}
window.addEventListener('popstate',loadURL);
void loadURL();
byId('new-tab').addEventListener('click',()=>{
  horarRestoring=false;horarForgetHash();
});
const liveLocationButton=byId('horary-live-location');
if (liveLocationButton) liveLocationButton.addEventListener('click', () => {
  byId('moment-details').open=true;
  if (!byId('chart-country').value.trim()) byId('chart-country').value='Germany';
  if (!byId('chart-city').value.trim()) byId('chart-city').value='Wesel';
  if (!resolvedLocation) resolveLocation();
  else byId('chart-city').focus();
});

document.getElementById('horary-live-panel')?.addEventListener('click',e=>{
  const button=e.target.closest('button');
  if(button?.textContent.trim()==='Повернутися до живої карти'){
    horarRestoring=false;horarForgetHash();
  }
},true);


// HORAR_ARCHIVE_MODAL_V16
function mountHorarArchiveV16(){
  const dialog=document.createElement('dialog');dialog.id='horar-archive-v16';
  const create=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=String(text);return e;};
  const header=create('div');header.className='ha-header';
  const title=create('h2','Збережені хорарні розрахунки');
  const close=create('button','Закрити');close.type='button';close.addEventListener('click',()=>dialog.close());
  header.append(title,close);
  const search=create('input');search.type='search';search.placeholder='Пошук за питанням або клієнтом';search.setAttribute('aria-label','Пошук збережених розрахунків');
  const status=create('p'),wrap=create('div');wrap.className='ha-scroll';
  dialog.append(header,search,status,wrap);document.body.append(dialog);
  let rows=[],generation=0;
  const fmt=x=>{if(!x)return '—';const d=new Date(x);return Number.isFinite(d.getTime())?d.toLocaleString('uk-UA'):String(x);};
  function render(){
    wrap.replaceChildren();
    const q=search.value.trim().toLocaleLowerCase();
    const filtered=rows.filter(x=>[x.original_question_text,x.clarified_question_text,x.client_name].some(v=>String(v||'').toLocaleLowerCase().includes(q)));
    status.textContent='Знайдено: '+filtered.length;
    const table=create('table'),head=create('tr'),thead=create('thead'),body=create('tbody');
    for(const label of ['Питання','Клієнт','Дата карти','Результат','Дія'])head.append(create('th',label));
    thead.append(head);table.append(thead,body);
    for(const item of filtered){
      const tr=create('tr');
      for(const value of [item.original_question_text||item.clarified_question_text||'Питання не збережено',item.client_name||'—',fmt(item.chart_datetime),item.judgment_status||'—'])tr.append(create('td',value));
      const td=create('td'),button=create('button','Відкрити');button.type='button';
      button.addEventListener('click',async()=>{
        button.disabled=true;
        try{
          const detail=await api('/api/horary/cases/'+encodeURIComponent(item.id));
          const predictions=Array.isArray(detail.predictions)?detail.predictions:[];
          td.replaceChildren();
          const choose=async hash=>{
            if(!/^[a-f0-9]{64}$/.test(hash))throw Error('Некоректний SHA-256');
            tab('retrieve');byId('analysis-hash').value=hash;
            dialog.close();await retrieve(hash,item.id);
          };
          const versions=[];
          for(const p of predictions){
            let snapshot={};try{snapshot=typeof p.snapshot_json==='string'?JSON.parse(p.snapshot_json):p.snapshot_json||{};}catch{}
            const hash=p.analysis_sha256||snapshot.analysis_sha256||snapshot.analysis?.analysis_sha256;
            if(/^[a-f0-9]{64}$/.test(hash||''))versions.push({hash,date:p.created_at,status:p.judgment_status});
          }
          if(!versions.length&&/^[a-f0-9]{64}$/.test(item.analysis_sha256||''))versions.push({hash:item.analysis_sha256,date:item.calculated_at});
          if(!versions.length)throw Error('У записі не знайдено ідентифікатора збереженого аналізу.');
          if(versions.length===1){await choose(versions[0].hash);return;}
          for(const version of versions){
            const b=create('button',fmt(version.date)+' · '+(version.status||'Відкрити'));
            b.type='button';b.addEventListener('click',()=>choose(version.hash).catch(e=>{status.textContent=e.message;}));td.append(b);
          }
        }catch(e){status.textContent='Не вдалося відкрити: '+[e.code,e.status,e.message].filter(Boolean).join(' · ');if(!td.contains(button))td.append(button);button.disabled=false;}
      });

      // HORAR_ARCHIVE_DELETE_V26
      const remove=create('button','Видалити');remove.type='button';
      remove.className='ha-delete-v26';
      remove.setAttribute('aria-label','Видалити архівний розрахунок: '+(item.original_question_text||item.clarified_question_text||''));
      remove.addEventListener('click',async()=>{
        if(remove.disabled||button.disabled)return;
        remove.disabled=true;button.disabled=true;
        const g=generation;
        try{
          const path='/api/horary/cases/'+encodeURIComponent(item.id);
          const detail=await api(path);
          if(g!==generation||!dialog.open)return;
          if(!Array.isArray(detail.predictions)||detail.predictions.length!==1){
            status.textContent='Видалення заблоковано: запис містить кілька розрахунків або їх кількість не підтверджено.';
            return;
          }
          const question=item.original_question_text||item.clarified_question_text||'Без назви';
          // HORAR_ARCHIVE_DIRECT_DELETE_V27: explicit delete button is sufficient.
          const result=await api(path,{method:'DELETE',headers:{'X-Horary-Request':'1'}});
          if(result.status!=='DELETED'||String(result.case_id)!==String(item.id))throw Error('Сервер не підтвердив видалення запису.');
          if(g!==generation||!dialog.open)return;
          rows=rows.filter(x=>String(x.id)!==String(item.id));
          render();
          status.textContent='Запис видалено з архіву. '+status.textContent;
        }catch(e){
          status.textContent='Не вдалося видалити: '+[e.code,e.status,e.message].filter(Boolean).join(' · ');
        }finally{remove.disabled=false;button.disabled=false;}
      });
      td.append(button,remove);tr.append(td);body.append(tr);
    }
    wrap.append(table);
  }
  search.addEventListener('input',render);
  async function open(){
    if(!dialog.open)dialog.showModal();
    const g=++generation;status.textContent='Завантаження архіву…';wrap.replaceChildren();
    try{const response=await api('/api/horary/cases');if(g!==generation)return;rows=Array.isArray(response.cases)?response.cases:[];render();}
    catch(e){if(g===generation)status.textContent='Помилка архіву: '+[e.code,e.status,e.message].filter(Boolean).join(' · ');}
  }
  const button=create('button','Архів розрахунків');button.type='button';button.className='ha-open';
  const target=byId('retrieve-tab');target?.after(button);
  button.addEventListener('click',open);
  // Clicking the existing archive tab opens the list as well. Hash retrieval remains available.
  target?.addEventListener('click',open);
}
mountHorarArchiveV16();

bootTechnicalReport();


// HORAR_CLIENT_DETAILS_AUTO_V1
function syncClientDetailsDisclosure() {
  const perspective = document.getElementById('questioner-perspective');
  const field = document.getElementById('client-name');
  const details = field?.closest('details');
  if (!perspective || !details) return;
  details.open = perspective.value === 'CLIENT_IS_QUERENT';
}
function initClientDetailsDisclosure() {
  const perspective = document.getElementById('questioner-perspective');
  if (!perspective || perspective.dataset.clientDisclosureAutoV1 === '1') return;
  perspective.dataset.clientDisclosureAutoV1 = '1';
  perspective.addEventListener('change', syncClientDetailsDisclosure);
  perspective.addEventListener('input', syncClientDetailsDisclosure);
  document.getElementById('new-tab')?.addEventListener('click', syncClientDetailsDisclosure);
  document.getElementById('new-chart-question')?.addEventListener('click', () => queueMicrotask(syncClientDetailsDisclosure));
  syncClientDetailsDisclosure();
}
initClientDetailsDisclosure();



/* HORAR_MANUAL_SEMANTIC_ADVISORY_V2 */
var manualSemanticAdvisoryV2 = null;
function manualSemanticIdentityV2(){
  const p=subjectPerspective();
  let mode=selectedSubjectMode();
  if(mode==='OTHER'&&byId('subject-name')?.value.trim())mode='OTHER_PERSON';
  if(mode==='QUERENT')mode='SELF';
  return {question:byId('question').value.trim(),questioner_perspective:byId('questioner-perspective').value,
    subject_mode:mode,subject_house:p?.subject_base_house??null,identity:JSON.stringify(p)};
}
function captureManualSemanticAdvisoryV2(){
  if(!houseAssistantRecommendation||houseAssistantStale)return;
  const r=houseAssistantRecommendation;
  const graph=r.semantic_graph?.graph||{};
  const entity=r.semantic_result||r.subject_entity_v2_1||{};
  const id=manualSemanticIdentityV2();
  const data={question:id.question,questioner_perspective:id.questioner_perspective,
    subject_mode:id.subject_mode,subject_house:id.subject_house,
    source:'WITHDRAWN_RECOMMENDATION_ADVISORY_ONLY'};
  for(const [k,v] of Object.entries({matter_code:graph.matter_code||entity.matter||r.matter_role,
    question_intent:graph.question_intent,event_kind:graph.event_kind,
    proposition_type:graph.proposition_type||entity.proposition_type||r.proposition_type,
    timing_intent:graph.timing_intent||entity.timing_intent||r.timing_intent})){
    if(typeof v==='string'&&v.length<=128)data[k]=v;
  }
  manualSemanticAdvisoryV2={identity:JSON.stringify(id),data};
}
function currentManualSemanticAdvisoryV2(){
  if(!['MANUAL','AI_RECOMMENDED_MODIFIED'].includes(houseSelectionSource)||!manualSemanticAdvisoryV2)return null;
  return manualSemanticAdvisoryV2.identity===JSON.stringify(manualSemanticIdentityV2())?manualSemanticAdvisoryV2.data:null;
}
document.addEventListener('change',event=>{
  if(event.target?.matches?.('#radical-house,#reference-house,#turned-house,[name="house-mode"]')){
    captureManualSemanticAdvisoryV2();
  }
},true);


/* HORAR_MANUAL_SEMANTIC_TRANSPORT_V3 */
function manualCalculationOptionsV3(path,options){
  if(path!=='/api/horary/cases/calculate'&&path!=='/api/horary/analyze')return options;
  if(!options||String(options.method||'GET').toUpperCase()!=='POST'||typeof options.body!=='string')return options;
  const advisory=currentManualSemanticAdvisoryV2();
  if(!advisory)return options;
  const body=JSON.parse(options.body);
  if(!body||typeof body!=='object'||Array.isArray(body)||
      !['MANUAL','AI_RECOMMENDED_MODIFIED'].includes(body.house_selection_source)||
      typeof body.question!=='string'||body.question.trim()!==advisory.question)return options;
  const existing=body.semantic_metadata;
  if(existing!=null&&(typeof existing!=='object'||Array.isArray(existing)))throw new Error('Invalid manual semantic metadata');
  const metadata={...(existing||{}),manual_semantic_advisory:{...advisory,question:body.question}};
  return {...options,body:JSON.stringify({...body,semantic_metadata:metadata})};
}


/* HORAR_MANUAL_ALTERNATIVE_VISIBLE_V4 */
function placeManualAlternativesV4(root,envelope){
  const manual=envelope?.analysis?.doctrine_comparison?.contextual_judgment_v78?.manual_alternative_context;
  if(manual?.version!=='HORAR_MANUAL_ALTERNATIVES_V1')return;
  const panel=root.querySelector('#horary-manual-alternatives-v1');
  if(!panel)return; // never bypass the renderer's explicit STOP decision
  // Keep alternative doctrines below the main answer, never promote them.
  const archive=root.querySelector('.horar-result-evidence-v18');
  if(archive&&!archive.contains(panel)){
    let group=archive.querySelector('[data-horar-result-group="schools"]');
    if(!group){
      group=node('details');group.dataset.horarResultGroup='schools';
      group.append(node('summary','03 · Альтернативні доктрини'));archive.append(group);
    }
    group.append(panel);
  }
  panel.hidden=false;
}

// HORAR_HOUSE_ASSISTANT_BUTTON_V1
let horarHouseRequestBusyV1=false;
let horarHouseHttpV1=null;
function horarHouseButtonStatusV1(message,kind='info'){
  const btn=byId('house-assistant-open');
  if(!btn)return;
  let status=document.getElementById('horar-house-button-status-v1');
  if(!status){
    status=document.createElement('p');status.id='horar-house-button-status-v1';
    status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    status.style.cssText='display:block!important;white-space:normal;overflow-wrap:anywhere;font-size:12px;line-height:1.45;margin:6px 0';
    btn.insertAdjacentElement('afterend',status);
  }
  status.hidden=false;status.textContent=message;
  status.style.color=kind==='error'?'#a32424':'inherit';
}
function horarHouseReadStatusV1(){
  return byId('house-assistant-status')?.textContent?.trim()||'';
}
function horarHouseErrorV1(e){
  const detail=e?.detail;
  const details=Array.isArray(detail)?detail.map(x=>[Array.isArray(x.loc)?x.loc.join('.'):null,x.msg].filter(Boolean).join(': ')).join('; '):'';
  return [e?.code||e?.name||'HOUSE_ASSISTANT_ERROR',e?.message||'',details].filter(Boolean).join(' · ').slice(0,600);
}
async function requestHouseRecommendation(){
  if(horarHouseRequestBusyV1)return null;
  const button=byId('house-assistant-open');
  const label=button?.textContent;
  horarHouseRequestBusyV1=true;horarHouseHttpV1=null;
  if(button){button.disabled=true;button.textContent='Визначаємо дім…';button.setAttribute('aria-busy','true');}
  horarHouseButtonStatusV1('Аналіз питання: запит до House Assistant.');
  try{
    const rec=await requestHouseRecommendationOriginalV1();
    if(rec&&typeof rec==='object'){
      const model=rec.modern_house_recommendation;
      const house=model?.radical_house??rec.resulting_radical_house??rec.radical_house;
      if(rec.modern_house_recommendation?.expert_advisory?.status==='PROPOSED'){
        horarHouseButtonStatusV1(rec.modern_house_recommendation?.expert_advisory?.source==='HISTORICAL_ROLE_MAP_V2'?'Історична схема ролей. Потрібне ручне підтвердження.':'DeepSeek запропонував доми. Потрібне ручне підтвердження.');
      }else if(houseRecommendationReady(rec)){
        const valid=Number.isInteger(house)&&house>=1&&house<=12;
        const applied=houseSelectionSource==='AI_RECOMMENDED_ACCEPTED'&&!houseAssistantStale&&houseSelectionReady();
        horarHouseButtonStatusV1(applied?(valid?'Доми визначено та застосовано автоматично: H'+house+'.':'Рольові доми застосовано автоматично.'):(valid?'Рекомендація готова: H'+house+'. Перевірте та застосуйте.':'Рекомендація готова. Перевірте структуру ролей та застосуйте.'));
        const card=byId('house-assistant-card');
        if(card)card.hidden=false;
      }else{
        const reason=model?.blocker||rec.reason_codes?.join(', ')||rec.semantic_status||rec.house_source||'NO_HOUSE_BINDING';
        horarHouseButtonStatusV1('AI не визначив дім: '+reason+'. '+(rec.explanation||horarHouseReadStatusV1()||'Залишається ручний вибір.'),'error');
      }
    }else{
      const info=horarHouseHttpV1;
      const message=info?.error||horarHouseReadStatusV1();
      horarHouseButtonStatusV1(message&&message!=='Аналізуємо структуру питання…'?message:
        info?.ok?'Відповідь не застосовано: перевірте, чи не змінилися питання або дані суб’єкта.':
        'Рекомендацію не отримано. Перевірте введене питання та доступність House Assistant.','error');
    }
    return rec;
  }catch(e){
    horarHouseButtonStatusV1('Помилка House Assistant: '+horarHouseErrorV1(e),'error');
    console.error('HORAR_HOUSE_ASSISTANT_BUTTON_V1',e);
    return null;
  }finally{
    horarHouseRequestBusyV1=false;
    if(button){button.disabled=false;button.textContent=label||'Визначити за допомогою AI';button.removeAttribute('aria-busy');}
  }
}
async function api(path,options={}){
  options=decisionRequestV80(path,options);
  if(path!=='/api/horary/house-assistant')return horarHouseApiOriginalV1(path,options);
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),120000);
  try{
    const data=await horarHouseApiOriginalV1(path,{...options,signal:controller.signal});
    if(!data||typeof data!=='object'||Array.isArray(data)||(!data.house_source&&!data.semantic_status)){
      throw {code:'HOUSE_ASSISTANT_INVALID_RESPONSE',message:'Сервер повернув відповідь без структури рекомендації.'};
    }
    horarHouseHttpV1={ok:true};
    return data;
  }catch(e){
    const error=controller.signal.aborted?{code:'HOUSE_ASSISTANT_TIMEOUT',message:'Сервер не завершив аналіз за 120 секунд.'}:e;
    horarHouseHttpV1={ok:false,error:'Помилка House Assistant: '+horarHouseErrorV1(error)};
    throw error;
  }finally{clearTimeout(timeout);}
}

// HORAR_HOUSE_EXPERT_ADVISORY_V1
function renderHouseExpertAdvisoryV1(rec,output){
  const a=rec.modern_house_recommendation?.expert_advisory;

  if(a?.status==='PROPOSED'&&!reviewedHouseAdvisoryV86(rec,a)){
    output.append(node('p','Рекомендацію домів не підтверджено семантичною перевіркою. Повторіть аналіз питання; ручний режим доступний.','hint'));
    return;
  }

  if(!a||a.authority!=='ADVISORY_ONLY_NOT_CERTIFIED'||a.apply_allowed!==false)return;
  const section=node('section',undefined,'doctrine-recommendation');
  // HORAR_MEDICAL_HOUSE_ROLES_V2
  section.append(node('h3',a.source==='SERVER_SERVICE_ANALOGY_V86_R2'?'Серверна робоча гіпотеза':(a.source==='HISTORICAL_ROLE_MAP_V2'?'Історична схема ролей лікування':'Експертна рекомендація DeepSeek'), 'subheading'));
  if(a.reason_code)section.append(node('p',advisoryFailureTextV86R2(a.reason_code),'hint'));
  section.append(node('p','Інтерпретаційна гіпотеза · не сертифіковане правило. Лише ручне підтвердження.','hint'));
  if(a.status==='UNAVAILABLE'){
    section.append(node('p','DeepSeek не повернув перевіреної рекомендації домів. Ручний вибір доступний.'));
    output.append(section);return;
  }
  section.append(node('p',a.subject+' · '+a.matter),node('p',a.rationale));

  if(a.historical_role_context?.scope==='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY'){
    const roles=node('section',undefined,'doctrine-recommendation');
    roles.append(node('h4','Ручна структура символічних ролей'));
    const table=node('table');const head=node('tr');
    for(const text of ['Роль','Відносний дім','Радикальний дім'])head.append(node('th',text));
    const thead=node('thead');thead.append(head);table.append(thead);
    const tbody=node('tbody');
    for(const c of [...(a.candidates||[]),...(a.supporting||[])].sort((x,y)=>x.relative_house-y.relative_house)){
      if(!Number.isInteger(c.relative_house)||!Number.isInteger(c.radical_house))continue;
      const tr=node('tr');
      for(const value of [c.meaning,'H'+c.relative_house,'H'+c.radical_house])tr.append(node('td',value));
      tbody.append(tr);
    }
    table.append(tbody);roles.append(table);
    roles.append(node('p','Ліллі та Фроулі: історична класифікація. Для MODERN_10 правило не сертифіковано. Підтвердіть усю історичну структуру в окремій формі.','hint'));
    roles.append(node('p','Ефективність, безпечність та результат кардіологічного лікування визначаються клінічно, а не за картою.','hint'));
    const manual=node('button','Відкрити ручний вибір одного дому','secondary-action');manual.type='button';
    const historicalSequence=houseAssistantRequestSequence,historicalQuestion=byId('question').value.trim();
    manual.addEventListener('click',()=>openHistoricalManualHouseV2(rec,historicalSequence,historicalQuestion));
    roles.append(manual);section.append(roles);
    manual.remove();
    renderHistoricalMedicalEntryV3(rec,section,a);output.append(section);return;
  }

  if(a.status==='NEEDS_CLARIFICATION'){
    section.append(node('p',a.clarification));output.append(section);return;
  }
  if(a.status!=='PROPOSED'||!Array.isArray(a.candidates))return;
  const houseOk=h=>Number.isInteger(h)&&h>=1&&h<=12;
  const base=a.subject_base_house;
  if(!houseOk(base))return;
  const seq=houseAssistantRequestSequence;
  const question=byId('question').value.trim();
  for(const c of a.candidates){
    if(!houseOk(c.relative_house)||!houseOk(c.radical_house)||!['PRIMARY','ALTERNATIVE'].includes(c.role))continue;
    const block=node('div',undefined,'doctrine-recommendation');
    block.append(node('h4',(c.role==='PRIMARY'?'Основний варіант':'Альтернатива')+' · H'+c.radical_house+(base!==1?' ('+c.relative_house+'-й від H'+base+')':'')),
      node('p',c.meaning),node('p',c.reason));
    const b=node('button','Підтвердити H'+c.radical_house+' вручну','secondary-action');b.type='button';
    b.disabled=houseAssistantStale||houseClarificationBusy;
    b.addEventListener('click',()=>{
      if(houseAssistantStale||houseClarificationBusy||seq!==houseAssistantRequestSequence||question!==byId('question').value.trim()||houseAssistantRecommendation!==rec)return;
      const mode=base===1?'RADICAL':'TURNED';
      const radio=document.querySelector('[name="house-mode"][value="'+mode+'"]');
      const fields=mode==='RADICAL'?[[byId('radical-house'),c.radical_house]]:[[byId('reference-house'),base],[byId('turned-house'),c.relative_house]];
      if(!radio||fields.some(([e,v])=>!e||(e.tagName==='SELECT'&&!Array.from(e.options||[]).some(o=>o.value===String(v)))))return;
      const mmr=byId('mmr-enabled-v1');if(mmr?.checked){mmr.checked=false;mmr.dispatchEvent(new Event('change',{bubbles:true}));}
      radio.checked=true;radio.dispatchEvent(new Event('change',{bubbles:true}));
      for(const [e,v] of fields){e.value=String(v);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}
      // Use exactly the existing manual path; no signed AI selection.
      houseSelectionSource='MANUAL';houseAssistantRecommendation=null;houseAssistantStale=true;acceptedMultiRoleHouseBinding=null;
      byId('house-assistant-apply').disabled=true;
      for(const button of section.querySelectorAll('button'))button.disabled=true;
      byId('house-advanced').open=true;
      showHouseAssistantStatus('Вручну підтверджено H'+c.radical_house+'. Додаткові доми не застосовано автоматично.');
      if(typeof horarHouseButtonStatusV1==='function')horarHouseButtonStatusV1('Ручний вибір: H'+c.radical_house+'.');
    });
    block.append(b);section.append(block);
  }
  if(a.supporting?.length&&a.historical_role_context?.scope!=='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY'){
    section.append(node('h4','Додаткові тематичні доми · не автоматичні сигніфікатори'));
    for(const c of a.supporting)if(houseOk(c.radical_house))section.append(node('p','H'+c.radical_house+' — '+c.meaning+'. '+c.reason));
  }
  output.append(section);
}

// HORAR_BENEFIT_HARM_MOMENT_V1
function horarArchivedMomentV1(){
  const a=globalThis.__horarFixedV7?.owner?.analysis;
  const e=a?.event;
  return e?.local_datetime&&e?.timezone?{...e,datetime:e.local_datetime}:null;
}
function horarMomentResultV1(result){
  const a=result?.analysis,e=a?.event;
  if(!e?.local_datetime||!e?.utc_datetime)return;
  const p=a.semantic_metadata?.chart_moment_v1;
  const host=byId('result');
  if(!host)return;
  host.querySelector('#horar-accepted-moment-v1')?.remove();
  const box=node('section',undefined,'neutral-note');box.id='horar-accepted-moment-v1';
  const labels={AUTO_SERVER_REQUEST:'Автоматично: момент прийняття запиту сервером',LOCKED:'Зафіксований оператором момент',RETAINED_QUESTION:'Повтор того самого зафіксованого моменту',MANUAL:'Ручний момент'};
  box.append(node('p','Зафіксований момент карти: '+e.local_datetime+' · '+e.timezone),
    node('p','UTC: '+e.utc_datetime+' · JD '+a.chart?.jd_ut),
    node('p','Джерело: '+(p?labels[p.ui_selection]||p.chart_time_source:'Старий архів: джерело часу не записано')));
  host.prepend(box);
}
function horarRetainAuthoritativeMomentV1(result,submittedQuestion){
  const e=result?.analysis?.event;
  if(submittedQuestion!==null&&submittedQuestion===currentQuestion()&&e?.local_datetime){
    questionChart={datetime:e.local_datetime,timezone:e.timezone,latitude:e.latitude,longitude:e.longitude,location_name:e.location_name};
    questionChartKey=submittedQuestion;
  }
  paintChartClock();
}
function horarResetEditedTimeV1(){
  if(sharedChart||timeSource()!=='MANUAL')return;
  clearQuestionChart();
  if(typeof horarForgetHash==='function'&&horarArchivedMomentV1())horarForgetHash();
  paintChartClock();
}
for(const id of ['event-date','event-time','understood-at','occurrence']){
  byId(id)?.addEventListener('input',horarResetEditedTimeV1);
  byId(id)?.addEventListener('change',horarResetEditedTimeV1);
}


// HORAR_MANUAL_MULTI_ROLE_V1
const mmrCatalogueV1=[{"code": "OWN_RESOURCES", "label": "Власні ресурси", "house": 2, "event": "RECEIVE"}, {"code": "COMMUNICATION", "label": "Повідомлення / комунікація", "house": 3, "event": "OCCUR"}, {"code": "LOCAL_JOURNEY", "label": "Місцева поїздка", "house": 3, "event": "OCCUR"}, {"code": "SIBLING", "label": "Брат / сестра", "house": 3, "event": null}, {"code": "HOME_LAND", "label": "Житло / земля", "house": 4, "event": "ACQUIRE"}, {"code":"RELOCATION_DESTINATION","label":"Нове житло при переїзді","house":7,"event":null}, {"code": "CHILD", "label": "Дитина (не вагітність чи пологи)", "house": 5, "event": null}, {"code": "CREATIVE_ACTIVITY", "label": "Творчий проєкт", "house": 5, "event": null}, {"code": "SERVICE", "label": "Робота / послуга", "house": 6, "event": null}, {"code": "PARTNER", "label": "Партнер", "house": 7, "event": null}, {"code": "HIGHER_EDUCATION", "label": "Вища освіта", "house": 9, "event": "BEGIN"}, {"code": "FOREIGN_STUDY", "label": "Навчання за кордоном", "house": 9, "event": "BEGIN"}, {"code": "LONG_JOURNEY", "label": "Далека поїздка", "house": 9, "event": "OCCUR"}, {"code": "RELIGION", "label": "Релігія", "house": 9, "event": null}, {"code": "CAREER_OFFICE", "label": "Кар'єра / посада", "house": 10, "event": "BEGIN"}];
const mmrOwnersV1={"ROOT": ["Суб'єкт питання", 1, null, null], "CHILD": ["Дитина суб'єкта", 5, "CHILD", "HAS_CHILD"], "SPOUSE": ["Партнер суб'єкта", 7, "PARTNER", "HAS_SPOUSE"], "EMPLOYEE": ["Працівник суб'єкта", 6, "SERVICE", "HAS_EMPLOYEE"]};
let mmrStateV1=null;
let mmrConfirmedV1=null;
function mmrIdentityV1(){
  const p=subjectPerspective();
  let mode=selectedSubjectMode();
  if(mode==='QUERENT')mode='SELF';
  if(mode==='OTHER'&&p?.subject_name)mode='OTHER_PERSON';
  return {question:byId('question').value.trim(),subject_mode:mode,
    perspective:byId('questioner-perspective').value,base:mode==='SELF'?1:p?.subject_base_house??null,
    form:JSON.stringify(p)};
}
function mmrActiveV1(){return Boolean(byId('mmr-enabled-v1')?.checked);}
function mmrStatusV1(t){const e=byId('mmr-status-v1');if(e)e.textContent=t;}
function mmrInvalidateV1(){
  mmrConfirmedV1=null;
  if(mmrActiveV1())mmrStatusV1('Структуру змінено. Підтвердьте ролі перед розрахунком.');
}
function mmrSelectV1(options,value,aria){
  const e=node('select');e.setAttribute('aria-label',aria);
  for(const [v,label] of options){const o=node('option',label);o.value=v;e.append(o);}
  e.value=String(value);return e;
}
function mmrInputV1(value,aria){
  const e=node('input');e.type='text';e.value=value;e.maxLength=180;e.setAttribute('aria-label',aria);return e;
}
function mmrTurnV1(a,b){return (a+b-2)%12+1;}
function mmrCurrentV1(){
  if(!mmrActiveV1()||!mmrConfirmedV1)return null;
  const id=mmrIdentityV1();
  if(JSON.stringify(id)!==mmrConfirmedV1.identity||houseSelectionSource!=='MANUAL'||
      houseAssistantRecommendation!==null||acceptedMultiRoleHouseBinding!==null||
      document.querySelector('[name="house-mode"]:checked')?.value!=='RADICAL'||
      Number(byId('radical-house').value)!==mmrConfirmedV1.anchor)return null;
  return mmrConfirmedV1;
}
function mmrDefaultRowV1(i){
  const t=mmrCatalogueV1.find(x=>x.code===(i===0?'HOME_LAND':'OWN_RESOURCES'))||mmrCatalogueV1[0];
  return {label:'',topic:t.code,relative_house:t.house,owner:'ROOT',owner_label:'',event_kind:t.event||'OCCUR'};
}
function mmrRenderRowsV1(){
  const list=byId('mmr-rows-v1');list.replaceChildren();
  const intent=mmrStateV1.intent;
  const available=mmrCatalogueV1.filter(x=>intent!=='EVENT'||x.event);
  mmrStateV1.rows.forEach((r,i)=>{
    const row=node('fieldset',undefined,'doctrine-recommendation');
    row.append(node('legend','Роль '+(i+1)+(intent==='BENEFIT_HARM'?(i===0?' — джерело':' — предмет впливу'):'')));
    const label=mmrInputV1(r.label,'Назва ролі '+(i+1));
    label.placeholder='Наприклад, квартира';
    const owner=mmrSelectV1(Object.entries(mmrOwnersV1).map(([k,v])=>[k,v[0]]),r.owner,'Власник ролі '+(i+1));
    const ownerLabel=mmrInputV1(r.owner_label,'Ім’я власника ролі '+(i+1));ownerLabel.hidden=r.owner==='ROOT';
    const topic=mmrSelectV1([['','Виберіть підтримувану тему'],...available.map(t=>[t.code,t.label+' (H'+t.house+')'])],available.some(t=>t.code===r.topic)?r.topic:'','Тема ролі '+(i+1));
    const rel=mmrSelectV1(Array.from({length:12},(_,j)=>[String(j+1),'H'+(j+1)]),r.relative_house,'Відносний дім ролі '+(i+1));
    const ev=mmrSelectV1([['OCCUR','Відбутися'],['BEGIN','Почати'],['COMPLETE','Завершити'],['RESUME','Відновити'],['ACQUIRE','Придбати'],['RECEIVE','Отримати']],r.event_kind,'Подія ролі '+(i+1));
    ev.hidden=intent!=='EVENT';
    const radical=node('p','', 'hint');
    function preview(){
      const b=mmrIdentityV1().base;const base=Number.isInteger(b)?mmrTurnV1(b,mmrOwnersV1[r.owner][1]):null;
      radical.textContent=base?'Власник H'+base+' → відносний H'+r.relative_house+' → радикальний H'+mmrTurnV1(base,r.relative_house):'Спочатку підтвердьте базовий дім суб’єкта.';
    }
    preview();
    label.addEventListener('input',()=>{r.label=label.value;mmrInvalidateV1();});
    owner.addEventListener('change',()=>{r.owner=owner.value;if(r.owner==='ROOT'){r.owner_label='';ownerLabel.value='';}ownerLabel.hidden=r.owner==='ROOT';preview();mmrInvalidateV1();});
    ownerLabel.addEventListener('input',()=>{r.owner_label=ownerLabel.value;mmrInvalidateV1();});
    topic.addEventListener('change',()=>{const t=available.find(x=>x.code===topic.value);if(!t)return;r.topic=t.code;r.relative_house=t.house;r.event_kind=t.event||'OCCUR';rel.value=String(t.house);ev.value=r.event_kind;preview();mmrInvalidateV1();});
    rel.addEventListener('change',()=>{r.relative_house=Number(rel.value);preview();mmrInvalidateV1();});
    ev.addEventListener('change',()=>{r.event_kind=ev.value;mmrInvalidateV1();});
    const remove=node('button','Видалити роль','secondary-action');remove.type='button';remove.disabled=mmrStateV1.rows.length<=2;
    remove.addEventListener('click',()=>{mmrStateV1.rows.splice(i,1);mmrRenderRowsV1();mmrInvalidateV1();});
    const up=node('button','↑ Вище','secondary-action');up.type='button';up.disabled=i===0;
    up.addEventListener('click',()=>{[mmrStateV1.rows[i-1],mmrStateV1.rows[i]]=[mmrStateV1.rows[i],mmrStateV1.rows[i-1]];mmrRenderRowsV1();mmrInvalidateV1();});
    row.append(label,owner,ownerLabel,topic,rel,ev,radical,up,remove);list.append(row);
  });
  byId('mmr-add-v1').disabled=mmrStateV1.rows.length>=6;
}
function mmrConfirmV1(){
  try{
    const id=mmrIdentityV1();
    if(!id.question||!['SELF','OTHER_PERSON'].includes(id.subject_mode)||!['CLIENT_IS_QUERENT','ASTROLOGER_IS_QUERENT'].includes(id.perspective)||!Number.isInteger(id.base)||id.base<1||id.base>12)throw new Error('Визначте питання, кверента та базовий дім суб’єкта.');
    const form=JSON.parse(id.form);
    if(id.subject_mode==='OTHER_PERSON'&&(!form?.accepted||!form?.subject_name))throw new Error('Підтвердьте особу та базовий дім.');
    const s=mmrStateV1;
    const hint=houseAssistantRecommendation?.semantic_graph?.graph?.matter_code;
    if(/^(MEDICAL_|HEALTH_|ILLNESS|PREGNANCY|CHILDBIRTH|SURGERY|HOSPITAL|DEATH)/.test(hint||'')||/лікуван|вагітн|завагіт|хвороб|одуж|помер|смерт|діагноз|операці|лечени|беремен|treatment|pregnan|diagnos|surgery/i.test(id.question))throw new Error('Медичні та інші захищені питання залишаються в окремому описовому режимі.');
    if((s.logic==='DEPENDENCY'||s.intent==='BENEFIT_HARM')&&s.rows.length!==2)throw new Error('Для цієї логіки потрібно рівно дві ролі.');
    const labels=new Set();
    const rows=s.rows.map(r=>{
      const t=mmrCatalogueV1.find(x=>x.code===r.topic);
      const label=r.label.trim(),owner_label=r.owner_label.trim();
      if(!label||labels.has(label.toLowerCase()))throw new Error('Заповніть різні назви всіх ролей.');
      labels.add(label.toLowerCase());
      if(!t||r.relative_house!==t.house)throw new Error('Тема та відносний дім не збігаються. Виправте роль: '+label);
      if(r.owner!=='ROOT'&&!owner_label)throw new Error('Вкажіть ім’я власника: '+label);
      if(s.intent==='EVENT'&&!t.event)throw new Error('Для цієї теми немає підтримуваного типу події.');
      return {label,topic:r.topic,relative_house:r.relative_house,owner:r.owner,owner_label:r.owner==='ROOT'?'':owner_label,event_kind:s.intent==='EVENT'?r.event_kind:'STATE'};
    });
    const first=rows[0],anchor=mmrTurnV1(mmrTurnV1(id.base,mmrOwnersV1[first.owner][1]),first.relative_house);
    const radio=document.querySelector('[name="house-mode"][value="RADICAL"]');
    if(!radio||!Array.from(byId('radical-house').options).some(o=>o.value===String(anchor)))throw new Error('Ручні елементи керування недоступні.');
    radio.checked=true;radio.dispatchEvent(new Event('change',{bubbles:true}));
    byId('radical-house').value=String(anchor);byId('radical-house').dispatchEvent(new Event('change',{bubbles:true}));
    houseSelectionSource='MANUAL';houseAssistantRecommendation=null;houseAssistantStale=true;acceptedMultiRoleHouseBinding=null;
    byId('house-assistant-apply').disabled=true;
    mmrConfirmedV1={identity:JSON.stringify(mmrIdentityV1()),anchor,form:{version:'HORAR_MANUAL_MULTI_ROLE_V1',confirmed:true,question:id.question,root_house:id.base,intent:s.intent,logic:s.intent==='EVENT'?s.logic:'INDEPENDENT',axis:s.intent==='COMPARISON'?s.axis:null,criterion:s.criterion.trim()||'Умови',rows}};
    mmrStatusV1('Підтверджено '+rows.length+' ролей. H'+anchor+' — лише транспортний дім карти. Запустіть звичайний розрахунок.');
  }catch(e){mmrConfirmedV1=null;mmrStatusV1(e.message);}
}
function mountManualMultiRoleV1(){
  if(byId('mmr-panel-v1'))return;
  const native=byId('house-advanced');if(!native)return;
  mmrStateV1={intent:'STATE',logic:'INDEPENDENT',axis:'GEOMETRIC_POSITION',criterion:'Умови',rows:[mmrDefaultRowV1(0),mmrDefaultRowV1(1)]};
  const panel=node('section',undefined,'doctrine-recommendation');panel.id='mmr-panel-v1';
  panel.append(node('h3','Ручна багаторольова конфігурація'));
  const check=node('input');check.type='checkbox';check.id='mmr-enabled-v1';
  const l=node('label');l.append(check,document.createTextNode(' Використовувати кілька ролей на одній карті'));panel.append(l);
  const controls=node('div');controls.id='mmr-controls-v1';controls.hidden=true;
  controls.append(node('p','Від 2 до 6 явно визначених предметів. Логіка та доми перевіряються на сервері. Медичні питання не підтримуються цією формою.','hint'));
  const intent=mmrSelectV1([['STATE','Стан'],['QUALITY','Якість'],['ADVISABILITY','Доцільність'],['EVENT','Події'],['BENEFIT_HARM','Символічний вплив'],['COMPARISON','Порівняння']],'STATE','Тип питання');
  const logic=mmrSelectV1([['INDEPENDENT','Незалежні'],['ALL','Усі події'],['ANY','Хоча б одна'],['SEQUENCE','Послідовність згори вниз'],['DEPENDENCY','Друга залежить від першої']],'INDEPENDENT','Логіка подій');
  const axis=mmrSelectV1([['GEOMETRIC_POSITION','Положення'],['MOTION','Рух'],['ESSENTIAL_CONDITION','Есенціальний стан'],['OWNER_RECEPTION','Рецепція власника'],['GENERAL_CONDITION','Загальний стан']],'GEOMETRIC_POSITION','Критерій порівняння');
  const criterion=mmrInputV1('Умови','Опис критерію');logic.hidden=true;axis.hidden=true;
  const il=node('label','Тип питання ');il.append(intent);
  const ll=node('label','Логіка ');ll.append(logic);ll.hidden=true;
  const al=node('label','Критерій порівняння ');al.append(axis);al.hidden=true;
  controls.append(il,ll,al,criterion);
  intent.addEventListener('change',()=>{
    mmrStateV1.intent=intent.value;logic.hidden=ll.hidden=intent.value!=='EVENT';axis.hidden=al.hidden=intent.value!=='COMPARISON';
    mmrStateV1.logic='INDEPENDENT';logic.value='INDEPENDENT';
    if(intent.value==='EVENT')for(const r of mmrStateV1.rows){const t=mmrCatalogueV1.find(x=>x.code===r.topic&&x.event);if(t)r.event_kind=t.event;}
    mmrRenderRowsV1();mmrInvalidateV1();
  });
  logic.addEventListener('change',()=>{mmrStateV1.logic=logic.value;mmrInvalidateV1();});
  axis.addEventListener('change',()=>{mmrStateV1.axis=axis.value;mmrInvalidateV1();});
  criterion.addEventListener('input',()=>{mmrStateV1.criterion=criterion.value;mmrInvalidateV1();});
  const rows=node('div');rows.id='mmr-rows-v1';controls.append(rows);
  const add=node('button','Додати роль','secondary-action');add.type='button';add.id='mmr-add-v1';
  add.addEventListener('click',()=>{if(mmrStateV1.rows.length<6){mmrStateV1.rows.push(mmrDefaultRowV1(mmrStateV1.rows.length));mmrRenderRowsV1();mmrInvalidateV1();}});
  const confirm=node('button','Підтвердити всю структуру ролей','secondary-action');confirm.type='button';confirm.addEventListener('click',mmrConfirmV1);
  const status=node('p','','hint');status.id='mmr-status-v1';status.setAttribute('aria-live','polite');
  controls.append(add,confirm,status);panel.append(controls);native.insertAdjacentElement('afterend',panel);

  // HORAR_CAREER_LOCATION_SCOPE_V81
  // Use the existing manual role validator, not a second house selector.
  const careerPreset=node('button','Підтвердити: професія → дохід (H10 + H2)','secondary-action');
  careerPreset.type='button';careerPreset.id='career-preset-v86-r2';careerPreset.hidden=true;careerPreset.disabled=true;
  careerPreset.title='Дохід залежить від професійної реалізації. Це не оцінка частки або розміру зарплати.';
  careerPreset.addEventListener('click',()=>{
    if(!careerPresetAllowedV86R2(houseAssistantRecommendation))return;
    const career=mmrCatalogueV1.find(x=>x.code==='CAREER_OFFICE'&&x.house===10&&x.event==='BEGIN');
    const money=mmrCatalogueV1.find(x=>x.code==='OWN_RESOURCES'&&x.house===2&&x.event==='RECEIVE');
    if(!career||!money){mmrStatusV1('Не знайдено підтримуваних ролей професії та доходу.');return;}
    check.checked=true;check.dispatchEvent(new Event('change',{bubbles:true}));
    intent.value='EVENT';intent.dispatchEvent(new Event('change',{bubbles:true}));
    logic.value='DEPENDENCY';logic.dispatchEvent(new Event('change',{bubbles:true}));
    criterion.value='Професійна реалізація та залежний від неї фінансовий результат';
    criterion.dispatchEvent(new Event('input',{bubbles:true}));
    mmrStateV1.rows=[
      {label:'Становлення професії',topic:career.code,relative_house:10,owner:'ROOT',owner_label:'',event_kind:career.event},
      {label:'Дохід від професійної діяльності',topic:money.code,relative_house:2,owner:'ROOT',owner_label:'',event_kind:money.event}
    ];
    mmrRenderRowsV1();mmrInvalidateV1();mmrConfirmV1();
    if(mmrCurrentV1())mmrStatusV1('Підтверджено: професія → дохід. Перевіряються обидві ролі й залежність; розмір і частка фактичного доходу не встановлюються.');
  });
  panel.insertBefore(careerPreset,controls);
  const movePreset=node('button','Переїзд: порівняти теперішнє H4 і нове житло H7','secondary-action');
  movePreset.type='button';movePreset.id='relocation-preset-v1';
  movePreset.addEventListener('click',()=>{
    if(mmrIdentityV1().subject_mode!=='SELF'){mmrStatusV1('Для власного переїзду оберіть «Про того, хто поставив питання».');return;}
    check.checked=true;check.dispatchEvent(new Event('change',{bubbles:true}));
    intent.value='COMPARISON';intent.dispatchEvent(new Event('change',{bubbles:true}));
    axis.value='GENERAL_CONDITION';axis.dispatchEvent(new Event('change',{bubbles:true}));
    criterion.value='Символічне зіставлення умов теперішнього та нового житла';
    criterion.dispatchEvent(new Event('input',{bubbles:true}));
    mmrStateV1.rows=[
      {label:'Теперішнє житло',topic:'HOME_LAND',relative_house:4,owner:'ROOT',owner_label:'',event_kind:'STATE'},
      {label:'Нове житло',topic:'RELOCATION_DESTINATION',relative_house:7,owner:'ROOT',owner_label:'',event_kind:'STATE'}
    ];
    mmrRenderRowsV1();mmrInvalidateV1();
    mmrStatusV1('Перевірте H4/H7 і підтвердьте всю структуру ролей. Питання не змінено.');
  });
  panel.insertBefore(movePreset,controls);
  byId('question').addEventListener('input',()=>{careerPreset.hidden=true;careerPreset.disabled=true;});
  refreshCareerPresetV86R2();

  check.addEventListener('change',()=>{controls.hidden=!check.checked;mmrInvalidateV1();if(!check.checked){byId('radical-house').value='';byId('radical-house').dispatchEvent(new Event('change',{bubbles:true}));}});
  panel.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT'&&e.target.type==='text')e.preventDefault();});
  document.addEventListener('input',e=>{if(!panel.contains(e.target)&&e.target.matches?.('#question,#client-name,#querent-name,#subject-name,#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]'))mmrInvalidateV1();});
  document.addEventListener('change',e=>{if(!panel.contains(e.target)&&e.target.matches?.('#radical-house,#reference-house,#turned-house,[name="house-mode"],#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]'))mmrInvalidateV1();});
  mmrRenderRowsV1();
}
function manualMultiRoleOptionsV1(path,options){
  options=historicalMedicalOptionsV3(path,options);
  if(!mmrActiveV1()||!['/api/horary/cases/calculate','/api/horary/analyze'].includes(path)||String(options?.method||'GET').toUpperCase()!=='POST')return options;
  const confirmed=mmrCurrentV1();
  if(!confirmed)throw new Error('Ручний граф застарів або не підтверджений.');
  const body=JSON.parse(options.body),id=mmrIdentityV1();
  if(body.question.trim()!==id.question||body.house?.mode!=='RADICAL'||body.house.radical_house!==confirmed.anchor)throw new Error('Ручний граф не відповідає запиту.');
  const md={...(body.semantic_metadata||{})};
  delete md.house_assistant;delete md.open_house_operator_confirmed;
  md.manual_multi_role_v1={...confirmed.form,question:body.question};
  md.subject_mode=id.subject_mode;md.questioner_perspective=id.perspective;md.subject_perspective=JSON.parse(id.form);
  body.subject_mode=id.subject_mode;body.questioner_perspective=id.perspective;body.subject_perspective=JSON.parse(id.form);
  body.semantic_metadata=md;body.house_selection_source='MANUAL';body.house_assistant_version=null;body.house_recommendation_hash=null;
  body.subject_entity_v2=null;delete body.subject_entity_v2_1;body.proposition_type=null;
  body.timing_requested=false;body.natural_scale_decision=null;body.lilly_timing_inputs=[];body.frawley_timing_inputs=[];
  return {...options,body:JSON.stringify(body)};
}
mountManualMultiRoleV1();


// HORAR_MANUAL_MULTI_ROLE_ENTRY_V2
function mmrRestrictedRecommendationV2(rec){
  const code=rec?.semantic_graph?.graph?.matter_code||rec?.matter_role||'';
  return rec?.modern_house_recommendation?.expert_advisory?.historical_role_context?.scope==='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY'||
    /^(MEDICAL_|HEALTH_|ILLNESS|PREGNANCY|CHILDBIRTH|SURGERY|HOSPITAL|DEATH)/i.test(code)||
    /лікуван|вагітн|завагіт|хвороб|одуж|помер|смерт|діагноз|операці|лечени|беремен|treatment|pregnan|diagnos|surgery/i.test(byId('question').value);
}
function mmrPrefillV2(rec,id){
  const choices=(rec?.alternatives||[]).filter(x=>x.proposal_origin==='V78_COMPLEX_ROLE_GRAPH'&&x.complex_role_graph);
  if(choices.length!==1)return null;
  const p=choices[0].complex_role_graph;
  const g=rec.semantic_graph?.graph;
  if(!g||rec.semantic_graph.source_question!==byId('question').value||p.root_house!==id.base||
     !['STATE','QUALITY','ADVISABILITY','EVENT','BENEFIT_HARM','COMPARISON'].includes(p.intent)||
     !['INDEPENDENT','ALL','ANY','SEQUENCE','DEPENDENCY'].includes(p.logic)||
     !Array.isArray(p.branches)||p.branches.length<2||p.branches.length>6)return null;
  if(p.logic!=='INDEPENDENT'&&p.intent!=='EVENT')return null;
  if(p.logic==='DEPENDENCY'&&p.branches.length!==2)return null;
  if(p.intent==='COMPARISON'&&!['ESSENTIAL_CONDITION','GEOMETRIC_POSITION','MOTION','OWNER_RECEPTION','GENERAL_CONDITION'].includes(p.axis))return null;
  let order=p.branches.map(b=>b.id);
  if(['SEQUENCE','DEPENDENCY'].includes(p.logic)){
    if(!Array.isArray(p.order)||p.order.length!==order.length||new Set(p.order).size!==order.length||!p.order.every(x=>order.includes(x)))return null;
    order=p.order;
  }
  if(p.intent==='BENEFIT_HARM'){
    if(order.length!==2||!p.direction||p.direction.source_id===p.direction.affected_id||!order.includes(p.direction.source_id)||!order.includes(p.direction.affected_id))return null;
    order=[p.direction.source_id,p.direction.affected_id];
  }
  const rows=[];
  for(const key of order){
    const b=p.branches.find(x=>x.id===key);
    const t=mmrCatalogueV1.find(x=>x.code===b.topic);
    if(!t||typeof b.label!=='string'||!b.label.trim()||b.label.length>180||
      b.intent!==(p.intent==='COMPARISON'?'QUALITY':p.intent))return null;
    if(p.intent==='EVENT'&&(!t.event||!['OCCUR','BEGIN','COMPLETE','RESUME','ACQUIRE','RECEIVE'].includes(b.event_kind)))return null;
    let owner='ROOT',owner_label='';
    if(b.owner_id!==p.root_id){
      const rel=(g.relations||[]).filter(x=>x.source_id===p.root_id&&x.target_id===b.owner_id);
      const entity=(g.entities||[]).find(x=>x.entity_id===b.owner_id);
      if(rel.length!==1||!entity||entity.kind!=='PERSON'||entity.role!=='RELATED_OWNER'||!entity.label?.trim())return null;
      const match=Object.entries(mmrOwnersV1).find(([k,v])=>k!=='ROOT'&&v[3]===rel[0].relation);
      if(!match)return null;
      owner=match[0];owner_label=entity.label;
    }
    const base=mmrTurnV1(id.base,mmrOwnersV1[owner][1]);
    if(base!==b.subject_house||mmrTurnV1(base,t.house)!==b.matter_house)return null;
    rows.push({label:b.label,topic:t.code,relative_house:t.house,owner,owner_label,event_kind:p.intent==='EVENT'?b.event_kind:'STATE'});
  }
  if(new Set(rows.map(r=>r.label.trim().toLowerCase())).size!==rows.length)return null;
  return {intent:p.intent,logic:p.logic,axis:p.axis||'GEOMETRIC_POSITION',criterion:typeof p.criterion==='string'?p.criterion.slice(0,180):'Умови',rows};
}
function mmrOpenFromRecommendationV2(rec,expectedSequence,expectedQuestion){
  if(houseAssistantStale||houseClarificationBusy||houseAssistantRecommendation!==rec||
     houseAssistantRequestSequence!==expectedSequence||byId('question').value.trim()!==expectedQuestion)return false;
  if(mmrRestrictedRecommendationV2(rec))return false;
  mountManualMultiRoleV1();
  const panel=byId('mmr-panel-v1'),check=byId('mmr-enabled-v1');
  if(!panel||!check)return false;
  const proposal=mmrPrefillV2(rec,mmrIdentityV1());
  const hasGraph=(rec.alternatives||[]).some(x=>x.proposal_origin==='V78_COMPLEX_ROLE_GRAPH');
  check.checked=true;check.dispatchEvent(new Event('change',{bubbles:true}));
  // Do not guess simultaneous roles from mutually exclusive AI house alternatives.
  // Unsupported graphs are not partially imported.
  if(proposal){
    const intent=panel.querySelector('[aria-label="Тип питання"]');
    intent.value=proposal.intent;intent.dispatchEvent(new Event('change',{bubbles:true}));
    mmrStateV1=proposal;
    for(const [aria,value] of [['Логіка подій',proposal.logic],['Критерій порівняння',proposal.axis],['Опис критерію',proposal.criterion]]){
      const e=panel.querySelector('[aria-label="'+aria+'"]');if(e)e.value=value;
    }
    mmrRenderRowsV1();mmrInvalidateV1();
    mmrStatusV1('Перенесено '+proposal.rows.length+' ролей з графа V78. Перевірте і підтвердьте всю структуру.');
  }else{
    // Reset explicitly when entering from a new recommendation; defaults
    // are empty labels and cannot be submitted without operator input.
    const intent=panel.querySelector('[aria-label="Тип питання"]');
    intent.value='STATE';intent.dispatchEvent(new Event('change',{bubbles:true}));
    mmrStateV1={intent:'STATE',logic:'INDEPENDENT',axis:'GEOMETRIC_POSITION',criterion:'Умови',rows:[mmrDefaultRowV1(0),mmrDefaultRowV1(1)]};
    for(const [aria,value] of [['Логіка подій','INDEPENDENT'],['Критерій порівняння','GEOMETRIC_POSITION'],['Опис критерію','Умови']]){
      const e=panel.querySelector('[aria-label="'+aria+'"]');if(e)e.value=value;
    }
    mmrRenderRowsV1();mmrInvalidateV1();
    mmrStatusV1(hasGraph?'Граф містить ролі, які форма V1 не підтримує. Нічого не перенесено; визначте ролі вручну.':'Введіть незалежні ролі вручну. Альтернативні рекомендації AI не є одночасними ролями.');
  }
  byId('house-assistant-card').hidden=true;
  const native=byId('house-advanced');if(native)native.open=true;
  panel.scrollIntoView({block:'start'});panel.querySelector('[aria-label="Назва ролі 1"]')?.focus();
  return true;
}
function renderManualMultiRoleEntryV2(rec,output){
  refreshCareerPresetV86R2(rec);
  if(mmrRestrictedRecommendationV2(rec)){
    output.append(node('p',rec.modern_house_recommendation?.expert_advisory?.historical_role_context?.scope==='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY'?'Для цієї теми використовуйте окрему історичну форму. Вона зберігає всі підтверджені ролі без медичного судження.':'Для цієї теми багаторольова форма V1 не застосовується. Карта не визначає медичний результат.','hint'));
    return;
  }
  const seq=houseAssistantRequestSequence,q=byId('question').value.trim();
  const b=node('button','Відкрити ручну багаторольову форму','secondary-action');b.type='button';
  b.disabled=houseAssistantStale||houseClarificationBusy;
  b.addEventListener('click',()=>mmrOpenFromRecommendationV2(rec,seq,q));
  output.append(b);
}
function openHistoricalManualHouseV2(rec,seq,q){
  if(houseAssistantStale||houseClarificationBusy||houseAssistantRecommendation!==rec||
     houseAssistantRequestSequence!==seq||byId('question').value.trim()!==q)return false;
  const details=byId('house-advanced');if(!details)return false;
  const check=byId('mmr-enabled-v1');
  if(check?.checked){check.checked=false;check.dispatchEvent(new Event('change',{bubbles:true}));}
  details.open=true;byId('house-assistant-card').hidden=true;
  const mode=document.querySelector('[name="house-mode"]:checked')?.value;
  details.scrollIntoView({block:'start'});
  byId(mode==='TURNED'?'reference-house':'radical-house')?.focus();
  return true;
}


// HORAR_HISTORICAL_MEDICAL_ROLE_FORM_V3
const histRolesV3=[['PATIENT',1,'Пацієнт'],['ILLNESS',6,'Захворювання'],['PRACTITIONER',7,'Лікар'],['TREATMENT',10,'Лікування'],['HISTORICAL_END',4,'Завершення захворювання (Ліллі, довідково)']];
let histStateV3=null,histConfirmedV3=null;
function histActiveV3(){return histStateV3!==null;}
function histStatusV3(text){const e=byId('hist-status-v3');if(e)e.textContent=text;}
function histInvalidateV3(){histConfirmedV3=null;if(histActiveV3())histStatusV3('Підтвердження скасовано. Перевірте актуальне питання та ролі.');}
function histCloseV3(){
  histStateV3=null;histConfirmedV3=null;byId('hist-panel-v3')?.remove();
}
function histCurrentV3(){
  if(!histStateV3||!histConfirmedV3||houseSelectionSource!=='MANUAL'||houseAssistantRecommendation!==null||acceptedMultiRoleHouseBinding!==null||mmrActiveV1())return null;
  const id=mmrIdentityV1();if(JSON.stringify(id)!==histConfirmedV3.identity)return null;
  const mode=document.querySelector('[name="house-mode"]:checked')?.value;
  if(id.base===1){
    if(mode!=='RADICAL'||Number(byId('radical-house').value)!==10)return null;
  }else if(mode!=='TURNED'||Number(byId('reference-house').value)!==id.base||Number(byId('turned-house').value)!==10)return null;
  return histConfirmedV3;
}
function histOpenV3(rec,seq,q){
  if(houseAssistantStale||houseClarificationBusy||houseAssistantRecommendation!==rec||houseAssistantRequestSequence!==seq||byId('question').value.trim()!==q)return false;
  const a=rec.modern_house_recommendation?.expert_advisory;
  if(a?.historical_role_context?.scope!=='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY')return false;
  const id=mmrIdentityV1();
  if(!['SELF','OTHER_PERSON'].includes(id.subject_mode)||!Number.isInteger(id.base)||id.base!==a.subject_base_house)return false;
  const old=byId('mmr-enabled-v1');if(old?.checked){old.checked=false;old.dispatchEvent(new Event('change',{bubbles:true}));}
  histCloseV3();histStateV3={identity:JSON.stringify(id),roles:histRolesV3.map(([k,h,label])=>({id:k,relative_house:h,label,included:true}))};
  const panel=node('section',undefined,'doctrine-recommendation');panel.id='hist-panel-v3';
  panel.append(node('h3','Ручна повна структура історичних ролей'));
  panel.append(node('p','Історичні тематичні відповідності. Не оцінюють лікування, діагноз чи одужання. H4 — додатковий контекст; не прогноз.','hint'));
  const table=node('table');const head=node('tr');
  for(const label of ['Роль','Відносний дім','Радикальний дім'])head.append(node('th',label));
  const thead=node('thead');thead.append(head);table.append(thead);
  const tbody=node('tbody');
  histStateV3.roles.forEach(r=>{
    const row=node('tr'),role=node('td'),rel=node('td'),rad=node('td','H'+mmrTurnV1(id.base,r.relative_house));
    const label=node('label',r.label);
    if(r.id==='HISTORICAL_END'){
      const check=node('input');check.type='checkbox';check.checked=true;check.setAttribute('aria-label','Включити H4 як історичний контекст');
      check.addEventListener('change',()=>{r.included=check.checked;histInvalidateV3();});label.prepend(check);
    }
    role.append(label);
    const select=mmrSelectV1(Array.from({length:12},(_,i)=>[String(i+1),'H'+(i+1)]),r.relative_house,'Історичний дім '+r.id);
    select.addEventListener('change',()=>{r.relative_house=Number(select.value);rad.textContent='H'+mmrTurnV1(id.base,r.relative_house);histInvalidateV3();});
    rel.append(select);row.append(role,rel,rad);tbody.append(row);
  });
  table.append(tbody);panel.append(table);
  const confirm=node('button','Підтвердити всі історичні ролі','secondary-action');confirm.type='button';confirm.addEventListener('click',histConfirmV3);
  const cancel=node('button','Скасувати історичну структуру','secondary-action');cancel.type='button';
  cancel.addEventListener('click',()=>{histCloseV3();const mode=document.querySelector('[name="house-mode"]:checked')?.value;const field=byId(mode==='TURNED'?'turned-house':'radical-house');if(field){field.value='';field.dispatchEvent(new Event('change',{bubbles:true}));}});
  const status=node('p','Перевірте доми та підтвердьте всю структуру.','hint');status.id='hist-status-v3';status.setAttribute('aria-live','polite');
  panel.append(confirm,cancel,status);
  histCompactLayoutV4(panel,table,[confirm,cancel]);
  const anchor=byId('mmr-panel-v1')||byId('house-advanced');anchor.insertAdjacentElement('afterend',panel);
  byId('house-assistant-card').hidden=true;panel.scrollIntoView({block:'start'});confirm.focus();return true;
}
function histConfirmV3(){
  try{
    if(!histStateV3)throw new Error('Відкрийте історичну структуру.');
    const id=mmrIdentityV1();
    if(JSON.stringify(id)!==histStateV3.identity)throw new Error('Питання або суб’єкт змінено. Повторно відкрийте структуру з рекомендацій.');
    const rows=histStateV3.roles.filter(r=>r.included).map(r=>{
      const expected=histRolesV3.find(x=>x[0]===r.id);
      if(!expected||expected[1]!==r.relative_house)throw new Error('Дім ролі '+r.label+' не відповідає історичній схемі: H'+expected[1]+'.');
      return {id:r.id,relative_house:r.relative_house};
    });
    const mode=id.base===1?'RADICAL':'TURNED';
    const radio=document.querySelector('[name="house-mode"][value="'+mode+'"]');
    if(!radio)throw new Error('Ручні елементи керування недоступні.');
    radio.checked=true;radio.dispatchEvent(new Event('change',{bubbles:true}));
    for(const [field,value] of (mode==='RADICAL'?[['radical-house',10]]:[['reference-house',id.base],['turned-house',10]])){
      const e=byId(field);if(!e||!Array.from(e.options).some(o=>o.value===String(value)))throw new Error('Дім недоступний: '+field);
      e.value=String(value);e.dispatchEvent(new Event('change',{bubbles:true}));
    }
    houseSelectionSource='MANUAL';houseAssistantRecommendation=null;houseAssistantStale=true;acceptedMultiRoleHouseBinding=null;byId('house-assistant-apply').disabled=true;
    histConfirmedV3={identity:JSON.stringify(mmrIdentityV1()),form:{version:'HORAR_HISTORICAL_MEDICAL_ROLE_FORM_V3',scope:'HISTORICAL_DESCRIPTIVE_ONLY',confirmed:true,question:id.question,root_house:id.base,roles:rows}};
    histStatusV3('Підтверджено '+rows.length+' історичних ролей. Натисніть звичайну кнопку розрахунку карти. Медичне судження не формується.');
  }catch(e){histConfirmedV3=null;histStatusV3(e.message);}
}
function renderHistoricalMedicalEntryV3(rec,output,a){
  const seq=houseAssistantRequestSequence,q=byId('question').value.trim();
  const b=node('button','Відкрити повну ручну структуру історичних ролей','secondary-action');b.type='button';
  b.disabled=houseAssistantStale||houseClarificationBusy;
  b.addEventListener('click',()=>histOpenV3(rec,seq,q));output.append(b);
  output.append(node('p','Підтвердження H10 окремо більше не потрібне для цієї історичної структури. Вона не визначає клінічний ефект.','hint'));
}
function historicalMedicalOptionsV3(path,options){
  if(!histActiveV3()||!['/api/horary/cases/calculate','/api/horary/analyze'].includes(path)||String(options?.method||'GET').toUpperCase()!=='POST')return options;
  const confirmed=histCurrentV3();if(!confirmed)throw new Error('Історична структура не підтверджена або застаріла.');
  const body=JSON.parse(options.body),id=mmrIdentityV1();
  if(body.question.trim()!==id.question)throw new Error('Питання змінилося.');
  const md={...(body.semantic_metadata||{})};
  delete md.house_assistant;delete md.open_house_operator_confirmed;delete md.manual_multi_role_v1;
  md.historical_medical_role_form_v3={...confirmed.form,question:body.question};
  md.manual_semantic_advisory={question:body.question,subject_house:id.base,subject_mode:id.subject_mode,
    questioner_perspective:id.perspective,matter_code:'MEDICAL_TREATMENT',question_intent:'STATE',
    source:'WITHDRAWN_RECOMMENDATION_ADVISORY_ONLY'};
  md.semantic_status='HOUSE_DOCTRINE_UNRESOLVED';
  md.subject_mode=id.subject_mode;md.questioner_perspective=id.perspective;md.subject_perspective=JSON.parse(id.form);
  body.subject_mode=id.subject_mode;body.questioner_perspective=id.perspective;body.subject_perspective=JSON.parse(id.form);
  body.semantic_metadata=md;body.house_selection_source='MANUAL';body.house_assistant_version=null;body.house_recommendation_hash=null;
  body.subject_entity_v2=null;delete body.subject_entity_v2_1;body.proposition_type=null;body.timing_requested=false;
  body.natural_scale_decision=null;body.lilly_timing_inputs=[];body.frawley_timing_inputs=[];
  return {...options,body:JSON.stringify(body)};
}
document.addEventListener('input',e=>{if(histActiveV3()&&e.target.matches?.('#question,#client-name,#querent-name,#subject-name,#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]'))histInvalidateV3();});
document.addEventListener('change',e=>{
  if(!histActiveV3())return;
  if(e.target.matches?.('#mmr-enabled-v1')&&e.target.checked){histCloseV3();return;}
  if(e.target.matches?.('#radical-house,#reference-house,#turned-house,[name="house-mode"],#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]'))histInvalidateV3();
});


// HORAR_HISTORICAL_COMPACT_UI_V4
function histCompactLayoutV4(panel,table,buttons){
  // Scope all sizing to the historical-role editor. Do not change global
  // form controls, chart geometry, transport, or the result table.
  const apply=(el,styles)=>{for(const [k,v] of Object.entries(styles))el.style.setProperty(k,v,'important');};
  apply(panel,{'box-sizing':'border-box','width':'100%','max-width':'100%','min-width':'0','padding':'8px 0','overflow-wrap':'anywhere'});
  apply(table,{'box-sizing':'border-box','table-layout':'fixed','width':'100%','min-width':'0','max-width':'100%','border-collapse':'collapse','font-size':'11px'});
  const widths=['49%','27%','24%'];
  const labels=['Роль','Відн. дім','Рад. дім'];
  table.querySelectorAll('thead th').forEach((el,i)=>{
    el.textContent=labels[i];el.title=['Роль','Відносний дім','Радикальний дім'][i];
    apply(el,{'width':widths[i],'font-size':'10px','line-height':'1.2','padding':'5px 3px','white-space':'normal','overflow-wrap':'anywhere','text-align':i===0?'left':'center'});
  });
  table.querySelectorAll('tbody td').forEach((el,i)=>{
    apply(el,{'min-width':'0','padding':'5px 3px','vertical-align':'middle','white-space':'normal','overflow-wrap':'anywhere','text-align':i%3===0?'left':'center'});
  });
  table.querySelectorAll('label').forEach(el=>{
    apply(el,{'display':'block','min-width':'0','width':'auto','max-width':'100%','font-size':'11px','line-height':'1.25','margin':'0','white-space':'normal','overflow-wrap':'anywhere'});
  });
  table.querySelectorAll('input[type="checkbox"]').forEach(el=>{
    apply(el,{'display':'inline-block','width':'13px','height':'13px','min-width':'0','max-width':'100%','padding':'0','margin':'0 4px 0 0','vertical-align':'middle'});
  });
  table.querySelectorAll('select').forEach(el=>{
    apply(el,{'box-sizing':'border-box','display':'block','width':'100%','min-width':'0','max-width':'100%','font-size':'11px','line-height':'1.2','padding':'4px 2px','height':'29px','margin':'0'});
  });
  buttons.forEach(el=>{
    apply(el,{'box-sizing':'border-box','display':'block','width':'100%','min-width':'0','max-width':'100%','font-size':'12px','line-height':'1.3','padding':'7px 5px','margin':'6px 0 0','white-space':'normal','overflow-wrap':'anywhere','height':'auto'});
  });
  const title=panel.querySelector('h3');
  if(title)apply(title,{'font-size':'14px','line-height':'1.25','margin':'0 0 6px'});
  panel.querySelectorAll('p').forEach(el=>apply(el,{'font-size':'11px','line-height':'1.4','margin':'6px 0','white-space':'normal','overflow-wrap':'anywhere'}));
}

// HORAR_ARCHIVE_REPAIR_V2
function horarBindArchiveRepairV2(result){
  if(result?.primary_result?.model!=='MODERN_10'||result.primary_result.status!=='CALCULATION_ERROR')return;
  const target=byId('result'),hash=result.analysis_sha256;
  if(!hashPattern.test(hash||''))return;
  if(globalThis.__horarFixedV7?.owner?.hash!==hash||new URLSearchParams(location.search).get('analysis')!==hash||target.querySelector('[data-horar-archive-repair-v2]'))return;
  const old=target.querySelector('[data-horar-archive-expert-v2]');
  if(old)old.hidden=true;
  const wrap=node('div');wrap.className='neutral-note';wrap.dataset.horarArchiveRepairV2='1';
  const info=node('p','Цей збережений розрахунок має технічну помилку. Його можна відновити за початковими даними, не створюючи нового питання.');
  const button=node('button','Відновити карту та сформувати AI-трактування');button.type='button';
  const message=node('p','');
  wrap.append(info,button,message);target.prepend(wrap);
  const isCurrent=()=>wrap.isConnected&&globalThis.__horarFixedV7?.owner?.hash===hash&&new URLSearchParams(location.search).get('analysis')===hash;
  button.addEventListener('click',async()=>{
    if(!isCurrent()||busy||button.disabled)return;
    button.disabled=true;message.textContent='Відновлення за початковим моментом…';
    try{
      const data=await api('/api/horary/analyses/'+encodeURIComponent(hash)+'/archive-repair',{method:'POST',headers:{'Content-Type':'application/json','X-Horary-Request':'1'},body:'{}'});
      if(!isCurrent())return;
      const next=data?.analysis_sha256;
      if(!hashPattern.test(next||'')||next===hash||data?.primary_result?.status==='CALCULATION_ERROR')throw Error('Розрахунок не відновлено');
      await retrieve(next);
      if(globalThis.__horarFixedV7?.owner?.hash!==next||new URLSearchParams(location.search).get('analysis')!==next)return;
      const ai=byId('result').querySelector('[data-horar-archive-expert-v2]');
      if(ai?.horarGenerateArchiveV2)await ai.horarGenerateArchiveV2();
    }catch(e){
      if(isCurrent())message.textContent='Відновлення не завершено: '+String(e?.message||e?.code||'помилка сервера');
    }finally{if(isCurrent())button.disabled=false;}
  });
}

// HORAR_DECISION_COMPARISON_V80
function decisionGraphV80(rec){
  const found=(rec?.alternatives||[]).filter(a=>a?.proposal_origin==='V78_COMPLEX_ROLE_GRAPH'&&a.complex_role_graph?.intent==='COMPARISON');
  return found.length===1?found[0]:null;
}
function decisionCurrentV80(){
  const rec=houseAssistantRecommendation,choice=decisionGraphV80(rec);
  return !houseAssistantStale&&choice&&rec?.semantic_graph?.source_question?.trim()===byId('question').value.trim()?{rec,choice,d:choice.complex_role_graph.decision_comparison_v80}:null;
}
function decisionClearManualV80(hide){
  const panel=byId('mmr-panel-v1'),check=byId('mmr-enabled-v1'),controls=byId('mmr-controls-v1');
  if(panel)panel.hidden=hide;
  // Do not dispatch the manual form's change event: it resets the
  // transport house and invalidates the current AI recommendation.
  if(hide&&check?.checked){
    check.checked=false;if(controls)controls.hidden=true;
    if(typeof mmrInvalidateV1==='function')mmrInvalidateV1();
  }
}
function renderHouseRecommendation(rec){
  renderHouseRecommendationBeforeDecisionV80(rec);
  const a=decisionGraphV80(rec),q=byId('question').value.trim(),d=a?.complex_role_graph?.decision_comparison_v80;
  if(!a){globalThis.__horarDecisionV80=null;decisionClearManualV80(false);return;}
  const old=globalThis.__horarDecisionV80;
  if(!old||old.hash!==rec.recommendation_hash||old.question!==q)globalThis.__horarDecisionV80=null;
  decisionClearManualV80(true);
  const output=byId('house-assistant-recommendation'),card=byId('house-assistant-card');
  const buttons=[...output.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Підтвердити весь граф ролей');
  const original=buttons.length===1?buttons[0]:null;
  output.replaceChildren();
  output.append(node('h3','Порівняння альтернатив'));
  const opts=d?.alternatives||a.complex_role_graph.branches||[];
  opts.forEach((v,i)=>{const box=node('div',undefined,'doctrine-recommendation');box.append(node('strong','Варіант '+String.fromCharCode(65+i)),node('p',v.label));output.append(box);});
  output.append(node('p','Критерій: '+(d?.criterion||a.complex_role_graph.criterion||'Не визначено')));
  const apply=byId('house-assistant-apply');if(apply){apply.hidden=true;apply.disabled=true;}
  const reject=byId('house-assistant-reject');if(reject)reject.textContent='Закрити';
  const summary=byId('house-resolution-summary');
  if(summary)summary.textContent='Порівняння альтернатив: підтвердьте структуру, а не окремий дім.';
  const semantic=byId('semantic-status');if(semantic)semantic.textContent='Тип: порівняння альтернатив.';
  const seq=houseAssistantRequestSequence;
  function choose(mode,label){
    const button=node('button',label,'secondary-action');button.type='button';
    button.disabled=!original||houseAssistantStale||houseClarificationBusy;
    button.addEventListener('click',()=>{
      if(houseAssistantStale||houseClarificationBusy||houseAssistantRecommendation!==rec||seq!==houseAssistantRequestSequence||byId('question').value.trim()!==q)return;
      decisionClearManualV80(true);
      original.click();
      if(openHouseOperatorConfirmed!==true||houseSelectionSource!=='MANUAL'||houseAssistantRecommendation!==rec){
        showHouseAssistantStatus('Структуру не вдалося підтвердити. Оновіть рекомендацію.');return;
      }
      globalThis.__horarDecisionV80={version:'HORAR_DECISION_COMPARISON_V80',mode,question:q,hash:rec.recommendation_hash,ids:opts.map(x=>x.id)};
      if(summary)summary.textContent=mode==='OFFER_CONFIRMED'?'Підтверджено: конкретна пропозиція. H2 — власні ресурси; H8 — ресурси роботодавця; H10/H6 — контекст.':mode==='NO_CONCRETE_OFFER'?'Підтверджено: нової пропозиції ще немає. H10/H2 — контекст; фінансового прогнозу немає.':'Підтверджено структуру порівняння.';
      showHouseAssistantStatus(mode==='SYMBOLIC'?'Структуру підтверджено. Можна розрахувати карту.':'Контекст підтверджено. Можна розрахувати карту без вигаданого фінансового переможця.');
      if(card)card.hidden=true;
    });
    output.append(button);
  }
  if(!d||!original){output.append(node('p','Порівняльний контракт не отримано. Оновіть рекомендацію AI; один дім не підставляється.','help-warning'));return;}
  if(d.kind==='EMPLOYMENT_FINANCIAL'){
    output.append(node('p','Чи є вже конкретна пропозиція нової роботи? Це визначає, чи існує окрема фінансова сторона для аналізу.'));
    choose('OFFER_CONFIRMED','Є конкретна пропозиція — підтвердити');
    choose('NO_CONCRETE_OFFER','Поки лише планую зміну — підтвердити');
    output.append(node('p','Порівнюються контекстні свідчення, а не розрахована зарплата. H10 не дублюється як два різні варіанти.','hint'));
  }else if(d.status==='SYMBOLIC_AXIS_READY'){
    choose('SYMBOLIC','Підтвердити порівняння');
  }else{
    output.append(node('p',d.kind==='FINANCIAL'?'Фінансовий критерій не має підтвердженої шкали.':d.status==='SHARED_HOUSE_BINDING'?'Варіанти мають спільну прив’язку дому.':'Критерій порівняння не прив’язано.','help-warning'));
    choose('CONTEXT_ONLY','Підтвердити карту без порівняльного висновку');
  }
  if(rec.clarification?.status==='REQUIRED')renderHouseClarification(rec);
}
function requireHouseSelection(){
  const active=decisionCurrentV80();
  if(active){
    const state=globalThis.__horarDecisionV80;
    if(!state||state.hash!==active.rec.recommendation_hash||state.question!==byId('question').value.trim()||openHouseOperatorConfirmed!==true){
      byId('house-assistant-card').hidden=false;
      showHouseAssistantStatus('Спочатку підтвердьте структуру порівняння.');
      return false;
    }
  }
  return requireHouseSelectionBeforeDecisionV80();
}
function decisionRequestV80(path,options){
  if(!['/api/horary/cases/calculate','/api/horary/analyze'].includes(path)||String(options?.method||'GET').toUpperCase()!=='POST')return options;
  const active=decisionCurrentV80();if(!active)return options;
  const state=globalThis.__horarDecisionV80;
  if(!state||state.hash!==active.rec.recommendation_hash||state.question!==byId('question').value.trim())throw Error('Порівняльну структуру не підтверджено.');
  const body=JSON.parse(options.body),md=body.semantic_metadata||{};
  if(body.question.trim()!==state.question||body.house_recommendation_hash!==state.hash||md.open_house_operator_confirmed!==true||body.house_selection_source!=='MANUAL')throw Error('Порівняльна структура не відповідає поточному запиту.');
  if(active.d?.kind==='EMPLOYMENT_FINANCIAL'){
    if(!['OFFER_CONFIRMED','NO_CONCRETE_OFFER'].includes(state.mode))throw Error('Не підтверджено контекст пропозиції.');
    body.semantic_metadata={...md,decision_comparison_v80:{version:state.version,mode:state.mode,question:body.question,recommendation_hash:state.hash,option_ids:state.ids}};
  }
  return {...options,body:JSON.stringify(body)};
}
document.addEventListener('input',event=>{
  if(event.target?.matches?.('#question,#subject-name,#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]')){
    globalThis.__horarDecisionV80=null;decisionClearManualV80(false);
  }
});
document.addEventListener('change',event=>{
  if(event.target?.matches?.('#subject-name,#subject-base-house,#subject-relationship,#questioner-perspective,[name="subject-mode"]')){
    globalThis.__horarDecisionV80=null;decisionClearManualV80(false);
  }
});


// HORAR_CLIENT_PLACE_MOMENT_V1
function installHorarClientPlaceMomentV1(){
  const button=byId('client-use-chart-place');
  if(!button||button.dataset.installed==='1')return;
  button.dataset.installed='1';
  const get=id=>byId(id), status=get('client-chart-place-status'),
        chooser=get('client-chart-place-choices'), panel=get('client-chart-moment'),
        date=get('client-chart-date'), time=get('client-chart-time'),
        occurrence=get('client-chart-occurrence');
  let seq=0, applied=null, syncing=false;
  const source=()=>({country:get('client-country').value.trim(),place:get('client-city').value.trim()});
  const key=x=>JSON.stringify([x.country,x.place]);
  const locked=()=>Boolean((typeof sharedChart!=='undefined'&&sharedChart)||
      (typeof sharedChartEvent!=='undefined'&&sharedChartEvent));
  const pending=()=>Boolean((typeof busy!=='undefined'&&busy)||
      (typeof capturingChart!=='undefined'&&capturingChart)||
      (typeof capturingMoment!=='undefined'&&capturingMoment));
  const validCandidate=c=>{
    if(!c||typeof c.display_name!=='string'||!c.display_name.trim()||
        typeof c.latitude!=='number'||typeof c.longitude!=='number'||
        !Number.isFinite(c.latitude)||!Number.isFinite(c.longitude)||
        Math.abs(c.latitude)>90||Math.abs(c.longitude)>180||
        typeof c.timezone!=='string'||!c.timezone.trim())return false;
    try{new Intl.DateTimeFormat('uk-UA',{timeZone:c.timezone});return true;}catch{return false;}
  };
  function signal(field,type='input'){field.dispatchEvent(new Event(type,{bubbles:true}));}
  function syncFromCanonical(){
    if(syncing||panel.hidden)return;
    const manual=document.querySelector('[name="chart-time-source"]:checked')?.value==='MANUAL';
    if(!manual){panel.hidden=true;applied=null;return;}
    // A subsequently selected different chart place must not leave the
    // shortcut appearing to own the current chart.
    if(!applied||get('timezone').value!==applied.timezone||
      Number(get('latitude').value)!==applied.latitude||Number(get('longitude').value)!==applied.longitude||
      !get('latitude').value||!get('longitude').value){
      panel.hidden=true;applied=null;status.textContent='Місце карти змінено окремо.';return;
    }
    date.value=get('event-date').value;time.value=get('event-time').value;
    date.disabled=get('event-date').disabled;time.disabled=get('event-time').disabled;
    const orig=get('occurrence'), op=get('occurrence-panel');
    get('client-chart-occurrence-panel').hidden=op.hidden;
    occurrence.replaceChildren(...Array.from(orig.options).map(x=>{
      const o=document.createElement('option');o.value=x.value;o.textContent=x.textContent;return o;
    }));
    occurrence.value=orig.value;occurrence.disabled=orig.disabled;
    get('client-chart-time-status').textContent=get('time-status').textContent;
    get('client-chart-moment-zone').textContent='Часовий пояс: '+applied.timezone;
  }
  function mirrorTime(){
    if(syncing||panel.hidden||locked()||pending())return;
    syncing=true;
    try{
      get('event-date').value=date.value;get('event-time').value=time.value;
      get('understood-at').value=date.value&&time.value?date.value+'T'+time.value:'';
      // Use the canonical listeners for validation, fixed-chart release,
      // DST ambiguity, clock painting and live-chart refresh.
      signal(get('event-date'));signal(get('event-time'));
      updateTime();
    }finally{syncing=false;syncFromCanonical();}
  }
  function adopt(c,input,token){
    if(token!==seq||key(source())!==key(input))return;
    if(locked()||pending()){status.textContent='Спочатку скасуйте фіксацію карти або завершіть розрахунок.';return;}
    if(!validCandidate(c)){status.textContent='Пошук повернув некоректні координати або часовий пояс.';return;}
    const radio=document.querySelector('[name="chart-time-source"][value="MANUAL"]');
    if(!radio){status.textContent='Ручний режим часу недоступний.';return;}
    // Do not change the stored default astrologer location when a client
    // explicitly supplies a one-off chart location.
    let saved,canRestore=false;
    try{saved=localStorage.getItem('horary-astrologer-location-settlement-v2');canRestore=true;}catch{}
    syncing=true;
    try{
      if(typeof clearQuestionChart==='function')clearQuestionChart();
      else if(typeof questionChartEvent!=='undefined'){questionChartEvent=null;questionChartKey=null;}
      if(typeof horarForgetHash==='function'&&globalThis.__horarFixedV7?.owner)horarForgetHash();
      get('chart-country').value=input.country;get('chart-city').value=input.place;
      try{applyLocation(c);}
      finally{
        if(canRestore)try{if(saved===null)localStorage.removeItem('horary-astrologer-location-settlement-v2');
          else localStorage.setItem('horary-astrologer-location-settlement-v2',saved);}catch{}
      }
      radio.checked=true;signal(radio,'change');setTimeSource();
      // Never assume "now" or reuse a previous client's civil time.
      get('event-date').value='';get('event-time').value='';get('understood-at').value='';
      signal(get('event-date'));signal(get('event-time'));signal(get('timezone'));
      updateTime();
      if(typeof paintChartClock==='function')paintChartClock();
      else if(typeof refreshChartMoment==='function')refreshChartMoment();
      applied=c;panel.hidden=false;chooser.hidden=true;chooser.replaceChildren();
      status.textContent='Місце карти: '+c.display_name+' · '+c.latitude.toFixed(5)+'°, '+c.longitude.toFixed(5)+'° · '+c.timezone;
      date.focus();
    }catch(e){applied=null;panel.hidden=true;status.textContent='Не вдалося застосувати місце карти: '+(e?.message||'невідома помилка');}
    finally{syncing=false;syncFromCanonical();}
  }
  async function resolve(){
    if(locked()||pending()){status.textContent='Спочатку скасуйте фіксацію карти або завершіть розрахунок.';return;}
    const input=source();
    if(!input.country||!input.place){status.textContent='Вкажіть місто та країну клієнта.';return;}
    const token=++seq;button.disabled=true;chooser.hidden=true;chooser.replaceChildren();
    status.textContent='Визначаємо координати та часовий пояс…';
    try{
      const data=await api('/api/horary/locations/resolve',{method:'POST',
        headers:{'Content-Type':'application/json','X-Horary-Request':'1'},body:JSON.stringify(input)});
      if(token!==seq||key(source())!==key(input))return;
      const candidates=Array.isArray(data?.candidates)?data.candidates.filter(validCandidate):[];
      if(candidates.length===1){adopt(candidates[0],input,token);return;}
      if(!candidates.length){status.textContent='Місце не знайдено. Уточніть місто та країну. Поточна карта не змінена.';return;}
      status.textContent='Знайдено кілька місць. Виберіть потрібне.';
      chooser.hidden=false;
      for(const c of candidates){
        const b=document.createElement('button');b.type='button';b.textContent=c.display_name+' · '+c.timezone;
        b.addEventListener('click',()=>adopt(c,input,token));chooser.append(b);
      }
    }catch(e){if(token===seq)status.textContent='Не вдалося знайти місце. Поточна карта не змінена.';}
    finally{if(token===seq)button.disabled=false;}
  }
  button.addEventListener('click',resolve);
  date.addEventListener('input',mirrorTime);time.addEventListener('input',mirrorTime);
  occurrence.addEventListener('change',()=>{
    if(panel.hidden||locked()||pending())return;
    get('occurrence').value=occurrence.value;signal(get('occurrence'),'change');syncFromCanonical();
  });
  for(const id of ['client-city','client-country']){
    get(id).addEventListener('input',()=>{
      seq++;button.disabled=false;chooser.hidden=true;chooser.replaceChildren();
      if(applied){panel.hidden=true;applied=null;status.textContent='Дані клієнта змінено. Натисніть кнопку повторно, щоб змінити місце карти.';}
      else status.textContent='';
    });
  }
  for(const id of ['chart-city','chart-country']){
    get(id).addEventListener('input',()=>{
      if(syncing)return;seq++;button.disabled=false;chooser.hidden=true;chooser.replaceChildren();syncFromCanonical();
    });
  }
  for(const id of ['event-date','event-time','understood-at','occurrence','timezone']){
    get(id).addEventListener('input',syncFromCanonical);get(id).addEventListener('change',syncFromCanonical);
  }
  for(const radio of document.querySelectorAll('[name="chart-time-source"]'))radio.addEventListener('change',syncFromCanonical);
  // Clock/lock updates are already performed by HORAR. Reflect those
  // changes in the shortcut without introducing another clock or request.
  for(const id of ['lock-chart-moment','unlock-chart-moment','new-chart-question']){
    get(id)?.addEventListener('click',()=>queueMicrotask(syncFromCanonical));
  }
}
installHorarClientPlaceMomentV1();

// HORAR_SUBJECT_BINDING_V85
function certifiedBaseV85(relationship){
  const n=SUBJECT_POLICY_V85[relationship];
  return Number.isInteger(n)&&n>=1&&n<=12?n:null;
}
function subjectPerspective(){
  const p=subjectPerspectiveBeforeV85();
  if(!p||p.source!=='EXPLICIT_ASTROLOGER_SELECTION')return p;
  const rel=p.relationship, mapped=certifiedBaseV85(rel);
  // A known relationship is explicit operator input. The verified native
  // policy remains available even if the relationships HTTP request fails.
  const base=p.subject_base_house??mapped;
  if(mapped!==null&&base!==mapped)return {...p,accepted:false,reason:'SUBJECT_BASE_CONFLICT'};
  const accepted=Boolean(base&&p.explicit&&p.subject_name&&
      ['CLIENT','ASTROLOGER'].includes(p.querent_role)&&
      ['CLIENT_IS_QUERENT','ASTROLOGER_IS_QUERENT'].includes(p.questioner_perspective));
  return {...p,subject_base_house:base,
    base_house_source:base?(p.subject_base_house===null?'RELATIONSHIP_POLICY':p.base_house_source||'EXPLICIT_BASE_HOUSE'):null,
    accepted,reason:accepted?'Особу та базовий дім підтверджено.':p.reason};
}
function syncSubjectReferenceV85(){
  const p=subjectPerspective();
  if(!p?.accepted||p.source!=='EXPLICIT_ASTROLOGER_SELECTION')return;
  const ref=byId('reference-house');
  const mode=document.querySelector('[name="house-mode"]:checked')?.value;
  // Never overwrite a nonempty explicit selection or the matter house.
  if(mode==='TURNED'&&ref&&!ref.value)ref.value=String(p.subject_base_house);
}
function subjectErrorV85(body){
  if(body.subject_mode!=='OTHER_PERSON'||!['MANUAL','AI_RECOMMENDED_MODIFIED'].includes(body.house_selection_source))return '';
  const p=body.subject_perspective;
  if(!p?.subject_name)return 'Вкажіть особу, про яку поставлено питання.';
  if(!p.relationship)return 'Вкажіть відношення особи до кверента.';
  if(!p.accepted||!p.subject_base_house)return 'Підтвердьте базовий дім особи у блоці «Про кого питання?».';
  if(body.house?.mode==='TURNED'&&body.house.reference_house!==p.subject_base_house)
    return 'Базовий дім похідного розрахунку не збігається з домом особи. Узгодьте обидва поля.';
  return '';
}


// HORAR_HOUSE_ADVISORY_SEMANTIC_V86
function reviewedHouseAdvisoryV86(rec,a){
  if(a?.source==='SERVER_SERVICE_ANALOGY_V86_R2')return serviceAnalogyAllowedV86R2(rec,a);
  if(!a||a.status!=='PROPOSED')return true;
  if(a.historical_role_context?.scope==='HISTORICAL_SYMBOLIC_TAXONOMY_ONLY')return true;
  const p=a.semantic_review_v86,b=a.subject_base_house;
  if(a.source!=='DEEPSEEK'||p?.version!=='HORAR_HOUSE_ADVISORY_SEMANTIC_V86'||p.status!=='REVIEWED_ADVISORY_ONLY'||
    !/^[0-9a-f]{64}$/.test(p.digest||'')||!Array.isArray(p.checked)||!Array.isArray(a.candidates)||!Number.isInteger(b)||b<1||b>12)return false;
  const c=a.candidates.map(c=>({kind:'CANDIDATE',c}));
  const all=[...c,...(a.supporting||[]).map(c=>({kind:'SUPPORTING',c}))];
  if(!c.length||c[0].c.role!=='PRIMARY'||c.slice(1).some(x=>x.c.role!=='ALTERNATIVE'))return false;
  if(all.some(({c})=>!Number.isInteger(c.relative_house)||c.relative_house<1||c.relative_house>12||c.radical_house!==(b+c.relative_house-2)%12+1))return false;
  const keys=all.map(({kind,c})=>kind+':'+c.relative_house),approved=p.checked.map(x=>x.kind+':'+x.relative_house);
  if(new Set(all.map(x=>x.c.relative_house)).size!==all.length||approved.length!==keys.length||
    new Set(approved).size!==approved.length||!keys.every(x=>approved.includes(x)))return false;
  return !(rec.semantic_graph?.graph?.question_intent==='EVENT'&&c.some(x=>x.c.relative_house===1));
}

// HORAR_HOUSE_ADVISORY_V86_R2
function serviceAnalogyAllowedV86R2(rec,a){
  const g=rec?.semantic_graph?.graph,b=a?.subject_base_house,cs=a?.candidates;
  const q=(rec?.semantic_graph?.source_question||'').trim().toLowerCase().replace(/\s+/g,' ');
  if(q!==byId('question').value.trim().toLowerCase().replace(/\s+/g,' '))return false;
  const direct=/^чи\s+(?:не\s+)?(?:призовуть|мобілізують)(?:\s|$)/u.test(q);
  const scope=/(?:на війну|на військову службу|на строкову службу|до війська)/u.test(q)||/^чи\s+(?:не\s+)?мобілізують(?:\s|$)/u.test(q);
  return direct&&scope&&!/(?:^|\s)(?:або|якщо|та чи|і чи|й чи|після того як)(?:\s|$)/u.test(q)&&
    (q.match(/\?/g)||[]).length<=1&&g?.question_intent==='EVENT'&&['OCCUR','BEGIN'].includes(g.event_kind)&&
    g.matter_code==='NO_CERTIFIED_RULE'&&!g.ambiguity?.length&&!g.complex_logic&&!g.complex_clauses?.length&&
    a.source==='SERVER_SERVICE_ANALOGY_V86_R2'&&a.authority==='ADVISORY_ONLY_NOT_CERTIFIED'&&
    a.apply_allowed===false&&a.manual_confirmation_required===true&&
    a.manual_analogy_v86_r2?.topic==='SERVICE_ENTRY'&&a.manual_analogy_v86_r2?.certified===false&&
    Number.isInteger(b)&&b>=1&&b<=12&&Array.isArray(cs)&&cs.length===1&&
    cs[0].role==='PRIMARY'&&cs[0].relative_house===6&&cs[0].radical_house===(b+4)%12+1&&
    Array.isArray(a.supporting)&&!a.supporting.length;
}
function advisoryFailureTextV86R2(code){
  const reasons={
    PROVIDER_TIMEOUT:'Провайдер не завершив відповідь у межах часу.',
    SEMANTIC_REVIEW_REJECTED:'Семантичний рев’юер відхилив запропоновані доми.',
    PROVIDER_HTTP_ERROR:'Провайдер повернув помилку HTTP.',
    PROVIDER_TRANSPORT_ERROR:'Не вдалося отримати відповідь провайдера.',
    PROVIDER_SCHEMA_REJECTED:'Відповідь не відповідає схемі рекомендації.',
    PROVIDER_NOT_CONFIGURED:'Провайдер не налаштований.',
    ADVISORY_INTERNAL_ERROR:'Внутрішня помилка рекомендації.',
    V86_SEMANTIC_REVIEW_REQUIRED:'Немає підтвердженої семантичної перевірки.'
  };
  return reasons[code]||'Детальна причина відмови не зафіксована.';
}
function careerPresetAllowedV86R2(rec){
  if(!rec||houseAssistantStale||houseClarificationBusy||
      rec.semantic_graph?.source_question!==byId('question').value.trim())return false;
  try{
    const p=mmrPrefillV2(rec,mmrIdentityV1());
    return Boolean(p&&p.intent==='EVENT'&&p.logic==='DEPENDENCY'&&p.rows.length===2&&
      p.rows[0].topic==='CAREER_OFFICE'&&p.rows[0].relative_house===10&&
      p.rows[1].topic==='OWN_RESOURCES'&&p.rows[1].relative_house===2);
  }catch(e){return false;}
}
function refreshCareerPresetV86R2(rec=houseAssistantRecommendation){
  const b=byId('career-preset-v86-r2');
  if(b){b.hidden=!careerPresetAllowedV86R2(rec);b.disabled=b.hidden;}
}
