// Exercise the actual canvas request helper with an expired local session.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('server/static/js/crm-campaign-canvas-v5.js','utf8');
const helper=source.slice(source.indexOf('const ccFetchJson='),source.indexOf('let ccTriggerTimer;'));
(async()=>{
 for(const path of ['/api/crm/interest-groups/v18','/api/crm/marketing/v1/products']){
  const calls=[];
  const ctx=vm.createContext({fetch:async(url,options)=>{calls.push({url,options});return calls.length===1?{status:401,ok:false}:url.endsWith('local-session')?{ok:true}:{status:200,ok:true,json:async()=>({ok:true})}}});
  vm.runInContext(helper+'globalThis.request=ccFetchJson;',ctx);
  assert.equal((await ctx.request(path)).ok,true);
  assert.deepEqual(calls.map(x=>x.url),[path,'/api/crm/local-session',path]);
  assert.equal(calls[1].options.method,'POST');
  assert.equal(calls[1].options.headers['X-CRM-Local-Session'],'1');
  assert.equal(calls[2].options.credentials,'same-origin');
 }
 assert(source.includes("'/instagram-trigger'"));
 assert(source.includes("base,'PUT'"));
 console.log('PASS: both CRM resources recover 401 using the local session; trigger uses server API');
})().catch(e=>{console.error(e);process.exitCode=1});
