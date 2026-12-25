"""R3 delivery planning. Explicit approval; no network calls or automatic sends."""
from crm_course_enrollment_v1 import ensure_schema
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager
from uuid import uuid4

@contextmanager
def delivery_transaction(db):
    name = 'delivery_' + uuid4().hex
    db.execute('SAVEPOINT ' + name)
    try:
        yield
    except BaseException:
        db.execute('ROLLBACK TO ' + name)
        raise
    finally:
        db.execute('RELEASE ' + name)


def init_delivery(db):
    ensure_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_cohorts_v1 (
        id TEXT PRIMARY KEY, course_key TEXT NOT NULL, channel_id TEXT NOT NULL,
        group_id TEXT, starts_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_delivery_v1 (
        order_id TEXT NOT NULL REFERENCES crm_course_enrollments_v1(order_id),
        step TEXT NOT NULL, chat_id TEXT NOT NULL, target_id TEXT,
        due_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
        PRIMARY KEY(order_id,step))""")

def plan_delivery(db, order_id, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('timezone required')
    with delivery_transaction(db):
        init_delivery(db)
        row=db.execute("""SELECT contact_id,course_key,mode,cohort_id
            FROM crm_course_enrollments_v1 WHERE order_id=?""",(order_id,)).fetchone()
        if not row:
            raise ValueError('no paid enrollment')
        contact,course,mode,cohort=row
        binding=db.execute("""SELECT chat_id FROM crm_telegram_bindings
            WHERE contact_id=? AND destination_kind='bot'
            AND business_connection_id='' AND confirmed_by<>'' AND evidence<>''""",(contact,)).fetchone()
        if not binding:
            raise PermissionError('verified bot binding required')
        chat=str(binding[0])
        if not chat.isdigit() or int(chat)<=0:
            raise ValueError('private bot chat required')
        steps=[('WELCOME_GIFT',None,now)]
        if mode=='INDIVIDUAL':
            from crm_launch_schedule_v1 import next_lesson
            steps.append(('LESSON_1',None,next_lesson(db,order_id,now)))
        elif mode=='COHORT':
            target=db.execute("""SELECT channel_id,group_id,starts_at FROM crm_course_cohorts_v1
                WHERE id=? AND course_key=? AND active=1""",(cohort,course)).fetchone()
            if not target:
                raise ValueError('active matching cohort required')
            start=datetime.fromisoformat(target[2])
            if start.tzinfo is None:
                raise ValueError('cohort timezone required')
            steps.append(('CHANNEL_ACCESS',target[0],now))
            if target[1]:
                steps.append(('GROUP_ACCESS',target[1],now))
        else:
            raise ValueError('unknown mode')
        for step,target,due in steps:
            db.execute("""INSERT OR IGNORE INTO crm_course_delivery_v1
                (order_id,step,chat_id,target_id,due_at) VALUES(?,?,?,?,?)""",
                (order_id,step,chat,target,due.isoformat()))
        return [tuple(r) for r in db.execute("""SELECT step,chat_id,target_id,due_at,status
            FROM crm_course_delivery_v1 WHERE order_id=? ORDER BY due_at,step""",(order_id,))]


def try_plan_paid_order(db, order_id):
    """Missing binding or inactive cohort is a deferred delivery, not a payment failure."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_telegram_bindings'").fetchone():
        return False
    try:
        plan_delivery(db, order_id)
    except (PermissionError, ValueError):
        return False
    return True

def plan_contact_orders(db, contact_id):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_course_enrollments_v1'").fetchone():
        return 0
    orders=db.execute("SELECT order_id FROM crm_course_enrollments_v1 WHERE contact_id=? AND status='PENDING_DELIVERY'",(contact_id,)).fetchall()
    return sum(try_plan_paid_order(db,row[0]) for row in orders)
