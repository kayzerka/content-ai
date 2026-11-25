import sqlite3
import unittest
from datetime import date
from fastapi import FastAPI
from fastapi.testclient import TestClient
from marketing_campaign_core_v1 import register
from crm_context_memory_v1 import init, upsert_product
import tempfile
from pathlib import Path

class MarketingCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite"
        db = self.connect()
        init(db)
        upsert_product(db, product_id="horary_five", name="Хорар", description="5 питань",
                       audience="both", tags=[], price_minor=5000, currency="EUR")
        db.close()
        app = FastAPI()
        register(app, lambda: None, self.connect)
        self.client = TestClient(app)
        self.draft = dict(title="Test", product_ids=["horary_five"], audience="cold",
                          goal="warmup", start_date=date.today().isoformat(), days=7,
                          platforms=["instagram"])

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def test_create_and_revision(self):
        response = self.client.post("/marketing/v1/campaigns", json=self.draft)
        self.assertEqual(response.status_code, 200, response.text)
        campaign = response.json()
        url = "/marketing/v1/campaigns/" + campaign["id"]
        body = {"revision": 1, "draft": dict(self.draft, title="Updated")}
        self.assertEqual(self.client.put(url, json=body).json()["revision"], 2)
        self.assertEqual(self.client.put(url, json=body).status_code, 409)

    def test_missing_product(self):
        response = self.client.post("/marketing/v1/campaigns", json=dict(self.draft, product_ids=["missing"]))
        self.assertEqual(response.status_code, 422)

    def test_stale_product(self):
        response = self.client.post("/marketing/v1/campaigns", json=self.draft)
        self.assertEqual(response.status_code, 200, response.text)
        db = self.connect()
        with db:
            db.execute("UPDATE crm_products SET price_minor=6000 WHERE id='horary_five'")
        db.close()
        self.assertTrue(self.client.get("/marketing/v1/campaigns").json()[0]["product_stale"])

if __name__ == "__main__":
    unittest.main()
