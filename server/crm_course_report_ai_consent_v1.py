"""Explicit order-level authorization for external report analysis."""
from crm_course_delivery_v1 import delivery_transaction
from crm_course_report_sync_v1 import answers_for_order

def authorize(db,order,*,confirm=False):
    if confirm is not True: raise PermissionError('explicit authorization required')
    with delivery_transaction(db):
        db.execute("CREATE TABLE IF NOT EXISTS crm_course_report_ai_consent_v1(order_id TEXT PRIMARY KEY)")
        db.execute("INSERT OR IGNORE INTO crm_course_report_ai_consent_v1 VALUES(?)",(order,))

def reports(db,order):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_ai_consent_v1'").fetchone(): return []
    if not db.execute("SELECT 1 FROM crm_course_report_ai_consent_v1 WHERE order_id=?",(order,)).fetchone(): return []
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_receipts_v1'").fetchone(): return []
    result=[]
    for (lesson,) in db.execute("SELECT DISTINCT lesson_no FROM crm_course_report_receipts_v1 WHERE order_id=? ORDER BY lesson_no",(order,)):
        for response in answers_for_order(db,order,lesson)[-1:]:
            for answer in response['answers']:
                if len(result)>=20: return result
                result.append({'lesson':lesson,'question':answer['title'][:300],'answer':' '.join(answer['values'])[:500]})
    return result
