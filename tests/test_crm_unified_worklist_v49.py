import sqlite3
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_worklist_v49 import build_worklist

class UnifiedWorklistTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE crm_contacts(id TEXT,display_name TEXT,lifecycle TEXT,updated_at TEXT);
          CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT,value TEXT);
          CREATE TABLE crm_growth_plans_v1(id TEXT,contact_id TEXT,status TEXT,product_id TEXT,created_at TEXT);
          INSERT INTO crm_contacts VALUES('a','','cold','2026-01-01');
          INSERT INTO crm_contacts VALUES('b','Test','warm','2026-01-02');
          INSERT INTO crm_memory_facts VALUES('b','interest','course');
          INSERT INTO crm_memory_facts VALUES('b','opt_out','stop');''')
    def tearDown(self): self.db.close()
    def test_optout_never_eligible(self):
        rows=build_worklist(self.db)['items']
        self.assertEqual(rows[0]['contact_id'],'a')
        b=next(x for x in rows if x['contact_id']=='b')
        self.assertEqual(b['next_action'],'RESPECT_OPT_OUT')
        self.assertFalse(b['send_eligible'])
    def test_missing_name(self):
        a=next(x for x in build_worklist(self.db)['items'] if x['contact_id']=='a')
        self.assertEqual(a['next_action'],'REVIEW_CONTACT_NAME')
    def test_lifecycle_filter(self):
        self.assertEqual(build_worklist(self.db,lifecycle='warm')['returned_count'],1)
    def test_no_writes(self):
        before=self.db.total_changes
        build_worklist(self.db)
        self.assertEqual(self.db.total_changes,before)
    def test_bad_limit(self):
        with self.assertRaises(ValueError): build_worklist(self.db,limit=0)
if __name__=='__main__': unittest.main()
