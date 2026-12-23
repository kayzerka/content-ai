import unittest
from crm_core_v1 import connect, ingest_lead
from crm_course_enrollment_v1 import create_course_order
from crm_payment_matching_v1 import init_matching_schema, register_link
from crm_wayforpay_reconciliation_v1 import reconcile_signed_callback
from wayforpay_adapter_v1 import signature, CALLBACK_SIGNATURE_FIELDS

class CourseWayForPayTest(unittest.TestCase):
    def test_signed_invoice_without_transaction_id(self):
        db=connect(':memory:')
        try:
            init_matching_schema(db)
            db.execute('CREATE TABLE crm_course_catalog_v1(course_key,product_id,individual_enabled,cohort_enabled)')
            db.execute("INSERT INTO crm_course_catalog_v1 VALUES('a','p',1,0)")
            c=ingest_lead(db,platform='telegram',external_id='123',event_id='lead')
            oid=create_course_order(db,contact_id=c,description='course',amount_minor=100,currency='UAH',product_id='p',mode='INDIVIDUAL')
            register_link(db,provider='wayforpay',link_ref='invoice1',service_name='course',kind='individual',contact_id=c,order_id=oid)
            p=dict(merchantAccount='m',orderReference='invoice1',amount='1.00',currency='UAH',authCode='123',cardPan='42****42',transactionStatus='Approved',reasonCode='1100')
            p['merchantSignature']=signature('secret',[p[k] for k in CALLBACK_SIGNATURE_FIELDS])
            def run():
                return reconcile_signed_callback(db,p,merchant_account='m',merchant_secret='secret')
            self.assertEqual(run()['status'],'recorded')
            p['transactionId']='unsigned'
            self.assertEqual(run()['status'],'duplicate')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM crm_course_enrollments_v1').fetchone()[0],1)
        finally:
            db.close()
