import unittest,sqlite3,json
from unittest.mock import patch,Mock
from crm_launch_trigger_v1 import schema
from crm_telegram_outbox_v1 import init_outbox
from crm_launch_scheduler_v1 import tick_launches

class LaunchSchedulerTests(unittest.TestCase):
    def test_delivery_and_no_duplicate(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        schema(db)
        init_outbox(db)
        db.executescript("CREATE TABLE crm_telegram_bindings(contact_id TEXT,destination_kind TEXT,business_connection_id TEXT,chat_id TEXT,confirmed_by TEXT,evidence TEXT); INSERT INTO crm_telegram_bindings VALUES('c','bot','','42','admin','verified');")
        graph={'nodes':[{'kind':'gift','config':{'message_text':'Gift','url':'https://example.com/gift'}},{'kind':'sale','config':{'message_text':'Offer'}},{'kind':'payment','config':{'url':'https://example.com/pay'}}]}
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+',?)",(json.dumps(graph),))
        db.execute("INSERT INTO crm_launch_lead_v1 VALUES('l',1,'c','telegram','1','GIFT_PENDING')")
        db.commit()
        send=Mock(side_effect=[1,2])
        with patch.dict('os.environ',{'CRM_LAUNCH_WORKER_ENABLED':'1','CRM_LAUNCH_AUTO_SEND_ENABLED':'1','CRM_CLIENT_SEND_ENABLED':'1','CLIENT_TELEGRAM_BOT_TOKEN':'test','CRM_CLIENT_ALLOWED_CHAT_IDS':'42'},clear=True):
            tick_launches(db,send=send)
            tick_launches(db,send=send)
            tick_launches(db,send=send)
        self.assertEqual(send.call_count,2)
        self.assertEqual(db.execute("SELECT status FROM crm_launch_lead_v1").fetchone()[0],'AWAITING_PAYMENT')
