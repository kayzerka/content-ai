import sqlite3,unittest
from unittest.mock import MagicMock
from crm_course_report_codes_v1 import issue,resolve

class ReportCodesTests(unittest.TestCase):
    def test_scope_and_idempotency(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_enrollments_v1(order_id,course_key,status);
        INSERT INTO crm_course_enrollments_v1 VALUES('o','c','PENDING_DELIVERY');
        CREATE TABLE crm_launch_reporting_v1(order_id,homework_mode,feedback_mode);
        INSERT INTO crm_launch_reporting_v1 VALUES('o','form','form');
        CREATE TABLE crm_course_google_resources_v1(course_key,kind,remote_id,status);
        INSERT INTO crm_course_google_resources_v1 VALUES('c','homework_form','f','READY');
        CREATE TABLE crm_course_delivery_v1(order_id,step,status);
        INSERT INTO crm_course_delivery_v1 VALUES('o','LESSON_1','PUBLISHED');
        """)
        forms=MagicMock()
        forms.forms().get().execute.return_value={'responderUri':'https://docs.google.com/forms/d/e/test/viewform','items':[{'title':'Код персонального звіту'}]}
        a=issue(db,'o',1,forms=forms)
        self.assertEqual(a,issue(db,'o',1,forms=forms))
        self.assertEqual(resolve(db,'f',a['code']),('o',1))
        self.assertIsNone(resolve(db,'other',a['code']))
        with self.assertRaises(ValueError): issue(db,'o',2,forms=forms)
        with self.assertRaises(ValueError): issue(db,'o',0,forms=forms)
