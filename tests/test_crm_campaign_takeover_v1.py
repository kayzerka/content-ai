import sqlite3
import unittest
from crm_graph_takeover_v1 import blocked, hold_if_specialist, release

class TakeoverTests(unittest.TestCase):
    def test_persistent_channel_scope(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertFalse(blocked(db,"c","telegram"))
        hold_if_specialist(db,"c","telegram","message")
        self.assertFalse(blocked(db,"c","telegram"))
        hold_if_specialist(db,"c","telegram","human_handoff")
        hold_if_specialist(db,"c","telegram","manual_sale")
        self.assertTrue(blocked(db,"c","telegram"))
        self.assertFalse(blocked(db,"c","instagram"))
        self.assertFalse(blocked(db,"other","telegram"))

    def test_release_requires_all_specialist_stages_completed(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE crm_campaign_graph_sessions_v1(contact_id TEXT, channel TEXT, status TEXT)")
        db.executemany("INSERT INTO crm_campaign_graph_sessions_v1 VALUES (?,?,?)", [
            ("c","telegram","completed"), ("c","telegram","paused:awaiting_specialist"),
            ("c","instagram","awaiting_specialist")])
        hold_if_specialist(db,"c","telegram","human_handoff")
        hold_if_specialist(db,"c","instagram","manual_sale")
        with self.assertRaisesRegex(ValueError,"specialist_stage_still_active"):
            release(db,"c","telegram")
        self.assertTrue(blocked(db,"c","telegram"))
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET status='completed' WHERE channel='telegram'")
        self.assertTrue(release(db,"c","telegram"))
        self.assertFalse(blocked(db,"c","telegram"))
        self.assertTrue(blocked(db,"c","instagram"))
        self.assertFalse(release(db,"c","telegram"))

    def test_hold_survives_reopen_and_rollback(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "crm.sqlite"
            db = sqlite3.connect(path)
            hold_if_specialist(db,"c","telegram","human_handoff")
            db.commit()
            db.close()
            db = sqlite3.connect(path)
            try:
                self.assertTrue(blocked(db,"c","telegram"))
                db.execute("BEGIN IMMEDIATE")
                hold_if_specialist(db,"other","telegram","manual_sale")
                db.rollback()
                self.assertFalse(blocked(db,"other","telegram"))
                self.assertTrue(blocked(db,"c","telegram"))
            finally:
                db.close()
