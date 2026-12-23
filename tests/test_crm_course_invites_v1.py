import unittest
import sqlite3
from datetime import datetime, timezone, timedelta
from crm_course_delivery_v1 import init_delivery, plan_delivery
from crm_course_invites_v1 import register_invite, authorize_join

class CourseInviteTest(unittest.TestCase):
    def test_identity_and_target(self):
        db=sqlite3.connect(':memory:')
        try:
            init_delivery(db)
            db.execute('CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence)')
            db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','op','start')")
            now=datetime.now(timezone.utc)
            db.execute("INSERT INTO crm_course_cohorts_v1 VALUES('g','a','-1001',NULL,?,1)",(now.isoformat(),))
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,created_at) VALUES('o','c','a','COHORT','g',?)",(now.isoformat(),))
            plan_delivery(db,'o',now)
            register_invite(db,order_id='o',step='CHANNEL_ACCESS',invite_link='https://t.me/+test',expires_at=now+timedelta(days=1))
            req={'from':{'id':123},'chat':{'id':-1001},'invite_link':{'invite_link':'https://t.me/+test','creates_join_request':True}}
            self.assertTrue(authorize_join(db,req,now))
            self.assertFalse(authorize_join(db,{**req,'from':{'id':124}},now))
            self.assertFalse(authorize_join(db,{**req,'chat':{'id':-1002}},now))
            self.assertFalse(authorize_join(db,req,now+timedelta(days=2)))
            db.execute("UPDATE crm_course_cohorts_v1 SET active=0")
            self.assertFalse(authorize_join(db,req,now))
        finally:
            db.close()
