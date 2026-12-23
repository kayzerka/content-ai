import sqlite3
import unittest
from unittest.mock import patch, Mock
from crm_course_postcourse_scheduler_v1 import tick_routes

class SchedulerTest(unittest.TestCase):
    def test_gate_and_routing(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,course_key,segment,status,created_at);
        CREATE TABLE crm_course_postcourse_routes_v1(course_key,segment,product_id,campaign_id);
        CREATE TABLE crm_course_postcourse_selection_v1(order_id,segment,product_id);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id,product_id,channel,updated_at);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        INSERT INTO crm_course_postcourse_v1 VALUES('o','c','course','LOW_TICKET','READY_FOR_FUNNEL','2026');
        INSERT INTO crm_course_postcourse_routes_v1 VALUES('course','LOW_TICKET','p','campaign');
        INSERT INTO crm_course_postcourse_selection_v1 VALUES('o','LOW_TICKET','p');
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('campaign','p','telegram','rev');
        """)
        stage=Mock(return_value={'run_id':'r','outbound_to_customers':False})
        with patch.dict('os.environ',{},clear=True):
            self.assertEqual(tick_routes(db,connect=lambda:db,stage=stage),[])
        stage.assert_not_called()
        with patch.dict('os.environ',{'CRM_COURSE_POSTCOURSE_AUTO_STAGE_ENABLED':'1'},clear=True):
            self.assertEqual(tick_routes(db,connect=lambda:db,stage=stage),[('o','POSTCOURSE_STAGE','FUNNEL_STAGED')])
            self.assertEqual(tick_routes(db,connect=lambda:db,stage=stage),[])
        stage.assert_called_once_with('campaign','c','rev')
