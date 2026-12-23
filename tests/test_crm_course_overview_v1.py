import sqlite3
import unittest
from crm_course_overview_v1 import overview

class CourseOverviewTest(unittest.TestCase):
    def test_empty_and_enrollment(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertEqual(overview(db),dict(courses=[],cohorts=[],gifts=[],enrollments=[],routes=[],campaigns=[],selections=[],postcourse=[]))
        db.executescript("""
        CREATE TABLE crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,status,created_at);
        INSERT INTO crm_course_enrollments_v1 VALUES('o','c','course','INDIVIDUAL',NULL,'COMPLETED','2026-12-23');
        """)
        self.assertEqual(overview(db)['enrollments'][0]['status'],'COMPLETED')
        self.assertFalse(db.in_transaction)
