import unittest
from unittest.mock import patch
from crm_course_worker_v1 import tick

class CourseWorkerTest(unittest.TestCase):
    def test_disabled_does_not_touch_database(self):
        with patch.dict('os.environ',{'CRM_COURSE_WORKER_ENABLED':'0'}):
            self.assertEqual(tick(None),[])
