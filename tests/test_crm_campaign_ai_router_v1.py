import unittest
from unittest.mock import patch, Mock
from crm_graph_ai_router_v1 import run_preview, provider_status, probe_providers, classify_branch

class GraphAIRouterTests(unittest.TestCase):
    def node(self, provider="local", mode="draft", kind="message"):
        return {"kind":kind,"config":{"ai_provider":provider,"ai_mode":mode}}

    def setUp(self):
        env = patch.dict("os.environ", {"CRM_GRAPH_LOCAL_URL":"http://127.0.0.1:8082/v1","DEEPSEEK_API_KEY":"fake","OPENAI_API_KEY":"fake"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_off_never_calls(self):
        call = Mock()
        with self.assertRaisesRegex(ValueError,"ai_disabled"):
            run_preview(self.node(mode="off"),"synthetic",call=call)
        call.assert_not_called()

    def test_external_requires_permission(self):
        for provider in ("deepseek","openai"):
            call = Mock()
            with self.assertRaises(RuntimeError):
                run_preview(self.node(provider),"synthetic",call=call)
            call.assert_not_called()

    def test_local_no_fallback(self):
        call = Mock(side_effect=RuntimeError("failed"))
        with self.assertRaises(RuntimeError):
            run_preview(self.node(),"synthetic",allow_external=True,call=call)
        self.assertEqual(call.call_count,1)
        self.assertEqual(call.call_args.args[0],"local")

    def test_hybrid_explicit_fallback(self):
        call = Mock(side_effect=[RuntimeError("failed"),"draft"])
        result = run_preview(self.node("hybrid"),"synthetic",allow_external=True,call=call)
        self.assertEqual(result["provider"],"deepseek")
        self.assertFalse(result["outbound"])

    def test_hybrid_no_implicit_external(self):
        call = Mock(side_effect=RuntimeError("failed"))
        with self.assertRaises(RuntimeError):
            run_preview(self.node("hybrid"),"synthetic",call=call)
        self.assertEqual(call.call_count,1)

    def test_specialist_auto_blocked(self):
        call = Mock()
        for kind in ("human_handoff","manual_sale"):
            for mode in ("auto","hybrid"):
                with self.assertRaisesRegex(ValueError,"specialist_auto_reply_forbidden"):
                    run_preview(self.node(mode=mode,kind=kind),"synthetic",call=call)
        call.assert_not_called()

    def test_non_loopback_local_rejected(self):
        with patch.dict("os.environ",{"CRM_GRAPH_LOCAL_URL":"http://example.com/v1"}):
            self.assertFalse(provider_status()["local"])

    def test_probe_local_only_by_default(self):
        probe = Mock(return_value=True)
        result = probe_providers(probe=probe)
        probe.assert_called_once_with("local")
        self.assertEqual(result["local"],"model_listed")
        self.assertEqual(result["deepseek"],"permission_required")

    def test_probe_reports_missing_and_failed(self):
        probe = Mock(side_effect=[True,False,RuntimeError("secret")])
        result = probe_providers(allow_external=True,probe=probe)
        self.assertEqual(result,{"local":"model_listed","deepseek":"model_not_listed","openai":"unreachable_or_unauthorized"})

    def test_classify_allowed_branch(self):
        result = classify_branch(self.node(mode="auto",kind="branch"),"synthetic",["yes","no"],call=Mock(return_value="yes"))
        self.assertEqual(result["branch_label"],"yes")
        self.assertFalse(result["outbound"])

    def test_classify_rejects_unknown_label(self):
        with self.assertRaisesRegex(ValueError,"ai_branch_not_allowed"):
            classify_branch(self.node(mode="auto",kind="branch"),"synthetic",["yes","no"],call=Mock(return_value="other"))

    def test_classify_draft_cannot_advance(self):
        call = Mock()
        with self.assertRaisesRegex(ValueError,"ai_branch_mode_required"):
            classify_branch(self.node(mode="draft",kind="branch"),"synthetic",["yes"],call=call)
        call.assert_not_called()
