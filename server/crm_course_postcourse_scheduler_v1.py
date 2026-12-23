"""Stage configured post-course campaigns; existing run approval remains mandatory."""
import os
from crm_course_postcourse_routes_v1 import resolve_route, stage_routed

def tick_routes(db, *, connect=None, stage=None):
    if os.getenv('CRM_COURSE_POSTCOURSE_AUTO_STAGE_ENABLED')!='1':
        return []
    if db.in_transaction:
        raise ValueError('independent transaction required')
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'crm_course_postcourse_v1','crm_course_postcourse_routes_v1','crm_course_postcourse_selection_v1','crm_marketing_campaign_drafts_v3','crm_memory_facts'}<=tables:
        return []
    if connect is None:
        from routes.crm_api_v1 import db_connect
        connect=db_connect
    rows=db.execute("""SELECT order_id FROM crm_course_postcourse_v1
        WHERE status='READY_FOR_FUNNEL' ORDER BY created_at,order_id""").fetchall()
    results=[]
    for (order,) in rows:
        try:
            if not resolve_route(db,order):
                continue
            stage_routed(db,order,connect=connect,confirm=True,stage=stage)
            results.append((order,'POSTCOURSE_STAGE','FUNNEL_STAGED'))
        except Exception as exc:
            results.append((order,'POSTCOURSE_STAGE',type(exc).__name__))
        if len(results)>=10:
            break
    return results
