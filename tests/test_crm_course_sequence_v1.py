import unittest
import sqlite3
from datetime import datetime, timezone
from unittest.mock import patch
from crm_course_delivery_v1 import init_delivery, plan_delivery
from crm_course_publisher_v1 import publish_due_lesson

class CourseSequenceTest(unittest.TestCase):
    def test_second_lesson_requires_first(self):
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
            db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,due_at) VALUES('o','LESSON_2','123',?)",(now.isoformat(),))
            db.commit()
            calls=[]
            def publish(course,chat):
                calls.append((course,chat))
                return {'ok':True,'completed':True}
            with patch.dict('os.environ',{'CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test','CRM_CLIENT_ALLOWED_CHAT_IDS':'123'}):
                with self.assertRaises(ValueError):
                    publish_due_lesson(db,'o',publisher=publish,now=now,lesson_no=2)
                publish_due_lesson(db,'o',publisher=publish,now=now)
                publish_due_lesson(db,'o',publisher=publish,now=now,lesson_no=2)
            self.assertEqual(len(calls),2)
            self.assertEqual(db.execute("SELECT status FROM crm_course_delivery_v1 WHERE step='LESSON_2'").fetchone()[0],'PUBLISHED')
        finally:
            db.close()
