import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from product_promotion_v1 import install, evaluate, create_draft


class ProductPromotionTests(unittest.TestCase):
    def test_policy_fail_closed(self):
        self.assertEqual(evaluate({})["next_step"], "review_scope")
        self.assertEqual(evaluate({"professional_scope_approved": True})["next_step"], "review_context")
        self.assertEqual(evaluate({
            "professional_scope_approved": True,
            "evidence_of_interest": True,
            "opted_out": True,
        })["next_step"], "stop")
        self.assertFalse(evaluate({
            "professional_scope_approved": True,
            "evidence_of_interest": True,
        })["send_allowed"])

    def test_install_idempotent_and_drafts_only(self):
        with sqlite3.connect(":memory:") as db:
            install(db)
            install(db)
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'promo_%'"
            )}
            self.assertEqual(len(tables), 7)
            decision = evaluate({
                "professional_scope_approved": True,
                "evidence_of_interest": True,
            })
            draft_id = create_draft(db, "test-contact", decision, "Тестова пропозиція")
            row = db.execute("SELECT status,channel FROM promo_action_drafts WHERE id=?", (draft_id,)).fetchone()
            self.assertEqual(row, ("draft", "internal"))
            with self.assertRaises(ValueError):
                create_draft(db, "test-contact", {"next_step": "stop"}, "Заборонено")


if __name__ == "__main__":
    unittest.main()
