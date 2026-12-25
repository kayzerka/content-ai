"""Import authenticated Forms responses; receipt is not homework approval."""
import os,json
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
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_report_answers_v1(
        form_id TEXT NOT NULL,response_id TEXT NOT NULL,submitted_at TEXT NOT NULL,
        answers_json TEXT NOT NULL,PRIMARY KEY(form_id,response_id))""")
    questions={i['questionItem']['question']['questionId']:i.get('title','') for i in form.get('items',[]) if 'questionItem' in i and i['questionItem']['question']['questionId']!=ids[0]}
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
                receipt=db.execute("SELECT order_id,lesson_no FROM crm_course_report_receipts_v1 WHERE form_id=? AND response_id=?",(form_id,response['responseId'])).fetchone()
                if tuple(receipt)!=tuple(row): continue
                answers=[{'question_id':qid,'title':title,'values':[v['value'] for v in response.get('answers',{}).get(qid,{}).get('textAnswers',{}).get('answers',[]) if isinstance(v.get('value'),str)]} for qid,title in questions.items()]
                db.execute("""INSERT INTO crm_course_report_answers_v1 VALUES(?,?,?,?)
                    ON CONFLICT(form_id,response_id) DO UPDATE SET submitted_at=excluded.submitted_at,answers_json=excluded.answers_json
                    WHERE excluded.submitted_at>=crm_course_report_answers_v1.submitted_at""",
                    (form_id,response['responseId'],response['lastSubmittedTime'],json.dumps(answers,ensure_ascii=False)))
        token=page.get('nextPageToken')
        if not token: return count
        if token in seen: raise RuntimeError('repeated page token')
        seen.add(token)

def received(db,order,lesson):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_receipts_v1'").fetchone(): return False
    return bool(db.execute("SELECT 1 FROM crm_course_report_receipts_v1 WHERE order_id=? AND lesson_no=?",(order,lesson)).fetchone())

def answers_for_order(db,order,lesson):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_report_answers_v1'").fetchone(): return []
    return [{'submitted_at':r[0],'answers':json.loads(r[1])} for r in db.execute("""SELECT a.submitted_at,a.answers_json FROM crm_course_report_answers_v1 a
        JOIN crm_course_report_receipts_v1 r ON r.form_id=a.form_id AND r.response_id=a.response_id
        WHERE r.order_id=? AND r.lesson_no=? ORDER BY a.submitted_at,a.response_id""",(order,lesson))]
