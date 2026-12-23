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
            WHERE e.mode='INDIVIDUAL' AND d.status='PUBLISHED'""").fetchall()
        with delivery_transaction(db):
            db.execute("""CREATE TABLE IF NOT EXISTS crm_course_progress_v1 (
                order_id TEXT PRIMARY KEY, published_count INTEGER NOT NULL,
                total_lessons INTEGER NOT NULL, updated_at TEXT NOT NULL)""")
            for order,course,chat in rows:
                numbers=[r[0] for r in source.execute(
                    'SELECT DISTINCT lesson_no FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(course,))]
                if not numbers or numbers!=list(range(1,len(numbers)+1)):
                    continue
                published={r[0] for r in db.execute(
                    "SELECT step FROM crm_course_delivery_v1 WHERE order_id=? AND status='PUBLISHED'",(order,))}
                count=0
                for n in numbers:
                    if f'LESSON_{n}' not in published:
                        break
                    count+=1
                old=db.execute('SELECT published_count FROM crm_course_progress_v1 WHERE order_id=?',(order,)).fetchone()
                db.execute("""INSERT INTO crm_course_progress_v1 VALUES(?,?,?,?)
                    ON CONFLICT(order_id) DO UPDATE SET published_count=excluded.published_count,
                    total_lessons=excluded.total_lessons,updated_at=excluded.updated_at""",
                    (order,count,len(numbers),now.isoformat()))
                if count<len(numbers):
                    db.execute("""INSERT OR IGNORE INTO crm_course_delivery_v1
                        (order_id,step,chat_id,due_at) VALUES(?,?,?,?)""",
                        (order,f'LESSON_{count+1}',chat,(now+timedelta(days=1)).isoformat()))
    finally:
        source.close()
