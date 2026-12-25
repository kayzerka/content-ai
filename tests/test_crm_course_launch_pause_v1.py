import sqlite3
import unittest
from contextlib import closing
from crm_launch_trigger_v1 import schema, set_intake, accept

class LaunchPauseTest(unittest.TestCase):
    def test_pause_resume_preserves_pinned_revision(self):
        with closing(sqlite3.connect(':memory:')) as db:
            schema(db)
            db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+','{}')")
            db.execute("CREATE TABLE crm_telegram_bindings(contact_id TEXT,destination_kind TEXT,business_connection_id TEXT,chat_id TEXT)")
            db.execute("INSERT INTO crm_telegram_bindings VALUES('c','bot','','123')")
            db.commit()
            def inbound():
                return accept(db,channel='telegram',sender_id=123,event_id=1,text='+',verified=True)['status']
            with self.assertRaises(PermissionError): set_intake(db,'l',1,paused=True)
            with self.assertRaises(ValueError): set_intake(db,'l',2,paused=True,confirm=True)
            set_intake(db,'l',1,paused=True,confirm=True)
            self.assertEqual(inbound(),'PAUSED')
            self.assertEqual(db.execute("SELECT COUNT(*) FROM crm_launch_lead_v1").fetchone()[0],0)
            set_intake(db,'l',1,paused=False,confirm=True)
            self.assertEqual(inbound(),'GIFT_PENDING')
            set_intake(db,'l',1,paused=True,confirm=True)
            self.assertEqual(db.execute("SELECT status FROM crm_launch_lead_v1").fetchone()[0],'GIFT_PENDING')
            self.assertEqual(db.execute("SELECT revision,graph_json FROM crm_launch_trigger_v1").fetchone(),(1,'{}'))
