import unittest
import sqlite3
from unittest.mock import patch, Mock
from crm_course_auto_outbox_v1 import tick_outbox

class AutoOutboxTest(unittest.TestCase):
    def test_disabled_and_empty(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        send=Mock()
        with patch.dict('os.environ',{},clear=True):
            self.assertEqual(tick_outbox(db,send=send),[])
        with patch.dict('os.environ',{'CRM_COURSE_AUTO_OUTBOX_ENABLED':'1','CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test'},clear=True):
            self.assertEqual(tick_outbox(db,send=send),[])
        send.assert_not_called()

    def test_paid_delivery_and_uncertain_no_retry(self):
        from datetime import datetime, timezone
        from crm_course_delivery_v1 import init_delivery
        from crm_telegram_outbox_v1 import init_outbox
        from crm_course_materials_v1 import stage_material
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        init_delivery(db)
        init_outbox(db)
        db.executescript("""
        CREATE TABLE crm_orders(id,contact_id,amount_minor,currency);
        CREATE TABLE crm_payments(order_id,amount_minor,currency);
        CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence);
        CREATE TABLE crm_course_materials_v1(course_key,step,message_text,PRIMARY KEY(course_key,step));
        INSERT INTO crm_course_materials_v1 VALUES('a','WELCOME_GIFT','Gift');
        """)
        now=datetime.now(timezone.utc)
        for order,chat in [('o1','123'),('o2','456')]:
            db.execute("INSERT INTO crm_orders VALUES(?,?,100,'EUR')",(order,order))
            db.execute("INSERT INTO crm_payments VALUES(?,50,'EUR')",(order,))
            db.execute("INSERT INTO crm_telegram_bindings VALUES(?,'bot',?,'','operator','verified')",(order,chat))
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,created_at) VALUES(?,?,'a','INDIVIDUAL',?)",(order,order,now.isoformat()))
            for step in ('WELCOME_GIFT','LESSON_1'):
                db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,due_at) VALUES(?,?,?,?)",(order,step,chat,now.isoformat()))
            stage_material(db,order_id=order,step='WELCOME_GIFT',operator_id='course-worker',now=now)
        db.commit()
        send=Mock(side_effect=[42,TimeoutError()])
        flags={'CRM_COURSE_AUTO_OUTBOX_ENABLED':'1','CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test','CRM_CLIENT_ALLOWED_CHAT_IDS':'123,456'}
        with patch.dict('os.environ',flags,clear=True):
            self.assertEqual(tick_outbox(db,now=now,send=send),[])
            send.assert_not_called()
            db.execute("UPDATE crm_payments SET amount_minor=100 WHERE order_id='o1'")
            db.commit()
            self.assertEqual(tick_outbox(db,now=now,send=send),[('o1','WELCOME_GIFT','OUTBOX_SENT')])
            send.assert_called_once_with({'chat_id':'123','text':'Gift'})
            db.execute("UPDATE crm_payments SET amount_minor=100 WHERE order_id='o2'")
            db.commit()
            self.assertEqual(tick_outbox(db,now=now,send=send),[('o2','WELCOME_GIFT','OUTBOX_UNKNOWN')])
            self.assertEqual(tick_outbox(db,now=now,send=send),[])
            self.assertEqual(send.call_count,2)
        self.assertEqual(db.execute("SELECT order_id,status FROM crm_course_delivery_v1 WHERE step='WELCOME_GIFT' ORDER BY order_id").fetchall(),[('o1','OUTBOX_SENT'),('o2','OUTBOX_UNKNOWN')])
        due=db.execute("SELECT due_at FROM crm_course_delivery_v1 WHERE order_id='o1' AND step='LESSON_1'").fetchone()[0]
        self.assertGreater((datetime.fromisoformat(due)-now).total_seconds(),86399)
