import unittest
import sqlite3
from crm_core_v1 import connect, ingest_lead, create_order, confirm_payment
from crm_course_enrollment_v1 import bind_order

class EnrollmentTest(unittest.TestCase):
    def test_partial_full_duplicate(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            db=connect(Path(d)/'crm.db')
            try:
                db.execute('CREATE TABLE crm_course_catalog_v1(course_key,product_id,individual_enabled,cohort_enabled)')
                db.execute("INSERT INTO crm_course_catalog_v1 VALUES('guide','p',1,1)")
                contact=ingest_lead(db,platform='telegram',external_id='1',event_id='1')
                order=create_order(db,contact_id=contact,description='Guide',amount_minor=100,currency='EUR')
                self.assertFalse(bind_order(db,order_id=order,product_id='p',mode='INDIVIDUAL'))
                def pay(pid,amount):
                    return confirm_payment(db,order_id=order,provider='test',provider_payment_id=pid,amount_minor=amount,currency='EUR',verified=True)
                pay('a',40)
                self.assertEqual(db.execute('SELECT count(*) FROM crm_course_enrollments_v1').fetchone()[0],0)
                pay('b',60)
                self.assertFalse(pay('b',60))
                self.assertEqual(db.execute('SELECT count(*) FROM crm_course_enrollments_v1').fetchone()[0],1)
            finally:
                db.close()
