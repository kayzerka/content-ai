"""CRM Growth V1: deterministic, evidence-grounded plan preparation; NO outbound sends."""
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def init_growth(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS crm_growth_plans_v1 (
      id TEXT PRIMARY KEY, contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
      product_id TEXT REFERENCES crm_products(id), segment TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PENDING_APPROVAL','APPROVED','REJECTED','PAUSED')),
      rationale TEXT NOT NULL, evidence_json TEXT NOT NULL, steps_json TEXT NOT NULL,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS crm_growth_plans_contact_idx ON crm_growth_plans_v1(contact_id,created_at);
    CREATE TABLE IF NOT EXISTS crm_growth_audit_v1 (
      id TEXT PRIMARY KEY, plan_id TEXT NOT NULL REFERENCES crm_growth_plans_v1(id),
      event_type TEXT NOT NULL, detail_json TEXT NOT NULL, created_at TEXT NOT NULL
    );
    ''')


def contact_snapshot(db, contact_id):
    from crm_context_memory_v1 import context, init as init_context
    init_context(db)
    return context(db, contact_id)


def prepare(db, contact_id):
    snapshot = contact_snapshot(db, contact_id)
    contact = snapshot['contact']
    facts = snapshot['facts']
    purchases = snapshot['verified_purchases']
    recommendations = snapshot['previous_recommendations']
    if snapshot['marketing_opt_out']:
        raise ValueError('marketing_opt_out')
    products = [dict(r) for r in db.execute('SELECT id,name,description,audience,price_minor,currency FROM crm_products WHERE active=1 ORDER BY name')]
    if not products:
        raise ValueError('no_active_products')
    segment = contact['lifecycle']
    fact_text = ' '.join(f['value'] for f in facts if f['kind'] in ('interest','need','preference')).lower()
    scored = []
    for p in products:
        if p['audience'] not in (segment,'both'):
            continue
        tokens = [x.lower() for x in p['name'].split() if len(x)>2]
        score = sum(1 for t in tokens if t in fact_text)
        scored.append((score,p))
    scored.sort(key=lambda pair: (-pair[0],pair[1]['name']))
    product = scored[0][1] if scored and scored[0][0]>0 else None
    reason = ('Product matched verified CRM interest evidence' if product else 'Insufficient product-specific evidence; operator review required')
    steps = [
        {'kind':'REVIEW','text':'Operator reviews evidence and channel consent','status':'PENDING'},
        {'kind':'DRAFT','text':'Prepare one helpful, non-pushy message relevant to expressed needs','status':'BLOCKED'},
        {'kind':'FOLLOW_UP','text':'Only if permitted and appropriate, no sooner than 7 days','status':'BLOCKED'},
    ]
    evidence = {'fact_count':len(facts),'verified_purchase_count':len(purchases),
                'previous_recommendation_count':len(recommendations),
                'matched_interest':bool(product),'name_present':bool(contact['display_name'].strip()),
                'marketing_permission_verified':False}
    now=utcnow(); plan_id=uuid4().hex
    db.execute('''INSERT INTO crm_growth_plans_v1
      (id,contact_id,product_id,segment,status,rationale,evidence_json,steps_json,created_at,updated_at)
      VALUES(?,?,?,?,?,?,?,?,?,?)''',
      (plan_id,contact_id,product['id'] if product else None,segment,'DRAFT',reason,
       json.dumps(evidence),json.dumps(steps),now,now))
    db.execute('INSERT INTO crm_growth_audit_v1 VALUES(?,?,?,?,?)',
               (uuid4().hex,plan_id,'PREPARED',json.dumps({'auto_send':False}),now))
    return {'id':plan_id,'contact_id':contact_id,'product_id':product['id'] if product else None,
            'segment':segment,'status':'DRAFT','rationale':reason,'evidence':evidence,'steps':steps,'auto_send':False}


def get_plan(db,contact_id):
    row=db.execute('SELECT * FROM crm_growth_plans_v1 WHERE contact_id=? ORDER BY created_at DESC LIMIT 1',(contact_id,)).fetchone()
    if not row: return None
    d=dict(row)
    d['evidence']=json.loads(d.pop('evidence_json'))
    d['steps']=json.loads(d.pop('steps_json'))
    return d


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.post('/contacts/{contact_id}/growth/prepare',dependencies=[Depends(admin_auth)])
    def prepare_one(contact_id:str):
        db=db_connect()
        try:
            init_growth(db)
            try:
                with db:
                    result=prepare(db,contact_id)
                return result
            except ValueError as exc:
                raise HTTPException(409,str(exc))
        finally: db.close()

    @router.post('/growth/bulk/prepare',dependencies=[Depends(admin_auth)])
    def prepare_bulk(limit:int=20):
        if not 1<=limit<=100: raise HTTPException(422,'limit must be 1..100')
        db=db_connect()
        try:
            init_growth(db)
            ids=[r[0] for r in db.execute('SELECT id FROM crm_contacts ORDER BY updated_at DESC LIMIT ?', (limit,))]
            done=[]; skipped=[]
            for cid in ids:
                try:
                    with db: done.append(prepare(db,cid)['id'])
                except (ValueError,sqlite3.IntegrityError) as exc:
                    skipped.append({'contact_id':cid,'reason':str(exc)})
            return {'prepared_count':len(done),'skipped_count':len(skipped),'plan_ids':done,'skipped':skipped,'auto_send':False}
        finally: db.close()

    @router.get('/contacts/{contact_id}/growth/plan',dependencies=[Depends(admin_auth)])
    def read_plan(contact_id:str):
        db=db_connect()
        try:
            init_growth(db)
            plan=get_plan(db,contact_id)
            if plan is None: raise HTTPException(404,'plan not found')
            return plan
        finally: db.close()

    @router.get('/contacts/{contact_id}/growth/report',dependencies=[Depends(admin_auth)])
    def report(contact_id:str):
        db=db_connect()
        try:
            init_growth(db)
            plan=get_plan(db,contact_id)
            if plan is None: raise HTTPException(404,'plan not found')
            events=[dict(r) for r in db.execute('SELECT event_type,detail_json,created_at FROM crm_growth_audit_v1 WHERE plan_id=? ORDER BY created_at',(plan['id'],))]
            for e in events: e['detail']=json.loads(e.pop('detail_json'))
            return {'plan':plan,'events':events,'sent_count':0,'confirmed_sales_from_plan':0,
                    'report_note':'No sends or attributed sales implemented in V1'}
        finally: db.close()
    return router
