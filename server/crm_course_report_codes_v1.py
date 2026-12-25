"""Opaque report codes scoped to a delivered lesson or completed course."""
import secrets
from urllib.parse import urlencode,urlsplit,urlunsplit,parse_qsl
from crm_course_delivery_v1 import delivery_transaction

def issue(db,order,lesson,*,forms):
    if type(lesson) is not int or lesson<0: raise ValueError('invalid lesson')
    kind='homework_form' if lesson else 'feedback_form'
    with delivery_transaction(db):
        row=db.execute("""SELECT e.course_key,g.remote_id FROM crm_course_enrollments_v1 e
            JOIN crm_launch_reporting_v1 r ON r.order_id=e.order_id
            JOIN crm_course_google_resources_v1 g ON g.course_key=e.course_key
            WHERE e.order_id=? AND g.kind=? AND g.status='READY'
            AND e.status IN ('PENDING_DELIVERY','COMPLETED')
            AND ((? > 0 AND r.homework_mode IN ('form','review')) OR
                 (? = 0 AND r.feedback_mode='form' AND e.status='COMPLETED'))""",
            (order,kind,lesson,lesson)).fetchone()
        if not row: raise ValueError('report not eligible')
        if lesson and not db.execute("SELECT 1 FROM crm_course_delivery_v1 WHERE order_id=? AND step=? AND status='PUBLISHED'",(order,f'LESSON_{lesson}')).fetchone():
            raise ValueError('lesson not delivered')
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_report_codes_v1(
            order_id TEXT NOT NULL,lesson_no INTEGER NOT NULL,form_id TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE,PRIMARY KEY(order_id,lesson_no))""")
        db.execute("INSERT OR IGNORE INTO crm_course_report_codes_v1 VALUES(?,?,?,?)",(order,lesson,row[1],secrets.token_urlsafe(24)))
        form_id,code=db.execute("SELECT form_id,code FROM crm_course_report_codes_v1 WHERE order_id=? AND lesson_no=?",(order,lesson)).fetchone()
        if form_id!=row[1]: raise ValueError('form changed; reconciliation required')
    form=forms.forms().get(formId=form_id).execute()
    items=[i for i in form.get('items',[]) if i.get('title')=='Код персонального звіту']
    if len(items)!=1: raise ValueError('report code question missing or ambiguous')
    # Forms API question IDs are not guaranteed to equal public prefill entry IDs.
    # Return the verified responder URL and code separately rather than guessing.
    url=form['responderUri']
    parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.hostname!='docs.google.com': raise ValueError('invalid responder URL')
    return {'url':url,'code':code,'form_id':form_id}

def resolve(db,form_id,code):
    row=db.execute("SELECT order_id,lesson_no FROM crm_course_report_codes_v1 WHERE form_id=? AND code=?",(form_id,code)).fetchone()
    return tuple(row) if row else None
