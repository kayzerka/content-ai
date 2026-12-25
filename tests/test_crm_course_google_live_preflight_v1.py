import unittest
from unittest.mock import Mock
from crm_google_live_preflight_v1 import check

class GoogleLivePreflightTest(unittest.TestCase):
    def test_partial_failure(self):
        factory=Mock(side_effect=[Mock(),Mock(),PermissionError()])
        self.assertEqual(check(factory),{'drive':'VERIFIED','forms':'CLIENT_READY','sheets':'PermissionError'})
