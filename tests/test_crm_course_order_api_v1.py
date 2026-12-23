from crm_core_v1 import connect, ingest_lead, confirm_payment
import unittest
from crm_course_enrollment_v1 import create_course_order

class CourseOrderApiTest(unittest.TestCase):
    def test_atomic_order(self):
        db=connect(':memory:')
        try:
            contact=ingest_lead(db,platform='telegram',external_id='123',event_id='test')
            db.execute('CREATE TABLE crm_course_catalog_v1(course_key,product_id,individual_enabled,cohort_enabled)')
            db.execute("INSERT INTO crm_course_catalog_v1 VALUES('a','p',1,0)")
            args=dict(contact_id=contact,description='course',amount_minor=100,currency='EUR')
            with self.assertRaises(ValueError):
                create_course_order(db,**args,product_id='bad',mode='INDIVIDUAL')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_orders').fetchone()[0],0)
            oid=create_course_order(db,**args,product_id='p',mode='INDIVIDUAL')
            self.assertEqual(db.execute('SELECT course_key FROM crm_course_orders_v1 WHERE order_id=?',(oid,)).fetchone()[0],'a')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_enrollments_v1').fetchone()[0],0)
            confirm_payment(db,order_id=oid,provider='test',provider_payment_id='p1',amount_minor=100,currency='EUR',verified=True)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_enrollments_v1').fetchone()[0],1)
            create_course_order(db,**args)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_orders').fetchone()[0],2)
        finally:
            db.close()
