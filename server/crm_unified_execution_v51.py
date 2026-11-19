"""V5.1 operator-only execution ledger. No outbound transport or sales attribution."""
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

ALLOWED = {'REVIEW_EVIDENCE','PREPARE_MESSAGE_DRAFT','RECORD_OPERATOR_FOLLOWUP'}
def now(): return datetime.now(timezone.utc).isoformat()
def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_unified_actions_v51 (
      id TEXT PRIMARY KEY, plan_id TEXT NOT NULL REFERENCES crm_growth_plans_v1(id),
      contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
      action_type TEXT NOT NULL, idempotency_key TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('PENDING_APPROVAL','APPROVED','EXECUTED','BLOCKED')),
      operator_id TEXT NOT NULL, detail_json TEXT NOT NULL,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      UNIQUE(plan_id,idempotency_key))""")
    db.execute("""CREATE TABLE IF NOT EXISTS crm_unified_action_events_v51 (
      id TEXT PRIMARY KEY, action_id TEXT NOT NULL REFERENCES crm_unified_actions_v51(id),
      event_type TEXT NOT NULL, operator_id TEXT NOT NULL,
      detail_json TEXT NOT NULL, created_at TEXT NOT NULL)""")

def event(db,action_id,event_type,operator_id,detail):
    db.execute('INSERT INTO crm_unified_action_events_v51 VALUES(?,?,?,?,?,?)',
      (uuid4().hex,action_id,event_type,operator_id,json.dumps(detail,ensure_ascii=False),now()))

def create(db,plan_id,action_type,key,operator_id):
    if action_type not in ALLOWED: raise ValueError('unsupported_action_type')
    if not key.strip() or len(key)>120: raise ValueError('invalid_idempotency_key')
    if not operator_id.strip(): raise ValueError('operator_required')
    plan=db.execute('SELECT id,contact_id,status FROM crm_growth_plans_v1 WHERE id=?',(plan_id,)).fetchone()
    if plan is None: raise ValueError('plan_not_found')
    existing=db.execute('SELECT * FROM crm_unified_actions_v51 WHERE plan_id=? AND idempotency_key=?',(plan_id,key)).fetchone()
    if existing:
        if existing['action_type']!=action_type: raise ValueError('idempotency_key_conflict')
        return dict(existing)|{'idempotent':True,'customer_sends':0}
    if plan['status'] not in ('APPROVED',): raise ValueError('plan_not_approved')
    aid=uuid4().hex;t=now()
    db.execute('INSERT INTO crm_unified_actions_v51 VALUES(?,?,?,?,?,?,?,?,?,?)',
      (aid,plan_id,plan['contact_id'],action_type,key,'PENDING_APPROVAL',operator_id,'{}',t,t))
    event(db,aid,'CREATED',operator_id,{'no_outbound':True})
    return {'id':aid,'plan_id':plan_id,'contact_id':plan['contact_id'],'action_type':action_type,'status':'PENDING_APPROVAL','idempotent':False,'customer_sends':0}

def transition(db,action_id,decision,operator_id):
    if decision not in ('APPROVE','BLOCK','EXECUTE'): raise ValueError('invalid_decision')
    if not operator_id.strip(): raise ValueError('operator_required')
    row=db.execute('SELECT a.*,p.status AS plan_status FROM crm_unified_actions_v51 a JOIN crm_growth_plans_v1 p ON p.id=a.plan_id WHERE a.id=?',(action_id,)).fetchone()
    if not row: raise ValueError('action_not_found')
    old=row['status']
    target={'APPROVE':'APPROVED','BLOCK':'BLOCKED','EXECUTE':'EXECUTED'}[decision]
    if old==target: return {'id':action_id,'status':target,'idempotent':True,'customer_sends':0}
    if decision=='APPROVE' and old!='PENDING_APPROVAL': raise ValueError('invalid_transition')
    if decision=='EXECUTE' and old!='APPROVED': raise ValueError('invalid_transition')
    if decision=='BLOCK' and old not in ('PENDING_APPROVAL','APPROVED'): raise ValueError('invalid_transition')
    if row['plan_status']!='APPROVED' and decision!='BLOCK': raise ValueError('plan_not_approved')
    if decision=='EXECUTE':
        if row['action_type'] not in ALLOWED: raise ValueError('external_execution_not_supported')
        # Execution is an internal operator attestation only, never an outbound call.
    changed=db.execute('UPDATE crm_unified_actions_v51 SET status=?,updated_at=? WHERE id=? AND status=?',(target,now(),action_id,old)).rowcount
    if changed!=1: raise ValueError('concurrent_transition')
    event(db,action_id,decision,operator_id,{'internal_record_only':True,'customer_sends':0})
    return {'id':action_id,'status':target,'idempotent':False,'customer_sends':0,'execution_kind':'INTERNAL_RECORD_ONLY'}

class NewAction(BaseModel):
    action_type:str
    idempotency_key:str=Field(min_length=1,max_length=120)
    operator_id:str=Field(min_length=1,max_length=100)
class Decision(BaseModel):
    operator_id:str=Field(min_length=1,max_length=100)

def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.post('/unified/plans/{plan_id}/actions',dependencies=[Depends(admin_auth)])
    def new_action(plan_id:str,item:NewAction):
        db=db_connect()
        try:
            with db:
                db.execute('BEGIN IMMEDIATE');init(db)
                try:return create(db,plan_id,item.action_type,item.idempotency_key,item.operator_id)
                except ValueError as exc:raise HTTPException(409,str(exc))
        finally:db.close()
    @router.post('/unified/actions/{action_id}/{decision}',dependencies=[Depends(admin_auth)])
    def decide(action_id:str,decision:str,item:Decision):
        db=db_connect()
        try:
            with db:
                db.execute('BEGIN IMMEDIATE');init(db)
                try:return transition(db,action_id,decision.upper(),item.operator_id)
                except ValueError as exc:raise HTTPException(409,str(exc))
        finally:db.close()
    @router.get('/unified/plans/{plan_id}/actions',dependencies=[Depends(admin_auth)])
    def list_actions(plan_id:str):
        db=db_connect()
        try:
            init(db)
            rows=[dict(r) for r in db.execute('SELECT * FROM crm_unified_actions_v51 WHERE plan_id=? ORDER BY created_at,id',(plan_id,))]
            return {'plan_id':plan_id,'actions':rows,'customer_sends':0}
        finally:db.close()
    @router.get('/unified/actions/{action_id}/events',dependencies=[Depends(admin_auth)])
    def history(action_id:str):
        db=db_connect()
        try:
            init(db)
            if not db.execute('SELECT 1 FROM crm_unified_actions_v51 WHERE id=?',(action_id,)).fetchone():raise HTTPException(404,'action_not_found')
            return {'action_id':action_id,'events':[dict(r) for r in db.execute('SELECT * FROM crm_unified_action_events_v51 WHERE action_id=? ORDER BY created_at,id',(action_id,))]}
        finally:db.close()
    return router
