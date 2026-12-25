"""Deliver report invitations after confirmed lesson publication or course completion."""
from crm_course_send_policy_v1 import allowed_order
import os,uuid
from datetime import datetime,timezone
from crm_course_delivery_v1 import delivery_transaction
from crm_course_report_codes_v1 import issue
from crm_google_forms_auth_v1 import service
from crm_course_auto_outbox_v1 import _send
from crm_telegram_outbox_v1 import _digest,finish_send

def message(lesson,report):
    title=f'Домашнє завдання до уроку {lesson}' if lesson else 'Підсумковий зворотний зв’язок'
    return f"{title}\n{report['url']}\nВаш персональний код: {report['code']}\nВставте цей код у відповідне поле форми. Не передавайте його іншим."

def tick_invitations(db,*,now=None,forms=None,send=_send):
    if any(os.getenv(k)!='1' for k in ('CRM_COURSE_REPORT_INVITES_ENABLED','CRM_GOOGLE_FORMS_ENABLED','CRM_CLIENT_SEND_ENABLED','CRM_COURSE_AUTO_OUTBOX_ENABLED')) or not os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip(): return []
    now=now or datetime.now(timezone.utc)
    if db.in_transaction or now.tzinfo is None: raise ValueError('independent transaction and timezone required')
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'crm_launch_reporting_v1','crm_course_google_resources_v1'}<=tables: return []
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_report_invites_v1(
        order_id TEXT,lesson_no INTEGER,draft_id TEXT UNIQUE,PRIMARY KEY(order_id,lesson_no))""")
    db.commit()
    rows=db.execute("""SELECT e.order_id,e.contact_id,b.chat_id,d.step,r.homework_mode,r.feedback_mode,e.status
        FROM crm_course_enrollments_v1 e JOIN crm_launch_reporting_v1 r ON r.order_id=e.order_id
        JOIN crm_course_delivery_v1 d ON d.order_id=e.order_id
        JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id AND b.chat_id=d.chat_id
        JOIN crm_orders p ON p.id=e.order_id AND p.contact_id=e.contact_id
        WHERE e.mode='INDIVIDUAL' AND e.status IN ('PENDING_DELIVERY','COMPLETED')
        AND d.status='PUBLISHED' AND d.step GLOB 'LESSON_[0-9]*'
        AND b.destination_kind='bot' AND b.business_connection_id='' AND b.confirmed_by<>'' AND b.evidence<>''
        AND p.amount_minor>0 AND (SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments WHERE order_id=p.id AND currency=p.currency)>=p.amount_minor""").fetchall()
    allowed={x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}
    results=[]
    for order,contact,chat,step,homework,feedback,status in rows:
        if not allowed_order(db,order,chat,allowed): continue
        lessons=([int(step.split('_')[1])] if homework in ('form','review') else [])+([0] if feedback=='form' and status=='COMPLETED' else [])
        for n in lessons:
            try:
                if db.execute("SELECT 1 FROM crm_course_report_invites_v1 WHERE order_id=? AND lesson_no=?",(order,n)).fetchone(): continue
                forms=forms or service()
                report=issue(db,order,n,forms=forms)
                msg=message(n,report)
                mid=uuid.uuid4().hex
                stamp=now.isoformat()
                with delivery_transaction(db):
                    if not allowed_order(db,order,chat,allowed): continue
                    if not db.execute("INSERT OR IGNORE INTO crm_course_report_invites_v1 VALUES(?,?,?)",(order,n,mid)).rowcount: continue
                    db.execute("""INSERT INTO crm_telegram_outbox(id,contact_id,destination_kind,chat_id,message_text,message_hash,status,created_by,approved_by,approved_at,created_at,updated_at)
                        VALUES(?,?,'bot',?,?,?,'sending','course-report-worker','course-config-policy',?,?,?)""",(mid,contact,str(chat),msg,_digest(msg),stamp,stamp,stamp))
                try:
                    message_id=send({'chat_id':str(chat),'text':msg})
                    if type(message_id) is not int or message_id<=0: raise RuntimeError('missing message id')
                except Exception:
                    finish_send(db,draft_id=mid,error='Telegram delivery uncertain',uncertain=True)
                    results.append((order,n,'REPORT_INVITE_UNKNOWN'))
                else:
                    finish_send(db,draft_id=mid,telegram_message_id=message_id)
                    results.append((order,n,'REPORT_INVITE_SENT'))
            except Exception as exc:
                results.append((order,n,type(exc).__name__))
    return results
