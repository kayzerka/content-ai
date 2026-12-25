import unittest
from crm_course_report_invites_v1 import message
class ReportInvitationTests(unittest.TestCase):
    def test_message(self):
        report={'url':'https://docs.google.com/forms/d/e/test/viewform','code':'opaque'}
        self.assertIn('уроку 2',message(2,report))
        self.assertIn('Підсумковий',message(0,report))
        self.assertIn(report['url'],message(2,report))
        self.assertIn('opaque',message(2,report))
