"""Explicit CRM bridge to the existing full lesson publisher."""
from crm_course_send_policy_v1 import allowed_order
import os
from datetime import datetime, timezone
from crm_course_delivery_v1 import delivery_transaction

def publish_due_lesson(db, order_id, *, publisher=None, now=None, lesson_no=1):
    if not isinstance(lesson_no,int) or lesson_no<1:
        raise ValueError('invalid lesson number')
    step=f'LESSON_{lesson_no}'
    if os.getenv('CRM_CLIENT_SEND_ENABLED')!='1' or not os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip():
        raise PermissionError('client delivery disabled')
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or db.in_transaction:
        raise ValueError('timezone and independent transaction required')
    with delivery_transaction(db):
        row=db.execute("""SELECT e.course_key,d.chat_id,d.due_at,d.status
            FROM crm_course_delivery_v1 d JOIN crm_course_enrollments_v1 e ON e.order_id=d.order_id
            JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id AND b.chat_id=d.chat_id
            WHERE d.order_id=? AND d.step=? AND e.mode='INDIVIDUAL'
            AND b.destination_kind='bot' AND b.business_connection_id=''
            AND b.confirmed_by<>'' AND b.evidence<>''""",(order_id,step)).fetchone()
        if not row or row[3]!='PENDING_APPROVAL' or datetime.fromisoformat(row[2])>now:
            raise ValueError('lesson not eligible')
        if not db.execute("SELECT 1 FROM crm_course_delivery_v1 WHERE order_id=? AND step='WELCOME_GIFT' AND status='OUTBOX_SENT'",(order_id,)).fetchone():
            raise ValueError('gift not delivered')
        if lesson_no>1 and not db.execute("SELECT 1 FROM crm_course_delivery_v1 WHERE order_id=? AND step=? AND status='PUBLISHED'",(order_id,f'LESSON_{lesson_no-1}')).fetchone():
            raise ValueError('previous lesson not published')
        if not allowed_order(db,order_id,row[1],{x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}):
            raise PermissionError('chat not allowed')
        if db.execute("UPDATE crm_course_delivery_v1 SET status='PUBLISHING' WHERE order_id=? AND step=? AND status='PENDING_APPROVAL'",(order_id,step)).rowcount!=1:
            raise ValueError('lesson already claimed')
    try:
        if publisher is None:
            from routes.courses_api import LessonPublishRequest, publish_full_lesson_v24
            publisher=lambda course,chat: publish_full_lesson_v24(LessonPublishRequest(course_key=course,lesson_no=lesson_no,part_no=1,telegram_chat_id=chat))
        result=publisher(row[0],str(row[1]))
        if not result.get('ok') or not result.get('completed'):
            raise RuntimeError('publisher did not confirm completion')
    except BaseException:
        with delivery_transaction(db):
            db.execute("UPDATE crm_course_delivery_v1 SET status='PUBLISH_UNKNOWN' WHERE order_id=? AND step=? AND status='PUBLISHING'",(order_id,step))
        raise
    with delivery_transaction(db):
        db.execute("UPDATE crm_course_delivery_v1 SET status='PUBLISHED' WHERE order_id=? AND step=? AND status='PUBLISHING'",(order_id,step))
    return result
