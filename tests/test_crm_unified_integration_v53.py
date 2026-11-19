import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_growth_v1 import init_growth
from crm_growth_v2 import init_v2, request_review, transition as plan_transition
from crm_unified_execution_v51 import init as init_actions, create, transition as action_transition
from crm_unified_reporting_v52 import report

class UnifiedV53Integration(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY)")
        self.db.execute("CREATE TABLE crm_products(id TEXT PRIMARY KEY)")
        self.db.execute("INSERT INTO crm_contacts VALUES('contact-A')")
        self.db.execute("INSERT INTO crm_contacts VALUES('contact-B')")
        init_v2(self.db)
        init_actions(self.db)
        self.db.execute("""INSERT INTO crm_growth_plans_v1
            (id,contact_id,product_id,segment,status,rationale,evidence_json,steps_json,created_at,updated_at)
            VALUES ('plan-A','contact-A',NULL,'warm','DRAFT','test','{}','[]','2026-01-01','2026-01-01')""")
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def approve_plan(self):
        request_review(self.db, "plan-A")
        return plan_transition(self.db, "plan-A", "APPROVE", "operator-1")

    def test_full_lifecycle_and_evidence(self):
        self.approve_plan()
        action = create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-1", "operator-1")
        action_transition(self.db, action["id"], "APPROVE", "operator-2")
        action_transition(self.db, action["id"], "EXECUTE", "operator-2")
        result = report(self.db, "plan-A")
        self.assertEqual(result["plan"]["contact_id"], "contact-A")
        self.assertEqual(result["plan"]["status"], "APPROVED")
        self.assertEqual(result["action_counts"]["EXECUTED"], 1)
        self.assertEqual(len(result["approval_records"]), 1)
        self.assertTrue(result["integrity"]["ok"])
        self.assertFalse(result["external_execution_verified"])

    def test_no_action_before_plan_approval(self):
        with self.assertRaisesRegex(ValueError, "plan_not_approved"):
            create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-2", "operator-1")

    def test_rejected_plan_cannot_execute(self):
        plan_transition(self.db, "plan-A", "REJECT", "operator-1")
        with self.assertRaisesRegex(ValueError, "plan_not_approved"):
            create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-3", "operator-1")
        self.assertEqual(report(self.db, "plan-A")["action_counts"]["EXECUTED"], 0)

    def test_idempotent_action_and_event_count(self):
        self.approve_plan()
        a = create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-4", "operator-1")
        b = create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-4", "operator-1")
        self.assertEqual(a["id"], b["id"])
        self.assertTrue(b["idempotent"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM crm_unified_action_events_v51").fetchone()[0], 1)

    def test_external_send_rejected(self):
        self.approve_plan()
        with self.assertRaisesRegex(ValueError, "unsupported_action_type"):
            create(self.db, "plan-A", "SEND_TELEGRAM", "once-5", "operator-1")

    def test_evidence_report_is_read_only(self):
        self.approve_plan()
        before = self.db.total_changes
        result = report(self.db, "plan-A")
        self.assertEqual(before, self.db.total_changes)
        self.assertTrue(result["read_only"])
        self.assertEqual(result["customer_messages_sent_by_v52"], 0)

    def test_contact_mismatch_detected(self):
        self.approve_plan()
        action = create(self.db, "plan-A", "REVIEW_EVIDENCE", "once-6", "operator-1")
        self.db.execute("UPDATE crm_unified_actions_v51 SET contact_id='contact-B' WHERE id=?", (action["id"],))
        result = report(self.db, "plan-A")
        self.assertFalse(result["integrity"]["ok"])
        self.assertIn(action["id"], result["integrity"]["contact_mismatch_action_ids"])

if __name__ == "__main__":
    unittest.main()
