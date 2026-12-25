import sqlite3,unittest
from crm_launch_reporting_v1 import policy,pin

class ReportingTests(unittest.TestCase):
    def test_default_and_pinned(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertEqual(policy({}),('none','none','off'))
        with self.assertRaises(ValueError): policy({'homework_reminders':'on'})
        pin(db,'o',{'homework_mode':'review','feedback_mode':'form','homework_reminders':'on'})
        self.assertEqual(tuple(db.execute('SELECT * FROM crm_launch_reporting_v1').fetchone()),('o','review','form','on'))
        with self.assertRaises(sqlite3.IntegrityError): pin(db,'o',{})
