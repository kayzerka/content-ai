import sqlite3,unittest
from unittest.mock import Mock
from crm_course_google_publish_v1 import publish

class PublishTest(unittest.TestCase):
    def test_publish_verify_and_repeat(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE crm_course_google_resources_v1(course_key,kind,remote_id,status); INSERT INTO crm_course_google_resources_v1 VALUES('c','feedback_form','f','READY');")
        forms=Mock()
        api=forms.forms.return_value
        draft={'items':[{'title':'Код персонального звіту','questionItem':{'question':{'required':True}}},{'title':'Відгук'}]}
        live=dict(draft,responderUri='https://docs.google.com/forms/d/e/test/viewform',publishSettings={'publishState':{'isPublished':True,'isAcceptingResponses':True}})
        api.get.return_value.execute.side_effect=[draft,live,live,draft,draft]
        with self.assertRaises(PermissionError): publish(db,'c','feedback_form',forms=forms)
        self.assertEqual(publish(db,'c','feedback_form',confirm=True,forms=forms)['status'],'PUBLISHED')
        publish(db,'c','feedback_form',confirm=True,forms=forms)
        self.assertEqual(api.setPublishSettings.call_count,1)
        with self.assertRaisesRegex(ValueError,'not verified'): publish(db,'c','feedback_form',confirm=True,forms=forms)
