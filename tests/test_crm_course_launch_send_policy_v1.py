import sqlite3,unittest
from unittest.mock import patch
from crm_launch_send_policy_v1 import permitted

class LaunchSendPolicyTests(unittest.TestCase):
    def test_scoped_permission(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_launch_lead_v1(launch_id,revision,contact_id,channel);
        CREATE TABLE crm_launch_trigger_v1(launch_id,revision,channel);
        CREATE TABLE crm_telegram_bindings(contact_id,chat_id TEXT,destination_kind,business_connection_id,confirmed_by,evidence);
        CREATE TABLE crm_deleted_identity_blocks(platform,external_id);
        CREATE TABLE crm_memory_facts(contact_id,kind);
        INSERT INTO crm_launch_lead_v1 VALUES('l',1,'c','telegram');
        INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram');
        INSERT INTO crm_telegram_bindings VALUES('c','123','bot','','verified-private-bot-update','telegram update 1');
        """)
        with patch.dict('os.environ',{'CRM_LAUNCH_INBOUND_SEND_ENABLED':'0'}):
            self.assertFalse(permitted(db,'l','c','123'))
        with patch.dict('os.environ',{'CRM_LAUNCH_INBOUND_SEND_ENABLED':'1'}):
            self.assertTrue(permitted(db,'l','c','123'))
            self.assertFalse(permitted(db,'other','c','123'))
            self.assertFalse(permitted(db,'l','c','456'))
            db.execute("INSERT INTO crm_memory_facts VALUES('c','opt_out')")
            self.assertFalse(permitted(db,'l','c','123'))
            db.execute("DELETE FROM crm_memory_facts")
            db.execute("INSERT INTO crm_deleted_identity_blocks VALUES('telegram_bot','123')")
            self.assertFalse(permitted(db,'l','c','123'))
