"""End-to-end launch intake and paid delivery with real SQLite and simulated transport."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from crm_core_v1 import connect, ingest_lead, confirm_payment
from crm_context_memory_v1 import init
from crm_course_catalog_v1 import sync_catalog
from crm_telegram_bindings_v1 import init_bindings, bind_chat
from crm_launch_trigger_v1 import schema
from crm_launch_order_v1 import tick_orders
from crm_launch_inbound_v1 import telegram_update
from crm_launch_scheduler_v1 import tick_launches
from crm_telegram_outbox_v1 import init_outbox
from crm_course_materials_v1 import configure_material, stage_material
from crm_course_auto_outbox_v1 import tick_outbox
from crm_course_publisher_v1 import publish_due_lesson
from datetime import datetime, timezone
from unittest.mock import Mock

class LaunchEndToEndIntegration(unittest.TestCase):
    def test_partial_full_duplicate_and_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=connect(Path(tmp)/'crm.sqlite')
            try:
                init(db)
                init_bindings(db)
                source=Path(tmp)/'content.sqlite'
                src=sqlite3.connect(source)
                try:
                    src.executescript("CREATE TABLE course_projects(course_key TEXT,title TEXT,description TEXT); INSERT INTO course_projects VALUES('k','Course','Test');")
                finally:
                    src.close()
                sync_catalog(db,source)
                product=db.execute("SELECT product_id FROM crm_course_catalog_v1").fetchone()[0]
                init_outbox(db)
                schema(db)
                graph={'nodes':[{'kind':'gift','config':{'message_text':'Gift','url':'https://example.com/gift'}},{'kind':'sale','config':{'product_id':product,'message_text':'Offer'}},{'kind':'payment','config':{'url':'https://example.com/pay'}},{'kind':'course','config':{'course_key':'k'}}]}
                with db:
                    db.execute("UPDATE crm_products SET active=1,price_minor=1000,currency='UAH' WHERE id=?",(product,))
                    db.execute("UPDATE crm_course_catalog_v1 SET individual_enabled=1")
                    db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+',?)",(json.dumps(graph),))
                update={'update_id':1,'message':{'chat':{'type':'private','id':123},'from':{'id':123,'is_bot':False},'text':'+'}}
                self.assertEqual(telegram_update(lambda:connect(Path(tmp)/'crm.sqlite'),update,verified=True)['status'],'GIFT_PENDING')
                self.assertEqual(telegram_update(lambda:connect(Path(tmp)/'crm.sqlite'),update,verified=True)['status'],'DUPLICATE')
                send=Mock(side_effect=[1,2,3])
                flags={k:'1' for k in ('CRM_LAUNCH_ORDER_ENABLED','CRM_LAUNCH_WORKER_ENABLED','CRM_LAUNCH_AUTO_SEND_ENABLED','CRM_LAUNCH_INBOUND_SEND_ENABLED','CRM_CLIENT_SEND_ENABLED','CRM_COURSE_AUTO_OUTBOX_ENABLED')}
                flags['CLIENT_TELEGRAM_BOT_TOKEN']='test'
                with patch.dict(os.environ,flags,clear=True):
                    for _ in range(3): tick_launches(db,send=send)
                    self.assertEqual(send.call_count,2)
                    self.assertEqual(db.execute("SELECT status FROM crm_launch_lead_v1").fetchone()[0],'AWAITING_PAYMENT')
                    tick_orders(db)
                    order=db.execute("SELECT order_id FROM crm_launch_orders_v1").fetchone()[0]
                    tick_orders(db)
                    self.assertEqual(db.execute("SELECT count(*) FROM crm_orders").fetchone()[0],1)
                    def pay(ref,amount,verified=True):
                        return confirm_payment(db,order_id=order,provider='manual',provider_payment_id=ref,amount_minor=amount,currency='UAH',verified=verified)
                    with self.assertRaises(PermissionError): pay('unverified',1000,False)
                    self.assertTrue(pay('part',400))
                    tick_orders(db)
                    self.assertEqual(db.execute("SELECT count(*) FROM crm_course_enrollments_v1").fetchone()[0],0)
                    self.assertEqual(db.execute("SELECT count(*) FROM crm_course_delivery_v1").fetchone()[0],0)
                    self.assertTrue(pay('rest',600))
                    self.assertFalse(pay('rest',600))
                    tick_orders(db)
                    self.assertEqual(db.execute("SELECT status FROM crm_launch_lead_v1").fetchone()[0],'ENROLLED')
                    self.assertEqual(db.execute("SELECT count(*) FROM crm_course_enrollments_v1").fetchone()[0],1)
                    rows=db.execute("SELECT step,chat_id,status FROM crm_course_delivery_v1 ORDER BY due_at").fetchall()
                    self.assertEqual([tuple(r) for r in rows],[('WELCOME_GIFT','123','PENDING_APPROVAL'),('LESSON_1','123','PENDING_APPROVAL')])
                    configure_material(db,'k','WELCOME_GIFT','Welcome')
                    now=datetime.now(timezone.utc)
                    stage_material(db,order_id=order,step='WELCOME_GIFT',operator_id='course-worker',now=now)
                    self.assertEqual(tick_outbox(db,now=now,send=send),[(order,'WELCOME_GIFT','OUTBOX_SENT')])
                    self.assertEqual(tick_outbox(db,now=now,send=send),[])
                    self.assertEqual(send.call_count,3)
                    due=datetime.fromisoformat(db.execute("SELECT due_at FROM crm_course_delivery_v1 WHERE order_id=? AND step='LESSON_1'",(order,)).fetchone()[0])
                    publish=Mock(return_value={'ok':True,'completed':True})
                    publish_due_lesson(db,order,publisher=publish,now=due)
                    publish.assert_called_once_with('k','123')
                    with self.assertRaises(ValueError): publish_due_lesson(db,order,publisher=publish,now=due)
            finally:
                db.close()
