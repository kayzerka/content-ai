import sqlite3
import unittest
from unittest.mock import patch, Mock
from crm_course_telegram_v1 import handle_join

class CourseTelegramTest(unittest.TestCase):
    def test_join_guard(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_invites_v1(order_id,step,invite_link);
        INSERT INTO crm_course_invites_v1 VALUES('o','CHANNEL_ACCESS','https://t.me/+test');
        """)
        api=Mock(return_value=True)
        request={'chat':{'id':-100123},'from':{'id':123},'invite_link':{'invite_link':'https://t.me/+test'}}
        with patch.dict('os.environ',{'CRM_COURSE_INVITES_ENABLED':'1'}):
            with patch('crm_course_telegram_v1.authorize_join',return_value=False):
                self.assertFalse(handle_join(db,request,api=api))
                api.assert_not_called()
            with patch('crm_course_telegram_v1.authorize_join',return_value=True):
                self.assertTrue(handle_join(db,request,api=api))
                api.assert_called_once_with('approveChatJoinRequest',{'chat_id':-100123,'user_id':123})
                self.assertEqual(db.execute("SELECT order_id,step,chat_id,user_id FROM crm_course_join_receipts_v1").fetchone(),('o','CHANNEL_ACCESS','-100123','123'))

    def test_real_join_authorization(self):
        from datetime import datetime, timezone, timedelta
        from crm_course_delivery_v1 import init_delivery
        from crm_course_invites_v1 import register_invite
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        init_delivery(db)
        db.executescript("""
        CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence);
        INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','operator','verified');
        """)
        now=datetime.now(timezone.utc)
        db.execute("INSERT INTO crm_course_cohorts_v1(id,course_key,channel_id,starts_at,active) VALUES('g','a','-100123',?,1)",(now.isoformat(),))
        db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,created_at) VALUES('o','c','a','COHORT','g',?)",(now.isoformat(),))
        db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,target_id,due_at,status) VALUES('o','CHANNEL_ACCESS','123','-100123',?,'OUTBOX_SENT')",(now.isoformat(),))
        db.commit()
        link='https://t.me/+verified'
        register_invite(db,order_id='o',step='CHANNEL_ACCESS',invite_link=link,expires_at=now+timedelta(days=1))
        api=Mock(return_value=True)
        def request(user=123,chat=-100123):
            return {'chat':{'id':chat},'from':{'id':user},'invite_link':{'invite_link':link,'creates_join_request':True}}
        with patch.dict('os.environ',{'CRM_COURSE_INVITES_ENABLED':'1'}):
            self.assertFalse(handle_join(db,request(user=999),api=api))
            self.assertFalse(handle_join(db,request(chat=-100999),api=api))
            db.execute("UPDATE crm_course_cohorts_v1 SET active=0")
            db.commit()
            self.assertFalse(handle_join(db,request(),api=api))
            db.execute("UPDATE crm_course_cohorts_v1 SET active=1")
            db.execute("UPDATE crm_course_invites_v1 SET expires_at=?",((now-timedelta(days=1)).isoformat(),))
            db.commit()
            self.assertFalse(handle_join(db,request(),api=api))
            api.assert_not_called()
            db.execute("UPDATE crm_course_invites_v1 SET expires_at=?",((now+timedelta(days=1)).isoformat(),))
            db.commit()
            self.assertTrue(handle_join(db,request(),api=api))
            api.assert_called_once_with('approveChatJoinRequest',{'chat_id':-100123,'user_id':123})
            self.assertEqual(db.execute("SELECT order_id,step,chat_id,user_id FROM crm_course_join_receipts_v1").fetchone(),('o','CHANNEL_ACCESS','-100123','123'))
