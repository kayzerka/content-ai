"""Paid individual delivery authorization; legacy allowlist remains supported."""
from crm_launch_send_policy_v1 import permitted

def allowed_order(db,order,chat,allowed):
    if not str(chat).isdigit() or int(chat)<=0: return False
    row=db.execute("""SELECT e.contact_id FROM crm_course_enrollments_v1 e
        JOIN crm_orders p ON p.id=e.order_id AND p.contact_id=e.contact_id
        JOIN crm_telegram_bindings b ON b.contact_id=e.contact_id
        WHERE e.order_id=? AND e.status IN ('PENDING_DELIVERY','COMPLETED')
        AND b.chat_id=? AND b.destination_kind='bot' AND b.business_connection_id=''
        AND b.confirmed_by<>'' AND b.evidence<>'' AND p.amount_minor>0
        AND (SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments WHERE order_id=p.id AND currency=p.currency)>=p.amount_minor""",(order,str(chat))).fetchone()
    if not row: return False
    if str(chat) in allowed: return True
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_orders_v1'").fetchone(): return False
    link=db.execute("SELECT launch_id FROM crm_launch_orders_v1 WHERE order_id=? AND contact_id=?",(order,row[0])).fetchone()
    return bool(link and permitted(db,link[0],row[0],chat))
