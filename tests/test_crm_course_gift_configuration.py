import sqlite3
import unittest
from crm_course_materials_v1 import configure_material
from crm_course_overview_v1 import overview

class GiftConfigurationTest(unittest.TestCase):
    def test_gift_roundtrip(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_catalog_v1(course_key TEXT,product_id TEXT,individual_enabled INT,cohort_enabled INT);
        CREATE TABLE crm_products(id TEXT,name TEXT,active INT,price_minor INT,currency TEXT);
        INSERT INTO crm_course_catalog_v1 VALUES('c','p',1,1);
        INSERT INTO crm_products VALUES('p','Course',1,100,'EUR');
        """)
        configure_material(db,'c','WELCOME_GIFT','Gift link')
        self.assertEqual(overview(db)['gifts'],[{'course_key':'c','message_text':'Gift link'}])
        with self.assertRaises(ValueError):
            configure_material(db,'c','WELCOME_GIFT',' ')
        configure_material(db,'c','WELCOME_GIFT','New gift')
        self.assertEqual(overview(db)['gifts'][0]['message_text'],'New gift')
