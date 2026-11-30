"""Offline native JPEG creative tests: preview, revision fencing and public opt-in."""
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, APIRouter
from fastapi.testclient import TestClient

from crm_context_memory_v1 import init, upsert_product
from marketing_campaign_core_v1 import Draft, digest, facts, now
from marketing_studio_cards_v1 import (
    CardInput, create_card, schema, register, register_public, select_card
)
from marketing_verified_assets_v1 import resolver
from marketing_campaign_preflight_v1 import inspect as preflight
from marketing_campaign_lifecycle_v1 import transition, Command
from marketing_campaign_schedule_v1 import schema as schedule_schema
from fastapi import HTTPException


class StudioCardsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.sqlite"
        self.patch_root = patch("marketing_studio_cards_v1.ASSET_ROOT",
                                Path(self.tmp.name) / "cards")
        self.patch_root.start()
        self.addCleanup(self.patch_root.stop)
        self.db = self.connect()
        self.addCleanup(self.db.close)
        init(self.db)
        upsert_product(self.db, product_id="horary_five", name="Хорар 5 питань",
                       description="Індивідуальна консультація", audience="both",
                       tags=[], active=True, price_minor=5000, currency="EUR")
        schema(self.db)
        draft = Draft(title="Хорар 7 днів", product_ids=["horary_five"],
                      audience="Зацікавлені", goal="Пояснити продукт",
                      start_date="2026-12-01", days=7,
                      platforms=["instagram"])
        self.db.execute("INSERT INTO marketing_campaign_v1 VALUES(?,?,?,?,?,?)",
                        ("campaign", draft.model_dump_json(),
                         digest(facts(self.db, draft)), "REVIEW_REQUIRED", 2, now()))
        brief = {"date": "2026-12-01", "product_id": "horary_five",
                 "platform": "instagram", "format": "image_post",
                 "topic": "Що таке хорар?", "hook": "Хорар: 5 питань",
                 "cta": "Напишіть ХОРАР"}
        self.db.execute("INSERT INTO marketing_content_v1 VALUES(?,?,?,?,?,?,?)",
                        ("content", "campaign", 2, 0, json.dumps(brief, ensure_ascii=False),
                         1, "REVIEW_REQUIRED"))
        self.db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,?,?,?)",
                        ("content", 1, "Хорар: 5 питань", now()))
        self.db.commit()
        app = FastAPI()
        router = APIRouter(prefix="/api/crm")
        register(router, lambda: None, self.connect)
        app.include_router(router)
        register_public(app, self.connect)
        self.client = TestClient(app)
        self.url = "/api/crm/marketing/v1/campaigns/campaign/content/content"
        self.body = {"revision": 1, "palette": "burgundy",
                     "headline": "Хорар: 5 питань",
                     "subtitle": "Як працює метод"}

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def test_draft_render_private_and_carry_on_first_text_save(self):
        from marketing_campaign_content_v1 import register as register_content
        from marketing_voice_zonos3_v1 import scope
        self.db.execute("DELETE FROM marketing_content_version_v1 WHERE content_id='content'")
        self.db.execute("UPDATE marketing_content_v1 SET revision=0,status='DRAFT' WHERE id='content'")
        self.db.execute("UPDATE marketing_campaign_v1 SET status='PLAN_READY' WHERE id='campaign'")
        self.db.commit()
        config={"MARKETING_STUDIO_PUBLIC_ENABLED":"1",
                "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://studio.example.org",
                "MARKETING_MEDIA_PUBLIC_HOSTS":"studio.example.org"}
        with patch.dict(os.environ, config), patch("marketing_voice_zonos3_v1.STORE",Path(self.tmp.name)/"voices"):
            source=scope("campaign","content",0)
            source.mkdir(parents=True)
            asset="a"*32
            (source/(asset+".json")).write_text(json.dumps({"revision":0,"asset_id":asset}))
            (source/(asset+".wav")).write_bytes(b"draft fixture")
            (source/"headline.latest").write_text(asset)
            response=self.client.post(self.url+"/render-card",json=dict(self.body,revision=0))
            self.assertEqual(response.status_code,200,response.text)
            result=response.json()
            self.assertEqual(result["status"],"PREVIEW_ONLY")
            self.assertIsNone(result["public_url"])
            self.assertFalse(result["outbound"])
            self.assertEqual(self.client.get(result["preview_url"]).status_code,200)
            self.assertEqual(self.client.get("/marketing-media/v1/"+result["asset_id"]+".jpg").status_code,404)
            self.assertEqual(self.client.post(self.url+"/studio-assets/"+result["asset_id"]+"/select").status_code,409)
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM marketing_verified_asset_v1").fetchone()[0],0)
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM marketing_selected_asset_v1").fetchone()[0],0)
            app=FastAPI()
            router=APIRouter(prefix="/api/crm")
            register_content(router,lambda:None,self.connect)
            app.include_router(router)
            saved=TestClient(app).put(self.url,json={"revision":1,"text":"Перший текст"})
            self.assertEqual(saved.status_code,200,saved.text)
            assets=self.client.get(self.url+"/studio-assets").json()
            migrated=next(a for a in assets if a["asset_id"]==result["asset_id"])
            self.assertEqual(migrated["revision"],1)
            self.assertEqual(migrated["status"],"PREVIEW_ONLY")
            self.assertFalse(migrated["selected"])
            self.assertIsNone(resolver(self.connect)("content",1))
            self.assertEqual(json.loads((source/(asset+".json")).read_text())["revision"],0)
            target=scope("campaign","content",1)
            self.assertEqual(json.loads((target/(asset+".json")).read_text())["revision"],1)
            self.assertEqual((target/(asset+".wav")).read_bytes(),b"draft fixture")
            self.assertEqual((target/"headline.latest").read_text(),asset)

    def test_draft_ai_director_allowed_but_active_denied(self):
        from marketing_ai_director_v1 import register as register_director
        self.db.execute("UPDATE marketing_content_v1 SET revision=0,status='DRAFT' WHERE id='content'")
        self.db.execute("UPDATE marketing_campaign_v1 SET status='PLAN_READY' WHERE id='campaign'")
        self.db.commit()
        app=FastAPI()
        router=APIRouter(prefix="/api/crm")
        register_director(router,lambda:None,self.connect)
        app.include_router(router)
        client=TestClient(app)
        payload={"revision":0,"mode":"local","layers":[{"id":0,"text":"Вітаю","animation":"none"}]}
        with patch.dict(os.environ,{"AI_DIRECTOR_ENABLED":"1"}),patch("marketing_ai_director_v1.make_plan",return_value={"provider":"local","choices":[{"id":0,"animation":"zoom"}]}):
            response=client.post(self.url+"/ai-director/animation-plan",json=payload)
            self.assertEqual(response.status_code,200,response.text)
            self.db.execute("UPDATE marketing_campaign_v1 SET status='ACTIVE' WHERE id='campaign'")
            self.db.commit()
            self.assertEqual(client.post(self.url+"/ai-director/animation-plan",json=payload).status_code,409)

    def test_card_preview_only_no_public_leak(self):
        with patch.dict(os.environ, {"MARKETING_STUDIO_PUBLIC_ENABLED": "0"}):
            response = self.client.post(self.url + "/render-card", json=self.body)
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertEqual(result["status"], "PREVIEW_ONLY")
            self.assertEqual(result["preview_url"], self.url + "/studio-assets/" + result["asset_id"])
            preview = self.client.get(result["preview_url"])
            self.assertEqual(preview.status_code, 200)
            self.assertTrue(preview.content.startswith(b"\xff\xd8"))
            self.assertEqual(self.client.get("/marketing-media/v1/" +
                             result["asset_id"] + ".jpg").status_code, 404)
            self.assertIsNone(resolver(self.connect)("content", 1))

    def test_public_verified_card_and_selection(self):
        config = {"MARKETING_STUDIO_PUBLIC_ENABLED": "1",
                  "MARKETING_STUDIO_PUBLIC_BASE_URL": "https://studio.example.org",
                  "MARKETING_MEDIA_PUBLIC_HOSTS": "studio.example.org"}
        with patch.dict(os.environ, config):
            first = self.client.post(self.url + "/render-card", json=self.body)
            self.assertEqual(first.status_code, 200, first.text)
            a = first.json()
            self.assertEqual(a["status"], "VERIFIED_PUBLIC")
            image = self.client.get("/marketing-media/v1/" + a["asset_id"] + ".jpg")
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.headers["content-type"], "image/jpeg")
            second = self.client.post(self.url + "/render-card",
                                      json=dict(self.body, palette="navy"))
            self.assertEqual(second.status_code, 200, second.text)
            b = second.json()
            assets = self.client.get(self.url + "/studio-assets").json()
            self.assertEqual(len(assets), 2)
            self.assertTrue(next(x for x in assets if x["asset_id"] == a["asset_id"])["selected"])
            chosen = self.client.post(self.url + "/studio-assets/" + b["asset_id"] + "/select")
            self.assertEqual(chosen.status_code, 200, chosen.text)
            self.db.execute("UPDATE marketing_content_v1 SET status='APPROVED' WHERE id='content'")
            self.db.commit()
            resolved = resolver(self.connect)("content", 1)
            self.assertEqual(resolved["asset_id"], b["asset_id"])

    def schedule_task(self, fmt="image_post"):
        schedule_schema(self.db)
        brief=self.db.execute("SELECT brief_json FROM marketing_content_v1 WHERE id='content'").fetchone()[0]
        value=json.loads(brief)
        value["format"]=fmt
        self.db.execute("UPDATE marketing_content_v1 SET status='APPROVED',brief_json=? WHERE id='content'",
                        (json.dumps(value,ensure_ascii=False),))
        self.db.execute("UPDATE marketing_campaign_v1 SET status='SCHEDULED',revision=3 WHERE id='campaign'")
        self.db.execute("""INSERT INTO marketing_publication_v1 VALUES
            ('pub','campaign','content',1,'instagram','2030-01-01T12:00:00+00:00','SCHEDULED',?)""",
            (now(),))
        self.db.commit()

    def test_preflight_blocks_missing_media_and_activation(self):
        self.schedule_task()
        report=preflight(self.db,"campaign")
        self.assertFalse(report["content_ready"])
        self.assertIn("VERIFIED_IMAGE_SELECTION_REQUIRED", {x["code"] for x in report["blockers"]})
        with self.assertRaises(HTTPException) as ctx:
            transition(self.db,"campaign","activate",Command(revision=3,confirm=True))
        self.assertEqual(ctx.exception.status_code,409)
        self.assertEqual(self.db.execute("SELECT status FROM marketing_campaign_v1 WHERE id='campaign'").fetchone()[0],"SCHEDULED")

    def test_preflight_blocks_reels_even_with_image(self):
        config={"MARKETING_STUDIO_PUBLIC_ENABLED":"1",
                "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://studio.example.org",
                "MARKETING_MEDIA_PUBLIC_HOSTS":"studio.example.org"}
        with patch.dict(os.environ,config):
            media=self.client.post(self.url+"/render-card",json=self.body)
            self.assertEqual(media.status_code,200,media.text)
            self.schedule_task(fmt="reels")
            report=preflight(self.db,"campaign")
            self.assertIn("INSTAGRAM_FORMAT_UNSUPPORTED",{x["code"] for x in report["blockers"]})

    def test_preflight_accepts_verified_selected_image_without_posting(self):
        config={"MARKETING_STUDIO_PUBLIC_ENABLED":"1",
                "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://studio.example.org",
                "MARKETING_MEDIA_PUBLIC_HOSTS":"studio.example.org",
                "MARKETING_PUBLICATION_LIVE_ENABLED":"0",
                "MARKETING_WORKER_ENABLED":"0"}
        with patch.dict(os.environ,config):
            rendered=self.client.post(self.url+"/render-card",json=self.body)
            self.assertEqual(rendered.status_code,200,rendered.text)
            self.schedule_task()
            check=preflight(self.db,"campaign")
            self.assertTrue(check["content_ready"],check["blockers"])
            self.assertFalse(check["publishing_enabled"])
            self.assertEqual(check["blockers"],[])

    def test_can_add_media_after_content_approval_and_schedule(self):
        self.schedule_task()
        config={"MARKETING_STUDIO_PUBLIC_ENABLED":"1",
                "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://studio.example.org",
                "MARKETING_MEDIA_PUBLIC_HOSTS":"studio.example.org"}
        with patch.dict(os.environ,config):
            response=self.client.post(self.url+"/render-card",json=self.body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertTrue(preflight(self.db,"campaign")["content_ready"])
            transition(self.db,"campaign","activate",Command(revision=3,confirm=True))
            denied=self.client.post(self.url+"/render-card",json=self.body)
            self.assertEqual(denied.status_code,409)

    def test_corrupted_asset_is_not_served_or_approved(self):
        config={"MARKETING_STUDIO_PUBLIC_ENABLED":"1",
                "MARKETING_STUDIO_PUBLIC_BASE_URL":"https://studio.example.org",
                "MARKETING_MEDIA_PUBLIC_HOSTS":"studio.example.org"}
        with patch.dict(os.environ,config):
            result=self.client.post(self.url+"/render-card",json=self.body)
            self.assertEqual(result.status_code,200,result.text)
            asset_id=result.json()["asset_id"]
            from marketing_studio_cards_v1 import asset_path
            asset_path(asset_id).write_bytes(b"invalid-image")
            self.assertEqual(self.client.get("/marketing-media/v1/"+asset_id+".jpg").status_code,404)
            self.schedule_task()
            self.assertIn("LOCAL_STUDIO_ASSET_INTEGRITY_FAILURE",
                          {x["code"] for x in preflight(self.db,"campaign")["blockers"]})

    def test_revision_fencing_and_foreign_path(self):
        wrong = self.client.post(self.url + "/render-card",
                                 json=dict(self.body, revision=2))
        self.assertEqual(wrong.status_code, 409)
        self.assertEqual(self.client.get(
            "/api/crm/marketing/v1/campaigns/other/content/content/studio-assets").status_code, 404)
        self.assertEqual(self.client.get(
            "/api/crm/marketing/v1/campaigns/campaign/content/content/studio-assets/../../etc").status_code, 404)

    def test_invalid_public_host_is_preview_only(self):
        config = {"MARKETING_STUDIO_PUBLIC_ENABLED": "1",
                  "MARKETING_STUDIO_PUBLIC_BASE_URL": "https://unexpected.invalid",
                  "MARKETING_MEDIA_PUBLIC_HOSTS": "studio.example.org"}
        with patch.dict(os.environ, config):
            result = self.client.post(self.url + "/render-card", json=self.body)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["status"], "PREVIEW_ONLY")


    def video_config(self):
        return {
            "MARKETING_STUDIO_PUBLIC_ENABLED": "1",
            "MARKETING_STUDIO_PUBLIC_BASE_URL": "https://studio.example.org",
            "MARKETING_MEDIA_PUBLIC_HOSTS": "studio.example.org",
            "MARKETING_PUBLICATION_LIVE_ENABLED": "0",
            "MARKETING_WORKER_ENABLED": "0"
        }

    def test_real_reel_full_media_route(self):
        self.schedule_task(fmt="reels")

        with patch.dict(os.environ, self.video_config()):
            response = self.client.post(
                self.url + "/render-card",
                json=dict(self.body, kind="video", duration=3)
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset = response.json()

            self.assertEqual(asset["kind"], "video")
            self.assertEqual(asset["status"], "VERIFIED_PUBLIC")
            self.assertFalse(asset["outbound"])

            preview = self.client.get(asset["preview_url"])
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(preview.headers["content-type"], "video/mp4")
            self.assertEqual(preview.content[4:8], b"ftyp")

            public = self.client.get(
                "/marketing-media/v1/" + asset["asset_id"] + ".mp4"
            )
            self.assertEqual(public.status_code, 200)
            self.assertEqual(public.content, preview.content)

            selected = self.client.post(
                self.url + "/studio-assets/" +
                asset["asset_id"] + "/select"
            )
            self.assertEqual(selected.status_code, 200, selected.text)

            resolved = resolver(self.connect)("content", 1)
            self.assertEqual(resolved["kind"], "video")
            self.assertEqual(resolved["asset_id"], asset["asset_id"])

            report = preflight(self.db, "campaign")
            self.assertTrue(report["content_ready"], report["blockers"])
            self.assertFalse(report["publishing_enabled"])

            transition(
                self.db, "campaign", "activate",
                Command(revision=3, confirm=True)
            )

            from marketing_publication_worker_v1 import claim
            self.assertIsNone(claim(self.db, {"instagram"}))

    def test_video_preview_only_no_public_leak(self):
        self.schedule_task(fmt="reels")

        with patch.dict(os.environ, {
            "MARKETING_STUDIO_PUBLIC_ENABLED": "0"
        }):
            response = self.client.post(
                self.url + "/render-card",
                json=dict(self.body, kind="video", duration=3)
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset = response.json()

            self.assertEqual(asset["status"], "PREVIEW_ONLY")
            self.assertIsNone(asset["public_url"])

            self.assertEqual(
                self.client.get(asset["preview_url"]).status_code,
                200
            )
            self.assertEqual(
                self.client.get(
                    "/marketing-media/v1/" + asset["asset_id"] + ".mp4"
                ).status_code,
                404
            )
            self.assertIsNone(resolver(self.connect)("content", 1))
            self.assertFalse(preflight(self.db, "campaign")["content_ready"])

    def test_vertical_story_full_media_route(self):
        from PIL import Image

        self.schedule_task(fmt="stories")

        with patch.dict(os.environ, self.video_config()):
            response = self.client.post(
                self.url + "/render-card", json=self.body
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset = response.json()

            preview = self.client.get(asset["preview_url"])
            self.assertEqual(preview.status_code, 200)

            with Image.open(io.BytesIO(preview.content)) as image:
                self.assertEqual(image.size, (1080, 1920))

            report = preflight(self.db, "campaign")
            self.assertTrue(report["content_ready"], report["blockers"])
            self.assertFalse(report["publishing_enabled"])


if __name__ == "__main__":
    unittest.main()


class StudioTextBaselineTests(unittest.TestCase):
    def test_synced_words_and_dash_share_baseline(self):
        from PIL import ImageDraw
        from marketing_studio_cards_v1 import TextLayer, card_jpeg
        calls=[]
        original=ImageDraw.ImageDraw.text
        def record(draw, xy, text, *args, **kwargs):
            calls.append((xy,text,kwargs.get("anchor"),kwargs["font"].size))
            return original(draw,xy,text,*args,**kwargs)
        for mode,elapsed in (("word",3.0),("zoom",1.3)):
            calls.clear()
            layer=TextLayer(text="Яке запитання — ви",x=.5,y=.25,size=34,
                align="center",serif=True,color="#FFFFFF",animation=mode,
                word_times=[(0,.3),(.3,1),(1,1.5),(1,2)])
            with patch.object(ImageDraw.ImageDraw,"text",record):
                card_jpeg("","","","","burgundy",vertical=True,elapsed=elapsed,layers=[layer])
            self.assertEqual([c[1] for c in calls],["Яке","запитання","—","ви"])
            self.assertEqual(len({c[0][1] for c in calls}),1)
            self.assertTrue(all(c[2]=="ls" for c in calls))
            if mode=="zoom":
                self.assertGreater(len({c[3] for c in calls}),1)

    def test_word_positions_do_not_depend_on_zoom(self):
        from PIL import Image, ImageDraw
        from marketing_studio_cards_v1 import font, layer_word_positions
        d=ImageDraw.Draw(Image.new("RGB",(1080,1920)))
        face=font(68,True)
        line="перший місяць — і досі не"
        positions=list(layer_word_positions(d,line,face))
        self.assertEqual([v[0] for v in positions],line.split())
        self.assertAlmostEqual(positions[2][1],d.textlength("перший місяць ",font=face))
        self.assertAlmostEqual(positions[-1][1]+positions[-1][2],d.textlength(line,font=face),delta=1)
