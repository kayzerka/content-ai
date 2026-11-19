"""Standalone lesson methodology builder; independent of Telegram posts."""
# UNIVERSAL_GENERATION_ROUTER_V3
from services import generation_router_v3 as _gr_v3
from services.arcana_methodology_reference import append_arcana_reference, arcana_methodology_system_rules  # ARCANA_ROUTING_FIX_V1
from services.author_style import apply_author_style
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from openai import OpenAI
from services.tarot_knowledge_search import tarot_context

router = APIRouter(prefix="/api/methodologies", tags=["methodologies"])
DB = Path(__file__).resolve().parent.parent / "data" / "content.db"

class LessonRef(BaseModel):
    course_key: str
    lesson_no: int

class SaveBody(LessonRef):
    prompt: str = ""
    content: str = ""

class GenerateBody(LessonRef):
    prompt: str
    content: str = ""

def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS course_lesson_methodologies (
        course_key TEXT NOT NULL,
        lesson_no INTEGER NOT NULL,
        prompt TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL,
        PRIMARY KEY (course_key, lesson_no)
    )""")
    return con

# UNIFIED_METHODOLOGY_BRIDGE_V1
# One stable V2 document for each legacy lesson, with revision history.
def _unified_ensure(con):
    from routes.methodology_library_api import ensure
    ensure(con)
    con.execute("""CREATE TABLE IF NOT EXISTS methodology_legacy_links (
        course_key TEXT NOT NULL, lesson_no INTEGER NOT NULL,
        document_id TEXT NOT NULL UNIQUE,
        PRIMARY KEY(course_key, lesson_no))""")

def _unified_import(con, course_key, lesson_no, prompt, content):
    import uuid
    _unified_ensure(con)
    link=con.execute('SELECT document_id FROM methodology_legacy_links WHERE course_key=? AND lesson_no=?',(course_key,lesson_no)).fetchone()
    stamp=datetime.now(timezone.utc).isoformat()
    if link:
        did=link['document_id']
        old=con.execute('SELECT * FROM methodology_documents WHERE document_id=?',(did,)).fetchone()
        if old is None: raise RuntimeError('Linked V2 document missing: '+did)
        if old['archived_at']: raise RuntimeError('Linked V2 document archived: '+did)
        if old['prompt']==prompt and old['content']==content: return did
        rev=old['revision']+1
        con.execute('UPDATE methodology_documents SET prompt=?,content=?,revision=?,updated_at=? WHERE document_id=?',(prompt,content,rev,stamp,did))
        con.execute('INSERT INTO methodology_document_versions(document_id,revision,title,prompt,content,saved_at) VALUES (?,?,?,?,?,?)',(did,rev,old['title'],prompt,content,stamp))
        return did
    did=str(uuid.uuid4())
    lesson=con.execute('SELECT title FROM course_lessons WHERE course_key=? AND lesson_no=?',(course_key,lesson_no)).fetchone()
    title='Методичка · Урок '+str(lesson_no)
    if lesson and lesson['title']: title='Методичка · '+str(lesson['title'])[:220]
    con.execute("""INSERT INTO methodology_documents(document_id,course_key,lesson_no,title,prompt,content,revision,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,1,'draft',?,?)""",(did,course_key,lesson_no,title,prompt,content,stamp,stamp))
    con.execute('INSERT INTO methodology_document_versions(document_id,revision,title,prompt,content,saved_at) VALUES (?,?,?,?,?,?)',(did,1,title,prompt,content,stamp))
    con.execute('INSERT INTO methodology_legacy_links(course_key,lesson_no,document_id) VALUES (?,?,?)',(course_key,lesson_no,did))
    return did

def check_lesson(con, course_key, lesson_no):
    if not course_key.strip() or lesson_no < 1:
        raise HTTPException(422, "Invalid course or lesson")
    course = con.execute("SELECT 1 FROM course_projects WHERE course_key=?", (course_key,)).fetchone()
    if not course:
        raise HTTPException(404, "Course not found")
    lesson = con.execute("SELECT 1 FROM course_lessons WHERE course_key=? AND lesson_no=?", (course_key, lesson_no)).fetchone()
    if not lesson:
        raise HTTPException(404, "Lesson not found")

@router.post('/get')
def get_methodology(body: LessonRef):
    with connection() as con:
        check_lesson(con, body.course_key, body.lesson_no)
        _unified_ensure(con)
        linked=con.execute('SELECT d.prompt,d.content,d.updated_at FROM methodology_legacy_links l JOIN methodology_documents d ON d.document_id=l.document_id WHERE l.course_key=? AND l.lesson_no=? AND d.archived_at IS NULL',(body.course_key,body.lesson_no)).fetchone()
        if linked:
            return {'ok': True, 'methodology': dict(linked)}
        row = con.execute("SELECT prompt,content,updated_at FROM course_lesson_methodologies WHERE course_key=? AND lesson_no=?", (body.course_key,body.lesson_no)).fetchone()
        return {'ok': True, 'methodology': dict(row) if row else {'prompt':'','content':'','updated_at':None}}

@router.post('/save')
def save_methodology(body: SaveBody):
    with connection() as con:
        check_lesson(con, body.course_key, body.lesson_no)
        now = datetime.now(timezone.utc).isoformat()
        con.execute("""INSERT INTO course_lesson_methodologies (course_key,lesson_no,prompt,content,updated_at)
            VALUES (?,?,?,?,?) ON CONFLICT(course_key,lesson_no) DO UPDATE SET
            prompt=excluded.prompt,content=excluded.content,updated_at=excluded.updated_at""",
            (body.course_key,body.lesson_no,body.prompt,body.content,now))
        document_id=_unified_import(con,body.course_key,body.lesson_no,body.prompt,body.content)
        con.commit()
    return {'ok':True, 'updated_at':now, 'document_id':document_id}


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

# METHODOLOGY_MODES_PROD_V1
# Independent source-only generation; legacy expert generation remains untouched.
from pydantic import BaseModel as _ModesBaseModel
import re as _modes_re

class _ModesRequest(_ModesBaseModel):
    course_key: str
    lesson_no: int
    prompt: str
    content: str = ''
    generation_mode: str

def _modes_table(source):
    lines = source.splitlines()
    entries = []
    heading = None
    for line in lines:
        s = line.strip()
        match = _modes_re.match(r'^\*{0,2}(\d{1,2})\s+Аркан\s*[-–—]\s*(.+?)\*{0,2}$', s, _modes_re.I)
        if match and ('Аркан' in s or 'аркан' in s):
            number = int(match.group(1))
            if 1 <= number <= 22:
                if heading is not None:
                    entries.append(heading)
                name = match.group(2).strip(' *–—')
                heading = [number, name, []]
                continue
        if heading is not None and s and not s.startswith('```'):
            heading[2].append(s)
    if heading is not None:
        entries.append(heading)
    if len(entries) != 22 or sorted(x[0] for x in entries) != list(range(1, 23)) or any(not x[2] for x in entries):
        raise HTTPException(422, 'Для локальної таблиці потрібні всі 22 Аркани з темами у форматі «1 Аркан — Маг» та наступним рядком тем.')
    def cell(x):
        return x.replace('|', r'\|').replace('\n', ' ').strip()
    rows = ['# Кармічні теми всіх 22 Старших Арканів Таро', '', '| № | Назва Аркана | Кармічні теми |', '| --- | --- | --- |']
    for number, name, themes in sorted(entries):
        rows.append(f'| {number} | {cell(name)} | {cell(" ".join(themes))} |')
    return '\n'.join(rows)

@router.post('/generate-modes')
def _modes_generate(body: _ModesRequest):
    if body.generation_mode not in ('source_transform', 'table_local'):
        raise HTTPException(422, 'Unknown generation mode')
    with connection() as con:
        check_lesson(con, body.course_key, body.lesson_no)
    source = body.content.strip() or body.prompt.strip()
    if not source:
        raise HTTPException(422, 'Надай вихідний матеріал у промпті або полі тексту')
    if body.generation_mode == 'table_local':
        return {'ok': True, 'content': _modes_table(source), 'generation_mode': body.generation_mode}
    key = os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        raise HTTPException(503, 'OPENAI_API_KEY not configured')
    try:
        from openai import OpenAI
        model = os.getenv('METHODOLOGY_OPENAI_MODEL', 'gpt-5-mini')
        answer = OpenAI(api_key=key).chat.completions.create(
            model=model,
            messages=[
                {'role': 'system', 'content': 'Ти редактор наданого користувачем матеріалу. Працюй ТІЛЬКИ з наданим текстом. Не використовуй авторські джерела, зовнішні знання чи методології. Зберігай усі наведені факти та формулювання. Виконуй інструкцію користувача щодо формату. Відповідай тільки готовим Markdown без вступу.'},
                {'role': 'user', 'content': 'ЗАВДАННЯ:\n' + body.prompt + '\n\nВИХІДНИЙ МАТЕРІАЛ:\n' + source}
            ]
        )
        result = (answer.choices[0].message.content or '').strip()
        if not result:
            raise ValueError('Empty model response')
        return {'ok': True, 'content': result, 'generation_mode': body.generation_mode}
    except Exception as exc:
        raise HTTPException(502, 'Source transform failed: ' + type(exc).__name__) from exc

@router.post('/generate')
def generate_methodology(body: GenerateBody):
    if not body.prompt.strip():
        raise HTTPException(422, "Enter an AI prompt")
    with connection() as con:
        check_lesson(con, body.course_key, body.lesson_no)
        course = con.execute('SELECT title FROM course_projects WHERE course_key=?',(body.course_key,)).fetchone()
        lesson = con.execute('SELECT title,topic FROM course_lessons WHERE course_key=? AND lesson_no=?',(body.course_key,body.lesson_no)).fetchone()
    api_key = os.getenv('OPENAI_API_KEY','').strip()
    if not api_key:
        raise HTTPException(503, 'OPENAI_API_KEY not configured')
    query = ' '.join([str(course['title'] or ''),str(lesson['title'] or ''),str(lesson['topic'] or ''),body.prompt])
    # ARCANA_DEPTH_AND_SOURCE_V1: avoid cross-tradition contamination on full Arcana generation.
    # Keep existing local search for ordinary requests and editing.
    _arcana_candidate = __import__('re').search(
        r'(?i)(?:\bаркан\w*\s*(?:№\s*)?\d{1,2}\b|\b\d{1,2}\s*[-–.]?\s*(?:й|ий|го)?\s*аркан\b|\b\d{1,2}\s+енергі\w*)',
        body.prompt or ''
    )
    _full_arcana = bool(_arcana_candidate) and (
        not body.content.strip() or bool(__import__('re').search(
            r'(?i)(?:з\s+нуля|повн\w*\s+перегенер\w*|перегенер\w*\s+повн\w*|створ\w*\s+повн\w*\s+методичк\w*|згенер\w*\s+повн\w*\s+методичк\w*)',
            body.prompt or ''
        ))
    )
    _gr_ctx = _gr_v3.resolve_context(body.course_key, body.lesson_no) if _gr_v3.enabled() else None
    sources = '' if _gr_ctx is not None else ('' if _full_arcana else tarot_context(query))
    instructions = ('Створи навчальну методичку українською відповідно до промпту користувача. '
        'Не додавай непроханих філософських вступів або обмежень. '
        'Використовуй релевантні фрагменти локальної бази, якщо вони є. '
        'Не приписуй джерелу того, чого в ньому немає. '
        'Поверни лише текст методички в Markdown. Таблиці оформлюй Markdown-таблицями '
        'в потрібних місцях тексту, не окремими постами.')
    instructions += METHODOLOGY_PRESENTATION_RULES_V1
    user = f'Курс: {course["title"]}\nУрок: {lesson["title"]}\nТема: {lesson["topic"]}\n\nПРОМПТ:\n{body.prompt}'
    # ARCANA_DEPTH_AND_SOURCE_V1: explicit full regeneration takes precedence over populated editor.
    _full_request = bool(__import__('re').search(
        r'(?i)(?:\bз\s+нуля\b|повн\w*\s+перегенер\w*|перегенер\w*\s+повн\w*|створ\w*\s+повн\w*\s+методичк\w*|згенер\w*\s+повн\w*\s+методичк\w*)',
        body.prompt or ''
    ))
    _editing = bool(body.content.strip()) and not _full_request
    if _editing:
        user += '\n\nПОТОЧНИЙ ТЕКСТ ДЛЯ РЕДАГУВАННЯ:\n' + body.content
    if sources:
        user += '\n\nМАТЕРІАЛИ ЛОКАЛЬНОЇ БАЗИ:\n' + sources
    try:
        response = OpenAI(api_key=api_key).chat.completions.create(
            model=os.getenv('METHODOLOGY_OPENAI_MODEL','gpt-5-mini'),
            messages=(_gr_v3.messages(apply_author_style(instructions, content_type='methodology'), user, _gr_ctx) if _gr_ctx is not None else [{'role':'system','content':apply_author_style(instructions + '\n\n' + arcana_methodology_system_rules(partial=_editing), content_type='methodology')},{'role':'user','content':append_arcana_reference(user, context=[body.prompt, lesson['topic'], lesson['title'], course['title']], partial=_editing)}])
        )
        result = (response.choices[0].message.content or '').strip()
    except Exception as exc:
        raise HTTPException(502, f'AI generation failed: {type(exc).__name__}') from exc
    if not result:
        raise HTTPException(502, 'AI returned empty text')
    if _gr_ctx is not None:
        _gr_v3.record(_gr_ctx, body.prompt)
    # No automatic save: user reviews and clicks Save.
    return {'ok':True,'content':result, 'sources_found':bool(sources)}
