"""V5.2 read-only evidence bridge between Growth V1/V2 and operator ledger V5.1."""
import json
from fastapi import APIRouter, Depends, HTTPException


def _decode(raw):
    try: return json.loads(raw) if raw else {}
    except (TypeError, ValueError): return {'unparseable_detail': True}


def report(db, plan_id):
    plan=db.execute('SELECT id,contact_id,status,segment,created_at,updated_at FROM crm_growth_plans_v1 WHERE id=?',(plan_id,)).fetchone()
    if plan is None: raise ValueError('plan_not_found')
    plan=dict(plan)
    actions=[]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_unified_actions_v51'").fetchone():
        actions=[dict(r) for r in db.execute('SELECT id,contact_id,action_type,status,operator_id,created_at,updated_at FROM crm_unified_actions_v51 WHERE plan_id=? ORDER BY created_at,id',(plan_id,))]
    mismatches=[a['id'] for a in actions if a['contact_id']!=plan['contact_id']]
    counts={state:sum(a['status']==state for a in actions) for state in ('PENDING_APPROVAL','APPROVED','EXECUTED','BLOCKED')}
    audit=[]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_growth_audit_v1'").fetchone():
        audit=[{'event_type':r['event_type'],'created_at':r['created_at'],'detail':_decode(r['detail_json'])} for r in db.execute('SELECT event_type,created_at,detail_json FROM crm_growth_audit_v1 WHERE plan_id=? ORDER BY created_at,id',(plan_id,))]
    approval=[]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_growth_approvals_v2'").fetchone():
        approval=[dict(r) for r in db.execute('SELECT decision,operator_id,reason,created_at FROM crm_growth_approvals_v2 WHERE plan_id=? ORDER BY created_at',(plan_id,))]
    return {'plan':plan,'actions':actions,'action_counts':counts,'growth_audit':audit,'approval_records':approval,'integrity':{'contact_mismatch_action_ids':mismatches,'ok':not mismatches},'customer_messages_sent_by_v52':0,'external_execution_verified':False,'sales_attribution':'NOT_ESTABLISHED','read_only':True}


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.get('/unified/plans/{plan_id}/evidence-report',dependencies=[Depends(admin_auth)])
    def evidence_report(plan_id:str):
        db=db_connect()
        try:
            try:return report(db,plan_id)
            except ValueError as exc:raise HTTPException(404,str(exc))
        finally:db.close()
    return router
