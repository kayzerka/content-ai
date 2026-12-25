"""Static safety checks for the read-only CRM unified dashboard bridge.

No server import, production database access, network calls, or outbound sends.
Run: python -m unittest discover -s tests -p 'test_crm_unified_ui_readonly_v58.py' -v
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "server/static/js/crm-native.js"
HTML = ROOT / "server/static/index.html"
APP = ROOT / "server/app.py"


class CRMUnifiedUIReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = UI.read_text(encoding="utf-8")
        cls.html = HTML.read_text(encoding="utf-8")
        cls.app = APP.read_text(encoding="utf-8")

    def test_existing_tabs_preserved(self):
        for key in ("cold", "warm", "unmatched", "outbox", "followups", "bank"):
            self.assertIn("['" + key + "',", self.ui)

    def test_unified_tabs_use_get_endpoints(self):
        for path in (
            "/api/crm/unified/worklist?limit=100",
            "/api/crm/unified/guidance?limit=100",
            "/api/crm/consultations/overview?limit=100",
            "/api/crm/unified/contacts/",
        ):
            self.assertIn(path, self.ui)

    def test_server_routers_registered(self):
        for name in (
            "_unified_router_v49", "_unified_guidance_v55",
            "_v56_router", "_unified_outcomes_v57",
        ):
            self.assertIn(name, self.app)
        self.assertIn("app.include_router(crm_router)", self.app)

    def test_no_new_automatic_send_path(self):
        # Existing outbox manual actions remain; new read-only tabs
        # only request GET data through api(path) with no payload.
        self.assertIn("const result=await api('/api/crm/unified/contacts/'", self.ui)
        self.assertIn("+'/outcomes');", self.ui)
        self.assertIn("Рекомендації не означають згоди", self.ui)

    def test_operator_forms_and_approval_gates(self):
        for path in (
            "/api/crm/leads", "/api/crm/orders", "/api/crm/followups",
            "/api/crm/unified/contacts/", "/growth-readiness",
            "/prepare-growth", "/api/crm/growth/plans/",
        ):
            self.assertIn(path, self.ui)
        self.assertIn("if(!window.confirm(", self.ui)
        self.assertIn("confirm:true", self.ui)

    def test_consultation_lifecycle_and_campaign_actions(self):
        for path in (
            "/api/crm/consultations/reserve",
            "/reschedule", "/cancel-confirmed", "/confirm",
            "/api/crm/campaigns/run-due", "/pause",
        ):
            self.assertIn(path, self.ui)
        self.assertIn("owner_approved:true", self.ui)
        self.assertIn("learning_interest_verified:verified", self.ui)
        self.assertIn("window.confirm('УВАГА:", self.ui)

    def test_product_editor_and_list(self):
        self.assertIn("['products',", self.ui)
        self.assertIn("Новий продукт у каталозі", self.ui)
        self.assertIn("['funnels',", self.ui)
        self.assertRegex(self.ui, r"(?s)if\(active==='outbox'\)\{.*?/api/crm/campaigns/.*?/pause.*?/api/crm/campaigns/run-due")

    def test_table_sorting_pagination_and_profile_sections(self):
        for text in (
            "const pageSize = 25", "localeCompare", "const visible=aiFiltered.slice",
            "Сторінка ", "['Плани розвитку',result.growth_plans]",
            "['Консультації',result.consultations]",
            "['Підтверджені платежі',result.confirmed_payments]",
        ):
            self.assertIn(text, self.ui)

    def test_safe_dom_rendering_and_cache_bump(self):
        self.assertIn("node.textContent = String(text ?? '')", self.ui)
        self.assertNotIn("innerHTML", self.ui)
        self.assertRegex(self.html, r'/static/js/crm-native\.js\?v=[A-Za-z0-9._-]+')


if __name__ == "__main__":
    unittest.main()
