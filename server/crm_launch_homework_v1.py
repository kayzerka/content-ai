"""Record authenticated student self-reports for delivered launch lessons."""
import re
from datetime import datetime,timezone
from crm_course_delivery_v1 import delivery_transaction

def record(db,chat,text,event_id):
    match=re.fullmatch(r'/done ([1-9][0-9]{0,2})',text.strip())
    if not match: return None
    n=int(match[1])
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_homework_v1(
            order_id TEXT NOT NULL,lesson_no INTEGER NOT NULL,event_id TEXT NOT NULL UNIQUE,
            completed_at TEXT NOT NULL,PRIMARY KEY(order_id,lesson_no))""")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_schedule_v1'").fetchone():
            return {'status':'HOMEWORK_NOT_ELIGIBLE'}
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_reporting_v1'").fetchone():
            return {'status':'HOMEWORK_NOT_ELIGIBLE'}
        rows=db.execute("""SELECT e.order_id FROM crm_course_enrollments_v1 e
            JOIN crm_launch_reporting_v1 r ON r.order_id=e.order_id AND r.homework_mode='self'
            JOIN crm_launch_schedule_v1 s ON s.order_id=e.order_id
            JOIN crm_course_delivery_v1 d ON d.order_id=e.order_id
            JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id
            WHERE e.mode='INDIVIDUAL' AND e.status IN ('PENDING_DELIVERY','COMPLETED')
            AND d.step=? AND d.status='PUBLISHED' AND d.chat_id=?
            AND b.chat_id=d.chat_id AND b.destination_kind='bot' AND b.business_connection_id=''
            AND s.days>=?""",(f'LESSON_{n}',str(chat),n)).fetchall()
        if len(rows)!=1: return {'status':'HOMEWORK_NOT_ELIGIBLE'}
        changed=db.execute("INSERT OR IGNORE INTO crm_launch_homework_v1 VALUES(?,?,?,?)",
            (rows[0][0],n,str(event_id),datetime.now(timezone.utc).isoformat())).rowcount
        return {'status':'HOMEWORK_DONE' if changed else 'HOMEWORK_DUPLICATE'}
