import sqlite3,unittest
from unittest.mock import Mock
from crm_course_google_resources_v1 import provision

class CourseGoogleResourcesTests(unittest.TestCase):
    def test_folder_and_children_idempotent(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        drive,forms=Mock(),Mock()
        create=drive.files.return_value.create
        create.return_value.execute.side_effect=[{'id':str(i)} for i in range(5)]
        forms.forms.return_value.create.return_value.execute.side_effect=[{'formId':'f1'},{'formId':'f2'}]
        drive.files.return_value.get.return_value.execute.return_value={'parents':['root']}
        drive.files.return_value.update.return_value.execute.return_value={'parents':['1']}
        with self.assertRaises(PermissionError): provision(db,'k','Course',drive=drive,forms=forms)
        first=provision(db,'k','Course',confirm=True,drive=drive,forms=forms,homework=True,feedback=True)
        self.assertEqual(first,provision(db,'k','Course',confirm=True,drive=drive,forms=forms,homework=True,feedback=True))
        self.assertEqual(create.call_count,4)
        self.assertEqual(forms.forms.return_value.create.call_count,2)
        self.assertEqual(create.call_args_list[1].kwargs['body']['parents'],['0'])
        for call in create.call_args_list[2:]:
            self.assertEqual(call.kwargs['body']['parents'],['1'])
        self.assertEqual(drive.files.return_value.update.call_count,2)

    def test_optional_resources(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        drive,forms=Mock(),Mock()
        create=drive.files.return_value.create
        create.return_value.execute.side_effect=[{'id':str(i)} for i in range(3)]
        forms.forms.return_value.create.return_value.execute.return_value={'formId':'f'}
        drive.files.return_value.get.return_value.execute.return_value={'parents':[]}
        drive.files.return_value.update.return_value.execute.return_value={'parents':['1']}
        self.assertEqual(provision(db,'k','Course',confirm=True,drive=drive,forms=forms),{})
        self.assertEqual(create.call_count,0)
        result=provision(db,'k','Course',confirm=True,drive=drive,forms=forms,feedback=True)
        self.assertEqual(set(result),{'folder','feedback_form','feedback_sheet'})
        self.assertEqual(create.call_count,3)
        self.assertEqual(forms.forms.return_value.create.call_count,1)
