"""Order-scoped feedback gate; generic course behavior is unchanged."""
def launch_order(db,order):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_orders_v1'").fetchone() and db.execute("SELECT 1 FROM crm_launch_orders_v1 WHERE order_id=?",(order,)).fetchone())

def ready(db,order):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_reporting_v1'").fetchone(): return True
    row=db.execute("SELECT feedback_mode FROM crm_launch_reporting_v1 WHERE order_id=?",(order,)).fetchone()
    if not row or row[0]!='form': return True
    from crm_course_report_sync_v1 import received
    return received(db,order,0)
