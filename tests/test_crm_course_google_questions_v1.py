import sqlite3,unittest
from unittest.mock import Mock
from crm_course_google_questions_v1 import configure

class GoogleQuestionsTests(unittest.TestCase):
    def test_create_and_preserve_existing(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE crm_course_google_resources_v1(course_key,kind,remote_id,status); INSERT INTO crm_course_google_resources_v1 VALUES('k','homework_form','f','READY');")
        forms=Mock()
        api=forms.forms.return_value
        items=[{'title':'Код персонального звіту','questionItem':{'question':{'required':True,'textQuestion':{'paragraph':False}}}},{'title':'Що виконано?','questionItem':{'question':{'required':True,'textQuestion':{'paragraph':True}}}}]
        api.get.return_value.execute.side_effect=[{'revisionId':'r'}, {'items':items}, {'items':items}]
        q=[{'title':'Що виконано?'}]
        configure(db,'k','homework_form',q,confirm=True,forms=forms)
        configure(db,'k','homework_form',q,confirm=True,forms=forms)
        self.assertEqual(api.batchUpdate.call_count,1)
        self.assertEqual(api.batchUpdate.call_args.kwargs['body']['writeControl']['requiredRevisionId'],'r')
