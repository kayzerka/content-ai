"""One scheduler tick: stage configured gifts; publish due lessons only when explicitly enabled."""
import os
from datetime import datetime, timezone
from crm_course_materials_v1 import stage_material
from crm_course_publisher_v1 import publish_due_lesson

def tick(db, *, now=None, publisher=None):
    if os.getenv('CRM_COURSE_WORKER_ENABLED')!='1':
        return []
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or db.in_transaction:
        raise ValueError('independent transaction and timezone required')
    rows=db.execute("""SELECT order_id,step,due_at FROM crm_course_delivery_v1
        WHERE status='PENDING_APPROVAL' AND (step IN ('WELCOME_GIFT','CHANNEL_ACCESS','GROUP_ACCESS') OR step GLOB 'LESSON_[0-9]*')
        ORDER BY due_at,order_id""").fetchall()
    results=[]
    for order,step,due in rows:
        if datetime.fromisoformat(due)>now:
            continue
        try:
            if step=='WELCOME_GIFT':
                stage_material(db,order_id=order,step=step,operator_id='course-worker',now=now)
            elif step in ('CHANNEL_ACCESS','GROUP_ACCESS'):
                if os.getenv('CRM_COURSE_INVITES_ENABLED')!='1':
                    continue
                from crm_course_invite_adapter_v1 import prepare_invite
                from crm_course_telegram_v1 import telegram_api
                prepare_invite(db,order_id=order,step=step,api=telegram_api,now=now)
            elif os.getenv('CRM_COURSE_AUTO_PUBLISH_ENABLED')=='1':
                publish_due_lesson(db,order,publisher=publisher,now=now,lesson_no=int(step.split('_')[1]))
            else:
                continue
            results.append((order,step,'OK'))
        except Exception as exc:
            results.append((order,step,type(exc).__name__))
    from crm_course_auto_outbox_v1 import tick_outbox
    results.extend(tick_outbox(db,now=now))
    from crm_launch_scheduler_v1 import tick_launches
    results.extend(tick_launches(db))
    from crm_launch_order_v1 import tick_orders
    results.extend(tick_orders(db))
    if os.getenv('CRM_COURSE_AUTO_PUBLISH_ENABLED')=='1':
        from pathlib import Path
        from crm_course_progress_v1 import reconcile_progress
        reconcile_progress(db,Path(__file__).resolve().parent/'data'/'content.db',now)
    if os.getenv('CRM_COURSE_COHORT_PUBLISH_ENABLED')=='1':
        from pathlib import Path
        from crm_course_cohort_schedule_v1 import tick_cohorts
        results.extend(tick_cohorts(db,Path(__file__).resolve().parent/'data'/'content.db',now))
    from crm_course_report_invites_v1 import tick_invitations
    results.extend(tick_invitations(db,now=now))
    from crm_course_report_scheduler_v1 import tick_reports
    results.extend(tick_reports(db,now=now))
    from crm_course_reminders_v1 import tick_reminders
    results.extend(tick_reminders(db,now=now))
    if os.getenv('CRM_COURSE_POSTCOURSE_ENABLED')=='1':
        from crm_course_postcourse_v1 import enqueue_completed
        enqueue_completed(db,now)
        from crm_course_postcourse_events_v1 import tick_reactions
        results.extend(tick_reactions(db))
        from crm_course_postcourse_ai_v1 import tick_assessment
        results.extend(tick_assessment(db))
        from crm_course_postcourse_products_v1 import tick_products
        results.extend(tick_products(db))
        from crm_course_postcourse_scheduler_v1 import tick_routes
        results.extend(tick_routes(db))
    return results
