import sqlite3
import unittest
from crm_graph_takeover_v1 import blocked, hold_if_specialist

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
