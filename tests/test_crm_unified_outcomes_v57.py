import sqlite3, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_unified_outcomes_v57 import outcomes

class OutcomeTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.execute('CREATE TABLE crm_contacts (id TEXT PRIMARY KEY, display_name TEXT, lifecycle TEXT)')
        self.db.execute("INSERT INTO crm_contacts VALUES ('c1','Sample','warm')")
    def tearDown(self): self.db.close()
    def test_empty(self):
        r=outcomes(self.db,'c1')
        self.assertEqual(r['confirmed_payments'],[])
        self.assertEqual(r['sales_attribution'],'NOT_ESTABLISHED')
    def test_missing_contact(self):
        with self.assertRaises(LookupError): outcomes(self.db,'missing')
    def test_invalid_contact(self):
        with self.assertRaises(ValueError): outcomes(self.db,'')
    def test_read_only(self):
        before=self.db.total_changes
        outcomes(self.db,'c1')
        self.assertEqual(before,self.db.total_changes)
    def test_payment_only_confirmed(self):
        self.db.execute('CREATE TABLE crm_orders (id TEXT,contact_id TEXT,description TEXT,currency TEXT,amount_minor INTEGER)')
        self.db.execute('CREATE TABLE crm_payments (order_id TEXT,confirmed_at TEXT)')
        self.db.execute("INSERT INTO crm_orders VALUES ('o1','c1','service','EUR',1500)")
        self.assertEqual(outcomes(self.db,'c1')['confirmed_totals_minor_by_currency'],{})
        self.db.execute("INSERT INTO crm_payments VALUES ('o1','2026-11-18')")
        self.assertEqual(outcomes(self.db,'c1')['confirmed_totals_minor_by_currency'],{'EUR':1500})
    def test_consultation_not_attribution(self):
        self.db.execute('CREATE TABLE crm_consultation_bookings (booking_id TEXT,contact_id TEXT,kind TEXT,status TEXT,start_utc TEXT,google_event_id TEXT)')
        self.db.execute("INSERT INTO crm_consultation_bookings VALUES ('b','c1','general','confirmed','2026-12-01T10:00:00+00:00','event1')")
        r=outcomes(self.db,'c1')
        self.assertTrue(r['consultations'][0]['calendar_event_linked'])
        self.assertNotIn('event1',str(r))
        self.assertFalse(r['causal_growth_impact_verified'])
    def test_growth_actions(self):
        self.db.execute('CREATE TABLE crm_growth_plans_v1 (id TEXT,contact_id TEXT,status TEXT,segment TEXT,created_at TEXT)')
        self.db.execute('CREATE TABLE crm_unified_actions_v51 (id TEXT,contact_id TEXT,plan_id TEXT,status TEXT,action_type TEXT,created_at TEXT)')
        self.db.execute("INSERT INTO crm_growth_plans_v1 VALUES ('p','c1','APPROVED','warm','2026')")
        self.db.execute("INSERT INTO crm_unified_actions_v51 VALUES ('a','c1','p','EXECUTED','REVIEW_EVIDENCE','2026')")
        r=outcomes(self.db,'c1')
        self.assertEqual(r['growth_plans'][0]['id'],'p')
        self.assertEqual(r['actions'][0]['plan_id'],'p')
        self.assertEqual(r['sales_attribution'],'NOT_ESTABLISHED')
if __name__=='__main__': unittest.main()
