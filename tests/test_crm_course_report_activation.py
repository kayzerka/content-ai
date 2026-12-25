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
