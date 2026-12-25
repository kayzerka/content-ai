"""Select existing CRM products by evidence and explicit catalog tier."""
import json
from crm_context_memory_v1 import recommend
from crm_course_delivery_v1 import delivery_transaction

def select_product(db, order):
    row=db.execute("SELECT contact_id,segment,status FROM crm_course_postcourse_v1 WHERE order_id=?",(order,)).fetchone()
    if not row or row[2]!='PENDING_PRODUCT_SELECTION':
        return None
    contact,segment,_=row
    from crm_launch_postcourse_policy_v1 import policy
    launch=policy(db,order)
    if launch is not None and segment=='LOW_TICKET': segment='NURTURE'
    chosen=None
    status='READY_FOR_FUNNEL'
    if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(contact,)).fetchone():
        status='BLOCKED_OPT_OUT'
        segment=None
    elif segment in ('LOW_TICKET','HIGH_TICKET'):
        candidates=recommend(db,contact,limit=1000)['recommendations']
        for p in candidates:
            if launch is not None and p['product_id']!=launch.get('mentoring',{}).get('product_id'): continue
            item=db.execute("SELECT tags_json,price_minor,currency FROM crm_products WHERE id=? AND active=1",(p['product_id'],)).fetchone()
            if not item or item[1] is None or item[1]<=0 or not item[2]:
                continue
            tags={str(t).casefold() for t in json.loads(item[0])}
            if segment.casefold() not in tags or {'low_ticket','high_ticket'}<=tags:
                continue
            if db.execute("SELECT 1 FROM crm_course_orders_v1 c JOIN crm_course_enrollments_v1 e ON e.order_id=c.order_id WHERE e.contact_id=? AND c.product_id=?",(contact,p['product_id'])).fetchone():
                continue
            chosen=p['product_id']
            break
        if not chosen:
            segment='NURTURE'
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_postcourse_selection_v1(
            order_id TEXT PRIMARY KEY, product_id TEXT, segment TEXT NOT NULL)""")
        if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(contact,)).fetchone():
            status='BLOCKED_OPT_OUT'
            segment=None
            chosen=None
        changed=db.execute("UPDATE crm_course_postcourse_v1 SET segment=?,status=? WHERE order_id=? AND status='PENDING_PRODUCT_SELECTION'",(segment,status,order)).rowcount
        if changed and status=='READY_FOR_FUNNEL':
            db.execute("INSERT INTO crm_course_postcourse_selection_v1 VALUES(?,?,?)",(order,chosen,segment))
    return status if changed else None

def tick_products(db):
    results=[]
    for (order,) in db.execute("SELECT order_id FROM crm_course_postcourse_v1 WHERE status='PENDING_PRODUCT_SELECTION' ORDER BY created_at LIMIT 10").fetchall():
        try:
            results.append((order,'POSTCOURSE_PRODUCT',select_product(db,order)))
        except Exception as exc:
            results.append((order,'POSTCOURSE_PRODUCT',type(exc).__name__))
    return results
