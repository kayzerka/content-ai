"""Create cohort join-request links using an injected Telegram API adapter."""
from datetime import datetime, timezone, timedelta
from crm_course_invites_v1 import _eligible, register_invite
from crm_course_outbox_v1 import stage_message

def prepare_invite(db, *, order_id, step, api, now=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or db.in_transaction:
        raise ValueError('independent transaction and timezone required')
    if step not in ('CHANNEL_ACCESS','GROUP_ACCESS'):
        raise ValueError('invalid access step')
    eligible=_eligible(db,order_id,step)
    if not eligible:
        raise PermissionError('cohort access not eligible')
    row=db.execute("SELECT status,due_at FROM crm_course_delivery_v1 WHERE order_id=? AND step=?",(order_id,step)).fetchone()
    if datetime.fromisoformat(row[1])>now:
        raise ValueError('access not due')
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_invite_attempts_v1 (
            order_id TEXT NOT NULL, step TEXT NOT NULL, PRIMARY KEY(order_id,step))""")
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_invites_v1 (
            order_id TEXT NOT NULL, step TEXT NOT NULL, invite_link TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL, PRIMARY KEY(order_id,step))""")
    existing=db.execute("SELECT invite_link FROM crm_course_invites_v1 WHERE order_id=? AND step=?",(order_id,step)).fetchone()
    if existing:
        return stage_message(db,order_id=order_id,step=step,message_text=existing[0],operator_id='course-worker',now=now)
    if row[0]!='PENDING_APPROVAL':
        raise ValueError('access not pending')
    with db:
        claimed=db.execute("INSERT OR IGNORE INTO crm_course_invite_attempts_v1 VALUES(?,?)",(order_id,step)).rowcount
    if not claimed:
        raise RuntimeError('invite attempt requires reconciliation')
    expires=now+timedelta(days=2)
    result=api('createChatInviteLink',{'chat_id':eligible[1],'creates_join_request':True,'expire_date':int(expires.timestamp())})
    if result.get('creates_join_request') is not True or result.get('is_revoked') or result.get('expire_date')!=int(expires.timestamp()):
        raise RuntimeError('unexpected Telegram invite response')
    register_invite(db,order_id=order_id,step=step,invite_link=result['invite_link'],expires_at=expires)
    return stage_message(db,order_id=order_id,step=step,message_text=result['invite_link'],operator_id='course-worker',now=now)
