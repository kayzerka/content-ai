import sqlite3
import unittest
from crm_telegram_outbox_v1 import init_outbox, create_draft, approve, claim_send, finish_send, _digest
from crm_course_delivery_v1 import init_delivery

class CourseStatusTest(unittest.TestCase):
    def test_sent_and_unknown(self):
        db=sqlite3.connect(':memory:')
        db.row_factory=sqlite3.Row
        try:
            init_outbox(db)
            init_delivery(db)
            db.execute('CREATE TABLE crm_course_outbox_links_v1(order_id,step,draft_id)')
            for step,uncertain in [('WELCOME_GIFT',False),('LESSON_1',True)]:
                mid=create_draft(db,contact_id='c',destination_kind='bot',chat_id='123',message_text='test',created_by='op')
                db.execute("INSERT INTO crm_course_delivery_v1(order_id,step,chat_id,due_at) VALUES('o',?,'123','now')",(step,))
                db.execute("INSERT INTO crm_course_outbox_links_v1 VALUES('o',?,?)",(step,mid))
                approve(db,draft_id=mid,operator_id='a',expected_hash=_digest('test'))
                claim_send(db,draft_id=mid,operator_id='b')
                self.assertEqual(db.execute('SELECT status FROM crm_course_delivery_v1 WHERE step=?',(step,)).fetchone()[0],'OUTBOX_SENDING')
                finish_send(db,draft_id=mid,telegram_message_id=None if uncertain else '42',uncertain=uncertain)
                self.assertEqual(db.execute('SELECT status FROM crm_course_delivery_v1 WHERE step=?',(step,)).fetchone()[0],'OUTBOX_UNKNOWN' if uncertain else 'OUTBOX_SENT')
                with self.assertRaises(ValueError):
                    claim_send(db,draft_id=mid,operator_id='b')
        finally:
            db.close()
