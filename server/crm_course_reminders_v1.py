"""Send at most one homework reminder per delivered lesson using the CRM outbox."""
from crm_course_send_policy_v1 import allowed_order
import os,uuid
from datetime import datetime,time,timezone
from zoneinfo import ZoneInfo
from crm_course_delivery_v1 import delivery_transaction
from crm_course_auto_outbox_v1 import _send
from crm_telegram_outbox_v1 import _digest,finish_send
from crm_course_report_scheduler_v1 import fresh
from crm_course_report_sync_v1 import received

def due_today(due,reminder,zone,now):
    local=now.astimezone(ZoneInfo(zone))
    return datetime.fromisoformat(due).astimezone(local.tzinfo).date()==local.date() and local.time()>=time.fromisoformat(reminder)

def tick_reminders(db,*,now=None,send=_send):
    if any(os.getenv(k)!='1' for k in ('CRM_COURSE_REMINDERS_ENABLED','CRM_COURSE_AUTO_OUTBOX_ENABLED','CRM_CLIENT_SEND_ENABLED')) or not os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip(): return []
    now=now or datetime.now(timezone.utc)
    if db.in_transaction or now.tzinfo is None: raise ValueError('independent transaction and timezone required')
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'crm_launch_reporting_v1','crm_launch_schedule_v1'}<=tables: return []
    allowed={x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_reminders_v1(
        order_id TEXT,lesson_no INTEGER,draft_id TEXT UNIQUE,PRIMARY KEY(order_id,lesson_no))""")
    db.commit()
    rows=db.execute("""SELECT e.order_id,e.contact_id,d.step,d.chat_id,d.due_at,s.reminder_time,s.timezone,r.homework_mode
        FROM crm_course_enrollments_v1 e JOIN crm_course_delivery_v1 d ON d.order_id=e.order_id
        JOIN crm_launch_schedule_v1 s ON s.order_id=e.order_id JOIN crm_launch_reporting_v1 r ON r.order_id=e.order_id
        JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id AND b.chat_id=d.chat_id
        JOIN crm_orders p ON p.id=e.order_id AND p.contact_id=e.contact_id
        WHERE e.mode='INDIVIDUAL' AND e.status IN ('PENDING_DELIVERY','COMPLETED')
        AND d.status='PUBLISHED' AND d.step GLOB 'LESSON_[0-9]*' AND r.homework_reminders='on'
        AND b.destination_kind='bot' AND b.business_connection_id='' AND b.confirmed_by<>'' AND b.evidence<>''
        AND p.amount_minor>0 AND (SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments WHERE order_id=p.id AND currency=p.currency)>=p.amount_minor""").fetchall()
    results=[]
    for order,contact,step,chat,due,reminder,zone,mode in rows:
        try:
            n=int(step.split('_')[1])
            if not allowed_order(db,order,chat,allowed) or not due_today(due,reminder,zone,now): continue
            with delivery_transaction(db):
                if not allowed_order(db,order,chat,allowed): continue
                if db.execute("SELECT 1 FROM crm_course_reminders_v1 WHERE order_id=? AND lesson_no=?",(order,n)).fetchone(): continue
                if mode=='self':
                    if 'crm_launch_homework_v1' in tables and db.execute("SELECT 1 FROM crm_launch_homework_v1 WHERE order_id=? AND lesson_no=?",(order,n)).fetchone(): continue
                elif mode in ('form','review'):
                    if any(os.getenv(k)!='1' for k in ('CRM_GOOGLE_FORMS_ENABLED','CRM_COURSE_REPORT_SYNC_ENABLED')) or 'crm_course_report_codes_v1' not in tables: continue
                    code=db.execute("SELECT form_id FROM crm_course_report_codes_v1 WHERE order_id=? AND lesson_no=?",(order,n)).fetchone()
                    if not code or not fresh(db,code[0],now) or received(db,order,n): continue
                else: continue
                msg=f"Нагадуємо про домашнє завдання до уроку {n}. Якщо маєте можливість, приділіть йому трохи часу сьогодні."
                mid=uuid.uuid4().hex
                stamp=now.isoformat()
                db.execute("INSERT INTO crm_course_reminders_v1 VALUES(?,?,?)",(order,n,mid))
                db.execute("""INSERT INTO crm_telegram_outbox(id,contact_id,destination_kind,chat_id,message_text,message_hash,status,created_by,approved_by,approved_at,created_at,updated_at)
                    VALUES(?,?,'bot',?,?,?,'sending','course-reminder-worker','course-config-policy',?,?,?)""",(mid,contact,str(chat),msg,_digest(msg),stamp,stamp,stamp))
            try:
                message_id=send({'chat_id':str(chat),'text':msg})
                if type(message_id) is not int or message_id<=0: raise RuntimeError('missing message id')
            except Exception:
                finish_send(db,draft_id=mid,error='Telegram delivery uncertain',uncertain=True)
                results.append((order,step,'REMINDER_UNKNOWN'))
            else:
                finish_send(db,draft_id=mid,telegram_message_id=message_id)
                results.append((order,step,'REMINDER_SENT'))
        except Exception as exc:
            results.append((order,step,type(exc).__name__))
    return results
