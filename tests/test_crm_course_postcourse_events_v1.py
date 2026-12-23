import sqlite3
import unittest
from unittest.mock import Mock
from crm_course_postcourse_events_v1 import tick_reactions

class EventsTest(unittest.TestCase):
    def test_opt_out(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript("""
            CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,status,delivery_completed_at);
            CREATE TABLE crm_course_postcourse_runs_v1(order_id,status);
            CREATE TABLE crm_course_postcourse_selection_v1(order_id,product_id);
            CREATE TABLE crm_memory_facts(contact_id,kind);
            INSERT INTO crm_course_postcourse_v1 VALUES('o','c','FUNNEL_STAGED','2026-12-01');
            INSERT INTO crm_course_postcourse_runs_v1 VALUES('o','STAGED');
            INSERT INTO crm_course_postcourse_selection_v1 VALUES('o',NULL);
            """)
            stop=Mock(return_value='STOPPED_OPT_OUT')
            self.assertEqual(tick_reactions(db,stop=stop),[])
            db.execute("INSERT INTO crm_memory_facts VALUES('c','opt_out')")
            db.commit()
            self.assertEqual(tick_reactions(db,stop=stop),[('o','POSTCOURSE_REACTION','STOPPED_OPT_OUT')])
            stop.assert_called_once_with(db,'o',reason='OPT_OUT',actor='course-worker')
        db.close()
