"""Provision course-scoped Drive resources. Explicit authorization only."""
from crm_google_forms_auth_v1 import service

def provision(db,course_key,title,*,confirm=False,drive=None,homework=False,feedback=False):
    if confirm is not True: raise PermissionError('explicit provisioning confirmation required')
    if db.in_transaction: raise ValueError('independent transaction required')
    if not course_key or not title.strip(): raise ValueError('course identity required')
    if type(homework) is not bool or type(feedback) is not bool: raise ValueError('boolean report options required')
    if not homework and not feedback: return {}
    drive=drive or service('drive','v3')
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_google_resources_v1(
        course_key TEXT NOT NULL,kind TEXT NOT NULL,remote_id TEXT,status TEXT NOT NULL,
        PRIMARY KEY(course_key,kind))""")
    db.commit()
    def create(kind,name,mime,parent=None):
        db.execute('BEGIN IMMEDIATE')
        try:
            row=db.execute("SELECT remote_id,status FROM crm_course_google_resources_v1 WHERE course_key=? AND kind=?",(course_key,kind)).fetchone()
            if row:
                if row[1]!='READY': raise RuntimeError('remote creation requires reconciliation')
                db.commit()
                return row[0]
            db.execute("INSERT INTO crm_course_google_resources_v1 VALUES(?,?,NULL,'CREATING')",(course_key,kind))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        body={'name':name,'mimeType':mime,'appProperties':{'content_ai_course':course_key,'content_ai_kind':kind}}
        if parent: body['parents']=[parent]
        result=drive.files().create(body=body,fields='id').execute()
        remote=result['id']
        with db:
            db.execute("UPDATE crm_course_google_resources_v1 SET remote_id=?,status='READY' WHERE course_key=? AND kind=?",(remote,course_key,kind))
        return remote
    folder=create('folder',title,'application/vnd.google-apps.folder')
    result={'folder':folder}
    for kind,name,mime in (
        ('homework_form','Звіт про домашні завдання','form'),
        ('homework_sheet','Відповіді — домашні завдання','spreadsheet'),
        ('feedback_form','Підсумковий зворотний зв’язок','form'),
        ('feedback_sheet','Відповіді — зворотний зв’язок','spreadsheet')):
        if kind.startswith('homework_') and not homework: continue
        if kind.startswith('feedback_') and not feedback: continue
        result[kind]=create(kind,name,'application/vnd.google-apps.'+mime,folder)
    return result
