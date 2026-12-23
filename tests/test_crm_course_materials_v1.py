import unittest
import sqlite3
from datetime import datetime, timezone
from crm_course_delivery_v1 import init_delivery, plan_delivery
from crm_telegram_outbox_v1 import init_outbox
from crm_course_materials_v1 import configure_material, stage_material

class CourseMaterialTest(unittest.TestCase):
    def test_course_isolation(self):
        db=sqlite3.connect(':memory:')
        try:
            init_delivery(db)
            init_outbox(db)
            db.execute('CREATE TABLE crm_course_catalog_v1(course_key TEXT PRIMARY KEY)')
            db.executemany('INSERT INTO crm_course_catalog_v1 VALUES(?)',[('a',),('b',)])
            db.execute('CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence)')
            db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','op','start')")
            now=datetime(2026,12,23,tzinfo=timezone.utc)
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,created_at) VALUES('o','c','a','INDIVIDUAL',?)",(now.isoformat(),))
            plan_delivery(db,'o',now)
            configure_material(db,'b','WELCOME_GIFT','Other course')
            args=dict(order_id='o',step='WELCOME_GIFT',operator_id='op',now=now)
            with self.assertRaises(ValueError):
                stage_material(db,**args)
            configure_material(db,'a','WELCOME_GIFT','Correct course')
            mid=stage_material(db,**args)
            self.assertEqual(mid,stage_material(db,**args))
            self.assertEqual(db.execute('SELECT message_text FROM crm_telegram_outbox WHERE id=?',(mid,)).fetchone()[0],'Correct course')
        finally:
            db.close()
