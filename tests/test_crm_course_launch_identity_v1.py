import tempfile,unittest
from pathlib import Path
from crm_core_v1 import connect
from crm_telegram_bindings_v1 import init_bindings
from crm_launch_identity_v1 import ensure_identity
from crm_launch_trigger_v1 import schema
from crm_launch_inbound_v1 import telegram_update

class LaunchIdentityTests(unittest.TestCase):
    def test_new_sender_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'crm.db'
            db=connect(path)
            try:
                init_bindings(db)
                schema(db)
                db.execute("INSERT INTO crm_launch_trigger_v1 VALUES('l',1,'telegram','+','{}')")
                db.commit()
                def update(uid,text,event):
                    return telegram_update(lambda:connect(path),{'update_id':event,'message':{'chat':{'type':'private','id':uid},'from':{'id':uid,'is_bot':False,'first_name':'Test'},'text':text}},verified=True)
                self.assertEqual(update(123,'hello',1)['status'],'NO_MATCH')
                self.assertEqual(update(123,'+',2)['status'],'GIFT_PENDING')
                self.assertEqual(update(123,'+',3)['status'],'DUPLICATE')
                self.assertEqual(db.execute('SELECT count(*) FROM crm_contacts').fetchone()[0],1)
                db.execute("INSERT INTO crm_deleted_identity_blocks VALUES('telegram_bot','456')")
                db.commit()
                self.assertEqual(update(456,'+',4)['status'],'IDENTITY_REQUIRED')
                self.assertEqual(db.execute('SELECT count(*) FROM crm_contacts').fetchone()[0],1)
            finally: db.close()
