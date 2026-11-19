"""V4.9 unified CRM operator worklist: evidence-based, read-only, no outbound sends."""
from fastapi import APIRouter, Depends, HTTPException


def _exists(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def build_worklist(db, *, limit=100, lifecycle=None):
    if not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError('limit_must_be_1_to_500')
    if lifecycle not in (None, 'cold', 'warm'):
        raise ValueError('invalid_lifecycle')
    if not _exists(db, 'crm_contacts'):
        raise ValueError('crm_contacts_missing')
    where = 'WHERE c.lifecycle=?' if lifecycle else ''
    args = (lifecycle, limit) if lifecycle else (limit,)
    rows = db.execute(f'''SELECT c.id,c.display_name,c.lifecycle,c.updated_at
        FROM crm_contacts c {where}
        ORDER BY c.updated_at DESC,c.id LIMIT ?''', args).fetchall()
    has_facts = _exists(db, 'crm_memory_facts')
    has_plans = _exists(db, 'crm_growth_plans_v1')
    has_orders = _exists(db, 'crm_orders') and _exists(db, 'crm_payments')
    has_recs = _exists(db, 'crm_recommendation_log')
    items=[]
    for raw in rows:
        contact=dict(raw)
        cid=contact['id']
        facts=[]
        if has_facts:
            facts=[dict(r) for r in db.execute('SELECT kind,value FROM crm_memory_facts WHERE contact_id=?', (cid,))]
        opt_out=any(f['kind']=='opt_out' for f in facts)
        interests=[f['value'] for f in facts if f['kind'] in ('interest','need','preference') and f['value'].strip()]
        plan=None
        if has_plans:
            row=db.execute('SELECT id,status,product_id FROM crm_growth_plans_v1 WHERE contact_id=? ORDER BY created_at DESC,id DESC LIMIT 1',(cid,)).fetchone()
            plan=dict(row) if row else None
        paid=0
        if has_orders:
            paid=db.execute('SELECT COUNT(*) FROM crm_payments p JOIN crm_orders o ON o.id=p.order_id WHERE o.contact_id=?',(cid,)).fetchone()[0]
        recommendations=0
        if has_recs:
            recommendations=db.execute('SELECT COUNT(*) FROM crm_recommendation_log WHERE contact_id=?',(cid,)).fetchone()[0]
        blockers=[]
        if opt_out: blockers.append('MARKETING_OPT_OUT')
        if not (contact['display_name'] or '').strip(): blockers.append('NAME_MISSING')
        if not interests: blockers.append('INTEREST_EVIDENCE_MISSING')
        if not plan: blockers.append('GROWTH_PLAN_MISSING')
        elif plan['status'] in ('DRAFT','PENDING_APPROVAL'): blockers.append('OPERATOR_APPROVAL_PENDING')
        elif plan['status'] in ('REJECTED','PAUSED'): blockers.append('GROWTH_PLAN_NOT_ACTIVE')
        if opt_out: next_action='RESPECT_OPT_OUT'
        elif not (contact['display_name'] or '').strip(): next_action='REVIEW_CONTACT_NAME'
        elif not interests: next_action='COLLECT_INTEREST_WITH_CONSENT'
        elif not plan: next_action='PREPARE_GROWTH_PLAN'
        elif plan['status'] in ('DRAFT','PENDING_APPROVAL'): next_action='OPERATOR_REVIEW'
        elif plan['status'] in ('REJECTED','PAUSED'): next_action='REASSESS_PLAN'
        else: next_action='MANUAL_NEXT_STEP_REVIEW'
        items.append({'contact_id':cid,'display_name':contact['display_name'],
            'lifecycle':contact['lifecycle'],'interest_evidence_count':len(interests),
            'verified_payment_count':paid,'recommendation_count':recommendations,
            'latest_plan':plan,'marketing_opt_out':opt_out,'blockers':blockers,
            'next_action':next_action,'send_eligible':False})
    priority={'RESPECT_OPT_OUT':99,'REVIEW_CONTACT_NAME':20,'COLLECT_INTEREST_WITH_CONSENT':30,
              'PREPARE_GROWTH_PLAN':40,'OPERATOR_REVIEW':10,'REASSESS_PLAN':50,'MANUAL_NEXT_STEP_REVIEW':60}
    items.sort(key=lambda x:(priority[x['next_action']],x['contact_id']))
    counts={}
    for item in items: counts[item['next_action']]=counts.get(item['next_action'],0)+1
    return {'items':items,'returned_count':len(items),'by_next_action':counts,
            'read_only':True,'customer_messages_sent':0,
            'notes':['Lifecycle is existing CRM cold/warm; hot is not yet a persisted status.',
                     'No marketing permission is inferred from plan approval.']}


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.get('/unified/worklist',dependencies=[Depends(admin_auth)])
    def worklist(limit:int=100,lifecycle:str|None=None):
        db=db_connect()
        try:
            try: return build_worklist(db,limit=limit,lifecycle=lifecycle)
            except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        finally: db.close()
    return router
