import sqlite3
import unittest
from crm_course_postcourse_reassessment_v1 import reopen_assessment

class ReassessmentTest(unittest.TestCase):
    def test_archive_and_reopen(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,status,segment);
        CREATE TABLE crm_course_postcourse_runs_v1(order_id,run_id,campaign_id,status);
        CREATE TABLE crm_course_postcourse_selection_v1(order_id,segment,product_id);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        INSERT INTO crm_course_postcourse_v1 VALUES('o','c','FUNNEL_STAGED','NURTURE');
        INSERT INTO crm_course_postcourse_runs_v1 VALUES('o','r','campaign','STAGED');
        INSERT INTO crm_course_postcourse_selection_v1 VALUES('o','NURTURE',NULL);
        """)
        with self.assertRaises(ValueError):
            reopen_assessment(db,'o',actor='operator',evidence_ref='feedback')
        db.execute("UPDATE crm_course_postcourse_v1 SET status='STOPPED_REASSESS'")
        db.execute("UPDATE crm_course_postcourse_runs_v1 SET status='STOPPED_REASSESS'")
        db.commit()
        self.assertEqual(reopen_assessment(db,'o',actor='operator',evidence_ref='feedback'),'PENDING_ASSESSMENT')
        self.assertEqual(db.execute("SELECT run_id FROM crm_course_postcourse_history_v1").fetchone()[0],'r')
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_course_postcourse_runs_v1").fetchone()[0],0)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_course_postcourse_selection_v1").fetchone()[0],0)
        with self.assertRaises(ValueError):
            reopen_assessment(db,'o',actor='operator',evidence_ref='feedback')
