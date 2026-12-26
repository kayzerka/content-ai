"""Campaign invitation route + trusted inbound + scoped delivery guard tests.

No Telegram or other network requests are made. All IDs, tokens and chats
are synthetic.
"""
import json
import re
import time
import unittest
from unittest.mock import patch

from crm_telegram_campaign_invites_v1 import (
    TABLE, DEFAULT_TEMPLATE, campaign_chat_authorized, handle_verified_start,
)
from crm_campaign_graph_telegram_adapter_v1 import accept_telegram_update
from fastapi import HTTPException
from test_crm_telegram_audience_v1 import AudienceRouteTests, MANUAL_GRAPH


class InvitationTests(unittest.TestCase):
    # Reuse route fixture without inheriting its test methods.
    setUp = AudienceRouteTests.setUp
    connect = AudienceRouteTests.connect
    base = AudienceRouteTests.base

    def audience(self, cid="manual"):
        response = self.client.get(self.base(cid)+"/telegram-audience")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def prepare(self, contacts=("b",), cid="manual", approved=True, **extra):
        data = self.audience(cid)
        response = self.client.post(self.base(cid)+"/telegram-invitations", json={
            "contact_ids": list(contacts), "template": DEFAULT_TEMPLATE,
            "approved": approved, "expected_graph_hash": data["graph_hash"], **extra})
        return response

    def setup_real_binding_and_memory(self):
        db = self.connect()
        db.executescript("""
        ALTER TABLE crm_telegram_bindings ADD COLUMN confirmed_by TEXT;
        ALTER TABLE crm_telegram_bindings ADD COLUMN evidence TEXT;
        ALTER TABLE crm_telegram_bindings ADD COLUMN confirmed_at TEXT;
        DROP TABLE crm_memory_facts;
        CREATE TABLE crm_memory_facts(id TEXT PRIMARY KEY,contact_id TEXT,kind TEXT,
            value TEXT,source TEXT,evidence_ref TEXT,created_at TEXT,
            UNIQUE(contact_id,kind,value,source,evidence_ref));
        """)
        db.close()

    def invite(self, contact="b", cid="manual"):
        return next(x["invitation"] for x in self.audience(cid)["items"] if x["id"] == contact)

    def update(self, invite, sender=11, update_id=12, command=None):
        token = re.search(r"start=(crm_[A-Za-z0-9_-]+)", invite["text"])[1]
        return {"update_id": update_id, "message": {
            "message_id": update_id, "date": int(time.time()),
            "chat": {"type": "private", "id": sender},
            "from": {"id": sender, "first_name": "Client", "username": "client_test", "is_bot": False},
            "text": command or "/start "+token}}

    def inbound(self, update, verified=True):
        with patch("crm_telegram_intake_v1.excluded_ids", return_value=set()):
            return handle_verified_start(self.connect, update, verified_by_adapter=verified)

    def test_prepare_combined_audience_and_activate_exact_sender_once(self):
        self.setup_real_binding_and_memory()
        data = self.audience()
        self.assertEqual(data["prepare_count"], 2)
        self.assertEqual(self.prepare(approved=False).status_code, 422)
        self.assertEqual(self.prepare(expected_graph_hash="wrong").status_code, 409)
        self.assertEqual(self.prepare(template="No link").status_code, 422)
        response = self.prepare(("a", "b"))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["started"], 1)
        self.assertEqual(response.json()["prepared"], 1)
        invite = self.invite()
        self.assertIn("Даша Побережна", invite["text"])
        self.assertIn("/stop", invite["text"])
        db = self.connect()
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_campaign_graph_sessions_v1").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_graph_delivery_permissions_v1").fetchone()[0], 1)
        self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_telegram_outbox'").fetchone())
        update = self.update(invite)
        self.assertEqual(self.inbound(update, verified=False)["advanced"], 0)
        self.assertEqual(self.inbound(self.update(invite, sender=90))["advanced"], 0)
        self.assertEqual(self.invite()["status"], "prepared")
        result = self.inbound(update)
        self.assertEqual(result["status"], "activated", result)
        self.assertEqual(self.inbound(update)["advanced"], 0)
        self.assertEqual(self.invite()["status"], "activated")
        self.assertEqual(tuple(db.execute("""SELECT node_id,status,revision FROM crm_campaign_graph_sessions_v1
            WHERE contact_id='b'""").fetchone()), ("hello", "awaiting_operator_approval", 1))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_campaign_graph_events_v1 WHERE contact_id='b'").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_graph_delivery_permissions_v1").fetchone()[0], 2)
        self.assertEqual(db.execute("SELECT chat_id FROM crm_telegram_bindings WHERE contact_id='b'").fetchone()[0], "11")
        db.execute("BEGIN IMMEDIATE")
        row = {"contact_id": "b", "destination_kind": "bot", "chat_id": "11"}
        self.assertTrue(campaign_chat_authorized(db, row, campaign_id="manual", contact_id="b"))
        self.assertFalse(campaign_chat_authorized(db, row, campaign_id="direct", contact_id="b"))
        self.assertFalse(campaign_chat_authorized(db, dict(row, chat_id="90"), campaign_id="manual", contact_id="b"))
        db.rollback()
        # Real /stop revokes even the campaign-scoped grant and pauses the graph.
        self.assertEqual(self.inbound(self.update(invite, update_id=13, command="/stop"))["status"], "opted_out")
        self.assertEqual(self.invite()["status"], "opted_out")
        self.assertTrue(db.execute("SELECT status FROM crm_campaign_graph_sessions_v1 WHERE contact_id='b'").fetchone()[0].startswith("paused:"))
        db.execute("BEGIN IMMEDIATE")
        self.assertFalse(campaign_chat_authorized(db, row, campaign_id="manual", contact_id="b"))
        db.rollback()

    def test_business_identity_matches_without_duplicate_contact(self):
        self.setup_real_binding_and_memory()
        db = self.connect()
        db.execute("UPDATE crm_identities SET platform='telegram_business:42' WHERE contact_id='b'")
        db.commit()
        db.close()
        self.assertEqual(self.prepare().status_code, 200)
        result = self.inbound(self.update(self.invite()))
        self.assertEqual(result["status"], "activated")
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT contact_id FROM crm_identities WHERE platform='telegram_bot' AND external_id='11'").fetchone()[0], "b")

    def test_unknown_identity_requires_explicit_review(self):
        self.setup_real_binding_and_memory()
        with self.connect() as db:
            db.execute("UPDATE crm_identities SET external_id='@client_test' WHERE contact_id='b'")
        self.assertEqual(self.prepare().status_code, 200)
        result = self.inbound(self.update(self.invite()))
        self.assertEqual(result["status"], "identity_review_required")
        data = self.invite()
        self.assertEqual(data["review_sender"], "11")
        self.assertEqual(data["status"], "review")
        url = self.base("manual")+"/telegram-invitations/b"
        self.assertEqual(self.client.post(url, json={"action": "approve_identity", "sender": "11", "confirmed": False}).status_code, 422)
        self.assertEqual(self.client.post(url, json={"action": "approve_identity", "sender": "99", "confirmed": True}).status_code, 409)
        response = self.client.post(url, json={"action": "approve_identity", "sender": "11", "confirmed": True})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "activated")

    def test_colliding_identity_cannot_be_approved(self):
        self.setup_real_binding_and_memory()
        with self.connect() as db:
            db.execute("INSERT INTO crm_identities VALUES('a','telegram_business:42','11','alice')")
        self.assertEqual(self.prepare().status_code, 200)
        self.assertEqual(self.inbound(self.update(self.invite()))["status"], "identity_review_required")
        response = self.client.post(self.base("manual")+"/telegram-invitations/b",
            json={"action": "approve_identity", "sender": "11", "confirmed": True})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.invite()["status"], "review")

    def test_mark_sent_cancel_expiry_and_stale_graph(self):
        self.setup_real_binding_and_memory()
        self.assertEqual(self.prepare().status_code, 200)
        invite = self.invite()
        url = self.base("manual")+"/telegram-invitations/b"
        r = self.client.post(url, json={"action": "mark_sent", "confirmed": True})
        self.assertEqual(r.json()["status"], "invited")
        r = self.client.post(url, json={"action": "cancel", "confirmed": True})
        self.assertEqual(r.json()["status"], "cancelled")
        self.assertEqual(self.inbound(self.update(invite))["advanced"], 0)
        self.assertEqual(self.prepare().status_code, 200)
        invite = self.invite()
        with self.connect() as db:
            db.execute(f"UPDATE {TABLE} SET expires_at='2000-01-01' WHERE contact_id='b'")
        self.assertEqual(self.inbound(self.update(invite))["advanced"], 0)
        self.assertEqual(self.invite()["status"], "expired")
        self.assertEqual(self.prepare().status_code, 200)
        invite = self.invite()
        graph = json.loads(json.dumps(MANUAL_GRAPH))
        graph["nodes"][1]["text"] = "Changed"
        with self.connect() as db:
            db.execute("UPDATE crm_campaign_technical_graph_v3 SET graph_json=? WHERE campaign_id='manual'", (json.dumps(graph),))
        self.assertEqual(self.inbound(self.update(invite))["status"], "blocked")
        self.assertEqual(self.invite()["reason"], "saved_graph_changed")

    def test_verified_webhook_and_opt_out_before_activation(self):
        self.setup_real_binding_and_memory()
        self.assertEqual(self.prepare().status_code, 200)
        update = self.update(self.invite())
        with self.assertRaises(PermissionError):
            accept_telegram_update(self.connect, update, configured_secret="real", received_secret="wrong")
        with self.connect() as db:
            db.execute("INSERT INTO crm_memory_facts VALUES('x','b','opt_out','no','test','x','today')")
        with patch("crm_telegram_intake_v1.excluded_ids", return_value=set()):
            result = accept_telegram_update(self.connect, update, configured_secret="real", received_secret="real")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(self.invite()["reason"], "contact_opted_out")

    def test_real_transport_keeps_generic_allowlist_and_sends_only_pinned_graph(self):
        # Load the actual sender function without importing unrelated optional
        # product/Google integrations from the large app router.
        import ast
        import hashlib
        import io
        import os
        import sys
        import urllib.request
        from pathlib import Path
        from types import SimpleNamespace
        from crm_telegram_bindings_v1 import ensure_bound
        from crm_telegram_outbox_v1 import (init_outbox, create_draft, approve, claim_send,
                                            finish_send, build_telegram_payload)
        self.setup_real_binding_and_memory()
        self.assertEqual(self.prepare().status_code, 200)
        self.assertEqual(self.inbound(self.update(self.invite()))["status"], "activated")
        db = self.connect()
        init_outbox(db)
        draft = create_draft(db, contact_id="b", destination_kind="bot", chat_id="11",
                             message_text="Not the campaign", created_by="operator")
        approve(db, draft_id=draft, operator_id="approver",
                expected_hash=hashlib.sha256(b"Not the campaign").hexdigest())
        db.close()
        source = (Path(__file__).resolve().parents[1]/"server/routes/crm_api_v1.py").read_text()
        function = next(x for x in ast.parse(source).body
                        if isinstance(x, ast.FunctionDef) and x.name == "_telegram_send_explicit")
        scope = dict(os=os, json=json, urllib=urllib, HTTPException=HTTPException,
                     db_connect=self.connect, ensure_bound=ensure_bound, claim_send=claim_send,
                     finish_send=finish_send, build_telegram_payload=build_telegram_payload)
        exec(compile(ast.Module(body=[function], type_ignores=[]), "<real transport>", "exec"), scope)
        sender = scope["_telegram_send_explicit"]
        fake = SimpleNamespace(_telegram_send_explicit=sender, TelegramOperatorIn=SimpleNamespace)
        requests = []
        def transport(req, **kwargs):
            requests.append(json.loads(req.data))
            return io.BytesIO(b'{"ok":true,"result":{"message_id":88}}')
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "", "CRM_INTERNAL_NOTIFY_CHAT_ID": ""}), \
                patch("urllib.request.urlopen", side_effect=transport), \
                patch.dict(sys.modules, {"routes.crm_api_v1": fake}):
            with self.assertRaises(HTTPException) as exc:
                sender(draft, SimpleNamespace(operator_id="sender"))
            self.assertEqual(exc.exception.status_code, 403)
            self.assertEqual(requests, [])
            result = self.client.post(self.base("manual")+"/graph-deliver-step", json={
                "contact_id": "b", "channel": "telegram", "event_type": "approved_delivery",
                "event_id": "test", "expected_revision": 1, "approved": True})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["status"], "completed")
            self.assertEqual(requests, [{"chat_id": "11", "text": "Hello"}])
            self.assertEqual(self.client.post(self.base("manual")+"/graph-deliver-step", json={
                "contact_id": "b", "channel": "telegram", "event_type": "approved_delivery",
                "event_id": "test-2", "expected_revision": 1, "approved": True}).status_code, 409)
            self.assertEqual(len(requests), 1)

    def test_another_active_scenario_prevents_new_launch(self):
        self.setup_real_binding_and_memory()
        self.assertEqual(self.prepare(("a",)).status_code, 200)
        item = next(x for x in self.audience("direct")["items"] if x["id"] == "a")
        self.assertFalse(item["can_prepare"])
        self.assertEqual(item["reason"], "another_active_scenario")


if __name__ == "__main__":
    unittest.main()
