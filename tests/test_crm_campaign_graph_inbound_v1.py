import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_campaign_graph_inbound_v1 import accept_verified_inbound
from crm_campaign_graph_sessions_v1 import _schema


class VerifiedInboundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "crm.sqlite")
        db = self.connect()
        db.execute("CREATE TABLE crm_identities(contact_id TEXT,platform TEXT,external_id TEXT)")
        db.execute("CREATE TABLE crm_telegram_bindings(contact_id TEXT,chat_id TEXT,destination_kind TEXT,business_connection_id TEXT)")
        db.execute("INSERT INTO crm_identities VALUES ('c1','instagram','ig-1')")
        db.execute("INSERT INTO crm_telegram_bindings VALUES ('c1','1001','bot','')")
        _schema(db)
        graph = {"nodes":[
            {"id":"campaign_0","kind":"message","text":"Hi"},
            {"id":"campaign_1","kind":"wait"},
            {"id":"campaign_2","kind":"branch"},
            {"id":"campaign_3","kind":"end"},
            {"id":"campaign_4","kind":"end"}],
            "edges":[
                {"from":"campaign_0","to":"campaign_1","label":"sent"},
                {"from":"campaign_1","to":"campaign_2","label":"response"},
                {"from":"campaign_2","to":"campaign_3","label":"yes"},
                {"from":"campaign_2","to":"campaign_4","label":"no"}]}
        for channel in ("instagram","telegram"):
            db.execute("INSERT INTO crm_campaign_graph_sessions_v1 VALUES (?,?,?,?,?,?,?,?)",
                       ("campaign-a","c1",channel,json.dumps(graph),"campaign_1",
                        "waiting_for_verified_inbound",0,"now"))
        db.commit()
        db.close()

    def tearDown(self):
        self.tmp.cleanup()

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def test_unauthenticated_rejected(self):
        with self.assertRaises(PermissionError):
            accept_verified_inbound(self.connect, channel="instagram",
                                    provider_sender_id="ig-1",provider_event_id="e1")
        db=self.connect()
        self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_campaign_graph_events_v1").fetchone()[0],0)
        db.close()

    def test_instagram_verified_and_deduplicated(self):
        first=accept_verified_inbound(self.connect, channel="instagram",
            provider_sender_id="ig-1",provider_event_id="e1",verified_by_adapter=True)
        self.assertEqual(first["advanced"],1)
        second=accept_verified_inbound(self.connect, channel="instagram",
            provider_sender_id="ig-1",provider_event_id="e1",verified_by_adapter=True)
        self.assertEqual(second["duplicates"],1)
        db=self.connect()
        row=db.execute("SELECT node_id,status,revision FROM crm_campaign_graph_sessions_v1 WHERE channel='instagram'").fetchone()
        self.assertEqual(tuple(row),("campaign_2","awaiting_operator_classification",1))
        db.close()

    def test_telegram_verified(self):
        result=accept_verified_inbound(self.connect, channel="telegram",
            provider_sender_id="1001",provider_event_id="u77",verified_by_adapter=True)
        self.assertEqual(result["advanced"],1)

    def test_unknown_sender_cannot_advance(self):
        result=accept_verified_inbound(self.connect, channel="telegram",
            provider_sender_id="9999",provider_event_id="u77",verified_by_adapter=True)
        self.assertEqual(result["advanced"],0)

    def test_paused_session_does_not_advance(self):
        db=self.connect()
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET status='paused:waiting_for_verified_inbound' WHERE channel='telegram'")
        db.commit()
        db.close()
        result=accept_verified_inbound(self.connect, channel="telegram",
            provider_sender_id="1001",provider_event_id="paused1",verified_by_adapter=True)
        self.assertEqual(result["advanced"],0)
        self.assertTrue(result["graph_owned"])
        db=self.connect()
        row=db.execute("SELECT node_id,status,revision FROM crm_campaign_graph_sessions_v1 WHERE channel='telegram'").fetchone()
        self.assertEqual(tuple(row),("campaign_1","paused:waiting_for_verified_inbound",0))
        db.close()

    def test_wait_can_transition_directly_to_end(self):
        graph={"start":"wait","nodes":[{"id":"wait","kind":"wait"},{"id":"finish","kind":"end"}],
               "edges":[{"from":"wait","to":"finish","label":"response"}]}
        db=self.connect()
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET graph_json=?,node_id='wait' WHERE channel='telegram'",(json.dumps(graph),))
        db.commit()
        db.close()
        result=accept_verified_inbound(self.connect, channel="telegram",
            provider_sender_id="1001",provider_event_id="direct1",verified_by_adapter=True)
        self.assertEqual(result["advanced"],1)
        db=self.connect()
        row=db.execute("SELECT node_id,revision FROM crm_campaign_graph_sessions_v1 WHERE channel='telegram'").fetchone()
        self.assertEqual(tuple(row),("finish",1))
        db.close()

    def enable_local_ai(self):
        db = self.connect()
        raw = db.execute("SELECT graph_json FROM crm_campaign_graph_sessions_v1 WHERE channel='telegram'").fetchone()[0]
        graph = json.loads(raw)
        graph["nodes"][2]["config"] = {"ai_mode":"auto","ai_provider":"local"}
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET graph_json=? WHERE channel='telegram'",(json.dumps(graph),))
        db.commit()
        db.close()

    def test_verified_text_advances_local_ai_once(self):
        from unittest.mock import patch
        self.enable_local_ai()
        with patch("crm_graph_ai_router_v1.classify_branch",return_value={"branch_label":"yes"}) as classify:
            args = dict(channel="telegram",provider_sender_id="1001",provider_event_id="ai1",verified_by_adapter=True,message_text="Interested")
            self.assertEqual(accept_verified_inbound(self.connect,**args)["advanced"],2)
            self.assertEqual(accept_verified_inbound(self.connect,**args)["advanced"],0)
            classify.assert_called_once()
        db = self.connect()
        self.assertEqual(tuple(db.execute("SELECT node_id,revision FROM crm_campaign_graph_sessions_v1 WHERE channel='telegram'").fetchone()),("campaign_3",2))
        db.close()

    def test_takeover_blocks_verified_text(self):
        from unittest.mock import patch
        from crm_graph_takeover_v1 import hold_if_specialist
        self.enable_local_ai()
        db = self.connect()
        hold_if_specialist(db,"c1","telegram","human_handoff")
        db.commit()
        db.close()
        with patch("crm_graph_ai_router_v1.classify_branch") as classify:
            result = accept_verified_inbound(self.connect,channel="telegram",provider_sender_id="1001",provider_event_id="held1",verified_by_adapter=True,message_text="Interested")
            self.assertEqual(result["advanced"],0)
            classify.assert_not_called()

    def test_graph_ownership_without_transition(self):
        db = self.connect()
        db.execute("UPDATE crm_campaign_graph_sessions_v1 SET node_id='campaign_2',status='awaiting_operator_classification' WHERE channel='telegram'")
        db.commit()
        db.close()
        result = accept_verified_inbound(self.connect,channel="telegram",provider_sender_id="1001",provider_event_id="owned",verified_by_adapter=True)
        self.assertEqual(result["advanced"],0)
        self.assertTrue(result["graph_owned"])


if __name__ == "__main__":
    unittest.main()
