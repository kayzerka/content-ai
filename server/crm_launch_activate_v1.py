"""Register a supported Telegram launch after local preflight."""
import json
import sqlite3
from pathlib import Path
from contextlib import closing
from crm_launch_trigger_v1 import prepare,register_trigger,schema
from crm_launch_offer_v1 import messages
from crm_launch_schedule_v1 import pin
from crm_course_delivery_v1 import delivery_transaction

def verify_content(db,course,days,content_path):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_materials_v1'").fetchone():
        raise ValueError('configure course welcome material first')
    material=db.execute("SELECT message_text FROM crm_course_materials_v1 WHERE course_key=? AND step='WELCOME_GIFT'",(course,)).fetchone()
    if not material or not isinstance(material[0],str) or not material[0].strip() or len(material[0])>4096:
        raise ValueError('configure course welcome material first')
    try:
        with closing(sqlite3.connect(Path(content_path).resolve().as_uri()+'?mode=ro',uri=True)) as source:
            numbers=[r[0] for r in source.execute('SELECT DISTINCT lesson_no FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(course,))]
    except sqlite3.Error as exc:
        raise ValueError('course content database unavailable') from exc
    if numbers!=list(range(1,days+1)):
        raise ValueError(f'course requires contiguous lessons 1..{days}; found {numbers[:30]}')

def activate(db,launch_id,revision,*,confirm=False,content_path=None):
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
        with closing(sqlite3.connect(':memory:')) as scratch:
            pin(scratch,'preflight',c)
        verify_content(db,c['course_key'],int(c.get('days',10)),content_path if content_path is not None else Path(__file__).resolve().parent/'data'/'content.db')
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
