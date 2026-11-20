"""Regression tests: Instagram usernames enrich ID-only CRM contacts safely."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_core_v1 import connect
from crm_instagram_ingest import ingest_instagram_event


class InstagramContactNameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.sqlite"
        db = connect(self.path)
        db.close()

    def ingest(self, event, username=""):
        return ingest_instagram_event(
            external_user_id="123456", external_event_id=event,
            event_type="comment", username=username, crm_path=self.path)

    def name(self):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT display_name FROM crm_contacts").fetchone()[0]

    def test_late_username_enriches_existing_contact(self):
        first = self.ingest("event-1")
        self.assertEqual(self.name(), "")
        later = self.ingest("event-2", "real_handle")
        self.assertEqual(first["contact_id"], later["contact_id"])
        self.assertEqual(self.name(), "real_handle")

    def test_no_overwrite_of_known_name(self):
        self.ingest("event-1", "first_handle")
        self.ingest("event-2", "other_handle")
        self.assertEqual(self.name(), "first_handle")

    def test_placeholder_not_accepted_as_name(self):
        self.ingest("event-1", "instagram:123456")
        self.assertEqual(self.name(), "")

    def test_duplicate_event_is_idempotent(self):
        self.ingest("event-1")
        self.ingest("event-1", "new_handle")
        self.assertEqual(self.name(), "")


if __name__ == "__main__":
    unittest.main()
