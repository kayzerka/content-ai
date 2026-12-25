import sqlite3,unittest
from unittest.mock import patch
from crm_course_send_policy_v1 import allowed_order

class PaidSendPolicyTests(unittest.TestCase):
    def test_paid_and_bound(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_enrollments_v1(order_id,contact_id,status);
        CREATE TABLE crm_orders(id,contact_id,amount_minor,currency);
        CREATE TABLE crm_payments(order_id,amount_minor,currency);
        CREATE TABLE crm_telegram_bindings(contact_id,chat_id TEXT,destination_kind,business_connection_id,confirmed_by,evidence);
        CREATE TABLE crm_launch_orders_v1(order_id,contact_id,launch_id);
        INSERT INTO crm_course_enrollments_v1 VALUES('o','c','PENDING_DELIVERY');
        INSERT INTO crm_orders VALUES('o','c',100,'EUR');
        INSERT INTO crm_telegram_bindings VALUES('c','123','bot','','verified','event');
        INSERT INTO crm_launch_orders_v1 VALUES('o','c','l');
        INSERT INTO crm_payments VALUES('o',99,'EUR');
        """)
        with patch('crm_course_send_policy_v1.permitted',return_value=True) as policy:
            self.assertFalse(allowed_order(db,'o','123',{'123'}))
            self.assertFalse(allowed_order(db,'o','123',set()))
            policy.assert_not_called()
            db.execute("INSERT INTO crm_payments VALUES('o',1,'EUR')")
            self.assertTrue(allowed_order(db,'o','123',set()))
            policy.assert_called_once_with(db,'l','c','123')
            self.assertTrue(allowed_order(db,'o','123',{'123'}))
            self.assertFalse(allowed_order(db,'o','456',{'456'}))
            db.execute("UPDATE crm_course_enrollments_v1 SET status='CANCELLED'")
            self.assertFalse(allowed_order(db,'o','123',{'123'}))
