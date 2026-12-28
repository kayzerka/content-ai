"""Surgical patch against the actual local renderer; never replace the whole file.

The renderer wasn't in the diagnostic archive. Require the exact known
anchor for each critical edit, and fail before writing anything if it differs.
"""
MARKER="HORAR_WAR_VICTORY_RENDER_V5"
HELPER="""// HORAR_WAR_VICTORY_RENDER_V5
function horarVictoryPacketV5(a){
  const ev=a?.doctrine_comparison?.war_victory_evidence_v2;
  const r=ev?.symbolic_judgment_v4;
  if(a?.proposition_type!=='WAR_VICTORY'||ev?.version!=='HORAR_WAR_VICTORY_EVIDENCE_V2'||
     r?.version!=='HORAR_WAR_VICTORY_SYMBOLIC_V4'||r.epoch_jd!==a?.chart?.jd_ut||
     ev.epoch_jd!==r.epoch_jd||r.terminal_authority!==false||r.event_prediction_certified!==false)return null;
  return r;
}
const horarVictoryLabelsV5={
  SUBJECT_CONTACT_ADVANTAGE:'Контактні свідчення виразніші на боці першої сторони',
  OPPONENT_CONTACT_ADVANTAGE:'Контактні свідчення виразніші на боці другої сторони',
  SUBJECT_CONDITION_ADVANTAGE:'Стан першої сторони відносно сильніший; реалізацію не встановлено',
  OPPONENT_CONDITION_ADVANTAGE:'Стан другої сторони відносно сильніший; реалізацію не встановлено',
  MIXED_TESTIMONY:'Змішані свідчення — односторонню символічну перевагу не встановлено',
  INDETERMINATE:'Недостатньо свідчень для односторонньої переваги',
  PARTIAL_EVIDENCE:'Нативні свідчення неповні',
  MANUAL_ROLE_CONTEXT_REQUIRED:'Потрібні чотири підтверджені ролі',
  CONSULTATION_BLOCKED:'Консультаційний допуск не підтверджено або зупинено'
};
function horarVictoryLabelV5(status){return horarVictoryLabelsV5[status]||'Символічну оцінку не визначено';}
function horarVictoryMainV5(panel,a){
  const review=horarVictoryPacketV5(a);
  if(!review)return false;
  const title=panel.querySelector('h3');
  if(title)title.textContent='Символічне судження — три профілі';
  panel.append(node('p',horarVictoryLabelV5(review.status),'status-tag'));
  for(const [key,name] of [['MODERN_10','Modern 10'],['LILLY','Ліллі'],['FRAWLEY','Фроулі']]){
    const j=review.models?.[key]?.judgment;
    if(j)panel.append(node('p',name+': '+horarVictoryLabelV5(j.status)));
  }
  panel.append(node('p','Проєктне астрологічне порівняння свідчень. Остаточне правило фактичної перемоги не сертифіковане.','neutral-note'));
  return true;
}
function horarVictoryExpertV5(body,v){
  if(v?.mode!=='SERVER_GROUNDED_CLIENT_SUMMARY'||v.prose_contract!=='HORAR_WAR_VICTORY_EVIDENCE_V2'||
     v.client_answer_source!=='ARCHIVED_WAR_VICTORY_GEOMETRY'||v.narrative_authority!=='SERVER_GROUNDED_NO_AI_GENERATION')return false;
  const sections=Array.isArray(v.sections)?v.sections:[];
  const trusted=sections.length>0&&sections.every(s=>s?.authority==='ARCHIVE_GROUNDED_SERVER'&&Array.isArray(s.paragraphs)&&s.paragraphs.every(p=>typeof p?.text==='string'&&(!p.authority||p.authority==='ARCHIVE_GROUNDED_SERVER')));
  if(!trusted||typeof v.client_answer!=='string'||!v.client_answer.trim()){
    body.append(node('p','Не вдалося підтвердити серверний розбір цієї карти.','neutral-note'));
    return true;
  }
  body.dataset.expertResultMode='war-victory-engine-summary';
  body.append(node('p','Експертний розбір на основі розрахованих свідчень Engine. Це серверний текст, а не відповідь DeepSeek.','neutral-note'));
  body.append(node('p',v.client_answer));
  for(const s of sections){
    if(s.id==='synthesis')continue;
    const isJudgment=typeof s.id==='string'&&s.id.startsWith('victory_');
    const d=node('details');
    d.append(node('summary',s.title||'Свідчення'));
    if(isJudgment&&s.paragraphs[0]){
      body.append(node('h4',s.title||'Символічне судження'),node('p',s.paragraphs[0].text));
      for(const p of s.paragraphs.slice(1))if(p.text.trim())d.append(node('p',p.text));
    }else{
      for(const p of s.paragraphs)if(p.text.trim())d.append(node('p',p.text));
    }
    body.append(d);
  }
  return true;
}
"""
def transform(s):
    if MARKER in s:
        if all(x in s for x in ("if(!horarVictoryMainV5(engineV22,a))","if(horarVictoryExpertV5(body,v))return;")):return s
        raise ValueError("Incomplete renderer V5 marker")
    anchor="function renderAnalysisBeforeUniversalV1(target, envelope) {"
    status="  engineV22.append(node('p',archivedScopedReadinessV1(modern)?.text||labelsV22[statusV22]||statusV22||'Судження відсутнє'));"
    expert="function horarServerSummaryV2(body,v){"
    for a in (anchor,status,expert):
        if s.count(a)!=1:raise ValueError("Renderer anchor changed: "+a[:100])
    s=s.replace(anchor,HELPER+"\n"+anchor,1)
    s=s.replace(status,status.replace("  engineV22.append","  if(!horarVictoryMainV5(engineV22,a))engineV22.append"),1)
    s=s.replace(expert,expert+"\n  if(horarVictoryExpertV5(body,v))return;",1)
    # Optional: older/current common readiness line. Do not edit an unrelated
    # or locally changed block. Primary card/expert path above are mandatory.
    readiness="        readiness72.append(node('p',(v.primary_result?.model==='MODERN_10'?'Основне символічне судження MODERN_10: ':'Формальне судження: ')+(v.canonical_status||'відсутнє')));"
    if s.count(readiness)==1:
        s=s.replace(readiness,"        const victoryReadyV5=horarVictoryPacketV5(envelope.analysis);\n        if(victoryReadyV5)readiness72.append(node('p','Проєктне символічне судження: '+horarVictoryLabelV5(victoryReadyV5.status)));\n        else "+readiness.strip(),1)
    return s
