"""Explicit campaign mapping; resolve automatically, stage only on approval."""
from crm_course_delivery_v1 import delivery_transaction
from crm_course_postcourse_funnel_v1 import stage_postcourse

def configure_route(db, *, course_key, segment, product_id, campaign_id):
    product_id=product_id or ''
    if segment not in ('NURTURE','LOW_TICKET','HIGH_TICKET') or bool(product_id)!=(segment!='NURTURE'):
        raise ValueError('invalid route')
    with delivery_transaction(db):
        row=db.execute("SELECT product_id,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",(campaign_id,)).fetchone()
        if not row or (row[0] or '')!=product_id or row[1] not in ('telegram','all'):
            raise ValueError('campaign mismatch')
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_postcourse_routes_v1(
            course_key TEXT NOT NULL, segment TEXT NOT NULL, product_id TEXT NOT NULL,
            campaign_id TEXT NOT NULL, PRIMARY KEY(course_key,segment,product_id))""")
        db.execute("""INSERT INTO crm_course_postcourse_routes_v1 VALUES(?,?,?,?)
            ON CONFLICT(course_key,segment,product_id) DO UPDATE SET campaign_id=excluded.campaign_id""",
            (course_key,segment,product_id,campaign_id))

def resolve_route(db, order_id):
    from crm_launch_postcourse_policy_v1 import policy
    launch=policy(db,order_id)
    if launch is not None:
        row=db.execute("""SELECT q.segment,s.product_id FROM crm_course_postcourse_v1 q
            JOIN crm_course_postcourse_selection_v1 s ON s.order_id=q.order_id AND s.segment=q.segment
            WHERE q.order_id=? AND q.status='READY_FOR_FUNNEL'
            AND NOT EXISTS(SELECT 1 FROM crm_memory_facts f WHERE f.contact_id=q.contact_id AND f.kind='opt_out')""",(order_id,)).fetchone()
        if not row or row[0] not in ('NURTURE','HIGH_TICKET'): return None
        cfg=launch.get('mentoring' if row[0]=='HIGH_TICKET' else 'nurture',{})
        if row[0]=='HIGH_TICKET' and (not row[1] or row[1]!=cfg.get('product_id')): return None
        campaign=db.execute("SELECT id FROM crm_marketing_campaign_drafts_v3 WHERE id=? AND COALESCE(product_id,'')=? AND channel IN ('telegram','all')",(cfg.get('campaign_id'),row[1] or '')).fetchone()
        return campaign[0] if campaign else None
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_postcourse_routes_v1' AND type='table'").fetchone():
        return None
    row=db.execute("""SELECT r.campaign_id FROM crm_course_postcourse_v1 q
        JOIN crm_course_postcourse_selection_v1 s ON s.order_id=q.order_id AND s.segment=q.segment
        JOIN crm_course_postcourse_routes_v1 r ON r.course_key=q.course_key AND r.segment=q.segment
        AND r.product_id=COALESCE(s.product_id,'')
        JOIN crm_marketing_campaign_drafts_v3 c ON c.id=r.campaign_id
        AND COALESCE(c.product_id,'')=r.product_id AND c.channel IN ('telegram','all')
        WHERE q.order_id=? AND q.status='READY_FOR_FUNNEL'
        AND NOT EXISTS(SELECT 1 FROM crm_memory_facts f WHERE f.contact_id=q.contact_id AND f.kind='opt_out')""",(order_id,)).fetchone()
    return row[0] if row else None

def stage_routed(db, order_id, *, connect, confirm=False, stage=None):
    if not confirm:
        raise ValueError('operator confirmation required')
    campaign=resolve_route(db,order_id)
    if not campaign:
        raise ValueError('no eligible configured campaign')
    return stage_postcourse(db,order_id,campaign,connect=connect,confirm=True,stage=stage)
