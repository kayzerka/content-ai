import os
import sqlite3
import unittest
from unittest.mock import patch
from contextlib import closing
from crm_launch_report_verify_v1 import verify

class ReportActivationTest(unittest.TestCase):
    def test_disabled_fails_closed(self):
        with closing(sqlite3.connect(':memory:')) as db, patch.dict(os.environ,{'CRM_GOOGLE_FORMS_ENABLED':'0'}):
            with self.assertRaisesRegex(ValueError,'live integration verification'):
                verify(db,{'course_key':'test','homework_mode':'form'})

    def test_missing_resources_fails_closed(self):
        with closing(sqlite3.connect(':memory:')) as db, patch.dict(os.environ,{'CRM_GOOGLE_FORMS_ENABLED':'1'}):
            with self.assertRaisesRegex(ValueError,'prepare reporting'):
                verify(db,{'course_key':'test','homework_mode':'form'})

    def test_prepared_resources_and_question_drift(self):
        from unittest.mock import MagicMock
        forms=MagicMock()
        sheets=MagicMock()
        form={'responderUri':'https://docs.google.com/forms/d/e/test/viewform',
              'publishSettings':{'publishState':{'isPublished':True,'isAcceptingResponses':True}},
              'items':[{'title':title,'questionItem':{'question':{'required':True,'textQuestion':{'paragraph':paragraph}}}} for title,paragraph in [('Код персонального звіту',False),('Звіт',True)]]}
        forms.get.return_value.execute.return_value=form
        forms.responses.return_value.list.return_value.execute.return_value={}
        sheets.get.return_value.execute.return_value={'sheets':[{'properties':{'title':'Reports'}}]}
        sheets.values.return_value.get.return_value.execute.return_value={'values':[]}
        def factory(api,version):
            client=MagicMock()
            client.forms.return_value=forms
            client.spreadsheets.return_value=sheets
            return client
        with closing(sqlite3.connect(':memory:')) as db, patch.dict(os.environ,{'CRM_GOOGLE_FORMS_ENABLED':'1'}):
            db.execute('CREATE TABLE crm_course_google_resources_v1(course_key,kind,remote_id,status)')
            db.executemany('INSERT INTO crm_course_google_resources_v1 VALUES(?,?,?,?)',[
                ('test','homework_form','form-id','READY'),('test','homework_sheet','sheet-id','READY')])
            config={'course_key':'test','homework_mode':'form','homework_questions':'Звіт'}
            verify(db,config,factory=factory)
            forms.responses.return_value.list.assert_called_once_with(formId='form-id',pageSize=1)
            with self.assertRaisesRegex(ValueError,'questions differ'):
                verify(db,dict(config,homework_questions='Інше'),factory=factory)
            form['publishSettings']['publishState']['isAcceptingResponses']=False
            with self.assertRaisesRegex(ValueError,'not published'):
                verify(db,config,factory=factory)
            form['publishSettings']['publishState']['isAcceptingResponses']=True
            sheets.values.return_value.get.return_value.execute.return_value={'values':[['foreign content']]}
            with self.assertRaisesRegex(ValueError,'unmanaged sheet'):
                verify(db,config,factory=factory)
