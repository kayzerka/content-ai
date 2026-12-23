import sqlite3
import unittest
from crm_course_postcourse_routes_v1 import configure_route, resolve_route, stage_routed

class RouteTest(unittest.TestCase):
    def test_exact_route_and_optout(self):
        db=sqlite3.connect(':memory:')
        db.executescript("""
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,course_key,segment,status);
        CREATE TABLE crm_course_postcourse_selection_v1(order_id,product_id,segment);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id,product_id,updated_at,channel);
        INSERT INTO crm_course_postcourse_v1 VALUES('o','c','course','HIGH_TICKET','READY_FOR_FUNNEL');
        INSERT INTO crm_course_postcourse_selection_v1 VALUES('o','p','HIGH_TICKET');
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('campaign','p','rev','telegram');
        """)
        self.assertIsNone(resolve_route(db,'o'))
        with self.assertRaises(ValueError):
            configure_route(db,course_key='course',segment='LOW_TICKET',product_id='wrong',campaign_id='campaign')
        configure_route(db,course_key='course',segment='HIGH_TICKET',product_id='p',campaign_id='campaign')
        self.assertEqual(resolve_route(db,'o'),'campaign')
        with self.assertRaises(ValueError):
            stage_routed(db,'o',connect=None)
        db.execute("INSERT INTO crm_memory_facts VALUES('c','opt_out')")
        self.assertIsNone(resolve_route(db,'o'))
        db.close()
