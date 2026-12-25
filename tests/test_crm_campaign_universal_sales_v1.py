import unittest

from crm_campaign_graph_engine_v1 import compile_graph, transition, test_all_routes


class UniversalSalesTests(unittest.TestCase):
    def graph(self, kind):
        return {"start": "a", "nodes": [
            {"id": "a", "kind": kind, "config": {"instruction": "Personal conversation"}},
            {"id": "b", "kind": "end"}],
            "edges": [{"from": "a", "to": "b", "label": "next"}]}

    def test_specialist_requires_explicit_completion(self):
        for kind in ("human_handoff", "manual_sale"):
            with self.subTest(kind=kind):
                compiled = compile_graph(self.graph(kind))
                for event, approved in (("approved_delivery", True),
                                        ("specialist_completed", False),
                                        ("mock_business_success", True)):
                    self.assertEqual(transition(compiled, "a", event, approved=approved)["status"],
                                     "awaiting_specialist")
                self.assertEqual(transition(compiled, "a", "specialist_completed",
                                            approved=True)["next_node"], "b")

    def test_specialist_route_coverage(self):
        result = test_all_routes(self.graph("human_handoff"))
        self.assertTrue(result["passed"])
        self.assertFalse(result["external_effects"])
        self.assertEqual(result["routes"]["default"]["edges_tested"], 1)

    def test_branch_coverage(self):
        graph = {"start": "a", "nodes": [
            {"id": "a", "kind": "branch"},
            {"id": "b", "kind": "end"},
            {"id": "c", "kind": "end"}],
            "edges": [{"from": "a", "to": "b", "label": "yes"},
                      {"from": "a", "to": "c", "label": "no"}]}
        result = test_all_routes(graph)
        self.assertTrue(result["passed"])
        self.assertEqual(result["routes"]["default"]["edges_tested"], 2)

    def test_independent_channels(self):
        graph = {"entries": {"telegram": "t", "instagram": "i"},
                 "nodes": [{"id": "t", "kind": "manual_trigger"},
                           {"id": "i", "kind": "manual_trigger"},
                           {"id": "e", "kind": "end"}],
                 "edges": [{"from": "t", "to": "e", "label": "next"},
                           {"from": "i", "to": "e", "label": "next"}]}
        result = test_all_routes(graph)
        self.assertTrue(result["passed"])
        self.assertEqual(set(result["routes"]), {"telegram", "instagram"})
        for route in result["routes"].values():
            self.assertEqual(route["nodes_tested"], 2)
            self.assertEqual(route["edges_tested"], 1)
