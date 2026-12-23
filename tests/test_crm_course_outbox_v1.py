import unittest
import sqlite3
from datetime import datetime, timezone
from crm_course_delivery_v1 import init_delivery, plan_delivery
from crm_course_outbox_v1 import stage_message
from crm_telegram_outbox_v1 import init_outbox

class CourseOutboxTest(unittest.TestCase):
    def test_stage_once(self):
        db=sqlite3.connect(':memory:')
        try:
            init_delivery(db)
            init_outbox(db)
            db.execute('CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence)')
            db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','op','start')")
            now=datetime(2026,12,23,tzinfo=timezone.utc)
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,created_at) VALUES('o','c','guide','INDIVIDUAL',?)",(now.isoformat(),))
            plan_delivery(db,'o',now)
            args=dict(order_id='o',step='WELCOME_GIFT',message_text='Gift',operator_id='op',now=now)
            mid=stage_message(db,**args)
            self.assertEqual(mid,stage_message(db,**args))
            self.assertEqual(db.execute('SELECT status FROM crm_telegram_outbox').fetchone()[0],'draft')
            with self.assertRaises(ValueError):
                stage_message(db,**{**args,'step':'LESSON_1'})
            with self.assertRaises(ValueError):
                stage_message(db,**{**args,'message_text':'Changed'})
            db.execute('DELETE FROM crm_telegram_bindings')
            with self.assertRaises(PermissionError):
                stage_message(db,**args)
        finally:
            db.close()
