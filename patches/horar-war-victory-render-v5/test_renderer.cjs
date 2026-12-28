const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[2],'utf8'), start=s.indexOf('// HORAR_WAR_VICTORY_RENDER_V5'),end=s.indexOf('function renderAnalysisBeforeUniversalV1(target, envelope)',start);
assert(start>=0&&end>start);
assert(s.includes('if(!horarVictoryMainV5(engineV22,a))'));
assert(s.includes('if(horarVictoryExpertV5(body,v))return;'));
class Elem{
 constructor(tag,text){this.tag=tag;this.textContent=text||'';this.children=[];this.dataset={};}
 append(...nodes){this.children.push(...nodes)}
 querySelector(tag){return this.children.find(x=>x.tag===tag)}
 get all(){return [this.textContent,...this.children.map(x=>x.all)].join(' ')}
}
const ctx=vm.createContext({node:(tag,text)=>new Elem(tag,text)});
vm.runInContext(s.slice(start,end),ctx);
const p={version:'HORAR_WAR_VICTORY_SYMBOLIC_V4',epoch_jd:1,terminal_authority:false,event_prediction_certified:false,status:'MIXED_TESTIMONY',models:Object.fromEntries(['MODERN_10','LILLY','FRAWLEY'].map(x=>[x,{judgment:{status:'MIXED_TESTIMONY'}}]))};
const a={proposition_type:'WAR_VICTORY',chart:{jd_ut:1},doctrine_comparison:{war_victory_evidence_v2:{version:'HORAR_WAR_VICTORY_EVIDENCE_V2',epoch_jd:1,symbolic_judgment_v4:p}}};
let el=new Elem('section');el.append(new Elem('h3','Старе судження'));
assert(ctx.horarVictoryMainV5(el,a));assert(el.all.includes('Змішані свідчення'));assert(el.all.includes('Фроулі'));assert(!el.all.includes('Судження відсутнє'));
assert(!ctx.horarVictoryMainV5(new Elem('section'),{...a,proposition_type:'WAR_START'}));
assert(!ctx.horarVictoryMainV5(new Elem('section'),{...a,chart:{jd_ut:2}}));
const v={mode:'SERVER_GROUNDED_CLIENT_SUMMARY',prose_contract:'HORAR_WAR_VICTORY_EVIDENCE_V2',client_answer_source:'ARCHIVED_WAR_VICTORY_GEOMETRY',narrative_authority:'SERVER_GROUNDED_NO_AI_GENERATION',client_answer:'Підсумок Engine',sections:[{id:'victory_modern_10',title:'Modern 10',authority:'ARCHIVE_GROUNDED_SERVER',paragraphs:[{text:'Змішані свідчення'},{text:'Детальний аспект'}]}]};
el=new Elem('section');assert(ctx.horarVictoryExpertV5(el,v));assert(el.all.includes('Підсумок Engine'));assert(el.all.includes('Змішані свідчення'));assert(el.all.includes('Детальний аспект'));assert(!el.all.includes('недоступне'));
el=new Elem('section');assert(ctx.horarVictoryExpertV5(el,{...v,sections:[{authority:'UNTRUSTED',paragraphs:[{text:'НЕПЕРЕВІРЕНО'}]}]}));assert(!el.all.includes('НЕПЕРЕВІРЕНО'));
assert(!ctx.horarVictoryExpertV5(new Elem('section'),{...v,prose_contract:'OTHER'}));
console.log('PASS V5 renderer: main judgment, all profiles, expert text, invalid epoch and untrusted sections');
