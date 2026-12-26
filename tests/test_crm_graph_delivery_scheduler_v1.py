"""No network or real contacts: scheduler and atomic outbox capability tests."""
import hashlib
import json
import sqlite3
import tempfile
import threading
import sys
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import APIRouter, HTTPException
from crm_campaign_graph_sessions_v1 import _schema, register_graph_sessions
from crm_graph_delivery_scheduler_v1 import select_attempts, tick, validate_claim, run_forever
from crm_graph_takeover_v1 import hold_if_specialist
from crm_telegram_outbox_v1 import init_outbox, create_draft, approve, claim_send, finish_send

GRAPH = json.dumps({"start":"message","nodes":[{"id":"message","kind":"message","text":"Hello"},
                             {"id":"end","kind":"end"}],
                    "edges":[{"from":"message","to":"end","label":"sent"}]})
DIGEST = hashlib.sha256(GRAPH.encode()).hexdigest()


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.sqlite"
        flags = patch.dict("os.environ", {"CRM_GRAPH_AUTO_DELIVERY_ENABLED":"1",
                                         "CRM_CLIENT_SEND_ENABLED":"1"})
        flags.start()
        self.addCleanup(flags.stop)
        db = self.connect()
        _schema(db)
        init_outbox(db)
        db.executescript("""
        CREATE TABLE crm_graph_delivery_permissions_v1(
            campaign_id TEXT,contact_id TEXT,graph_hash TEXT,
            PRIMARY KEY(campaign_id,contact_id));
        CREATE TABLE crm_graph_telegram_drafts_v1(
            campaign_id TEXT,contact_id TEXT,channel TEXT,revision INTEGER,
            draft_id TEXT UNIQUE,PRIMARY KEY(campaign_id,contact_id,channel,revision));
        CREATE TABLE crm_telegram_bindings(contact_id TEXT,chat_id TEXT,destination_kind TEXT,business_connection_id TEXT);
        CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT,channel TEXT);
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('campaign','telegram');
        """)
        db.close()

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def add_session(self, contact, *, status="awaiting_operator_approval", permission=DIGEST, channel="telegram"):
        db = self.connect()
        with db:
            db.execute("INSERT INTO crm_campaign_graph_sessions_v1 VALUES (?,?,?,?,?,?,?,?)",
                       ("campaign",contact,channel,GRAPH,"message",status,0,"same"))
            if permission:
                db.execute("INSERT INTO crm_graph_delivery_permissions_v1 VALUES(?,?,?)",
                           ("campaign",contact,permission))
        db.close()

    def make_draft(self, contact="c"):
        self.add_session(contact)
        db = self.connect()
        with db:
            db.execute("INSERT INTO crm_telegram_bindings VALUES(?,?,'bot','')",(contact,"123"))
        draft = create_draft(db,contact_id=contact,destination_kind="bot",chat_id="123",
                             message_text="Hello",created_by="graph-operator")
        with db:
            db.execute("INSERT INTO crm_graph_telegram_drafts_v1 VALUES('campaign',?,'telegram',0,?)",(contact,draft))
        approve(db,draft_id=draft,operator_id="operator",expected_hash=hashlib.sha256(b"Hello").hexdigest())
        db.close()
        return draft

    def mutate(self, statement, params=()):
        db = self.connect()
        with db:
            db.execute(statement,params)
        db.close()

    def guard(self, db, draft, automatic=True):
        return validate_claim(db,campaign_id="campaign",contact_id="c",revision=0,
                              draft_id=draft,automatic=automatic)

    def test_disabled_never_connects(self):
        with patch.dict("os.environ",{"CRM_GRAPH_AUTO_DELIVERY_ENABLED":"0"}):
            self.assertFalse(tick(lambda: self.fail("DB accessed"), None)["enabled"])
        with patch.dict("os.environ",{"CRM_CLIENT_SEND_ENABLED":"0"}):
            self.assertFalse(tick(lambda: self.fail("DB accessed"), None)["enabled"])

    def test_fair_batch_and_restart_persistence(self):
        for i in range(25):
            self.add_session(f"c{i:02}")
        first = select_attempts(self.connect,now=1000)
        second = select_attempts(self.connect,now=1001)
        self.assertEqual(len(first),20)
        self.assertEqual(len(second),5)
        self.assertFalse(set(first)&set(second))
        self.assertEqual(select_attempts(self.connect,now=1002),[])
        self.assertEqual(select_attempts(self.connect,now=1060),first)

    def test_filter_paused_wrong_channel_stale_missing_and_takeover(self):
        self.add_session("good")
        self.add_session("paused",status="paused:awaiting_operator_approval")
        self.add_session("wrong",channel="instagram")
        self.add_session("stale",permission="bad")
        self.add_session("missing",permission=None)
        self.add_session("handoff")
        db=self.connect()
        with db:
            hold_if_specialist(db,"handoff","telegram","human_handoff")
        db.close()
        self.assertEqual(select_attempts(self.connect,now=1000),[("campaign","good",0)])

    def test_failure_does_not_block_next_contact(self):
        self.add_session("a")
        self.add_session("b")
        def deliver(cid,contact,revision):
            if contact=="a":
                raise RuntimeError("secret arbitrary error")
            return {"node_id":"end"}
        result=tick(self.connect,deliver)
        self.assertEqual(result["advanced"],1)
        self.assertEqual(result["items"][0]["reason"],"RuntimeError")
        self.assertTrue(result["items"][1]["advanced"])

    def test_route_and_scheduler_share_callable(self):
        router=APIRouter()
        worker=register_graph_sessions(router,lambda:None,self.connect)
        route=next(r for r in router.routes if r.path.endswith("/graph-delivery-worker-tick"))
        with patch.dict("os.environ",{"CRM_GRAPH_AUTO_DELIVERY_ENABLED":"0"}):
            self.assertEqual(route.endpoint(),worker())
        self.assertTrue(route.dependencies)

    def test_revoke_before_claim_blocks_automatic(self):
        draft=self.make_draft()
        self.mutate("DELETE FROM crm_graph_delivery_permissions_v1")
        db=self.connect()
        db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(HTTPException):
            self.guard(db,draft)
        self.assertEqual(db.execute("SELECT status FROM crm_telegram_outbox").fetchone()[0],"approved")
        # A separate, explicit human send may still be authorized.
        self.guard(db,draft,automatic=False)
        db.close()

    def test_pause_or_takeover_or_opt_out_blocks_claim(self):
        draft=self.make_draft()
        for change, reset in [
            ("UPDATE crm_campaign_graph_sessions_v1 SET status='paused:awaiting_operator_approval'",
             "UPDATE crm_campaign_graph_sessions_v1 SET status='awaiting_operator_approval'"),
            ("INSERT INTO crm_memory_facts VALUES('c','opt_out')","DELETE FROM crm_memory_facts"),
        ]:
            self.mutate(change)
            db=self.connect()
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaises(HTTPException):
                self.guard(db,draft)
            db.close()
            self.mutate(reset)
        db=self.connect()
        with db:
            hold_if_specialist(db,"c","telegram","human_handoff")
        db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(HTTPException):
            self.guard(db,draft)
        db.close()

    def test_atomic_claim_and_uncertain_no_second_claim(self):
        draft=self.make_draft()
        db=self.connect()
        db.execute("BEGIN IMMEDIATE")
        self.guard(db,draft)
        claim_send(db,draft_id=draft,operator_id="worker")
        self.assertFalse(db.in_transaction)
        finish_send(db,draft_id=draft,uncertain=True)
        with self.assertRaises(ValueError):
            claim_send(db,draft_id=draft,operator_id="worker2")
        db.close()

    def test_stale_revision_and_changed_payload_block(self):
        draft=self.make_draft()
        self.mutate("UPDATE crm_campaign_graph_sessions_v1 SET revision=1")
        db=self.connect()
        db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(HTTPException):
            self.guard(db,draft)
        db.close()
        self.mutate("UPDATE crm_campaign_graph_sessions_v1 SET revision=0")
        self.mutate("UPDATE crm_telegram_outbox SET message_text='wrong'")
        db=self.connect()
        db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(HTTPException):
            self.guard(db,draft)
        db.close()

    def test_worker_stages_sends_and_consumes_receipt_once(self):
        self.add_session("c")
        self.mutate("INSERT INTO crm_telegram_bindings VALUES('c','123','bot','')")
        router=APIRouter()
        worker=register_graph_sessions(router,lambda:None,self.connect)
        calls=[]
        def send(draft_id,item,*,before_claim,campaign_authorization):
            db=self.connect()
            db.execute("BEGIN IMMEDIATE")
            before_claim(db)
            claim_send(db,draft_id=draft_id,operator_id=item.operator_id)
            calls.append(draft_id)
            finish_send(db,draft_id=draft_id,telegram_message_id=321)
            db.close()
        fake=SimpleNamespace(_telegram_send_explicit=send,TelegramOperatorIn=SimpleNamespace)
        with patch.dict(sys.modules,{"routes.crm_api_v1":fake}):
            result=worker()
            self.assertEqual(result["advanced"],1,result)
            self.assertEqual(worker()["advanced"],0)
        self.assertEqual(len(calls),1)
        db=self.connect()
        self.assertEqual(tuple(db.execute("SELECT node_id,revision FROM crm_campaign_graph_sessions_v1").fetchone()),("end",1))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_graph_telegram_receipts_v1").fetchone()[0],1)
        self.assertEqual(db.execute("SELECT status FROM crm_telegram_outbox").fetchone()[0],"sent")
        db.close()

    def test_uncertain_delivery_stays_held_on_next_attempt(self):
        self.add_session("c")
        self.mutate("INSERT INTO crm_telegram_bindings VALUES('c','123','bot','')")
        router=APIRouter()
        worker=register_graph_sessions(router,lambda:None,self.connect)
        calls=[]
        def send(draft_id,item,*,before_claim,campaign_authorization):
            db=self.connect()
            db.execute("BEGIN IMMEDIATE")
            before_claim(db)
            claim_send(db,draft_id=draft_id,operator_id=item.operator_id)
            calls.append(draft_id)
            finish_send(db,draft_id=draft_id,uncertain=True)
            db.close()
            raise HTTPException(502,"uncertain")
        fake=SimpleNamespace(_telegram_send_explicit=send,TelegramOperatorIn=SimpleNamespace)
        with patch.dict(sys.modules,{"routes.crm_api_v1":fake}):
            self.assertEqual(worker()["advanced"],0)
            self.mutate("UPDATE crm_graph_delivery_attempts_v1 SET attempted_at=0")
            result=worker()
            self.assertEqual(result["items"][0]["reason"],"delivery_requires_manual_reconciliation")
        self.assertEqual(len(calls),1)
        db=self.connect()
        self.assertEqual(db.execute("SELECT revision FROM crm_campaign_graph_sessions_v1").fetchone()[0],0)
        self.assertEqual(db.execute("SELECT status FROM crm_telegram_outbox").fetchone()[0],"unknown")
        db.close()

    def test_stop_and_scheduler_recovers_from_exception(self):
        stop=threading.Event()
        cycles=[]
        def cycle(*,stop):
            cycles.append(1)
            if len(cycles)==1:
                raise RuntimeError("first")
            stop.set()
        with patch.object(stop,"wait",return_value=False):
            run_forever(cycle,stop)
        self.assertEqual(len(cycles),2)


if __name__ == "__main__":
    unittest.main()
