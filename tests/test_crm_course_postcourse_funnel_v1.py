import sqlite3
import unittest
from unittest.mock import Mock
from crm_course_postcourse_funnel_v1 import stage_postcourse

class FunnelHandoffTest(unittest.TestCase):
    def test_existing_stage_once(self):
        db=sqlite3.connect(':memory:')
        db.executescript("""
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,segment,status);
        CREATE TABLE crm_course_postcourse_selection_v1(order_id,product_id,segment);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id,product_id,updated_at,channel);
        INSERT INTO crm_course_postcourse_v1 VALUES('o','c','HIGH_TICKET','READY_FOR_FUNNEL');
        INSERT INTO crm_course_postcourse_selection_v1 VALUES('o','p','HIGH_TICKET');
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('campaign','p','revision','telegram');
        """)
        stage=Mock(return_value={'run_id':'r','outbound_to_customers':False})
        with self.assertRaises(ValueError):
            stage_postcourse(db,'o','campaign',connect=None,stage=stage)
        stage_postcourse(db,'o','campaign',connect=None,confirm=True,stage=stage)
        with self.assertRaises(ValueError):
            stage_postcourse(db,'o','campaign',connect=None,confirm=True,stage=stage)
        stage.assert_called_once_with('campaign','c','revision')
        self.assertEqual(db.execute("SELECT run_id,status FROM crm_course_postcourse_runs_v1").fetchone(),('r','STAGED'))
        db.close()
