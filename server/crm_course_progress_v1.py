"""Reconcile individual delivery progress against the course editor, without sending."""
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from crm_course_delivery_v1 import delivery_transaction

def reconcile_progress(db, content_path, now):
    if now.tzinfo is None:
        raise ValueError('timezone required')
    source=sqlite3.connect(Path(content_path).resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=db.execute("""SELECT e.order_id,e.course_key,d.chat_id
            FROM crm_course_enrollments_v1 e JOIN crm_course_delivery_v1 d
            ON d.order_id=e.order_id AND d.step='LESSON_1'
            WHERE e.mode='INDIVIDUAL' AND e.status='PENDING_DELIVERY' AND d.status='PUBLISHED'""").fetchall()
        with delivery_transaction(db):
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_progress_v1 (
                order_id TEXT PRIMARY KEY, published_count INTEGER NOT NULL,
                total_lessons INTEGER NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_completion_v1 (
                order_id TEXT PRIMARY KEY, course_key TEXT NOT NULL,
                completed_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING')""")
            for order,course,chat in rows:
                numbers=[r[0] for r in source.execute(
                    'SELECT DISTINCT lesson_no FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(course,))]
                if not numbers or numbers!=list(range(1,len(numbers)+1)):
                    continue
                from crm_launch_schedule_v1 import settings,next_lesson
                schedule=settings(db,order)
                if schedule and len(numbers)!=schedule[0]:
                    continue
                published={r[0] for r in db.execute(
                    "SELECT step FROM crm_course_delivery_v1 WHERE order_id=? AND status='PUBLISHED'",(order,))}
                count=0
                for n in numbers:
                    if f'LESSON_{n}' not in published:
                        break
                    count+=1
                db.execute("""INSERT INTO crm_course_progress_v1 VALUES(?,?,?,?)
                    ON CONFLICT(order_id) DO UPDATE SET published_count=excluded.published_count,
                    total_lessons=excluded.total_lessons,updated_at=excluded.updated_at""",
                    (order,count,len(numbers),now.isoformat()))
                if count==len(numbers):
                    db.execute("INSERT OR IGNORE INTO crm_course_completion_v1(order_id,course_key,completed_at) VALUES(?,?,?)",(order,course,now.isoformat()))
                    db.execute("UPDATE crm_course_enrollments_v1 SET status='COMPLETED' WHERE order_id=? AND status='PENDING_DELIVERY'",(order,))
                else:
                    db.execute("""INSERT OR IGNORE INTO crm_course_delivery_v1
                        (order_id,step,chat_id,due_at) VALUES(?,?,?,?)""",
                        (order,f'LESSON_{count+1}',chat,next_lesson(db,order,now).isoformat()))
    finally:
        source.close()
