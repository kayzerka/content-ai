"""Import authenticated Forms responses; receipt is not homework approval."""
import os
from crm_course_delivery_v1 import delivery_transaction
from crm_google_forms_auth_v1 import service

def sync(db,form_id,*,forms=None):
    if os.getenv('CRM_GOOGLE_FORMS_ENABLED')!='1': raise PermissionError('Forms disabled')
    if db.in_transaction: raise ValueError('independent transaction required')
    forms=forms or service()
    if not db.execute("SELECT 1 FROM crm_course_google_resources_v1 WHERE remote_id=? AND kind IN ('homework_form','feedback_form') AND status='READY'",(form_id,)).fetchone():
        raise ValueError('unknown form')
    form=forms.forms().get(formId=form_id).execute()
    ids=[i['questionItem']['question']['questionId'] for i in form.get('items',[]) if i.get('title')=='Код персонального звіту' and 'questionItem' in i]
    if len(ids)!=1: raise ValueError('missing or ambiguous code question')
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_report_receipts_v1(
        form_id TEXT NOT NULL,response_id TEXT NOT NULL,order_id TEXT NOT NULL,
        lesson_no INTEGER NOT NULL,submitted_at TEXT NOT NULL,
        PRIMARY KEY(form_id,response_id))""")
    db.commit()
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_codes_v1'").fetchone(): return 0
    count=0
    token=None
    seen=set()
    while True:
        args={'formId':form_id,'pageSize':100}
        if token: args['pageToken']=token
        page=forms.forms().responses().list(**args).execute()
        with delivery_transaction(db):
            for response in page.get('responses',[]):
                values=response.get('answers',{}).get(ids[0],{}).get('textAnswers',{}).get('answers',[])
                if len(values)!=1 or not response.get('responseId') or not response.get('lastSubmittedTime'): continue
                code=values[0].get('value','').strip()
                row=db.execute("""SELECT c.order_id,c.lesson_no FROM crm_course_report_codes_v1 c
                    JOIN crm_course_enrollments_v1 e ON e.order_id=c.order_id
                    WHERE c.form_id=? AND c.code=? AND e.status IN ('PENDING_DELIVERY','COMPLETED')""",(form_id,code)).fetchone()
                if not row: continue
                count+=db.execute("INSERT OR IGNORE INTO crm_course_report_receipts_v1 VALUES(?,?,?,?,?)",
                    (form_id,response['responseId'],row[0],row[1],response['lastSubmittedTime'])).rowcount
        token=page.get('nextPageToken')
        if not token: return count
        if token in seen: raise RuntimeError('repeated page token')
        seen.add(token)

def received(db,order,lesson):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_receipts_v1'").fetchone(): return False
    return bool(db.execute("SELECT 1 FROM crm_course_report_receipts_v1 WHERE order_id=? AND lesson_no=?",(order,lesson)).fetchone())
