import unittest
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, Mock
from crm_course_delivery_v1 import init_delivery
from crm_course_cohort_schedule_v1 import tick_cohorts

class CohortScheduleTest(unittest.TestCase):
    def test_shared_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'content.db'
            with closing(sqlite3.connect(path)) as src, src:
                src.execute('CREATE TABLE course_lessons(course_key,lesson_no)')
                src.executemany('INSERT INTO course_lessons VALUES(?,?)',[('a',1),('a',2)])
            db=sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            init_delivery(db)
            now=datetime.now(timezone.utc)
            db.execute("INSERT INTO crm_course_cohorts_v1(id,course_key,channel_id,starts_at,active) VALUES('g','a','-100123',?,1)",(now.isoformat(),))
            for order in ('o1','o2'):
                db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,created_at) VALUES(?,?,'a','COHORT','g',?)",(order,order,now.isoformat()))
            db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,target_id,due_at,status) VALUES('o1','CHANNEL_ACCESS','123','-100123',?,'OUTBOX_SENT')",(now.isoformat(),))
            db.commit()
            pub=Mock(return_value={'ok':True,'completed':True})
            with patch.dict('os.environ',{'CRM_COURSE_COHORT_PUBLISH_ENABLED':'1','CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test','CRM_CLIENT_ALLOWED_CHAT_IDS':'-100123'}):
                tick_cohorts(db,path,now,pub)
                tick_cohorts(db,path,now,pub)
                self.assertEqual(pub.call_count,1)
                tick_cohorts(db,path,now+timedelta(days=1),pub)
                self.assertEqual(pub.call_count,2)
                tick_cohorts(db,path,now+timedelta(days=2),pub)
                self.assertEqual(pub.call_count,2)
                self.assertEqual(db.execute("SELECT order_id,status FROM crm_course_enrollments_v1 ORDER BY order_id").fetchall(),[('o1','PENDING_DELIVERY'),('o2','PENDING_DELIVERY')])
                db.execute("INSERT INTO crm_course_join_receipts_v1 VALUES('o1','CHANNEL_ACCESS','-100123','999',?)",(now.isoformat(),))
                db.commit()
                tick_cohorts(db,path,now+timedelta(days=2),pub)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_course_completion_v1").fetchone()[0],0)
                db.execute("UPDATE crm_course_join_receipts_v1 SET user_id='123' WHERE order_id='o1'")
                db.commit()
                tick_cohorts(db,path,now+timedelta(days=2),pub)
                self.assertEqual(pub.call_count,2)
                self.assertEqual(db.execute("SELECT order_id,status FROM crm_course_enrollments_v1 ORDER BY order_id").fetchall(),[('o1','COMPLETED'),('o2','PENDING_DELIVERY')])
                self.assertEqual(db.execute("SELECT order_id,course_key,status FROM crm_course_completion_v1").fetchall(),[('o1','a','PENDING')])
