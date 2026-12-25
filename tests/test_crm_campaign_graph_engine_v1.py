"""Graph compiler tests: isolated, no CRM DB or network access."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_campaign_graph_engine_v1 import compile_graph, transition, GraphContractError, simulate_graph, block_catalog


def sample():
    return {
        "nodes": [
            {"id": "campaign_0", "kind": "message", "text": "Hello"},
            {"id": "campaign_1", "kind": "wait", "text": "Await response"},
            {"id": "campaign_2", "kind": "branch", "text": "Review"},
            {"id": "campaign_3", "kind": "message", "text": "Objection reply"},
            {"id": "campaign_4", "kind": "message", "text": "Offer"},
            {"id": "campaign_5", "kind": "message", "text": "CTA"},
            {"id": "campaign_6", "kind": "end", "text": "Stop"},
        ],
        "edges": [
            {"from": "campaign_0", "to": "campaign_1", "label": "sent"},
            {"from": "campaign_1", "to": "campaign_2", "label": "received"},
            {"from": "campaign_2", "to": "campaign_3", "label": "заперечення"},
            {"from": "campaign_2", "to": "campaign_4", "label": "зацікавленість"},
            {"from": "campaign_2", "to": "campaign_6", "label": "відмова"},
            {"from": "campaign_3", "to": "campaign_1", "label": "wait"},
            {"from": "campaign_4", "to": "campaign_5", "label": "next"},
            {"from": "campaign_5", "to": "campaign_6", "label": "end"},
        ]
    }


class CampaignGraphEngineTests(unittest.TestCase):
    def setUp(self):
        self.graph = compile_graph(sample())

    def test_question_node_requires_approved_delivery(self):
        graph = sample()
        graph["nodes"].insert(1, {
            "id": "campaign_question", "kind": "question",
            "text": "Which question do you have?"
        })
        graph["edges"] = [
            {**e, "to": "campaign_question"}
            if e["from"] == "campaign_0" else e
            for e in graph["edges"]
        ]
        graph["edges"].append({
            "from": "campaign_question", "to": "campaign_1", "label": "next"
        })
        compiled = compile_graph(graph)
        self.assertEqual(
            transition(compiled, "campaign_question", "tick")["status"],
            "awaiting_operator_approval"
        )
        self.assertEqual(
            transition(compiled, "campaign_question", "approved_delivery",
                       approved=True)["next_node"], "campaign_1"
        )

    def test_no_unapproved_message_advance(self):
        self.assertEqual(transition(self.graph, "campaign_0", "tick")["status"],
                         "awaiting_operator_approval")
        self.assertEqual(transition(self.graph, "campaign_0", "approved_delivery",
                                    approved=True)["next_node"], "campaign_1")

    def test_inbound_wait_not_timer(self):
        self.assertEqual(transition(self.graph, "campaign_1", "timer")["status"],
                         "waiting_for_verified_inbound")
        self.assertEqual(transition(self.graph, "campaign_1", "verified_inbound")
                         ["next_node"], "campaign_2")

    def test_branch_requires_operator(self):
        self.assertEqual(transition(self.graph, "campaign_2", "operator_classification",
                                    branch_label="відмова")["status"],
                         "awaiting_operator_classification")
        self.assertEqual(transition(self.graph, "campaign_2", "operator_classification",
                                    approved=True, branch_label="відмова")
                         ["next_node"], "campaign_6")

    def test_objection_loop(self):
        self.assertEqual(transition(self.graph, "campaign_2", "operator_classification",
                                    approved=True, branch_label="заперечення")
                         ["next_node"], "campaign_3")
        self.assertEqual(transition(self.graph, "campaign_3", "approved_delivery",
                                    approved=True)["next_node"], "campaign_1")

    def test_unknown_branch_held(self):
        self.assertEqual(transition(self.graph, "campaign_2", "operator_classification",
                                    approved=True, branch_label="unknown")["status"],
                         "awaiting_operator_classification")

    def test_manual_approval_simulation(self):
        graph = {"start": "a", "nodes": [{"id": "a", "kind": "approval"},
                 {"id": "z", "kind": "end"}], "edges": [{"from": "a", "to": "z"}]}
        events = [{"event": "verified_inbound", "approved": True},
                  {"event": "operator_approval", "approved": False},
                  {"event": "operator_approval", "approved": True}]
        result = simulate_graph(graph, events)
        self.assertEqual(result["status"], "completed")
        self.assertEqual([x["outcome"]["status"] for x in result["trace"]],
                         ["awaiting_manual_approval", "awaiting_manual_approval", "advance"])
        self.assertFalse(result["external_effects"])

    def test_simulation_limit(self):
        result = simulate_graph(sample(), [{"event": "tick"}] * 5, max_steps=2)
        self.assertEqual(len(result["trace"]), 2)
        self.assertTrue(result["step_limit_reached"])
        self.assertEqual(result["node_id"], "campaign_0")

    def test_catalog_isolated(self):
        catalog = block_catalog()
        catalog[0]["fields"].clear()
        self.assertIn("text", block_catalog()[0]["fields"])

    def test_closed_cycle_rejected(self):
        graph = sample()
        graph["edges"][5]["to"] = "campaign_3"
        with self.assertRaisesRegex(GraphContractError, "node_without_terminal_path"):
            compile_graph(graph)

    def test_malformed_edge_endpoint(self):
        graph = sample()
        graph["edges"][0]["to"] = []
        with self.assertRaisesRegex(GraphContractError, "dangling_edge"):
            compile_graph(graph)

    def test_terminal(self):
        self.assertEqual(transition(self.graph, "campaign_6", "tick")["status"],
                         "completed")

    def test_explicit_entry_wait(self):
        graph = {
            "start": "incoming",
            "nodes": [{"id": "incoming", "kind": "wait"},
                      {"id": "done", "kind": "end"}],
            "edges": [{"from": "incoming", "to": "done"}],
        }
        compiled = compile_graph(graph)
        self.assertEqual(compiled["start"], "incoming")
        self.assertEqual(transition(compiled, "incoming", "initialize")["status"],
                         "waiting_for_verified_inbound")
        self.assertEqual(transition(compiled, "incoming", "verified_inbound")["next_node"],
                         "done")

    def test_invalid_explicit_entry(self):
        graph = sample()
        graph["start"] = "missing"
        with self.assertRaises(GraphContractError):
            compile_graph(graph)

    def test_broken_edge_rejected(self):
        graph = sample()
        graph["edges"][0]["to"] = "missing"
        with self.assertRaises(GraphContractError):
            compile_graph(graph)

    def test_unreachable_node_rejected(self):
        graph = sample()
        graph["nodes"].append({"id": "orphan", "kind": "end"})
        with self.assertRaises(GraphContractError):
            compile_graph(graph)


    def test_business_blocks_require_resource(self):
        for kind in ("offer", "payment", "enroll", "course_access"):
            with self.subTest(kind=kind):
                graph = {"start": "a", "nodes": [{"id": "a", "kind": kind},
                         {"id": "b", "kind": "end"}],
                         "edges": [{"from": "a", "to": "b"}]}
                with self.assertRaisesRegex(GraphContractError, "required_config"):
                    compile_graph(graph)

    def test_business_mock_cannot_advance_live(self):
        graph = {"start": "a", "nodes": [
            {"id": "a", "kind": "payment", "config": {"product_id": "p"}},
            {"id": "b", "kind": "end"}],
            "edges": [{"from": "a", "to": "b"}]}
        compiled = compile_graph(graph)
        self.assertEqual(transition(compiled, "a", "mock_business_success", approved=True)["status"],
                         "awaiting_business_adapter")
        result = simulate_graph(graph, [{"event": "mock_business_success", "approved": True}])
        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["external_effects"])

    def test_business_chain_simulation(self):
        kinds = ["offer", "payment", "enroll", "course_access", "end"]
        graph = {"start": "0", "nodes": [
            {"id": str(i), "kind": kind, "config": {"product_id": "p", "course_key": "c"}}
            for i, kind in enumerate(kinds)],
            "edges": [{"from": str(i), "to": str(i+1)} for i in range(4)]}
        result = simulate_graph(graph, [{"event": "mock_business_success", "approved": True}]*4)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["trace"]), 4)
        self.assertFalse(result["external_effects"])


class BusinessPaymentTests(unittest.TestCase):
    def setUp(self):
        import sqlite3
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE crm_orders(id TEXT, contact_id TEXT, amount_minor INTEGER, currency TEXT);
            CREATE TABLE crm_course_orders_v1(order_id TEXT, product_id TEXT);
            CREATE TABLE crm_payments(order_id TEXT, amount_minor INTEGER, currency TEXT);
            INSERT INTO crm_orders VALUES('o','c',100,'EUR');
            INSERT INTO crm_course_orders_v1 VALUES('o','p');
            INSERT INTO crm_payments VALUES('o',40,'EUR');
        """)

    def test_partial_and_wrong_currency(self):
        from crm_campaign_graph_sessions_v1 import verified_course_payment
        check = lambda: verified_course_payment(self.db, contact_id="c", product_id="p", order_id="o")
        self.assertFalse(check())
        self.db.execute("INSERT INTO crm_payments VALUES('o',60,'USD')")
        self.assertFalse(check())
        self.db.execute("INSERT INTO crm_payments VALUES('o',60,'EUR')")
        self.assertTrue(check())

    def test_wrong_owner_or_product(self):
        from crm_campaign_graph_sessions_v1 import verified_course_payment
        self.db.execute("INSERT INTO crm_payments VALUES('o',100,'EUR')")
        self.assertFalse(verified_course_payment(self.db, contact_id="other", product_id="p", order_id="o"))
        self.assertFalse(verified_course_payment(self.db, contact_id="c", product_id="other", order_id="o"))

    def test_order_binding_idempotency_and_reuse(self):
        from crm_campaign_graph_sessions_v1 import bind_verified_order
        args = dict(campaign_id="a", contact_id="c", channel="telegram", node_id="n", order_id="o")
        bind_verified_order(self.db, **args)
        bind_verified_order(self.db, **args)
        with self.assertRaisesRegex(ValueError, "order_already_bound"):
            bind_verified_order(self.db, **{**args, "campaign_id": "b"})
        with self.assertRaisesRegex(ValueError, "payment_step_already_bound"):
            bind_verified_order(self.db, **{**args, "order_id": "other"})


class CourseAccessReceiptTests(unittest.TestCase):
    def setUp(self):
        BusinessPaymentTests.setUp(self)
        from crm_campaign_graph_sessions_v1 import bind_verified_order
        self.db.executescript("""
            ALTER TABLE crm_course_orders_v1 ADD COLUMN course_key TEXT;
            UPDATE crm_course_orders_v1 SET course_key='course';
            CREATE TABLE crm_course_enrollments_v1(order_id TEXT, contact_id TEXT, course_key TEXT, mode TEXT);
            INSERT INTO crm_course_enrollments_v1 VALUES('o','c','course','INDIVIDUAL');
            CREATE TABLE crm_course_delivery_v1(order_id TEXT, step TEXT, status TEXT);
            INSERT INTO crm_course_delivery_v1 VALUES('o','LESSON_1','PENDING_APPROVAL');
        """)
        bind_verified_order(self.db,campaign_id="a",contact_id="c",channel="telegram",node_id="payment",order_id="o")

    def test_access_requires_paid_published_lesson(self):
        from crm_campaign_graph_sessions_v1 import confirmed_graph_course_access
        args=dict(campaign_id="a",contact_id="c",channel="telegram",course_key="course",order_id="o")
        self.db.execute("INSERT INTO crm_payments VALUES('o',60,'EUR')")
        for status in ("PENDING_APPROVAL","OUTBOX_DRAFT","PUBLISHING","PUBLISH_UNKNOWN"):
            self.db.execute("UPDATE crm_course_delivery_v1 SET status=?", (status,))
            self.assertFalse(confirmed_graph_course_access(self.db,**args))
        self.db.execute("UPDATE crm_course_delivery_v1 SET status='PUBLISHED'")
        self.assertTrue(confirmed_graph_course_access(self.db,**args))
        self.assertFalse(confirmed_graph_course_access(self.db,**{**args,"course_key":"other"}))
        self.assertFalse(confirmed_graph_course_access(self.db,**{**args,"campaign_id":"other"}))
        self.db.execute("UPDATE crm_course_enrollments_v1 SET mode='COHORT'")
        self.assertFalse(confirmed_graph_course_access(self.db,**args))




class ChannelRouteTests(unittest.TestCase):
    def graph(self):
        return {"entries": {"telegram": "tg", "instagram": "ig"},
                "nodes": [{"id": "tg", "kind": "telegram_trigger"},
                          {"id": "ig", "kind": "instagram_trigger"},
                          {"id": "msg", "kind": "message", "text": "Hello"},
                          {"id": "end", "kind": "end"}],
                "edges": [{"from": "tg", "to": "msg"}, {"from": "ig", "to": "msg"},
                          {"from": "msg", "to": "end"}]}

    def test_independent_routes_share_downstream(self):
        from crm_campaign_graph_engine_v1 import compile_channel_routes, simulate_channel_routes
        graph = self.graph()
        routes = compile_channel_routes(graph)
        self.assertEqual(routes["telegram"]["start"], "tg")
        self.assertEqual(routes["instagram"]["start"], "ig")
        events = [{"event": "mock_business_success", "approved": True},
                  {"event": "approved_delivery", "approved": True}]
        result = simulate_channel_routes(graph, {"telegram": events})
        self.assertEqual(result["routes"]["telegram"]["status"], "completed")
        self.assertEqual(result["routes"]["instagram"]["node_id"], "ig")
        self.assertFalse(result["external_effects"])

    def test_reject_cross_entry(self):
        from crm_campaign_graph_engine_v1 import compile_channel_routes, GraphContractError
        graph = self.graph()
        graph["edges"][0]["to"] = "ig"
        with self.assertRaises(GraphContractError):
            compile_channel_routes(graph)

    def test_reject_wrong_channel_trigger(self):
        from crm_campaign_graph_engine_v1 import compile_channel_routes, GraphContractError
        graph = self.graph()
        graph["entries"] = {"telegram": "ig", "instagram": "tg"}
        with self.assertRaises(GraphContractError):
            compile_channel_routes(graph)


if __name__ == "__main__":
    unittest.main()
