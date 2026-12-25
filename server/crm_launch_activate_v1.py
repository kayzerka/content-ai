"""Register a supported Telegram launch after local preflight."""
import json
from crm_launch_trigger_v1 import prepare,register_trigger,schema
from crm_launch_offer_v1 import messages
from crm_launch_schedule_v1 import pin
from crm_course_delivery_v1 import delivery_transaction

def activate(db,launch_id,revision,*,confirm=False):
    if confirm is not True: raise PermissionError('explicit confirmation required')
    if db.in_transaction: raise ValueError('independent transaction required')
    with delivery_transaction(db):
        schema(db)
        p=prepare(db,launch_id,revision)
        if p['channel']!='telegram': raise ValueError('only Telegram dispatch is supported')
        graph=json.loads(p['graph_json'])
        messages(graph)
        nodes=graph['nodes']
        chain=[]
        for kind in ('trigger','gift','sale','payment','course'):
            found=[n for n in nodes if n['kind']==kind]
            if len(found)!=1: raise ValueError('exactly one '+kind+' required')
            chain.append(found[0])
        edges={(e['from'],e['to']) for e in graph['edges']}
        if any((a['id'],b['id']) not in edges for a,b in zip(chain,chain[1:])):
            raise ValueError('connect trigger, gift, sale, payment and course in order')
        c=chain[-1]['config']
        product=chain[2]['config'].get('product_id')
        row=db.execute("""SELECT 1 FROM crm_products p JOIN crm_course_catalog_v1 c ON c.product_id=p.id
            WHERE p.id=? AND c.course_key=? AND p.active=1 AND p.price_minor>0 AND p.currency<>'' AND c.individual_enabled=1""",(product,c.get('course_key'))).fetchone()
        if not row: raise ValueError('active priced individual course required')
        # Validate schedule without persisting a synthetic order.
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(':memory:')) as scratch:
            pin(scratch,'preflight',c)
        from crm_launch_reporting_v1 import policy
        mode,feedback,_=policy(c)
        if mode in ('form','review') or feedback=='form':
            raise ValueError('Google reporting launch requires live integration verification')
        existing=db.execute("SELECT revision FROM crm_launch_trigger_v1 WHERE launch_id=?",(launch_id,)).fetchone()
        if existing:
            if existing[0]!=revision: raise ValueError('another revision already registered')
            return {'status':'REGISTERED','revision':revision,'outbound':False}
        if db.execute("SELECT 1 FROM crm_launch_trigger_v1 WHERE channel=? AND keyword=?",(p['channel'],p['keyword'])).fetchone():
            raise ValueError('trigger keyword already registered')
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES(?,?,?,?,?)",(launch_id,revision,p['channel'],p['keyword'],p['graph_json']))
    return {'status':'REGISTERED','revision':revision,'outbound':False}
