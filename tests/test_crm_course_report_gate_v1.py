import sqlite3,unittest
from crm_course_report_gate_v1 import ready,launch_order
class ReportGateTests(unittest.TestCase):
    def test_feedback_required(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertTrue(ready(db,'a'))
        db.execute('CREATE TABLE crm_launch_reporting_v1(order_id,feedback_mode)')
        db.execute("INSERT INTO crm_launch_reporting_v1 VALUES('a','form')")
        self.assertFalse(ready(db,'a'))
        self.assertTrue(ready(db,'b'))
        db.execute('CREATE TABLE crm_course_report_receipts_v1(order_id,lesson_no)')
        db.execute("INSERT INTO crm_course_report_receipts_v1 VALUES('a',1)")
        self.assertFalse(ready(db,'a'))
        db.execute("INSERT INTO crm_course_report_receipts_v1 VALUES('a',0)")
        self.assertTrue(ready(db,'a'))
    def test_launch_scope(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertFalse(launch_order(db,'a'))
        db.execute('CREATE TABLE crm_launch_orders_v1(order_id)')
        db.execute("INSERT INTO crm_launch_orders_v1 VALUES('a')")
        self.assertTrue(launch_order(db,'a'))
        self.assertFalse(launch_order(db,'b'))
