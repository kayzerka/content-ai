import sqlite3
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_guidance_v55 import build_guidance

class GuidanceTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''
        CREATE TABLE crm_contacts(id TEXT,display_name TEXT,lifecycle TEXT,updated_at TEXT);
        CREATE TABLE crm_memory_facts(contact_id TEXT,kind TEXT,value TEXT);
        CREATE TABLE crm_orders(id TEXT,contact_id TEXT);
        CREATE TABLE crm_payments(id TEXT,order_id TEXT);
        CREATE TABLE crm_growth_plans_v1(id TEXT,contact_id TEXT,status TEXT,created_at TEXT,product_id TEXT);
        INSERT INTO crm_contacts VALUES('cold','C','cold','2026-01-01');
        INSERT INTO crm_contacts VALUES('warm','W','warm','2026-01-02');
        INSERT INTO crm_contacts VALUES('hot','H','warm','2026-01-03');
        INSERT INTO crm_contacts VALUES('stop','S','warm','2026-01-04');
        INSERT INTO crm_contacts VALUES('unnamed','','cold','2026-01-05');
        INSERT INTO crm_contacts VALUES('planned','P','warm','2026-01-06');
        INSERT INTO crm_memory_facts VALUES('warm','interest','course');
        INSERT INTO crm_memory_facts VALUES('hot','interest','course');
        INSERT INTO crm_memory_facts VALUES('stop','interest','course');
        INSERT INTO crm_memory_facts VALUES('stop','opt_out','yes');
        INSERT INTO crm_memory_facts VALUES('planned','interest','course');
        INSERT INTO crm_orders VALUES('o1','hot');
        INSERT INTO crm_payments VALUES('p1','o1');
        INSERT INTO crm_growth_plans_v1 VALUES('plan1','planned','DRAFT','2026-01-06',NULL);
        ''')
    def tearDown(self): self.db.close()
    def items(self): return {i['contact_id']:i for i in build_guidance(self.db)['items']}
    def test_cold(self): self.assertEqual(self.items()['cold']['guidance_v55']['suggested_action'],'REVIEW_INTEREST_EVIDENCE')
    def test_warm(self): self.assertEqual(self.items()['warm']['guidance_v55']['suggested_action'],'OPERATOR_MAY_PREPARE_GROWTH_PLAN')
    def test_hot(self): self.assertEqual(self.items()['hot']['guidance_v55']['segment_context'],'REVIEW_CONSULTATION_FIT')
    def test_optout(self): self.assertEqual(self.items()['stop']['guidance_v55']['suggested_action'],'RESPECT_OPT_OUT')
    def test_missing_name(self): self.assertEqual(self.items()['unnamed']['guidance_v55']['suggested_action'],'REVIEW_CONTACT_NAME')
    def test_existing_plan(self): self.assertEqual(self.items()['planned']['guidance_v55']['suggested_action'],'OPERATOR_REVIEW_EXISTING_PLAN')
    def test_no_writes(self):
        before=self.db.total_changes
        build_guidance(self.db)
        self.assertEqual(before,self.db.total_changes)
    def test_no_send(self): self.assertTrue(all(not x['guidance_v55']['customer_send_allowed'] for x in self.items().values()))
    def test_invalid_limit(self):
        with self.assertRaises(ValueError): build_guidance(self.db,limit=0)
    def test_existing_lifecycle(self):
        build_guidance(self.db)
        self.assertEqual(self.db.execute("SELECT lifecycle FROM crm_contacts WHERE id='hot'").fetchone()[0],'warm')
if __name__=='__main__': unittest.main()
