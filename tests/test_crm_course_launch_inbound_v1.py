import unittest
from unittest.mock import Mock,patch
from crm_launch_inbound_v1 import telegram_update,instagram_message

class LaunchInboundTests(unittest.TestCase):
    def test_private_message_only(self):
        db=Mock()
        connect=Mock(return_value=db)
        update={"update_id":12,"message":{"chat":{"type":"private","id":42},"from":{"id":42,"is_bot":False},"text":"+"}}
        with self.assertRaises(PermissionError):
            telegram_update(connect,update)
        with patch("crm_launch_inbound_v1.accept",return_value={"status":"GIFT_PENDING"}) as accept:
            self.assertEqual(telegram_update(connect,update,verified=True)["status"],"GIFT_PENDING")
            accept.assert_called_once_with(db,channel="telegram",sender_id=42,event_id=12,text="+",verified=True)
            db.close.assert_called_once()
            update["message"]["chat"]["type"]="group"
            self.assertEqual(telegram_update(connect,update,verified=True)["status"],"IGNORED")
            connect.assert_called_once()
    def test_instagram_requires_verification(self):
        connect=Mock()
        with self.assertRaises(PermissionError):
            instagram_message(connect,sender_id="a",event_id="b",text="+")
        connect.assert_not_called()
