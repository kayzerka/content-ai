const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(process.argv[2],'utf8');
function slice(start,end){const a=source.indexOf(start),b=source.indexOf(end,a+start.length);assert(a>=0&&b>a);return source.slice(a,b);}
const e={proposition_type:'WAR_VICTORY',semantic_status:'HOUSE_BINDING_READY',reason_codes:['WAR_VICTORY_GEOMETRY_V1'],recommendation_hash:'a'.repeat(64),semantic_result:{proposition_type:'WAR_VICTORY',primary_subject:{name:'United States',kind:'COUNTRY',role:'VICTORY_SUBJECT'},counterparty:{name:'Cuba',kind:'COUNTRY',role:'OPPOSING_SIDE'}},modern_house_recommendation:{apply_allowed:true}};
const bindings=[['VICTORY_SUBJECT','United States',1],['OPPOSING_SIDE','Cuba',7],['SUBJECT_VICTORY','United States',10],['OPPONENT_VICTORY','Cuba',4]].map(([role,entity,house])=>({role,entity,house}));
let ctx=vm.createContext({rec:e,bindings,certifiedMultiRoleHouseBinding:()=>({bindings}),acceptedMultiRoleHouseBinding:{bindings},houseAssistantRecommendation:e});
vm.runInContext(slice('function warVictoryBindingV1(rec)','function houseSelectionReady()'),ctx);
assert.equal(vm.runInContext('warVictoryBindingV1(rec).target',ctx),10);
assert.equal(vm.runInContext('acceptedMultiRoleCalculationHouse().radical_house',ctx),10);
bindings[3].house=5;
assert.equal(vm.runInContext('warVictoryBindingV1(rec)',ctx),null);
assert.equal(vm.runInContext('acceptedMultiRoleCalculationHouse()',ctx),null);
let calls=0,errors=[],manualValid=true,active=false,confirmed=false,mode='MANUAL';
const fields={question:{value:'Чи переможе Америка у війні з Кубою?'},'house-selection-mode':{value:mode}};
ctx=vm.createContext({byId:id=>fields[id],horarNamedSchoolPrepareR7:()=>true,horarChildPrepareR5:()=>{},autoHouseSubmitBusyV88:false,autoHouseManualConfirmedV88:()=>confirmed,autoHouseManualActiveV88:()=>active,manualHouseFieldsV89:()=>manualValid?{mode:'RADICAL',radical_house:10}:null,confirmManualHouseV89:()=>{calls++;return true},localError:m=>errors.push(m),requestHouseRecommendation:()=>{throw Error('AI called in manual mode!')}});
vm.runInContext(slice('async function ensureAutoHouseBeforeCalculateV88()','function markManualHouseV88(event)'),ctx);
(async()=>{assert.equal(await vm.runInContext('ensureAutoHouseBeforeCalculateV88()',ctx),true);assert.equal(calls,1);manualValid=false;assert.equal(await vm.runInContext('ensureAutoHouseBeforeCalculateV88()',ctx),false);assert.equal(errors.length,1);manualValid=true;active=true;assert.equal(await vm.runInContext('ensureAutoHouseBeforeCalculateV88()',ctx),false);assert.equal(calls,1); confirmed=true;assert.equal(await vm.runInContext('ensureAutoHouseBeforeCalculateV88()',ctx),true);console.log('PASS JS: 4 roles; valid manual goes through; invalid/unfinished manual blocks; AI never called in manual.')})().catch(err=>{console.error(err);process.exitCode=1});
