import sqlite3,unittest
from unittest.mock import MagicMock,patch
from crm_course_report_sync_v1 import sync,received,answers_for_order

class ReportSyncTests(unittest.TestCase):
    @patch.dict('os.environ',{'CRM_GOOGLE_FORMS_ENABLED':'1'})
    def test_import(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_google_resources_v1(remote_id,kind,status);
        INSERT INTO crm_course_google_resources_v1 VALUES('f','homework_form','READY');
        CREATE TABLE crm_course_report_codes_v1(order_id,lesson_no,form_id,code);
        INSERT INTO crm_course_report_codes_v1 VALUES('o',1,'f','secret');
        CREATE TABLE crm_course_enrollments_v1(order_id,status);
        INSERT INTO crm_course_enrollments_v1 VALUES('o','PENDING_DELIVERY');
        """)
        forms=MagicMock()
        forms.forms().get().execute.return_value={'items':[{'title':'Код персонального звіту','questionItem':{'question':{'questionId':'q'}}},{'title':'Відгук','questionItem':{'question':{'questionId':'a1'}}}]}
        def response(i,code):
            return {'responseId':i,'lastSubmittedTime':'2026-12-25T10:00:00Z','answers':{'q':{'textAnswers':{'answers':[{'value':code}]}},'a1':{'textAnswers':{'answers':[{'value':'Корисно'}]}}}}
        forms.forms().responses().list().execute.return_value={'responses':[response('a','secret'),response('b','wrong')]}
        self.assertFalse(received(db,'o',1))
        self.assertEqual(sync(db,'f',forms=forms),1)
        self.assertEqual(sync(db,'f',forms=forms),0)
        self.assertTrue(received(db,'o',1))
        self.assertFalse(received(db,'o',2))
        self.assertEqual(answers_for_order(db,'o',1)[0]['answers'],[{'question_id':'a1','title':'Відгук','values':['Корисно']}])
        self.assertEqual(answers_for_order(db,'other',1),[])
        self.assertEqual(len(answers_for_order(db,'o',1)),1)
