import sqlite3,unittest
from unittest.mock import Mock
from crm_course_report_sheets_v1 import export_reports,HEADER

class SheetsProjectionTest(unittest.TestCase):
    def test_repeat_and_edit(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE crm_course_google_resources_v1(course_key,kind,remote_id,status);
        INSERT INTO crm_course_google_resources_v1 VALUES('k','homework_form','f','READY'),('k','homework_sheet','s','READY');
        CREATE TABLE crm_course_report_answers_v1(form_id,response_id,submitted_at,answers_json);
        INSERT INTO crm_course_report_answers_v1 VALUES('f','r','t','[]');
        CREATE TABLE crm_course_report_receipts_v1(form_id,response_id,order_id,lesson_no);
        INSERT INTO crm_course_report_receipts_v1 VALUES('f','r','o',1);
        CREATE TABLE crm_orders(id,contact_id);
        INSERT INTO crm_orders VALUES('o','c');
        """)
        sheets=Mock()
        api=sheets.spreadsheets.return_value
        api.get.return_value.execute.return_value={'sheets':[{'properties':{'sheetId':0,'title':'Sheet1','gridProperties':{'rowCount':100,'columnCount':26}}}]}
        values=api.values.return_value
        values.get.return_value.execute.return_value={}
        self.assertEqual(export_reports(db,'f',sheets=sheets),1)
        first=values.update.call_args.kwargs
        self.assertEqual(first['valueInputOption'],'RAW')
        self.assertEqual(first['body']['values'][1],['r','o','c',1,'t','[]'])
        values.get.return_value.execute.return_value=first['body']
        db.execute("UPDATE crm_course_report_answers_v1 SET submitted_at='t2'")
        self.assertEqual(export_reports(db,'f',sheets=sheets),1)
        self.assertEqual(values.update.call_args.kwargs['body']['values'][1][4],'t2')
        self.assertEqual(len(values.update.call_args.kwargs['body']['values']),2)
        values.append.assert_not_called()
