import unittest
from crm_core_v1 import connect, ingest_lead, confirm_payment
from crm_course_enrollment_v1 import create_course_order
from crm_telegram_bindings_v1 import init_bindings, bind_chat

class CourseAutoPlanTest(unittest.TestCase):
    def test_both_event_orders(self):
        for binding_first in (True,False):
            with self.subTest(binding_first=binding_first):
                db=connect(':memory:')
                try:
                    init_bindings(db)
                    db.execute('CREATE TABLE crm_course_catalog_v1(course_key,product_id,individual_enabled,cohort_enabled)')
                    db.execute("INSERT INTO crm_course_catalog_v1 VALUES('a','p',1,0)")
                    c=ingest_lead(db,platform='telegram',external_id='123',event_id='lead')
                    def bind():
                        bind_chat(db,contact_id=c,destination_kind='bot',chat_id='123',confirmed_by='op',evidence='start')
                    if binding_first:
                        bind()
                    oid=create_course_order(db,contact_id=c,description='course',amount_minor=100,currency='EUR',product_id='p',mode='INDIVIDUAL')
                    confirm_payment(db,order_id=oid,provider='test',provider_payment_id='one',amount_minor=40,currency='EUR',verified=True)
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_delivery_v1').fetchone()[0],0)
                    confirm_payment(db,order_id=oid,provider='test',provider_payment_id='two',amount_minor=60,currency='EUR',verified=True)
                    if not binding_first:
                        self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_delivery_v1').fetchone()[0],0)
                        bind()
                    bind()
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_delivery_v1').fetchone()[0],2)
                finally:
                    db.close()
