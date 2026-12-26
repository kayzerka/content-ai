"""Private PDF assets and real graph sender, with synthetic DB and no network."""
import ast
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.request

from fastapi import HTTPException
from crm_campaign_graph_engine_v1 import compile_graph, delivery_text, transition, GraphContractError
from crm_presentation_pdf_v1 import ASSETS, DOCUMENTS, payload_hash
from crm_telegram_bindings_v1 import ensure_bound
from crm_telegram_outbox_v1 import claim_send, finish_send, build_telegram_payload
from test_crm_telegram_audience_v1 import AudienceRouteTests

PDF = b"%PDF-1.4\n% synthetic test bytes\n%%EOF\n"
NAME = "Анатомія достатку.pdf"
CAPTION = "Ось презентація. Напишіть, якщо цікаво."
PATH = "/marketing-wizard/v3/presentation-pdfs"

def pdf_graph(spec):
    return {"start":"hello","channel":"telegram","nodes":[
        {"id":"hello","kind":"presentation","text":CAPTION,"config":{
            "presentation_mode":"pdf","pdf_asset_id":spec["asset_id"],
            "pdf_filename":spec["filename"],"pdf_size":spec["size"]}},
        {"id":"end","kind":"end"}],
        "edges":[{"from":"hello","to":"end","label":"sent"}]}


class PdfTests(unittest.TestCase):
    setUp = AudienceRouteTests.setUp
    connect = AudienceRouteTests.connect
    base = AudienceRouteTests.base
    launch_to_permission = AudienceRouteTests.launch_to_permission

    def upload(self, data=PDF, name=NAME, **headers):
        return self.client.post(PATH, params={"filename":name}, content=data,
                                headers={"Content-Type":"application/pdf", **headers})

    def test_private_upload_validation_and_immutable_preview(self):
        self.assertEqual(self.upload(**{"x-test-auth":""}).status_code,401)
        self.assertEqual(self.upload(name="../a.pdf").status_code,422)
        self.assertEqual(self.upload(b"not PDF").status_code,422)
        self.assertEqual(self.upload(**{"Content-Type":"text/plain"}).status_code,415)
        with patch("crm_presentation_pdf_v1.MAX_PDF_BYTES", 10):
            self.assertEqual(self.upload().status_code,413)
        response = self.upload()
        self.assertEqual(response.status_code,200,response.text)
        spec = response.json()
        self.assertEqual(spec["outbound"],False)
        self.assertEqual(spec["size"],len(PDF))
        self.assertEqual(self.upload().json(),spec)
        self.assertNotEqual(self.upload(PDF+b"\n").json()["asset_id"],spec["asset_id"])
        self.assertNotEqual(self.upload(name="other.pdf").json()["asset_id"],spec["asset_id"])
        url = PATH+"/"+spec["asset_id"]
        self.assertEqual(self.client.get(url,headers={"x-test-auth":""}).status_code,401)
        preview = self.client.get(url)
        self.assertEqual(preview.content,PDF)
        self.assertEqual(preview.headers["content-type"],"application/pdf")
        self.assertIn("no-store",preview.headers["cache-control"])
        self.assertEqual(self.client.get(PATH+"/"+"0"*64).status_code,404)
        with self.connect() as db:
            self.assertEqual(db.execute(f"SELECT count(*) FROM {ASSETS}").fetchone()[0],3)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_telegram_outbox'").fetchone())

    def setup_pdf(self):
        response = self.upload()
        self.assertEqual(response.status_code,200,response.text)
        spec = {k:v for k,v in response.json().items() if k!="outbound"}
        graph = pdf_graph(spec)
        with self.connect() as db:
            db.execute("UPDATE crm_campaign_technical_graph_v3 SET graph_json=? WHERE campaign_id='direct'", (json.dumps(graph),))
        session = self.launch_to_permission("direct")
        self.assertEqual(session["revision"],0)
        return spec

    def event(self, route="/graph-deliver-step"):
        return self.client.post(self.base("direct")+route,json={
            "contact_id":"a","channel":"telegram","event_type":"approved_delivery",
            "event_id":"pdf-test","expected_revision":0,"approved":True})

    def sender(self):
        source = (Path(__file__).resolve().parents[1]/"server/routes/crm_api_v1.py").read_text()
        function = next(x for x in ast.parse(source).body
                        if isinstance(x, ast.FunctionDef) and x.name == "_telegram_send_explicit")
        scope = dict(os=os,json=json,urllib=urllib,HTTPException=HTTPException,
                     db_connect=self.connect,ensure_bound=ensure_bound,claim_send=claim_send,
                     finish_send=finish_send,build_telegram_payload=build_telegram_payload)
        exec(compile(ast.Module(body=[function],type_ignores=[]),"<actual sender>","exec"),scope)
        return SimpleNamespace(_telegram_send_explicit=scope["_telegram_send_explicit"],TelegramOperatorIn=SimpleNamespace)

    def transport_patches(self, transport):
        from contextlib import ExitStack
        stack = ExitStack()
        stack.enter_context(patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN":"","CRM_INTERNAL_NOTIFY_CHAT_ID":""}))
        stack.enter_context(patch.dict(sys.modules, {"routes.crm_api_v1":self.sender()}))
        mock = stack.enter_context(patch("urllib.request.urlopen",side_effect=transport))
        return stack,mock

    def test_pdf_delivery_automatic_and_no_duplicate(self):
        spec = self.setup_pdf()
        def transport(req, **kw):
            self.assertTrue(req.full_url.endswith("/sendDocument"))
            self.assertIn("multipart/form-data",req.get_header("Content-type"))
            self.assertIn(b'name="chat_id"\r\n\r\n10\r\n',req.data)
            self.assertIn(CAPTION.encode(),req.data)
            self.assertIn(NAME.encode(),req.data)
            self.assertIn(PDF,req.data)
            self.assertIn(b"Content-Type: application/pdf",req.data)
            return io.BytesIO(b'{"ok":true,"result":{"message_id":88,"document":{"file_id":"synthetic-pdf"}}}')
        stack,mock = self.transport_patches(transport)
        with stack:
            tick = {"approved":True,"items":[{"contact_id":"a","revision":0}]}
            response = self.client.post(self.base("direct")+"/graph-delivery-tick",json=tick)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["advanced"],1,response.text)
            self.assertEqual(self.client.post(self.base("direct")+"/graph-delivery-tick",json=tick).json()["advanced"],0)
            self.assertEqual(mock.call_count,1)
        with self.connect() as db:
            row = db.execute("SELECT * FROM crm_telegram_outbox").fetchone()
            self.assertEqual((row["status"],row["telegram_message_id"]),("sent","88"))
            self.assertEqual(row["message_hash"],payload_hash(CAPTION,spec))
            self.assertEqual(db.execute(f"SELECT asset_id FROM {DOCUMENTS}").fetchone()[0],spec["asset_id"])
            self.assertEqual(db.execute("SELECT node_id,status FROM crm_campaign_graph_sessions_v1").fetchone()[:],("end","completed"))

    def test_uncertain_receipt_remains_held(self):
        self.setup_pdf()
        stack,mock = self.transport_patches(lambda *a,**kw: io.BytesIO(b'{"ok":true,"result":{"message_id":88}}'))
        with stack:
            r = self.event()
            self.assertEqual(r.status_code,502,r.text)
            self.assertEqual(self.event().status_code,409)
            self.assertEqual(mock.call_count,1)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM crm_telegram_outbox").fetchone()[0],"unknown")
            self.assertEqual(db.execute("SELECT revision FROM crm_campaign_graph_sessions_v1").fetchone()[0],0)

    def test_bytes_tampered_before_claim_never_send(self):
        spec = self.setup_pdf()
        draft=self.event("/graph-telegram-draft")
        self.assertEqual(draft.status_code,200,draft.text)
        with self.connect() as db:
            db.execute(f"UPDATE {ASSETS} SET pdf=? WHERE id=?",(b"x"*len(PDF),spec["asset_id"]))
        stack,mock=self.transport_patches(AssertionError("transport must not run"))
        with stack:
            r=self.event()
            self.assertEqual(r.status_code,409,r.text)
            self.assertEqual(mock.call_count,0)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM crm_telegram_outbox").fetchone()[0],"approved")

    def test_legacy_link_and_pdf_contract(self):
        spec = self.upload().json()
        graph = pdf_graph(spec)
        compiled = compile_graph(graph)
        self.assertEqual(transition(compiled,"hello","preview")["document"],{k:v for k,v in spec.items() if k!="outbound"})
        graph["nodes"][0]["text"]="x"*1025
        with self.assertRaises(GraphContractError):
            compile_graph(graph)
        node=graph["nodes"][0]
        node["text"]=CAPTION
        node["config"]={"url":"https://example.com/presentation.pdf"}
        compile_graph(graph)
        self.assertEqual(delivery_text(node),CAPTION+"\nhttps://example.com/presentation.pdf")

if __name__=="__main__":
    unittest.main()
