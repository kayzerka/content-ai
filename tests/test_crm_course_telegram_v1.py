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
