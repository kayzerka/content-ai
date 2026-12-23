import unittest
from unittest.mock import patch, Mock
from crm_course_telegram_v1 import handle_join

class CourseTelegramTest(unittest.TestCase):
    def test_join_guard(self):
        api=Mock(return_value=True)
        request={'chat':{'id':-100123},'from':{'id':123}}
        with patch.dict('os.environ',{'CRM_COURSE_INVITES_ENABLED':'1'}):
            with patch('crm_course_telegram_v1.authorize_join',return_value=False):
                self.assertFalse(handle_join(None,request,api=api))
                api.assert_not_called()
            with patch('crm_course_telegram_v1.authorize_join',return_value=True):
                self.assertTrue(handle_join(None,request,api=api))
                api.assert_called_once_with('approveChatJoinRequest',{'chat_id':-100123,'user_id':123})
