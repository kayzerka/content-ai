"""Static safety checks for the read-only CRM unified dashboard bridge.

No server import, production database access, network calls, or outbound sends.
Run: python -m unittest tests.test_crm_unified_ui_readonly_v58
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

    def test_safe_dom_rendering_and_cache_bump(self):
        self.assertIn("node.textContent = String(text ?? '')", self.ui)
        self.assertNotIn("innerHTML", self.ui)
        self.assertIn("/static/js/crm-native.js?v=2", self.html)


if __name__ == "__main__":
    unittest.main()
