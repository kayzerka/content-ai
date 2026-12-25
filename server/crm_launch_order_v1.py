"""Bind a launch lead to the existing payment-gated course order."""
import json
from crm_course_delivery_v1 import delivery_transaction
from crm_course_enrollment_v1 import create_course_order

def ensure_order(db,launch,contact):
    if db.in_transaction: raise ValueError('independent transaction required')
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_orders_v1(
            launch_id TEXT NOT NULL,contact_id TEXT NOT NULL,order_id TEXT NOT NULL UNIQUE,
            PRIMARY KEY(launch_id,contact_id))""")
        db.execute("UPDATE crm_launch_lead_v1 SET status=status WHERE launch_id=? AND contact_id=?",(launch,contact))
        existing=db.execute("SELECT order_id FROM crm_launch_orders_v1 WHERE launch_id=? AND contact_id=?",(launch,contact)).fetchone()
        if existing: return existing[0]
        row=db.execute("""SELECT t.graph_json FROM crm_launch_lead_v1 l JOIN crm_launch_trigger_v1 t
            ON t.launch_id=l.launch_id AND t.revision=l.revision
            WHERE l.launch_id=? AND l.contact_id=? AND l.status='AWAITING_PAYMENT'""",(launch,contact)).fetchone()
        if not row: raise ValueError('offer not confirmed')
        nodes=json.loads(row[0])['nodes']
        def config(kind):
            found=[n.get('config',{}) for n in nodes if n['kind']==kind]
            if len(found)!=1: raise ValueError('exactly one '+kind+' required')
            return found[0]
        product=config('sale').get('product_id')
        course=config('course').get('course_key')
        item=db.execute("""SELECT p.name,p.price_minor,p.currency FROM crm_products p
            JOIN crm_course_catalog_v1 c ON c.product_id=p.id
            WHERE p.id=? AND c.course_key=? AND p.active=1 AND c.individual_enabled=1""",(product,course)).fetchone()
        if not item or not item[1] or item[1]<=0 or not item[2]: raise ValueError('active priced individual course required')
        order=create_course_order(db,contact_id=contact,description=item[0],amount_minor=item[1],currency=item[2],product_id=product,mode='INDIVIDUAL')
        from crm_launch_schedule_v1 import pin
        pin(db,order,config("course"))
        from crm_launch_reporting_v1 import pin as pin_reporting
        pin_reporting(db,order,config("course"))
        db.execute("INSERT INTO crm_launch_orders_v1 VALUES(?,?,?)",(launch,contact,order))
        return order

def tick_orders(db):
    import os
    if os.getenv('CRM_LAUNCH_ORDER_ENABLED')!='1': return []
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_lead_v1'").fetchone(): return []
    results=[]
    for launch,contact in db.execute("SELECT launch_id,contact_id FROM crm_launch_lead_v1 WHERE status='AWAITING_PAYMENT' ORDER BY rowid").fetchall():
        try:
            order=ensure_order(db,launch,contact)
            if db.execute("SELECT 1 FROM crm_course_enrollments_v1 WHERE order_id=?",(order,)).fetchone():
                with db: db.execute("UPDATE crm_launch_lead_v1 SET status='ENROLLED' WHERE launch_id=? AND contact_id=?",(launch,contact))
            results.append((launch,contact,order))
        except Exception as exc:
            results.append((launch,contact,type(exc).__name__))
    return results
