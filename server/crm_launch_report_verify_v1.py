"""Read-only live verification of prepared reporting resources."""
import os
from crm_google_forms_auth_v1 import service
from crm_course_google_publish_v1 import ready
from crm_course_report_sheets_v1 import HEADER

def verify(db,c,*,factory=service):
    from crm_launch_reporting_v1 import policy
    mode,feedback,reminders=policy(c)
    kinds=[]
    if mode in ('form','review'): kinds.append(('homework','homework_questions'))
    if feedback=='form': kinds.append(('feedback','feedback_questions'))
    if not kinds: return
    if os.getenv('CRM_GOOGLE_FORMS_ENABLED')!='1':
        raise ValueError('Google reporting launch requires live integration verification')
    def resource(kind):
        row=db.execute("SELECT remote_id FROM crm_course_google_resources_v1 WHERE course_key=? AND kind=? AND status='READY'",(c['course_key'],kind)).fetchone()
        if not row or not row[0]: raise ValueError('prepare reporting resources first')
        return row[0]
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_course_google_resources_v1'").fetchone():
        raise ValueError('prepare reporting resources first')
    forms=factory('forms','v1').forms()
    sheets=factory('sheets','v4').spreadsheets()
    for prefix,key in kinds:
        fid=resource(prefix+'_form')
        sid=resource(prefix+'_sheet')
        form=forms.get(formId=fid).execute()
        if not ready(form): raise ValueError('report form is not published')
        expected=[('Код персонального звіту',True,False)]+[(s.strip(),True,True) for s in c.get(key,'').splitlines() if s.strip()]
        actual=[]
        for item in form.get('items',[]):
            q=item.get('questionItem',{}).get('question',{})
            if 'textQuestion' not in q: raise ValueError('unexpected report question type')
            actual.append((item.get('title'),q.get('required',False),q['textQuestion'].get('paragraph',False)))
        if len(expected)<2 or actual!=expected: raise ValueError('report questions differ from saved launch')
        forms.responses().list(formId=fid,pageSize=1).execute()
        meta=sheets.get(spreadsheetId=sid,fields='sheets(properties(title))').execute()
        tabs=meta.get('sheets',[])
        if len(tabs)!=1: raise ValueError('dedicated single-tab sheet required')
        title="'"+tabs[0]['properties']['title'].replace("'","''")+"'"
        rows=sheets.values().get(spreadsheetId=sid,range=title+'!A:F').execute().get('values',[])
        if rows and rows[0]!=HEADER: raise ValueError('unmanaged sheet content')
