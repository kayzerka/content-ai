"""Stop single-recipient postcourse runs using existing approval authority."""
from crm_course_delivery_v1 import delivery_transaction

def stop_run(db, order_id, *, reason, actor, approval_connect=None):
    if reason not in ('PURCHASED','DECLINED','OPT_OUT','REASSESS') or not actor or db.in_transaction:
        raise ValueError('verified reason, actor and independent transaction required')
    row=db.execute("""SELECT r.run_id,q.status FROM crm_course_postcourse_runs_v1 r
        JOIN crm_course_postcourse_v1 q ON q.order_id=r.order_id WHERE r.order_id=?""",(order_id,)).fetchone()
    if not row or not row[0]:
        raise ValueError('known run required')
    if row[1]=='STOPPED_'+reason:
        return row[1]
    if approval_connect is None:
        from crm_outbox_telegram_bridge_v1 import _run_db
        approval_connect=_run_db
    from crm_campaign_run_approval_v1 import get_run, decide
    with approval_connect() as approvals:
        run=get_run(approvals,row[0])
        if not run or len(run['snapshot']['audience'])!=1:
            raise ValueError('single recipient run required')
        state=run['status']
        if state=='pending':
            decide(approvals,row[0],actor,'rejected')
        elif state in ('approved','paused'):
            decide(approvals,row[0],actor,'revoked')
        elif state not in ('rejected','revoked'):
            raise ValueError('unknown approval state')
    with delivery_transaction(db):
        db.execute("UPDATE crm_course_postcourse_runs_v1 SET status=? WHERE order_id=?",('STOPPED_'+reason,order_id))
        db.execute("UPDATE crm_course_postcourse_v1 SET status=? WHERE order_id=?",('STOPPED_'+reason,order_id))
    return 'STOPPED_'+reason
