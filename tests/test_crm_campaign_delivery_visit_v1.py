import unittest
from crm_campaign_graph_sessions_v1 import delivery_visit_revision

class DeliveryVisitTests(unittest.TestCase):
    def test_pause_resume_preserve_visit(self):
        self.assertEqual(delivery_visit_revision(5,[("resume","m","m"),("pause","m","m"),("approved_delivery","a","m")]),3)
    def test_loop_is_new_visit(self):
        self.assertEqual(delivery_visit_revision(7,[("operator_classification","b","m"),("pause","a","a")]),7)
    def test_release_preserves_visit(self):
        self.assertEqual(delivery_visit_revision(1,[("release_automation","m","m")]),0)
