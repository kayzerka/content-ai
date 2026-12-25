import unittest
from unittest.mock import patch
from crm_google_forms_auth_v1 import service,OWNER,SCOPES

class FormsAuthTests(unittest.TestCase):
    def test_disabled_and_scope(self):
        with patch.dict('os.environ',{},clear=True):
            with self.assertRaises(PermissionError): service()
        self.assertEqual(OWNER,'dariapoberezhna88@gmail.com')
        self.assertIn('https://www.googleapis.com/auth/forms.responses.readonly',SCOPES)
