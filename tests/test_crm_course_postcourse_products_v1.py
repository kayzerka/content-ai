import sqlite3
import unittest
from unittest.mock import patch
from crm_course_postcourse_products_v1 import select_product

class ProductSelectionTest(unittest.TestCase):
    def test_tier_and_fallback(self):
        db=sqlite3.connect(':memory:')
        db.executescript("""
        CREATE TABLE crm_course_postcourse_v1(order_id,contact_id,segment,status);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        CREATE TABLE crm_products(id,tags_json,price_minor,currency,active);
        CREATE TABLE crm_course_orders_v1(order_id,product_id);
        CREATE TABLE crm_course_enrollments_v1(order_id,contact_id);
        INSERT INTO crm_products VALUES('p','["high_ticket"]',10000,'EUR',1);
        INSERT INTO crm_course_postcourse_v1 VALUES('a','c','HIGH_TICKET','PENDING_PRODUCT_SELECTION'),('b','c','LOW_TICKET','PENDING_PRODUCT_SELECTION');
        """)
        with patch('crm_course_postcourse_products_v1.recommend',return_value={'recommendations':[{'product_id':'p'}]}):
            select_product(db,'a')
            select_product(db,'b')
            self.assertIsNone(select_product(db,'a'))
        self.assertEqual(db.execute("SELECT * FROM crm_course_postcourse_selection_v1 ORDER BY order_id").fetchall(),[('a','p','HIGH_TICKET'),('b',None,'NURTURE')])
        db.close()
