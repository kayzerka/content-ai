import sqlite3,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_pipeline_v50 import inspect_candidate
class PipelineTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
  self.db.executescript("CREATE TABLE crm_contacts(id TEXT,display_name TEXT,lifecycle TEXT);CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT,value TEXT);CREATE TABLE crm_growth_plans_v1(id TEXT,contact_id TEXT,status TEXT,created_at TEXT);INSERT INTO crm_contacts VALUES('a','Alice','warm');INSERT INTO crm_memory_facts VALUES('a','interest','course');")
 def tearDown(self):self.db.close()
 def test_ready(self):self.assertTrue(inspect_candidate(self.db,'a')['ready_to_prepare'])
 def test_optout(self):
  self.db.execute("INSERT INTO crm_memory_facts VALUES('a','opt_out','yes')")
  self.assertIn('MARKETING_OPT_OUT',inspect_candidate(self.db,'a')['blockers'])
 def test_existing(self):
  self.db.execute("INSERT INTO crm_growth_plans_v1 VALUES('p','a','DRAFT','2026')")
  self.assertIn('EXISTING_GROWTH_PLAN',inspect_candidate(self.db,'a')['blockers'])
 def test_read_only(self):
  before=self.db.total_changes;inspect_candidate(self.db,'a');self.assertEqual(before,self.db.total_changes)
 def test_missing(self):
  with self.assertRaisesRegex(ValueError,'contact_not_found'):inspect_candidate(self.db,'missing')
if __name__=='__main__':unittest.main()
