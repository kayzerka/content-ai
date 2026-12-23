import unittest
from unittest.mock import patch, Mock
import sqlite3
from crm_course_runtime_v1 import run_once

class CourseRuntimeTest(unittest.TestCase):
    def test_disabled(self):
        connect=Mock()
        with patch.dict('os.environ',{'CRM_COURSE_WORKER_ENABLED':'0'}):
            self.assertEqual(run_once(connect),[])
        connect.assert_not_called()

    def test_enabled_initializes_schema(self):
        def worker(db):
            self.assertFalse(db.in_transaction)
            self.assertIsNotNone(db.execute("SELECT name FROM sqlite_master WHERE name='crm_course_delivery_v1'").fetchone())
            return ['ok']
        with patch.dict('os.environ',{'CRM_COURSE_WORKER_ENABLED':'1'}):
            self.assertEqual(run_once(lambda:sqlite3.connect(':memory:'),worker=worker),['ok'])
