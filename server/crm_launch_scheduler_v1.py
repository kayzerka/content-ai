"""Opt-in launch staging and delivery through the existing CRM outbox."""
import os,json
from crm_launch_offer_v1 import stage,messages
from crm_course_delivery_v1 import delivery_transaction
from crm_course_auto_outbox_v1 import _send
from crm_telegram_outbox_v1 import _digest,_now,finish_send

def tick_launches(db, *, send=_send):
    if os.getenv('CRM_LAUNCH_WORKER_ENABLED')!='1': return []
    if db.in_transaction: raise ValueError('independent transaction required')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_lead_v1'").fetchone(): return []
    results=[]
    rows=db.execute("""SELECT launch_id,contact_id FROM crm_launch_lead_v1
        WHERE channel='telegram' AND status IN ('GIFT_PENDING','GIFT_DRAFT','GIFT_APPROVED','GIFT_SENDING','GIFT_SENT','OFFER_DRAFT','OFFER_APPROVED','OFFER_SENDING')
        ORDER BY rowid LIMIT 50""").fetchall()
    auto=all(os.getenv(k)=='1' for k in ('CRM_LAUNCH_AUTO_SEND_ENABLED','CRM_CLIENT_SEND_ENABLED')) and bool(os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip())
    allowed={x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS','').split(',') if x.strip()}
    for launch,contact in rows:
        try:
            status=stage(db,launch,contact)
            results.append((launch,contact,status))
            if not auto or status not in ('GIFT_DRAFT','OFFER_DRAFT','GIFT_APPROVED','OFFER_APPROVED'): continue
            step=status.split('_')[0]
            with delivery_transaction(db):
                db.execute("UPDATE crm_launch_lead_v1 SET status=status WHERE launch_id=? AND contact_id=?",(launch,contact))
                row=db.execute("""SELECT o.id,o.chat_id,o.message_text,o.message_hash,t.graph_json
                    FROM crm_launch_outbox_links_v1 x JOIN crm_telegram_outbox o ON o.id=x.draft_id
                    JOIN crm_launch_lead_v1 l ON l.launch_id=x.launch_id AND l.contact_id=x.contact_id
                    JOIN crm_launch_trigger_v1 t ON t.launch_id=l.launch_id AND t.revision=l.revision
                    JOIN crm_telegram_bindings b ON b.contact_id=l.contact_id AND b.chat_id=o.chat_id
                    WHERE x.launch_id=? AND x.contact_id=? AND x.step=? AND o.contact_id=l.contact_id
                    AND o.created_by='launch-worker' AND o.destination_kind='bot'
                    AND b.destination_kind='bot' AND b.business_connection_id='' AND b.confirmed_by<>'' AND b.evidence<>''
                    AND o.status IN ('draft','approved')""",(launch,contact,step)).fetchone()
                if not row: continue
                mid,chat,msg,digest,graph=row
                from crm_launch_send_policy_v1 import permitted
                if str(chat) not in allowed and not permitted(db,launch,contact,chat): continue
                if not str(chat).isdigit() or _digest(msg)!=digest or messages(json.loads(graph))[step=='OFFER']!=msg: continue
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_memory_facts'").fetchone() and db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(contact,)).fetchone(): continue
                if step=='OFFER' and not db.execute("""SELECT 1 FROM crm_launch_outbox_links_v1 x JOIN crm_telegram_outbox o ON o.id=x.draft_id WHERE x.launch_id=? AND x.contact_id=? AND x.step='GIFT' AND o.status='sent' AND o.chat_id=?""",(launch,contact,chat)).fetchone(): continue
                stamp=_now()
                changed=db.execute("""UPDATE crm_telegram_outbox SET status='sending',approved_by=COALESCE(approved_by,'launch-config-policy'),approved_at=COALESCE(approved_at,?),updated_at=? WHERE id=? AND status IN ('draft','approved')""",(stamp,stamp,mid)).rowcount
                if changed!=1: continue
            try:
                message_id=send({'chat_id':str(chat),'text':msg})
                if type(message_id) is not int or message_id<=0: raise RuntimeError('unconfirmed send')
            except Exception:
                finish_send(db,draft_id=mid,error='Telegram delivery uncertain',uncertain=True)
            else:
                finish_send(db,draft_id=mid,telegram_message_id=message_id)
            results.append((launch,contact,stage(db,launch,contact)))
        except Exception as exc:
            results.append((launch,contact,type(exc).__name__))
    return results
