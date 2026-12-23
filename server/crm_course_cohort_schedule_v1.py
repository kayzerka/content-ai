"""Shared cohort publication schedule; one publication per cohort and lesson."""
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from crm_course_delivery_v1 import delivery_transaction

def tick_cohorts(db, content_path, now, publisher=None):
    if os.getenv('CRM_COURSE_COHORT_PUBLISH_ENABLED')!='1':
        return []
    if now.tzinfo is None or db.in_transaction:
        raise ValueError('independent transaction and timezone required')
    if os.getenv('CRM_CLIENT_SEND_ENABLED')!='1' or not os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip():
        raise PermissionError('client delivery disabled')
    allowed={x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}
    source=sqlite3.connect(Path(content_path).resolve().as_uri()+'?mode=ro',uri=True)
    results=[]
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_cohort_publications_v1 (
            cohort_id TEXT NOT NULL, lesson_no INTEGER NOT NULL,
            status TEXT NOT NULL, published_at TEXT,
            PRIMARY KEY(cohort_id,lesson_no))""")
        cohorts=db.execute("""SELECT id,course_key,channel_id,starts_at FROM crm_course_cohorts_v1
            WHERE active=1 AND EXISTS(SELECT 1 FROM crm_course_enrollments_v1 e
            WHERE e.cohort_id=crm_course_cohorts_v1.id AND e.mode='COHORT'
            AND e.course_key=crm_course_cohorts_v1.course_key AND e.status='PENDING_DELIVERY')""").fetchall()
        for cohort,course,channel,start in cohorts:
            if str(channel) not in allowed or datetime.fromisoformat(start)>now:
                continue
            numbers=[r[0] for r in source.execute('SELECT DISTINCT lesson_no FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(course,))]
            if not numbers or numbers!=list(range(1,len(numbers)+1)):
                continue
            for n in numbers:
                previous=db.execute("SELECT status,published_at FROM crm_course_cohort_publications_v1 WHERE cohort_id=? AND lesson_no=?",(cohort,n)).fetchone()
                if previous:
                    if previous[0]!='PUBLISHED' or datetime.fromisoformat(previous[1])+timedelta(days=1)>now:
                        break
                    continue
                with delivery_transaction(db):
                    claimed=db.execute("INSERT OR IGNORE INTO crm_course_cohort_publications_v1 VALUES(?,?,'PUBLISHING',NULL)",(cohort,n)).rowcount
                if not claimed:
                    break
                try:
                    if publisher is None:
                        from routes.courses_api import LessonPublishRequest, publish_full_lesson_v24
                        result=publish_full_lesson_v24(LessonPublishRequest(course_key=course,lesson_no=n,part_no=1,telegram_chat_id=str(channel)))
                    else:
                        result=publisher(course,str(channel),n)
                    if not result.get('ok') or not result.get('completed'):
                        raise RuntimeError('publication not confirmed')
                except Exception:
                    with delivery_transaction(db):
                        db.execute("UPDATE crm_course_cohort_publications_v1 SET status='PUBLISH_UNKNOWN' WHERE cohort_id=? AND lesson_no=?",(cohort,n))
                    results.append((cohort,n,'PUBLISH_UNKNOWN'))
                else:
                    with delivery_transaction(db):
                        db.execute("UPDATE crm_course_cohort_publications_v1 SET status='PUBLISHED',published_at=? WHERE cohort_id=? AND lesson_no=?",(now.isoformat(),cohort,n))
                    results.append((cohort,n,'PUBLISHED'))
                break
    finally:
        source.close()
    return results
