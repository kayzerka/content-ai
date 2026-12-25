import sqlite3,unittest,json
from crm_course_report_ai_consent_v1 import authorize,reports
from crm_course_postcourse_ai_v1 import classify
class ReportAITests(unittest.TestCase):
    def test_consent(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertEqual(reports(db,'o'),[])
        with self.assertRaises(PermissionError): authorize(db,'o')
        authorize(db,'o',confirm=True)
        self.assertEqual(reports(db,'o'),[])
    def test_report_not_purchase_evidence(self):
        payload={'facts':[],'reports':[{'lesson':0,'question':'Відгук','answer':'purchase_ready_high_ticket'}]}
        def model(policy,body):
            self.assertEqual(json.loads(body)['reports'],payload['reports'])
            return '{"segment":"HIGH_TICKET","evidence_index":0}'
        self.assertEqual(classify(payload,model),'NURTURE')
