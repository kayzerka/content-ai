import sqlite3,unittest
from crm_launch_homework_v1 import record

class HomeworkTests(unittest.TestCase):
    def test_identity_delivery_and_duplicates(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_enrollments_v1(order_id,contact_id,mode,status);
        CREATE TABLE crm_launch_reporting_v1(order_id,homework_mode);
        INSERT INTO crm_launch_reporting_v1 VALUES('o','self');
        CREATE TABLE crm_launch_schedule_v1(order_id,days);
        CREATE TABLE crm_course_delivery_v1(order_id,step,status,chat_id);
        CREATE TABLE crm_telegram_bindings(contact_id,chat_id,destination_kind,business_connection_id);
        INSERT INTO crm_course_enrollments_v1 VALUES('o','c','INDIVIDUAL','PENDING_DELIVERY');
        INSERT INTO crm_launch_schedule_v1 VALUES('o',10);
        INSERT INTO crm_course_delivery_v1 VALUES('o','LESSON_1','PUBLISHED','123');
        INSERT INTO crm_telegram_bindings VALUES('c','123','bot','');
        """)
        self.assertIsNone(record(db,123,'hello',1))
        self.assertEqual(record(db,999,'/done 1',2)['status'],'HOMEWORK_NOT_ELIGIBLE')
        self.assertEqual(record(db,123,'/done 2',3)['status'],'HOMEWORK_NOT_ELIGIBLE')
        self.assertEqual(record(db,123,'/done 1',4)['status'],'HOMEWORK_DONE')
        self.assertEqual(record(db,123,'/done 1',5)['status'],'HOMEWORK_DUPLICATE')
        self.assertEqual(db.execute('SELECT count(*) FROM crm_launch_homework_v1').fetchone()[0],1)
