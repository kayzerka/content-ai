import unittest
from crm_campaign_graph_engine_v1 import compile_graph, GraphContractError

class AIPolicyTests(unittest.TestCase):
    def graph(self, kind, mode):
        return {"start":"a","nodes":[{"id":"a","kind":kind,"text":"Hello","config":{"ai_mode":mode,"instruction":"Review"}},{"id":"b","kind":"end"}],"edges":[{"from":"a","to":"b","label":"next"}]}

    def test_supported_modes(self):
        for mode in ("off","analysis","draft","hybrid","auto"):
            self.assertEqual(compile_graph(self.graph("message",mode))["nodes"]["a"]["config"]["ai_mode"],mode)

    def test_unknown_mode_rejected(self):
        with self.assertRaisesRegex(GraphContractError,"invalid_ai_mode"):
            compile_graph(self.graph("message","unknown"))

    def test_specialist_auto_reply_rejected(self):
        for kind in ("human_handoff","manual_sale"):
            for mode in ("hybrid","auto"):
                with self.assertRaisesRegex(GraphContractError,"specialist_auto_reply_forbidden"):
                    compile_graph(self.graph(kind,mode))
            for mode in ("off","analysis","draft"):
                compile_graph(self.graph(kind,mode))

    def test_provider_selection(self):
        for provider in ("system","local","deepseek","openai","hybrid"):
            graph = self.graph("message","draft")
            graph["nodes"][0]["config"]["ai_provider"] = provider
            self.assertEqual(compile_graph(graph)["nodes"]["a"]["config"]["ai_provider"],provider)

    def test_unknown_provider_rejected(self):
        graph = self.graph("message","draft")
        graph["nodes"][0]["config"]["ai_provider"] = "unknown"
        with self.assertRaisesRegex(GraphContractError,"invalid_ai_provider"):
            compile_graph(graph)
