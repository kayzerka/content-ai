"""Periodic report import. Failed scans never authorize reminders."""
import os
from datetime import datetime,timezone,timedelta
from crm_course_report_sync_v1 import sync
from crm_google_forms_auth_v1 import service

def tick_reports(db,*,now=None,forms=None,sheets=None):
    if os.getenv('CRM_GOOGLE_FORMS_ENABLED')!='1' or os.getenv('CRM_COURSE_REPORT_SYNC_ENABLED')!='1': return []
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or db.in_transaction: raise ValueError('independent transaction and timezone required')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_google_resources_v1'").fetchone(): return []
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_report_scan_v1(
        form_id TEXT PRIMARY KEY,attempted_at TEXT NOT NULL,status TEXT NOT NULL)""")
    db.commit()
    results=[]
    rows=db.execute("""SELECT DISTINCT remote_id FROM crm_course_google_resources_v1
        WHERE status='READY' AND kind IN ('homework_form','feedback_form') AND remote_id IS NOT NULL""").fetchall()
    for (form_id,) in rows:
        last=db.execute("SELECT attempted_at FROM crm_course_report_scan_v1 WHERE form_id=?",(form_id,)).fetchone()
        if last and now-datetime.fromisoformat(last[0])<timedelta(minutes=5): continue
        with db:
            db.execute("INSERT OR REPLACE INTO crm_course_report_scan_v1 VALUES(?,?,'SCANNING')",(form_id,now.isoformat()))
        try:
            if forms is None: forms=service()
            count=sync(db,form_id,forms=forms)
        except Exception as exc:
            with db: db.execute("UPDATE crm_course_report_scan_v1 SET status='FAILED' WHERE form_id=?",(form_id,))
            results.append((form_id,'REPORT_SYNC',type(exc).__name__))
        else:
            with db: db.execute("UPDATE crm_course_report_scan_v1 SET status='OK' WHERE form_id=?",(form_id,))
            results.append((form_id,'REPORT_SYNC',count))
    if os.getenv('CRM_COURSE_REPORT_SHEETS_ENABLED')=='1':
        from crm_course_report_sheets_v1 import export_reports
        for (form_id,) in rows:
            if not fresh(db,form_id,now): continue
            try:
                count=export_reports(db,form_id,sheets=sheets)
                results.append((form_id,'SHEETS_SYNC',count))
            except Exception as exc:
                results.append((form_id,'SHEETS_SYNC',type(exc).__name__))
    return results

def fresh(db,form_id,now):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_scan_v1'").fetchone(): return False
    row=db.execute("SELECT attempted_at,status FROM crm_course_report_scan_v1 WHERE form_id=?",(form_id,)).fetchone()
    return bool(row and row[1]=='OK' and timedelta(0)<=now-datetime.fromisoformat(row[0])<=timedelta(minutes=5))
