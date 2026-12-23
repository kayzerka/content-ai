import sqlite3
import unittest
from datetime import datetime, timezone
from crm_course_delivery_v1 import init_delivery
from crm_course_postcourse_v1 import enqueue_completed

class PostcourseTest(unittest.TestCase):
    def test_queue_both_modes_once(self):
        db=sqlite3.connect(':memory:')
        init_delivery(db)
        now=datetime.now(timezone.utc)
        self.assertEqual(enqueue_completed(db,now),0)
        db.execute("CREATE TABLE crm_course_completion_v1(order_id TEXT PRIMARY KEY,course_key TEXT,completed_at TEXT,status TEXT)")
        for order,mode,status in [('a','INDIVIDUAL','COMPLETED'),('b','COHORT','COMPLETED'),('c','INDIVIDUAL','PENDING_DELIVERY')]:
            db.execute("INSERT INTO crm_course_enrollments_v1(order_id,contact_id,course_key,mode,cohort_id,status,created_at) VALUES(?,?,'course',?,?,?,?)",(order,order,mode,'g' if mode=='COHORT' else None,status,now.isoformat()))
            db.execute("INSERT INTO crm_course_completion_v1 VALUES(?,'course',?,'PENDING')",(order,now.isoformat()))
        db.commit()
        self.assertEqual(enqueue_completed(db,now),2)
        self.assertEqual(enqueue_completed(db,now),0)
        self.assertEqual(db.execute("SELECT order_id,segment,engagement_status FROM crm_course_postcourse_v1 ORDER BY order_id").fetchall(),[('a',None,'UNKNOWN'),('b',None,'UNKNOWN')])
        self.assertEqual(db.execute("SELECT order_id,status FROM crm_course_completion_v1 ORDER BY order_id").fetchall(),[('a','QUEUED'),('b','QUEUED'),('c','PENDING')])
        db.close()
