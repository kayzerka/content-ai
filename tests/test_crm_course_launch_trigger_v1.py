import sqlite3,unittest
from crm_launch_builder_v1 import save
from crm_launch_trigger_v1 import register_trigger,accept

class LaunchTriggerTests(unittest.TestCase):
    def test_verified_exact_match_and_dedup(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE crm_telegram_bindings(contact_id TEXT,destination_kind TEXT,business_connection_id TEXT,chat_id TEXT); INSERT INTO crm_telegram_bindings VALUES('c','bot','','42');")
        d=save(db,'Guide',{'nodes':[{'id':'t','kind':'trigger','config':{'channel':'telegram','keyword':'+'}}],'edges':[]})
        def event(text='+',verified=True):
            return accept(db,channel='telegram',sender_id='42',event_id='1',text=text,verified=verified)['status']
        self.assertEqual(event(),'NO_MATCH')
        with self.assertRaises(PermissionError): register_trigger(db,d['id'],1)
        register_trigger(db,d['id'],1,confirm=True)
        with self.assertRaises(PermissionError): event(verified=False)
        self.assertEqual(event('++'),'NO_MATCH')
        self.assertEqual(event(),'GIFT_PENDING')
        self.assertEqual(event(),'DUPLICATE')
