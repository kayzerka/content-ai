"""Real SQLite payment-to-delivery integration; no external sends."""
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

class LaunchPaymentIntegration(unittest.TestCase):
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
                contact=ingest_lead(db,platform='telegram',external_id='123',event_id='lead')
                bind_chat(db,contact_id=contact,destination_kind='bot',chat_id='123',confirmed_by='test',evidence='verified test binding')
                schema(db)
                graph={'nodes':[{'kind':'sale','config':{'product_id':product}},{'kind':'course','config':{'course_key':'k'}}]}
                with db:
                    db.execute("UPDATE crm_products SET active=1,price_minor=1000,currency='UAH' WHERE id=?",(product,))
                    db.execute("UPDATE crm_course_catalog_v1 SET individual_enabled=1")
                    db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+',?)",(json.dumps(graph),))
                    db.execute("INSERT INTO crm_launch_lead_v1 VALUES('l',1,?,'telegram','1','AWAITING_PAYMENT')",(contact,))
                with patch.dict(os.environ,{'CRM_LAUNCH_ORDER_ENABLED':'1'}):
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
            finally:
                db.close()
