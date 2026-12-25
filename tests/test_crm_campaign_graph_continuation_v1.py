import unittest
from copy import deepcopy
from crm_campaign_graph_engine_v1 import compile_graph, transition, continuation_target, GraphContractError

class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.old={"start":"start","nodes":[{"id":"start","kind":"message","text":"Hello"},{"id":"hold","kind":"continuation"},{"id":"end","kind":"end"}],"edges":[{"from":"start","to":"hold","label":"next"},{"from":"hold","to":"end","label":"next"}]}
        self.new=deepcopy(self.old)
        self.new["nodes"].append({"id":"next","kind":"message","text":"Next"})
        self.new["edges"][1]["to"]="next"
        self.new["edges"].append({"from":"next","to":"end","label":"next"})

    def test_checkpoint_holds(self):
        self.assertEqual(transition(compile_graph(self.old),"hold","publish_continuation",approved=True)["status"],"awaiting_continuation")

    def test_append_only_continuation(self):
        self.assertEqual(continuation_target(self.old,self.new,"hold"),"next")

    def test_changed_previous_message_rejected(self):
        self.new["nodes"][0]["text"]="Changed"
        with self.assertRaises(GraphContractError):
            continuation_target(self.old,self.new,"hold")

    def test_unchanged_graph_rejected(self):
        with self.assertRaises(GraphContractError):
            continuation_target(self.old,self.old,"hold")
