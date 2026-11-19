"""Optional Google Drive sync. Local PDFs work without credentials."""
from pathlib import Path
import os, json

ROOT=Path(__file__).resolve().parent.parent
CREDS=ROOT/'data'/'methodology_google_client.json'
TOKEN=ROOT/'data'/'methodology_google_token.json'
SCOPES=['https://www.googleapis.com/auth/drive.file']

def credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    if not TOKEN.exists():
        raise RuntimeError('Google Drive is not connected. Run scripts/connect_methodology_drive.py')
    c=Credentials.from_authorized_user_file(str(TOKEN),SCOPES)
    if c.expired and c.refresh_token:
        c.refresh(Request()); TOKEN.write_text(c.to_json()); os.chmod(TOKEN,0o600)
    if not c.valid: raise RuntimeError('Google Drive credentials expired; reconnect')
    return c

def drive_service():
    from googleapiclient.discovery import build
    return build('drive','v3',credentials=credentials(),cache_discovery=False)

def _folder(s,name,parent=None):
    escaped=name.replace('\\','\\\\').replace("'","\\'")
    q=f"name = '{escaped}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    if parent: q+=f" and '{parent}' in parents"
    r=s.files().list(q=q,fields='files(id,name),nextPageToken',pageSize=100).execute()
    if r.get('files'): return r['files'][0]['id']
    body={'name':name,'mimeType':'application/vnd.google-apps.folder'}
    if parent: body['parents']=[parent]
    return s.files().create(body=body,fields='id').execute()['id']

def upload(pdf_path,course_key,lesson_no, existing_id=None, public=False):
    from googleapiclient.http import MediaFileUpload
    s=drive_service()
    root=_folder(s,'Регресолог — Методички')
    course=_folder(s,str(course_key),root)
    lesson=_folder(s,f'Урок {lesson_no}',course)
    p=Path(pdf_path)
    media=MediaFileUpload(str(p),mimetype='application/pdf',resumable=True)
    # METHODOLOGY_UNIQUE_NAMES_V1: never overwrite an older Drive PDF.
    r=s.files().create(body={'name':p.name,'parents':[lesson]},media_body=media,fields='id,webViewLink').execute()
    if public:
        s.permissions().create(fileId=r['id'],body={'type':'anyone','role':'reader'},fields='id').execute()
    return {'drive_file_id':r['id'],'drive_url':r.get('webViewLink') or f'https://drive.google.com/file/d/{r["id"]}/view','folder_id':lesson}
