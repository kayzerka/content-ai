import sqlite3,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch,MagicMock
from crm_course_report_scheduler_v1 import tick_reports,fresh

class ReportSchedulerTests(unittest.TestCase):
    @patch.dict('os.environ',{'CRM_GOOGLE_FORMS_ENABLED':'1','CRM_COURSE_REPORT_SYNC_ENABLED':'1'})
    @patch('crm_course_report_scheduler_v1.sync')
    def test_scan(self,sync):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE crm_course_google_resources_v1(remote_id,kind,status); INSERT INTO crm_course_google_resources_v1 VALUES('f','homework_form','READY');")
        now=datetime.now(timezone.utc)
        forms=MagicMock()
        sync.return_value=1
        self.assertEqual(tick_reports(db,now=now,forms=forms),[('f','REPORT_SYNC',1)])
        self.assertTrue(fresh(db,'f',now))
        self.assertEqual(tick_reports(db,now=now,forms=forms),[])
        later=now+timedelta(minutes=6)
        self.assertFalse(fresh(db,'f',later))
        sync.side_effect=RuntimeError()
        self.assertEqual(tick_reports(db,now=later,forms=forms),[('f','REPORT_SYNC','RuntimeError')])
        self.assertFalse(fresh(db,'f',later))
