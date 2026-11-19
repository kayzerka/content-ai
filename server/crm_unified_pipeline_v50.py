"""Operator-controlled bridge from V4.9 worklist to existing Growth V1 preparation.
Never sends messages; approval and execution remain separate.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from crm_unified_worklist_v49 import build_worklist
from crm_growth_v1 import init_growth, prepare


def inspect_candidate(db, contact_id):
    if not contact_id or len(contact_id) > 200:
        raise ValueError('invalid_contact_id')
    row = db.execute('SELECT id,display_name,lifecycle FROM crm_contacts WHERE id=?',(contact_id,)).fetchone()
    if row is None:
        raise ValueError('contact_not_found')
    facts = [dict(r) for r in db.execute("SELECT kind,value FROM crm_memory_facts WHERE contact_id=?",(contact_id,))] if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_memory_facts'").fetchone() else []
    opted_out = any(f['kind']=='opt_out' for f in facts)
    interests = any(f['kind'] in ('interest','need','preference') and (f['value'] or '').strip() for f in facts)
    existing = db.execute('SELECT id,status FROM crm_growth_plans_v1 WHERE contact_id=? ORDER BY created_at DESC,id DESC LIMIT 1',(contact_id,)).fetchone() if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_growth_plans_v1'").fetchone() else None
    reasons=[]
    if opted_out: reasons.append('MARKETING_OPT_OUT')
    if not (row['display_name'] or '').strip(): reasons.append('NAME_MISSING')
    if not interests: reasons.append('INTEREST_EVIDENCE_MISSING')
    if existing: reasons.append('EXISTING_GROWTH_PLAN')
    return {'contact_id':contact_id,'ready_to_prepare':not reasons,'blockers':reasons,'latest_plan':dict(existing) if existing else None,'customer_messages_sent':0}


class PrepareRequest(BaseModel):
    confirm: bool = False


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.get('/unified/contacts/{contact_id}/growth-readiness',dependencies=[Depends(admin_auth)])
    def readiness(contact_id:str):
        db=db_connect()
        try:
            try: return inspect_candidate(db,contact_id)
            except ValueError as exc: raise HTTPException(404 if str(exc)=='contact_not_found' else 422,str(exc))
        finally: db.close()

    @router.post('/unified/contacts/{contact_id}/prepare-growth',dependencies=[Depends(admin_auth)])
    def prepare_growth(contact_id:str, request:PrepareRequest):
        if request.confirm is not True: raise HTTPException(409,'explicit_operator_confirmation_required')
        db=db_connect()
        try:
            try:
                with db:
                    # Serialize eligibility check and insert against concurrent requests.
                    db.execute('BEGIN IMMEDIATE')
                    status=inspect_candidate(db,contact_id)
                    if not status['ready_to_prepare']:
                        raise HTTPException(409,{'blockers':status['blockers'],'latest_plan':status['latest_plan']})
                    init_growth(db)
                    result=prepare(db,contact_id)
                return {'plan':result,'approval_required':True,'customer_messages_sent':0,'auto_execution':False}
            except ValueError as exc: raise HTTPException(409,str(exc))
        finally: db.close()
    return router
