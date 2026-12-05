import sys, sqlite3, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
import marketing_funnel_bridge_v1 as bridge
from fastapi import HTTPException

class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:'); self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE marketing_manual_sticker_v1(id TEXT,campaign_id TEXT,crm_campaign_id TEXT,account_id TEXT,created_at TEXT);
        CREATE TABLE crm_identities(contact_id TEXT,platform TEXT,external_id TEXT);
        INSERT INTO crm_identities VALUES('c','instagram','123');''')
        bridge.schema(self.db)
        self.db.execute("INSERT INTO marketing_publication_v1 VALUES('p','m','t',1,'instagram','2026-01-01','PUBLISHED','2026-01-01')")
        self.now=datetime.now(timezone.utc)
        self.db.execute('INSERT INTO marketing_manual_sticker_v1 VALUES(?,?,?,?,?)',('s','m','f','456',(self.now-timedelta(minutes=2)).isoformat()))
        self.db.execute("INSERT INTO marketing_funnel_candidate_v1(event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage) VALUES('manual-sticker:s','m','f','c',?,'MANUAL_CONTACT_REQUIRED')",(self.now.isoformat(),))
        self.db.commit()
        self.c={'id':'m','status':'REVIEW_REQUIRED','product_stale':False,'draft':{'sales_algorithm':bridge.stories.KEY}}
        self.reader=patch.object(bridge,'read',return_value=self.c);self.reader.start()
        self.addCleanup(self.reader.stop);self.addCleanup(self.db.close)
    def dm(self,**kwargs):
        args=dict(account='456',actor='123',mid='mid',stamp=self.now.isoformat(),text='+');args.update(kwargs)
        return bridge.confirm_manual_direct(self.db,**args)
    def test_manual_campaign_not_active(self):
        self.assertTrue(bridge.intake_open(self.db,self.c))
        with self.assertRaisesRegex(HTTPException,'') as ctx: bridge.require_ready(self.db,'f','c')
        self.assertIn('Ручна заявка',ctx.exception.detail)
        self.assertTrue(self.dm());bridge.require_ready(self.db,'f','c')
        self.assertFalse(self.dm());self.assertEqual(self.db.execute('SELECT COUNT(*) FROM marketing_manual_direct_evidence_v1').fetchone()[0],1)
    def test_wrong_account_actor_or_text(self):
        for kw in ({'account':'999'},{'actor':'999'},{'text':'🔥'},{'text':'Привіт'},{'stamp':(self.now-timedelta(days=2)).isoformat()}): self.assertFalse(self.dm(**kw))
    def test_inactive_or_stale(self):
        for status in ('PAUSED','CANCELLED','DRAFT'):
            self.c['status']=status;self.assertFalse(self.dm())
        self.c['status']='REVIEW_REQUIRED';self.c['product_stale']=True;self.assertFalse(self.dm())
    def test_no_publication(self):
        self.db.execute('DELETE FROM marketing_publication_v1');self.db.commit();self.assertFalse(self.dm())
    def test_ambiguous_identity(self):
        self.db.execute("INSERT INTO crm_identities VALUES('other','instagram','123')");self.db.commit();self.assertFalse(self.dm())
    def test_old_reply(self):
        self.assertFalse(self.dm(stamp=(self.now-timedelta(minutes=5)).isoformat()))
    def test_non_story_requires_active(self):
        self.c['draft']={};self.assertFalse(bridge.intake_open(self.db,self.c));self.c['status']='ACTIVE';self.assertTrue(bridge.intake_open(self.db,self.c))
if __name__=='__main__': unittest.main()
