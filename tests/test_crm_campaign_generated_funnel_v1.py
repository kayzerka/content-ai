"""Campaign integration contract: isolated temporary SQLite, no client messages."""
import json
import os
from contextlib import contextmanager
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from fastapi import APIRouter, HTTPException
import funnel_core
from crm_campaign_funnel_integration_v1 import (
    GenerateFunnelInput, StageFunnelInput, register,
)
from crm_campaign_graph_sessions_v1 import StartSession, OperatorEvent


class GeneratedCampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = funnel_core.DB_PATH
        funnel_core.DB_PATH = str(Path(self.tmp.name) / "funnels.sqlite3")
        self.crm_path = str(Path(self.tmp.name) / "crm.sqlite3")
        self.approval_path = str(Path(self.tmp.name) / "approvals.sqlite3")
        db = self.db()
        db.executescript("""
            CREATE TABLE crm_marketing_campaign_drafts_v3 (
                id TEXT PRIMARY KEY,title TEXT,product_id TEXT,
                scenario TEXT,audience TEXT,goal TEXT,interest_product_id TEXT,
                channel TEXT,status TEXT,blocks_json TEXT,report_json TEXT,
                created_at TEXT,updated_at TEXT);
            CREATE TABLE crm_products(id TEXT PRIMARY KEY,name TEXT);
            CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,lifecycle TEXT);
            CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT);
            CREATE TABLE crm_telegram_bindings(
                contact_id TEXT,destination_kind TEXT,chat_id TEXT,business_connection_id TEXT);
        """)
        blocks = [{"title": str(i), "text": "Текст " + str(i)} for i in range(8)]
        db.execute(
            "INSERT INTO crm_marketing_campaign_drafts_v3 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("campaign1", "Тест Хорар", "horar", "first_sale", "all",
             "purchase", None, "all", "draft",
             json.dumps(blocks, ensure_ascii=False), "{}", "2026-11-24", "version1"))
        db.execute("INSERT INTO crm_products VALUES ('horar','Хорар — 5 питань')")
        db.execute("INSERT INTO crm_contacts VALUES ('contact1','cold')")
        db.execute("INSERT INTO crm_identities VALUES ('instagram','123456','contact1')")
        db.execute("INSERT INTO crm_telegram_bindings VALUES ('contact1','bot','123456','')")
        db.commit()
        db.close()
        router = APIRouter()
        register(router, lambda: None, self.db)
        self.build = next(r.endpoint for r in router.routes if r.path.endswith("/generate-funnel"))
        self.stage = next(r.endpoint for r in router.routes if r.path.endswith("/stage-funnel"))

    def db(self):
        con = sqlite3.connect(self.crm_path)
        con.row_factory = sqlite3.Row
        return con

    @contextmanager
    def temp_approvals(self):
        db = sqlite3.connect(self.approval_path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def tearDown(self):
        funnel_core.DB_PATH = self.old_db
        self.tmp.cleanup()

    def test_idempotent_generation_and_no_outbound(self):
        first = self.build("campaign1", GenerateFunnelInput(channel="telegram", delay_seconds=90))
        self.assertEqual(first["steps"], 5)
        self.assertFalse(first["outbound"])
        self.assertEqual(first["status"], "generated_paused")
        repeat = self.build("campaign1", GenerateFunnelInput(channel="telegram", delay_seconds=90))
        self.assertEqual(first["funnel_id"], repeat["funnel_id"])
        self.assertEqual(repeat["status"], "existing")
        funnel = funnel_core.get_funnel(first["funnel_id"])
        self.assertEqual(funnel["status"], "paused")
        self.assertEqual([s["step_type"] for s in funnel["steps"]],
                         ["send_message", "wait_delay", "send_message", "wait_delay", "send_cta"])
        self.assertEqual(len(funnel_core.list_funnels()), 1)

    def test_seven_day_editorial_plan_is_not_sent_as_message(self):
        db = self.db()
        blocks = json.loads(db.execute(
            "SELECT blocks_json FROM crm_marketing_campaign_drafts_v3 WHERE id='campaign1'"
        ).fetchone()[0])
        blocks[4]["text"] = (
            "День 1: Пост в Instagram про основи хорарної астрології.\\n"
            "День 2: Stories з прикладом питання.\\n"
            "День 3: Reels з відгуком клієнта.\\n"
            "День 4: Пост про 5 питань.\\n"
            "День 5: Stories з поясненням.\\n"
            "День 6: Reels про переваги.\\n"
            "День 7: Пост з підсумком."
        )
        db.execute(
            "UPDATE crm_marketing_campaign_drafts_v3 SET blocks_json=? WHERE id='campaign1'",
            (json.dumps(blocks, ensure_ascii=False),)
        )
        db.commit()
        db.close()
        result = self.build("campaign1", GenerateFunnelInput(channel="instagram", delay_seconds=60))
        self.assertEqual(result["steps"], 3)
        funnel = funnel_core.get_funnel(result["funnel_id"])
        self.assertEqual([s["step_type"] for s in funnel["steps"]],
                         ["send_message", "wait_delay", "send_cta"])
        self.assertEqual(funnel["steps"][1]["config"]["delay_seconds"], 60)
        self.assertIn("День 7", funnel["config"]["editorial_publication_plan"])
        self.assertFalse(funnel["config"]["publication_plan_outbound"])
        for step in funnel["steps"]:
            self.assertNotIn("День 1", step["config"].get("text", ""))
        repeated = self.build("campaign1", GenerateFunnelInput(channel="instagram", delay_seconds=60))
        self.assertEqual(repeated["status"], "existing")

    def test_operator_instruction_becomes_client_copy_and_publication_tasks(self):
        db = self.db()
        blocks = json.loads(db.execute(
            "SELECT blocks_json FROM crm_marketing_campaign_drafts_v3 WHERE id='campaign1'"
        ).fetchone()[0])
        blocks[3]["text"] = 'Скрипт: "Привіт! Наш спеціаліст допоможе вам."'
        blocks[4]["text"] = (
            "День 1: Пост про хорар\\n"
            "День 2: Stories про питання\\n"
            "День 3: Reels з прикладом"
        )
        blocks[6]["text"] = (
            'Запросіть потенційних клієнтів до діалогу: '
            '"Як тобі ідея попрацювати разом?" '
            'Це відкриває можливість для взаємодії.'
        )
        db.execute("UPDATE crm_marketing_campaign_drafts_v3 SET blocks_json=? WHERE id='campaign1'",
                   (json.dumps(blocks, ensure_ascii=False),))
        db.commit()
        db.close()
        result = self.build("campaign1", GenerateFunnelInput(channel="instagram", delay_seconds=60))
        funnel = funnel_core.get_funnel(result["funnel_id"])
        self.assertEqual(result["steps"], 3)
        self.assertEqual(len(funnel["config"]["publication_tasks"]), 3)
        self.assertEqual([t["format"] for t in funnel["config"]["publication_tasks"]],
                         ["post", "stories", "reels"])
        self.assertTrue(all(not t["publish_automatically"]
                            for t in funnel["config"]["publication_tasks"]))
        texts = [step["config"].get("text", "") for step in funnel["steps"]]
        self.assertNotIn("Наш спеціаліст", texts[0])
        self.assertIn("Хорар — 5 питань", texts[0])
        self.assertNotIn("[AI TEST V3]", texts[0])
        self.assertNotIn("Запросіть", texts[-1])
        self.assertIn("напишіть мені", texts[-1])
        self.assertNotIn("[AI TEST V3]", texts[-1])

    def test_selected_verified_telegram_contact_stages_only(self):
        built = self.build("campaign1", GenerateFunnelInput(channel="telegram", delay_seconds=0))
        captured = []
        def no_network(run_id, snapshot):
            captured.append(snapshot)
            return {"status": "pending", "notified": True}
        with patch("crm_outbox_telegram_bridge_v1.stage_campaign_and_notify", side_effect=no_network), \
             patch("crm_outbox_telegram_bridge_v1._run_db", side_effect=self.temp_approvals), \
             patch("funnel_core.send_telegram_message", side_effect=AssertionError("must not send")):
            result = self.stage("campaign1", StageFunnelInput(
                channel="telegram", contact_ids=["contact1"],
                expected_updated_at="version1", confirm=True))
        self.assertEqual(result["recipients"], 1)
        self.assertEqual(result["status"], "pending")
        self.assertFalse(result["outbound_to_customers"])
        self.assertEqual(captured[0]["audience"], ["123456"])
        self.assertEqual(captured[0]["channel"], "telegram")
        self.assertEqual(captured[0]["source"], "generated_campaign_v1")
        self.assertEqual(captured[0]["generated_campaign_id"], "campaign1")
        self.assertEqual(funnel_core.get_funnel(built["funnel_id"])["status"], "active")
        contact = funnel_core.get_contact_by_external(built["funnel_id"], "telegram", "123456")
        self.assertIsNotNone(contact)
        self.assertEqual(contact["current_step"], 1)

    def test_saved_canvas_is_authoritative_and_cannot_generate_legacy_funnel(self):
        db = self.db()
        db.execute(
            "CREATE TABLE crm_campaign_technical_graph_v3 "
            "(campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        graph = {
            "nodes": [
                {"id": "campaign_0", "kind": "message", "text": "Edited first contact"},
                {"id": "campaign_1", "kind": "wait", "text": "Await reply"},
                {"id": "campaign_5", "kind": "message", "text": "Edited CTA"},
                {"id": "campaign_6", "kind": "end", "text": "Done"},
            ],
            "edges": [
                {"from": "campaign_0", "to": "campaign_1", "label": "sent"},
                {"from": "campaign_1", "to": "campaign_5", "label": "reply"},
                {"from": "campaign_5", "to": "campaign_6", "label": "done"},
            ],
        }
        db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES (?,?,?)",
                   ("campaign1", json.dumps(graph), "2026-11-24"))
        db.commit()
        db.close()
        with self.assertRaises(HTTPException) as error:
            self.build("campaign1", GenerateFunnelInput(
                channel="instagram", delay_seconds=60))
        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("visual_graph_is_not_linear_funnel", str(error.exception.detail))
        self.assertEqual(len(funnel_core.list_funnels()), 0)

    def test_saved_branching_graph_blocks_linear_staging(self):
        self.build("campaign1", GenerateFunnelInput(channel="telegram", delay_seconds=0))
        graph = {
            "nodes": [
                {"id": "campaign_0", "kind": "message", "text": "Hello"},
                {"id": "campaign_1", "kind": "wait", "text": "Await reply"},
                {"id": "campaign_2", "kind": "branch", "text": "Interested?"}
            ],
            "edges": [
                {"from": "campaign_0", "to": "campaign_1"},
                {"from": "campaign_1", "to": "campaign_2"}
            ]
        }
        db = self.db()
        db.execute(
            "CREATE TABLE crm_campaign_technical_graph_v3 "
            "(campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO crm_campaign_technical_graph_v3 VALUES (?, ?, ?)",
            ("campaign1", json.dumps(graph), "2026-11-24")
        )
        db.commit()
        db.close()
        with patch("funnel_core.send_telegram_message",
                   side_effect=AssertionError("must not send")):
            with self.assertRaises(HTTPException) as error:
                self.stage("campaign1", StageFunnelInput(
                    channel="telegram", contact_ids=["contact1"],
                    expected_updated_at="version1", confirm=True))
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(error.exception.detail,
                         "visual_graph_requires_branch_aware_worker_before_staging")

    def test_saved_edge_only_graph_blocks_linear_staging(self):
        self.build("campaign1", GenerateFunnelInput(channel="telegram", delay_seconds=0))
        db = self.db()
        db.execute(
            "CREATE TABLE crm_campaign_technical_graph_v3 "
            "(campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        graph = {
            "nodes": [
                {"id": "campaign_0", "kind": "message", "text": "Hello"},
                {"id": "campaign_5", "kind": "message", "text": "CTA"}
            ],
            "edges": [{"from": "campaign_0", "to": "campaign_5"}]
        }
        db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES (?,?,?)",
                   ("campaign1", json.dumps(graph), "2026-11-24"))
        db.commit()
        db.close()
        with self.assertRaises(HTTPException) as error:
            self.stage("campaign1", StageFunnelInput(
                channel="telegram", contact_ids=["contact1"],
                expected_updated_at="version1", confirm=True))
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(error.exception.detail,
                         "visual_graph_edges_not_supported_by_linear_worker")

    def test_graph_session_persists_and_deduplicates_approved_transition(self):
        db = self.db()
        db.execute(
            "CREATE TABLE crm_campaign_technical_graph_v3 "
            "(campaign_id TEXT PRIMARY KEY, graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        graph = {
            "nodes": [
                {"id": "campaign_0", "kind": "message", "text": "Hello"},
                {"id": "campaign_1", "kind": "wait", "text": "Await reply"},
                {"id": "campaign_2", "kind": "end", "text": "Stop"}
            ],
            "edges": [
                {"from": "campaign_0", "to": "campaign_1", "label": "sent"},
                {"from": "campaign_1", "to": "campaign_2", "label": "inbound"}
            ]
        }
        db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES (?,?,?)",
                   ("campaign1", json.dumps(graph), "2026-11-24"))
        db.commit()
        db.close()
        router = APIRouter()
        register(router, lambda: None, self.db)
        start = next(r.endpoint for r in router.routes
                     if r.path.endswith("/graph-sessions") and "POST" in r.methods)
        apply = next(r.endpoint for r in router.routes
                     if r.path.endswith("/graph-events"))
        read = next(r.endpoint for r in router.routes
                    if r.path.endswith("/graph-sessions/{contact_id}"))
        created = start("campaign1", StartSession(
            contact_id="contact1", channel="telegram", confirm=True))
        self.assertEqual(created["status"], "awaiting_operator_approval")
        with self.assertRaises(HTTPException) as error:
            apply("campaign1", OperatorEvent(
                contact_id="contact1", channel="telegram", event_id="inbound1",
                event_type="verified_inbound", expected_revision=0, approved=True))
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            apply("campaign1", OperatorEvent(
                contact_id="contact1", channel="telegram", event_id="approval1",
                event_type="approved_delivery", expected_revision=0, approved=False))
        advanced = apply("campaign1", OperatorEvent(
            contact_id="contact1", channel="telegram", event_id="approval1",
            event_type="approved_delivery", expected_revision=0, approved=True))
        self.assertEqual(advanced["node_id"], "campaign_1")
        self.assertEqual(advanced["revision"], 1)
        duplicate = apply("campaign1", OperatorEvent(
            contact_id="contact1", channel="telegram", event_id="approval1",
            event_type="approved_delivery", expected_revision=0, approved=True))
        self.assertTrue(duplicate["duplicate"])
        persisted = read("campaign1", "contact1", "telegram")
        self.assertEqual(persisted["node_id"], "campaign_1")
        self.assertEqual(persisted["revision"], 1)

    def test_scenario_overview_separates_saved_graph_and_legacy_funnel(self):
        original = self.build(
            "campaign1", GenerateFunnelInput(channel="instagram", delay_seconds=60)
        )
        graph = {
            "nodes": [
                {"id": "campaign_0", "kind": "message", "text": "First"},
                {"id": "campaign_1", "kind": "wait"},
                {"id": "campaign_2", "kind": "branch"},
                {"id": "campaign_3", "kind": "message", "text": "Answer"},
                {"id": "campaign_4", "kind": "end"}
            ],
            "edges": [
                {"from": "campaign_0", "to": "campaign_1", "label": "sent"},
                {"from": "campaign_1", "to": "campaign_2", "label": "received"},
                {"from": "campaign_2", "to": "campaign_3", "label": "yes"},
                {"from": "campaign_2", "to": "campaign_4", "label": "no"},
                {"from": "campaign_3", "to": "campaign_4", "label": "finish"}
            ]
        }
        db = self.db()
        db.execute("CREATE TABLE crm_campaign_technical_graph_v3 "
                   "(campaign_id TEXT PRIMARY KEY, graph_json TEXT, updated_at TEXT)")
        db.execute("INSERT INTO crm_campaign_technical_graph_v3 VALUES (?,?,?)",
                   ("campaign1", json.dumps(graph), "2026-11-24"))
        db.commit()
        db.close()
        router = APIRouter()
        register(router, lambda: None, self.db)
        overview = next(
            route.endpoint for route in router.routes
            if route.path.endswith("/scenario-overview")
        )
        data = overview("campaign1")
        self.assertEqual(data["graph_source"], "saved")
        self.assertEqual(data["graph_validation"], "valid")
        self.assertEqual(data["graph"]["node_count"], 5)
        self.assertEqual(data["graph"]["edge_count"], 5)
        self.assertEqual(data["legacy_funnels"][0]["funnel_id"], original["funnel_id"])
        self.assertTrue(data["legacy_funnels"][0]["outdated_for_saved_graph"])
        self.assertFalse(data["legacy_funnels"][0]["authoritative"])
        self.assertFalse(data["outbound"])
        self.assertEqual(funnel_core.get_funnel(original["funnel_id"])["status"], "paused")

    def test_instagram_never_manufactures_consent(self):
        self.build("campaign1", GenerateFunnelInput(channel="instagram", delay_seconds=90))
        with patch.dict(os.environ, {"META_OUTBOUND_ALLOWED_RECIPIENTS": "123456"}):
            with self.assertRaises(HTTPException) as error:
                self.stage("campaign1", StageFunnelInput(
                    channel="instagram", contact_ids=["contact1"],
                    expected_updated_at="version1", confirm=True))
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(error.exception.detail, "instagram_consent_not_verified_for_funnel")


if __name__ == "__main__":
    unittest.main()
