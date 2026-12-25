"""Publish configured report forms and verify remote acceptance state."""
from urllib.parse import urlparse
from crm_google_forms_auth_v1 import service

def ready(form):
    state=form.get('publishSettings',{}).get('publishState',{})
    url=urlparse(form.get('responderUri',''))
    return state.get('isPublished') is True and state.get('isAcceptingResponses') is True and url.scheme=='https' and url.hostname=='docs.google.com'

def publish(db,course_key,kind,*,confirm=False,forms=None):
    if confirm is not True: raise PermissionError('explicit publication confirmation required')
    if kind not in ('homework_form','feedback_form'): raise ValueError('invalid report kind')
    row=db.execute("SELECT remote_id FROM crm_course_google_resources_v1 WHERE course_key=? AND kind=? AND status='READY'",(course_key,kind)).fetchone()
    if not row or not row[0]: raise ValueError('form not provisioned')
    api=(forms or service()).forms()
    fid=row[0]
    form=api.get(formId=fid).execute()
    items=form.get('items',[])
    codes=[i for i in items if i.get('title')=='Код персонального звіту' and i.get('questionItem',{}).get('question',{}).get('required') is True]
    if len(codes)!=1 or len(items)<2: raise ValueError('form questions not configured')
    if not ready(form):
        api.setPublishSettings(formId=fid,body={'publishSettings':{'publishState':{'isPublished':True,'isAcceptingResponses':True}},'updateMask':'publishState'}).execute()
        form=api.get(formId=fid).execute()
    if not ready(form): raise ValueError('form publication not verified')
    return {'form_id':fid,'url':form['responderUri'],'status':'PUBLISHED'}
