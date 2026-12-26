"""Audience classification and launch using the real graph session routes.

All databases and tokens in these tests are synthetic. No network or sender.
"""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import APIRouter, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from crm_campaign_graph_sessions_v1 import register_graph_sessions
from crm_telegram_audience_v1 import read_telegram_audience, read_telegram_contact_inventory


MANUAL_GRAPH = {
    "start": "start", "channel": "telegram",
    "nodes": [{"id": "start", "kind": "manual_trigger"},
              {"id": "hello", "kind": "message", "text": "Hello"},
              {"id": "end", "kind": "end"}],
    "edges": [{"from": "start", "to": "hello", "label": "next"},
              {"from": "hello", "to": "end", "label": "sent"}],
}
DIRECT_GRAPH = {
    "start": "hello", "channel": "telegram",
    "nodes": [{"id": "hello", "kind": "message", "text": "Hello"},
              {"id": "end", "kind": "end"}],
    "edges": [{"from": "hello", "to": "end", "label": "sent"}],
}
ENV = {"CRM_CLIENT_SEND_ENABLED": "1", "CRM_GRAPH_AUTO_DELIVERY_ENABLED": "1",
       "CRM_GRAPH_INBOUND_ENABLED": "1", "CRM_CLIENT_ALLOWED_CHAT_IDS": "10,13,14,15,16",
       "CLIENT_TELEGRAM_BOT_TOKEN": "synthetic-client-token"}
SCHEMA = """
CREATE TABLE crm_contacts(id TEXT PRIMARY KEY, display_name TEXT);
CREATE TABLE crm_identities(contact_id TEXT,platform TEXT,external_id TEXT,username TEXT);
CREATE TABLE crm_telegram_bindings(contact_id TEXT,destination_kind TEXT,chat_id TEXT,business_connection_id TEXT);
CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT);
CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT,channel TEXT);
CREATE TABLE crm_campaign_technical_graph_v3(campaign_id TEXT,graph_json TEXT);
"""


class AudienceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA + """
        CREATE TABLE crm_campaign_graph_sessions_v1(campaign_id TEXT,contact_id TEXT,channel TEXT,node_id TEXT,status TEXT,revision INTEGER,graph_json TEXT);
        INSERT INTO crm_contacts VALUES ('a','A'),('b','B'),('c','C'),('d','D'),('e','E'),('f','F'),('g','G'),('h','H'),('i','I'),('j','J'),('k','K');
        INSERT INTO crm_identities VALUES ('a','telegram_bot','10','alice'),('b','telegram_user','11','bob'),('c','telegram_business:42','11','carol'),('d','instagram','dan','dan'),('e','telegram_bot','12','eve'),('f','telegram_bot','20','frank'),('g','telegram_bot','13','grace'),('h','telegram_bot','14','helen'),('i','telegram_bot','15','iris'),('j','telegram_bot','16','jane'),('k','telegram_business:1','17','kate');
        INSERT INTO crm_telegram_bindings VALUES ('a','bot','10',''),('a','business','10','business1'),('c','business','11','business1'),('e','bot','12',''),('g','bot','13',''),('h','bot','14',''),('i','bot','15',''),('j','bot','16','');
        INSERT INTO crm_memory_facts VALUES ('i','opt_out');
        """)
        self.db.executemany("INSERT INTO crm_campaign_graph_sessions_v1 VALUES ('campaign',?,'telegram',?,?,?,?)", [
            ("g", "hello", "waiting_for_verified_inbound", 2, json.dumps(MANUAL_GRAPH)),
            ("h", "start", "awaiting_manual_start", 0, json.dumps(MANUAL_GRAPH)),
            ("j", "start", "awaiting_manual_start", 0, json.dumps(DIRECT_GRAPH)),
        ])

    def tearDown(self):
        self.db.close()

    def result(self, env=None, blocked=lambda _: False, initial="awaiting_manual_start"):
        return read_telegram_audience(self.db, "campaign", blocked_contact=blocked,
                                      saved_graph=MANUAL_GRAPH, initial_status=initial,
                                      env=ENV if env is None else env)

    def items(self, **kw):
        return {x["id"]: x for x in self.result(**kw)["items"]}

    def test_audience_and_binding_states(self):
        before = self.db.total_changes
        data = self.result()
        items = {x["id"]: x for x in data["items"]}
        # A separate Business binding must not invalidate a unique Bot binding.
        self.assertTrue(items["a"]["selectable"])
        self.assertEqual(items["a"]["usernames"], ["alice"])
        self.assertEqual(items["b"]["reason"], "needs_activation")
        self.assertEqual(items["c"]["reason"], "business_transport_unsupported")
        self.assertNotIn("d", items)
        self.assertEqual(items["e"]["reason"], "outside_allowlist")
        self.assertEqual(items["f"]["reason"], "needs_binding")
        self.assertEqual(items["g"]["reason"], "existing_session")
        self.assertTrue(items["h"]["selectable"])
        self.assertEqual(items["i"]["reason"], "contact_opted_out")
        self.assertEqual(items["j"]["reason"], "stale_session_graph")
        self.assertEqual(items["k"]["reason"], "business_unbound")
        self.assertEqual(data["eligible"], 2)
        self.assertNotIn("synthetic-client-token", json.dumps(data))
        self.assertNotIn("chat_id", items["a"])
        self.assertEqual(self.db.total_changes, before)

    def test_activation_state_is_independent_of_campaign_and_business(self):
        # A Business contact with a recorded bot identity has activated the
        # bot even if there is not a verified bot binding.
        self.db.execute("INSERT INTO crm_identities VALUES ('c','telegram_bot','11','carol')")
        before = self.db.total_changes
        items = self.items(env=dict(ENV, CRM_GRAPH_AUTO_DELIVERY_ENABLED="0"))
        expected = {"a":"bound", "b":"not_recorded", "c":"unbound",
                    "e":"bound", "f":"unbound", "g":"bound", "h":"bound",
                    "i":"bound", "j":"bound", "k":"not_recorded"}
        self.assertEqual({k:v["bot_activation_state"] for k,v in items.items()}, expected)
        self.assertEqual(items["a"]["reason"],"delivery_disabled")
        self.assertEqual(items["c"]["reason"],"business_transport_unsupported")
        self.assertEqual(items["i"]["reason"],"contact_opted_out")
        data = read_telegram_contact_inventory(self.db)
        self.assertTrue(data["read_only"])
        self.assertFalse(data["outbound"])
        self.assertEqual(data["total"], len(expected))
        self.assertEqual({x["id"]:x["bot_activation_state"] for x in data["items"]}, expected)
        self.assertTrue(all(not x["selectable"] and not x["can_prepare"] and
                            x["prepare_mode"] is None for x in data["items"]))
        self.assertEqual(next(x for x in data["items"] if x["id"]=="i")["reason"],"contact_opted_out")
        self.assertNotIn("chat_id",json.dumps(data))
        self.assertNotIn("graph_json",json.dumps(data))
        self.assertEqual(self.db.total_changes,before)

    def test_runtime_and_specialist(self):
        self.assertEqual(self.items(env=dict(ENV, CRM_GRAPH_AUTO_DELIVERY_ENABLED="0"))["a"]["reason"], "delivery_disabled")
        self.assertEqual(self.items(env=dict(ENV, CLIENT_TELEGRAM_BOT_TOKEN=""))["a"]["reason"], "client_bot_not_configured")
        self.assertEqual(self.items(blocked=lambda cid: cid == "a")["a"]["reason"], "specialist_takeover")
        self.assertEqual(self.items(initial="completed")["a"]["reason"], "graph_entry_not_launchable")

    def test_ambiguous_binding_fails_closed(self):
        self.db.execute("INSERT INTO crm_telegram_bindings VALUES ('b','bot','10','')")
        items = self.items()
        self.assertEqual(items["a"]["reason"], "multiple_bindings")
        self.assertEqual(items["b"]["reason"], "multiple_bindings")

    def test_missing_optional_tables(self):
        self.db.execute("DROP TABLE crm_campaign_graph_sessions_v1")
        self.db.execute("DROP TABLE crm_telegram_bindings")
        self.db.execute("DROP TABLE crm_memory_facts")
        items = self.items()
        self.assertEqual(items["a"]["reason"], "needs_binding")
        self.assertFalse(items["a"]["selectable"])


class AudienceRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.sqlite"
        env = patch.dict("os.environ", ENV)
        env.start()
        self.addCleanup(env.stop)
        db = self.connect()
        db.executescript(SCHEMA + """
        INSERT INTO crm_contacts VALUES ('a','A'),('b','B');
        INSERT INTO crm_identities VALUES ('a','telegram_bot','10','alice'),('b','telegram_user','11','bob');
        INSERT INTO crm_telegram_bindings VALUES ('a','bot','10','');
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES ('manual','telegram'),('direct','telegram'),('ig','instagram'),('unsaved','telegram');
        """)
        db.executemany("INSERT INTO crm_campaign_technical_graph_v3 VALUES (?,?)", [
            ("manual", json.dumps(MANUAL_GRAPH)), ("direct", json.dumps(DIRECT_GRAPH)),
        ])
        db.commit()
        db.close()
        router = APIRouter()

        def auth(x_test_auth: str = Header(default="")):
            if x_test_auth != "approved-operator":
                raise HTTPException(401, "authentication_required")

        register_graph_sessions(router, auth, self.connect)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.client.headers["x-test-auth"] = "approved-operator"

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def base(self, cid):
        return "/marketing-wizard/v3/drafts/" + cid

    def test_authenticated_read_only_audience(self):
        base = self.base("manual")
        self.assertEqual(self.client.get(base + "/telegram-audience", headers={"x-test-auth": ""}).status_code, 401)
        response = self.client.get(base + "/telegram-audience")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["eligible"], 1)
        self.assertEqual(self.client.get(self.base("ig") + "/telegram-audience").status_code, 422)
        self.assertEqual(self.client.get(self.base("unsaved") + "/telegram-audience").status_code, 409)
        with self.connect() as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_telegram_outbox'").fetchone())
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_campaign_graph_sessions_v1'").fetchone())
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_graph_delivery_permissions_v1'").fetchone())

    def test_inventory_authenticated_and_available_without_saved_graph(self):
        path = "/marketing-wizard/v3/telegram-contacts"
        self.assertEqual(self.client.get(path,headers={"x-test-auth":""}).status_code,401)
        response = self.client.get(path)
        self.assertEqual(response.status_code,200,response.text)
        data = response.json()
        self.assertEqual(data["total"],2)
        self.assertEqual({x["id"]:x["bot_activation_state"] for x in data["items"]},
                         {"a":"bound","b":"not_recorded"})
        self.assertTrue(data["read_only"])
        self.assertFalse(data["outbound"])
        self.assertTrue(all(not x["can_prepare"] for x in data["items"]))
        with self.connect() as db:
            db.execute("DELETE FROM crm_campaign_technical_graph_v3")
            db.execute("DELETE FROM crm_marketing_campaign_drafts_v3")
        # No usable campaign is required for the contact directory.
        self.assertEqual(self.client.get(path).json(),data)
        with self.connect() as db:
            for table in ("crm_telegram_outbox", "crm_campaign_graph_sessions_v1",
                          "crm_graph_delivery_permissions_v1", "crm_telegram_campaign_invites_v1"):
                self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone())

    def launch_to_permission(self, cid):
        base = self.base(cid)
        session = self.client.post(base + "/graph-sessions", json={"contact_id": "a", "channel": "telegram", "confirm": True})
        self.assertEqual(session.status_code, 200, session.text)
        state = session.json()
        permission = self.client.post(base + "/graph-delivery-permission", json={"contact_id": "a", "approved": True, "expected_revision": state["revision"]})
        self.assertEqual(permission.status_code, 200, permission.text)
        self.assertEqual(permission.json(), {"approved": True, "outbound": False})
        return state

    def test_manual_trigger_launch_uses_existing_routes(self):
        base = self.base("manual")
        session = self.launch_to_permission("manual")
        self.assertEqual(session["status"], "awaiting_manual_start")
        result = self.client.post(base + "/graph-events", json={"contact_id": "a", "channel": "telegram", "event_id": "ui-launch", "event_type": "manual_start", "expected_revision": session["revision"], "approved": True})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["status"], "awaiting_operator_approval")
        self.assertFalse(result.json()["outbound"])
        data = self.client.get(base + "/telegram-audience").json()
        self.assertEqual(next(x for x in data["items"] if x["id"] == "a")["reason"], "existing_session")

    def test_first_message_launch_does_not_require_manual_trigger(self):
        base = self.base("direct")
        self.assertEqual(self.client.get(base + "/telegram-audience").json()["initial_status"], "awaiting_operator_approval")
        session = self.launch_to_permission("direct")
        self.assertEqual(session["status"], "awaiting_operator_approval")
        self.assertFalse(session["outbound"])
        data = self.client.get(base + "/telegram-audience").json()
        self.assertEqual(next(x for x in data["items"] if x["id"] == "a")["reason"], "existing_session")
        db = self.connect()
        self.addCleanup(db.close)
        self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_telegram_outbox'").fetchone())


if __name__ == "__main__":
    unittest.main()
