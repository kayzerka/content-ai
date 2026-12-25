import sqlite3,unittest
from datetime import datetime,timezone,timedelta
from crm_launch_schedule_v1 import pin,next_lesson,settings

class ScheduleTests(unittest.TestCase):
    def test_calendar_and_legacy(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        now=datetime(2026,3,28,20,tzinfo=timezone.utc)
        self.assertEqual(next_lesson(db,'legacy',now),now+timedelta(days=1))
        pin(db,'o',{'days':10,'lesson_time':'09:00','reminder_time':'18:00','timezone':'Europe/Berlin'})
        self.assertEqual(next_lesson(db,'o',now).astimezone(timezone.utc),datetime(2026,3,29,7,tzinfo=timezone.utc))
        self.assertEqual(settings(db,'o')[0],10)
        with self.assertRaises(sqlite3.IntegrityError): pin(db,'o',{})
