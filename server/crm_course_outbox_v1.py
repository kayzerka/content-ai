"""Stage due course messages in the existing human-approved Telegram outbox."""
from datetime import datetime, timezone
from uuid import uuid4
from crm_course_delivery_v1 import delivery_transaction
from crm_telegram_outbox_v1 import _digest

def stage_message(db, *, order_id, step, message_text, operator_id, now=None):
    if not operator_id or not message_text.strip() or len(message_text)>4096:
        raise ValueError('invalid message or operator')
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('timezone required')
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_outbox_links_v1 (
            order_id TEXT NOT NULL, step TEXT NOT NULL, draft_id TEXT NOT NULL UNIQUE,
            PRIMARY KEY(order_id,step))""")
        row=db.execute("""SELECT d.chat_id,d.due_at,d.status,e.contact_id
            FROM crm_course_delivery_v1 d JOIN crm_course_enrollments_v1 e
            ON e.order_id=d.order_id WHERE d.order_id=? AND d.step=?""",
            (order_id,step)).fetchone()
        if not row:
            raise ValueError('unknown delivery step')
        chat,due,status,contact=row
        if datetime.fromisoformat(due)>now:
            raise ValueError('delivery not due')
        if not db.execute("""SELECT 1 FROM crm_telegram_bindings WHERE contact_id=?
            AND destination_kind='bot' AND chat_id=? AND business_connection_id=''
            AND confirmed_by<>'' AND evidence<>''""",(contact,chat)).fetchone():
            raise PermissionError('binding no longer valid')
        existing=db.execute("""SELECT l.draft_id,o.message_hash FROM crm_course_outbox_links_v1 l
            JOIN crm_telegram_outbox o ON o.id=l.draft_id WHERE l.order_id=? AND l.step=?""",
            (order_id,step)).fetchone()
        digest=_digest(message_text)
        if existing:
            if existing[1]!=digest:
                raise ValueError('existing draft differs')
            return existing[0]
        if status!='PENDING_APPROVAL':
            raise ValueError('delivery not pending')
        if step in ('CHANNEL_ACCESS','GROUP_ACCESS'):
            from crm_course_invites_v1 import _eligible
            invite=db.execute("SELECT invite_link,expires_at FROM crm_course_invites_v1 WHERE order_id=? AND step=?",(order_id,step)).fetchone()
            if not invite or datetime.fromisoformat(invite[1])<=now or not _eligible(db,order_id,step) or message_text!=invite[0]:
                raise PermissionError('valid registered invite required')
        elif step not in ('WELCOME_GIFT','LESSON_1'):
            raise ValueError('unknown step')
        mid=uuid4().hex
        stamp=now.isoformat()
        db.execute("""INSERT INTO crm_telegram_outbox
            (id,contact_id,destination_kind,chat_id,message_text,message_hash,status,created_by,created_at,updated_at)
            VALUES(?,?,'bot',?,?,?,'draft',?,?,?)""",
            (mid,contact,chat,message_text,digest,operator_id,stamp,stamp))
        db.execute('INSERT INTO crm_course_outbox_links_v1 VALUES(?,?,?)',(order_id,step,mid))
        db.execute("UPDATE crm_course_delivery_v1 SET status='OUTBOX_DRAFT' WHERE order_id=? AND step=?",(order_id,step))
        return mid
