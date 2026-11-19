"""Growth V2: authenticated operator review, safe plan approval, and evidence reports.
No customer sends, no external AI calls, no Google writes.
"""
import json
from uuid import uuid4
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from crm_growth_v1 import init_growth, get_plan


def now():
    return datetime.now(timezone.utc).isoformat()


def init_v2(db):
    init_growth(db)
    db.execute('''CREATE TABLE IF NOT EXISTS crm_growth_approvals_v2 (
        id TEXT PRIMARY KEY, plan_id TEXT NOT NULL REFERENCES crm_growth_plans_v1(id),
        decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
        operator_id TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(plan_id)
    )''')


def transition(db, plan_id, decision, operator_id, reason=''):
    if decision not in ('APPROVE','REJECT'):
        raise ValueError('invalid_decision')
    if not operator_id.strip():
        raise ValueError('operator_id_required')
    row=db.execute('SELECT id,status FROM crm_growth_plans_v1 WHERE id=?',(plan_id,)).fetchone()
    if row is None: raise ValueError('plan_not_found')
    current=row['status']
    desired='APPROVED' if decision=='APPROVE' else 'REJECTED'
    if current==desired:
        return {'id':plan_id,'status':current,'idempotent':True,'customer_sends':0}
    if current not in ('DRAFT','PENDING_APPROVAL'):
        raise ValueError('invalid_plan_transition')
    timestamp=now()
    changed=db.execute('UPDATE crm_growth_plans_v1 SET status=?,updated_at=? WHERE id=? AND status=?',
                       (desired,timestamp,plan_id,current)).rowcount
    if changed!=1: raise ValueError('concurrent_transition')
    db.execute('INSERT INTO crm_growth_approvals_v2 VALUES(?,?,?,?,?,?)',
               (uuid4().hex,plan_id,decision,operator_id,reason,timestamp))
    db.execute('INSERT INTO crm_growth_audit_v1 VALUES(?,?,?,?,?)',
               (uuid4().hex,plan_id,desired,json.dumps({'operator_id':operator_id,'reason':reason},ensure_ascii=False),timestamp))
    return {'id':plan_id,'status':desired,'idempotent':False,'customer_sends':0}


def request_review(db,plan_id):
    row=db.execute('SELECT status FROM crm_growth_plans_v1 WHERE id=?',(plan_id,)).fetchone()
    if row is None: raise ValueError('plan_not_found')
    if row['status']=='PENDING_APPROVAL':
        return {'id':plan_id,'status':'PENDING_APPROVAL','idempotent':True,'customer_sends':0}
    if row['status']!='DRAFT': raise ValueError('invalid_plan_transition')
    timestamp=now()
    db.execute('UPDATE crm_growth_plans_v1 SET status=?,updated_at=? WHERE id=?',('PENDING_APPROVAL',timestamp,plan_id))
    db.execute('INSERT INTO crm_growth_audit_v1 VALUES(?,?,?,?,?)',
               (uuid4().hex,plan_id,'REVIEW_REQUESTED','{}',timestamp))
    return {'id':plan_id,'status':'PENDING_APPROVAL','idempotent':False,'customer_sends':0,
            'planner_bot_delivery':'NOT_CONFIGURED'}


def contact_report(db,contact_id):
    plan=get_plan(db,contact_id)
    if plan is None: return None
    events=[dict(x) for x in db.execute('SELECT event_type,detail_json,created_at FROM crm_growth_audit_v1 WHERE plan_id=? ORDER BY created_at,id',(plan['id'],))]
    for x in events: x['detail']=json.loads(x.pop('detail_json'))
    orders=[dict(x) for x in db.execute('''SELECT o.id,o.description,o.amount_minor,o.currency,
        EXISTS(SELECT 1 FROM crm_payments p WHERE p.order_id=o.id) AS payment_confirmed
        FROM crm_orders o WHERE o.contact_id=? ORDER BY o.created_at DESC LIMIT 30''',(contact_id,))]
    return {'plan':plan,'events':events,'orders':orders,'customer_sends_from_growth_v2':0,
            'sales_attributed_to_growth_v2':None,'note':'Orders are factual CRM records, not attributed to growth plan.'}

class Decision(BaseModel):
    operator_id:str=Field(min_length=1,max_length=100)
    reason:str=Field(default='',max_length=1000)


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.post('/growth/plans/{plan_id}/request-review',dependencies=[Depends(admin_auth)])
    def review(plan_id:str):
        db=db_connect()
        try:
            init_v2(db)
            try:
                with db: return request_review(db,plan_id)
            except ValueError as exc: raise HTTPException(409,str(exc))
        finally: db.close()
    @router.post('/growth/plans/{plan_id}/approve',dependencies=[Depends(admin_auth)])
    def approve(plan_id:str,item:Decision):
        db=db_connect()
        try:
            init_v2(db)
            try:
                with db: return transition(db,plan_id,'APPROVE',item.operator_id,item.reason)
            except ValueError as exc: raise HTTPException(409,str(exc))
        finally: db.close()
    @router.post('/growth/plans/{plan_id}/reject',dependencies=[Depends(admin_auth)])
    def reject(plan_id:str,item:Decision):
        db=db_connect()
        try:
            init_v2(db)
            try:
                with db: return transition(db,plan_id,'REJECT',item.operator_id,item.reason)
            except ValueError as exc: raise HTTPException(409,str(exc))
        finally: db.close()
    @router.get('/contacts/{contact_id}/growth/report-v2',dependencies=[Depends(admin_auth)])
    def report(contact_id:str):
        db=db_connect()
        try:
            init_v2(db)
            result=contact_report(db,contact_id)
            if result is None: raise HTTPException(404,'plan_not_found')
            return result
        finally: db.close()
    return router
