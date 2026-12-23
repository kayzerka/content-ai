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
        WHERE status='PENDING_APPROVAL' AND step IN ('WELCOME_GIFT','LESSON_1')
        ORDER BY due_at,order_id""").fetchall()
    results=[]
    for order,step,due in rows:
        if datetime.fromisoformat(due)>now:
            continue
        try:
            if step=='WELCOME_GIFT':
                stage_material(db,order_id=order,step=step,operator_id='course-worker',now=now)
            elif os.getenv('CRM_COURSE_AUTO_PUBLISH_ENABLED')=='1':
                publish_due_lesson(db,order,publisher=publisher,now=now)
            else:
                continue
            results.append((order,step,'OK'))
        except Exception as exc:
            results.append((order,step,type(exc).__name__))
    return results
