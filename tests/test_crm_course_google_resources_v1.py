import sqlite3,unittest
from unittest.mock import Mock
from crm_course_google_resources_v1 import provision

class CourseGoogleResourcesTests(unittest.TestCase):
    def test_folder_and_children_idempotent(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        drive=Mock()
        create=drive.files.return_value.create
        create.return_value.execute.side_effect=[{'id':str(i)} for i in range(5)]
        with self.assertRaises(PermissionError): provision(db,'k','Course',drive=drive)
        first=provision(db,'k','Course',confirm=True,drive=drive,homework=True,feedback=True)
        self.assertEqual(first,provision(db,'k','Course',confirm=True,drive=drive,homework=True,feedback=True))
        self.assertEqual(create.call_count,5)
        for call in create.call_args_list[1:]:
            self.assertEqual(call.kwargs['body']['parents'],['0'])

    def test_optional_resources(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        drive=Mock()
        create=drive.files.return_value.create
        create.return_value.execute.side_effect=[{'id':str(i)} for i in range(3)]
        self.assertEqual(provision(db,'k','Course',confirm=True,drive=drive),{})
        self.assertEqual(create.call_count,0)
        result=provision(db,'k','Course',confirm=True,drive=drive,feedback=True)
        self.assertEqual(set(result),{'folder','feedback_form','feedback_sheet'})
        self.assertEqual(create.call_count,3)
