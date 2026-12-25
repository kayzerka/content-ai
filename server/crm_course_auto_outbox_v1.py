"""Opt-in automatic delivery of explicitly configured paid-course materials only."""
from crm_course_send_policy_v1 import allowed_order
import os
from datetime import datetime, timezone
from crm_course_delivery_v1 import delivery_transaction
from crm_telegram_outbox_v1 import _digest, claim_send, finish_send, build_telegram_payload

def _send(payload):
    import requests
    token=os.environ['CLIENT_TELEGRAM_BOT_TOKEN'].strip()
    base=os.getenv('TELEGRAM_LOCAL_API_URL','http://127.0.0.1:8081').rstrip('/')
    response=requests.post(f'{base}/bot{token}/sendMessage',json=payload,timeout=15)
    response.raise_for_status()
    body=response.json()
    if body.get('ok') is not True:
        raise RuntimeError('Telegram send not confirmed')
    return body['result']['message_id']

def tick_outbox(db, *, now=None, send=_send):
    if any(os.getenv(k)!='1' for k in ('CRM_COURSE_AUTO_OUTBOX_ENABLED','CRM_CLIENT_SEND_ENABLED')):
        return []
    if not os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip():
        return []
    now=now or datetime.now(timezone.utc)
    if db.in_transaction or now.tzinfo is None:
        raise ValueError('independent transaction and timezone required')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_outbox_links_v1'").fetchone():
        return []
    allowed={x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}
    rows=db.execute("""SELECT l.order_id,l.step,l.draft_id FROM crm_course_outbox_links_v1 l
        JOIN crm_telegram_outbox o ON o.id=l.draft_id
        WHERE o.status IN ('draft','approved') AND o.created_by='course-worker'
        AND l.step IN ('WELCOME_GIFT','CHANNEL_ACCESS','GROUP_ACCESS') ORDER BY o.created_at LIMIT 50""").fetchall()
    results=[]
    for order,step,mid in rows:
        try:
            with delivery_transaction(db):
                row=db.execute("""SELECT o.chat_id,o.message_text,o.message_hash,o.status,e.course_key
                    FROM crm_telegram_outbox o JOIN crm_course_delivery_v1 d ON d.order_id=? AND d.step=?
                    JOIN crm_course_enrollments_v1 e ON e.order_id=d.order_id AND e.contact_id=o.contact_id
                    JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id AND b.chat_id=o.chat_id
                    JOIN crm_orders p ON p.id=e.order_id AND p.contact_id=e.contact_id
                    WHERE o.id=? AND o.destination_kind='bot' AND o.chat_id=d.chat_id
                    AND b.destination_kind='bot' AND b.business_connection_id='' AND b.confirmed_by<>'' AND b.evidence<>''
                    AND e.status='PENDING_DELIVERY' AND d.status='OUTBOX_DRAFT'
                    AND julianday(d.due_at)<=julianday(?) AND p.amount_minor>0
                    AND (SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments WHERE order_id=p.id AND currency=p.currency)>=p.amount_minor
                    """,(order,step,mid,now.isoformat())).fetchone()
                if not row:
                    continue
                chat,msg,digest,status,course=row
                if not allowed_order(db,order,chat,allowed) or _digest(msg)!=digest:
                    continue
                if step=='WELCOME_GIFT':
                    material=db.execute("SELECT message_text FROM crm_course_materials_v1 WHERE course_key=? AND step=?",(course,step)).fetchone()
                    if not material or material[0]!=msg:
                        continue
                else:
                    from crm_course_invites_v1 import _eligible
                    if os.getenv('CRM_COURSE_INVITES_ENABLED')!='1' or not _eligible(db,order,step):
                        continue
                    invite=db.execute("SELECT invite_link,expires_at FROM crm_course_invites_v1 WHERE order_id=? AND step=?",(order,step)).fetchone()
                    if not invite or invite[0]!=msg or datetime.fromisoformat(invite[1])<=now:
                        continue
                if status=='draft':
                    db.execute("UPDATE crm_telegram_outbox SET status='approved',approved_by='course-config-policy',approved_at=?,updated_at=? WHERE id=? AND status='draft'",(now.isoformat(),now.isoformat(),mid))
                # Atomic claim in the same savepoint as eligibility checks.
                changed=db.execute("UPDATE crm_telegram_outbox SET status='sending',updated_at=? WHERE id=? AND status='approved' AND approved_by IS NOT NULL",(now.isoformat(),mid)).rowcount
                if changed!=1:
                    continue
                from crm_telegram_outbox_v1 import _sync_course_step
                _sync_course_step(db,mid,'sending')
            try:
                message_id=send({'chat_id':str(chat),'text':msg})
                if type(message_id) is not int or message_id<=0:
                    raise RuntimeError('missing message id')
            except Exception:
                finish_send(db,draft_id=mid,error='Telegram delivery uncertain',uncertain=True)
                results.append((order,step,'OUTBOX_UNKNOWN'))
            else:
                finish_send(db,draft_id=mid,telegram_message_id=message_id)
                results.append((order,step,'OUTBOX_SENT'))
        except Exception as exc:
            results.append((order,step,type(exc).__name__))
    return results
