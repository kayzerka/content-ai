import sqlite3
import unittest
from unittest.mock import patch, Mock
from crm_course_postcourse_assessment_v1 import assess

class AssessmentTest(unittest.TestCase):
    def test_evidence_and_optout(self):
        db=sqlite3.connect(':memory:')
        db.execute("CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,course_key,mode,engagement_status,status,segment)")
        db.execute("CREATE TABLE crm_memory_facts(contact_id,kind)")
        for order in ('a','b','c'):
            db.execute("INSERT INTO crm_course_postcourse_v1 VALUES(?,?,'course','INDIVIDUAL','UNKNOWN','PENDING_ASSESSMENT',NULL)",(order,order))
        db.execute("INSERT INTO crm_memory_facts VALUES('c','opt_out')")
        db.commit()
        classifier=Mock(return_value='HIGH_TICKET')
        with patch('crm_course_postcourse_assessment_v1.context',return_value={'facts':[],'previous_recommendations':[]}):
            assess(db,'a',classifier=classifier)
            assess(db,'c',classifier=classifier)
        classifier.assert_not_called()
        with patch('crm_course_postcourse_assessment_v1.context',return_value={'facts':[{'kind':'need','value':'consultation'}],'previous_recommendations':[]}):
            assess(db,'b',classifier=classifier)
            assess(db,'b',classifier=classifier)
        classifier.assert_called_once()
        self.assertEqual(db.execute("SELECT segment,status FROM crm_course_postcourse_v1 ORDER BY order_id").fetchall(),[('NURTURE','PENDING_PRODUCT_SELECTION'),('HIGH_TICKET','PENDING_PRODUCT_SELECTION'),(None,'BLOCKED_OPT_OUT')])
        db.close()
