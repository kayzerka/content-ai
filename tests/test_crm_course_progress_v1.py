import unittest
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone, timedelta
from crm_course_delivery_v1 import init_delivery
from crm_course_progress_v1 import reconcile_progress

class ProgressTest(unittest.TestCase):
    def test_schedule_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'content.db'
            with closing(sqlite3.connect(path)) as src, src:
                src.execute('CREATE TABLE course_lessons(course_key,lesson_no)')
                src.executemany('INSERT INTO course_lessons VALUES(?,?)',[('a',1),('a',2),('b',1)])
            db=sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            init_delivery(db)
            now=datetime.now(timezone.utc)
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,created_at) VALUES('o','c','a','INDIVIDUAL',?)",(now.isoformat(),))
            db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,due_at,status) VALUES('o','LESSON_1','123',?,'PUBLISHED')",(now.isoformat(),))
            db.commit()
            reconcile_progress(db,path,now)
            reconcile_progress(db,path,now+timedelta(hours=1))
            self.assertEqual(db.execute("SELECT due_at FROM crm_course_delivery_v1 WHERE step='LESSON_2'").fetchall(),[((now+timedelta(days=1)).isoformat(),)])
            self.assertEqual(db.execute('SELECT published_count,total_lessons FROM crm_course_progress_v1').fetchone(),(1,2))
            db.execute("UPDATE crm_course_delivery_v1 SET status='PUBLISHED' WHERE step='LESSON_2'")
            db.commit()
            reconcile_progress(db,path,now+timedelta(days=1))
            reconcile_progress(db,path,now+timedelta(days=2))
            self.assertEqual(db.execute("SELECT status FROM crm_course_enrollments_v1").fetchone()[0],'COMPLETED')
            self.assertEqual(db.execute("SELECT order_id,course_key,status FROM crm_course_completion_v1").fetchall(),[('o','a','PENDING')])
            self.assertEqual(db.execute("SELECT published_count,total_lessons FROM crm_course_progress_v1").fetchone(),(2,2))
