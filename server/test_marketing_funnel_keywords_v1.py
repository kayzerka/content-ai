"""Offline regression coverage for comment keyword routing and event attribution."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from marketing_funnel_bridge_v1 import keyword_matches, schema, collect, Mapping, register
from marketing_campaign_events_v1 import reconcile_unmatched, ingest_verified
from marketing_meta_bridge_v1 import normalize
from marketing_integration_status_v1 import status as integration_readiness
from fastapi import FastAPI
from fastapi.testclient import TestClient


class KeywordMatchingTest(unittest.TestCase):
    def test_word_boundaries_casefold_and_unicode(self):
        self.assertTrue(keyword_matches("ХОРАР", "Хочу хорар!"))
        self.assertTrue(keyword_matches("  Хорар  ", "хорар?"))
        self.assertFalse(keyword_matches("ХОРАР", "хорарний"))
        self.assertFalse(keyword_matches("ХОРАР", "антихорар"))
        self.assertTrue(keyword_matches("ціна", "Яка ЦІНА?"))
        self.assertTrue(keyword_matches("ХОРАР, ЦІНА", "Мене цікавить ціна"))
        self.assertTrue(keyword_matches("ХОРАР, ЦІНА", "Підкажіть про хорар"))
        self.assertFalse(keyword_matches("ХОРАР, ЦІНА", "Підкажіть про регресію"))
        self.assertFalse(keyword_matches(" , ", "Будь-що"))
        self.assertTrue(keyword_matches("п'ять питань", "Мені цікаво п'ять питань."))
        self.assertFalse(keyword_matches("ХОРАР", None))
        self.assertFalse(keyword_matches("ХОРАР", "ціна"))
        self.assertTrue(keyword_matches("", None))

    def test_only_signed_whitelisted_comments_are_normalized(self):
        payload={"object":"instagram","entry":[{"id":"ig_good","changes":[
            {"field":"comments","value":{"id":"comment42","media":{"id":"post77"},"from":{"id":"123"},"text":"ХОРАР"}},
            {"field":"likes","value":{"id":"like1","media":{"id":"post77"},"from":{"id":"234"}}}
        ]},{"id":"ig_bad","changes":[{"field":"comments","value":{"id":"bad","media":{"id":"post77"}}}]}]}
        found=list(normalize(payload, {"ig_good"}))
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["event_key"],"comment:comment42")
        self.assertEqual(found[0]["comment_text"],"ХОРАР")
        self.assertEqual(found[0]["actor_id"],"123")


    def test_direct_normalization_preserves_unlinked_and_rejects_echo(self):
        event={"sender":{"id":"123"},"recipient":{"id":"ig_good"},
               "message":{"mid":"m1","text":"ХОРАР","reply_to":{"story":{"id":"post77"}}}}
        payload={"object":"instagram","entry":[{"id":"ig_good","messaging":[
            event,dict(event,message={"mid":"m2","text":"ХОРАР"}),
            dict(event,message=dict(event["message"],is_echo=True))]}]}
        rows=list(normalize(payload,{"ig_good"}))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["event_type"],"message")
        self.assertEqual(rows[0]["comment_text"],"ХОРАР")


class IntegrationReadinessTest(unittest.TestCase):
    def test_fails_closed_and_never_exposes_tokens(self):
        clear = {key:"" for key in (
            "MARKETING_WORKER_ENABLED","MARKETING_PUBLICATION_LIVE_ENABLED",
            "IG_USER_ID","IG_ACCESS_TOKEN","MARKETING_INSTAGRAM_ENABLED",
            "MARKETING_MEDIA_PUBLIC_HOSTS","FB_PAGE_ID","FB_PAGE_ACCESS_TOKEN",
            "FB_PAGE_TOKEN_V2","MARKETING_FACEBOOK_ENABLED",
            "MARKETING_TELEGRAM_ENABLED","MARKETING_TELEGRAM_CHANNEL_ID",
            "TELEGRAM_BOT_TOKEN","BOT_TOKEN","TG_BOT_TOKEN",
            "META_APP_SECRET","MARKETING_META_ACCOUNT_IDS",
            "MARKETING_META_BRIDGE_ENABLED","MARKETING_FUNNEL_AUTO_PREPARE_ENABLED",
            "MARKETING_INSTAGRAM_INSIGHTS_ENABLED"
        )}
        with patch.dict(os.environ,clear):
            output=integration_readiness()
            self.assertTrue(output["no_external_side_effects"])
            self.assertFalse(output["platforms"]["instagram"]["ready_to_attempt"])
            self.assertFalse(output["instagram_events"]["automated_candidate_preparation_enabled"])
        with patch.dict(os.environ,dict(clear,IG_ACCESS_TOKEN="TOKEN_SHOULD_NOT_LEAK",
                                         META_APP_SECRET="SECRET_SHOULD_NOT_LEAK")):
            raw=json.dumps(integration_readiness())
            self.assertNotIn("TOKEN_SHOULD_NOT_LEAK",raw)
            self.assertNotIn("SECRET_SHOULD_NOT_LEAK",raw)

class IntegrationSettingsPersistenceTest(unittest.TestCase):
    def test_settings_are_guarded_and_restored_at_start(self):
        from marketing_integration_status_v1 import register as register_settings
        import marketing_integration_status_v1 as settings
        import marketing_runtime_v1 as runtime
        with tempfile.TemporaryDirectory() as folder, patch.object(settings, "CONFIG", Path(folder)/"flags.json"):
            app=FastAPI()
            register_settings(app,lambda:None,lambda:None)
            client=TestClient(app)
            endpoint="/marketing/v1/integrations"
            self.assertEqual(client.put(endpoint,json={"flags":{"UNKNOWN":True}}).status_code,422)
            self.assertEqual(client.put(endpoint,json={"flags":{"MARKETING_PUBLICATION_LIVE_ENABLED":True}}).status_code,422)
            saved=client.put(endpoint,json={"flags":{"MARKETING_WORKER_ENABLED":False}})
            self.assertEqual(saved.status_code,200,saved.text)
            with patch.dict(os.environ,{"MARKETING_WORKER_ENABLED":"1"}):
                from types import SimpleNamespace
                instance=SimpleNamespace(state=SimpleNamespace())
                runtime.start(instance,lambda:None)
                self.assertEqual(os.environ["MARKETING_WORKER_ENABLED"],"0")
                self.assertFalse(hasattr(instance.state,"marketing_worker_v1"))


class FunnelRoutingTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path=Path(self.dir.name)/"marketing.sqlite"
        self.db=self.connect()
        # Upgrade from legacy schema to exercise additive migration.
        self.db.execute("""CREATE TABLE marketing_funnel_mapping_v1(
            campaign_id TEXT NOT NULL,product_id TEXT NOT NULL,crm_campaign_id TEXT NOT NULL,
            PRIMARY KEY(campaign_id,product_id))""")
        schema(self.db)
        self.db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY)")
        self.db.execute("CREATE TABLE crm_identities(contact_id TEXT,platform TEXT,external_id TEXT)")
        self.db.execute("""CREATE TABLE crm_marketing_campaign_drafts_v3(
            id TEXT PRIMARY KEY,product_id TEXT,channel TEXT,updated_at TEXT)""")
        self.db.execute("INSERT INTO crm_contacts VALUES('c1')")
        self.db.execute("INSERT INTO crm_identities VALUES('c1','instagram','123')")
        self.db.execute("INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('crm1','horary_five','instagram','t1')")
        self.db.execute("INSERT INTO marketing_funnel_mapping_v1(campaign_id,product_id,crm_campaign_id,auto_prepare,keyword) VALUES('m1','horary_five','crm1',1,'ХОРАР')")
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def connect(self):
        db=sqlite3.connect(self.path)
        db.row_factory=sqlite3.Row
        return db

    def event(self,id,text,actor="123",status="ATTRIBUTED_REVIEW_REQUIRED",kind="comment"):
        self.db.execute("""INSERT INTO marketing_event_v1
            (id,platform,account_id,event_key,external_post_id,event_type,actor_id,publication_id,
             campaign_id,product_id,received_at,status,comment_text)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (id,"instagram","ig_good",id,"post77",kind,actor,"pub","m1",
             "horary_five","2026-11-25T08:00:00+00:00",status,text))
        self.db.commit()

    def test_legacy_migration_and_candidate_filter(self):
        columns={row[1] for row in self.db.execute("PRAGMA table_info(marketing_funnel_mapping_v1)")}
        self.assertTrue({"auto_prepare","keyword"} <= columns)
        self.event("ok","Хочу ХОРАР, розкажіть.")
        self.event("wrong","Хочу регресію")
        self.event("no-actor","ХОРАР",actor=None)
        mock=SimpleNamespace(_eligible=lambda user: user=="123")
        with patch.dict("sys.modules", {"crm_instagram_outbox_v1":mock}), patch(
            "marketing_funnel_bridge_v1.read",return_value={"status":"ACTIVE","product_stale":False,"draft":{}}
        ):
            first=collect(self.db,"m1",automatic=True)
            second=collect(self.db,"m1",automatic=True)
        self.assertEqual(len(first),1)
        self.assertEqual(first,second)
        self.assertEqual(first[0]["event_id"],"ok")
        self.assertEqual(first[0]["contact_id"],"c1")

    def test_direct_requires_explicit_keyword_and_identity(self):
        self.event("direct","ХОРАР",kind="message")
        with patch.dict("sys.modules",{"crm_instagram_outbox_v1":SimpleNamespace(_eligible=lambda user: user=="123")}), patch("marketing_funnel_bridge_v1.read",return_value={"status":"ACTIVE","product_stale":False,"draft":{}}):
            self.db.execute("UPDATE marketing_funnel_mapping_v1 SET keyword=''")
            self.db.commit()
            self.assertEqual(collect(self.db,"m1"),[])
            self.db.execute("UPDATE marketing_funnel_mapping_v1 SET keyword='ХОРАР'")
            self.db.commit()
            self.assertEqual(len(collect(self.db,"m1")),1)
            self.assertEqual(len(collect(self.db,"m1")),1)

    def test_no_automatic_collection_when_disabled(self):
        self.event("ok","ХОРАР")
        from marketing_funnel_bridge_v1 import collect_automatic
        with patch.dict(os.environ, {"MARKETING_FUNNEL_AUTO_PREPARE_ENABLED":"0"}):
            collect_automatic(self.connect)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM marketing_funnel_candidate_v1").fetchone()[0],0)

    def test_keyword_mapping_endpoint_preserves_candidate_history(self):
        self.event("ok","ХОРАР")
        self.db.execute("""INSERT INTO marketing_funnel_candidate_v1(event_id,campaign_id,crm_campaign_id,contact_id,created_at) VALUES
            ('ok','m1','crm1','c1','2026-11-25T08:00:00+00:00')""")
        self.db.commit()
        with patch("marketing_funnel_bridge_v1.read",
                   return_value={"draft":{"all_products":False,"product_ids":["horary_five"]}}):
            app=FastAPI()
            register(app,lambda:None,self.connect)
            client=TestClient(app)
            result=client.put("/marketing/v1/campaigns/m1/funnel-mapping",json={
                "product_id":"horary_five","crm_campaign_id":"crm1",
                "keyword":"ЦІНА","auto_prepare":True})
            self.assertEqual(result.status_code,200,result.text)
            config=client.get("/marketing/v1/campaigns/m1/funnel-mapping")
            self.assertEqual(config.status_code,200,config.text)
            self.assertEqual(config.json()["mappings"][0]["keyword"],"ЦІНА")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM marketing_funnel_candidate_v1").fetchone()[0],1)

    def test_reconcile_event_arriving_before_publication(self):
        self.db.execute("""INSERT INTO marketing_content_v1
          (id,campaign_id,plan_revision,item_index,brief_json,revision,status)
          VALUES('content','m1',1,0,?,1,'APPROVED')""",(json.dumps({"product_id":"horary_five"}),))
        self.db.execute("""INSERT INTO marketing_publication_v1
          (id,campaign_id,content_id,content_revision,platform,scheduled_utc,status,created_at)
          VALUES('pub','m1','content',1,'instagram','2026-11-25T06:00:00+00:00','PUBLISHED','2026-11-24T06:00:00+00:00')""")
        self.db.execute("""INSERT INTO marketing_publication_attempt_v1
          (publication_id,token,claimed_at,lease_until,external_id,finished_at,account_id)
          VALUES('pub','token','t1','t2','post77','t3','ig_good')""")
        self.db.commit()
        self.event("early","ХОРАР",status="UNMATCHED")
        self.assertEqual(reconcile_unmatched(self.db),1)
        self.assertEqual(reconcile_unmatched(self.db),0)
        event=self.db.execute("SELECT * FROM marketing_event_v1 WHERE id='early'").fetchone()
        self.assertEqual(event["status"],"ATTRIBUTED_REVIEW_REQUIRED")
        self.assertEqual(event["product_id"],"horary_five")
        self.assertEqual(event["publication_id"],"pub")


if __name__=="__main__":
    unittest.main()
