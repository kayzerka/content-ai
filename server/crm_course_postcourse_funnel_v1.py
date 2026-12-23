"""Explicit operator handoff to existing campaign staging, never direct sending."""
from crm_course_delivery_v1 import delivery_transaction

def stage_postcourse(db, order_id, campaign_id, *, connect, confirm=False, stage=None):
    if not confirm or db.in_transaction:
        raise ValueError('explicit confirmation and independent transaction required')
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_postcourse_runs_v1(
            order_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL,
            run_id TEXT, status TEXT NOT NULL)""")
        row=db.execute("""SELECT q.contact_id,q.segment,s.product_id
            FROM crm_course_postcourse_v1 q JOIN crm_course_postcourse_selection_v1 s
            ON s.order_id=q.order_id AND s.segment=q.segment
            WHERE q.order_id=? AND q.status='READY_FOR_FUNNEL'""",(order_id,)).fetchone()
        if not row:
            raise ValueError('selection not ready')
        contact,segment,product=row
        if db.execute("SELECT 1 FROM crm_memory_facts WHERE contact_id=? AND kind='opt_out'",(contact,)).fetchone():
            raise PermissionError('opted out')
        campaign=db.execute("SELECT product_id,updated_at,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",(campaign_id,)).fetchone()
        if not campaign or campaign[2] not in ('telegram','all'):
            raise ValueError('Telegram campaign required')
        if segment!='NURTURE' and (not product or campaign[0]!=product):
            raise ValueError('campaign product mismatch')
        if segment=='NURTURE' and campaign[0]:
            raise ValueError('nurture campaign must be product neutral')
        db.execute("INSERT INTO crm_course_postcourse_runs_v1 VALUES(?,?,NULL,'STAGING')",(order_id,campaign_id))
        db.execute("UPDATE crm_course_postcourse_v1 SET status='FUNNEL_STAGING' WHERE order_id=?",(order_id,))
    try:
        if stage is None:
            from crm_campaign_funnel_integration_v1 import stage_funnel_impl, StageFunnelInput
            stage=lambda cid,contact,revision:stage_funnel_impl(cid,StageFunnelInput(channel='telegram',contact_ids=[contact],expected_updated_at=revision,confirm=True),connect)
        result=stage(campaign_id,contact,campaign[1])
        if not result.get('run_id') or result.get('outbound_to_customers') is not False:
            raise ValueError('invalid staging receipt')
    except Exception:
        with delivery_transaction(db):
            db.execute("UPDATE crm_course_postcourse_runs_v1 SET status='STAGING_UNKNOWN' WHERE order_id=?",(order_id,))
            db.execute("UPDATE crm_course_postcourse_v1 SET status='FUNNEL_STAGING_UNKNOWN' WHERE order_id=?",(order_id,))
        raise
    with delivery_transaction(db):
        db.execute("UPDATE crm_course_postcourse_runs_v1 SET run_id=?,status='STAGED' WHERE order_id=?",(result['run_id'],order_id))
        db.execute("UPDATE crm_course_postcourse_v1 SET status='FUNNEL_STAGED' WHERE order_id=?",(order_id,))
    return result
