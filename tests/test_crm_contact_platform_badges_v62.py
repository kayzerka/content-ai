"""Contact platform routing metadata must be identity-derived, never permission to send."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_core_v1 import connect, ingest_lead, list_contacts

class PlatformBadgesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = connect(Path(self.tmp.name) / "crm.sqlite")
        self.addCleanup(self.db.close)

    def test_instagram_badge(self):
        ingest_lead(self.db, platform="instagram", external_id="ig1", event_id="e1",
                    display_name="Example", event_type="reaction")
        rows = list_contacts(self.db, "cold")
        self.assertEqual(rows[0]["platforms"], ["instagram"])
        self.assertEqual(rows[0]["preferred_platform"], "instagram")
        self.assertFalse(rows[0]["outbound_authorized"])

    def test_telegram_user_badge(self):
        ingest_lead(self.db, platform="telegram_user", external_id="tg1", event_id="e2",
                    display_name="Example", event_type="reaction")
        rows = list_contacts(self.db, "cold")
        self.assertEqual(rows[0]["platforms"], ["telegram"])
        self.assertFalse(rows[0]["outbound_authorized"])

    def test_no_raw_external_ids_in_platform_metadata(self):
        ingest_lead(self.db, platform="instagram", external_id="private-id", event_id="e3",
                    display_name="Example", event_type="reaction")
        row = list_contacts(self.db, "cold")[0]
        self.assertNotIn("private-id", str(row["platforms"]))
        self.assertNotIn("external_id", row)

if __name__ == "__main__":
    unittest.main()
