import sqlite3,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_reporting_v52 import report
class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
  self.db.executescript("CREATE TABLE crm_growth_plans_v1(id TEXT,contact_id TEXT,status TEXT,segment TEXT,created_at TEXT,updated_at TEXT);CREATE TABLE crm_unified_actions_v51(id TEXT,plan_id TEXT,contact_id TEXT,action_type TEXT,status TEXT,operator_id TEXT,created_at TEXT,updated_at TEXT);CREATE TABLE crm_growth_audit_v1(id TEXT,plan_id TEXT,event_type TEXT,detail_json TEXT,created_at TEXT);CREATE TABLE crm_growth_approvals_v2(id TEXT,plan_id TEXT,decision TEXT,operator_id TEXT,reason TEXT,created_at TEXT);")
  self.db.execute("INSERT INTO crm_growth_plans_v1 VALUES('p','c','APPROVED','warm','t','t')")
 def tearDown(self):self.db.close()
 def test_empty(self):
  r=report(self.db,'p');self.assertTrue(r['integrity']['ok']);self.assertEqual(r['action_counts']['EXECUTED'],0)
 def test_missing(self):
  with self.assertRaisesRegex(ValueError,'plan_not_found'):report(self.db,'absent')
 def test_mismatch(self):
  self.db.execute("INSERT INTO crm_unified_actions_v51 VALUES('a','p','wrong','REVIEW_EVIDENCE','APPROVED','op','t','t')")
  self.assertFalse(report(self.db,'p')['integrity']['ok'])
 def test_audit(self):
  self.db.execute("INSERT INTO crm_growth_audit_v1 VALUES(?,?,?,?,?)", ("e","p","APPROVED", '{"x":1}',"t"))
  self.assertEqual(report(self.db,'p')['growth_audit'][0]['detail']['x'],1)
 def test_no_writes(self):
  before=self.db.total_changes;report(self.db,'p');self.assertEqual(before,self.db.total_changes)
if __name__=='__main__':unittest.main()
