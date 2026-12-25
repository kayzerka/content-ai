"""Stage prepayment gift and offer in the existing Telegram outbox."""
import json
from urllib.parse import urlsplit
from crm_launch_trigger_v1 import schema
from crm_course_delivery_v1 import delivery_transaction

def messages(graph):
    def config(kind):
        rows=[n.get('config',{}) for n in graph['nodes'] if n['kind']==kind]
        if len(rows)!=1: raise ValueError('exactly one '+kind+' required')
        return rows[0]
    def url(value):
        if not isinstance(value,str) or any(c.isspace() for c in value):
            raise ValueError('invalid URL')
        p=urlsplit(value)
        if p.scheme!='https' or not p.hostname or p.username or p.password:
            raise ValueError('HTTPS URL required')
        return value
    def text(c):
        value=c.get('message_text')
        if not isinstance(value,str) or not value.strip(): raise ValueError('message required')
        return value.strip()
    gift,sale,payment=config('gift'),config('sale'),config('payment')
    result=(text(gift)+'\n'+url(gift.get('url')),text(sale)+'\n'+url(payment.get('url')))
    if any(len(x)>4096 for x in result): raise ValueError('message too long')
    return result

def stage(db,launch_id,contact_id):
    if db.in_transaction: raise ValueError('independent transaction required')
    schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_outbox_links_v1(
        launch_id TEXT, contact_id TEXT, step TEXT, draft_id TEXT UNIQUE,
        PRIMARY KEY(launch_id,contact_id,step))""")
    db.commit()
    with delivery_transaction(db):
        # Serialize before reading; create_draft uses a nested connection context,
        # so use an explicit insert below to preserve the enclosing savepoint.
        db.execute("UPDATE crm_launch_lead_v1 SET status=status WHERE launch_id=? AND contact_id=?",(launch_id,contact_id))
        row=db.execute("""SELECT l.status,t.graph_json FROM crm_launch_lead_v1 l
            JOIN crm_launch_trigger_v1 t ON t.launch_id=l.launch_id AND t.revision=l.revision
            WHERE l.launch_id=? AND l.contact_id=? AND l.channel='telegram'""",(launch_id,contact_id)).fetchone()
        if not row: return 'NOT_ELIGIBLE'
        gift,offer=messages(json.loads(row[1]))
        bindings=db.execute("SELECT chat_id FROM crm_telegram_bindings WHERE contact_id=? AND destination_kind='bot' AND business_connection_id='' ",(contact_id,)).fetchall()
        if len(bindings)!=1: return 'IDENTITY_REQUIRED'
        links=dict(db.execute("""SELECT l.step,o.status FROM crm_launch_outbox_links_v1 l
            JOIN crm_telegram_outbox o ON o.id=l.draft_id WHERE l.launch_id=? AND l.contact_id=?""",(launch_id,contact_id)))
        if 'OFFER' in links:
            status='AWAITING_PAYMENT' if links['OFFER']=='sent' else 'OFFER_'+links['OFFER'].upper()
        elif 'GIFT' in links and links['GIFT']!='sent':
            status='GIFT_'+links['GIFT'].upper()
        else:
            from crm_telegram_outbox_v1 import _digest,_now
            from uuid import uuid4
            step,message=('OFFER',offer) if 'GIFT' in links else ('GIFT',gift)
            mid=uuid4().hex
            stamp=_now()
            db.execute("""INSERT INTO crm_telegram_outbox(id,contact_id,destination_kind,chat_id,message_text,message_hash,status,created_by,created_at,updated_at)
                VALUES(?,?,'bot',?,?,?,'draft','launch-worker',?,?)""",(mid,contact_id,str(bindings[0][0]),message,_digest(message),stamp,stamp))
            db.execute("INSERT INTO crm_launch_outbox_links_v1 VALUES(?,?,?,?)",(launch_id,contact_id,step,mid))
            status=step+'_DRAFT'
        db.execute("UPDATE crm_launch_lead_v1 SET status=? WHERE launch_id=? AND contact_id=?",(status,launch_id,contact_id))
        return status
