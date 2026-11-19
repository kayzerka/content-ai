import sqlite3
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_segmentation_v54 import segment_worklist

class SegmentationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''
        CREATE TABLE crm_contacts(id TEXT,display_name TEXT,lifecycle TEXT,updated_at TEXT);
        CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT,value TEXT);
        CREATE TABLE crm_orders(id TEXT,contact_id TEXT);
        CREATE TABLE crm_payments(id TEXT,order_id TEXT);
        INSERT INTO crm_contacts VALUES('cold','C','cold','2026-01-01');
        INSERT INTO crm_contacts VALUES('warm','W','warm','2026-01-02');
        INSERT INTO crm_contacts VALUES('hot','H','warm','2026-01-03');
        INSERT INTO crm_contacts VALUES('stop','S','warm','2026-01-04');
        INSERT INTO crm_memory_facts VALUES('warm','interest','course');
        INSERT INTO crm_memory_facts VALUES('hot','interest','course');
        INSERT INTO crm_memory_facts VALUES('stop','interest','course');
        INSERT INTO crm_memory_facts VALUES('stop','opt_out','yes');
        INSERT INTO crm_orders VALUES('o1','hot');
        INSERT INTO crm_payments VALUES('p1','o1');
        ''')
    def tearDown(self): self.db.close()
    def items(self): return {x['contact_id']:x for x in segment_worklist(self.db)['items']}
    def test_cold(self): self.assertEqual(self.items()['cold']['suggested_segment'],'COLD_CANDIDATE')
    def test_warm(self): self.assertEqual(self.items()['warm']['suggested_segment'],'WARM_CANDIDATE')
    def test_hot(self): self.assertEqual(self.items()['hot']['suggested_segment'],'HOT_CANDIDATE')
    def test_optout_overrides(self): self.assertEqual(self.items()['stop']['suggested_segment'],'SUPPRESSED')
    def test_no_send(self): self.assertTrue(all(not x['send_eligible'] for x in self.items().values()))
    def test_read_only(self):
        before=self.db.total_changes
        segment_worklist(self.db)
        self.assertEqual(self.db.total_changes,before)
    def test_lifecycle_unchanged(self):
        segment_worklist(self.db)
        self.assertEqual(self.db.execute("SELECT lifecycle FROM crm_contacts WHERE id='hot'").fetchone()[0],'warm')
    def test_bad_limit(self):
        with self.assertRaises(ValueError): segment_worklist(self.db,limit=0)

if __name__=='__main__': unittest.main()
