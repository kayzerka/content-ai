import sqlite3,unittest,json
from crm_launch_postcourse_policy_v1 import policy
from crm_course_postcourse_routes_v1 import resolve_route
class LaunchPolicyTests(unittest.TestCase):
    def test_pinned_route(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertIsNone(policy(db,'o'))
        db.executescript("""
        CREATE TABLE crm_launch_orders_v1(launch_id,contact_id,order_id);
        CREATE TABLE crm_launch_lead_v1(launch_id,contact_id,revision);
        CREATE TABLE crm_launch_trigger_v1(launch_id,revision,graph_json);
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,segment,status);
        CREATE TABLE crm_course_postcourse_selection_v1(order_id,product_id,segment);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id,product_id,channel);
        INSERT INTO crm_launch_orders_v1 VALUES('l','c','o');
        INSERT INTO crm_launch_lead_v1 VALUES('l','c',1);
        INSERT INTO crm_course_postcourse_v1 VALUES('o','c','HIGH_TICKET','READY_FOR_FUNNEL');
        INSERT INTO crm_course_postcourse_selection_v1 VALUES('o','p','HIGH_TICKET');
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('m','p','telegram');
        """)
        self.assertEqual(policy(db,'o'),{})
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,?)",(json.dumps({'nodes':[{'kind':'mentoring','config':{'product_id':'p','campaign_id':'m'}}]}),))
        self.assertEqual(resolve_route(db,'o'),'m')
        db.execute("UPDATE crm_course_postcourse_selection_v1 SET product_id='other'")
        self.assertIsNone(resolve_route(db,'o'))
