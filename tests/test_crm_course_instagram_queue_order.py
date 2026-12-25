import unittest
from unittest.mock import patch, MagicMock
import meta_queue_mac_sync_v1 as queue

class InstagramQueueOrderTest(unittest.TestCase):
    def test_identity_before_candidate_collection(self):
        calls=[]
        payload={'entry':[{'id':'100','messaging':[{'sender':{'id':'200'},'recipient':{'id':'100'},'timestamp':123,'message':{'mid':'m1','text':'+'}}]}]}
        def api(endpoint,body):
            calls.append(endpoint)
            return {'lease_id':'lease','events':[{'id':1,'payload':payload}]} if endpoint=='claim' else {}
        def ingest(**kw):
            calls.append('identity')
            return {'status':'created','contact_id':'c'}
        with patch.object(queue,'api_call',side_effect=api), patch.object(queue,'ingest_instagram_event',side_effect=ingest), patch('crm_instagram_triggers_v1.connect',return_value=MagicMock()), patch('crm_instagram_triggers_v1.ingest_payload',side_effect=lambda *a:calls.append('candidate')), patch.object(queue,'process_adaptive_dm',side_effect=lambda *a:calls.append('adaptive')):
            self.assertEqual(queue.sync_once(),1)
        self.assertEqual(calls,['claim','identity','candidate','adaptive','ack'])
