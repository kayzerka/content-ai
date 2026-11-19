import sqlite3, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
from crm_unified_consultations_v56 import overview
from crm_consultation_booking_v1 import init_bookings
class ConsultationOverviewTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
    def tearDown(self):
        self.db.close()
    def test_empty_no_schema_writes(self):
        before=self.db.total_changes
        self.assertFalse(overview(self.db)["table_initialized"])
        self.assertEqual(self.db.total_changes,before)
    def test_existing_booking(self):
        init_bookings(self.db)
        self.db.execute("""INSERT INTO crm_consultation_bookings
            (booking_id,contact_id,kind,start_utc,end_utc,status,created_at)
            VALUES ('b1','c1','general','2030-12-10T09:00:00+00:00','2030-12-10T10:00:00+00:00','pending','2026-11-18')""")
        self.db.commit()
        before=self.db.total_changes
        result=overview(self.db)
        self.assertEqual(result["items"][0]["contact_id"],"c1")
        self.assertEqual(result["items"][0]["status"],"pending")
        self.assertEqual(result["items"][0]["start_berlin"][:10],"2030-12-10")
        self.assertEqual(self.db.total_changes,before)
    def test_contact_filter(self):
        init_bookings(self.db)
        for i in (1,2):
            self.db.execute("""INSERT INTO crm_consultation_bookings
            (booking_id,contact_id,kind,start_utc,end_utc,status,created_at)
            VALUES (?,?,?,?,?,'pending','2026')""",(f'b{i}',f'c{i}','general','2030-12-10T09:00:00+00:00','2030-12-10T10:00:00+00:00'))
        self.assertEqual(overview(self.db,contact_id="c2")["count"],1)
    def test_invalid_limit(self):
        for limit in (0,201,True):
            with self.assertRaises(ValueError): overview(self.db,limit=limit)
    def test_invalid_contact(self):
        with self.assertRaises(ValueError): overview(self.db,contact_id="")
    def test_google_link_boolean_only(self):
        init_bookings(self.db)
        self.db.execute("""INSERT INTO crm_consultation_bookings
            (booking_id,contact_id,kind,start_utc,end_utc,status,google_event_id,created_at)
            VALUES ('b','c','general','2030-12-10T09:00:00+00:00','2030-12-10T10:00:00+00:00','confirmed','secret-event-id','2026')""")
        result=overview(self.db)
        self.assertTrue(result["items"][0]["calendar_event_linked"])
        self.assertNotIn("secret-event-id",str(result))
if __name__=="__main__": unittest.main()
