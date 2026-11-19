"""Local multi-document methodology library. Does not publish to Telegram."""
# UNIVERSAL_GENERATION_ROUTER_V3
from services import generation_router_v3 as _gr_v3
from services.arcana_methodology_reference import append_arcana_reference, arcana_methodology_system_rules  # ARCANA_ROUTING_FIX_V1
from services.author_style import apply_author_style
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from routes.methodology_api import connection, check_lesson

router = APIRouter(prefix="/api/methodology-library", tags=["methodology-library-v2"])


def now():
    return datetime.now(timezone.utc).isoformat()


def ensure(con):
    con.execute("""CREATE TABLE IF NOT EXISTS methodology_documents (
        document_id TEXT PRIMARY KEY,
        course_key TEXT NOT NULL,
        lesson_no INTEGER,
        title TEXT NOT NULL,
        prompt TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'draft',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        archived_at TEXT
    )""")
    con.execute("""CREATE INDEX IF NOT EXISTS idx_methodology_documents_course
        ON methodology_documents(course_key, lesson_no, archived_at, updated_at)""")
    con.execute("""CREATE TABLE IF NOT EXISTS methodology_document_versions (
        document_id TEXT NOT NULL,
        revision INTEGER NOT NULL,
        title TEXT NOT NULL,
        prompt TEXT NOT NULL,
        content TEXT NOT NULL,
        saved_at TEXT NOT NULL,
        PRIMARY KEY(document_id, revision),
        FOREIGN KEY(document_id) REFERENCES methodology_documents(document_id)
    )""")


def validate_scope(con, course_key, lesson_no):
    if not course_key or not course_key.strip():
        raise HTTPException(422, 'course_key is required')
    if lesson_no is not None:
        check_lesson(con, course_key, lesson_no)
    elif not con.execute('SELECT 1 FROM course_projects WHERE course_key=?', (course_key,)).fetchone():
        raise HTTPException(404, 'Course not found')


def get_doc(con, document_id, include_archived=False):
    ensure(con)
    row = con.execute('SELECT * FROM methodology_documents WHERE document_id=?', (document_id,)).fetchone()
    if row is None or (row['archived_at'] and not include_archived):
        raise HTTPException(404, 'Document not found')
    return row


class Scope(BaseModel):
    course_key: str
    lesson_no: Optional[int] = Field(default=None, ge=1)


class Create(Scope):
    title: str = Field(min_length=1, max_length=250)
    prompt: str = ''
    content: str = ''


class ListQuery(BaseModel):
    course_key: str
    lesson_no: Optional[int] = Field(default=None, ge=1)
    all_lessons: bool = True
    include_archived: bool = False


class Id(BaseModel):
    document_id: str


class Save(Id):
    expected_revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=250)
    prompt: str = ''
    content: str = ''


class Restore(Id):
    expected_revision: int = Field(ge=1)
    restore_revision: int = Field(ge=1)


# UNIFIED_METHODOLOGY_BRIDGE_V1
# V2 saves of a linked document remain visible in the legacy editor.
def _unified_mirror_to_legacy(con, document_id, prompt, content, timestamp):
    from routes.methodology_api import _unified_ensure
    _unified_ensure(con)
    link=con.execute('SELECT course_key,lesson_no FROM methodology_legacy_links WHERE document_id=?',(document_id,)).fetchone()
    if not link: return
    con.execute("""INSERT INTO course_lesson_methodologies(course_key,lesson_no,prompt,content,updated_at)
                   VALUES (?,?,?,?,?) ON CONFLICT(course_key,lesson_no) DO UPDATE SET
                   prompt=excluded.prompt,content=excluded.content,updated_at=excluded.updated_at""",
                (link['course_key'],link['lesson_no'],prompt,content,timestamp))

@router.post('/create')
def create(body: Create):
    with connection() as con:
        ensure(con)
        validate_scope(con, body.course_key, body.lesson_no)
        document_id = str(uuid.uuid4())
        timestamp = now()
        con.execute("""INSERT INTO methodology_documents
            (document_id,course_key,lesson_no,title,prompt,content,revision,status,created_at,updated_at)
            VALUES (?,?,?,?,?,?,1,'draft',?,?)""",
            (document_id,body.course_key,body.lesson_no,_ml_effective_title(body.title,body.prompt,body.content),body.prompt,body.content,timestamp,timestamp))
        con.execute("""INSERT INTO methodology_document_versions
            (document_id,revision,title,prompt,content,saved_at) VALUES (?,?,?,?,?,?)""",
            (document_id,1,_ml_effective_title(body.title,body.prompt,body.content),body.prompt,body.content,timestamp))
        con.commit()
        return {'ok': True, 'document_id': document_id, 'revision': 1}


@router.post('/list')
def list_documents(body: ListQuery):
    with connection() as con:
        ensure(con)
        validate_scope(con, body.course_key, body.lesson_no)
        from routes.methodology_api import _unified_import
        # Import existing legacy records once. Never overwrite linked V2 edits.
        existing=con.execute('SELECT course_key,lesson_no,prompt,content FROM course_lesson_methodologies WHERE course_key=?',(body.course_key,)).fetchall()
        for legacy in existing:
            if not con.execute('SELECT 1 FROM methodology_legacy_links WHERE course_key=? AND lesson_no=?',(legacy['course_key'],legacy['lesson_no'])).fetchone():
                _unified_import(con,legacy['course_key'],legacy['lesson_no'],legacy['prompt'],legacy['content'])
        con.commit()
        conditions = ['course_key=?']
        params = [body.course_key]
        if not body.all_lessons:
            conditions.append('lesson_no IS NULL' if body.lesson_no is None else 'lesson_no=?')
            if body.lesson_no is not None:
                params.append(body.lesson_no)
        if not body.include_archived:
            conditions.append('archived_at IS NULL')
        rows = con.execute("""SELECT document_id,course_key,lesson_no,title,revision,status,
            created_at,updated_at,archived_at FROM methodology_documents WHERE """
            + ' AND '.join(conditions) + ' ORDER BY updated_at DESC,document_id DESC', params).fetchall()
        return {'ok': True, 'documents': [dict(row) for row in rows]}


@router.post('/get')
def get(body: Id):
    with connection() as con:
        return {'ok': True, 'document': dict(get_doc(con, body.document_id, include_archived=True))}


@router.post('/save')
def save(body: Save):
    with connection() as con:
        old = get_doc(con, body.document_id)
        if old['revision'] != body.expected_revision:
            raise HTTPException(409, f"Revision conflict: current={old['revision']}")
        revision = old['revision'] + 1
        timestamp = now()
        cur = con.execute("""UPDATE methodology_documents SET title=?,prompt=?,content=?,
            revision=?,updated_at=? WHERE document_id=? AND revision=? AND archived_at IS NULL""",
            (_ml_effective_title(body.title,body.prompt,body.content),body.prompt,body.content,revision,timestamp,body.document_id,body.expected_revision))
        if cur.rowcount != 1:
            raise HTTPException(409, 'Document was changed by another request')
        con.execute("""INSERT INTO methodology_document_versions
            (document_id,revision,title,prompt,content,saved_at) VALUES (?,?,?,?,?,?)""",
            (body.document_id,revision,_ml_effective_title(body.title,body.prompt,body.content),body.prompt,body.content,timestamp))
        _unified_mirror_to_legacy(con,body.document_id,body.prompt,body.content,timestamp)
        con.commit()
        return {'ok': True, 'document_id': body.document_id, 'revision': revision}


@router.post('/versions')
def versions(body: Id):
    with connection() as con:
        get_doc(con, body.document_id, include_archived=True)
        rows = con.execute("""SELECT revision,title,saved_at FROM methodology_document_versions
            WHERE document_id=? ORDER BY revision DESC""", (body.document_id,)).fetchall()
        return {'ok': True, 'versions': [dict(row) for row in rows]}


@router.post('/version/get')
def version_get(body: Restore):
    with connection() as con:
        get_doc(con, body.document_id, include_archived=True)
        row = con.execute("""SELECT * FROM methodology_document_versions
            WHERE document_id=? AND revision=?""", (body.document_id,body.restore_revision)).fetchone()
        if not row:
            raise HTTPException(404, 'Version not found')
        return {'ok': True, 'version': dict(row)}


@router.post('/restore')
def restore(body: Restore):
    with connection() as con:
        old = get_doc(con, body.document_id)
        if old['revision'] != body.expected_revision:
            raise HTTPException(409, f"Revision conflict: current={old['revision']}")
        source = con.execute("""SELECT * FROM methodology_document_versions
            WHERE document_id=? AND revision=?""", (body.document_id,body.restore_revision)).fetchone()
        if not source:
            raise HTTPException(404, 'Version not found')
        revision = old['revision'] + 1
        timestamp = now()
        cur = con.execute("""UPDATE methodology_documents SET title=?,prompt=?,content=?,revision=?,updated_at=?
            WHERE document_id=? AND revision=? AND archived_at IS NULL""",
            (source['title'],source['prompt'],source['content'],revision,timestamp,body.document_id,body.expected_revision))
        if cur.rowcount != 1:
            raise HTTPException(409, 'Document was changed by another request')
        con.execute("""INSERT INTO methodology_document_versions
            (document_id,revision,title,prompt,content,saved_at) VALUES (?,?,?,?,?,?)""",
            (body.document_id,revision,source['title'],source['prompt'],source['content'],timestamp))
        _unified_mirror_to_legacy(con,body.document_id,source['prompt'],source['content'],timestamp)
        con.commit()
        return {'ok': True, 'document_id': body.document_id, 'revision': revision}


@router.post('/archive')
def archive(body: Id):
    with connection() as con:
        get_doc(con, body.document_id)
        con.execute('UPDATE methodology_documents SET archived_at=?,updated_at=? WHERE document_id=? AND archived_at IS NULL',
                    (now(),now(),body.document_id))
        con.commit()
        return {'ok': True, 'document_id': body.document_id}



# METHODOLOGY_DELETE_CONTROLS_V1
class DeleteRequest(Id):
    expected_revision: int = Field(ge=1)
    confirmation: str


@router.post('/unarchive')
def unarchive_document(body: Id):
    with connection() as con:
        row = get_doc(con, body.document_id, include_archived=True)
        if row['archived_at'] is None:
            return {'ok': True, 'document_id': body.document_id, 'already_active': True}
        timestamp = now()
        con.execute(
            'UPDATE methodology_documents SET archived_at=NULL,updated_at=? WHERE document_id=?',
            (timestamp, body.document_id))
        con.commit()
        return {'ok': True, 'document_id': body.document_id}


@router.post('/delete')
def delete_document(body: DeleteRequest):
    if body.confirmation != 'DELETE':
        raise HTTPException(422, 'Explicit deletion confirmation required')
    with connection() as con:
        from routes.methodology_api import _unified_ensure
        _unified_ensure(con)
        row = get_doc(con, body.document_id, include_archived=True)
        if row['revision'] != body.expected_revision:
            raise HTTPException(409, 'Document changed; reload before deleting')
        # For linked lessons, remove the old source as well: otherwise the
        # next library listing would silently re-import the deleted document.
        link = con.execute(
            'SELECT course_key,lesson_no FROM methodology_legacy_links WHERE document_id=?',
            (body.document_id,)).fetchone()
        if link:
            con.execute(
                'DELETE FROM course_lesson_methodologies WHERE course_key=? AND lesson_no=?',
                (link['course_key'], link['lesson_no']))
            con.execute(
                'DELETE FROM methodology_legacy_links WHERE document_id=?',
                (body.document_id,))
        con.execute('DELETE FROM methodology_document_versions WHERE document_id=?',
                    (body.document_id,))
        cur = con.execute('DELETE FROM methodology_documents WHERE document_id=? AND revision=?',
                          (body.document_id, body.expected_revision))
        if cur.rowcount != 1:
            raise HTTPException(409, 'Document changed; reload before deleting')
        con.commit()
        return {'ok': True, 'document_id': body.document_id,
                'legacy_source_removed': bool(link)}


# METHODOLOGY_LIBRARY_FEATURES_V2_20261023
# AI drafts are never automatically saved or published.
import os as _ml_os
from fastapi.responses import FileResponse as _MLFileResponse
from openai import OpenAI as _MLOpenAI
from services.tarot_knowledge_search import tarot_context as _ml_tarot_context
from services.methodology_pdf_service import render_pdf as _ml_render_pdf
from services.methodology_filename_service import effective_title as _ml_effective_title, filename as _ml_filename  # METHODOLOGY_UNIQUE_NAMES_V1

_ML_EXPORTS = Path(__file__).resolve().parent.parent / 'data' / 'methodology_library'

class MLGenerate(Id):
    prompt: str = Field(min_length=1)
    content: str = ''
    selection: str = ''
    mode: str = 'whole'
    generation_mode: str = 'expert_methodology'  # METHODOLOGY_LIBRARY_TWO_AI_MODES_V1

class MLPdf(Id):
    expected_revision: int = Field(ge=1)

def _ml_pdf_path(document_id, revision):
    try:
        safe_id = str(uuid.UUID(document_id))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(422, 'Invalid document ID')
    with connection() as con:
        doc = get_doc(con, safe_id, include_archived=True)
    course_dir = _ml_course_folder(doc['course_key'])
    lesson_dir = 'general' if doc['lesson_no'] is None else 'lesson_' + str(int(doc['lesson_no']))
    return _ML_EXPORTS / course_dir / lesson_dir / safe_id / ('revision_' + str(int(revision)) + '.pdf')


# METHODOLOGY_PRESENTATION_RULES_V1
METHODOLOGY_PRESENTATION_RULES_V1 = (
    "\n\nПРАВИЛА ОФОРМЛЕННЯ МЕТОДИЧКИ:\n"
    "1. Якщо інформацію доцільно порівняти, класифікувати або розкласти за етапами, "
    "подавай її у справжній Markdown-таблиці без блоку коду. "
    "Таблиця має мати рядок заголовків, рядок розділювачів (наприклад |---|---|) "
    "та однакову кількість колонок у кожному рядку. "
    "Не створюй таблицю там, де звичайний текст зрозуміліший.\n"
    "2. Використовуй локальні матеріали як внутрішню базу знань, але НЕ виводь "
    "у результаті назви файлів, назви PDF, шляхи, URL, посилання, номери сторінок, "
    "бібліографічні позначки, виноски, цитування джерел або розділ 'Джерела'. "
    "Не пиши фрази на кшталт 'згідно з файлом' чи '(с. 85)'. "
    "Це стосується і підписів таблиць.\n"
    "3. Зберігай зміст, фактичну точність та існуючі Markdown-позначки зображень "
    "на кшталт ![...](tarot://...). Не вигадуй даних, яких немає в матеріалах. "
    "У режимі редагування фрагмента повертай лише відредагований фрагмент.\n"
    # METHODOLOGY_NO_HOMEWORK_V1
    "4. НЕ створюй домашні завдання у методичці: не додавай розділів "
    "«Домашнє завдання», «Завдання додому», «Самостійна робота вдома», "
    "«Після уроку» або списків вправ, які учень має виконати поза заняттям. "
    "Домашні завдання генеруються окремим механізмом. "
    "Можна залишати пояснення, приклади й практичні вправи безпосередньо "
    "для проведення заняття, якщо вони потрібні за змістом. "
    "Під час редагування наявного тексту прибирай блоки домашніх завдань, "
    "не змінюючи інші розділи без потреби.\n"
)

@router.post('/ai/generate')
def ml_ai_generate(body: MLGenerate):
    if body.mode not in ('whole', 'selection'):
        raise HTTPException(422, 'Invalid AI mode')
    if body.mode == 'selection' and not body.selection.strip():
        raise HTTPException(422, 'Select a section of text first')
    if body.generation_mode not in ('source_transform', 'expert_methodology'):
        raise HTTPException(422, 'Unknown generation mode')
    if body.generation_mode == 'source_transform':
        # Validate the V2 document, but do not invoke the Arcana expert resolver.
        with connection() as con:
            get_doc(con, body.document_id)
        source = body.selection if body.mode == 'selection' else body.content
        if not source.strip():
            raise HTTPException(422, 'Додай вихідний текст у поле методички або виділи фрагмент')
        key = _ml_os.getenv('OPENAI_API_KEY', '').strip()
        if not key:
            raise HTTPException(503, 'OPENAI_API_KEY not configured')
        system = (
            'Ти редактор наданого користувачем українського тексту. '
            'Працюй ТІЛЬКИ з вихідним матеріалом. Не використовуй авторські джерела, '
            'експертні правила, зовнішні знання чи пошук. Не додавай нових фактів. '
            'Виконуй інструкцію користувача: зокрема створюй коректні Markdown-таблиці '
            'з однаковою кількістю колонок у кожному рядку, якщо це потрібно. '
            'Зберігай зміст та факти. Поверни тільки готовий Markdown без пояснень. '
            'Якщо редагуєш виділення, поверни лише відредагований фрагмент.'
        )
        user = ('ЗАВДАННЯ:\n' + body.prompt + '\n\nВИХІДНИЙ ТЕКСТ:\n' + source)
        try:
            response = _MLOpenAI(api_key=key).chat.completions.create(
                model=_ml_os.getenv('METHODOLOGY_OPENAI_MODEL', 'gpt-5-mini'),
                messages=[{'role':'system','content':system}, {'role':'user','content':user}]
            )
            generated = (response.choices[0].message.content or '').strip()
        except Exception as exc:
            raise HTTPException(502, 'Source-only generation failed: '+type(exc).__name__) from exc
        if not generated:
            raise HTTPException(502, 'AI returned empty text')
        return {'ok':True,'content':generated,'sources_found':False,
                'mode':body.mode,'generation_mode':body.generation_mode,'saved':False}
    with connection() as con:
        doc = dict(get_doc(con, body.document_id))
        course = con.execute('SELECT title,methodology_context FROM course_projects WHERE course_key=?',
                             (doc['course_key'],)).fetchone()
        lesson = None
        if doc['lesson_no'] is not None:
            lesson = con.execute('SELECT title,topic FROM course_lessons WHERE course_key=? AND lesson_no=?',
                                 (doc['course_key'], doc['lesson_no'])).fetchone()
    key = _ml_os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        raise HTTPException(503, 'OPENAI_API_KEY not configured')
    course_title = str(course['title'] or '') if course else doc['course_key']
    course_rules = str(course['methodology_context'] or '') if course else ''
    lesson_title = str(lesson['title'] or '') if lesson else ''
    lesson_topic = str(lesson['topic'] or '') if lesson else ''
    query = ' '.join([course_title, lesson_title, lesson_topic, doc['title'], body.prompt])
    _gr_ctx = _gr_v3.resolve_context(doc['course_key'], doc['lesson_no']) if _gr_v3.enabled() else None
    try:
        sources = '' if _gr_ctx is not None else _ml_tarot_context(query)
    except Exception as exc:
        raise HTTPException(502, 'Local source search failed: '+type(exc).__name__) from exc
    system = (
        'Ти редактор навчальних методичок українською. Поверни лише Markdown. '
        'Дотримуйся методології курсу, наведених джерел і вимог користувача. '
        'Не вигадуй джерела та факти. Використовуй Markdown-таблиці за потреби. '
        'Не додавай Telegram-пости, технічні пояснення чи вступ про роботу AI.'
    )
    system += METHODOLOGY_PRESENTATION_RULES_V1
    user = ('КУРС: '+course_title+'\n'
            'НАЗВА ДОКУМЕНТА: '+doc['title']+'\n'
            'УРОК: '+(lesson_title or 'Загальний документ курсу')+'\n'
            'ТЕМА: '+lesson_topic+'\n'
            'МЕТОДОЛОГІЯ КУРСУ:\n'+course_rules+'\n\n'
            'ЗАВДАННЯ:\n'+body.prompt+'\n\n')
    if body.mode == 'selection':
        user += ('Перепиши ТІЛЬКИ вибраний фрагмент. Не повертай весь документ.\n\n'
                 'ВИБРАНИЙ ФРАГМЕНТ:\n'+body.selection+'\n\n'
                 'КОНТЕКСТ ДОКУМЕНТА:\n'+body.content[:30000]+'\n\n')
    else:
        user += 'ПОТОЧНИЙ ТЕКСТ ДОКУМЕНТА:\n'+body.content+'\n\n'
    if sources:
        user += 'ЛОКАЛЬНІ ДЖЕРЕЛА:\n'+str(sources)+'\n'
    try:
        response = _MLOpenAI(api_key=key).chat.completions.create(
            model=_ml_os.getenv('METHODOLOGY_OPENAI_MODEL', 'gpt-5-mini'),
            messages=(_gr_v3.messages(apply_author_style(system, content_type='methodology'), user, _gr_ctx) if _gr_ctx is not None else [{'role':'system','content':apply_author_style(system + '\n\n' + arcana_methodology_system_rules(partial=body.mode == 'selection'), content_type='methodology')},{'role':'user','content':append_arcana_reference(user, context=[body.prompt, doc['title'], lesson_topic, lesson_title, course_title], partial=body.mode == 'selection')}])
        )
        generated = (response.choices[0].message.content or '').strip()
    except Exception as exc:
        raise HTTPException(502, 'AI generation failed: '+type(exc).__name__) from exc
    if not generated:
        raise HTTPException(502, 'AI returned empty text')
    if _gr_ctx is not None:
        _gr_v3.record(_gr_ctx, body.prompt)
    return {'ok': True, 'content': generated, 'sources_found': bool(sources) or bool(_gr_ctx and _gr_ctx['sources']),
            'mode': body.mode, 'saved': False}

@router.post('/pdf/export')
def ml_pdf_export(body: MLPdf):
    with connection() as con:
        doc = dict(get_doc(con, body.document_id))
    if doc['revision'] != body.expected_revision:
        raise HTTPException(409, 'Document revision changed; save/reload before PDF export')
    if not doc['content'].strip():
        raise HTTPException(422, 'Cannot export an empty document')
    output = _ml_pdf_path(doc['document_id'], doc['revision'])
    try:
        _ml_render_pdf(doc['content'], _ml_effective_title(doc['title'], doc['prompt'], doc['content']), output)
    except Exception as exc:
        raise HTTPException(500, 'PDF generation failed: '+type(exc).__name__) from exc
    return {'ok':True, 'revision':doc['revision'],
            'download_url':'/api/methodology-library/pdf/download/'+doc['document_id']+'/'+str(doc['revision'])}



# METHODOLOGY_LIBRARY_DRIVE_INDEPENDENT_V1
class MLDrive(MLPdf):
    public: bool = False


@router.post('/drive/upload')
def ml_drive_upload(body: MLDrive):
    from pathlib import Path as _DrivePath
    import shutil as _drive_shutil
    from services.methodology_drive_service import upload as _drive_upload

    with connection() as con:
        doc = dict(get_doc(con, body.document_id))
    if doc['revision'] != body.expected_revision:
        raise HTTPException(409, 'Document revision changed; save/reload before Drive upload')
    if not str(doc['content'] or '').strip():
        raise HTTPException(422, 'Cannot upload an empty document')

    # Render exactly this document and this revision. Never read the legacy lesson record.
    ml_pdf_export(MLPdf(document_id=doc['document_id'], expected_revision=doc['revision']))
    original_path = _ml_pdf_path(doc['document_id'], doc['revision'])
    if not original_path.is_file():
        raise HTTPException(500, 'PDF was not created')

    # Unique Drive filename per document/revision; preserve the original local PDF.
    safe_name = _ml_filename(doc['title'], doc['prompt'], doc['content'], revision=doc['revision'])
    stem = _DrivePath(safe_name).stem
    drive_name = stem + '_' + doc['document_id'][:8] + '_v' + str(doc['revision']) + '.pdf'
    staged = original_path.with_name(drive_name)
    try:
        _drive_shutil.copy2(original_path, staged)
        result = _drive_upload(
            staged, doc['course_key'],
            doc['lesson_no'] if doc['lesson_no'] is not None else 0,
            existing_id=None, public=body.public,
        )
    except Exception as exc:
        raise HTTPException(503, 'Google Drive unavailable: ' + type(exc).__name__ + ': ' + str(exc)) from exc
    finally:
        staged.unlink(missing_ok=True)
    if not result.get('drive_url'):
        raise HTTPException(502, 'Drive upload did not return a URL')
    return {'ok': True, 'document_id': doc['document_id'],
            'revision': doc['revision'], **result}

@router.get('/pdf/download/{document_id}/{revision}')
def ml_pdf_download(document_id: str, revision: int):
    if revision < 1:
        raise HTTPException(422, 'Invalid revision')
    with connection() as con:
        get_doc(con, document_id, include_archived=True)
        exists = con.execute('SELECT title,prompt,content FROM methodology_document_versions WHERE document_id=? AND revision=?',
                             (document_id, revision)).fetchone()
    if not exists:
        raise HTTPException(404, 'Revision not found')
    path = _ml_pdf_path(document_id, revision)
    if not path.is_file():
        raise HTTPException(404, 'PDF not generated yet')
    filename = _ml_filename(exists['title'], exists['prompt'], exists['content'], revision=revision)
    return _MLFileResponse(str(path), media_type='application/pdf', filename=filename)

# METHODOLOGY_UNIFIED_LOCAL_PDF_V3
import hashlib as _ml_pdf_hashlib

def _ml_course_folder(course_key):
    return 'course_' + _ml_pdf_hashlib.sha256(str(course_key).encode('utf-8')).hexdigest()[:12]


# TAROT_MAJOR_PICKER_V1_20261023
# Read-only access to the 22 verified local cards; no filesystem paths accepted from clients.
from fastapi.responses import FileResponse as _TarotFileResponse
from pathlib import Path as _TarotPath

_TAROT_MAJOR_NAMES = (
    'fool','magician','high_priestess','empress','emperor','hierophant','lovers',
    'chariot','strength','hermit','wheel_of_fortune','justice','hanged_man',
    'death','temperance','devil','tower','star','moon','sun','judgement','world'
)
_TAROT_MAJOR_UA = (
    'Дурень','Маг','Верховна Жриця','Імператриця','Імператор','Ієрофант',
    'Закохані','Колісниця','Сила','Відлюдник','Колесо Фортуни','Справедливість',
    'Повішений','Смерть','Помірність','Диявол','Вежа','Зірка','Місяць','Сонце','Суд','Світ'
)
_TAROT_MAJOR_DIR = _TarotPath(__file__).resolve().parent.parent / 'data' / 'tarot_images' / 'major'
_TAROT_MAJOR_FILES = {f'{i:02d}_{name}.jpg': (i, _TAROT_MAJOR_UA[i]) for i, name in enumerate(_TAROT_MAJOR_NAMES)}

@router.get('/tarot/major')
def tarot_major_list():
    return {'ok': True, 'cards': [
        {'number': n, 'title': title, 'filename': filename,
         'url': '/api/methodology-library/tarot/major/' + filename}
        for filename, (n, title) in _TAROT_MAJOR_FILES.items()
        if (_TAROT_MAJOR_DIR / filename).is_file()
    ]}

@router.get('/tarot/major/{filename}')
def tarot_major_image(filename: str):
    if filename not in _TAROT_MAJOR_FILES:
        raise HTTPException(404, 'Unknown arcana image')
    path = _TAROT_MAJOR_DIR / filename
    if not path.is_file():
        raise HTTPException(404, 'Arcana image missing')
    return _TarotFileResponse(str(path), media_type='image/jpeg', filename=filename)
