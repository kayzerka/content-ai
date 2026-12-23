import unittest
import sqlite3
from unittest.mock import patch, Mock
from crm_course_auto_outbox_v1 import tick_outbox

class AutoOutboxTest(unittest.TestCase):
    def test_disabled_and_empty(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        send=Mock()
        with patch.dict('os.environ',{},clear=True):
            self.assertEqual(tick_outbox(db,send=send),[])
        with patch.dict('os.environ',{'CRM_COURSE_AUTO_OUTBOX_ENABLED':'1','CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test'},clear=True):
            self.assertEqual(tick_outbox(db,send=send),[])
        send.assert_not_called()
