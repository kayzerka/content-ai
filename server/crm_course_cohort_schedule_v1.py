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
        with delivery_transaction(db):
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_progress_v1 (
                order_id TEXT PRIMARY KEY, published_count INTEGER NOT NULL,
                total_lessons INTEGER NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_completion_v1 (
                order_id TEXT PRIMARY KEY, course_key TEXT NOT NULL,
                completed_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING')""")
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_join_receipts_v1(
                order_id TEXT NOT NULL, step TEXT NOT NULL, chat_id TEXT NOT NULL,
                user_id TEXT NOT NULL, approved_at TEXT NOT NULL, PRIMARY KEY(order_id,step))""")
            for cohort,course,channel,start in cohorts:
                numbers=[r[0] for r in source.execute('SELECT DISTINCT lesson_no FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(course,))]
                if not numbers or numbers!=list(range(1,len(numbers)+1)):
                    continue
                published={r[0] for r in db.execute("SELECT lesson_no FROM crm_course_cohort_publications_v1 WHERE cohort_id=? AND status='PUBLISHED'",(cohort,))}
                count=0
                for n in numbers:
                    if n not in published:
                        break
                    count+=1
                orders=db.execute("""SELECT e.order_id FROM crm_course_enrollments_v1 e
                    JOIN crm_course_delivery_v1 d ON d.order_id=e.order_id AND d.step='CHANNEL_ACCESS'
                    JOIN crm_course_join_receipts_v1 j ON j.order_id=e.order_id AND j.step=d.step AND j.chat_id=d.target_id AND j.user_id=d.chat_id
                    WHERE e.cohort_id=? AND e.course_key=? AND e.mode='COHORT'
                    AND e.status='PENDING_DELIVERY' AND d.status='OUTBOX_SENT' AND d.target_id=?""",(cohort,course,str(channel))).fetchall()
                for (order,) in orders:
                    db.execute("""INSERT INTO crm_course_progress_v1 VALUES(?,?,?,?)
                        ON CONFLICT(order_id) DO UPDATE SET published_count=excluded.published_count,
                        total_lessons=excluded.total_lessons,updated_at=excluded.updated_at""",
                        (order,count,len(numbers),now.isoformat()))
                    if count==len(numbers):
                        db.execute("INSERT OR IGNORE INTO crm_course_completion_v1(order_id,course_key,completed_at) VALUES(?,?,?)",(order,course,now.isoformat()))
                        db.execute("UPDATE crm_course_enrollments_v1 SET status='COMPLETED' WHERE order_id=? AND status='PENDING_DELIVERY'",(order,))
    finally:
        source.close()
    return results
