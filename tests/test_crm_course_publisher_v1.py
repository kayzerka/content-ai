import unittest
import sqlite3
from unittest.mock import patch
from datetime import datetime, timezone
from crm_course_delivery_v1 import init_delivery, plan_delivery
from crm_course_publisher_v1 import publish_due_lesson

class CoursePublisherTest(unittest.TestCase):
    def test_claim_and_no_repeat(self):
        db=sqlite3.connect(':memory:')
        try:
            init_delivery(db)
            db.execute("CREATE TABLE crm_orders(id TEXT PRIMARY KEY,contact_id TEXT,amount_minor INTEGER,currency TEXT)")
            db.execute("CREATE TABLE crm_payments(order_id TEXT,amount_minor INTEGER,currency TEXT)")
            db.execute("INSERT INTO crm_orders VALUES('o','c',100,'EUR')")
            db.execute("INSERT INTO crm_payments VALUES('o',100,'EUR')")
            db.execute('CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence)')
            db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','123','','op','start')")
            now=datetime.now(timezone.utc)
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,created_at) VALUES('o','c','a','INDIVIDUAL',?)",(now.isoformat(),))
            plan_delivery(db,'o',now)
            db.execute("UPDATE crm_course_delivery_v1 SET due_at=?",(now.isoformat(),))
            db.execute("UPDATE crm_course_delivery_v1 SET status='OUTBOX_SENT' WHERE step='WELCOME_GIFT'")
            db.commit()
            calls=[]
            def publish(course,chat):
                calls.append((course,chat))
                return {'ok':True,'completed':True}
            with patch.dict('os.environ',{'CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test','CRM_CLIENT_ALLOWED_CHAT_IDS':'123'}):
                publish_due_lesson(db,'o',publisher=publish,now=now)
                with self.assertRaises(ValueError):
                    publish_due_lesson(db,'o',publisher=publish,now=now)
            self.assertEqual(calls,[('a','123')])
        finally:
            db.close()
