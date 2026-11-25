"""No-send end-to-end contract: 7-day Horary campaign, AI drafts, studio, calendar, runner."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from crm_context_memory_v1 import init, upsert_product
from marketing_campaign_core_v1 import register as core_register, read
from marketing_campaign_planner_v1 import register as planner_register
from marketing_campaign_content_v1 import register as content_register
from marketing_content_generation_v1 import register as generation_register
from marketing_campaign_schedule_v1 import register as schedule_register
from marketing_campaign_lifecycle_v1 import register as lifecycle_register
from marketing_studio_cards_v1 import register as studio_register
from marketing_campaign_preflight_v1 import register as preflight_register
from marketing_campaign_analytics_v1 import register as analytics_register
from marketing_publication_runner_v1 import run_once


class HoraryCampaignFullRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dbfile=Path(self.tmp.name)/"campaign.sqlite"
        root=patch("marketing_studio_cards_v1.ASSET_ROOT",Path(self.tmp.name)/"images")
        root.start()
        self.addCleanup(root.stop)
        con=self.connect()
        init(con)
        upsert_product(con,product_id="horary_five",name="Хорар — 5 питань",
                       description="Розбір п’яти питань за методикою хорарної астрології",
                       audience="both",tags=["астрологія"],price_minor=5000,currency="EUR")
        con.close()
        app=FastAPI()
        router=APIRouter(prefix="/api/crm")
        for register in (core_register,planner_register,content_register,generation_register,
                         schedule_register,lifecycle_register,studio_register,
                         preflight_register,analytics_register):
            register(router,lambda:None,self.connect)
        app.include_router(router)
        self.client=TestClient(app)
        self.base="/api/crm/marketing/v1"
        self.draft={"title":"[AI MARKETING TEST V1] Хорар — 7 днів",
                    "product_ids":["horary_five"],"audience":"Зацікавлені клієнти",
                    "goal":"Пояснити формат консультації",
                    "start_date":(date.today()+timedelta(days=14)).isoformat(),
                    "days":7,"timezone":"Europe/Berlin","platforms":["instagram"],
                    "task":"Підготувати ознайомчі пости, без перебільшень"}

    def connect(self):
        db=sqlite3.connect(self.dbfile)
        db.row_factory=sqlite3.Row
        return db

    def request(self,method,url,**kwargs):
        result=self.client.request(method,url,**kwargs)
        self.assertEqual(result.status_code,200,(method,url,result.status_code,result.text))
        return result.json()

    def test_regenerate_preserves_history_and_rebuilds_plan(self):
        def ai(context,kind):
            if kind=="strategy":
                return {k:context.get("clarification") or "Початкова стратегія" for k in ("positioning","audience","goal","pillars","approach","metrics")}
            return {"items":[{"date":day,"platform":"instagram","product_id":"horary_five","format":"image_post","topic":context["strategy"]["approach"],"hook":"Питання","cta":"Direct"} for day in context["dates"]]}
        calls=[]
        def tracked_ai(context,kind):
            calls.append(kind)
            return ai(context,kind)
        with patch("marketing_campaign_planner_v1.generate",side_effect=tracked_ai), patch("marketing_campaign_planner_v1.audit_strategy",return_value=[]) as audit:
            c=self.request("POST",self.base+"/campaigns",json=self.draft)
            url=self.base+"/campaigns/"+c["id"]
            first=self.request("POST",url+"/strategy",json={"revision":c["revision"]})
            plan=self.request("POST",url+"/plan",json={"revision":first["campaign"]["revision"]})
            body={"revision":plan["campaign"]["revision"],"clarification":"Почати з інтриги"}
            updated=self.request("POST",url+"/strategy/regenerate",json=body)
            self.assertEqual(updated["campaign"]["id"],c["id"])
            self.assertEqual(updated["campaign"]["status"],"PLAN_READY")
            self.assertEqual(updated["plan"][0]["topic"],"Почати з інтриги")
            self.assertEqual(calls,["strategy","plan","strategy","plan"])
            self.assertEqual(audit.call_args.args[0]["clarification"],"Почати з інтриги")
            history=self.request("GET",url+"/artifacts")
            self.assertEqual(len(history),4)
            self.assertEqual(self.client.post(url+"/strategy/regenerate",json=body).status_code,409)
            self.request("POST",url+"/content",json={"revision":updated["campaign"]["revision"]})
            self.assertEqual(self.client.post(url+"/strategy/regenerate",json={"revision":updated["campaign"]["revision"]}).status_code,409)

    def test_failed_regeneration_keeps_previous_strategy_and_plan(self):
        def ai(context,kind):
            if kind=="strategy":
                return {k:"Підхід" for k in ("positioning","audience","goal","pillars","approach","metrics")}
            return {"items":[{"date":day,"platform":"instagram","product_id":"horary_five",
                              "format":"image_post","topic":"Збережений план","hook":"Запитання","cta":"Direct"}
                             for day in context["dates"]]}
        def audit(context,strategy):
            if context.get("clarification"):
                return [{"passed":False,"requirement":"Інтрига","reason":"Вимога не виконана"}]
            return []
        with patch("marketing_campaign_planner_v1.generate",side_effect=ai),patch("marketing_campaign_planner_v1.audit_strategy",side_effect=audit):
            campaign=self.request("POST",self.base+"/campaigns",json=self.draft)
            url=self.base+"/campaigns/"+campaign["id"]
            initial=self.request("POST",url+"/strategy",json={"revision":campaign["revision"]})
            planned=self.request("POST",url+"/plan",json={"revision":initial["campaign"]["revision"]})
            old_revision=planned["campaign"]["revision"]
            old_artifacts=self.request("GET",url+"/artifacts")
            rejected=self.client.post(url+"/strategy/regenerate",json={"revision":old_revision,"clarification":"Інтрига"})
            self.assertEqual(rejected.status_code,422,rejected.text)
            persisted=self.request("GET",url+"/artifacts")
            self.assertEqual(persisted,old_artifacts)
            after=self.request("GET",self.base+"/campaigns")
            self.assertEqual(next(c for c in after if c["id"]==campaign["id"])["revision"],old_revision)

    def test_full_seven_day_route_has_no_external_send(self):
        config={
            "MARKETING_WORKER_ENABLED":"0",
            "MARKETING_PUBLICATION_LIVE_ENABLED":"0",
            "MARKETING_STUDIO_PUBLIC_ENABLED":"1",
            "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://assets.example.org",
            "MARKETING_MEDIA_PUBLIC_HOSTS":"assets.example.org",
        }
        calls={"strategy":0,"plan":0,"copy":0,"transport":0}
        def ai(context,kind):
            calls[kind]+=1
            if kind=="strategy":
                return {key:"Підтверджений підхід" for key in
                        ("positioning","audience","goal","pillars","approach","metrics")}
            return {"items":[{"date":day,"platform":"instagram","product_id":"horary_five",
                              "format":"image_post","topic":"Хорар і питання",
                              "hook":"Хорар: 5 питань","cta":"Напишіть ХОРАР"}
                             for day in context["dates"]]}
        def copy(context):
            calls["copy"]+=1
            return "Хорар допомагає розглянути конкретне питання. Деталі уточнюйте особисто."
        with patch.dict(os.environ,config),patch(
            "marketing_campaign_planner_v1.generate",side_effect=ai),patch(
            "marketing_content_generation_v1.generate_copy",side_effect=copy),patch("marketing_campaign_planner_v1.audit_strategy",return_value=[]):
            campaign=self.request("POST",self.base+"/campaigns",json=self.draft)
            cid=campaign["id"]
            url=self.base+"/campaigns/"+cid
            strategy=self.request("POST",url+"/strategy",json={"revision":campaign["revision"]})
            self.assertEqual(strategy["campaign"]["status"],"STRATEGY_READY")
            plan=self.request("POST",url+"/plan",json={"revision":strategy["campaign"]["revision"]})
            self.assertEqual(plan["campaign"]["status"],"PLAN_READY")
            self.assertEqual(len(plan["plan"]),7)
            self.assertTrue(all(x["format"]=="image_post" for x in plan["plan"]))
            items=self.request("POST",url+"/content",
                               json={"revision":plan["campaign"]["revision"]})
            self.assertEqual(len(items),7)
            self.assertEqual(len(self.request("GET",url+"/content")),7)
            generated=self.request("POST",url+"/content/generate-batch?limit=5")
            self.assertEqual(generated["remaining"],2)
            self.assertEqual(calls["copy"],5)
            generated=self.request("POST",url+"/content/generate-batch?limit=5")
            self.assertEqual(generated["remaining"],0)
            self.assertEqual(calls["copy"],7)
            content=self.request("GET",url+"/content")
            self.assertTrue(all(x["status"]=="REVIEW_REQUIRED" for x in content))
            for i,item in enumerate(content):
                ref=url+"/content/"+item["id"]
                artwork=self.request("POST",ref+"/render-card",
                    json={"revision":item["revision"],"palette":"burgundy"})
                self.assertEqual(artwork["status"],"VERIFIED_PUBLIC")
                self.request("POST",ref+"/approve",json={"revision":item["revision"]})
            latest=self.request("GET",self.base+"/campaigns")
            c=next(x for x in latest if x["id"]==cid)
            self.assertEqual(c["status"],"READY")
            schedule=self.request("POST",url+"/schedule",json={
                "revision":c["revision"],
                "slots":[{"content_id":item["id"],"content_revision":item["revision"],
                          "local_time":item["brief"]["date"]+"T12:00:00"}
                         for item in content]})
            self.assertEqual(len(schedule["publications"]),7)
            check=self.request("GET",url+"/preflight")
            self.assertTrue(check["content_ready"],check["blockers"])
            self.assertFalse(check["publishing_enabled"])
            active=self.request("POST",url+"/lifecycle/activate",json={
                "revision":schedule["campaign"]["revision"],"confirm":True})
            self.assertEqual(active["status"],"ACTIVE")
            def fake_transport(job,item):
                calls["transport"]+=1
                return "1234567890123456"
            self.assertFalse(run_once(self.connect,{"instagram":fake_transport}))
            self.assertEqual(calls["transport"],0)
            self.assertEqual(calls["strategy"],1)
            self.assertEqual(calls["plan"],1)
            self.assertEqual(calls["copy"],7)
            report=self.request("GET",url+"/analytics")
            self.assertEqual(report["confirmed_publications"],0)
            self.assertEqual(len(report["publications"]),7)
            # Exercise due work using only the injected in-process transport.
            from marketing_campaign_core_v1 import now
            from marketing_publication_worker_v1 import claim
            db=self.connect()
            try:
                db.execute("UPDATE marketing_publication_v1 SET scheduled_utc=? WHERE campaign_id=?",("2000-01-01T00:00:00+00:00",cid))
                db.commit()
                self.assertIsNone(claim(db,{"instagram"}))
            finally:
                db.close()
            with patch.dict(os.environ,{"MARKETING_PUBLICATION_LIVE_ENABLED":"1"}):
                for _ in range(7):
                    self.assertTrue(run_once(self.connect,{"instagram":fake_transport}))
                self.assertFalse(run_once(self.connect,{"instagram":fake_transport}))
            self.assertEqual(calls["transport"],7)
            db=self.connect()
            try:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM marketing_publication_v1 WHERE campaign_id=? AND status='PUBLISHED'",(cid,)).fetchone()[0],7)
            finally:
                db.close()


    def test_unsupported_ai_format_is_flagged_before_activation(self):
        from marketing_campaign_planner_v1 import validate_plan
        d=(date.today()+timedelta(days=4)).isoformat()
        result=validate_plan({"items":[
            {"date":d,"platform":"instagram","product_id":"horary_five",
             "format":"carousel","topic":"Ознайомлення","hook":"Хорар","cta":"Напишіть"}]},
            [d],{"horary_five"},{"instagram"})
        self.assertTrue(result[0]["requires_manual_format_review"])


    def test_supported_instagram_formats(self):
        from marketing_campaign_planner_v1 import validate_plan
        d = (date.today()+timedelta(days=4)).isoformat()

        for fmt in ("image_post", "reels", "stories"):
            with self.subTest(format=fmt):
                result = validate_plan({"items":[{
                    "date": d,
                    "platform": "instagram",
                    "product_id": "horary_five",
                    "format": fmt,
                    "topic": "Ознайомлення",
                    "hook": "Хорар",
                    "cta": "Напишіть"
                }]}, [d], {"horary_five"}, {"instagram"})

                self.assertFalse(
                    result[0].get("requires_manual_format_review", False)
                )


if __name__=="__main__":
    unittest.main()
