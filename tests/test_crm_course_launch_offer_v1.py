import sqlite3,unittest,json
from crm_launch_trigger_v1 import schema
from crm_telegram_outbox_v1 import init_outbox
from crm_launch_offer_v1 import stage

class LaunchOfferTests(unittest.TestCase):
    def test_gift_before_offer(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        schema(db)
        init_outbox(db)
        db.executescript("CREATE TABLE crm_telegram_bindings(contact_id TEXT,destination_kind TEXT,business_connection_id TEXT,chat_id TEXT); INSERT INTO crm_telegram_bindings VALUES('c','bot','','42');")
        graph={'nodes':[{'kind':'gift','config':{'message_text':'Gift','url':'https://example.com/gift'}},{'kind':'sale','config':{'message_text':'Offer'}},{'kind':'payment','config':{'url':'https://example.com/pay'}}]}
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+',?)",(json.dumps(graph),))
        db.execute("INSERT INTO crm_launch_lead_v1 VALUES('l',1,'c','telegram','1','GIFT_PENDING')")
        db.commit()
        self.assertEqual(stage(db,'l','c'),'GIFT_DRAFT')
        self.assertEqual(stage(db,'l','c'),'GIFT_DRAFT')
        self.assertEqual(db.execute("SELECT count(*) FROM crm_telegram_outbox").fetchone()[0],1)
        with db: db.execute("UPDATE crm_telegram_outbox SET status='sent'")
        self.assertEqual(stage(db,'l','c'),'OFFER_DRAFT')
        self.assertEqual(stage(db,'l','c'),'OFFER_DRAFT')
        with db: db.execute("UPDATE crm_telegram_outbox SET status='sent'")
        self.assertEqual(stage(db,'l','c'),'AWAITING_PAYMENT')
        self.assertEqual(db.execute("SELECT count(*) FROM crm_telegram_outbox").fetchone()[0],2)
