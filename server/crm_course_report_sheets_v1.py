"""Managed sheet projection; never append blindly or export report tokens."""
import json
from crm_google_forms_auth_v1 import service

HEADER=['ID відповіді','ID замовлення','ID студента','Урок','Оновлено','Запитання та відповіді']

def export_reports(db,form_id,*,sheets=None):
    resource=db.execute("""SELECT s.remote_id FROM crm_course_google_resources_v1 f
        JOIN crm_course_google_resources_v1 s ON s.course_key=f.course_key
        AND s.kind=CASE f.kind WHEN 'homework_form' THEN 'homework_sheet' WHEN 'feedback_form' THEN 'feedback_sheet' END
        WHERE f.remote_id=? AND f.status='READY' AND s.status='READY'""",(form_id,)).fetchall()
    if len(resource)!=1 or not resource[0][0]: raise ValueError('unique ready sheet required')
    rows=[HEADER]
    for r in db.execute("""SELECT a.response_id,r.order_id,o.contact_id,r.lesson_no,a.submitted_at,a.answers_json
        FROM crm_course_report_answers_v1 a JOIN crm_course_report_receipts_v1 r
        ON r.form_id=a.form_id AND r.response_id=a.response_id
        JOIN crm_orders o ON o.id=r.order_id WHERE a.form_id=? ORDER BY a.response_id""",(form_id,)):
        answers=json.loads(r[5])
        rows.append([str(r[0]),str(r[1]),str(r[2]),r[3],r[4],json.dumps(answers,ensure_ascii=False)])
    api=(sheets or service('sheets','v4')).spreadsheets()
    sid=resource[0][0]
    meta=api.get(spreadsheetId=sid,fields='sheets(properties(sheetId,title,gridProperties))').execute()
    tabs=meta.get('sheets',[])
    if len(tabs)!=1: raise ValueError('dedicated single-tab sheet required')
    p=tabs[0]['properties']
    title="'"+p['title'].replace("'","''")+"'"
    values=api.values()
    old=values.get(spreadsheetId=sid,range=title+'!A:F').execute().get('values',[])
    if old and old[0]!=HEADER: raise ValueError('unmanaged sheet content')
    if len(old)>len(rows): rows.extend([['']*6 for _ in range(len(old)-len(rows))])
    grid=p['gridProperties']
    if grid['rowCount']<len(rows) or grid['columnCount']<6:
        api.batchUpdate(spreadsheetId=sid,body={'requests':[{'updateSheetProperties':{'properties':{'sheetId':p['sheetId'],'gridProperties':{'rowCount':max(grid['rowCount'],len(rows)),'columnCount':max(grid['columnCount'],6)}},'fields':'gridProperties(rowCount,columnCount)'}}]}).execute()
    values.update(spreadsheetId=sid,range=title+'!A1',valueInputOption='RAW',body={'values':rows}).execute()
    return sum(bool(r[0]) for r in rows[1:])
