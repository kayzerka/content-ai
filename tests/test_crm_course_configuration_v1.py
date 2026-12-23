import sqlite3
import unittest
from crm_course_configuration_v1 import configure_formats

class CourseConfigurationTest(unittest.TestCase):
    def test_formats(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_catalog_v1(course_key TEXT PRIMARY KEY,product_id TEXT,individual_enabled INTEGER,cohort_enabled INTEGER);
        INSERT INTO crm_course_catalog_v1 VALUES('c','p',0,0);
        """)
        configure_formats(db,'c',individual_enabled=True,cohort_enabled=True)
        self.assertEqual(db.execute('SELECT * FROM crm_course_catalog_v1').fetchone(),('c','p',1,1))
        with self.assertRaises(ValueError):
            configure_formats(db,'missing',individual_enabled=True,cohort_enabled=False)
        self.assertFalse(db.in_transaction)
