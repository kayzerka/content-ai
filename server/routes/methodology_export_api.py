"""PDF export and optional Drive sync for saved methodologies."""
import sqlite3, hashlib, re
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from routes.methodology_api import connection, check_lesson
from services.methodology_pdf_service import render_pdf
from services.methodology_filename_service import filename as _method_filename, effective_title as _method_effective_title  # METHODOLOGY_UNIQUE_NAMES_V1

router=APIRouter(prefix='/api/methodologies',tags=['methodology-exports'])
DATA=Path(__file__).resolve().parent.parent/'data'
EXPORTS=DATA/'methodology_library'

class Ref(BaseModel):
    course_key:str
    lesson_no:int

class DriveRequest(Ref):
    public:bool=False

def ensure(con):
    con.execute('''CREATE TABLE IF NOT EXISTS methodology_pdf_exports (
        course_key TEXT NOT NULL, lesson_no INTEGER NOT NULL,
        sha256 TEXT NOT NULL, pdf_path TEXT NOT NULL,
        drive_file_id TEXT, drive_url TEXT, updated_at TEXT NOT NULL,
        PRIMARY KEY(course_key,lesson_no))''')

def safe(value):
    return re.sub(r'[^a-zA-Z0-9_-]+','_',value)[:90].strip('_') or 'course'

def get_saved(con,req):
    check_lesson(con,req.course_key,req.lesson_no)
    row=con.execute('SELECT content,prompt FROM course_lesson_methodologies WHERE course_key=? AND lesson_no=?',(req.course_key,req.lesson_no)).fetchone()
    if not row or not row['content'].strip():
        raise HTTPException(422,'Save nonempty methodology before PDF export')
    title=con.execute('SELECT title FROM course_lessons WHERE course_key=? AND lesson_no=?',(req.course_key,req.lesson_no)).fetchone()
    return row['content'], (title['title'] if title else f'Урок {req.lesson_no}'), (row['prompt'] or '')

def export(req):
    with connection() as con:
        ensure(con)
        content,title,prompt=get_saved(con,req)  # METHODOLOGY_PDF_COVER_TITLE_V2
        path=EXPORTS/_pdf_course_folder(req.course_key)/f'lesson_{req.lesson_no}'/'legacy_editor'/_method_filename(title, prompt=prompt, content=content, unique=True)
        try: meta=render_pdf(content,_method_effective_title(title,prompt,content),path)
        except Exception as exc: raise HTTPException(500,f'PDF render error: {type(exc).__name__}: {exc}') from exc
        old=con.execute('SELECT sha256,drive_file_id,drive_url FROM methodology_pdf_exports WHERE course_key=? AND lesson_no=?',(req.course_key,req.lesson_no)).fetchone()
        same=bool(old and old['sha256']==meta['sha256'])
        con.execute('''INSERT INTO methodology_pdf_exports(course_key,lesson_no,sha256,pdf_path,drive_file_id,drive_url,updated_at)
        VALUES (?,?,?,?,?,?,?) ON CONFLICT(course_key,lesson_no) DO UPDATE SET
        sha256=excluded.sha256,pdf_path=excluded.pdf_path,
        drive_file_id=excluded.drive_file_id,drive_url=excluded.drive_url,updated_at=excluded.updated_at''',
        (req.course_key,req.lesson_no,meta['sha256'],str(path),old['drive_file_id'] if same else None,old['drive_url'] if same else None,datetime.now(timezone.utc).isoformat()))
        con.commit()
        return path,meta

@router.post('/pdf/export')
def pdf_export(req:Ref):
    path,meta=export(req)
    return {'ok':True,'bytes':meta['bytes'],'sha256':meta['sha256'],'download_url':f'/api/methodologies/pdf/download?course_key={req.course_key}&lesson_no={req.lesson_no}'}

@router.get('/pdf/download')
def pdf_download(course_key:str,lesson_no:int):
    req=Ref(course_key=course_key,lesson_no=lesson_no)
    with connection() as con:
        ensure(con); get_saved(con,req)
        row=con.execute('SELECT pdf_path FROM methodology_pdf_exports WHERE course_key=? AND lesson_no=?',(course_key,lesson_no)).fetchone()
    if not row or not Path(row['pdf_path']).is_file(): raise HTTPException(404,'Generate PDF first')
    return FileResponse(row['pdf_path'],media_type='application/pdf',filename=Path(row['pdf_path']).name)

@router.post('/drive/upload')
def drive_upload(req:DriveRequest):
    path,meta=export(req)
    with connection() as con:
        ensure(con)
        row=con.execute('SELECT drive_file_id FROM methodology_pdf_exports WHERE course_key=? AND lesson_no=?',(req.course_key,req.lesson_no)).fetchone()
        existing=row['drive_file_id'] if row else None
    try:
        from services.methodology_drive_service import upload
        result=upload(path,req.course_key,req.lesson_no,existing_id=None,public=req.public)
    except Exception as exc:
        raise HTTPException(503,f'Google Drive unavailable: {type(exc).__name__}: {exc}') from exc
    with connection() as con:
        ensure(con)
        con.execute('UPDATE methodology_pdf_exports SET drive_file_id=?,drive_url=? WHERE course_key=? AND lesson_no=?',(result['drive_file_id'],result['drive_url'],req.course_key,req.lesson_no))
        con.commit()
    return {'ok':True,**result}

@router.post('/drive/status')
def drive_status(req:Ref):
    with connection() as con:
        ensure(con); check_lesson(con,req.course_key,req.lesson_no)
        row=con.execute('SELECT drive_file_id,drive_url FROM methodology_pdf_exports WHERE course_key=? AND lesson_no=?',(req.course_key,req.lesson_no)).fetchone()
    return {'ok':True,'connected':(DATA/'methodology_google_token.json').is_file(),'drive_file_id':row['drive_file_id'] if row else None,'drive_url':row['drive_url'] if row else None}


# METHODOLOGY_UNIFIED_LOCAL_PDF_V3
import hashlib as _pdf_hashlib

def _pdf_course_folder(course_key):
    # Deterministic ASCII folder, collision-resistant and path traversal safe.
    key = str(course_key)
    digest = _pdf_hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]
    return 'course_' + digest
