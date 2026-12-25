"""Resolve the launch revision associated with an order; never use a mutable draft."""
import json

def policy(db,order):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_orders_v1'").fetchone(): return None
    link=db.execute("SELECT launch_id,contact_id FROM crm_launch_orders_v1 WHERE order_id=?",(order,)).fetchone()
    if not link: return None
    row=db.execute("""SELECT t.graph_json FROM crm_launch_lead_v1 l JOIN crm_launch_trigger_v1 t
        ON t.launch_id=l.launch_id AND t.revision=l.revision
        WHERE l.launch_id=? AND l.contact_id=?""",tuple(link)).fetchone()
    if not row: return {}
    nodes=json.loads(row[0])['nodes']
    result={}
    for kind in ('mentoring','nurture'):
        found=[n.get('config',{}) for n in nodes if n['kind']==kind]
        if len(found)==1: result[kind]=found[0]
    return result
