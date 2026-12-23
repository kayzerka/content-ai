"""Fail-closed cohort join-request authorization; no network side effects."""
from datetime import datetime, timezone
from crm_course_delivery_v1 import delivery_transaction

def register_invite(db, *, order_id, step, invite_link, expires_at):
    if step not in ('CHANNEL_ACCESS','GROUP_ACCESS') or not invite_link.startswith('https://t.me/+'):
        raise ValueError('invalid invite')
    if expires_at.tzinfo is None or expires_at<=datetime.now(timezone.utc):
        raise ValueError('invalid expiration')
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_invites_v1 (
            order_id TEXT NOT NULL, step TEXT NOT NULL, invite_link TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL, PRIMARY KEY(order_id,step))""")
        if not _eligible(db,order_id,step):
            raise PermissionError('cohort access not eligible')
        db.execute('INSERT INTO crm_course_invites_v1 VALUES(?,?,?,?)',
                   (order_id,step,invite_link,expires_at.isoformat()))

def _eligible(db, order_id, step):
    return db.execute("""SELECT d.chat_id,d.target_id FROM crm_course_delivery_v1 d
        JOIN crm_course_enrollments_v1 e ON e.order_id=d.order_id
        JOIN crm_course_cohorts_v1 c ON c.id=e.cohort_id AND c.course_key=e.course_key
        JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id AND b.chat_id=d.chat_id
        WHERE d.order_id=? AND d.step=? AND e.mode='COHORT' AND c.active=1
        AND b.destination_kind='bot' AND b.business_connection_id=''
        AND b.confirmed_by<>'' AND b.evidence<>''
        AND d.target_id=CASE d.step WHEN 'CHANNEL_ACCESS' THEN c.channel_id WHEN 'GROUP_ACCESS' THEN c.group_id END
        """,(order_id,step)).fetchone()

def authorize_join(db, request, now=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('timezone required')
    link=(request.get('invite_link') or {})
    if link.get('creates_join_request') is not True or link.get('is_revoked'):
        return False
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_course_invites_v1'").fetchone():
        return False
    row=db.execute('SELECT order_id,step,expires_at FROM crm_course_invites_v1 WHERE invite_link=?',
                   (link.get('invite_link'),)).fetchone()
    if not row or datetime.fromisoformat(row[2])<=now:
        return False
    eligible=_eligible(db,row[0],row[1])
    return bool(eligible and str(eligible[0])==str((request.get('from') or {}).get('id'))
                and str(eligible[1])==str((request.get('chat') or {}).get('id')))
