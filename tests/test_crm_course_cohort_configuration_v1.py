import sqlite3
import unittest
from crm_course_configuration_v1 import create_cohort

class CohortConfigurationTest(unittest.TestCase):
    def test_create_and_reject_conflicts(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_catalog_v1(course_key TEXT PRIMARY KEY,cohort_enabled INTEGER);
        INSERT INTO crm_course_catalog_v1 VALUES('c',1);
        """)
        args=dict(channel_id='-100123',group_id='-100456',starts_at='2027-01-10T10:00:00+02:00')
        result=create_cohort(db,'c',**args)
        self.assertFalse(result['active'])
        self.assertEqual(result['starts_at'],'2027-01-10T08:00:00+00:00')
        with self.assertRaises(ValueError):
            create_cohort(db,'c',**args)
        with self.assertRaises(ValueError):
            create_cohort(db,'c',channel_id='-100789',starts_at='2027-01-10T10:00:00')
        self.assertEqual(db.execute('SELECT count(*) FROM crm_course_cohorts_v1').fetchone()[0],1)
        self.assertFalse(db.in_transaction)
