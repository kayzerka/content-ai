import unittest
import sqlite3
from unittest.mock import Mock, patch
from crm_course_invite_adapter_v1 import prepare_invite

class InviteAdapterTest(unittest.TestCase):
    def test_ineligible_never_calls_api(self):
        db=sqlite3.connect(':memory:')
        api=Mock()
        with patch('crm_course_invite_adapter_v1._eligible',return_value=None):
            with self.assertRaises(PermissionError):
                prepare_invite(db,order_id='x',step='CHANNEL_ACCESS',api=api)
        api.assert_not_called()
        db.close()
