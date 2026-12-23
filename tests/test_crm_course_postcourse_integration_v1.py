import sqlite3
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from crm_context_memory_v1 import add_fact, upsert_product
from crm_course_postcourse_v1 import enqueue_completed
from crm_course_postcourse_assessment_v1 import assess
from crm_course_postcourse_ai_v1 import classify
from crm_course_postcourse_products_v1 import select_product
from crm_course_postcourse_routes_v1 import configure_route
from crm_course_postcourse_scheduler_v1 import tick_routes

class PostcourseIntegrationTest(unittest.TestCase):
    def test_completion_to_three_campaigns(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript("""
        CREATE TABLE crm_contacts(id PRIMARY KEY,display_name,lifecycle);
        CREATE TABLE crm_orders(id,contact_id,description,currency,amount_minor);
        CREATE TABLE crm_payments(order_id,confirmed_at);
        CREATE TABLE crm_course_orders_v1(order_id,product_id);
        CREATE TABLE crm_course_enrollments_v1(order_id,contact_id,course_key,mode,status);
        CREATE TABLE crm_course_completion_v1(order_id,course_key,completed_at,status);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id,product_id,updated_at,channel);
        """)
        now=datetime.now(timezone.utc)
        for key in ('n','l','h','x'):
            db.execute("INSERT INTO crm_contacts VALUES(?,?,'warm')",(key,key))
            db.execute("INSERT INTO crm_course_enrollments_v1 VALUES(?,?,'course','INDIVIDUAL','COMPLETED')",(key,key))
            db.execute("INSERT INTO crm_course_completion_v1 VALUES(?,'course',?,'PENDING')",(key,now.isoformat()))
        db.commit()
        for key,tier in [('l','low_ticket'),('h','high_ticket')]:
            add_fact(db,contact_id=key,kind='need',value=key,source='test',evidence_ref='need')
            add_fact(db,contact_id=key,kind='preference',value='purchase_ready_'+tier,source='test',evidence_ref='ready')
            upsert_product(db,product_id=key,name=key,description='test product',audience='warm',tags=[key,tier],price_minor=1000,currency='EUR')
        add_fact(db,contact_id='x',kind='opt_out',value='stop',source='test',evidence_ref='stop')
        for key,segment,product in [('n','NURTURE',None),('l','LOW_TICKET','l'),('h','HIGH_TICKET','h')]:
            db.execute("INSERT INTO crm_marketing_campaign_drafts_v3 VALUES(?,?,'rev','telegram')",(key,product))
            db.commit()
            configure_route(db,course_key='course',segment=segment,product_id=product,campaign_id=key)
        db.commit()
        self.assertEqual(enqueue_completed(db,now),4)
        self.assertEqual(enqueue_completed(db,now),0)
        import json
        for key in ('n','l','h','x'):
            def classifier(payload):
                index=next(i for i,f in enumerate(payload['facts']) if f['kind']=='preference')
                segment=payload['facts'][index]['value'].replace('purchase_ready_','').upper()
                return classify(payload,lambda *a,**kw:json.dumps({'segment':segment,'evidence_index':index}))
            assess(db,key,classifier=classifier)
            select_product(db,key)
        calls=[]
        def stage(campaign,contact,revision):
            calls.append((campaign,contact,revision))
            return {'run_id':'run-'+contact,'outbound_to_customers':False}
        with patch.dict('os.environ',{'CRM_COURSE_POSTCOURSE_AUTO_STAGE_ENABLED':'1'}):
            self.assertEqual(len(tick_routes(db,connect=lambda:db,stage=stage)),3)
            self.assertEqual(tick_routes(db,connect=lambda:db,stage=stage),[])
        self.assertEqual(sorted(calls),[(k,k,'rev') for k in ('h','l','n')])
        self.assertEqual([tuple(r) for r in db.execute("SELECT order_id,segment,status FROM crm_course_postcourse_v1 ORDER BY order_id")],
            [('h','HIGH_TICKET','FUNNEL_STAGED'),('l','LOW_TICKET','FUNNEL_STAGED'),('n','NURTURE','FUNNEL_STAGED'),('x',None,'BLOCKED_OPT_OUT')])
