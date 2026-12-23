import sqlite3
import unittest
from datetime import datetime, timezone
from crm_course_delivery_v1 import init_delivery, plan_delivery

class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        init_delivery(self.db)
        self.db.execute('CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence)')
        self.db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','operator','start')")
        self.now=datetime(2026,12,23,tzinfo=timezone.utc)
    def tearDown(self):
        self.db.close()
    def enrollment(self,mode,cohort=None):
        self.db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,created_at) VALUES('o','c','guide',?,?,?)",(mode,cohort,self.now.isoformat()))
    def test_individual_idempotent(self):
        self.enrollment('INDIVIDUAL')
        rows=plan_delivery(self.db,'o',self.now)
        self.assertEqual([r[0] for r in rows],['WELCOME_GIFT','LESSON_1'])
        self.assertEqual(rows[1][3],'2026-12-24T00:00:00+00:00')
        self.assertEqual(rows,plan_delivery(self.db,'o',self.now))
    def test_cohort(self):
        self.enrollment('COHORT','g')
        with self.assertRaises(ValueError):
            plan_delivery(self.db,'o',self.now)
        self.db.execute("INSERT INTO crm_course_cohorts_v1 VALUES('g','guide','-1001','-1002',?,1)",(self.now.isoformat(),))
        self.assertEqual({r[0] for r in plan_delivery(self.db,'o',self.now)},{'WELCOME_GIFT','CHANNEL_ACCESS','GROUP_ACCESS'})
    def test_unbound(self):
        self.enrollment('INDIVIDUAL')
        self.db.execute('DELETE FROM crm_telegram_bindings')
        with self.assertRaises(PermissionError):
            plan_delivery(self.db,'o',self.now)
