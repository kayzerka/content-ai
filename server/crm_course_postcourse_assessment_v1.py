"""Evidence-gated post-course assessment using existing CRM context."""
from crm_course_delivery_v1 import delivery_transaction
from crm_context_memory_v1 import context

def assess(db, order_id, *, classifier):
    if db.in_transaction:
        raise ValueError('independent transaction required')
    row=db.execute("SELECT contact_id,course_key,mode,engagement_status,status FROM crm_course_postcourse_v1 WHERE order_id=?",(order_id,)).fetchone()
    if not row or row[4]!='PENDING_ASSESSMENT':
        return None
    from crm_course_report_gate_v1 import ready,launch_order
    if not ready(db,order_id): return 'WAITING_FEEDBACK'
    c=context(db,row[0])
    opted_out=db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out' LIMIT 1",(row[0],)).fetchone()
    if opted_out:
        segment=None
        status='BLOCKED_OPT_OUT'
    else:
        evidence=[f for f in c['facts'] if f['kind'] in ('interest','need','preference','objection')]
        segment='NURTURE'
        from crm_course_report_ai_consent_v1 import reports
        report_data=reports(db,order_id)
        if evidence or report_data:
            result=classifier({'course_key':row[1],'mode':row[2],'engagement_status':row[3],
                'facts':evidence,'reports':report_data,'previous_recommendations':c['previous_recommendations']})
            if result not in ('NURTURE','LOW_TICKET','HIGH_TICKET'):
                raise ValueError('invalid classifier segment')
            segment='NURTURE' if result=='LOW_TICKET' and launch_order(db,order_id) else result
        status='PENDING_PRODUCT_SELECTION'
    with delivery_transaction(db):
        if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out' LIMIT 1",(row[0],)).fetchone():
            segment=None
            status='BLOCKED_OPT_OUT'
        changed=db.execute("UPDATE crm_course_postcourse_v1 SET segment=?,status=? WHERE order_id=? AND status='PENDING_ASSESSMENT'",(segment,status,order_id)).rowcount
    return status if changed else None
