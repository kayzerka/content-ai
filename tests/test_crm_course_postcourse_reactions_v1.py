import sqlite3
import unittest
from unittest.mock import patch
from contextlib import nullcontext
from crm_course_postcourse_reactions_v1 import stop_run

class ReactionTest(unittest.TestCase):
    def test_revoke_existing_run(self):
        db=sqlite3.connect(':memory:')
        db.executescript("""
        CREATE TABLE crm_course_postcourse_runs_v1(order_id,run_id,status);
        CREATE TABLE crm_course_postcourse_v1(order_id,status);
        INSERT INTO crm_course_postcourse_runs_v1 VALUES('o','r','STAGED');
        INSERT INTO crm_course_postcourse_v1 VALUES('o','FUNNEL_STAGED');
        """)
        with patch('crm_campaign_run_approval_v1.get_run',return_value={'status':'approved','snapshot':{'audience':['123']}}), patch('crm_campaign_run_approval_v1.decide') as decide:
            self.assertEqual(stop_run(db,'o',reason='DECLINED',actor='operator',approval_connect=lambda:nullcontext(db)),'STOPPED_DECLINED')
            decide.assert_called_once_with(db,'r','operator','revoked')
            stop_run(db,'o',reason='DECLINED',actor='operator',approval_connect=lambda:nullcontext(db))
            self.assertEqual(decide.call_count,1)
        db.close()
