"""Reopen assessment only after a verified operator stops the previous run."""
from crm_course_delivery_v1 import delivery_transaction
from datetime import datetime, timezone

def reopen_assessment(db, order_id, *, actor, evidence_ref):
    if not actor or not evidence_ref or db.in_transaction:
        raise ValueError('operator, evidence and independent transaction required')
    with delivery_transaction(db):
        row=db.execute("""SELECT q.contact_id,q.status,r.run_id,r.campaign_id,r.status,s.segment,s.product_id
            FROM crm_course_postcourse_v1 q JOIN crm_course_postcourse_runs_v1 r ON r.order_id=q.order_id
            JOIN crm_course_postcourse_selection_v1 s ON s.order_id=q.order_id WHERE q.order_id=?""",(order_id,)).fetchone()
        if not row or row[1]!='STOPPED_REASSESS' or row[4]!='STOPPED_REASSESS' or not row[2]:
            raise ValueError('previous run must be stopped for reassessment')
        if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(row[0],)).fetchone():
            raise PermissionError('opted out')
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_postcourse_history_v1(
            run_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, campaign_id TEXT NOT NULL,
            segment TEXT NOT NULL, product_id TEXT, actor TEXT NOT NULL,
            evidence_ref TEXT NOT NULL, archived_at TEXT NOT NULL)""")
        db.execute("INSERT INTO crm_course_postcourse_history_v1 VALUES(?,?,?,?,?,?,?,?)",
            (row[2],order_id,row[3],row[5],row[6],actor,evidence_ref,datetime.now(timezone.utc).isoformat()))
        db.execute("DELETE FROM crm_course_postcourse_runs_v1 WHERE order_id=?",(order_id,))
        db.execute("DELETE FROM crm_course_postcourse_selection_v1 WHERE order_id=?",(order_id,))
        db.execute("UPDATE crm_course_postcourse_v1 SET status='PENDING_ASSESSMENT',segment=NULL WHERE order_id=?",(order_id,))
    return 'PENDING_ASSESSMENT'
