"""V5.7 evidence-only contact outcomes; read-only, no causal attribution."""
from fastapi import APIRouter, Depends, HTTPException


def _table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def outcomes(db, contact_id):
    if not isinstance(contact_id, str) or not 1 <= len(contact_id) <= 128:
        raise ValueError('invalid_contact_id')
    if not _table(db, 'crm_contacts'):
        raise ValueError('crm_contacts_missing')
    contact = db.execute('SELECT id,display_name,lifecycle FROM crm_contacts WHERE id=?', (contact_id,)).fetchone()
    if contact is None:
        raise LookupError('contact_not_found')
    contact = dict(zip(('id','display_name','lifecycle'), contact))
    plans = []
    if _table(db, 'crm_growth_plans_v1'):
        plans = [dict(zip(('id','status','segment','created_at'), r)) for r in db.execute(
            'SELECT id,status,segment,created_at FROM crm_growth_plans_v1 WHERE contact_id=? ORDER BY created_at DESC,id DESC LIMIT 100', (contact_id,))]
    consultations = []
    if _table(db, 'crm_consultation_bookings'):
        consultations = [dict(zip(('booking_id','kind','status','start_utc','calendar_event_linked'),
            (r[0],r[1],r[2],r[3],bool(r[4])))) for r in db.execute(
            'SELECT booking_id,kind,status,start_utc,google_event_id FROM crm_consultation_bookings WHERE contact_id=? ORDER BY start_utc DESC,booking_id DESC LIMIT 100',(contact_id,))]
    orders = []
    if _table(db, 'crm_orders'):
        orders = [dict(zip(('id','description','currency','amount_minor'), r)) for r in db.execute(
            'SELECT id,description,currency,amount_minor FROM crm_orders WHERE contact_id=? ORDER BY id DESC LIMIT 100',(contact_id,))]
    payments = []
    if _table(db, 'crm_orders') and _table(db, 'crm_payments'):
        payments = [dict(zip(('order_id','currency','amount_minor','confirmed_at'),r)) for r in db.execute(
            '''SELECT o.id,o.currency,o.amount_minor,p.confirmed_at FROM crm_payments p
               JOIN crm_orders o ON o.id=p.order_id WHERE o.contact_id=?
               ORDER BY p.confirmed_at DESC,o.id DESC LIMIT 100''',(contact_id,))]
    actions = []
    if _table(db, 'crm_unified_actions_v51'):
        actions = [dict(zip(('id','plan_id','status','action_type'),r)) for r in db.execute(
            'SELECT id,plan_id,status,action_type FROM crm_unified_actions_v51 WHERE contact_id=? ORDER BY created_at DESC,id DESC LIMIT 100',(contact_id,))]
    totals = {}
    for p in payments:
        if isinstance(p['amount_minor'],int) and p['amount_minor']>=0:
            totals[p['currency']] = totals.get(p['currency'],0)+p['amount_minor']
    return {'contact':contact,'growth_plans':plans,'actions':actions,'consultations':consultations,
            'orders':orders,'confirmed_payments':payments,'confirmed_totals_minor_by_currency':totals,
            'sales_attribution':'NOT_ESTABLISHED','causal_growth_impact_verified':False,
            'truncated_at_100_per_collection':True,'read_only':True}


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.get('/unified/contacts/{contact_id}/outcomes',dependencies=[Depends(admin_auth)])
    def contact_outcomes(contact_id:str):
        db=db_connect()
        try:
            try: return outcomes(db,contact_id)
            except LookupError as exc: raise HTTPException(404,str(exc)) from exc
            except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        finally: db.close()
    return router
