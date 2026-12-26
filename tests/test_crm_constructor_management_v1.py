"""Management and coordinate repair checks: no production database/network."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from crm_constructor_management_v1 import register_constructor_management

ROOT = Path(__file__).resolve().parents[1]
BASE = "/marketing-wizard/v3/constructor-drafts"


class ConstructorManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.sqlite"

        def connect():
            db = sqlite3.connect(self.path)
            db.row_factory = sqlite3.Row
            return db

        def schema(db):
            db.execute("""CREATE TABLE IF NOT EXISTS crm_marketing_campaign_drafts_v3(
                id TEXT PRIMARY KEY,title TEXT,product_id TEXT,scenario TEXT,audience TEXT,
                goal TEXT,channel TEXT,status TEXT,created_at TEXT,updated_at TEXT,
                blocks_json TEXT NOT NULL DEFAULT '[]',report_json TEXT NOT NULL DEFAULT '{}')""")

        self.connect = connect
        db = connect()
        schema(db)
        db.executemany("INSERT INTO crm_marketing_campaign_drafts_v3(id,title,product_id,scenario,audience,goal,channel,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       [(cid, title, "", "constructor", "all", "constructor",
                         "telegram", "draft", "2026-01-01", "2026-01-01")
                        for cid,title in [("unused","Unused"),("used","Used"),("linked","Linked")]])
        db.execute("""CREATE TABLE crm_campaign_technical_graph_v3(
            campaign_id TEXT PRIMARY KEY, graph_json TEXT, updated_at TEXT)""")
        db.executemany("INSERT INTO crm_campaign_technical_graph_v3 VALUES(?,?,?)",
                       [(cid, "{}", "") for cid in ("unused", "used", "linked")])
        db.execute("""CREATE TABLE crm_campaign_graph_sessions_v1(
            campaign_id TEXT,contact_id TEXT,status TEXT,revision INTEGER)""")
        db.execute("INSERT INTO crm_campaign_graph_sessions_v1 VALUES('used','x','awaiting_operator_approval',3)")
        db.execute("CREATE TABLE crm_campaign_graph_events_v1(campaign_id TEXT,event_type TEXT)")
        db.execute("INSERT INTO crm_campaign_graph_events_v1 VALUES('used','manual_start')")
        db.execute("CREATE TABLE crm_campaign_funnel_bindings_v1(campaign_id TEXT,funnel_id TEXT)")
        db.execute("INSERT INTO crm_campaign_funnel_bindings_v1 VALUES('linked','funnel')")
        db.commit()
        db.close()

        def auth(x_test: str = Header(default="")):
            if x_test != "yes":
                raise HTTPException(401, "unauthorized")

        app = FastAPI()
        register_constructor_management(app, auth, connect, schema)
        self.client = TestClient(app, headers={"x-test":"yes"})

    def act(self, cid, action, title=None, confirmed=True):
        return self.client.post(f"{BASE}/{cid}/manage",
                                json={"action":action,"confirmed":confirmed,
                                      "expected_title":title or cid.title()})

    def rows(self, sql):
        db = self.connect()
        try:
            return [tuple(x) for x in db.execute(sql)]
        finally:
            db.close()

    def test_requires_auth_and_confirmation(self):
        self.assertEqual(self.client.get(BASE, headers={"x-test":"no"}).status_code,401)
        self.assertEqual(self.act("unused","delete",confirmed=False).status_code,422)
        self.assertEqual(self.act("unused","delete",title="Stale").status_code,409)
        self.assertEqual(len(self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3")),3)

    def test_delete_unused_only(self):
        self.assertEqual(self.act("unused","delete").json()["outbound"],False)
        self.assertEqual(self.rows("SELECT campaign_id FROM crm_campaign_technical_graph_v3 WHERE campaign_id='unused'"),[])
        self.assertEqual(self.act("used","delete").status_code,409)
        self.assertEqual(self.act("linked","delete").status_code,409)
        self.assertEqual(self.rows("SELECT event_type FROM crm_campaign_graph_events_v1"),[("manual_start",)])

    def test_archive_requires_pause_and_keeps_history(self):
        self.assertEqual(self.act("used","archive").json()["detail"],"pause_or_complete_graph_sessions_first")
        db = self.connect()
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET status='paused:awaiting_operator_approval'")
        db.commit()
        db.close()
        self.assertEqual(self.act("used","archive").status_code,200)
        items = self.client.get(BASE).json()["items"]
        self.assertTrue(next(x for x in items if x["id"]=="used")["archived"])
        self.assertEqual(self.rows("SELECT status,revision FROM crm_campaign_graph_sessions_v1"),[("paused:awaiting_operator_approval",3)])
        self.assertEqual(self.rows("SELECT event_type FROM crm_campaign_graph_events_v1"),[("manual_start",)])
        self.assertEqual(self.act("used","restore").status_code,200)
        self.assertFalse(next(x for x in self.client.get(BASE).json()["items"] if x["id"]=="used")["archived"])

    def test_archive_blocks_in_flight_delivery(self):
        db = self.connect()
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET status='paused:awaiting_operator_approval'")
        db.execute("CREATE TABLE crm_graph_telegram_drafts_v1(campaign_id TEXT,draft_id TEXT)")
        db.execute("CREATE TABLE crm_telegram_outbox(id TEXT,status TEXT)")
        db.execute("INSERT INTO crm_graph_telegram_drafts_v1 VALUES('used','out')")
        db.execute("INSERT INTO crm_telegram_outbox VALUES('out','sending')")
        db.commit()
        db.close()
        self.assertEqual(self.act("used","archive").json()["detail"],"delivery_in_progress")


    def snapshot(self):
        return {
            "title": " Новий сценарій ", "channel": "telegram", "start": "hello",
            "nodes": [
                {"id": "hello", "kind": "message", "text": "Редагований текст",
                 "x": 127, "y": 45, "goal": "Нова мета", "config": {"ai_mode": "draft", "ai_provider": "system"}},
                {"id": "end", "kind": "end", "x": 570, "y": 95},
            ],
            "edges": [{"from": "hello", "to": "end", "label": "sent"}],
        }

    def test_save_as_preserves_immutable_pdf_reference(self):
        from crm_presentation_pdf_v1 import store_pdf, ASSETS
        db = self.connect()
        spec = store_pdf(db, "Презентація.pdf", b"%PDF-1.4\n%%EOF\n")
        db.close()
        graph = self.snapshot()
        graph["nodes"][0].update(kind="presentation", config={
            "presentation_mode":"pdf", "pdf_asset_id":spec["asset_id"],
            "pdf_filename":spec["filename"], "pdf_size":spec["size"]})
        original = self.rows("SELECT * FROM crm_campaign_technical_graph_v3 WHERE campaign_id='used'")
        result = self.client.post(f"{BASE}/used/save-as", json=graph)
        self.assertEqual(result.status_code, 200, result.text)
        copy_id = result.json()["id"]
        db = self.connect()
        saved = json.loads(db.execute("SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id=?", (copy_id,)).fetchone()[0])
        db.close()
        self.assertEqual(saved["nodes"][0]["config"], graph["nodes"][0]["config"])
        self.assertEqual(self.rows(f"SELECT count(*) FROM {ASSETS}"), [(1,)])
        self.assertEqual(self.rows("SELECT * FROM crm_campaign_technical_graph_v3 WHERE campaign_id='used'"), original)
        graph["nodes"][0]["config"]["pdf_asset_id"] = "0"*64
        bad = self.client.post(f"{BASE}/used/save-as", json=graph)
        self.assertEqual(bad.status_code, 422, bad.text)
        self.assertEqual(len(self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3")),4)

    def test_save_as_copies_editor_snapshot_not_source_or_history(self):
        # Original has active sessions and a saved graph; it must stay untouched.
        original = self.rows("SELECT * FROM crm_marketing_campaign_drafts_v3 WHERE id='used'")
        old_graph = self.rows("SELECT * FROM crm_campaign_technical_graph_v3 WHERE campaign_id='used'")
        sessions = self.rows("SELECT * FROM crm_campaign_graph_sessions_v1")
        events = self.rows("SELECT * FROM crm_campaign_graph_events_v1")
        db = self.connect()
        db.execute("CREATE TABLE crm_graph_delivery_permissions_v1(campaign_id TEXT,contact_id TEXT,graph_hash TEXT)")
        db.execute("INSERT INTO crm_graph_delivery_permissions_v1 VALUES('used','x','hash')")
        db.execute("CREATE TABLE crm_telegram_campaign_invites_v1(campaign_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_telegram_campaign_invites_v1 VALUES('used','x')")
        db.commit()
        db.close()

        graph = self.snapshot()
        result = self.client.post(f"{BASE}/used/save-as", json=graph)
        self.assertEqual(result.status_code, 200, result.text)
        copy = result.json()
        self.assertNotEqual(copy["id"], "used")
        self.assertEqual(copy["title"], "Новий сценарій")
        self.assertEqual(copy["status"], "draft")
        self.assertTrue(copy["saved"])
        self.assertFalse(copy["outbound"])
        self.assertEqual(copy["source_campaign_id"], "used")
        saved = json.loads(self.rows("SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id='"+copy["id"]+"'")[0][0])
        for key in ("start", "nodes", "edges"):
            self.assertEqual(saved[key], graph[key])
        self.assertFalse(saved["execution_enabled"])
        self.assertEqual(self.rows("SELECT * FROM crm_marketing_campaign_drafts_v3 WHERE id='used'"), original)
        self.assertEqual(self.rows("SELECT * FROM crm_campaign_technical_graph_v3 WHERE campaign_id='used'"), old_graph)
        self.assertEqual(self.rows("SELECT * FROM crm_campaign_graph_sessions_v1"), sessions)
        self.assertEqual(self.rows("SELECT * FROM crm_campaign_graph_events_v1"), events)
        self.assertEqual(self.rows("SELECT campaign_id FROM crm_graph_delivery_permissions_v1"), [("used",)])
        self.assertEqual(self.rows("SELECT campaign_id FROM crm_telegram_campaign_invites_v1"), [("used",)])
        self.assertIn(copy["id"], [x["id"] for x in self.client.get(BASE).json()["items"]])
        self.assertEqual(self.act(copy["id"], "delete", title=copy["title"]).status_code, 200)

    def test_save_as_rejects_bad_graph_and_name_without_creating_empty_draft(self):
        path = f"{BASE}/unused/save-as"
        before = self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3")
        self.assertEqual(self.client.post(path, headers={"x-test":"no"}, json=self.snapshot()).status_code, 401)
        self.assertEqual(self.client.post(path, json={**self.snapshot(),"title":"   "}).status_code, 422)
        self.assertEqual(self.client.post(path, json={**self.snapshot(),"edges":[]}).status_code, 422)
        self.assertEqual(self.client.post(path, json={**self.snapshot(),"channel":"sms"}).status_code, 422)
        self.assertEqual(self.client.post(f"{BASE}/missing/save-as", json=self.snapshot()).status_code, 404)
        self.assertEqual(self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3"), before)

    def test_save_as_rolls_back_if_graph_insert_fails(self):
        db = self.connect()
        db.execute("""CREATE TRIGGER reject_new_graph BEFORE INSERT ON crm_campaign_technical_graph_v3
            BEGIN SELECT RAISE(ABORT, 'test write failure'); END""")
        db.commit()
        db.close()
        before = self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3")
        with self.assertRaises(sqlite3.IntegrityError):
            self.client.post(f"{BASE}/unused/save-as", json=self.snapshot())
        self.assertEqual(self.rows("SELECT id FROM crm_marketing_campaign_drafts_v3"), before)

    def test_save_as_preserves_multichannel_entries(self):
        graph = {
            "title":"Обидва канали","channel":"all",
            "entries":{"telegram":"tg","instagram":"ig"},
            "nodes":[{"id":"tg","kind":"manual_trigger"},{"id":"ig","kind":"manual_trigger"},
                     {"id":"end","kind":"end"}],
            "edges":[{"from":"tg","to":"end","label":"next"},{"from":"ig","to":"end","label":"next"}],
        }
        response = self.client.post(f"{BASE}/unused/save-as", json=graph)
        self.assertEqual(response.status_code,200,response.text)
        saved = json.loads(self.rows("SELECT graph_json FROM crm_campaign_technical_graph_v3 WHERE campaign_id='"+response.json()["id"]+"'")[0][0])
        self.assertEqual(saved["entries"],graph["entries"])
        self.assertEqual(saved["edges"],graph["edges"])
        self.assertEqual(saved["conversation_mode"],"multi_channel_draft_v1")


class CanvasLayoutTests(unittest.TestCase):
    def test_single_save_control_and_collapsible_graph_tools(self):
        source = (ROOT / "server/static/js/crm-campaign-canvas-v5.js").read_text()
        self.assertIn("toolbar.prepend(save,saveAs)", source)
        self.assertIn("panel.dataset.universal==='1'||Date.now()-lastChanged<1000", source)
        self.assertNotIn("action('💾 Зберегти сценарій'", source)
        self.assertIn("graphTools.id='crm-canvas-graph-tools'", source)
        self.assertIn("templateTools.id='crm-canvas-template-tools'", source)
        self.assertIn("host.hidden=true", source)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_api_graph_without_positions_or_text(self):
        file = ROOT / "server/static/js/crm-campaign-canvas-v5.js"
        source = file.read_text()
        # Execute the actual production helpers rather than duplicating their implementation.
        helpers = source[source.index("const ccPositionOK="):source.index("const ccSyncCanvasBounds=")]
        script = helpers + """
const assert=require('node:assert/strict');
const raw=[{id:'a',kind:'manual_trigger'},{id:'b',kind:'message',text:'Hi',config:{instruction:'do not change'}},{id:'c',kind:'wait',x:40,y:50},{id:'d',kind:'end',x:NaN,y:undefined}];
const fixed=ccNormalizeNodes(raw);
assert.deepEqual(fixed.map(n=>n.id),raw.map(n=>n.id));
assert.equal(fixed[0].text,'');
assert.equal(fixed[1].text,'Hi');
assert.deepEqual(fixed[1].config,raw[1].config);
assert.equal(fixed[2].x,40);assert.equal(fixed[2].y,50);
assert.equal(new Set(fixed.map(n=>n.x+':'+n.y)).size,4);
assert.ok(fixed.every(n=>Number.isFinite(n.x)&&Number.isFinite(n.y)));
assert.equal(ccSafeZoom(NaN),1);assert.equal(ccSafeZoom(Infinity),1);
assert.ok(ccNormalizeNodes(Array.from({length:100},(_,i)=>({id:String(i)}))).every(n=>Number.isFinite(n.x)&&Number.isFinite(n.y)));
assert.equal(raw[0].x,undefined);
"""
        result = subprocess.run(["node","-e",script], capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)


    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_save_as_uses_unsaved_editor_snapshot_and_keeps_later_changes(self):
        source = (ROOT / "server/static/js/crm-campaign-canvas-v5.js").read_text()
        helper = source[source.index("const ccScenarioSnapshot="):source.index("// crm-canvas-open-lifecycle-v6:")]
        prelude = """
const assert=require('node:assert/strict');
let nodes=[{id:'a',kind:'message',text:'Edited',config:{ai_mode:'draft'}},{id:'b',kind:'end'}];
let edges=[{from:'a',to:'b',label:'sent'}],dirty=true,simulationView={};
const entryFields=()=>({start:'a'}),channel={value:'telegram'},flowTitle={value:'Original'},valid=()=>true;
const events=[],requests=[],notices=[],alerts=[];
const ccPdfPending=new Set();
const notify=x=>notices.push(x),alert=x=>alerts.push(x),confirm=()=>true;
let answer='New scenario',prompt=()=>answer,fail=false,editDuringRequest=false;
const localStorage={setItem(){}};
const CustomEvent=class {constructor(type,options){this.type=type;this.detail=options.detail}};
const heading={textContent:'Original'};
const panel={dataset:{campaignId:'original'},isConnected:true,querySelector:q=>q==='h3'?heading:null,dispatchEvent:event=>events.push(event)};
const save={disabled:false},saveAs={disabled:false};
let index=0;
const fetch=async(path,options)=>{
 requests.push({path,method:options.method,body:JSON.parse(options.body)});
 assert.ok(save.disabled&&saveAs.disabled);
 if(editDuringRequest){nodes[0].text='Later edit';dirty=true;}
 if(fail)return {ok:false,status:422,text:async()=> 'Invalid graph'};
 return {ok:true,json:async()=>({id:'copy-'+(++index),source_campaign_id:panel.dataset.campaignId,
    title:JSON.parse(options.body).title,saved:true,outbound:false})};
};
"""
        checks = """
(async()=>{
 answer=null;await ccSaveScenarioAs(panel,save,saveAs);assert.equal(requests.length,0);
 answer='  ';await ccSaveScenarioAs(panel,save,saveAs);assert.equal(requests.length,0);
 answer='  New scenario  ';await ccSaveScenarioAs(panel,save,saveAs);
 assert.equal(requests.length,1);assert.equal(requests[0].method,'POST');
 assert.equal(requests[0].path,'/api/crm/marketing-wizard/v3/constructor-drafts/original/save-as');
 assert.equal(requests[0].body.title,'New scenario');assert.equal(requests[0].body.nodes[0].text,'Edited');
 assert.deepEqual(requests[0].body.nodes[0].config,{ai_mode:'draft'});
 assert.deepEqual(requests[0].body.edges,edges);
 assert.equal(panel.dataset.campaignId,'copy-1');assert.equal(flowTitle.value,'New scenario');
 assert.equal(heading.textContent,'Конструктор · New scenario');assert.equal(dirty,false);
 assert.equal(events[0].detail.activate,true);assert.equal(save.disabled,false);
 dirty=true;nodes[0].text='Another edit';editDuringRequest=true;
 await ccSaveScenarioAs(panel,save,saveAs);
 assert.equal(requests[1].body.nodes[0].text,'Another edit');assert.equal(nodes[0].text,'Later edit');
 assert.equal(panel.dataset.campaignId,'copy-1');assert.equal(dirty,true);assert.equal(events[1].detail.activate,false);
 editDuringRequest=false;fail=true;await ccSaveScenarioAs(panel,save,saveAs);
 assert.equal(events.length,2);assert.equal(dirty,true);assert.equal(saveAs.disabled,false);
 assert.match(notices.at(-1),/Invalid graph/);
})().catch(err=>{console.error(err);process.exitCode=1;});
"""
        result = subprocess.run(["node","-e",prelude+helper+checks], capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)


class ConstructorLaunchUITests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_launch_controls_visible_and_audience_load_never_sends(self):
        source = (ROOT / "server/static/js/crm-native.js").read_text()
        # Run the actual constructor renderer with a minimal DOM and fake API.
        # The app's global CSS hides section elements, so neither launch container
        # can be a nested section.
        render = source[source.index("  function renderConstructor(target)"):
                        source.index("  function renderRows()")]
        prelude = """
const assert=require('node:assert/strict');
class Element {
 constructor(tag,text=''){this.tag=tag;this.textContent=text;this.children=[];this.style={};this.dataset={};this.handlers={};this.value='';this.isConnected=true;}
 get options(){return this.children;}
 append(...nodes){for(const node of nodes){this.children.push(node);if(this.tag==='select'&&this.children.length===1)this.value=node.value;}}
 replaceChildren(...nodes){this.children=[];this.append(...nodes);}
 addEventListener(event,fn){(this.handlers[event]??=[]).push(fn);}
 setAttribute(key,value){this[key]=value;}
 async dispatchEvent(event){for(const fn of this.handlers[event.type]||[])await fn(event);}
 async click(){if(!this.disabled)await this.dispatchEvent({type:'click'});}
}
const el=(tag,text,cls)=>new Element(tag,text);
const Option=class extends Element {constructor(text,value){super('option',text);this.value=value;}};
const localStorage={getItem:()=>null};
const window={crmCampaignCanvasForDraft:async()=>true};
const items=[{id:'one',title:'Scenario',scenario:'constructor',status:'draft',channel:'telegram'},{id:'unsaved',title:'Unsaved',scenario:'constructor',status:'draft',channel:'telegram'}];
const active='constructor',requests=[],statuses=[];
const status=(...args)=>statuses.push(args);
const confirm=()=>false;
const api=async(path,payload)=>{
 requests.push({path,payload});
 const contacts=[
   {id:'ready',display_name:'Ready',binding_state:'bot_bound',bot_activation_state:'bound',reason:'ready',selectable:true,can_prepare:true,prepare_mode:'launch'},
   {id:'seen',display_name:'Wrote bot',binding_state:'business_bound',bot_activation_state:'unbound',reason:'business_transport_unsupported',selectable:false,can_prepare:true,prepare_mode:'invite',usernames:['seen_user']},
   {id:'held',display_name:'Opted out',binding_state:'bot_bound',bot_activation_state:'bound',reason:'contact_opted_out',selectable:false,can_prepare:false},
   {id:'no',display_name:'Not active',binding_state:'needs_activation',bot_activation_state:'not_recorded',reason:'needs_activation',selectable:false,can_prepare:true,prepare_mode:'invite'}
 ];
 if(path.endsWith('/telegram-contacts'))return {items:contacts,total:4,read_only:true,outbound:false};
 if(path.includes('/unsaved/'))throw Error('HTTP 409 · save_technical_graph_first');
 if(!path.endsWith('/telegram-audience'))throw Error('Unexpected request: '+path);
 return {items:contacts,graph_hash:'hash',invitation_template:'Invitation text {link}',total:4,eligible:1,runtime:{client_send:true,auto_delivery:true,client_bot_configured:true}};
};
"""
        checks = """
(async()=>{
 const target=new Element('div');
 renderConstructor(target);
 const walk=(el)=>[el,...el.children.flatMap(walk)];
 const launch=walk(target).find(x=>x.id==='crm-constructor-telegram-launch');
 const manual=walk(target).find(x=>x.id==='crm-constructor-manual-launch');
 const workspace=walk(target).find(x=>x.dataset.constructorWorkspace==='1');
 assert.ok(launch&&manual&&workspace);
 assert.equal(launch.tag,'div');assert.equal(manual.tag,'div');
 assert.ok(target.children.indexOf(launch)<target.children.indexOf(workspace));
 const chooser=target.children.find(x=>x.tag==='select'&&x.children.some(o=>o.value==='one'));
 const load=walk(launch).find(x=>x.textContent==='Оновити контакти');
 const modes=walk(target).find(x=>x.id==='crm-constructor-modes');
 assert.deepEqual(modes.children.map(x=>x.textContent),['Конструктор','Запуск','Виконання']);
 assert.equal(launch.style.display,'none');assert.equal(load.disabled,false);
 const mode=modes.children[1];await mode.click();
 const wait=()=>new Promise(r=>setImmediate(r));
 await wait();
 assert.equal(launch.style.display,'block');assert.equal(workspace.style.display,'none');
 assert.equal(requests[0].path,'/api/crm/marketing-wizard/v3/telegram-contacts');
 const filter=walk(launch).find(x=>x.tag==='select'&&x.children.some(o=>o.value==='bot_active'));
 const run=walk(launch).find(x=>x.textContent==='Підтвердити кампанію');
 const hasName=name=>walk(launch).some(x=>x.textContent===name);
 assert.ok(hasName('Ready')&&hasName('Not active'));
 assert.ok(walk(launch).some(x=>x.textContent.includes('Активовані в боті: 3 (прив’язані: 2, без прив’язки: 1)')));
 assert.equal(run.disabled,true);
 assert.equal(walk(launch).filter(x=>x.type==='checkbox').length,0);
 assert.ok(filter.options.find(x=>x.value==='ready').disabled);
 filter.value='bot_active';await filter.dispatchEvent({type:'change'});
 assert.ok(hasName('Ready')&&hasName('Wrote bot')&&hasName('Opted out')&&!hasName('Not active'));
 filter.value='bot_unbound';await filter.dispatchEvent({type:'change'});
 assert.ok(hasName('Wrote bot')&&!hasName('Ready')&&!hasName('Opted out'));
 filter.value='bot_unknown';await filter.dispatchEvent({type:'change'});
 assert.ok(hasName('Not active')&&!hasName('Ready'));
 chooser.value='unsaved';await chooser.dispatchEvent({type:'change'});await wait();
 assert.equal(requests[1].path,'/api/crm/marketing-wizard/v3/drafts/unsaved/telegram-audience');
 assert.equal(requests[2].path,'/api/crm/marketing-wizard/v3/telegram-contacts');
 assert.ok(run.disabled&&hasName('Not active'));
 chooser.value='one';await chooser.dispatchEvent({type:'change'});await wait();
 assert.equal(load.disabled,false);
 filter.value='bot_active';await filter.dispatchEvent({type:'change'});
 assert.ok(hasName('Ready')&&hasName('Wrote bot')&&hasName('Opted out')&&!hasName('Not active'));
 const visibleBoxes=walk(launch).filter(x=>x.type==='checkbox');
 assert.equal(visibleBoxes.length,4);assert.equal(visibleBoxes[3].disabled,true);
 assert.ok(visibleBoxes.every(x=>x.style.cssText.includes('width:18px')));
 visibleBoxes[0].checked=true;await visibleBoxes[0].dispatchEvent({type:'change'});
 assert.equal(run.disabled,false);
 // Changing status filters must not leave hidden recipients selected.
 filter.value='ready';await filter.dispatchEvent({type:'change'});
 assert.equal(run.disabled,true);assert.ok(hasName('Ready')&&!hasName('Wrote bot'));
 const boxes=walk(launch).filter(x=>x.type==='checkbox');assert.equal(boxes.length,2);
 boxes[0].checked=true;await boxes[0].dispatchEvent({type:'change'});
 assert.equal(run.disabled,false);
 await run.click(); // confirmation declined
 assert.equal(requests.length,5);
 assert.ok(requests.every(x=>x.payload===undefined));
 await mode.click();assert.equal(launch.style.display,'block');
 await workspace.dispatchEvent({type:'crm-scenario-saved-as',detail:{draft:{id:'copy',title:'Saved copy',channel:'telegram',scenario:'constructor',status:'draft',saved:true,outbound:false},activate:true}});
 assert.equal(chooser.value,'copy');assert.ok(chooser.children.some(o=>o.value==='copy'&&o.textContent==='Saved copy'));
 assert.equal(launch.style.display,'none');assert.equal(workspace.style.display,'block');
 assert.equal(requests.length,5);
})().catch(err=>{console.error(err);process.exitCode=1;});
"""
        test = subprocess.run(["node", "-e", prelude + render + checks], capture_output=True,
                              text=True, timeout=10)
        self.assertEqual(test.returncode, 0, test.stderr)


if __name__ == "__main__":
    unittest.main()
