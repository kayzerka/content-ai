import sqlite3
import unittest
from crm_launch_builder_v1 import save, listing


class LaunchCatalogTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""
        CREATE TABLE crm_products(id TEXT PRIMARY KEY);
        INSERT INTO crm_products VALUES ('main'), ('other'), ('premium');
        CREATE TABLE crm_course_catalog_v1(course_key TEXT, product_id TEXT);
        INSERT INTO crm_course_catalog_v1 VALUES ('guide','main'), ('other_course','other');
        CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT, product_id TEXT, channel TEXT);
        INSERT INTO crm_marketing_campaign_drafts_v3 VALUES ('ad','main','instagram'), ('upsell','premium','telegram');
        """)

    def graph(self):
        return {'nodes': [
            {'id':'s','kind':'sale','config':{'product_id':'main'}},
            {'id':'c','kind':'course','config':{'course_key':'guide'}},
            {'id':'a','kind':'campaign','config':{'campaign_id':'ad','channel':'instagram'}},
            {'id':'m','kind':'mentoring','config':{'product_id':'premium','campaign_id':'upsell'}}
        ], 'edges': [{'from':'a','to':'s'}, {'from':'s','to':'c'}, {'from':'c','to':'m'}]}

    def test_valid(self):
        self.assertEqual(save(self.db,'Guide',self.graph())['status'],'DRAFT')

    def test_invalid_references(self):
        for index,key,value,message in [
            (0,'product_id','missing','unknown product_id'),
            (1,'course_key','missing','unknown course'),
            (1,'course_key','other_course','course does not match'),
            (2,'campaign_id','missing','unknown campaign'),
            (2,'campaign_id','upsell','campaign does not match'),
            (2,'channel','telegram','channel mismatch'),
            (3,'product_id','other','campaign does not match'),
            (3,'low_ticket_product_id','missing','unknown low_ticket_product_id'),
            (0,'product_id',123,'invalid product_id'),
        ]:
            with self.subTest(key=key,value=value):
                graph=self.graph()
                graph['nodes'][index]['config'][key]=value
                with self.assertRaisesRegex(ValueError,message):
                    save(self.db,'Guide',graph)
        self.assertEqual(listing(self.db),[])

    def test_incomplete_draft(self):
        graph=self.graph()
        for node in graph['nodes']:
            node['config']={}
        self.assertEqual(save(self.db,'Draft',graph)['revision'],1)

    def test_invalid_update_preserves_revision(self):
        graph=self.graph()
        draft=save(self.db,'Guide',graph)
        graph['nodes'][1]['config']['course_key']='other_course'
        with self.assertRaises(ValueError):
            save(self.db,'Changed',graph,draft['id'],1)
        self.assertEqual(listing(self.db)[0]['revision'],1)
        self.assertEqual(listing(self.db)[0]['title'],'Guide')
