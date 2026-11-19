import sqlite3,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_execution_v51 import init,create,transition
class LedgerTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;self.db.execute('PRAGMA foreign_keys=ON')
  self.db.execute('CREATE TABLE crm_contacts(id TEXT PRIMARY KEY)')
  self.db.execute('CREATE TABLE crm_growth_plans_v1(id TEXT PRIMARY KEY,contact_id TEXT,status TEXT)')
  self.db.execute("INSERT INTO crm_contacts VALUES('c')")
  self.db.execute("INSERT INTO crm_growth_plans_v1 VALUES('p','c','APPROVED')")
  init(self.db)
 def tearDown(self):self.db.close()
 def test_create_and_duplicate(self):
  a=create(self.db,'p','REVIEW_EVIDENCE','k','operator');b=create(self.db,'p','REVIEW_EVIDENCE','k','operator');self.assertEqual(a['id'],b['id']);self.assertTrue(b['idempotent'])
 def test_reject_unapproved(self):
  self.db.execute("UPDATE crm_growth_plans_v1 SET status='DRAFT'")
  with self.assertRaisesRegex(ValueError,'plan_not_approved'):create(self.db,'p','REVIEW_EVIDENCE','k','op')
 def test_reject_external(self):
  with self.assertRaisesRegex(ValueError,'unsupported_action_type'):create(self.db,'p','SEND_TELEGRAM','k','op')
 def test_transitions(self):
  a=create(self.db,'p','REVIEW_EVIDENCE','k','op');aid=a['id']
  with self.assertRaisesRegex(ValueError,'invalid_transition'):transition(self.db,aid,'EXECUTE','op')
  self.assertEqual(transition(self.db,aid,'APPROVE','op')['status'],'APPROVED')
  self.assertEqual(transition(self.db,aid,'EXECUTE','op')['status'],'EXECUTED')
  self.assertTrue(transition(self.db,aid,'EXECUTE','op')['idempotent'])
 def test_block(self):
  a=create(self.db,'p','PREPARE_MESSAGE_DRAFT','k','op');self.assertEqual(transition(self.db,a['id'],'BLOCK','op')['status'],'BLOCKED')
 def test_conflicting_key(self):
  create(self.db,'p','REVIEW_EVIDENCE','k','op')
  with self.assertRaisesRegex(ValueError,'idempotency_key_conflict'):create(self.db,'p','PREPARE_MESSAGE_DRAFT','k','op')
 def test_events(self):
  a=create(self.db,'p','REVIEW_EVIDENCE','k','op');transition(self.db,a['id'],'APPROVE','op')
  self.assertEqual(self.db.execute('SELECT count(*) FROM crm_unified_action_events_v51').fetchone()[0],2)
if __name__=='__main__':unittest.main()
