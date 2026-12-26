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
                goal TEXT,channel TEXT,status TEXT,created_at TEXT,updated_at TEXT)""")

        self.connect = connect
        db = connect()
        schema(db)
        db.executemany("INSERT INTO crm_marketing_campaign_drafts_v3 VALUES(?,?,?,?,?,?,?,?,?,?)",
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


class CanvasLayoutTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
