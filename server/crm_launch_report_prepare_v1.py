"""Explicit preparation of reporting resources from a saved launch revision."""
import json
import os
from crm_launch_reporting_v1 import policy
from crm_course_google_resources_v1 import provision
from crm_course_google_questions_v1 import configure
from crm_course_google_publish_v1 import publish

def prepare(db,launch_id,revision,*,confirm=False,provisioner=provision,configurer=configure,publisher=publish):
    if confirm is not True: raise PermissionError('confirmation required')
    row=db.execute("SELECT title,graph_json FROM crm_launch_drafts_v1 WHERE id=? AND revision=?",(launch_id,revision)).fetchone()
    if not row: raise ValueError('save current launch revision first')
    graph=json.loads(row[1])
    from crm_launch_builder_v1 import validate,validate_catalog
    validate(graph)
    validate_catalog(db,graph)
    courses=[n.get('config',{}) for n in graph['nodes'] if n['kind']=='course']
    if len(courses)!=1 or not courses[0].get('course_key'): raise ValueError('select exactly one course')
    c=courses[0]
    mode,feedback,_=policy(c)
    homework=mode in ('form','review')
    if not homework and feedback!='form': return {'resources':{},'status':'NOT_REQUIRED'}
    if os.getenv('CRM_GOOGLE_FORMS_ENABLED')!='1': raise PermissionError('Google Forms disabled')
    questions={}
    for enabled,kind,key in ((homework,'homework_form','homework_questions'),(feedback=='form','feedback_form','feedback_questions')):
        if not enabled: continue
        raw=c.get(key,'')
        if not isinstance(raw,str): raise ValueError('questions must be text')
        lines=[s.strip() for s in raw.splitlines() if s.strip()]
        if not 1<=len(lines)<=50 or any(len(s)>500 or s=='Код персонального звіту' for s in lines): raise ValueError('invalid '+key)
        questions[kind]=[{'title':s,'required':True} for s in lines]
    resources=provisioner(db,c['course_key'],row[0],confirm=True,homework=homework,feedback=feedback=='form')
    for kind,items in questions.items():
        configurer(db,c['course_key'],kind,items,confirm=True)
        publisher(db,c['course_key'],kind,confirm=True)
    return {'resources':resources,'status':'PREPARED'}
