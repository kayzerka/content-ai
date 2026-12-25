import sqlite3,json,unittest
from crm_launch_builder_v1 import save

class LaunchPlanTests(unittest.TestCase):
    def test_plan_binding(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE crm_products(id TEXT);
        INSERT INTO crm_products VALUES('p');
        CREATE TABLE marketing_campaign_v1(id TEXT,draft_json TEXT);
        CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT,product_id TEXT,channel TEXT);
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES('c','p','all');""")
        db.execute("INSERT INTO marketing_campaign_v1 VALUES(?,?)",('plan',json.dumps({'product_ids':['p'],'crm_campaign_id':'c'})))
        db.commit()
        graph={'nodes':[{'id':'p','kind':'content_plan','config':{'plan_id':'plan'}},{'id':'s','kind':'sale','config':{'product_id':'p'}},{'id':'c','kind':'campaign','config':{'campaign_id':'c'}}],'edges':[]}
        self.assertEqual(save(db,'Guide',graph)['status'],'DRAFT')
        for draft in ({'product_ids':['other']},{'product_ids':['p'],'crm_campaign_id':'other'}):
            with db: db.execute("UPDATE marketing_campaign_v1 SET draft_json=?",(json.dumps(draft),))
            with self.assertRaises(ValueError): save(db,'Bad',graph)
