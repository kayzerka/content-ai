import unittest,sqlite3,json
from unittest.mock import patch
from crm_launch_trigger_v1 import schema
from crm_launch_order_v1 import ensure_order

class LaunchOrderTests(unittest.TestCase):
    def test_order_idempotency(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        schema(db)
        db.executescript("CREATE TABLE crm_products(id TEXT,name TEXT,price_minor INTEGER,currency TEXT,active INTEGER); INSERT INTO crm_products VALUES('p','Course',1000,'UAH',1); CREATE TABLE crm_course_catalog_v1(product_id TEXT,course_key TEXT,individual_enabled INTEGER); INSERT INTO crm_course_catalog_v1 VALUES('p','k',1);")
        graph={'nodes':[{'kind':'sale','config':{'product_id':'p'}},{'kind':'course','config':{'course_key':'k'}}]}
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+',?)",(json.dumps(graph),))
        db.execute("INSERT INTO crm_launch_lead_v1 VALUES('l',1,'c','telegram','1','AWAITING_PAYMENT')")
        db.commit()
        with patch('crm_launch_order_v1.create_course_order',return_value='o') as create:
            self.assertEqual(ensure_order(db,'l','c'),'o')
            self.assertEqual(ensure_order(db,'l','c'),'o')
            create.assert_called_once_with(db,contact_id='c',description='Course',amount_minor=1000,currency='UAH',product_id='p',mode='INDIVIDUAL')
