"""One-time Instagram-to-Telegram identity handoff; no payment or send authority."""
import hashlib
import secrets
import re
import os
from datetime import datetime, timezone, timedelta

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_handoff_v1(
        digest TEXT PRIMARY KEY, contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
        expires_at TEXT NOT NULL, redeemed_chat TEXT, redeemed_event TEXT)""")

def issue(db,contact_id,*,confirm=False,launch_id=None):
    if confirm is not True: raise PermissionError('explicit handoff confirmation required')
    if db.in_transaction: raise ValueError('independent transaction required')
    token=secrets.token_urlsafe(24)
    with db:
        db.execute('BEGIN IMMEDIATE')
        schema(db)
        if not db.execute("SELECT 1 FROM crm_identities WHERE contact_id=? AND platform='instagram'",(contact_id,)).fetchone():
            raise ValueError('Instagram identity required')
        db.execute("INSERT INTO crm_launch_handoff_v1 VALUES(?,?,?,NULL,NULL)",(hashlib.sha256(token.encode()).hexdigest(),contact_id,(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()))
        if launch_id is not None:
            from crm_launch_trigger_v1 import schema as launch_schema,intake_schema
            launch_schema(db)
            intake_schema(db)
            row=db.execute("SELECT revision FROM crm_launch_trigger_v1 WHERE launch_id=? AND channel='telegram' AND launch_id NOT IN (SELECT launch_id FROM crm_launch_intake_pause_v1)",(launch_id,)).fetchone()
            if not row: raise ValueError('active Telegram launch required')
            db.execute("CREATE TABLE IF NOT EXISTS crm_launch_handoff_scope_v1(digest TEXT PRIMARY KEY,launch_id TEXT NOT NULL,revision INTEGER NOT NULL)")
            db.execute("INSERT INTO crm_launch_handoff_scope_v1 VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),launch_id,row[0]))
    return 'crm_'+token

def issue_link(db,contact_id,*,confirm=False,launch_id=None):
    """Build a recipient-specific URL before staging an approved message."""
    username=os.getenv('CLIENT_TELEGRAM_BOT_USERNAME','').strip().lstrip('@')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',username) or not username.lower().endswith('bot'):
        raise ValueError('configured client Telegram bot username required')
    kwargs={'confirm':confirm}
    if launch_id is not None: kwargs['launch_id']=launch_id
    return 'https://t.me/'+username+'?start='+issue(db,contact_id,**kwargs)

def redeem(db,payload,chat,event_id,*,verified=False):
    if verified is not True: raise PermissionError('verified private update required')
    chat=str(chat)
    if not re.fullmatch(r'crm_[A-Za-z0-9_-]{32}',payload) or not chat.isdigit() or int(chat)<=0: return 'INVALID'
    if db.in_transaction: raise ValueError('independent transaction required')
    with db:
        db.execute('BEGIN IMMEDIATE')
        schema(db)
        digest=hashlib.sha256(payload[4:].encode()).hexdigest()
        row=db.execute('SELECT contact_id,expires_at,redeemed_chat FROM crm_launch_handoff_v1 WHERE digest=?',(digest,)).fetchone()
        if not row: return 'INVALID'
        contact,expires,used=row
        if used:
            if used!=chat: return 'INVALID'
            from crm_course_delivery_v1 import plan_contact_orders
            plan_contact_orders(db,contact)
            return 'DUPLICATE'
        if datetime.fromisoformat(expires)<=datetime.now(timezone.utc): return 'EXPIRED'
        if not db.execute("SELECT 1 FROM crm_identities WHERE contact_id=? AND platform='instagram'",(contact,)).fetchone(): return 'INVALID'
        if db.execute("SELECT 1 FROM crm_deleted_identity_blocks WHERE platform IN ('telegram','telegram_bot') AND external_id=?",(chat,)).fetchone(): return 'CONFLICT'
        if db.execute("SELECT 1 FROM crm_identities WHERE platform IN ('telegram','telegram_bot') AND ((external_id=? AND contact_id<>?) OR (contact_id=? AND external_id<>?))",(chat,contact,contact,chat)).fetchone(): return 'CONFLICT'
        if db.execute("SELECT 1 FROM crm_telegram_bindings WHERE destination_kind='bot' AND business_connection_id='' AND ((chat_id=? AND contact_id<>?) OR (contact_id=? AND chat_id<>?))",(chat,contact,contact,chat)).fetchone(): return 'CONFLICT'
        db.execute("INSERT OR IGNORE INTO crm_identities VALUES('telegram_bot',?,?)",(chat,contact))
        db.execute("""INSERT OR IGNORE INTO crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence,confirmed_at)
            VALUES(?,'bot',?,'','verified-private-bot-update',?,?)""",(contact,chat,'telegram update '+str(event_id),datetime.now(timezone.utc).isoformat()))
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_handoff_scope_v1'").fetchone():
            scope=db.execute("SELECT launch_id,revision FROM crm_launch_handoff_scope_v1 WHERE digest=?",(digest,)).fetchone()
            if scope:
                active=db.execute("SELECT 1 FROM crm_launch_trigger_v1 WHERE launch_id=? AND revision=? AND channel='telegram' AND launch_id NOT IN (SELECT launch_id FROM crm_launch_intake_pause_v1)",tuple(scope)).fetchone()
                if active:
                    db.execute("INSERT OR IGNORE INTO crm_launch_lead_v1 VALUES(?,?,?,'telegram',?,'GIFT_PENDING')",(scope[0],scope[1],contact,str(event_id)))
        db.execute('UPDATE crm_launch_handoff_v1 SET redeemed_chat=?,redeemed_event=? WHERE digest=?',(chat,str(event_id),digest))
    from crm_course_delivery_v1 import plan_contact_orders
    with db: plan_contact_orders(db,contact)
    return 'LINKED'
