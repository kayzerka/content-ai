import unittest
from unittest.mock import Mock, patch
from crm_course_postcourse_ai_v1 import classify,tick_assessment

class AIAdapterTest(unittest.TestCase):
    def test_readiness_gate(self):
        model=Mock(return_value='{"segment":"HIGH_TICKET","evidence_index":0}')
        self.assertEqual(classify({'facts':[{'kind':'need','value':'consultation'}]},model),'NURTURE')
        self.assertEqual(classify({'facts':[{'kind':'preference','value':'purchase_ready_high_ticket'}]},model),'HIGH_TICKET')
    def test_external_disabled(self):
        with patch.dict('os.environ',{'CRM_COURSE_AI_ENABLED':'1','CRM_COURSE_EXTERNAL_AI_AUTHORIZED':'0'}):
            self.assertEqual(tick_assessment(None),[])
