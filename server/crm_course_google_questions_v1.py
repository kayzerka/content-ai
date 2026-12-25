"""Configure course report questions through the existing Forms API adapter."""
from crm_google_forms_auth_v1 import service

def configure(db,course_key,kind,questions,*,confirm=False,forms=None):
    if confirm is not True: raise PermissionError('explicit confirmation required')
    if kind not in ('homework_form','feedback_form'): raise ValueError('invalid report kind')
    if not isinstance(questions,list) or not 1<=len(questions)<=50: raise ValueError('questions required')
    items=[('Код персонального звіту',True,False)]
    for q in questions:
        title=q.get('title','').strip()
        required=q.get('required',True)
        if not title or len(title)>500 or not isinstance(required,bool): raise ValueError('invalid question')
        items.append((title,required,True))
    row=db.execute("SELECT remote_id FROM crm_course_google_resources_v1 WHERE course_key=? AND kind=? AND status='READY'",(course_key,kind)).fetchone()
    if not row: raise ValueError('form not provisioned')
    forms=forms or service()
    form_id=row[0]
    current=forms.forms().get(formId=form_id).execute()
    existing=current.get('items',[])
    if existing:
        actual=[(i.get('title'),i.get('questionItem',{}).get('question',{}).get('required',False),i.get('questionItem',{}).get('question',{}).get('textQuestion',{}).get('paragraph',False)) for i in existing]
        if actual!=items: raise ValueError('existing form differs; explicit migration required')
        return current
    requests=[{'createItem':{'item':{'title':title,'questionItem':{'question':{'required':required,'textQuestion':{'paragraph':paragraph}}}},'location':{'index':index}}} for index,(title,required,paragraph) in enumerate(items)]
    forms.forms().batchUpdate(formId=form_id,body={'requests':requests,'writeControl':{'requiredRevisionId':current['revisionId']}}).execute()
    return forms.forms().get(formId=form_id).execute()
