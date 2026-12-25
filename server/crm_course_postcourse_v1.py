"""Durable CRM post-course assessment queue; no outbound messaging."""
from crm_course_delivery_v1 import delivery_transaction

def enqueue_completed(db, now):
    if now.tzinfo is None:
        raise ValueError('timezone required')
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_postcourse_v1 (
            order_id TEXT PRIMARY KEY, contact_id TEXT NOT NULL,
            course_key TEXT NOT NULL, mode TEXT NOT NULL,
            delivery_completed_at TEXT NOT NULL, created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING_ASSESSMENT',
            segment TEXT CHECK(segment IN ('NURTURE','LOW_TICKET','HIGH_TICKET')),
            engagement_status TEXT NOT NULL DEFAULT 'UNKNOWN')""")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_course_completion_v1'").fetchone():
            return 0
        from crm_course_report_gate_v1 import ready
        eligible=[r[0] for r in db.execute("SELECT order_id FROM crm_course_completion_v1 WHERE status='PENDING'").fetchall() if ready(db,r[0])]
        count=0
        for order in eligible:
            count+=db.execute("""INSERT OR IGNORE INTO crm_course_postcourse_v1
            (order_id,contact_id,course_key,mode,delivery_completed_at,created_at)
            SELECT c.order_id,e.contact_id,e.course_key,e.mode,c.completed_at,?
            FROM crm_course_completion_v1 c JOIN crm_course_enrollments_v1 e
            ON e.order_id=c.order_id AND e.course_key=c.course_key
            WHERE e.status='COMPLETED' AND c.status='PENDING' AND c.order_id=?""",(now.isoformat(),order)).rowcount
        db.execute("""UPDATE crm_course_completion_v1 SET status='QUEUED'
            WHERE status='PENDING' AND EXISTS (
            SELECT 1 FROM crm_course_postcourse_v1 q
            WHERE q.order_id=crm_course_completion_v1.order_id)""")
        return count
