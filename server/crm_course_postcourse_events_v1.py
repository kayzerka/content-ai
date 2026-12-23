"""Reconcile durable CRM opt-outs and fully paid matching course purchases."""
from crm_course_postcourse_reactions_v1 import stop_run

def tick_reactions(db, *, stop=stop_run):
    if db.in_transaction:
        raise ValueError('independent transaction required')
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required={'crm_course_postcourse_runs_v1','crm_course_postcourse_v1','crm_course_postcourse_selection_v1','crm_memory_facts'}
    if not required<=tables:
        return []
    rows=db.execute("""SELECT q.order_id,q.contact_id,s.product_id,q.delivery_completed_at
        FROM crm_course_postcourse_v1 q JOIN crm_course_postcourse_runs_v1 r ON r.order_id=q.order_id
        JOIN crm_course_postcourse_selection_v1 s ON s.order_id=q.order_id
        WHERE r.status='STAGED' AND q.status='FUNNEL_STAGED'""").fetchall()
    results=[]
    for order,contact,product,completed in rows:
        try:
            reason=None
            if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(contact,)).fetchone():
                reason='OPT_OUT'
            elif product and {'crm_course_orders_v1','crm_orders','crm_payments'}<=tables:
                if db.execute("""SELECT 1 FROM crm_course_orders_v1 c JOIN crm_orders o ON o.id=c.order_id
                    JOIN crm_payments p ON p.order_id=o.id AND p.currency=o.currency
                    WHERE o.contact_id=? AND c.product_id=? AND o.id<>?
                    GROUP BY o.id HAVING SUM(p.amount_minor)>=o.amount_minor
                    AND MAX(julianday(p.confirmed_at))>=julianday(?) AND o.amount_minor>0""",
                    (contact,product,order,completed)).fetchone():
                    reason='PURCHASED'
            if reason:
                results.append((order,'POSTCOURSE_REACTION',stop(db,order,reason=reason,actor='course-worker')))
        except Exception as exc:
            results.append((order,'POSTCOURSE_REACTION',type(exc).__name__))
    return results
