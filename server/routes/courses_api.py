from services.author_style import apply_author_style
import os
import re
import json
import uuid
import mimetypes
import shutil
import sqlite3
import ssl
import urllib.request
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Optional, List

from openai import OpenAI
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Header
from pydantic import BaseModel
from openpyxl import Workbook, load_workbook
from services.tarot_knowledge_search import tarot_context

# UNIVERSAL_GENERATION_BRIDGE_V2
from services.generation_registry_bridge_v2 import sync_course as _gp_sync_course, sync_lesson as _gp_sync_lesson

router = APIRouter(prefix="/api/courses", tags=["courses"])

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BACKUP_DIR = BASE_DIR / "backups" / "courses"
UPLOAD_DIR = BASE_DIR / "uploads" / "courses"
DB_PATH = DATA_DIR / "content.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def slugify(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-zA-Z0-9а-яА-ЯіїєґІЇЄҐ_-]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value or f"course_{int(datetime.utcnow().timestamp())}"


def db() -> sqlite3.Connection:
    con = sqlite3.connect(str(DB_PATH), timeout=30)
    con.row_factory = sqlite3.Row
    ensure_schema(con)
    return con


def ensure_schema(con: sqlite3.Connection):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS course_projects (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT UNIQUE NOT NULL,
      title TEXT NOT NULL,
      description TEXT,
      telegram_chat_id TEXT,
      telegram_channel_url TEXT,
      ai_system_prompt TEXT,
      methodology_context TEXT,
      status TEXT DEFAULT 'draft',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS course_lessons (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT NOT NULL,
      lesson_no INTEGER NOT NULL,
      title TEXT,
      topic TEXT,
      ai_prompt TEXT,
      lecture_text TEXT,
      lecture_parts_json TEXT,
      telegram_post_text TEXT,
      status TEXT DEFAULT 'draft',
      published_at TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(course_key, lesson_no)
    );

    -- LESSON_PARTS_V1
    CREATE TABLE IF NOT EXISTS course_lesson_parts (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT NOT NULL,
      lesson_no INTEGER NOT NULL,
      part_no INTEGER NOT NULL,
      title TEXT,
      topic TEXT,
      ai_prompt TEXT,
      lecture_text TEXT,
      lecture_parts_json TEXT,
      telegram_post_text TEXT,
      status TEXT DEFAULT 'draft',
      published_at TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(course_key, lesson_no, part_no)
    );

    -- LESSON_SPECIAL_POSTS_V1
    CREATE TABLE IF NOT EXISTS course_lesson_special_posts (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT NOT NULL,
      lesson_no INTEGER NOT NULL,
      post_type TEXT NOT NULL,
      ai_prompt TEXT,
      telegram_post_text TEXT,
      status TEXT DEFAULT 'draft',
      telegram_message_id TEXT,
      published_at TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(course_key, lesson_no, post_type)
    );

    CREATE TABLE IF NOT EXISTS course_assets (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT NOT NULL,
      lesson_no INTEGER NOT NULL,
      asset_type TEXT,
      file_name TEXT,
      file_path TEXT,
      mime_type TEXT,
      size_bytes INTEGER,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS course_publications (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course_key TEXT NOT NULL,
      lesson_no INTEGER NOT NULL,
      telegram_chat_id TEXT,
      telegram_message_id TEXT,
      status TEXT,
      error TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # LESSON_PARTS_V1 — backward-compatible migrations
    asset_cols = {
        r["name"] for r in con.execute("PRAGMA table_info(course_assets)").fetchall()
    }
    if "part_no" not in asset_cols:
        con.execute(
            "ALTER TABLE course_assets ADD COLUMN part_no INTEGER NOT NULL DEFAULT 1"
        )

    # ASSET_STORAGE_V2
    # Physical files remain supported for backward compatibility.
    # DB-backed assets do not require persistent filesystem storage.
    asset_cols = {
        r["name"] for r in con.execute("PRAGMA table_info(course_assets)").fetchall()
    }

    if "storage_type" not in asset_cols:
        con.execute(
            "ALTER TABLE course_assets ADD COLUMN storage_type TEXT NOT NULL DEFAULT 'file'"
        )

    if "content_json" not in asset_cols:
        con.execute(
            "ALTER TABLE course_assets ADD COLUMN content_json TEXT"
        )

    if "source_url" not in asset_cols:
        con.execute(
            "ALTER TABLE course_assets ADD COLUMN source_url TEXT"
        )

    # SEMANTIC_LECTURE_PARTS_V1_MIGRATION
    for _table in ("course_lessons", "course_lesson_parts"):
        _cols = {
            r["name"]
            for r in con.execute(
                f"PRAGMA table_info({_table})"
            ).fetchall()
        }

        if "lecture_parts_json" not in _cols:
            con.execute(
                f"ALTER TABLE {_table} "
                "ADD COLUMN lecture_parts_json TEXT"
            )

    publication_cols = {
        r["name"] for r in con.execute("PRAGMA table_info(course_publications)").fetchall()
    }
    if "part_no" not in publication_cols:
        con.execute(
            "ALTER TABLE course_publications ADD COLUMN part_no INTEGER NOT NULL DEFAULT 1"
        )

    con.commit()

    cols = {
        row["name"]
        for row in con.execute(
            "PRAGMA table_info(course_projects)"
        ).fetchall()
    }

    if "methodology_context" not in cols:
        con.execute(
            "ALTER TABLE course_projects "
            "ADD COLUMN methodology_context TEXT"
        )
        con.commit()


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def export_all_to_backup() -> Dict[str, Any]:
    with db() as con:
        courses = rows_to_dicts(con.execute("SELECT * FROM course_projects ORDER BY id").fetchall())
        lessons = rows_to_dicts(con.execute("SELECT * FROM course_lessons ORDER BY course_key, lesson_no").fetchall())
        lesson_parts = rows_to_dicts(con.execute(
            "SELECT * FROM course_lesson_parts ORDER BY course_key, lesson_no, part_no"
        ).fetchall())
        assets = rows_to_dicts(con.execute("SELECT * FROM course_assets ORDER BY course_key, lesson_no, part_no, id").fetchall())
        publications = rows_to_dicts(con.execute("SELECT * FROM course_publications ORDER BY id").fetchall())

    payload = {
        "format": "courses_full_v2",
        "exported_at": now_iso(),
        "counts": {
            "courses": len(courses),
            "lessons": len(lessons),
            "lesson_parts": len(lesson_parts),
            "assets": len(assets),
            "publications": len(publications),
        },
        "courses": courses,
        "lessons": lessons,
        "lesson_parts": lesson_parts,
        "assets": assets,
        "publications": publications,
    }

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    latest_path = BACKUP_DIR / "courses-latest.json"
    full_path = BACKUP_DIR / "courses-full-backup.json"

    latest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    full_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # folder backup: course / lesson_1 / files
    for course in courses:
        course_key = course["course_key"]
        course_dir = BACKUP_DIR / course_key
        course_dir.mkdir(parents=True, exist_ok=True)
        (course_dir / "course.json").write_text(json.dumps(course, ensure_ascii=False, indent=2), encoding="utf-8")

        course_lessons = [x for x in lessons if x["course_key"] == course_key]
        for lesson in course_lessons:
            lesson_no = int(lesson["lesson_no"])
            lesson_dir = course_dir / f"lesson_{lesson_no}"
            assets_dir = lesson_dir / "assets"
            assets_dir.mkdir(parents=True, exist_ok=True)

            (lesson_dir / "lesson.json").write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")
            (lesson_dir / "lecture.md").write_text(lesson.get("lecture_text") or "", encoding="utf-8")
            (lesson_dir / "telegram_post.txt").write_text(lesson.get("telegram_post_text") or "", encoding="utf-8")

            for a in [x for x in assets if x["course_key"] == course_key and int(x["lesson_no"]) == lesson_no]:
                src = BASE_DIR / (a.get("file_path") or "")
                if src.exists() and src.is_file():
                    dst = assets_dir / src.name
                    try:
                        shutil.copy2(src, dst)
                    except Exception:
                        pass

    return payload


def restore_from_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not payload or payload.get("format") not in ("courses_full_v1", "courses_full_v2"):
        raise HTTPException(status_code=400, detail="Invalid courses backup format")

    with db() as con:
        con.execute("DELETE FROM course_publications")
        con.execute("DELETE FROM course_assets")
        con.execute("DELETE FROM course_lesson_parts")
        con.execute("DELETE FROM course_lessons")
        con.execute("DELETE FROM course_projects")

        for c in payload.get("courses", []):
            con.execute("""
                INSERT OR REPLACE INTO course_projects
                (course_key, title, description, telegram_chat_id, telegram_channel_url, ai_system_prompt, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                c.get("course_key"), c.get("title"), c.get("description"),
                c.get("telegram_chat_id"), c.get("telegram_channel_url"),
                c.get("ai_system_prompt"), c.get("status") or "draft",
                c.get("created_at") or now_iso(), c.get("updated_at") or now_iso()
            ))

        for l in payload.get("lessons", []):
            con.execute("""
                INSERT OR REPLACE INTO course_lessons
                (course_key, lesson_no, title, topic, ai_prompt, lecture_text, telegram_post_text, status, published_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                l.get("course_key"), l.get("lesson_no"), l.get("title"), l.get("topic"),
                l.get("ai_prompt"), l.get("lecture_text"), l.get("telegram_post_text"),
                l.get("status") or "draft", l.get("published_at"),
                l.get("created_at") or now_iso(), l.get("updated_at") or now_iso()
            ))

        for part in payload.get("lesson_parts", []):
            con.execute("""
                INSERT OR REPLACE INTO course_lesson_parts
                (course_key, lesson_no, part_no, title, topic, ai_prompt,
                 lecture_text, telegram_post_text, status, published_at,
                 created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                part.get("course_key"),
                part.get("lesson_no"),
                part.get("part_no"),
                part.get("title"),
                part.get("topic"),
                part.get("ai_prompt"),
                part.get("lecture_text"),
                part.get("telegram_post_text"),
                part.get("status") or "draft",
                part.get("published_at"),
                part.get("created_at") or now_iso(),
                part.get("updated_at") or now_iso(),
            ))

        for a in payload.get("assets", []):
            # ASSET_STORAGE_V2_RESTORE
            #
            # Backward compatible:
            # backups created before V2 have no storage_type/content_json/source_url
            # and therefore restore as legacy physical-file assets.
            storage_type = a.get("storage_type") or "file"

            if storage_type not in {"file", "db", "url"}:
                storage_type = "file"

            con.execute("""
                INSERT INTO course_assets
                (
                    course_key,
                    lesson_no,
                    part_no,
                    asset_type,
                    file_name,
                    file_path,
                    mime_type,
                    size_bytes,
                    created_at,
                    storage_type,
                    content_json,
                    source_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                a.get("course_key"),
                a.get("lesson_no"),
                a.get("part_no", 1),
                a.get("asset_type"),
                a.get("file_name"),
                a.get("file_path"),
                a.get("mime_type"),
                a.get("size_bytes"),
                a.get("created_at") or now_iso(),
                storage_type,
                a.get("content_json"),
                a.get("source_url"),
            ))

        for p in payload.get("publications", []):
            con.execute("""
                INSERT INTO course_publications
                (course_key, lesson_no, part_no, telegram_chat_id, telegram_message_id, status, error, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                p.get("course_key"), p.get("lesson_no"), p.get("part_no", 1),
                p.get("telegram_chat_id"), p.get("telegram_message_id"),
                p.get("status"), p.get("error"),
                p.get("created_at") or now_iso()
            ))

        con.commit()

    return export_all_to_backup()


class CourseCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    telegram_chat_id: Optional[str] = ""
    telegram_channel_url: Optional[str] = ""
    ai_system_prompt: Optional[str] = ""
    methodology_context: Optional[str] = ""


class CourseSave(BaseModel):
    course_key: str
    title: Optional[str] = None
    description: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    telegram_channel_url: Optional[str] = None
    ai_system_prompt: Optional[str] = None
    methodology_context: Optional[str] = None
    status: Optional[str] = None


class LessonSave(BaseModel):
    course_key: str
    lesson_no: int
    title: Optional[str] = ""
    topic: Optional[str] = ""
    ai_prompt: Optional[str] = ""
    lecture_text: Optional[str] = ""
    lecture_parts_json: Optional[str] = ""
    telegram_post_text: Optional[str] = ""
    status: Optional[str] = "draft"


@router.get("")
def list_courses():
    with db() as con:
        courses = rows_to_dicts(con.execute("""
            SELECT c.*,
              (SELECT COUNT(*) FROM course_lessons l WHERE l.course_key = c.course_key) AS lessons_count
            FROM course_projects c
            ORDER BY c.id DESC
        """).fetchall())
    return {"ok": True, "courses": courses}


@router.post("/create")
def create_course(body: CourseCreate):
    key = slugify(body.title)
    with db() as con:
        exists = con.execute("SELECT 1 FROM course_projects WHERE course_key=?", (key,)).fetchone()
        if exists:
            key = f"{key}_{int(datetime.utcnow().timestamp())}"

        con.execute("""
            INSERT INTO course_projects
            (course_key, title, description, telegram_chat_id, telegram_channel_url, ai_system_prompt, methodology_context, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)
        """, (
            key, body.title, body.description, body.telegram_chat_id,
            body.telegram_channel_url, body.ai_system_prompt,
            body.methodology_context, now_iso(), now_iso()
        ))
        con.commit()

    export_all_to_backup()
    _gp_sync_course(BASE_DIR.parent, key)
    return {"ok": True, "course_key": key}


@router.post("/save")
def save_course(body: CourseSave):
    with db() as con:
        row = con.execute("SELECT * FROM course_projects WHERE course_key=?", (body.course_key,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Course not found")

        current = dict(row)
        con.execute("""
            UPDATE course_projects SET
              title=?,
              description=?,
              telegram_chat_id=?,
              telegram_channel_url=?,
              ai_system_prompt=?,
              methodology_context=?,
              status=?,
              updated_at=?
            WHERE course_key=?
        """, (
            body.title if body.title is not None else current.get("title"),
            body.description if body.description is not None else current.get("description"),
            body.telegram_chat_id if body.telegram_chat_id is not None else current.get("telegram_chat_id"),
            body.telegram_channel_url if body.telegram_channel_url is not None else current.get("telegram_channel_url"),
            body.ai_system_prompt if body.ai_system_prompt is not None else current.get("ai_system_prompt"),
            body.methodology_context if body.methodology_context is not None else current.get("methodology_context"),
            body.status if body.status is not None else current.get("status"),
            now_iso(),
            body.course_key
        ))
        con.commit()

    export_all_to_backup()
    return {"ok": True}


@router.get("/{course_key}")
def get_course(course_key: str):
    with db() as con:
        course = con.execute("SELECT * FROM course_projects WHERE course_key=?", (course_key,)).fetchone()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")

        lessons = rows_to_dicts(con.execute("""
            SELECT * FROM course_lessons WHERE course_key=? ORDER BY lesson_no
        """, (course_key,)).fetchall())

        lesson_parts = rows_to_dicts(con.execute("""
            SELECT * FROM course_lesson_parts
            WHERE course_key=?
            ORDER BY lesson_no, part_no
        """, (course_key,)).fetchall())

        assets = rows_to_dicts(con.execute("""
            SELECT * FROM course_assets
            WHERE course_key=?
            ORDER BY lesson_no, part_no, id
        """, (course_key,)).fetchall())

        special_posts = rows_to_dicts(con.execute("""
            SELECT *
            FROM course_lesson_special_posts
            WHERE course_key=?
            ORDER BY lesson_no, post_type
        """, (course_key,)).fetchall())

    return {
        "ok": True,
        "course": dict(course),
        "lessons": lessons,
        "lesson_parts": lesson_parts,
        "assets": assets,
        "special_posts": special_posts,
    }





# ============================================================
# SPECIAL_POST_API_V1
# intro / conclusion Telegram-only posts
# ============================================================

class LessonSpecialPostRequest(BaseModel):
    course_key: str
    lesson_no: int
    post_type: str
    ai_prompt: Optional[str] = ""
    telegram_post_text: Optional[str] = ""
    telegram_chat_id: Optional[str] = ""


def _normalize_special_post_type(value: str) -> str:
    value = str(value or "").strip().lower()

    if value not in ("intro", "conclusion"):
        raise HTTPException(
            status_code=400,
            detail="post_type must be intro or conclusion"
        )

    return value


@router.post("/lesson/special/get")
def get_lesson_special_post(body: LessonSpecialPostRequest):
    post_type = _normalize_special_post_type(
        body.post_type
    )

    with db() as con:
        row = con.execute(
            """
            SELECT *
            FROM course_lesson_special_posts
            WHERE course_key=?
              AND lesson_no=?
              AND post_type=?
            """,
            (
                body.course_key,
                body.lesson_no,
                post_type,
            )
        ).fetchone()

    return {
        "ok": True,
        "post": (
            dict(row)
            if row
            else {
                "course_key": body.course_key,
                "lesson_no": body.lesson_no,
                "post_type": post_type,
                "ai_prompt": "",
                "telegram_post_text": "",
                "status": "draft",
            }
        )
    }


@router.post("/lesson/special/generate")
def generate_lesson_special_post(
    body: LessonSpecialPostRequest
):
    post_type = _normalize_special_post_type(
        body.post_type
    )

    api_key = os.getenv(
        "OPENAI_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    prompt = str(
        body.ai_prompt or ""
    ).strip()

    if not prompt:
        raise HTTPException(
            status_code=400,
            detail="AI prompt is empty"
        )

    with db() as con:
        course_row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        lesson_row = con.execute(
            """
            SELECT *
            FROM course_lessons
            WHERE course_key=?
              AND lesson_no=?
            """,
            (
                body.course_key,
                body.lesson_no,
            )
        ).fetchone()

    if not course_row:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    course = dict(course_row)
    lesson = (
        dict(lesson_row)
        if lesson_row
        else {}
    )

    if post_type == "intro":
        purpose = (
            "вступний Telegram-пост перед матеріалами уроку"
        )
    else:
        purpose = (
            "підсумковий Telegram-пост після матеріалів уроку"
        )

    base_system_prompt = (
        course.get("ai_system_prompt")
        or "Пиши українською."
    )

    methodology_context = str(
        course.get("methodology_context") or ""
    ).strip()

    methodology_guard = """
МЕТОДОЛОГІЧНА ДИСЦИПЛІНА:

Нижче може бути передана методологічна база курсу.

Якщо методологічна база заповнена:
- використовуй її як основне джерело спеціалізованих тверджень;
- не вигадуй правила, значення, відповідності, цикли,
  трактування, формули або винятки, яких у ній немає;
- не представляй власні припущення як частину методики;
- якщо для твердження недостатньо даних у методологічній
  базі, не вигадуй відсутню інформацію;
- можеш структурувати, пояснювати і переформульовувати
  матеріал, але не змінюй його методологічний зміст;

METHODOLOGY_LANGUAGE_DISCIPLINE_V1

МОВНА ТА ТЕРМІНОЛОГІЧНА ДИСЦИПЛІНА:

- не створюй нових термінів, понять, категорій,
  назв механізмів або псевдотехнічних формулювань
  і не подавай їх як частину методики;

- не розширюй підтверджене методологічне твердження
  додатковими властивостями, значеннями або наслідками,
  якщо їх прямо немає в методологічній базі;

- не використовуй красиву метафору так, щоб вона
  звучала як нове правило, визначення або принцип методики;

- художність, образність і живий стиль дозволені
  лише для подачі та пояснення вже підтвердженого змісту;

- методологічні визначення, формули, значення позицій,
  відповідності та правила передавай максимально близько
  до змісту методологічної бази;

- якщо методологічна база використовує конкретний термін,
  віддавай перевагу цьому терміну, а не вигаданому синоніму;

- не замінюй точне поняття псевдонауковим або
  псевдопсихологічним формулюванням;

- не вигадуй причинно-наслідкових зв'язків для того,
  щоб текст здавався глибшим;

- якщо твердження є лише стилістичним поясненням,
  воно не повинно змінювати, доповнювати або звужувати
  значення методологічного твердження.

ПРИНЦИП:
красива подача дозволена;
новий методологічний зміст — заборонений.


- інструкція користувача визначає завдання, але не дозволяє
  підміняти факти методології вигаданими даними.

МЕТОДОЛОГІЧНА БАЗА КУРСУ:
--- BEGIN METHODOLOGY ---
""" + methodology_context + """
--- END METHODOLOGY ---
"""

    # SPECIAL_POST_DASHA_CONTEXT_FIX_V1
    #
    # LessonSpecialPostRequest does NOT contain
    # title or topic. Course/lesson context has
    # already been loaded from the database above.
    dasha_generation_context = _build_dasha_generation_context(
        course_title=str(
            course.get("title") or ""
        ),
        lesson_title=str(
            lesson.get("title")
            or f"Урок {body.lesson_no}"
        ),
        topic=str(
            lesson.get("topic") or ""
        ),
        ai_prompt=str(
            body.ai_prompt or ""
        ),
    )

    system_prompt_parts = []

    if dasha_generation_context:
        system_prompt_parts.append(
            dasha_generation_context
        )

    system_prompt_parts.append(
        """=== COURSE-SPECIFIC INSTRUCTIONS ===

"""
        + base_system_prompt
        + """

=== END COURSE-SPECIFIC INSTRUCTIONS ==="""
    )

    system_prompt_parts.append(
        methodology_guard
    )

    system_prompt = "\n\n".join(
        x.strip()
        for x in system_prompt_parts
        if str(x or "").strip()
    )

    user_prompt = f"""
Курс:
{course.get("title") or ""}

Урок:
{lesson.get("title") or f"Урок {body.lesson_no}"}

Створи {purpose}.

Інструкція користувача:
{prompt}

Вимоги:

SPECIAL_POST_LENGTH_DISCIPLINE_V1

- це лише Telegram-пост;
- не створюй lecture_text;
- не створюй lecture_parts;
- текст має бути готовим до публікації;
- українською;
- структурно;
- природно;

ОБСЯГ:
- цільовий розмір: 1200–2200 символів;
- бажано не перевищувати 2200 символів;
- абсолютний hard limit: 3000 символів;
- не перетворюй вступ або висновок на повну лекцію;
- не дублюй весь зміст уроку;
- залишай лише найважливіше для функції цього поста;

ЯКЩО post_type = intro:
- коротко зацікав;
- поясни, що буде в уроці;
- дай контекст, навіщо читати;
- не розкривай увесь матеріал наперед.

ЯКЩО post_type = conclusion:
- коротко підсумуй головне;
- зафіксуй ключовий результат уроку;
- за потреби дай наступний крок;
- не повторюй всю лекцію.

Поверни ВИКЛЮЧНО JSON:

{{
  "telegram_post_text": "..."
}}
"""

    try:
        client = OpenAI(
            api_key=api_key
        )

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": apply_author_style(system_prompt, content_type='post'),
                },
                {
                    "role": "user",
                    "content": user_prompt,
                },
            ]
        )

        raw = str(
            resp.choices[0].message.content
            or ""
        ).strip()

        try:
            parsed = json.loads(raw)

            text = str(
                parsed.get(
                    "telegram_post_text"
                )
                or ""
            ).strip()

        except Exception:
            text = raw

        if not text:
            raise RuntimeError(
                "AI returned empty Telegram post"
            )

        return {
            "ok": True,
            "telegram_post_text": text,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.post("/lesson/special/save")
def save_lesson_special_post(
    body: LessonSpecialPostRequest
):
    post_type = _normalize_special_post_type(
        body.post_type
    )

    with db() as con:
        course = con.execute(
            """
            SELECT 1
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        if not course:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        con.execute(
            """
            INSERT INTO course_lesson_special_posts
            (
                course_key,
                lesson_no,
                post_type,
                ai_prompt,
                telegram_post_text,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(
                course_key,
                lesson_no,
                post_type
            )
            DO UPDATE SET
                ai_prompt=excluded.ai_prompt,
                telegram_post_text=excluded.telegram_post_text,
                status=excluded.status,
                updated_at=excluded.updated_at
            """,
            (
                body.course_key,
                body.lesson_no,
                post_type,
                body.ai_prompt or "",
                body.telegram_post_text or "",
                "draft",
                now_iso(),
                now_iso(),
            )
        )

        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "post_type": post_type,
    }


@router.post("/lesson/special/publish")
def publish_lesson_special_post(
    body: LessonSpecialPostRequest
):
    post_type = _normalize_special_post_type(
        body.post_type
    )

    with db() as con:
        course_row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        post_row = con.execute(
            """
            SELECT *
            FROM course_lesson_special_posts
            WHERE course_key=?
              AND lesson_no=?
              AND post_type=?
            """,
            (
                body.course_key,
                body.lesson_no,
                post_type,
            )
        ).fetchone()

    if not course_row:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    if not post_row:
        raise HTTPException(
            status_code=404,
            detail="Special post not saved"
        )

    course = dict(course_row)
    post = dict(post_row)

    text = str(
        post.get("telegram_post_text")
        or ""
    ).strip()

    if not text:
        raise HTTPException(
            status_code=400,
            detail="Telegram post is empty"
        )

    if len(text) > 3900:
        raise HTTPException(
            status_code=400,
            detail=(
                "Telegram post exceeds "
                "3900 characters"
            )
        )

    token = (
        os.getenv(
            "CLIENT_TELEGRAM_BOT_TOKEN"
        )
        or os.getenv(
            "TELEGRAM_BOT_TOKEN"
        )
        or os.getenv(
            "BOT_TOKEN"
        )
        or ""
    ).strip()

    if not token:
        raise HTTPException(
            status_code=400,
            detail="Telegram bot token missing"
        )

    chat_id = (
        body.telegram_chat_id
        or course.get(
            "telegram_chat_id"
        )
        or ""
    ).strip()

    if not chat_id:
        raise HTTPException(
            status_code=400,
            detail="telegram_chat_id missing"
        )

    real_chat_id, thread_id = (
        _split_chat_id_and_thread(
            chat_id
        )
    )

    payload = {
        "chat_id": real_chat_id,
        "text": text,
        "disable_web_page_preview": False,
    }

    if thread_id:
        payload[
            "message_thread_id"
        ] = thread_id

    url = (
        f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/"
        f"bot{token}/sendMessage"
    )

    req = urllib.request.Request(
        url,
        data=json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8"),
        headers={
            "Content-Type":
            "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            req,
            timeout=30,
            context=(
                ssl._create_unverified_context()
            )
        ) as resp:
            tg = json.loads(
                resp.read().decode("utf-8")
            )

    except Exception as e:
        try:
            detail = (
                e.read().decode("utf-8")
            )
        except Exception:
            detail = str(e)

        raise HTTPException(
            status_code=502,
            detail=(
                "Telegram special post error: "
                + detail
            )
        )

    if not tg.get("ok"):
        raise HTTPException(
            status_code=502,
            detail=(
                "Telegram returned ok=false"
            )
        )

    message_id = str(
        (
            tg.get("result")
            or {}
        ).get("message_id")
        or ""
    )

    with db() as con:
        con.execute(
            """
            UPDATE course_lesson_special_posts
            SET
                status='published',
                telegram_message_id=?,
                published_at=?,
                updated_at=?
            WHERE course_key=?
              AND lesson_no=?
              AND post_type=?
            """,
            (
                message_id,
                now_iso(),
                now_iso(),
                body.course_key,
                body.lesson_no,
                post_type,
            )
        )

        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "message_id": message_id,
        "post_type": post_type,
    }


class LessonGenerateRequest(BaseModel):
    course_key: str
    lesson_no: int
    title: Optional[str] = ""
    topic: Optional[str] = ""
    ai_prompt: Optional[str] = ""



# SEMANTIC_LECTURE_PARTS_V1_HELPER
def _normalize_lecture_parts(raw_parts, lecture_text: str):
    """
    Validate AI semantic parts without allowing them to replace
    the canonical lecture_text.
    """
    out = []

    if isinstance(raw_parts, list):
        for idx, item in enumerate(raw_parts, 1):
            if not isinstance(item, dict):
                continue

            title = str(
                item.get("title")
                or f"Частина {idx}"
            ).strip()

            text = str(
                item.get("text") or ""
            ).strip()

            if not text:
                continue

            out.append({
                "title": title,
                "text": text,
            })

    # Backward-compatible fallback:
    # if old/failed model did not return parts,
    # preserve whole lecture as one part.
    if not out and str(lecture_text or "").strip():
        out = [{
            "title": "Частина 1",
            "text": str(lecture_text).strip(),
        }]

    return out



# DASHA_CONTENT_RUNTIME_V1
# ------------------------------------------------------------
# Runtime style/generation grounding for Dasha content.
#
# Important:
# - this is NOT methodology grounding;
# - Instagram references are style/composition examples only;
# - missing files must never break course generation.
# ------------------------------------------------------------

_DASHA_CONTENT_SYSTEM_CACHE = None
_DASHA_REFERENCE_CORPUS_CACHE = None


def _dasha_resource_path(filename: str) -> str:
    server_root = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(
        server_root,
        "resources",
        "dasha",
        filename,
    )


def _load_dasha_content_system() -> str:
    global _DASHA_CONTENT_SYSTEM_CACHE

    if _DASHA_CONTENT_SYSTEM_CACHE is not None:
        return _DASHA_CONTENT_SYSTEM_CACHE

    path = _dasha_resource_path(
        "DASHA_CONTENT_GENERATION_SYSTEM_V1.md"
    )

    try:
        with open(path, "r", encoding="utf-8") as f:
            value = f.read().strip()
    except Exception:
        value = ""

    _DASHA_CONTENT_SYSTEM_CACHE = value
    return value


def _load_dasha_reference_corpus():
    global _DASHA_REFERENCE_CORPUS_CACHE

    if _DASHA_REFERENCE_CORPUS_CACHE is not None:
        return _DASHA_REFERENCE_CORPUS_CACHE

    path = _dasha_resource_path(
        "dasha_instagram_reference_corpus.jsonl"
    )

    rows = []

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()

                if not line:
                    continue

                try:
                    row = json.loads(line)
                except Exception:
                    continue

                text = str(row.get("text") or "").strip()

                if not text:
                    continue

                rows.append({
                    "url": str(row.get("url") or ""),
                    "text": text,
                    "primary_mode": str(
                        row.get("primary_mode") or ""
                    ).strip().lower(),
                    "secondary_modes": row.get(
                        "secondary_modes"
                    ) or [],
                    "style_weight": float(
                        row.get("style_weight") or 1.0
                    ),
                })

    except Exception:
        rows = []

    _DASHA_REFERENCE_CORPUS_CACHE = rows
    return rows


def _dasha_tokens(value: str):
    text = str(value or "").lower()

    words = re.findall(
        r"[a-zа-яіїєґ0-9ʼ'’]+",
        text,
        flags=re.IGNORECASE,
    )

    stop = {
        "для", "про", "цей", "ця", "це", "ці",
        "того", "тому", "що", "як", "або",
        "але", "бо", "при", "від", "до", "на",
        "у", "в", "і", "й", "та", "з", "із",
        "зі", "не", "по", "ми", "ви", "я",
        "він", "вона", "вони", "його", "її",
        "їх", "мене", "тебе", "вам", "нас",
        "курс", "урок", "тема", "текст",
        "написати", "зробити", "створити",
    }

    return {
        w
        for w in words
        if len(w) >= 3 and w not in stop
    }


def _select_dasha_reference_examples(
    query: str,
    limit: int = 3,
    preferred_modes=None,
) -> str:

    corpus = _load_dasha_reference_corpus()

    if not corpus:
        return ""

    q_tokens = _dasha_tokens(query)

    preferred_modes = {
        str(x).strip().lower()
        for x in (preferred_modes or [])
        if str(x).strip()
    }

    scored = []

    for idx, row in enumerate(corpus):

        text = row["text"]
        t_tokens = _dasha_tokens(text)

        overlap = len(q_tokens & t_tokens)

        score = overlap * 4.0

        primary = row.get("primary_mode") or ""

        secondary = {
            str(x).strip().lower()
            for x in row.get("secondary_modes", [])
        }

        if primary in preferred_modes:
            score += 3.0

        if secondary & preferred_modes:
            score += 1.5

        score += min(
            float(row.get("style_weight") or 1.0),
            2.0,
        )

        # Tiny deterministic tie-breaker:
        # prefer richer references rather than micro-texts.
        score += min(len(text), 1800) / 10000.0

        scored.append(
            (
                score,
                overlap,
                idx,
                row,
            )
        )

    scored.sort(
        key=lambda x: (
            x[0],
            x[1],
            len(x[3]["text"]),
        ),
        reverse=True,
    )

    selected = [
        row
        for _, _, _, row in scored[:max(1, int(limit))]
    ]

    blocks = []

    for n, row in enumerate(selected, 1):
        mode = row.get("primary_mode") or "unknown"
        text = row["text"].strip()

        blocks.append(
            f"""REFERENCE {n}
MODE: {mode}

{text}"""
        )

    return "\n\n---\n\n".join(blocks)


def _build_dasha_generation_context(
    *,
    course_title: str,
    lesson_title: str,
    topic: str,
    ai_prompt: str,
) -> str:

    dasha_system = _load_dasha_content_system()

    query = "\n".join([
        str(course_title or ""),
        str(lesson_title or ""),
        str(topic or ""),
        str(ai_prompt or ""),
    ])

    references = _select_dasha_reference_examples(
        query=query,
        limit=3,
        preferred_modes={
            "educational",
            "expert",
        },
    )

    chunks = []

    if dasha_system:
        chunks.append(
            """=== DASHA CONTENT GENERATION SYSTEM ===

"""
            + dasha_system
            + """

=== END DASHA CONTENT GENERATION SYSTEM ==="""
        )

    if references:
        chunks.append(
            """=== DASHA REAL REFERENCE EXAMPLES ===

Нижче — реальні тексти Даші.

Використовуй їх ТІЛЬКИ як reference для:
- логіки викладу;
- ритму;
- композиції;
- природної лексики;
- переходів між думками.

НЕ використовуй їх як джерело фактів або методології.
НЕ копіюй речення дослівно без необхідності.
НЕ переносити факти одного кейсу в інший текст.

"""
            + references
            + """

=== END DASHA REAL REFERENCE EXAMPLES ==="""
        )

    return "\n\n".join(chunks)



@router.post("/lesson/generate")
def generate_lesson_ai(body: LessonGenerateRequest):

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="OPENAI_API_KEY missing")

    with db() as con:
        c = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not c:
            raise HTTPException(status_code=404, detail="Course not found")

        course = dict(c)

    base_system_prompt = course.get("ai_system_prompt") or "Пиши українською."

    methodology_context = str(
        course.get("methodology_context") or ""
    ).strip()

    methodology_guard = """
МЕТОДОЛОГІЧНА ДИСЦИПЛІНА:

Якщо методологічна база нижче заповнена, вона є основним
джерелом спеціалізованих тверджень цього курсу.

Не вигадуй правила, значення, відповідності, цикли,
трактування, формули або винятки, яких немає в базі.
Не видавай припущення або загальні знання за положення
методики.

Якщо даних недостатньо — не домислюй їх.

МЕТОДОЛОГІЧНА БАЗА КУРСУ:
--- BEGIN METHODOLOGY ---
""" + methodology_context + """
--- END METHODOLOGY ---
"""

    system_prompt = (
        base_system_prompt
        + "\n\n"
        + methodology_guard
    )

    user_prompt = f"""
Курс: {course.get("title")}

Урок: {body.title}
Тема: {body.topic}

Завдання:
{body.ai_prompt}

Поверни JSON:

{{
  "lecture_text": "...",
  "lecture_parts": [
    {{
      "title": "Частина 1. Назва смислового блоку",
      "text": "..."
    }}
  ],
  "telegram_post_text": "..."
}}

lecture_parts:
- поділи ФІНАЛЬНИЙ lecture_text на завершені смислові частини;
- ГОЛОВНИЙ критерій поділу — зміст, а не кількість символів;
- кожна частина повинна мати одну завершену тему або логічний блок;
- не розривай пояснення, приклад, список, причинно-наслідковий зв’язок або висновок між частинами;
- межа частини повинна відчуватися природним переходом до наступної теми;
- орієнтир довжини однієї частини: приблизно 2500–3500 символів;
- якщо смисловий блок природно завершується трохи раніше — заверши частину раніше;
- якщо для завершення думки потрібно трохи більше — можна перевищити орієнтир;
- HARD LIMIT однієї частини: 3800 символів;
- якщо завершений блок перевищує 3800 символів, знайди найближчу природну внутрішню межу;
- title кожної частини має коротко передавати її зміст;
- усі lecture_parts разом мають повністю покривати lecture_text без втрати сенсу.

lecture_text:
- структурований
- великий текст уроку
- з підзаголовками
- українською

telegram_post_text:
- коротший
- емоційний
- для Telegram
"""

    try:
        client = OpenAI(api_key=api_key)

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {"role":"system","content":apply_author_style(system_prompt, content_type='lesson')},
                {"role":"user","content":(user_prompt + "\n\n" + tarot_context(user_prompt))}
            ]
        )

        txt = resp.choices[0].message.content.strip()

        try:
            parsed = json.loads(txt)
        except Exception:
            parsed = {
                "lecture_text": txt,
                "telegram_post_text": txt[:1500]
            }

        return {
            "ok": True,
            "lecture_text": parsed.get("lecture_text", ""),
            "lecture_parts": _normalize_lecture_parts(
                parsed.get("lecture_parts"),
                parsed.get("lecture_text", "")
            ),
            "telegram_post_text": parsed.get("telegram_post_text", "")
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




# AI_LESSON_TEXT_EDITOR_V1
#
# Edits CURRENT text supplied by frontend.
# IMPORTANT:
# - does NOT read lecture_text from DB
# - does NOT write to DB
# - frontend receives edited preview
# - user explicitly saves afterwards

# ============================================================
# METHODOLOGY_AUDIT_AND_PARTS_V1
# ============================================================

class LessonMethodologyAuditRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    title: Optional[str] = ""
    topic: Optional[str] = ""
    current_lecture_text: str


class LessonSemanticPartsRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    current_lecture_text: str


@router.post("/lesson/audit-methodology")
def audit_lesson_methodology(
    body: LessonMethodologyAuditRequest
):
    """
    Preview-only methodology cleanup.

    IMPORTANT:
    - reads CURRENT text supplied by frontend;
    - does NOT save to DB;
    - methodology_context is authoritative;
    - returns cleaned lecture + Telegram post;
    - also returns semantic parts for the cleaned lecture.
    """

    api_key = os.getenv(
        "OPENAI_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    current_text = str(
        body.current_lecture_text or ""
    ).strip()

    if not current_text:
        raise HTTPException(
            status_code=400,
            detail="Current lecture text is empty"
        )

    with db() as con:
        row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    course = dict(row)

    methodology = str(
        course.get("methodology_context") or ""
    ).strip()

    if not methodology:
        raise HTTPException(
            status_code=400,
            detail=(
                "Методологічна база курсу порожня. "
                "Спочатку заповніть methodology_context."
            )
        )

    base_system_prompt = (
        course.get("ai_system_prompt")
        or "Пиши українською."
    )

    system_prompt = f"""
{base_system_prompt}

Ти працюєш у спеціальному режимі
МЕТОДОЛОГІЧНОГО АУДИТУ навчального тексту.

МЕТОДОЛОГІЧНА БАЗА нижче є ВИЩИМ ДЖЕРЕЛОМ ІСТИНИ
для всіх спеціалізованих тверджень.

================ METHODOLOGY ================
{methodology}
============== END METHODOLOGY ==============

ТВОЄ ЗАВДАННЯ:

1. Перевірити ВЕСЬ поточний текст лекції на відповідність
   методологічній базі.

2. Прибрати або переписати всі спеціалізовані твердження,
   які:
   - відсутні в методологічній базі;
   - суперечать їй;
   - змішують її з іншими системами;
   - є припущенням AI;
   - походять з астрології, іншої нумерології,
     Матриці долі або інших шкіл, якщо це прямо
     не дозволено методологічною базою.

3. НЕ намагайся зберегти непідтверджене твердження тільки
   тому, що воно вже було в початковому тексті.

4. Якщо старий текст суперечить методологічній базі,
   МЕТОДОЛОГІЯ МАЄ ПРІОРИТЕТ.

5. Не вигадуй заміну видаленому факту.

6. Якщо даних недостатньо:
   - або прибери цей фрагмент;
   - або сформулюй обережно, що точних даних
     у методологічній базі недостатньо,
     якщо це важливо для логіки уроку.

7. Можна:
   - покращувати структуру;
   - пояснювати простіше;
   - створювати вступи, переходи, підсумки;
   - додавати нейтральні педагогічні приклади,
     які НЕ створюють нових правил методики.

8. На основі ФІНАЛЬНОЇ очищеної лекції створи
   актуальний Telegram-пост.

9. Поділи ФІНАЛЬНУ очищену лекцію на semantic lecture_parts.
   Головний критерій поділу — зміст.
   Не розривай одну тему або пояснення між частинами.
   Орієнтир 2500–3500 символів.
   Hard limit: 3800 символів на text однієї частини.


STUDENT_OUTPUT_CLEAN_V1

ВАЖЛИВО: lecture_text і telegram_post_text — це
ФІНАЛЬНИЙ НАВЧАЛЬНИЙ МАТЕРІАЛ ДЛЯ УЧНЯ,
а НЕ звіт про методологічний аудит.

У lecture_text та telegram_post_text ЗАБОРОНЕНО:

- описувати процес аудиту або перевірки;
- писати "AI видалив", "AI виправив",
  "AI не має права", "не вдалося підтвердити";
- створювати розділи:
  "Що було видалено",
  "Що було змінено",
  "Що з матеріалів уроку видалено або змінено",
  "Результати аудиту",
  "Методологічна перевірка";
- пояснювати учню, які помилки були
  у попередній версії тексту;
- згадувати сторонні системи лише для пояснення,
  що вони були видалені;
- залишати службові коментарі про методологічні
  обмеження AI.

Якщо твердження не підтверджене методологічною базою:
ПРОСТО прибери його з фінального матеріалу.

Якщо частину твердження можна підтвердити:
залиши лише підтверджену частину і природно
перепиши її як нормальний навчальний текст.

Якщо методологічна база містить значення позиції,
але не містить формули її розрахунку:
можна природно написати, що в матеріалах цього уроку
формула цієї позиції не розглядається.
Не пояснюй це обмеженнями AI.

lecture_text має читатися так, ніби він ВІД САМОГО
ПОЧАТКУ був правильно написаний за цією методикою.

telegram_post_text має бути звичайним природним
Telegram-анонсом цього уроку.

Уся службова інформація про:
- знайдені помилки;
- непідтверджені твердження;
- видалення;
- виправлення;
- причини виправлень

має потрапляти ВИКЛЮЧНО в audit_summary.

audit_summary НЕ повинен проникати в lecture_text
або telegram_post_text.


10. ПОВЕРТАЙ ВИКЛЮЧНО JSON.

Формат:

{{
  "lecture_text": "...",
  "telegram_post_text": "...",
  "lecture_parts": [
    {{
      "title": "Частина 1. ...",
      "text": "..."
    }}
  ],
  "audit_summary": [
    "короткий опис видаленого або виправленого твердження"
  ]
}}
"""

    user_prompt = f"""
КУРС:
{course.get("title") or ""}

УРОК:
{body.lesson_no}

ПОСТ / ЧАСТИНА:
{body.part_no}

НАЗВА:
{body.title or ""}

ТЕМА:
{body.topic or ""}

ПОТОЧНИЙ ТЕКСТ ЛЕКЦІЇ:
--- BEGIN CURRENT LECTURE ---
{current_text}
--- END CURRENT LECTURE ---

Виконай повний методологічний аудит.
"""

    try:
        client = OpenAI(
            api_key=api_key
        )

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": user_prompt,
                },
            ]
        )

        txt = str(
            resp.choices[0].message.content
            or ""
        ).strip()

        if txt.startswith("```"):
            lines = txt.splitlines()

            if lines and lines[0].startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            txt = "\n".join(lines).strip()

        try:
            parsed = json.loads(txt)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Methodology audit returned "
                    f"invalid JSON: {e}"
                )
            )

        lecture_text = str(
            parsed.get("lecture_text") or ""
        ).strip()

        telegram_post_text = str(
            parsed.get("telegram_post_text") or ""
        ).strip()


        if not telegram_post_text:
            raise HTTPException(
                status_code=502,
                detail="AI returned empty telegram_post_text"
            )

        if len(telegram_post_text) > 3000:
            raise HTTPException(
                status_code=502,
                detail=(
                    "SPECIAL_POST_TOO_LONG: "
                    f"{len(telegram_post_text)} characters. "
                    "Hard limit is 3000."
                )
            )

        if not lecture_text:
            raise HTTPException(
                status_code=502,
                detail="AI returned empty lecture_text"
            )

        if not telegram_post_text:
            raise HTTPException(
                status_code=502,
                detail="AI returned empty telegram_post_text"
            )

        lecture_parts = _normalize_lecture_parts(
            parsed.get("lecture_parts"),
            lecture_text
        )

        audit_summary = parsed.get(
            "audit_summary"
        )

        if not isinstance(
            audit_summary,
            list
        ):
            audit_summary = []

        return {
            "ok": True,
            "lecture_text": lecture_text,
            "telegram_post_text":
                telegram_post_text,
            "lecture_parts":
                lecture_parts,
            "audit_summary": [
                str(x).strip()
                for x in audit_summary
                if str(x).strip()
            ],
            "saved": False,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )



# TELEGRAM_SAFE_SEMANTIC_PARTS_V1
def _split_semantic_part_for_telegram(
    title: str,
    text: str,
    hard_limit: int = 3800,
):
    """
    Preserve AI semantic grouping, but split oversized blocks
    into Telegram-safe chunks.

    Priority:
    1. paragraph boundaries
    2. line boundaries
    3. sentence-ish boundary
    4. hard slice only as last resort
    """

    title = str(title or "").strip()
    text = str(text or "").strip()

    if not text:
        return []

    if len(text) <= hard_limit:
        return [{
            "title": title,
            "text": text,
        }]

    paragraphs = [
        p.strip()
        for p in text.split("\n\n")
        if p.strip()
    ]

    if not paragraphs:
        paragraphs = [text]

    chunks = []
    current = ""

    def push_current():
        nonlocal current

        value = current.strip()

        if value:
            chunks.append(value)

        current = ""

    for paragraph in paragraphs:
        if len(paragraph) <= hard_limit:
            candidate = (
                paragraph
                if not current
                else current + "\n\n" + paragraph
            )

            if len(candidate) <= hard_limit:
                current = candidate
            else:
                push_current()
                current = paragraph

            continue

        # Oversized paragraph:
        # first try line boundaries.
        push_current()

        lines = [
            line.strip()
            for line in paragraph.splitlines()
            if line.strip()
        ]

        if len(lines) <= 1:
            lines = [paragraph]

        line_buffer = ""

        for line in lines:
            if len(line) <= hard_limit:
                candidate = (
                    line
                    if not line_buffer
                    else line_buffer + "\n" + line
                )

                if len(candidate) <= hard_limit:
                    line_buffer = candidate
                else:
                    if line_buffer.strip():
                        chunks.append(
                            line_buffer.strip()
                        )
                    line_buffer = line

                continue

            # One single line is still too large.
            if line_buffer.strip():
                chunks.append(
                    line_buffer.strip()
                )
                line_buffer = ""

            remaining = line.strip()

            while len(remaining) > hard_limit:
                window = remaining[:hard_limit]

                # Prefer sentence / clause boundary.
                cut_candidates = [
                    window.rfind(". "),
                    window.rfind("! "),
                    window.rfind("? "),
                    window.rfind("; "),
                    window.rfind(": "),
                    window.rfind(", "),
                    window.rfind(" "),
                ]

                cut = max(cut_candidates)

                # Avoid microscopic chunks.
                if cut < int(hard_limit * 0.55):
                    cut = hard_limit
                else:
                    cut += 1

                piece = remaining[:cut].strip()

                if piece:
                    chunks.append(piece)

                remaining = remaining[cut:].strip()

            if remaining:
                line_buffer = remaining

        if line_buffer.strip():
            chunks.append(
                line_buffer.strip()
            )

    push_current()

    result = []

    total = len(chunks)

    for idx, chunk in enumerate(chunks, 1):
        chunk_title = title

        if total > 1:
            chunk_title = (
                f"{title} ({idx}/{total})"
                if title
                else f"Частина ({idx}/{total})"
            )

        result.append({
            "title": chunk_title,
            "text": chunk,
        })

    return result


def _make_telegram_safe_lecture_parts(
    parts,
    hard_limit: int = 3800,
):
    safe = []

    for part in parts or []:
        title = str(
            part.get("title") or ""
        ).strip()

        text = str(
            part.get("text") or ""
        ).strip()

        safe.extend(
            _split_semantic_part_for_telegram(
                title,
                text,
                hard_limit=hard_limit,
            )
        )

    return safe


@router.post("/lesson/regenerate-parts")
def regenerate_lesson_semantic_parts(
    body: LessonSemanticPartsRequest
):
    """
    ONLY regenerates lecture_parts.

    Does NOT change:
    - lecture_text
    - telegram_post_text
    - DB
    """

    api_key = os.getenv(
        "OPENAI_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    lecture_text = str(
        body.current_lecture_text or ""
    ).strip()

    if not lecture_text:
        raise HTTPException(
            status_code=400,
            detail="Current lecture text is empty"
        )

    with db() as con:
        row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    course = dict(row)

    system_prompt = """
Ти виконуєш ТІЛЬКИ структурний поділ вже готової лекції.

КАТЕГОРИЧНО ЗАБОРОНЕНО:
- переписувати лекцію;
- виправляти її факти;
- додавати нову інформацію;
- видаляти інформацію;
- створювати Telegram-пост;
- змінювати методологічний зміст.

Твоє єдине завдання:
поділити наданий текст на завершені смислові блоки.

SEMANTIC_PARTS_NO_SUMMARY_V1

КРИТИЧНО:
lecture_parts НЕ є summary, конспектом або скороченим переказом.

Ти НЕ маєш права стискати lecture_text.

Кожна частина повинна містити реальний текст лекції,
а всі частини разом повинні максимально повно
відтворювати зміст lecture_text.

Правила:
- головний критерій — зміст;
- одна частина = одна завершена тема або логічний блок;
- не розривати приклади, списки, пояснення чи висновки;
- не перефразовувати матеріал коротше;
- не скорочувати пояснення;
- не викидати приклади;
- не викидати вправи;
- не викидати формули;
- не викидати переходи, якщо вони важливі для логіки;
- не створювати короткі конспективні абзаци замість
  повного тексту лекції;

ЦІЛЬОВИЙ РОЗМІР:
- бажано 1800–3200 символів на одну частину;
- допускається до 3800 символів, якщо цього потребує
  завершення смислового блоку;
- частина коротша за 1200 символів допустима лише тоді,
  коли це справді самостійний вступ, висновок або
  завершена коротка тема, яку нелогічно зливати з іншою;

КІЛЬКІСТЬ ЧАСТИН:
- визначається змістом;
- не створюй багато дрібних частин;
- якщо два сусідні блоки короткі та логічно пов'язані,
  об'єднай їх;
- краще 3–5 повноцінних частин, ніж 8 коротких;

ПОКРИТТЯ:
- усі частини разом повинні покривати практично весь
  lecture_text;
- не допускається втрата великих фрагментів;
- не переказуй лекцію своїми словами;
- text кожної частини має складатися з тексту
  початкової лекції або максимально близького
  структурного переносу без скорочення змісту.

ЗАБОРОНЕНО:
- summary;
- конспект;
- тезовий переказ замість лекції;
- стискання тексту;
- скорочення лише заради Telegram.

ПОВЕРТАЙ ВИКЛЮЧНО JSON:

{
  "lecture_parts": [
    {
      "title": "Частина 1. Назва блоку",
      "text": "точний фрагмент початкової лекції"
    }
  ]
}
"""

    user_prompt = f"""
Курс:
{course.get("title") or ""}

Урок:
{body.lesson_no}

Пост / частина:
{body.part_no}

Ось готова лекція.

Не редагуй її.

--- BEGIN LECTURE ---
{lecture_text}
--- END LECTURE ---

Поділи її тільки за змістом.
"""

    try:
        client = OpenAI(
            api_key=api_key
        )

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": user_prompt,
                },
            ]
        )

        txt = str(
            resp.choices[0].message.content
            or ""
        ).strip()

        if txt.startswith("```"):
            lines = txt.splitlines()

            if lines and lines[0].startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            txt = "\n".join(lines).strip()

        try:
            parsed = json.loads(txt)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Semantic parts AI returned "
                    f"invalid JSON: {e}"
                )
            )

        parts = _normalize_lecture_parts(
            parsed.get("lecture_parts"),
            lecture_text
        )

        if not parts:
            raise HTTPException(
                status_code=502,
                detail="AI returned no semantic parts"
            )

        parts = _make_telegram_safe_lecture_parts(
            parts,
            hard_limit=3800,
        )

        if not parts:
            raise HTTPException(
                status_code=502,
                detail="No Telegram-safe semantic parts produced"
            )

        for idx, part in enumerate(parts, 1):
            part_len = len(
                str(part.get("text") or "")
            )

            if part_len > 3800:
                raise HTTPException(
                    status_code=502,
                    detail=(
                        f"SAFE_SPLIT_FAIL: part {idx} "
                        f"is still {part_len} characters"
                    )
                )

        # SEMANTIC_PARTS_NO_SUMMARY_V1
        source_len = len(
            lecture_text.strip()
        )

        parts_total_len = sum(
            len(
                str(
                    part.get("text") or ""
                ).strip()
            )
            for part in parts
        )

        coverage_ratio = (
            parts_total_len / source_len
            if source_len > 0
            else 0.0
        )

        print(
            "[semantic-parts coverage]",
            {
                "source_len": source_len,
                "parts_total_len": parts_total_len,
                "coverage_ratio": round(
                    coverage_ratio,
                    4
                ),
                "parts_count": len(parts),
            }
        )

        # Allow some loss from formatting/newline normalization,
        # but reject obvious summaries / compressed outputs.
        if coverage_ratio < 0.82:
            raise HTTPException(
                status_code=502,
                detail=(
                    "SEMANTIC_PARTS_COVERAGE_TOO_LOW: "
                    f"{coverage_ratio:.3f}. "
                    f"Source={source_len}, "
                    f"parts={parts_total_len}. "
                    "AI summarized or omitted too much text."
                )
            )

        short_parts = [
            (
                idx,
                len(
                    str(
                        part.get("text") or ""
                    ).strip()
                )
            )
            for idx, part in enumerate(
                parts,
                1
            )
            if len(
                str(
                    part.get("text") or ""
                ).strip()
            ) < 700
        ]

        if len(short_parts) >= 3:
            raise HTTPException(
                status_code=502,
                detail=(
                    "TOO_MANY_TINY_PARTS: "
                    + str(short_parts)
                )
            )

        return {
            "ok": True,
            "lecture_parts": parts,
            "coverage_ratio": coverage_ratio,
            "source_length": source_len,
            "parts_total_length": parts_total_len,
            "saved": False,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )



# LESSON_SECTION_AI_EDITOR_V1

class LessonSectionEditAIRequest(BaseModel):
    course_key: str
    lesson_no: int

    # intro | lecture_part | telegram_post
    target: str

    # Zero-based index for lecture_part.
    part_index: Optional[int] = None

    section_title: Optional[str] = ""
    title: Optional[str] = ""
    topic: Optional[str] = ""

    instruction: str
    current_text: str

    # Context is READ ONLY.
    context_before: Optional[str] = ""
    context_after: Optional[str] = ""



# LESSON_SELECTION_AI_V1

class LessonSelectionEditAIRequest(BaseModel):
    course_key: str
    lesson_no: int
    title: Optional[str] = ""
    topic: Optional[str] = ""
    selected_text: str
    instruction: str
    context_before: Optional[str] = ""
    context_after: Optional[str] = ""


@router.post("/lesson/edit-selection")
def edit_lesson_selection_ai(
    body: LessonSelectionEditAIRequest
):
    api_key = os.getenv(
        "OPENAI_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    selected_text = str(
        body.selected_text or ""
    )

    instruction = str(
        body.instruction or ""
    ).strip()

    if not selected_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Selected text is empty"
        )

    if not instruction:
        raise HTTPException(
            status_code=400,
            detail="Selection edit instruction is empty"
        )

    if len(selected_text) > 6000:
        raise HTTPException(
            status_code=400,
            detail="Selected text is too long"
        )

    with db() as con:
        row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        course = dict(row)

    methodology_context = str(
        course.get("methodology_context")
        or ""
    ).strip()

    course_system_prompt = str(
        course.get("ai_system_prompt")
        or "Пиши українською."
    ).strip()

    context_before = str(
        body.context_before or ""
    )[-1800:]

    context_after = str(
        body.context_after or ""
    )[:1800]

    dasha_context = _build_dasha_generation_context(
        course_title=str(
            course.get("title") or ""
        ),
        lesson_title=str(
            body.title or ""
        ),
        topic=str(
            body.topic or ""
        ),
        ai_prompt=(
            instruction
            + "\n"
            + selected_text[:3000]
        ),
    )

    methodology_guard = f"""
=== METHODOLOGY ===

Якщо методологічна база заповнена,
вона має пріоритет.

Не вигадуй формули, правила,
значення, трактування,
відповідності або винятки,
яких немає в базі.

--- BEGIN METHODOLOGY ---
{methodology_context}
--- END METHODOLOGY ---

=== END METHODOLOGY ===
""".strip()

    selection_contract = f"""
=== EDIT SELECTION CONTRACT ===

TASK_MODE: EDIT_SELECTION

Редагуй ВИКЛЮЧНО SELECTED TEXT.

--- BEGIN SELECTED TEXT ---
{selected_text}
--- END SELECTED TEXT ---

ІНСТРУКЦІЯ:
{instruction}

context_before та context_after —
тільки READ ONLY контекст.

КАТЕГОРИЧНО ЗАБОРОНЕНО:
- повертати весь абзац, якщо він не виділений;
- повертати всю рубрику;
- переписувати сусідні речення;
- додавати контекст до результату;
- пояснювати зміни;
- додавати markdown;
- розширювати область редагування.

Якщо виділено одне слово —
поверни тільки його заміну.

Якщо виділено фразу —
поверни тільки нову фразу.

Якщо виділено речення —
поверни тільки нове речення.

Поверни ВИКЛЮЧНО JSON:

{{
  "replacement": "..."
}}

=== END EDIT SELECTION CONTRACT ===
""".strip()

    system_parts = []

    if dasha_context:
        system_parts.append(
            dasha_context
        )

    system_parts.append(
        """
=== COURSE-SPECIFIC INSTRUCTIONS ===
"""
        + course_system_prompt
        + """
=== END COURSE-SPECIFIC INSTRUCTIONS ===
"""
    )

    system_parts.append(
        methodology_guard
    )

    system_parts.append(
        selection_contract
    )

    system_prompt = "\n\n".join(
        x.strip()
        for x in system_parts
        if str(x or "").strip()
    )

    user_prompt = f"""
Курс:
{course.get("title") or ""}

Урок:
{body.title or ""}

Тема:
{body.topic or ""}

READ ONLY BEFORE:
{context_before}

SELECTED TEXT:
{selected_text}

READ ONLY AFTER:
{context_after}

ЗАВДАННЯ:
{instruction}

Поверни тільки:
{{"replacement":"..."}}
""".strip()

    try:
        client = OpenAI(
            api_key=api_key
        )

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": apply_author_style(system_prompt, content_type='edit')
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ]
        )

        txt = (
            resp.choices[0].message.content
            or ""
        ).strip()

        if txt.startswith("```"):
            lines = txt.splitlines()

            if (
                lines
                and lines[0].startswith("```")
            ):
                lines = lines[1:]

            if (
                lines
                and lines[-1].strip() == "```"
            ):
                lines = lines[:-1]

            txt = "\n".join(
                lines
            ).strip()

        try:
            parsed = json.loads(txt)

        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Selection AI returned invalid JSON: "
                    + str(e)
                )
            )

        replacement = str(
            parsed.get("replacement")
            or ""
        )

        if not replacement.strip():
            raise HTTPException(
                status_code=502,
                detail="Selection AI returned empty replacement"
            )

        return {
            "ok": True,
            "replacement": replacement,
            "saved": False,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.post("/lesson/edit-section")
def edit_lesson_section_ai(
    body: LessonSectionEditAIRequest
):
    api_key = os.getenv(
        "OPENAI_API_KEY",
        ""
    ).strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    target = str(
        body.target or ""
    ).strip().lower()

    allowed_targets = {
        "intro",
        "lecture_text",
        "lecture_part",
        "telegram_post",
    }

    if target not in allowed_targets:
        raise HTTPException(
            status_code=400,
            detail="Invalid section target"
        )

    instruction = str(
        body.instruction or ""
    ).strip()

    current_text = str(
        body.current_text or ""
    ).strip()

    if not instruction:
        raise HTTPException(
            status_code=400,
            detail="Section edit instruction is empty"
        )

    if not current_text:
        raise HTTPException(
            status_code=400,
            detail="Section text is empty"
        )

    with db() as con:
        row = con.execute(
            """
            SELECT *
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        course = dict(row)

    course_system_prompt = str(
        course.get("ai_system_prompt")
        or "Пиши українською."
    ).strip()

    methodology_context = str(
        course.get("methodology_context")
        or ""
    ).strip()

    target_labels = {
        "intro": "ВСТУП",
        "lecture_text": "ЗАГАЛЬНИЙ ТЕКСТ ЛЕКЦІЇ",
        "lecture_part": "ЧАСТИНА ЛЕКЦІЇ",
        "telegram_post": "TELEGRAM-ПОСТ",
    }

    target_label = target_labels[target]

    part_number = None

    if (
        target == "lecture_part"
        and body.part_index is not None
    ):
        part_number = int(body.part_index) + 1

    section_name = str(
        body.section_title or ""
    ).strip()

    if not section_name:
        if target == "intro":
            section_name = "Вступ"
        elif target == "lecture_text":
            section_name = "Загальний текст лекції"
        elif target == "telegram_post":
            section_name = "Telegram-пост"
        elif part_number is not None:
            section_name = f"Частина {part_number}"
        else:
            section_name = "Частина лекції"

    dasha_context = _build_dasha_generation_context(
        course_title=str(
            course.get("title") or ""
        ),
        lesson_title=str(
            getattr(body, "title", "") or ""
        ),
        topic=str(body.topic or ""),
        ai_prompt=(
            section_name
            + "\n"
            + instruction
            + "\n"
            + current_text[:3000]
        ),
    )

    methodology_guard = f"""
=== METHODOLOGY ===

Якщо методологічна база нижче заповнена,
вона має ПРІОРИТЕТ над стилем,
референсами та загальними знаннями.

Не вигадуй:
- формули;
- правила;
- значення;
- трактування;
- відповідності;
- винятки;
- спеціалізовані твердження,
  яких немає в методологічній базі.

--- BEGIN METHODOLOGY ---

{methodology_context}

--- END METHODOLOGY ---

=== END METHODOLOGY ===
""".strip()

    edit_contract = f"""
=== EDIT SECTION CONTRACT ===

TASK_MODE: EDIT_SECTION
TARGET: {target.upper()}
TARGET_NAME: {section_name}

Ти НЕ генеруєш новий урок.

Ти редагуєш ВИКЛЮЧНО одну конкретну
рубрику вже існуючого матеріалу:

{target_label}: {section_name}

ГОЛОВНЕ ПРАВИЛО:

Інструкція користувача нижче стосується
ВИКЛЮЧНО цільової рубрики.

Навіть якщо інструкція сформульована
коротко або без назви рубрики,
НЕ трактуй її як команду переписати
весь урок.

ЗАБОРОНЕНО:

- переписувати весь урок;
- повертати весь урок;
- створювати новий урок;
- змінювати інші частини;
- змінювати вступ, якщо target не intro;
- змінювати загальний текст лекції,
  якщо target не lecture_text;
- змінювати Telegram-пост,
  якщо target не telegram_post;
- змінювати сусідні частини;
- повертати context_before;
- повертати context_after;
- описувати, що саме ти змінив;
- додавати пояснення поза результатом.

КОНТЕКСТ ДО І ПІСЛЯ:

Якщо він переданий,
використовуй його ЛИШЕ для того,
щоб цільова рубрика природно
поєднувалася з сусідніми блоками.

Контекст є READ ONLY.

ІНСТРУКЦІЯ КОРИСТУВАЧА:

{instruction}

Поверни ВИКЛЮЧНО валідний JSON:

{{
  "text": "повна фінальна версія тільки цільової рубрики"
}}

Без markdown.
Без ```json.
Без пояснень.

=== END EDIT SECTION CONTRACT ===
""".strip()

    system_parts = []

    if dasha_context:
        system_parts.append(dasha_context)

    system_parts.append(
        """=== COURSE-SPECIFIC INSTRUCTIONS ===

"""
        + course_system_prompt
        + """

=== END COURSE-SPECIFIC INSTRUCTIONS ==="""
    )

    system_parts.append(methodology_guard)
    system_parts.append(edit_contract)

    system_prompt = "\n\n".join(
        x.strip()
        for x in system_parts
        if str(x or "").strip()
    )

    context_before = str(
        body.context_before or ""
    ).strip()

    context_after = str(
        body.context_after or ""
    ).strip()

    user_prompt = f"""
Курс:
{course.get("title") or ""}

Урок:
{body.title or ""}

Тема:
{body.topic or ""}

ЦІЛЬОВА РУБРИКА:
{section_name}

--- BEGIN TARGET TEXT ---

{current_text}

--- END TARGET TEXT ---

КОНТЕКСТ ПЕРЕД ЦІЛЬОВОЮ РУБРИКОЮ
READ ONLY:

--- BEGIN CONTEXT BEFORE ---

{context_before}

--- END CONTEXT BEFORE ---

КОНТЕКСТ ПІСЛЯ ЦІЛЬОВОЇ РУБРИКИ
READ ONLY:

--- BEGIN CONTEXT AFTER ---

{context_after}

--- END CONTEXT AFTER ---

КОНКРЕТНЕ ЗАВДАННЯ КОРИСТУВАЧА:

{instruction}

Відредагуй ТІЛЬКИ TARGET TEXT.

Поверни:
{{"text":"..."}}
""".strip()

    try:
        client = OpenAI(api_key=api_key)

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": apply_author_style(system_prompt, content_type='edit')
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ]
        )

        txt = (
            resp.choices[0].message.content
            or ""
        ).strip()

        if txt.startswith("```"):
            lines = txt.splitlines()

            if (
                lines
                and lines[0].startswith("```")
            ):
                lines = lines[1:]

            if (
                lines
                and lines[-1].strip() == "```"
            ):
                lines = lines[:-1]

            txt = "\n".join(lines).strip()

        try:
            parsed = json.loads(txt)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Section AI returned invalid JSON: "
                    + str(e)
                )
            )

        result_text = str(
            parsed.get("text") or ""
        ).strip()

        if not result_text:
            raise HTTPException(
                status_code=502,
                detail="Section AI returned empty text"
            )

        return {
            "ok": True,
            "target": target,
            "part_index": body.part_index,
            "text": result_text,
            "saved": False,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )



class LessonEditAIRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    title: Optional[str] = ""
    topic: Optional[str] = ""
    ai_prompt: str
    current_lecture_text: str


@router.post("/lesson/edit-ai")
def edit_lesson_ai(body: LessonEditAIRequest):

    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    instruction = (body.ai_prompt or "").strip()
    current_text = (body.current_lecture_text or "").strip()

    if not instruction:
        raise HTTPException(
            status_code=400,
            detail="AI edit prompt is empty"
        )

    if not current_text:
        raise HTTPException(
            status_code=400,
            detail="Current lecture text is empty"
        )

    with db() as con:
        c = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not c:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        course = dict(c)

    course_system_prompt = (
        course.get("ai_system_prompt")
        or "Пиши українською."
    )

    system_prompt = f"""
{course_system_prompt}

Ти працюєш у режимі РЕДАГУВАННЯ вже існуючого тексту уроку.

Твоє завдання:
1. Відредагувати поточний текст лекції згідно інструкції користувача.
2. На основі ФІНАЛЬНОЇ відредагованої лекції створити актуальний Telegram-пост.

Правила для lecture_text:
- не створюй новий урок з нуля;
- редагуй саме наданий поточний текст;
- виконай інструкцію користувача;
- збережи всі частини тексту, яких інструкція не стосується;
- не скорочуй текст без прямої вимоги;
- не видаляй інформацію без прямої вимоги;
- не вигадуй нову структуру без необхідності.

Правила для telegram_post_text:
- він має відповідати ФІНАЛЬНІЙ версії lecture_text;
- коротший за лекцію;
- структурний;
- зрозумілий для Telegram;
- не додавай фактів, яких немає у фінальній лекції.

ПОВЕРТАЙ ВИКЛЮЧНО JSON:
{{
  "lecture_text": "...",
  "lecture_parts": [
    {{
      "title": "Частина 1. Назва смислового блоку",
      "text": "..."
    }}
  ],
  "telegram_post_text": "..."
}}

Без markdown.
Без пояснень.
""".strip()

    user_prompt = f"""
Курс: {course.get("title")}

Урок: {body.title}
Тема: {body.topic}
Пост / частина: {body.part_no}

ІНСТРУКЦІЯ КОРИСТУВАЧА:
{instruction}

ПОТОЧНИЙ ТЕКСТ ЛЕКЦІЇ:
--- BEGIN CURRENT LECTURE ---
{current_text}
--- END CURRENT LECTURE ---

Поверни JSON з повною відредагованою лекцією
і новим Telegram-постом на її основі.
""".strip()

    try:
        client = OpenAI(api_key=api_key)

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": apply_author_style(system_prompt, content_type='lesson')
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ]
        )

        txt = (
            resp.choices[0].message.content or ""
        ).strip()

        if txt.startswith("```"):
            lines = txt.splitlines()

            if lines and lines[0].startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            txt = "\n".join(lines).strip()

        try:
            parsed = json.loads(txt)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=f"AI edit returned invalid JSON: {e}"
            )

        lecture_text = (
            parsed.get("lecture_text") or ""
        ).strip()

        telegram_post_text = (
            parsed.get("telegram_post_text") or ""
        ).strip()

        lecture_parts = _normalize_lecture_parts(
            parsed.get("lecture_parts"),
            lecture_text
        )

        if not lecture_text:
            raise HTTPException(
                status_code=502,
                detail="AI returned empty lecture_text"
            )

        if not telegram_post_text:
            raise HTTPException(
                status_code=502,
                detail="AI returned empty telegram_post_text"
            )

        return {
            "ok": True,
            "lecture_text": lecture_text,
            "lecture_parts": lecture_parts,
            "telegram_post_text": telegram_post_text,
            "saved": False
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )



# LESSON_SECTION_SAVE_V1

class LessonSectionSaveRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    target: str
    text: Optional[str] = ""
    section_title: Optional[str] = ""


@router.post("/lesson/save-section")
def save_lesson_section(body: LessonSectionSaveRequest):
    """
    Save exactly ONE editable lesson section.

    Supported targets:
    - lecture_text
    - lecture_part
    - telegram_post

    This endpoint MUST NOT overwrite unrelated lesson fields.
    """

    if body.lesson_no < 1:
        raise HTTPException(
            status_code=400,
            detail="lesson_no must be >= 1"
        )

    if body.part_no < 1:
        raise HTTPException(
            status_code=400,
            detail="part_no must be >= 1"
        )

    target = str(body.target or "").strip()

    allowed_targets = {
        "lecture_text",
        "lecture_part",
        "telegram_post",
    }

    if target not in allowed_targets:
        raise HTTPException(
            status_code=400,
            detail="Invalid section target"
        )

    text = str(body.text or "")

    with db() as con:

        course = con.execute(
            """
            SELECT 1
            FROM course_projects
            WHERE course_key=?
            """,
            (body.course_key,)
        ).fetchone()

        if not course:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        # Post 1 lives in course_lessons.
        if body.part_no == 1:
            table = "course_lessons"
            where_sql = (
                "course_key=? AND lesson_no=?"
            )
            where_args = (
                body.course_key,
                body.lesson_no,
            )

        # Post 2+ lives in course_lesson_parts.
        else:
            table = "course_lesson_parts"
            where_sql = (
                "course_key=? AND lesson_no=? "
                "AND part_no=?"
            )
            where_args = (
                body.course_key,
                body.lesson_no,
                body.part_no,
            )

        row = con.execute(
            f"""
            SELECT lecture_text,
                   lecture_parts_json,
                   telegram_post_text
            FROM {table}
            WHERE {where_sql}
            """,
            where_args
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Lesson post not found"
            )

        if target == "lecture_text":

            con.execute(
                f"""
                UPDATE {table}
                SET lecture_text=?,
                    updated_at=?
                WHERE {where_sql}
                """,
                (
                    text,
                    now_iso(),
                    *where_args,
                )
            )

        elif target == "telegram_post":

            con.execute(
                f"""
                UPDATE {table}
                SET telegram_post_text=?,
                    updated_at=?
                WHERE {where_sql}
                """,
                (
                    text,
                    now_iso(),
                    *where_args,
                )
            )

        elif target == "lecture_part":

            try:
                parts = json.loads(
                    row["lecture_parts_json"] or "[]"
                )
            except Exception:
                parts = []

            if not isinstance(parts, list):
                parts = []

            index = None

            # section_title is not used as identity.
            # The frontend sends the zero-based index
            # encoded at the start of section_title.
            raw_title = str(
                body.section_title or ""
            )

            if raw_title.startswith("__INDEX__:"):
                raw_index = raw_title.split(
                    ":",
                    1
                )[1].split(
                    "\n",
                    1
                )[0]

                try:
                    index = int(raw_index)
                except Exception:
                    index = None

            if (
                index is None
                or index < 0
                or index >= len(parts)
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid lecture part index"
                )

            current = parts[index]

            if not isinstance(current, dict):
                current = {}

            title = raw_title

            if "\n" in title:
                title = title.split(
                    "\n",
                    1
                )[1]

            title = title.strip()

            current["title"] = (
                title
                or current.get("title")
                or f"Частина {index + 1}"
            )

            current["text"] = text

            parts[index] = current

            con.execute(
                f"""
                UPDATE {table}
                SET lecture_parts_json=?,
                    updated_at=?
                WHERE {where_sql}
                """,
                (
                    json.dumps(
                        parts,
                        ensure_ascii=False
                    ),
                    now_iso(),
                    *where_args,
                )
            )

        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "saved": True,
        "target": target,
        "lesson_no": body.lesson_no,
        "part_no": body.part_no,
    }


@router.post("/lesson/save")
def save_lesson(body: LessonSave):
    if body.lesson_no < 1:
        raise HTTPException(status_code=400, detail="lesson_no must be >= 1")

    with db() as con:
        course = con.execute("SELECT 1 FROM course_projects WHERE course_key=?", (body.course_key,)).fetchone()
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")

        con.execute("""
            INSERT INTO course_lessons
            (course_key, lesson_no, title, topic, ai_prompt, lecture_text, lecture_parts_json, telegram_post_text, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_key, lesson_no) DO UPDATE SET
              title=excluded.title,
              topic=excluded.topic,
              ai_prompt=excluded.ai_prompt,
              lecture_text=excluded.lecture_text,
              lecture_parts_json=excluded.lecture_parts_json,
              telegram_post_text=excluded.telegram_post_text,
              status=excluded.status,
              updated_at=excluded.updated_at
        """, (
            body.course_key, body.lesson_no, body.title, body.topic, body.ai_prompt,
            body.lecture_text,
            body.lecture_parts_json,
            body.telegram_post_text,
            body.status or "draft",
            now_iso(), now_iso()
        ))
        con.commit()

    export_all_to_backup()
    _gp_sync_lesson(BASE_DIR.parent, body.course_key, body.lesson_no)
    return {"ok": True}




# LESSON_PARTS_V1
class LessonPartSave(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int
    title: Optional[str] = ""
    topic: Optional[str] = ""
    ai_prompt: Optional[str] = ""
    lecture_text: Optional[str] = ""
    lecture_parts_json: Optional[str] = ""
    telegram_post_text: Optional[str] = ""
    status: Optional[str] = "draft"


@router.post("/lesson/part/save")
def save_lesson_part(body: LessonPartSave):
    if body.lesson_no < 1:
        raise HTTPException(status_code=400, detail="lesson_no must be >= 1")

    if body.part_no < 2:
        raise HTTPException(
            status_code=400,
            detail="part_no must be >= 2; Post 1 is stored in course_lessons"
        )

    with db() as con:
        course = con.execute(
            "SELECT 1 FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not course:
            raise HTTPException(status_code=404, detail="Course not found")

        lesson = con.execute(
            "SELECT 1 FROM course_lessons WHERE course_key=? AND lesson_no=?",
            (body.course_key, body.lesson_no)
        ).fetchone()

        if not lesson:
            raise HTTPException(status_code=404, detail="Lesson not found")

        con.execute("""
            INSERT INTO course_lesson_parts
            (course_key, lesson_no, part_no, title, topic, ai_prompt,
             lecture_text, lecture_parts_json, telegram_post_text, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_key, lesson_no, part_no) DO UPDATE SET
              title=excluded.title,
              topic=excluded.topic,
              ai_prompt=excluded.ai_prompt,
              lecture_text=excluded.lecture_text,
              lecture_parts_json=excluded.lecture_parts_json,
              telegram_post_text=excluded.telegram_post_text,
              status=excluded.status,
              updated_at=excluded.updated_at
        """, (
            body.course_key,
            body.lesson_no,
            body.part_no,
            body.title,
            body.topic,
            body.ai_prompt,
            body.lecture_text,
            body.lecture_parts_json,
            body.telegram_post_text,
            body.status or "draft",
            now_iso(),
            now_iso(),
        ))

        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "lesson_no": body.lesson_no,
        "part_no": body.part_no,
    }


class LessonExcelCreateRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    file_name: Optional[str] = None
    title: Optional[str] = None


@router.post("/lesson/create-excel")
def create_lesson_excel(body: LessonExcelCreateRequest):
    # DB_NATIVE_SPREADSHEET_V1
    #
    # New spreadsheets are stored as structured JSON in SQLite.
    # No physical XLSX file is required on the server.

    with db() as con:
        c = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not c:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        if body.part_no <= 1:
            l = con.execute(
                """
                SELECT *
                FROM course_lessons
                WHERE course_key=? AND lesson_no=?
                """,
                (
                    body.course_key,
                    body.lesson_no,
                )
            ).fetchone()
        else:
            l = con.execute(
                """
                SELECT *
                FROM course_lesson_parts
                WHERE course_key=?
                  AND lesson_no=?
                  AND part_no=?
                """,
                (
                    body.course_key,
                    body.lesson_no,
                    body.part_no,
                )
            ).fetchone()

        if not l:
            raise HTTPException(
                status_code=404,
                detail="Lesson post not found"
            )

        course = dict(c)
        lesson = dict(l)

    file_name = (
        body.file_name
        or
        f"lesson_{body.lesson_no}_part_{body.part_no}_materials.xlsx"
    )

    if not file_name.lower().endswith(".xlsx"):
        file_name += ".xlsx"

    file_name = re.sub(
        r"[^a-zA-Z0-9а-яА-ЯіїєґІЇЄҐ_.-]+",
        "_",
        file_name
    )

    sheets = [
        {
            "name": "Lesson",
            "rows": [
                [
                    "Course",
                    course.get("title") or body.course_key,
                ],
                [
                    "Lesson No",
                    body.lesson_no,
                ],
                [
                    "Post No",
                    body.part_no,
                ],
                [
                    "Lesson Title",
                    lesson.get("title") or "",
                ],
                [
                    "Topic",
                    lesson.get("topic") or "",
                ],
                [],
                ["Telegram Post"],
                [
                    lesson.get(
                        "telegram_post_text"
                    ) or ""
                ],
                [],
                ["Lecture"],
                [
                    lesson.get(
                        "lecture_text"
                    ) or ""
                ],
            ],
        },
        {
            "name": "Homework",
            "rows": [
                [
                    "#",
                    "Завдання",
                    "Статус",
                    "Коментар",
                ],
                [
                    1,
                    "Опрацювати лекцію",
                    "",
                    "",
                ],
                [
                    2,
                    "Виписати ключові інсайти",
                    "",
                    "",
                ],
                [
                    3,
                    "Поставити питання по темі",
                    "",
                    "",
                ],
            ],
        },
        {
            "name": "Students",
            "rows": [
                [
                    "Імʼя",
                    "Telegram",
                    "Оплата",
                    "Доступ",
                    "Коментар",
                ],
            ],
        },
    ]

    payload = {
        "version": 1,
        "kind": "spreadsheet",
        "sheets": sheets,
    }

    content_json = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    size_bytes = len(
        content_json.encode("utf-8")
    )

    with db() as con:
        cur = con.execute(
            """
            INSERT INTO course_assets
            (
                course_key,
                lesson_no,
                part_no,
                asset_type,
                file_name,
                file_path,
                mime_type,
                size_bytes,
                created_at,
                storage_type,
                content_json,
                source_url
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.course_key,
                body.lesson_no,
                body.part_no,
                "spreadsheet",
                file_name,
                None,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                size_bytes,
                now_iso(),
                "db",
                content_json,
                None,
            )
        )

        asset_id = cur.lastrowid
        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "asset_id": asset_id,
        "storage_type": "db",
        "file_name": file_name,
        "file_path": None,
        "size_bytes": size_bytes,
    }


@router.post("/assets/upload")
async def upload_asset(
    course_key: str = Form(...),
    lesson_no: int = Form(...),
    part_no: int = Form(1),
    asset_type: str = Form("document"),
    file: UploadFile = File(...)
):
    safe_course = slugify(course_key)
    lesson_dir = (
        UPLOAD_DIR
        / safe_course
        / f"lesson_{lesson_no}"
        / f"part_{part_no}"
    )
    lesson_dir.mkdir(parents=True, exist_ok=True)

    safe_name = re.sub(r"[^a-zA-Z0-9а-яА-ЯіїєґІЇЄҐ_.-]+", "_", file.filename or "asset.bin")
    dst = lesson_dir / safe_name

    content = await file.read()
    dst.write_bytes(content)

    rel_path = str(dst.relative_to(BASE_DIR))

    with db() as con:
        con.execute("""
            INSERT INTO course_assets
            (course_key, lesson_no, part_no, asset_type, file_name, file_path, mime_type, size_bytes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            course_key, lesson_no, part_no, asset_type, safe_name, rel_path,
            file.content_type, len(content), now_iso()
        ))
        con.commit()

    export_all_to_backup()
    return {"ok": True, "file_path": rel_path, "file_name": safe_name}


@router.get("/backup/export")
def backup_export():
    payload = export_all_to_backup()
    return {"ok": True, "backup": payload}





# AI_TABLE_GENERATOR_V1
#
# Generates spreadsheet content only.
# IMPORTANT:
# - does NOT write to DB
# - does NOT modify the asset
# - frontend receives preview sheets
# - user explicitly saves afterwards
class AITableGenerateRequest(BaseModel):
    asset_id: int
    prompt: str


@router.post("/assets/table/generate-ai")
def generate_asset_table_ai(body: AITableGenerateRequest):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY missing"
        )

    prompt = (body.prompt or "").strip()

    if not prompt:
        raise HTTPException(
            status_code=400,
            detail="Table AI prompt is empty"
        )

    with db() as con:
        asset_row = con.execute("""
            SELECT *
            FROM course_assets
            WHERE id=?
        """, (body.asset_id,)).fetchone()

        if not asset_row:
            raise HTTPException(
                status_code=404,
                detail="Asset not found"
            )

        asset = dict(asset_row)

        course_row = con.execute("""
            SELECT *
            FROM course_projects
            WHERE course_key=?
        """, (asset.get("course_key"),)).fetchone()

        if not course_row:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        course = dict(course_row)

        lesson_no = int(asset.get("lesson_no") or 1)
        part_no = int(asset.get("part_no") or 1)

        if part_no <= 1:
            lesson_row = con.execute("""
                SELECT *
                FROM course_lessons
                WHERE course_key=? AND lesson_no=?
            """, (
                asset.get("course_key"),
                lesson_no
            )).fetchone()
        else:
            lesson_row = con.execute("""
                SELECT *
                FROM course_lesson_parts
                WHERE course_key=? AND lesson_no=? AND part_no=?
            """, (
                asset.get("course_key"),
                lesson_no,
                part_no
            )).fetchone()

        lesson = dict(lesson_row) if lesson_row else {}

    base_system_prompt = (
        course.get("ai_system_prompt")
        or "Пиши українською."
    )

    methodology_context = str(
        course.get("methodology_context") or ""
    ).strip()

    methodology_guard = """
МЕТОДОЛОГІЧНА ДИСЦИПЛІНА:

Нижче може бути передана методологічна база курсу.

Якщо методологічна база заповнена:
- використовуй її як основне джерело спеціалізованих тверджень;
- не вигадуй правила, значення, відповідності, цикли,
  трактування, формули або винятки, яких у ній немає;
- не представляй власні припущення як частину методики;
- якщо для твердження недостатньо даних у методологічній
  базі, не вигадуй відсутню інформацію;
- можеш структурувати, пояснювати і переформульовувати
  матеріал, але не змінюй його методологічний зміст;

METHODOLOGY_LANGUAGE_DISCIPLINE_V1

МОВНА ТА ТЕРМІНОЛОГІЧНА ДИСЦИПЛІНА:

- не створюй нових термінів, понять, категорій,
  назв механізмів або псевдотехнічних формулювань
  і не подавай їх як частину методики;

- не розширюй підтверджене методологічне твердження
  додатковими властивостями, значеннями або наслідками,
  якщо їх прямо немає в методологічній базі;

- не використовуй красиву метафору так, щоб вона
  звучала як нове правило, визначення або принцип методики;

- художність, образність і живий стиль дозволені
  лише для подачі та пояснення вже підтвердженого змісту;

- методологічні визначення, формули, значення позицій,
  відповідності та правила передавай максимально близько
  до змісту методологічної бази;

- якщо методологічна база використовує конкретний термін,
  віддавай перевагу цьому терміну, а не вигаданому синоніму;

- не замінюй точне поняття псевдонауковим або
  псевдопсихологічним формулюванням;

- не вигадуй причинно-наслідкових зв'язків для того,
  щоб текст здавався глибшим;

- якщо твердження є лише стилістичним поясненням,
  воно не повинно змінювати, доповнювати або звужувати
  значення методологічного твердження.

ПРИНЦИП:
красива подача дозволена;
новий методологічний зміст — заборонений.


- інструкція користувача визначає завдання, але не дозволяє
  підміняти факти методології вигаданими даними.

МЕТОДОЛОГІЧНА БАЗА КУРСУ:
--- BEGIN METHODOLOGY ---
""" + methodology_context + """
--- END METHODOLOGY ---
"""

    system_prompt = (
        base_system_prompt
        + "\n\n"
        + methodology_guard
    )

    table_system_prompt = f"""
{system_prompt}

Ти створюєш контент для електронної таблиці навчального курсу.

ТВОЄ ЗАВДАННЯ:
перетворити запит користувача на структуровану таблицю.

ПОВЕРТАЙ ВИКЛЮЧНО JSON.
Без markdown.
Без ```json.
Без пояснень до або після JSON.

Формат відповіді СТРОГО:

{{
  "sheets": [
    {{
      "name": "Таблиця",
      "rows": [
        ["Колонка 1", "Колонка 2"],
        ["Значення 1", "Значення 2"]
      ]
    }}
  ]
}}

Правила:

1. sheets — непорожній масив.
2. Кожен sheet має name і rows.
3. rows — масив рядків.
4. Кожен рядок — масив значень клітинок.
5. Перший рядок зазвичай використовуй як заголовки колонок.
6. Кількість колонок визначай із завдання користувача.
7. Кількість рядків визначай за змістом.
8. Не додавай порожні десятки рядків.
9. Не вигадуй додаткові листи без потреби.
10. Значення клітинок мають бути придатні для прямого
    відображення у spreadsheet editor.
11. Якщо доречно — можеш використовувати числа.
12. Не повертай HTML.
"""

    user_prompt = f"""
КУРС:
{course.get("title") or ""}

ОПИС КУРСУ:
{course.get("description") or ""}

УРОК:
{lesson_no}

ПОСТ / ЧАСТИНА:
{part_no}

НАЗВА:
{lesson.get("title") or ""}

ТЕМА:
{lesson.get("topic") or ""}

ТЕКСТ ПОСТА:
{lesson.get("telegram_post_text") or ""}

ЛЕКЦІЯ:
{lesson.get("lecture_text") or ""}

ЗАПИТ КОРИСТУВАЧА ДЛЯ ТАБЛИЦІ:
{prompt}

Створи таблицю відповідно до цього запиту.
"""

    try:
        client = OpenAI(api_key=api_key)

        resp = client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "system",
                    "content": apply_author_style(table_system_prompt, content_type='table'),
                },
                {
                    "role": "user",
                    "content": user_prompt,
                },
            ],
        )

        txt = (
            resp.choices[0].message.content
            or ""
        ).strip()

        # Defensive cleanup in case the model still returns
        # a fenced JSON block.
        if txt.startswith("```"):
            lines = txt.splitlines()

            if lines and lines[0].startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            txt = "\n".join(lines).strip()

        try:
            parsed = json.loads(txt)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=f"AI returned invalid JSON: {e}"
            )

        sheets = parsed.get("sheets")

        if not isinstance(sheets, list) or not sheets:
            raise HTTPException(
                status_code=502,
                detail="AI response has no sheets"
            )

        normalized = []

        for index, sheet in enumerate(sheets):
            if not isinstance(sheet, dict):
                continue

            name = str(
                sheet.get("name")
                or f"Sheet {index + 1}"
            ).strip()

            rows = sheet.get("rows")

            if not isinstance(rows, list):
                rows = []

            clean_rows = []

            for row in rows:
                if not isinstance(row, list):
                    continue

                clean_row = []

                for value in row:
                    if value is None:
                        value = ""
                    elif isinstance(value, (dict, list)):
                        value = json.dumps(
                            value,
                            ensure_ascii=False
                        )

                    clean_row.append(value)

                clean_rows.append(clean_row)

            normalized.append({
                "name": name,
                "rows": clean_rows,
            })

        if not normalized:
            raise HTTPException(
                status_code=502,
                detail="AI response contains no valid sheets"
            )

        return {
            "ok": True,
            "asset_id": body.asset_id,
            "sheets": normalized,
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


class ExcelAssetRequest(BaseModel):
    asset_id: int


class BlankTableCreateRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    title: Optional[str] = None


class ExcelSaveRequest(BaseModel):
    asset_id: int
    sheets: List[Dict[str, Any]]


def _get_asset_by_id(asset_id: int) -> Dict[str, Any]:
    with db() as con:
        row = con.execute("SELECT * FROM course_assets WHERE id=?", (asset_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Asset not found")
        return dict(row)




class AssetDeleteRequest(BaseModel):
    asset_id: int


@router.post("/assets/delete")
def delete_course_asset(body: AssetDeleteRequest):
    asset = _get_asset_by_id(body.asset_id)

    # TABLE_CONSTRUCTOR_V1:
    # DB/url assets may intentionally have file_path=NULL.
    file_path = asset.get("file_path")

    if file_path:
        path = BASE_DIR / file_path

        if path.exists() and path.is_file():
            try:
                path.unlink()
            except Exception:
                pass

    with db() as con:
        con.execute("DELETE FROM course_assets WHERE id=?", (body.asset_id,))
        con.commit()

    export_all_to_backup()

    return {"ok": True, "deleted_asset_id": body.asset_id}



# === TABLE_CONSTRUCTOR_V1 ===

@router.post("/assets/table/create")
def create_blank_table_v1(body: BlankTableCreateRequest):
    """
    Create a DB-native blank spreadsheet for one lesson/post.
    No physical XLSX file is created.
    """

    course_key = (body.course_key or "").strip()

    if not course_key:
        raise HTTPException(
            status_code=400,
            detail="course_key is required",
        )

    lesson_no = int(body.lesson_no)
    part_no = int(body.part_no or 1)

    if lesson_no <= 0 or part_no <= 0:
        raise HTTPException(
            status_code=400,
            detail="lesson_no and part_no must be positive",
        )

    with db() as con:
        course = con.execute(
            """
            SELECT course_key
            FROM course_projects
            WHERE course_key=?
            """,
            (course_key,),
        ).fetchone()

        if not course:
            raise HTTPException(
                status_code=404,
                detail="Course not found",
            )

        if part_no == 1:
            lesson = con.execute(
                """
                SELECT 1
                FROM course_lessons
                WHERE course_key=?
                  AND lesson_no=?
                """,
                (
                    course_key,
                    lesson_no,
                ),
            ).fetchone()
        else:
            lesson = con.execute(
                """
                SELECT 1
                FROM course_lesson_parts
                WHERE course_key=?
                  AND lesson_no=?
                  AND part_no=?
                """,
                (
                    course_key,
                    lesson_no,
                    part_no,
                ),
            ).fetchone()

        if not lesson:
            raise HTTPException(
                status_code=404,
                detail="Lesson post not found",
            )

    title = (
        (body.title or "").strip()
        or "Таблиця"
    )

    payload = {
        "version": 1,
        "kind": "spreadsheet",
        "sheets": [
            {
                "name": title[:31],
                "rows": [
                    ["Колонка 1", "Колонка 2"],
                    ["", ""],
                ],
            }
        ],
    }

    content_json = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    size_bytes = len(
        content_json.encode("utf-8")
    )

    safe_title = re.sub(
        r"[^a-zA-Z0-9а-яА-ЯіїєґІЇЄҐ_.-]+",
        "_",
        title,
    ).strip("_") or "table"

    file_name = (
        f"lesson_{lesson_no}"
        f"_part_{part_no}"
        f"_{safe_title}.xlsx"
    )

    with db() as con:
        cur = con.execute(
            """
            INSERT INTO course_assets
            (
                course_key,
                lesson_no,
                part_no,
                asset_type,
                file_name,
                file_path,
                mime_type,
                size_bytes,
                created_at,
                storage_type,
                content_json,
                source_url
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_key,
                lesson_no,
                part_no,
                "spreadsheet",
                file_name,
                None,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                size_bytes,
                now_iso(),
                "db",
                content_json,
                None,
            ),
        )

        asset_id = cur.lastrowid
        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "asset_id": asset_id,
        "storage_type": "db",
        "file_name": file_name,
        "file_path": None,
        "size_bytes": size_bytes,
    }


# === /TABLE_CONSTRUCTOR_V1 ===


@router.post("/assets/excel/read")
def read_excel_asset(body: ExcelAssetRequest):
    asset = _get_asset_by_id(body.asset_id)

    storage_type = (
        asset.get("storage_type")
        or "file"
    )

    # --------------------------------------------------------
    # V2 DB-backed spreadsheet
    # --------------------------------------------------------

    if storage_type == "db":
        raw = asset.get("content_json")

        if not raw:
            raise HTTPException(
                status_code=500,
                detail="DB spreadsheet content is empty"
            )

        try:
            payload = json.loads(raw)
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Invalid spreadsheet JSON: "
                    + str(e)
                )
            )

        sheets = payload.get("sheets")

        if not isinstance(sheets, list):
            raise HTTPException(
                status_code=500,
                detail="Invalid spreadsheet JSON structure"
            )

        return {
            "ok": True,
            "asset": asset,
            "storage_type": "db",
            "sheets": sheets,
        }

    # --------------------------------------------------------
    # Legacy physical XLSX fallback
    # --------------------------------------------------------

    path = BASE_DIR / (
        asset.get("file_path") or ""
    )

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Excel file not found"
        )

    wb = load_workbook(path)

    sheets = []

    for ws in wb.worksheets:
        rows = []

        max_row = max(
            ws.max_row or 1,
            20
        )

        max_col = max(
            ws.max_column or 1,
            8
        )

        for r in range(
            1,
            max_row + 1
        ):
            row = []

            for c in range(
                1,
                max_col + 1
            ):
                v = ws.cell(
                    row=r,
                    column=c
                ).value

                row.append(
                    "" if v is None else v
                )

            rows.append(row)

        sheets.append({
            "name": ws.title,
            "rows": rows,
        })

    return {
        "ok": True,
        "asset": asset,
        "storage_type": "file",
        "sheets": sheets,
    }


@router.post("/assets/excel/save")
def save_excel_asset(body: ExcelSaveRequest):
    asset = _get_asset_by_id(body.asset_id)

    storage_type = (
        asset.get("storage_type")
        or "file"
    )

    # Basic contract validation
    if not isinstance(body.sheets, list):
        raise HTTPException(
            status_code=400,
            detail="sheets must be a list"
        )

    # --------------------------------------------------------
    # V2 DB-backed spreadsheet
    # --------------------------------------------------------

    if storage_type == "db":
        clean_sheets = []

        for idx, sheet in enumerate(
            body.sheets,
            start=1
        ):
            if not isinstance(sheet, dict):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Invalid sheet at index {idx}"
                    )
                )

            name = str(
                sheet.get("name")
                or f"Sheet{idx}"
            )[:31]

            rows = (
                sheet.get("rows")
                or []
            )

            if not isinstance(rows, list):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Invalid rows for sheet {name}"
                    )
                )

            clean_rows = []

            for row in rows:
                if isinstance(row, list):
                    clean_rows.append(row)
                else:
                    clean_rows.append([row])

            clean_sheets.append({
                "name": name,
                "rows": clean_rows,
            })

        if not clean_sheets:
            clean_sheets = [{
                "name": "Sheet1",
                "rows": [],
            }]

        payload = {
            "version": 1,
            "kind": "spreadsheet",
            "sheets": clean_sheets,
        }

        content_json = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        size_bytes = len(
            content_json.encode("utf-8")
        )

        with db() as con:
            con.execute(
                """
                UPDATE course_assets
                SET
                    content_json=?,
                    size_bytes=?,
                    storage_type='db'
                WHERE id=?
                """,
                (
                    content_json,
                    size_bytes,
                    body.asset_id,
                )
            )

            con.commit()

        export_all_to_backup()

        return {
            "ok": True,
            "asset_id": body.asset_id,
            "storage_type": "db",
            "file_path": None,
            "size_bytes": size_bytes,
        }

    # --------------------------------------------------------
    # Legacy physical XLSX fallback
    # --------------------------------------------------------

    path = BASE_DIR / (
        asset.get("file_path") or ""
    )

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Excel file not found"
        )

    wb = Workbook()

    default = wb.active
    wb.remove(default)

    for sheet in body.sheets:
        name = str(
            sheet.get("name")
            or "Sheet"
        )[:31]

        ws = wb.create_sheet(
            title=name
        )

        rows = (
            sheet.get("rows")
            or []
        )

        for r_idx, row in enumerate(
            rows,
            start=1
        ):
            for c_idx, value in enumerate(
                row,
                start=1
            ):
                ws.cell(
                    row=r_idx,
                    column=c_idx
                ).value = value

        for col in range(1, 12):
            ws.column_dimensions[
                chr(64 + col)
            ].width = 24

    if not wb.worksheets:
        wb.create_sheet("Sheet1")

    wb.save(path)

    with db() as con:
        con.execute(
            """
            UPDATE course_assets
            SET size_bytes=?
            WHERE id=?
            """,
            (
                path.stat().st_size,
                body.asset_id,
            )
        )

        con.commit()

    export_all_to_backup()

    return {
        "ok": True,
        "asset_id": body.asset_id,
        "storage_type": "file",
        "file_path": asset.get("file_path"),
        "size_bytes": path.stat().st_size,
    }


# === COURSE LOCAL -> RENDER SYNC V1 ===

@router.post("/backup/import")
def course_backup_import_v1(
    payload: Dict[str, Any],
    x_course_sync_token: Optional[str] = Header(default=None),
):
    """
    Import a complete course backup into the current instance.

    IMPORTANT:
    restore_from_payload() is destructive, so the current state is
    exported first as a safety backup.
    """
    try:
        expected_token = os.getenv("COURSE_SYNC_TOKEN", "").strip()

        if not expected_token:
            return {
                "ok": False,
                "status": "blocked",
                "error": "COURSE_SYNC_TOKEN is not configured on this server",
            }

        if not x_course_sync_token or x_course_sync_token != expected_token:
            raise HTTPException(
                status_code=403,
                detail="Invalid course sync token",
            )

        if not payload or payload.get("format") not in (
            "courses_full_v1",
            "courses_full_v2",
        ):
            return {
                "ok": False,
                "status": "blocked",
                "error": "invalid courses backup format",
                "format": payload.get("format") if isinstance(payload, dict) else None,
            }

        incoming_counts = payload.get("counts") or {}

        # Never allow an obviously empty backup to wipe production.
        if int(incoming_counts.get("courses") or 0) <= 0:
            return {
                "ok": False,
                "status": "blocked",
                "error": "unsafe restore blocked: backup contains zero courses",
                "counts": incoming_counts,
            }

        # Snapshot current instance before destructive restore.
        current = export_all_to_backup()

        safety_dir = BACKUP_DIR / "pre_import"
        safety_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safety_path = safety_dir / f"courses-before-import-{stamp}.json"

        safety_path.write_text(
            json.dumps(current, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        restored = restore_from_payload(payload)

        return {
            "ok": True,
            "status": "ok",
            "format": restored.get("format"),
            "incoming_counts": incoming_counts,
            "restored_counts": restored.get("counts") or {},
            "safety_backup": str(safety_path),
        }

    except HTTPException:
        raise

    except Exception as e:
        return {
            "ok": False,
            "status": "error",
            "where": "course_backup_import",
            "error": repr(e),
        }


@router.post("/sync/push_to_render")
def course_push_local_to_render_v1():
    """
    Export the CURRENT local DB and push that payload directly to Render.
    We deliberately do not depend on a stale JSON file.
    """
    try:
        import os
        import ssl
        import urllib.request
        import urllib.error

        # Export current DB first. This also refreshes courses-latest.json.
        payload = export_all_to_backup()

        counts = payload.get("counts") or {}

        if payload.get("format") not in ("courses_full_v1", "courses_full_v2"):
            return {
                "ok": False,
                "status": "blocked",
                "error": "invalid local courses backup format",
                "format": payload.get("format"),
            }

        if int(counts.get("courses") or 0) <= 0:
            return {
                "ok": False,
                "status": "blocked",
                "error": "unsafe push blocked: local backup contains zero courses",
                "counts": counts,
            }

        render_url = os.getenv(
            "RENDER_API",
            "https://content-ai-ps1k.onrender.com",
        ).rstrip("/")

        sync_token = os.getenv("COURSE_SYNC_TOKEN", "").strip()

        if not sync_token:
            return {
                "ok": False,
                "status": "blocked",
                "error": "COURSE_SYNC_TOKEN is not configured locally",
            }

        target = render_url + "/api/courses/backup/import"

        req = urllib.request.Request(
            target,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "content-ai-course-sync/1.0",
                "X-Course-Sync-Token": sync_token,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                req,
                timeout=120,
                context=ssl._create_unverified_context(),
            ) as resp:
                body = resp.read().decode("utf-8")
                http_status = resp.status

        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return {
                "ok": False,
                "status": "error",
                "where": "render_http",
                "http_status": e.code,
                "render_url": render_url,
                "body": body[:2000],
            }

        try:
            render_response = json.loads(body)
        except Exception:
            render_response = {"raw": body[:2000]}

        if not render_response.get("ok"):
            return {
                "ok": False,
                "status": "error",
                "where": "render_import",
                "http_status": http_status,
                "local_counts": counts,
                "render_url": render_url,
                "render_response": render_response,
            }

        restored_counts = render_response.get("restored_counts") or {}

        # Verification: Render must report the same logical row counts.
        expected_keys = (
            "courses",
            "lessons",
            "lesson_parts",
            "assets",
            "publications",
        )

        mismatches = {}

        for key in expected_keys:
            local_n = int(counts.get(key) or 0)
            remote_n = int(restored_counts.get(key) or 0)

            if local_n != remote_n:
                mismatches[key] = {
                    "local": local_n,
                    "render": remote_n,
                }

        if mismatches:
            return {
                "ok": False,
                "status": "verification_failed",
                "local_counts": counts,
                "render_counts": restored_counts,
                "mismatches": mismatches,
                "render_response": render_response,
            }

        return {
            "ok": True,
            "status": "ok",
            "message": "Local courses successfully synchronized to Render",
            "render_url": render_url,
            "local_counts": counts,
            "render_counts": restored_counts,
            "render_response": render_response,
        }

    except Exception as e:
        return {
            "ok": False,
            "status": "error",
            "where": "course_push_local_to_render",
            "error": repr(e),
        }

# === /COURSE LOCAL -> RENDER SYNC V1 ===



@router.post("/backup/auto_save_all")
def backup_auto_save_all():
    payload = export_all_to_backup()
    return {"ok": True, "counts": payload.get("counts"), "path": str(BACKUP_DIR / "courses-latest.json")}


@router.get("/backup/counts")
def backup_counts():
    p = BACKUP_DIR / "courses-latest.json"
    if not p.exists():
        return {"ok": True, "exists": False, "counts": {}}
    payload = json.loads(p.read_text(encoding="utf-8"))
    return {"ok": True, "exists": True, "counts": payload.get("counts", {}), "exported_at": payload.get("exported_at")}


@router.post("/restore/from_static_backup")
def restore_from_static_backup():
    p = BACKUP_DIR / "courses-latest.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="courses-latest.json not found")
    payload = json.loads(p.read_text(encoding="utf-8"))
    restored = restore_from_payload(payload)
    return {"ok": True, "counts": restored.get("counts")}








def _split_chat_id_and_thread(chat_id: str):
    chat_id = str(chat_id or "").strip()
    if ":" in chat_id:
        base, thread = chat_id.split(":", 1)
        try:
            return base, int(thread)
        except Exception:
            return base, None
    return chat_id, None


def _telegram_send_file(token: str, method: str, chat_id: str, file_field: str, file_path: Path, extra: Dict[str, Any]):
    import urllib.request
    # Large videos use the local Telegram Bot API only when explicitly enabled.
    if method == "sendVideo" and file_path.stat().st_size > 50_000_000:

        if os.getenv("TELEGRAM_LOCAL_UPLOAD_ENABLED") != "1":
            raise RuntimeError(
                "Локальне завантаження великих відео ще не активовано."
            )

        from telegram_large_video import send_large_video

        real_chat_id, thread_id = _split_chat_id_and_thread(chat_id)

        if thread_id:
            raise RuntimeError(
                "Для відео в темах Telegram потрібна додаткова підтримка."
            )

        return send_large_video(
            token=token,
            chat_id=real_chat_id,
            video_path=file_path,
            caption=str(extra.get("caption") or ""),
        )


    real_chat_id, thread_id = _split_chat_id_and_thread(chat_id)

    boundary = "----CourseBoundary" + uuid.uuid4().hex
    body = bytearray()

    fields = {"chat_id": real_chat_id}
    if thread_id:
        fields["message_thread_id"] = str(thread_id)

    for k, v in {**fields, **extra}.items():
        if v is None:
            continue
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode())
        body.extend(str(v).encode("utf-8"))
        body.extend(b"\r\n")

    filename = file_path.name
    mime = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"

    body.extend(f"--{boundary}\r\n".encode())
    body.extend(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode()
    )
    body.extend(f"Content-Type: {mime}\r\n\r\n".encode())
    body.extend(file_path.read_bytes())
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())

    url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/{method}"
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=120, context=ssl._create_unverified_context()) as resp:
        return json.loads(resp.read().decode("utf-8"))


class LessonPublishRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int = 1
    telegram_chat_id: Optional[str] = None




class CourseInviteRequest(BaseModel):
    course_key: str
    lesson_no: Optional[int] = None
    planner_chat_id: Optional[str] = None


class CourseInviteGenerateRequest(BaseModel):
    course_key: str
    target: Optional[str] = None
    telegram_chat_id: Optional[str] = None


def _course_bot_username() -> str:
    return (
        os.getenv("COURSE_TELEGRAM_BOT_USERNAME")
        or os.getenv("TELEGRAM_BOT_USERNAME")
        or os.getenv("BOT_USERNAME")
        or ""
    ).strip().lstrip("@")


def _course_start_url(course_key: str) -> str:
    bot = _course_bot_username()
    if not bot:
        return ""
    safe_key = str(course_key or "").strip()
    return f"https://t.me/{bot}?start=course_{safe_key}"


def _course_invite_message(course_title: str, start_url: str) -> str:
    return f"""Вітаю 🌿

Вам відкрито доступ до курсу «{course_title}».

Щоб почати навчання, перейдіть за посиланням нижче та натисніть START у Telegram-боті:

{start_url}""".strip()


@router.post("/invite/generate")
def generate_course_invite(body: CourseInviteGenerateRequest):
    with db() as con:
        row = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Course not found")

    course = dict(row)
    course_title = course.get("title") or body.course_key
    start_url = _course_start_url(body.course_key)

    if not start_url:
        raise HTTPException(
            status_code=400,
            detail="COURSE_TELEGRAM_BOT_USERNAME or TELEGRAM_BOT_USERNAME missing"
        )

    msg = _course_invite_message(course_title, start_url)

    return {
        "ok": True,
        "course_key": body.course_key,
        "target": body.target or "",
        "can_send_direct": bool(body.telegram_chat_id),
        "start_url": start_url,
        "message": msg,
    }


@router.post("/invite/send-to-planner")
def send_course_invite_to_planner(body: CourseInviteRequest):
    with db() as con:
        c = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not c:
            raise HTTPException(status_code=404, detail="Course not found")

        course = dict(c)

        lesson = None
        if body.lesson_no:
            l = con.execute(
                "SELECT * FROM course_lessons WHERE course_key=? AND lesson_no=?",
                (body.course_key, body.lesson_no)
            ).fetchone()
            lesson = dict(l) if l else None

    token = (
        os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("BOT_TOKEN")
        or ""
    ).strip()

    if not token:
        raise HTTPException(status_code=400, detail="Planner bot token missing")

    planner_chat_id = (
        body.planner_chat_id
        or os.getenv("TELEGRAM_CHAT_ID")
        or os.getenv("PLANNER_CHAT_ID")
        or "330800472"
    )

    course_title = course.get("title") or body.course_key
    channel_url = (
        course.get("telegram_channel_url")
        or course.get("telegram_chat_id")
        or ""
    )

    lesson_title = ""
    if lesson:
        lesson_title = lesson.get("title") or f"Урок {body.lesson_no}"

    invite_text = f"""✨ Запрошення на курс: {course_title}

Вітаю! Запрошую тебе до навчального простору курсу «{course_title}».

{("Тема уроку: " + lesson_title) if lesson_title else ""}

Тут ти зможеш отримати матеріали, уроки та практики у зручному форматі.

Приєднатися можна тут:
{channel_url}
""".strip()

    admin_text = f"""📨 ГОТОВЕ ЗАПРОШЕННЯ ДЛЯ КЛІЄНТА

Скопіюй текст нижче і відправ клієнту в Telegram:

————————————

{invite_text}

————————————

Курс: {course_title}
{("Урок: " + lesson_title) if lesson_title else ""}
""".strip()

    real_chat_id, thread_id = _split_chat_id_and_thread(str(planner_chat_id))

    payload = {
        "chat_id": real_chat_id,
        "text": admin_text,
        "disable_web_page_preview": False,
    }

    if thread_id:
        payload["message_thread_id"] = thread_id

    if channel_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[
                {
                    "text": "🔗 Відкрити курс / канал",
                    "url": channel_url if channel_url.startswith("http") else "https://t.me/" + channel_url.lstrip("@")
                }
            ]]
        }

    url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "https://api.telegram.org").rstrip("/")}/bot{token}/sendMessage"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl._create_unverified_context()) as resp:
            tg = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        body_text = ""
        try:
            body_text = e.read().decode("utf-8")
        except Exception:
            body_text = str(e)
        raise HTTPException(status_code=502, detail=f"Telegram invite error: {body_text}")

    return {
        "ok": bool(tg.get("ok")),
        "telegram": tg,
        "invite_text": invite_text
    }


from contextvars import ContextVar
_v24_skip_legacy_intro = ContextVar('v24_skip_legacy_intro', default=False)

@router.post("/publish/lesson")
def publish_lesson(body: LessonPublishRequest):

    with db() as con:
        c = con.execute(
            "SELECT * FROM course_projects WHERE course_key=?",
            (body.course_key,)
        ).fetchone()

        if not c:
            raise HTTPException(status_code=404, detail="Course not found")

        if body.part_no <= 1:
            l = con.execute(
                "SELECT * FROM course_lessons WHERE course_key=? AND lesson_no=?",
                (body.course_key, body.lesson_no)
            ).fetchone()
        else:
            l = con.execute(
                """
                SELECT * FROM course_lesson_parts
                WHERE course_key=? AND lesson_no=? AND part_no=?
                """,
                (body.course_key, body.lesson_no, body.part_no)
            ).fetchone()

        if not l:
            raise HTTPException(status_code=404, detail="Lesson post not found")

        assets = rows_to_dicts(con.execute("""
            SELECT * FROM course_assets
            WHERE course_key=? AND lesson_no=? AND part_no=?
            ORDER BY id
        """, (
            body.course_key,
            body.lesson_no,
            body.part_no
        )).fetchall())

        course = dict(c)
        lesson = dict(l)

    token = (
        os.getenv("CLIENT_TELEGRAM_BOT_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("BOT_TOKEN")
        or ""
    ).strip()

    if not token:
        raise HTTPException(status_code=400, detail="Telegram bot token missing")

    chat_id = (
        body.telegram_chat_id
        or course.get("telegram_chat_id")
        or ""
    ).strip()

    if not chat_id:
        raise HTTPException(status_code=400, detail="telegram_chat_id missing")

    post_text = str(
        lesson.get("telegram_post_text") or ""
    ).strip()

    lecture_text = str(
        lesson.get("lecture_text") or ""
    ).strip()

    text = (
        post_text
        or lesson.get("title")
        or "Lesson"
    )

    # SAME_CHAT_SEMANTIC_PARTS_V1
    #
    # lecture_parts_json is produced semantically by AI.
    # We do NOT split the lecture here by arbitrary character count.
    raw_parts = lesson.get("lecture_parts_json") or ""

    lecture_parts = []

    if raw_parts:
        try:
            parsed_parts = json.loads(raw_parts)

            if isinstance(parsed_parts, list):
                for idx, item in enumerate(parsed_parts, 1):
                    if not isinstance(item, dict):
                        continue

                    part_text = str(
                        item.get("text") or ""
                    ).strip()

                    if not part_text:
                        continue

                    part_title = str(
                        item.get("title")
                        or f"Частина {idx}"
                    ).strip()

                    lecture_parts.append({
                        "title": part_title,
                        "text": part_text,
                    })

        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"lecture_parts_json invalid: {e}"
            )

    # Backward-compatible fallback only for a short lecture.
    # We deliberately do NOT mechanically cut a long lecture here.
    if not lecture_parts and lecture_text:
        if len(lecture_text) <= 3800:
            lecture_parts = [{
                "title": "Частина 1",
                "text": lecture_text,
            }]
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "У лекції немає збережених смислових частин. "
                    "Спочатку виконайте AI-редагування/генерацію "
                    "та збережіть пост."
                )
            )

    if not lecture_parts:
        raise HTTPException(
            status_code=400,
            detail="Текст лекції або смислові частини відсутні"
        )

    # Technical validation only.
    # Semantic splitting must have already been done by AI.
    for idx, part in enumerate(lecture_parts, 1):
        if len(part["text"]) > 3800:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Смислова частина {idx} має "
                    f"{len(part['text'])} символів. "
                    "Вона перевищує hard limit 3800. "
                    "Перегенеруйте смислові частини AI."
                )
            )

    videos = [
        a for a in assets
        if str(a.get("asset_type") or "").lower() == "video"
    ]

    images = [
        a for a in assets
        if str(a.get("asset_type") or "").lower() in ("image", "photo")
    ]

    # AUTO_METHODOLOGY_PDF_ON_PUBLISH_V1: preflight BEFORE any Telegram sends.
    # Only lesson's own methodology documents, and only on main lesson publication.
    methodology_pdfs = []
    if body.part_no <= 1:
        from routes import methodology_library_api as _ml
        with _ml.connection() as _ml_con:
            _ml.ensure(_ml_con)
            _ml_rows = _ml_con.execute(
                "SELECT document_id, title, prompt, content, revision "
                "FROM methodology_documents "
                "WHERE course_key=? AND lesson_no=? AND archived_at IS NULL "
                "ORDER BY created_at, document_id",
                (body.course_key, body.lesson_no),
            ).fetchall()
            _ml_docs = [dict(_row) for _row in _ml_rows]
        for _doc in _ml_docs:
            _title = str(_doc.get("title") or _doc["document_id"])
            if not str(_doc.get("content") or "").strip():
                raise HTTPException(
                    status_code=422,
                    detail=f"Методичка '{_title}' порожня: публікацію зупинено до відправки в Telegram",
                )
            _pdf_path = _ml._ml_pdf_path(_doc["document_id"], _doc["revision"])
            if not _pdf_path.is_file() or _pdf_path.stat().st_size == 0:
                try:
                    _ml.ml_pdf_export(_ml.MLPdf(
                        document_id=_doc["document_id"],
                        expected_revision=_doc["revision"],
                    ))
                except Exception as _exc:
                    raise HTTPException(
                        status_code=500,
                        detail=f"Не вдалося створити PDF '{_title}': {_exc}",
                    ) from _exc
            if not _pdf_path.is_file() or _pdf_path.stat().st_size == 0:
                raise HTTPException(
                    status_code=500,
                    detail=f"PDF '{_title}' не знайдено після генерації",
                )
            methodology_pdfs.append((_title, _pdf_path))


    # GOOGLE_DRIVE_FIRST_LESSON_V2
    # Prepare every document and its public link before sending to Telegram.
    from services import methodology_drive_service as drive
    import hashlib

    drive_links = []

    for title, pdf_path in methodology_pdfs:
        pdf_path = Path(pdf_path)
        digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()

        with db() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS course_methodology_drive_links (
                    course_key TEXT NOT NULL,
                    lesson_no INTEGER NOT NULL,
                    document_title TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    drive_file_id TEXT NOT NULL,
                    drive_url TEXT NOT NULL,
                    PRIMARY KEY (course_key, lesson_no, document_title)
                )
            """)
            cached = con.execute("""
                SELECT sha256, drive_file_id, drive_url
                FROM course_methodology_drive_links
                WHERE course_key=? AND lesson_no=? AND document_title=?
            """, (body.course_key, body.lesson_no, title)).fetchone()
            con.commit()

        link = None

        if cached and cached["sha256"] == digest:
            try:
                service = drive.drive_service()
                remote = service.files().get(
                    fileId=cached["drive_file_id"],
                    fields="id,webViewLink,trashed"
                ).execute()

                if not remote.get("trashed"):
                    permissions = service.permissions().list(
                        fileId=remote["id"],
                        fields="permissions(type,role)"
                    ).execute().get("permissions", [])

                    is_public = any(
                        permission.get("type") == "anyone"
                        and permission.get("role") in (
                            "reader", "writer", "owner"
                        )
                        for permission in permissions
                    )

                    if not is_public:
                        service.permissions().create(
                            fileId=remote["id"],
                            body={"type": "anyone", "role": "reader"},
                            fields="id"
                        ).execute()

                    link = remote.get("webViewLink") or cached["drive_url"]
            except Exception:
                link = None

        if not link:
            uploaded = drive.upload(
                pdf_path,
                body.course_key,
                body.lesson_no,
                public=True
            )

            link = uploaded["drive_url"]

            with db() as con:
                con.execute("""
                    INSERT OR REPLACE INTO course_methodology_drive_links
                    (course_key, lesson_no, document_title,
                     sha256, drive_file_id, drive_url)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    body.course_key,
                    body.lesson_no,
                    title,
                    digest,
                    uploaded["drive_file_id"],
                    link
                ))
                con.commit()

        drive_links.append((title, link))

    # Publish the lecture as a Google Drive text document.
    # Use a plain UTF-8 file so the original text is preserved.
    import tempfile

    lecture_full = lecture_text or "\n\n".join(
        part["title"] + "\n" + part["text"]
        for part in lecture_parts
    )


    lecture_url = None

    if lecture_full.strip():
        lecture_hash = hashlib.sha256(
            lecture_full.encode("utf-8")
        ).hexdigest()

        with db() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS course_lecture_drive_links (
                    course_key TEXT NOT NULL,
                    lesson_no INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    drive_file_id TEXT NOT NULL,
                    drive_url TEXT NOT NULL,
                    PRIMARY KEY (course_key, lesson_no)
                )
            """)

            cached_lecture = con.execute("""
                SELECT sha256, drive_file_id, drive_url
                FROM course_lecture_drive_links
                WHERE course_key=? AND lesson_no=?
            """, (body.course_key, body.lesson_no)).fetchone()

            con.commit()

        if cached_lecture and cached_lecture["sha256"] == lecture_hash:
            try:
                service = drive.drive_service()
                remote = service.files().get(
                    fileId=cached_lecture["drive_file_id"],
                    fields="id,webViewLink,trashed"
                ).execute()

                if not remote.get("trashed"):
                    permissions = service.permissions().list(
                        fileId=remote["id"],
                        fields="permissions(type,role)"
                    ).execute().get("permissions", [])

                    if not any(
                        item.get("type") == "anyone"
                        and item.get("role") in ("reader", "writer", "owner")
                        for item in permissions
                    ):
                        service.permissions().create(
                            fileId=remote["id"],
                            body={"type": "anyone", "role": "reader"},
                            fields="id"
                        ).execute()

                    lecture_url = (
                        remote.get("webViewLink")
                        or cached_lecture["drive_url"]
                    )
            except Exception:
                lecture_url = None

        if not lecture_url:
            with tempfile.TemporaryDirectory() as tmp:
                lecture_file = Path(tmp) / "Лекція.txt"
                lecture_file.write_text(lecture_full, encoding="utf-8")

                service = drive.drive_service()
                from googleapiclient.http import MediaFileUpload

                root_folder = drive._folder(
                    service, "Регресолог — Методички"
                )
                course_folder = drive._folder(
                    service, str(body.course_key), root_folder
                )
                lesson_folder = drive._folder(
                    service, f"Урок {body.lesson_no}", course_folder
                )

                media = MediaFileUpload(
                    str(lecture_file),
                    mimetype="text/plain",
                    resumable=True
                )

                uploaded = service.files().create(
                    body={
                        "name": f"Лекція — урок {body.lesson_no}.txt",
                        "parents": [lesson_folder]
                    },
                    media_body=media,
                    fields="id,webViewLink"
                ).execute()

                service.permissions().create(
                    fileId=uploaded["id"],
                    body={"type": "anyone", "role": "reader"},
                    fields="id"
                ).execute()

                lecture_url = (
                    uploaded.get("webViewLink")
                    or "https://drive.google.com/file/d/"
                    + uploaded["id"] + "/view"
                )

                with db() as con:
                    con.execute("""
                        INSERT OR REPLACE INTO course_lecture_drive_links
                        (course_key, lesson_no, sha256,
                         drive_file_id, drive_url)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        body.course_key,
                        body.lesson_no,
                        lecture_hash,
                        uploaded["id"],
                        lecture_url
                    ))
                    con.commit()

    # All Drive operations are complete. Only now contact Telegram.
    button_rows = []

    if lecture_url:
        button_rows.append([{
            "text": "📖 Читати лекцію",
            "url": lecture_url
        }])

    # V22: Methodology buttons belong after the conclusion, not on the video.
    # Keep Drive preparation and caching unchanged.
    methodology_buttons_deferred_v22 = list(drive_links)
    for index in range(0, 0, 2):
        row = []
        for title, url in drive_links[index:index + 2]:
            row.append({
                "text": "📚 " + title[:35],
                "url": url
            })
        button_rows.append(row)

    markup = {"inline_keyboard": button_rows}

    # Validate the video before publishing the introduction.
    if videos:
        video = BASE_DIR / (videos[0].get("file_path") or "")
        if not video.is_file() or video.stat().st_size == 0:
            raise HTTPException(
                status_code=422,
                detail="Відеофайл уроку відсутній або порожній"
            )

    sent_messages = []

    # INTRO_BEFORE_VIDEO_V1
    # Publish the introduction before the video, after Drive preflight.
    intro_text = str(post_text or "").strip()

    if videos and intro_text and not _v24_skip_legacy_intro.get():
        real_chat_id, thread_id = _split_chat_id_and_thread(chat_id)

        intro_payload = {
            "chat_id": real_chat_id,
            "text": intro_text
        }

        if thread_id:
            intro_payload["message_thread_id"] = thread_id

        intro_url = (
            os.getenv(
                "TELEGRAM_BOT_API_BASE",
                "https://api.telegram.org"
            ).rstrip("/")
            + "/bot" + token + "/sendMessage"
        )

        intro_request = urllib.request.Request(
            intro_url,
            data=json.dumps(
                intro_payload, ensure_ascii=False
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(
            intro_request, timeout=30
        ) as response:
            intro_result = json.loads(
                response.read().decode("utf-8")
            )

        if not intro_result.get("ok"):
            raise HTTPException(
                status_code=502,
                detail="Не вдалося опублікувати вступ"
            )

        sent_messages.append(intro_result)

    if videos:
        video = BASE_DIR / (videos[0].get("file_path") or "")

        if not video.is_file():
            raise HTTPException(
                status_code=422,
                detail="Відеофайл уроку не знайдено"
            )

        tg = _telegram_send_file(
            token=token,
            method="sendVideo",
            chat_id=chat_id,
            file_field="video",
            file_path=video,
            extra={
                "caption": str(lesson.get("title") or "Урок")[:950],
                "supports_streaming": "true",
                "reply_markup": json.dumps(
                    markup, ensure_ascii=False
                )
            }
        )

        sent_messages.append(tg)

        # Large-video uploader does not forward reply_markup.
        # Attach buttons to the SAME video message after upload.
        if tg.get("ok"):
            video_message_id = (tg.get("result") or {}).get("message_id")
            if not video_message_id:
                raise HTTPException(
                    status_code=502,
                    detail="Telegram не повернув message_id відео"
                )

            real_chat_id, _ = _split_chat_id_and_thread(chat_id)
            markup_payload = {
                "chat_id": real_chat_id,
                "message_id": video_message_id,
                "reply_markup": markup
            }

            markup_url = (
                os.getenv(
                    "TELEGRAM_BOT_API_BASE",
                    "https://api.telegram.org"
                ).rstrip("/")
                + "/bot" + token + "/editMessageReplyMarkup"
            )

            markup_request = urllib.request.Request(
                markup_url,
                data=json.dumps(
                    markup_payload, ensure_ascii=False
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )

            with urllib.request.urlopen(
                markup_request, timeout=30
            ) as response:
                markup_result = json.loads(
                    response.read().decode("utf-8")
                )

            if not markup_result.get("ok"):
                raise HTTPException(
                    status_code=502,
                    detail="Telegram не підтвердив додавання кнопок"
                )

    else:
        real_chat_id, thread_id = _split_chat_id_and_thread(chat_id)

        payload = {
            "chat_id": real_chat_id,
            "text": str(lesson.get("title") or "Урок"),
            "reply_markup": markup
        }

        if thread_id:
            payload["message_thread_id"] = thread_id

        url = (
            os.getenv(
                "TELEGRAM_BOT_API_BASE",
                "https://api.telegram.org"
            ).rstrip("/")
            + "/bot" + token + "/sendMessage"
        )

        req = urllib.request.Request(
            url,
            data=json.dumps(
                payload, ensure_ascii=False
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(
            req,
            timeout=30,
            context=ssl._create_unverified_context()
        ) as resp:
            sent_messages.append(
                json.loads(resp.read().decode("utf-8"))
            )

    ok = any(bool(x.get("ok")) for x in sent_messages)
    first_ok = next(
        (x for x in reversed(sent_messages) if x.get("ok")),
        {}
    )
    msg_id = str(
        (first_ok.get("result") or {}).get("message_id") or ""
    )

    if not ok:
        raise HTTPException(
            status_code=502,
            detail="Telegram не підтвердив публікацію уроку"
        )

    nav_first = next((m for m in sent_messages if m.get('ok') and (m.get('result') or {}).get('message_id')), {})
    nav_message_id = str((nav_first.get('result') or {}).get('message_id') or msg_id)

    with db() as con:
        con.execute("""
            INSERT INTO course_publications
            (course_key, lesson_no, part_no, telegram_chat_id, telegram_message_id, status, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            body.course_key,
            body.lesson_no,
            body.part_no,
            chat_id,
            nav_message_id,
            "published" if ok else "error",
            "" if ok else json.dumps(sent_messages, ensure_ascii=False),
            now_iso()
        ))

        if ok:
            if body.part_no <= 1:
                con.execute("""
                    UPDATE course_lessons
                    SET status='published',
                        published_at=?,
                        updated_at=?
                    WHERE course_key=? AND lesson_no=?
                """, (
                    now_iso(),
                    now_iso(),
                    body.course_key,
                    body.lesson_no
                ))
            else:
                con.execute("""
                    UPDATE course_lesson_parts
                    SET status='published',
                        published_at=?,
                        updated_at=?
                    WHERE course_key=? AND lesson_no=? AND part_no=?
                """, (
                    now_iso(),
                    now_iso(),
                    body.course_key,
                    body.lesson_no,
                    body.part_no
                ))

        con.commit()

    export_all_to_backup()
    # COURSE_INTRO_NAV_V1 — update pinned navigation after successful publication
    if ok and body.part_no == 1:
        try:
            from services import course_intro_navigation as _cin_nav
            with db() as _nav_con:
                _cin_nav.refresh(_nav_con, body.course_key)
        except Exception as _nav_error:
            print('⚠️ Course intro navigation refresh:', _nav_error)

    return {
        "ok": ok,
        "message_id": msg_id,
        "sent_count": len(sent_messages),
        "videos_count": len(videos),
        "images_count": len(images),
        "telegram": sent_messages
    }




@router.get("/telegram/targets")
def telegram_targets():
    """
    Повертає список Telegram каналів/чатів для select у Courses.
    """

    targets = []

    try:
        tg_backup = BASE_DIR / "backups" / "telegram-latest.json"

        if tg_backup.exists():
            payload = json.loads(tg_backup.read_text(encoding="utf-8"))

            chats = (
                payload.get("chats")
                or payload.get("groups")
                or payload.get("targets")
                or payload.get("channels")
                or []
            )

            for ch in chats:
                title = (
                    ch.get("title")
                    or ch.get("name")
                    or ch.get("chat_title")
                    or ch.get("username")
                    or "Telegram target"
                )

                chat_id = (
                    ch.get("chat_id")
                    or ch.get("target_chat_id")
                    or ch.get("id")
                    or ""
                )

                username = ch.get("username") or ""

                if not chat_id:
                    continue

                targets.append({
                    "title": title,
                    "chat_id": str(chat_id),
                    "username": username,
                })

    except Exception as e:
        return {"ok": False, "error": str(e), "targets": []}

    # dedupe
    uniq = {}
    for t in targets:
        uniq[str(t["chat_id"])] = t

    return {
        "ok": True,
        "targets": list(uniq.values())
    }


# REGRESOLOG_BOT_LESSON_CATALOG_V1
class BotLessonPrepareRequest(BaseModel):
    course_key: str
    lesson_no: int

@router.post('/bot/lesson/prepare')
def bot_lesson_prepare(body: BotLessonPrepareRequest):
    # Prepare a lesson for personal bot; NO Telegram API calls.
    from routes import methodology_library_api as ml
    with db() as con:
        lesson = con.execute('SELECT title, lecture_text FROM course_lessons WHERE course_key=? AND lesson_no=?', (body.course_key, body.lesson_no)).fetchone()
        if not lesson:
            raise HTTPException(404, 'Lesson not found')
        parts = con.execute('SELECT part_no, title, lecture_text FROM course_lesson_parts WHERE course_key=? AND lesson_no=? ORDER BY part_no', (body.course_key, body.lesson_no)).fetchall()
        assets = rows_to_dicts(con.execute('SELECT * FROM course_assets WHERE course_key=? AND lesson_no=? ORDER BY id', (body.course_key, body.lesson_no)).fetchall())
    with ml.connection() as con:
        ml.ensure(con)
        docs = [dict(r) for r in con.execute('SELECT document_id, title, revision, content FROM methodology_documents WHERE course_key=? AND lesson_no=? AND archived_at IS NULL ORDER BY created_at, document_id', (body.course_key, body.lesson_no)).fetchall()]
    pdfs = []
    for doc in docs:
        if not str(doc['content'] or '').strip():
            continue
        path = ml._ml_pdf_path(doc['document_id'], doc['revision'])
        if not path.is_file():
            ml.ml_pdf_export(ml.MLPdf(document_id=doc['document_id'], expected_revision=doc['revision']))
        if not path.is_file():
            raise HTTPException(500, 'PDF not created: ' + doc['title'])
        pdfs.append({'document_id':doc['document_id'], 'title':doc['title'], 'revision':doc['revision']})
    # Only file-backed assets are served by bot V1. Others remain untouched.
    media = [a for a in assets if a.get('asset_type') in ('video','image','file','document')]
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS course_bot_lesson_packages (
            course_key TEXT NOT NULL, lesson_no INTEGER NOT NULL,
            published_at TEXT NOT NULL, PRIMARY KEY(course_key, lesson_no))''')
        con.execute('''INSERT INTO course_bot_lesson_packages(course_key,lesson_no,published_at)
            VALUES(?,?,?) ON CONFLICT(course_key,lesson_no) DO UPDATE SET published_at=excluded.published_at''',
            (body.course_key,body.lesson_no,now_iso()))
        con.commit()
    return {'ok':True,'prepared':True,'telegram_sent':False,'lesson_no':body.lesson_no,
            'lecture_parts':int(bool(str(lesson['lecture_text'] or '').strip()))+len(parts),
            'methodology_pdfs':len(pdfs),'assets':len(media),
            'note':'Lesson is available in personal bot; no Telegram messages were sent.'}


# COURSE_VIDEO_LECTURE_V1 — isolated transcription; never publishes or overwrites lesson
from services import course_video_lecture as _cvl

class CourseVideoLectureRequest(BaseModel):
    course_key: str
    lesson_no: int

@router.post('/lecture/from-video/start')
def course_video_lecture_start(body: CourseVideoLectureRequest):
    if body.lesson_no < 1:
        raise HTTPException(status_code=400, detail='Некоректний номер уроку')
    if not os.getenv('OPENAI_API_KEY', '').strip():
        raise HTTPException(status_code=400, detail='OPENAI_API_KEY відсутній')
    with db() as con:
        lesson = con.execute('SELECT 1 FROM course_lessons WHERE course_key=? AND lesson_no=?',
                             (body.course_key, body.lesson_no)).fetchone()
        if not lesson:
            raise HTTPException(status_code=404, detail='Урок не знайдено')
        try:
            asset_id, video = _cvl.find_main_video(con, BASE_DIR, body.course_key, body.lesson_no)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    job_id = _cvl.start(DB_PATH, BASE_DIR, body.course_key, body.lesson_no, asset_id, video)
    return {'ok': True, 'job_id': job_id}

@router.get('/lecture/from-video/status/{job_id}')
def course_video_lecture_status(job_id: str):
    job = _cvl.status(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='Завдання не знайдено (можливо, сервер перезапущено)')
    return {'ok': True, **job}

@router.get('/lecture/from-video/result')
def course_video_lecture_result(course_key: str, lesson_no: int):
    with db() as con:
        result = _cvl.get_result(con, course_key, lesson_no)
    return {'ok': True, 'result': result}



# COURSE_DELETE_LESSON_V1
class CourseLessonDeleteRequest(BaseModel):
    course_key: str
    lesson_no: int


@router.post('/lesson/delete')
def delete_lesson_from_constructor(body: CourseLessonDeleteRequest):
    """Remove one lesson's local records; retain external Telegram/Drive objects."""
    if body.lesson_no < 1 or not body.course_key.strip():
        raise HTTPException(status_code=400, detail='Некоректний курс або номер уроку')

    from datetime import datetime as _dt
    import json as _json
    import shutil as _shutil

    stamp = _dt.now().strftime('%Y%m%d_%H%M%S_%f')
    trash_dir = BACKUP_DIR / ('deleted_lesson_' + stamp)
    uploads_root = UPLOAD_DIR.resolve()
    moved = []
    con = sqlite3.connect(str(DB_PATH), timeout=30)
    con.row_factory = sqlite3.Row
    try:
        exists = con.execute(
            'SELECT id FROM course_lessons WHERE course_key=? AND lesson_no=?',
            (body.course_key, body.lesson_no)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail='Урок не знайдено')

        # Only tables explicitly scoped by both course_key and lesson_no.
        tables = []
        for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            cols = {r['name'] for r in con.execute('PRAGMA table_info("' + table.replace('"', '""') + '")')}
            if 'course_key' in cols and 'lesson_no' in cols:
                tables.append(table)

        assets = con.execute(
            'SELECT file_path FROM course_assets WHERE course_key=? AND lesson_no=? AND file_path IS NOT NULL',
            (body.course_key, body.lesson_no)
        ).fetchall()
        paths = []
        for row in assets:
            raw = row['file_path']
            if not raw:
                continue
            path = Path(raw)
            if not path.is_absolute():
                path = BASE_DIR / path
            path = path.resolve()
            # Never touch files outside the dedicated course uploads tree.
            if path.is_relative_to(uploads_root) and path.is_file() and path not in paths:
                paths.append(path)

        # Create a restorable database snapshot before destructive operations.
        trash_dir.mkdir(parents=True, exist_ok=False)
        backup_con = sqlite3.connect(str(trash_dir / 'content_before_delete.sqlite'))
        try:
            con.backup(backup_con)
        finally:
            backup_con.close()

        con.execute('BEGIN IMMEDIATE')
        # Preserve uploaded files in a quarantine folder, not permanent deletion.
        for path in paths:
            target = trash_dir / 'files' / path.relative_to(uploads_root)
            target.parent.mkdir(parents=True, exist_ok=True)
            _shutil.move(str(path), str(target))
            moved.append((path, target))

        counts = {}
        for table in tables:
            safe = '"' + table.replace('"', '""') + '"'
            cur = con.execute(
                f'DELETE FROM {safe} WHERE course_key=? AND lesson_no=?',
                (body.course_key, body.lesson_no)
            )
            counts[table] = cur.rowcount

        (trash_dir / 'manifest.json').write_text(_json.dumps({
            'course_key': body.course_key, 'lesson_no': body.lesson_no,
            'deleted_rows': counts,
            'files': [str(src) for src, _ in moved],
            'note': 'Telegram and Google Drive remote objects were not deleted.'
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        con.commit()
        return {'ok': True, 'deleted': True, 'lesson_no': body.lesson_no,
                'backup': str(trash_dir), 'deleted_rows': counts}
    except Exception:
        con.rollback()
        for src, dest in reversed(moved):
            try:
                src.parent.mkdir(parents=True, exist_ok=True)
                _shutil.move(str(dest), str(src))
            except Exception:
                pass
        raise
    finally:
        con.close()


# COURSE_INTRO_NAV_V1 — course-level introduction, not lesson special intro
from services import course_intro_navigation as _cin

class CourseIntroductionSaveRequest(BaseModel):
    course_key: str
    intro_text: str = ''
    ai_prompt: str = ''

class CourseIntroductionRequest(BaseModel):
    course_key: str
    telegram_chat_id: Optional[str] = None

@router.get('/introduction/{course_key}')
def course_introduction_get(course_key: str):
    with db() as con:
        _cin.ensure(con)
        row=con.execute('SELECT * FROM course_introductions WHERE course_key=?',(course_key,)).fetchone()
        return {'ok':True,'introduction':dict(row) if row else None}

@router.post('/introduction/save')
def course_introduction_save(body: CourseIntroductionSaveRequest):
    with db() as con:
        _cin.ensure(con)
        if not con.execute('SELECT 1 FROM course_projects WHERE course_key=?',(body.course_key,)).fetchone():
            raise HTTPException(404,'Курс не знайдено')
        con.execute('''INSERT INTO course_introductions(course_key,intro_text,ai_prompt,updated_at)
          VALUES(?,?,?,?) ON CONFLICT(course_key) DO UPDATE SET intro_text=excluded.intro_text,
          ai_prompt=excluded.ai_prompt,updated_at=excluded.updated_at''',
          (body.course_key,body.intro_text,body.ai_prompt,now_iso()))
        con.commit()
    return {'ok':True}

# DARIA_INSTRUCTOR_PROFILE_V1 — підтверджений користувачем профіль викладача.
DARIA_INSTRUCTOR_PROFILE_V1 = """Ти пишеш від імені Дарії Побережної (Даші Побережної).
Підтверджені відомості: Дарія Побережна — кармолог, квантовий регресолог за методом Анни Дмитрієвої, інструктор і викладач німецької техніки Божественного Вирівнювання (БВ), авторка навчальних і методичних матеріалів із кармології, арканології та БВ. Має досвід понад шість років у цих практиках (за інформацією, наданою авторкою).
Професійні напрями: кармічні закономірності, особиста відповідальність, кармічний менеджмент; регресійні практики самопізнання; сеанси й навчання БВ; арканологія призначення, символічна система 22 Старших Арканів, цикли життя, таланти, призначення.
Пиши українською, природно, професійно й доброзичливо, від першої особи. Коротко представляй Дарію, але роби акцент на темі саме поточного курсу. Для арканології — кармологія й арканологія; для БВ — інструкторська діяльність; для регресії — квантова регресія. Не змішуй методики без потреби.
Перед написанням вступу враховуй назву й опис курсу, фактичні назви всіх уроків у послідовності, доступні тексти лекцій і методологічну базу. Поясни, що студенти розглянуть у конкретних уроках. Не вигадуй теми, яких немає в програмі.
Не вигадуй дипломи, сертифікати, кількість студентів чи сеансів, нагороди, медичну кваліфікацію або інші роки досвіду. Не обіцяй лікування чи гарантовані результати. Духовні практики не замінюють медичну допомогу. Дарія не позиціонує себе як провидиця і не передбачає майбутнє."""

@router.post('/introduction/generate')
def course_introduction_generate(body: CourseIntroductionRequest):
    with db() as con:
        _cin.ensure(con)
        course=con.execute('SELECT * FROM course_projects WHERE course_key=?',(body.course_key,)).fetchone()
        if not course: raise HTTPException(404,'Курс не знайдено')
        saved=con.execute('SELECT * FROM course_introductions WHERE course_key=?',(body.course_key,)).fetchone()
        lessons=con.execute('SELECT lesson_no,title,topic,lecture_text FROM course_lessons WHERE course_key=? ORDER BY lesson_no',(body.course_key,)).fetchall()
    if not os.getenv('OPENAI_API_KEY','').strip(): raise HTTPException(400,'Відсутній OPENAI_API_KEY')
    grounding={'course_title':course['title'],'course_description':course['description'],
      'verified_lecturer_information':course['ai_system_prompt'],
      'methodology_context':str(course['methodology_context'] or '')[:4500],
      'lessons':[{'number':x['lesson_no'],'title':x['title'],'topic':x['topic'],
                  'lecture_excerpt':str(x['lecture_text'] or '')[:900]} for x in lessons],
      'author_instructions':str(saved['ai_prompt'] or '') if saved else ''}
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],timeout=120)
    response=client.chat.completions.create(model=os.getenv('OPENAI_MODEL','gpt-4o-mini'),
      messages=[{'role':'system','content':DARIA_INSTRUCTOR_PROFILE_V1}, {'role':'system','content':('Напиши українською вступ до навчального курсу від першої особи викладача. '
      'Використовуй лише підтверджені факти з переданих даних. Не вигадуй освіту, сертифікати, досвід, '
      'програму або обіцянки результатів. Якщо даних про викладача недостатньо, не згадуй їх. '
      'Коротко привітай студентів, поясни мету і реальні теми курсу. '
      'Окремо представ програму курсу за порядком уроків: Урок 1 — його реальна назва і тема, Урок 2 — його реальна назва і тема, і так далі. '
      'Не вигадуй теми уроків, якщо назва і зміст не задані. Не називай технічну назву «Урок N» темою. '
      'Не додавай URL чи вигаданих кнопок. Обсяг до 3000 символів.')},
      {'role':'user','content':json.dumps(grounding,ensure_ascii=False)}],temperature=0.3)
    return {'ok':True,'draft':(response.choices[0].message.content or '').strip()}

@router.post('/introduction/publish')
def course_introduction_publish(body: CourseIntroductionRequest):
    with db() as con:
        course=con.execute('SELECT telegram_chat_id FROM course_projects WHERE course_key=?',(body.course_key,)).fetchone()
        if not course: raise HTTPException(404,'Курс не знайдено')
        result=_cin.publish(con,body.course_key,body.telegram_chat_id or course['telegram_chat_id'])
    return {'ok':True,**result}

@router.post('/introduction/navigation/refresh')
def course_introduction_refresh(body: CourseIntroductionRequest):
    with db() as con: result=_cin.refresh(con,body.course_key)
    return {'ok':True,**result}


# LESSON_TITLES_EDITOR_V1: edit only the lesson title; preserve every other field.
class CourseLessonTitleRequest(BaseModel):
    course_key: str
    lesson_no: int
    title: str

@router.post('/lesson/title/save')
def course_lesson_title_save(body: CourseLessonTitleRequest):
    if body.lesson_no < 1:
        raise HTTPException(status_code=400, detail='Невірний номер уроку')
    title=(body.title or '').strip()
    if not title or len(title)>180:
        raise HTTPException(status_code=400, detail='Назва повинна містити від 1 до 180 символів')
    with db() as con:
        cur=con.execute('''UPDATE course_lessons SET title=?,updated_at=?
            WHERE course_key=? AND lesson_no=?''',
            (title,now_iso(),body.course_key,body.lesson_no))
        if cur.rowcount!=1:
            raise HTTPException(status_code=404, detail='Урок не знайдено')
        con.commit()
    export_all_to_backup()
    _gp_sync_lesson(BASE_DIR.parent,body.course_key,body.lesson_no)
    return {'ok':True,'title':title}


# COURSE_PUBLICATION_RESET_V1: Manual reconciliation after deleting a lesson in Telegram.
class CourseLessonPublicationResetRequest(BaseModel):
    course_key: str
    lesson_no: int

@router.post('/introduction/navigation/lesson/reset')
def course_lesson_publication_reset(body: CourseLessonPublicationResetRequest):
    if body.lesson_no < 1:
        raise HTTPException(400, 'Некоректний номер уроку')
    with db() as con:
        from services import course_intro_navigation as _reset_nav
        _reset_nav.ensure(con)
        if not con.execute('SELECT 1 FROM course_lessons WHERE course_key=? AND lesson_no=?',
                           (body.course_key,body.lesson_no)).fetchone():
            raise HTTPException(404, 'Урок не знайдено в базі курсу')
        intro=con.execute('SELECT telegram_chat_id FROM course_introductions WHERE course_key=?',
                          (body.course_key,)).fetchone()
        if not intro or not intro['telegram_chat_id']:
            raise HTTPException(400,'Спочатку налаштуйте Telegram-канал вступу')
        chat=_reset_nav.chat_id_only(intro['telegram_chat_id'])
        # Only deactivate publications associated with this course, lesson and channel.
        # Keep rows for audit and do not delete any content or Telegram messages.
        rows=con.execute("SELECT id,telegram_chat_id FROM course_publications WHERE course_key=? AND lesson_no=? AND status='published'",
            (body.course_key,body.lesson_no)).fetchall()
        ids=[r['id'] for r in rows if _reset_nav.chat_id_only(r['telegram_chat_id'])==chat]
        for pub_id in ids:
            con.execute("UPDATE course_publications SET status='unpublished_manual' WHERE id=?",(pub_id,))
        con.commit()
        try:
            navigation=_reset_nav.refresh(con,body.course_key)
        except Exception as exc:
            raise HTTPException(502,'Статус уроку скинуто в базі, але навігацію не оновлено: '+str(exc))
    return {'ok':True,'lesson_no':body.lesson_no,'reset_publications':len(ids),'navigation':navigation}


# POSTS_MEDIA_SAFE_DELETE_V1
class SafePostDeleteRequest(BaseModel):
    course_key: str
    lesson_no: int
    part_no: int


@router.post("/lesson/part/delete-safe")
def delete_lesson_part_safe_v1(body: SafePostDeleteRequest):
    if body.part_no == 1:
        # First post is stored in course_lessons. Promote the next post
        # transactionally, or clear the first post if it is the only one.
        import shutil
        from datetime import datetime
        with db() as con:
            lesson = con.execute("SELECT * FROM course_lessons WHERE course_key=? AND lesson_no=?", (body.course_key, body.lesson_no)).fetchone()
            if not lesson:
                raise HTTPException(status_code=404, detail="Урок не знайдено")
            active = con.execute("SELECT 1 FROM course_publications WHERE course_key=? AND lesson_no=? AND status='published' LIMIT 1", (body.course_key,body.lesson_no)).fetchone()
            if active:
                raise HTTPException(status_code=409, detail="Є опубліковані пости цього уроку. Спочатку скиньте їхні статуси, щоб не зламати посилання Telegram")
            # Database backup before any mutation.
            backup_dir = BASE_DIR / "backups" / "deleted_course_posts" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            backup_dir.mkdir(parents=True,exist_ok=True)
            backup_db = backup_dir / "courses_before_post1.sqlite"
            with sqlite3.connect(str(backup_db)) as backup_con:
                con.backup(backup_con)
            assets = con.execute("SELECT id,file_path FROM course_assets WHERE course_key=? AND lesson_no=? AND part_no=1",(body.course_key,body.lesson_no)).fetchall()
            for asset in assets:
                if asset['file_path']:
                    src = BASE_DIR / asset['file_path']
                    if src.exists() and src.is_file():
                        shutil.copy2(src,backup_dir / (str(asset['id'])+'_'+src.name))
            next_post = con.execute("SELECT * FROM course_lesson_parts WHERE course_key=? AND lesson_no=? ORDER BY part_no LIMIT 1",(body.course_key,body.lesson_no)).fetchone()
            cols = ('title','topic','ai_prompt','lecture_text','lecture_parts_json','telegram_post_text','status')
            try:
                con.execute('BEGIN')
                con.execute("DELETE FROM course_assets WHERE course_key=? AND lesson_no=? AND part_no=1",(body.course_key,body.lesson_no))
                # No published messages remain; stale unpublished metadata cannot
                # be used as future navigation targets.
                con.execute("DELETE FROM course_publications WHERE course_key=? AND lesson_no=?",(body.course_key,body.lesson_no))
                if next_post:
                    values = [next_post[c] for c in cols]
                    con.execute("UPDATE course_lessons SET " + ','.join(c+'=?' for c in cols) + ",published_at=NULL,updated_at=CURRENT_TIMESTAMP WHERE course_key=? AND lesson_no=?",(*values,body.course_key,body.lesson_no))
                    promoted_no = int(next_post['part_no'])
                    con.execute("DELETE FROM course_lesson_parts WHERE id=?",(next_post['id'],))
                    con.execute("UPDATE course_assets SET part_no=1 WHERE course_key=? AND lesson_no=? AND part_no=?",(body.course_key,body.lesson_no,promoted_no))
                    # Re-number remaining parts using temporary negative values to
                    # avoid UNIQUE(course_key,lesson_no,part_no) collisions.
                    remaining = con.execute("SELECT id,part_no FROM course_lesson_parts WHERE course_key=? AND lesson_no=? ORDER BY part_no",(body.course_key,body.lesson_no)).fetchall()
                    for i,r in enumerate(remaining,2):
                        con.execute("UPDATE course_lesson_parts SET part_no=? WHERE id=?",(-i,r['id']))
                        con.execute("UPDATE course_assets SET part_no=? WHERE course_key=? AND lesson_no=? AND part_no=?",(-i,body.course_key,body.lesson_no,r['part_no']))
                    for i,r in enumerate(remaining,2):
                        con.execute("UPDATE course_lesson_parts SET part_no=? WHERE id=?",(i,r['id']))
                        con.execute("UPDATE course_assets SET part_no=? WHERE course_key=? AND lesson_no=? AND part_no=?",(i,body.course_key,body.lesson_no,-i))
                else:
                    con.execute("UPDATE course_lessons SET title='',topic='',ai_prompt='',lecture_text='',lecture_parts_json='[]',telegram_post_text='',status='draft',published_at=NULL,updated_at=CURRENT_TIMESTAMP WHERE course_key=? AND lesson_no=?",(body.course_key,body.lesson_no))
                con.commit()
            except Exception:
                con.rollback()
                raise
        export_all_to_backup()
        return {'ok':True,'part_no':1,'promoted':bool(next_post),'backup':str(backup_dir)}
    if body.part_no < 1:
        raise HTTPException(status_code=400, detail="Невірний номер поста")
    import shutil
    from datetime import datetime
    with db() as con:
        part = con.execute("SELECT id FROM course_lesson_parts WHERE course_key=? AND lesson_no=? AND part_no=?", (body.course_key,body.lesson_no,body.part_no)).fetchone()
        if not part:
            raise HTTPException(status_code=404, detail="Пост не знайдено")
        published = con.execute("SELECT 1 FROM course_publications WHERE course_key=? AND lesson_no=? AND part_no=? AND status='published' LIMIT 1", (body.course_key,body.lesson_no,body.part_no)).fetchone()
        if published:
            raise HTTPException(status_code=409, detail="Пост уже опублікований у Telegram. Спочатку зніміть статус публікації, щоб не залишити активне посилання")
        assets = con.execute("SELECT id,file_path FROM course_assets WHERE course_key=? AND lesson_no=? AND part_no=?", (body.course_key,body.lesson_no,body.part_no)).fetchall()
        quarantine = BASE_DIR / "backups" / "deleted_course_posts" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        for a in assets:
            if a['file_path']:
                src = BASE_DIR / a['file_path']
                if src.exists() and src.is_file():
                    quarantine.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, quarantine / (str(a['id']) + "_" + src.name))
        con.execute("DELETE FROM course_assets WHERE course_key=? AND lesson_no=? AND part_no=?", (body.course_key,body.lesson_no,body.part_no))
        con.execute("DELETE FROM course_lesson_parts WHERE course_key=? AND lesson_no=? AND part_no=?", (body.course_key,body.lesson_no,body.part_no))
        con.commit()
    export_all_to_backup()
    return {"ok":True,"part_no":body.part_no,"quarantine":str(quarantine)}


@router.post("/assets/video/delete-safe")
def delete_video_asset_safe_v1(body: AssetDeleteRequest):
    import shutil
    from datetime import datetime
    with db() as con:
        row = con.execute("SELECT * FROM course_assets WHERE id=?", (body.asset_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Відео не знайдено")
        asset = dict(row)
        if asset.get('asset_type') != 'video':
            raise HTTPException(status_code=400, detail="Цей endpoint призначений тільки для відео")
        quarantine = BASE_DIR / "backups" / "deleted_course_videos" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if asset.get('file_path'):
            src = BASE_DIR / asset['file_path']
            if src.exists() and src.is_file():
                quarantine.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, quarantine / (str(body.asset_id) + "_" + src.name))
        con.execute("DELETE FROM course_assets WHERE id=?", (body.asset_id,))
        con.commit()
    export_all_to_backup()
    return {"ok":True,"deleted_asset_id":body.asset_id,"quarantine":str(quarantine)}


# CALC_ANIMATION_V1: isolated animation routes; no Telegram publication is triggered.
from fastapi.responses import FileResponse as _CalcFileResponse
from services.course_calculation_animation import (render as _calc_render, probe_seconds as _calc_probe, suggest_cues as _calc_suggest, distribute as _calc_distribute, DEFAULT_CUES as _calc_defaults)
_calc_root = DATA_DIR / 'course_calculation_animations'
_calc_root.mkdir(parents=True,exist_ok=True)

def _calc_dir(course_key: str, lesson_no: int):
    if not re.fullmatch(r'[a-zA-Z0-9а-яА-ЯіїєґІЇЄҐ_-]{1,120}',course_key):
        raise HTTPException(400,'Некоректний ключ курсу')
    if not (1<=lesson_no<=1000):raise HTTPException(400,'Некоректний номер уроку')
    folder=_calc_root/course_key/str(lesson_no);folder.mkdir(parents=True,exist_ok=True)
    return folder

@router.post('/animation/upload-audio')
async def calc_animation_upload(course_key: str=Form(...),lesson_no: int=Form(...),file: UploadFile=File(...)):
    folder=_calc_dir(course_key,lesson_no)
    suffix=Path(file.filename or '').suffix.lower()
    if suffix not in {'.mp3','.m4a','.wav','.mp4','.ogg','.aac'}:raise HTTPException(400,'Дозволено MP3, M4A, WAV, MP4, OGG, AAC')
    target=folder/('audio'+suffix)
    temp=folder/('incoming_'+uuid.uuid4().hex+suffix)
    size=0
    try:
        with temp.open('wb') as out:
            while chunk:=await file.read(1024*1024):
                size+=len(chunk)
                if size>150*1024*1024:raise HTTPException(413,'Максимум 150 МБ')
                out.write(chunk)
        temp.replace(target)
        for old in folder.glob('audio.*'):
            if old!=target:old.unlink(missing_ok=True)
        return {'ok':True,'filename':target.name,'bytes':size}
    finally:temp.unlink(missing_ok=True)

class _CalcPlanRequest(BaseModel):
    course_key: str
    lesson_no: int
    date: str='25.04.1988'
    use_ai: bool=True
    methodology: str=''

@router.post('/animation/plan')
def calc_animation_plan(req:_CalcPlanRequest):
    folder=_calc_dir(req.course_key,req.lesson_no)
    files=list(folder.glob('audio.*'))
    if not files:raise HTTPException(400,'Спочатку завантаж аудіо лектора')
    audio=files[0]
    ffprobe=shutil.which('ffprobe') or '/usr/local/bin/ffprobe'
    duration=_calc_probe(ffprobe,audio)
    methodology=req.methodology.strip()
    if len(methodology)<30:raise HTTPException(400,'Встав текст методики (не менше 30 символів)')
    if len(methodology)>30000:raise HTTPException(400,'Максимум 30000 символів методики')
    (folder/'methodology.txt').write_text(methodology,encoding='utf-8')
    transcript=''
    warnings=[]
    if req.use_ai:
        key=os.getenv('OPENAI_API_KEY','').strip()
        if not key:raise HTTPException(400,'Для AI-синхронізації потрібен OPENAI_API_KEY')
        try:cues,transcript,warnings=_calc_suggest(audio,duration,req.date,methodology,key)
        except Exception as exc:raise HTTPException(400,'Помилка AI-синхронізації: '+str(exc)[:300])
    else:
        raise HTTPException(400,'Режим без AI для довільної методики вимкнено: він підставляв чужі формули. Скористайся AI-синхронізацією.')
    # CONTENT_AI_DESIGN_PIPELINE_FIX_V1
    from services.animation_design_pipeline_fix import enrich as _design_enrich
    # CONTENT_AI_AUDIO_DESIGN_INTEGRATION_V1
    from services.animation_audio_design_integration import design as _ca_design
    cues=_ca_design(cues)
    plan={'date':req.date,'duration':duration,'cues':cues,'transcript':transcript,'warnings':warnings,'methodology':methodology}
    (folder/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    return {'ok':True,**plan}

class _CalcRenderRequest(BaseModel):
    course_key: str
    lesson_no: int
    date: str='25.04.1988'
    cues: list

@router.post('/animation/render')
def calc_animation_render(req:_CalcRenderRequest):
    folder=_calc_dir(req.course_key,req.lesson_no)
    files=list(folder.glob('audio.*'))
    if not files:raise HTTPException(400,'Аудіо не знайдено')
    if not 1<=len(req.cues)<=30:raise HTTPException(400,'Потрібно від 1 до 30 кроків')
    # CALC_METHODOLOGY_V2: verify exact text against saved methodology before rendering.
    method_file=folder/'methodology.txt'
    if not method_file.exists():raise HTTPException(400,'Спочатку встав методику та створи AI-план')
    methodology=method_file.read_text(encoding='utf-8')
    for cue in req.cues:
        if not isinstance(cue,dict):raise HTTPException(400,'Некоректний крок')
        for field in ('formula','result'):
            val=str(cue.get(field,'')).strip()

    # CONTENT_AI_SCENE_PLANNER_V22 preflight
    from services.animation_scene_planner_v22 import enrich as _v22_enrich, check as _v22_check
    duration=_calc_probe(shutil.which('ffprobe') or '/usr/local/bin/ffprobe',files[0])
    # CONTENT_AI_AUTO_REPAIR_V23
    from services.animation_auto_repair_v23 import repair as _v23_repair
    try:
        cues_v23=_v23_repair(req.cues,duration)
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        raise HTTPException(400,str(exc))
    issues=_v22_check(cues_v23,duration)
    if issues:raise HTTPException(400,'V22 Visual QA: '+'; '.join(issues[:8]))
    # CONTENT_AI_AUDIO_DESIGN_INTEGRATION_V1 render
    from services.animation_audio_design_integration import design as _ca_design_render
    # CONTENT_AI_EDITOR_SYNC_V50: preserve authored content/design after V22/V23 normalization.
    cues_v22=_ca_design_render(_v22_enrich(cues_v23,duration))
    for idx, authored in enumerate(req.cues):
        if not isinstance(authored,dict):continue
        rendered=cues_v22[idx]
        for key in ('title','formula','result','bg','color_title','color_formula','color_result',
                    'blocks','block_motion','speed','design_items','design_blocks','design_type'):
            if key in authored:rendered[key]=authored[key]
        if authored.get('manual_content_override'):
            rendered['manual_content_override']=True
            rendered['design_items']=[str(authored.get(k,'')) for k in ('formula','result') if str(authored.get(k,'')).strip()]
            rendered['design_blocks']=[{'role':k,'text':str(authored.get(k,''))} for k in ('title','formula','result') if str(authored.get(k,'')).strip()]
            # Keep explicitly selected composition type when present.
            if authored.get('scene_type'):rendered['scene_type']=authored['scene_type']
    ffmpeg=shutil.which('ffmpeg') or '/usr/local/bin/ffmpeg'
    ffprobe=shutil.which('ffprobe') or '/usr/local/bin/ffprobe'
    output=folder/'animation.mp4'
    try:info=_calc_render(files[0],output,req.date,cues_v22,ffmpeg,ffprobe)
    except Exception as exc:raise HTTPException(400,str(exc)[:1000])
    return {'ok':True,'download_url':f'/api/courses/animation/video/{req.course_key}/{req.lesson_no}','duration':info['duration']}

@router.get('/animation/video/{course_key}/{lesson_no}')
def calc_animation_video(course_key:str,lesson_no:int):
    path=_calc_dir(course_key,lesson_no)/'animation.mp4'
    if not path.exists():raise HTTPException(404,'Відео ще не створено')
    return _CalcFileResponse(str(path),media_type='video/mp4',filename=f'calculation_{lesson_no}.mp4')

# CALC_METHODOLOGY_V2 installed

# CALC_RELAXED_VALIDATION_V4


# UNIVERSAL_ANIMATION_V8_API
from pydantic import BaseModel as _V8Model
from pathlib import Path as _V8Path
import json as _v8_json
class _V8Style(_V8Model):
    heading:str=''
    colors:dict={}

@router.get('/animation/studio/style')
def _v8_get_style():
    p=_V8Path(__file__).resolve().parents[2]/'calculation_animation_settings.json'
    try:return _v8_json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {'heading':'','colors':{}}

@router.post('/animation/studio/style')
def _v8_save_style(req:_V8Style):
    import re as _v8_re
    if len(req.heading)>120:raise HTTPException(400,'Заголовок занадто довгий')
    allowed={'background','eyebrow','title','formula','result','date'}
    for k,v in req.colors.items():
        if k not in allowed or not isinstance(v,str) or not _v8_re.fullmatch(r'#[0-9a-fA-F]{6}',v):
            raise HTTPException(400,'Некоректний колір')
    p=_V8Path(__file__).resolve().parents[2]/'calculation_animation_settings.json'
    try:cfg=_v8_json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):cfg={}
    cfg.update({'heading':req.heading,'colors':req.colors})
    tmp=p.with_suffix('.tmp');tmp.write_text(_v8_json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
    return {'ok':True}


# CALC_STUDIO_V7
from fastapi import Query as _calc_query
from datetime import datetime
from fastapi.responses import FileResponse as _CalcStudioFileResponse
from pydantic import BaseModel as _CalcStudioModel
import subprocess as _calc_subprocess
from datetime import datetime as _calc_datetime

class _CalcStudioAudioRequest(_CalcStudioModel):
    course_key: str
    lesson_no: int
    trim_start: float=0
    trim_end: float=0
    cut_start: float=0
    cut_end: float=0
    highpass: bool=False
    noise_reduction: float=0
    compressor: bool=False
    eq_low: float=0
    eq_mid: float=0
    eq_high: float=0

@router.get('/animation/studio/audio/{course_key}/{lesson_no}')
def calc_studio_audio(course_key:str,lesson_no:int):
    folder=_calc_dir(course_key,lesson_no)
    files=sorted(folder.glob('audio.*'))
    if not files:raise HTTPException(404,'Аудіо не завантажено')
    return _CalcStudioFileResponse(str(files[0]),media_type=('audio/wav' if files[0].suffix=='.wav' else 'audio/mpeg'))

@router.get('/animation/studio/plan/{course_key}/{lesson_no}')
def calc_studio_plan(course_key:str,lesson_no:int):
    path=_calc_dir(course_key,lesson_no)/'plan.json'
    if not path.exists():return {'ok':True,'cues':[]}
    try:return {'ok':True,**json.loads(path.read_text(encoding='utf-8'))}
    except Exception:raise HTTPException(400,'Не вдалося прочитати план')

class _CalcStudioSavePlan(_CalcStudioModel):
    course_key:str
    lesson_no:int
    date:str='25.04.1988'
    cues:list

@router.post('/animation/studio/save-plan')
def calc_studio_save_plan(req:_CalcStudioSavePlan):
    folder=_calc_dir(req.course_key,req.lesson_no)
    if not 1<=len(req.cues)<=30:raise HTTPException(400,'Потрібно 1–30 сцен')
    try:
        for cue in req.cues:
            if not isinstance(cue,dict):raise ValueError('Сцена має бути об’єктом')
            start=float(cue['start'])
            if not (0<=start<=3600):raise ValueError('Час поза межами')
            for field in ('title','formula','result'):
                if len(str(cue.get(field,'')))>1500:raise ValueError('Занадто довгий текст')
        cues=sorted(req.cues,key=lambda c:float(c['start']))
    except (KeyError,TypeError,ValueError) as exc:raise HTTPException(400,str(exc))
    path=folder/'plan.json'
    old={}
    if path.exists():
        try:old=json.loads(path.read_text(encoding='utf-8'))
        except Exception:pass
    old.update({'date':req.date,'cues':cues})
    temp=folder/'plan_v7.tmp'
    temp.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(path)
    return {'ok':True,'cues':cues}

@router.post('/animation/studio/process-audio')
def calc_studio_process_audio(req:_CalcStudioAudioRequest):
    folder=_calc_dir(req.course_key,req.lesson_no)
    files=sorted(folder.glob('audio.*'))
    if not files:raise HTTPException(400,'Спочатку завантаж аудіо')
    source=files[0]
    ffmpeg=shutil.which('ffmpeg')
    ffprobe=shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:raise HTTPException(400,'Потрібні ffmpeg і ffprobe')
    try:
        duration=float(_calc_probe(ffprobe,source))
        a,b=float(req.trim_start),float(req.trim_end)
        c,d=float(req.cut_start),float(req.cut_end)
        if not (0<=a<duration):raise ValueError('Некоректний початок')
        if b==0:b=duration
        if not (a<b<=duration):raise ValueError('Некоректний кінець')
        if c or d:
            if not (a<=c<d<=b):raise ValueError('Вирізання має бути всередині обраного фрагмента')
        if not (0<=req.noise_reduction<=1):raise ValueError('Шумозаглушення 0–1')
        for v in (req.eq_low,req.eq_mid,req.eq_high):
            if not (-12<=v<=12):raise ValueError('Еквалайзер від −12 до +12 dB')
        filters=[]
        if req.highpass:filters.append('highpass=f=80')
        if req.noise_reduction>0:filters.append(f'afftdn=nr={4+12*req.noise_reduction:.1f}:nf=-55:tn=1')
        if req.eq_low:filters.append(f'equalizer=f=160:t=q:w=1:g={req.eq_low:.1f}')
        if req.eq_mid:filters.append(f'equalizer=f=1200:t=q:w=1:g={req.eq_mid:.1f}')
        if req.eq_high:filters.append(f'equalizer=f=5000:t=q:w=1:g={req.eq_high:.1f}')
        if req.compressor:filters.append('acompressor=threshold=0.125:ratio=3:attack=15:release=180:makeup=2')
        if c or d:
            chunks=[f'[0:a]atrim=start={a}:end={c},asetpts=PTS-STARTPTS[x0]',
                    f'[0:a]atrim=start={d}:end={b},asetpts=PTS-STARTPTS[x1]',
                    '[x0][x1]concat=n=2:v=0:a=1[cut]']
            chunks.append('[cut]'+(','.join(filters) if filters else 'anull')+'[out]')
            graph=';'.join(chunks)
        else:
            graph=f'[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS'+(','+','.join(filters) if filters else '')+'[out]'
        temp=folder/'studio_audio_processing.tmp.wav'
        cmd=[ffmpeg,'-hide_banner','-loglevel','error','-y','-i',str(source),'-filter_complex',graph,'-map','[out]','-ac','1','-ar','44100','-c:a','pcm_s16le',str(temp)]
        proc=_calc_subprocess.run(cmd,capture_output=True,text=True,timeout=600)
        if proc.returncode:raise ValueError(proc.stderr[-900:])
        if not temp.is_file() or temp.stat().st_size<1000:raise ValueError('Порожній результат')
        backup=folder/('audio_original_'+_calc_datetime.now().strftime('%Y%m%d_%H%M%S')+source.suffix)
        shutil.copy2(source,backup)
        target=folder/'audio.wav'
        temp.replace(target)
        if source!=target:source.unlink(missing_ok=True)
        return {'ok':True,'duration':_calc_probe(ffprobe,target),'backup':backup.name,
                'timing_changed':bool(a or b!=duration or c or d)}
    except Exception as exc:
        (folder/'studio_audio_processing.tmp.wav').unlink(missing_ok=True)
        raise HTTPException(400,'Помилка обробки аудіо: '+str(exc)[:1000])


# CALC_AUDIO_UNDO_V13
from pydantic import BaseModel as _AudioUndoModel
from pathlib import Path as _AudioUndoPath
from datetime import datetime as _AudioUndoDatetime
import shutil as _audio_undo_shutil
import os as _audio_undo_os

class _AudioUndoRequest(_AudioUndoModel):
    course_key: str
    lesson_no: int
    backup_name: str = ''

def _audio_undo_files(folder):
    return sorted((f for f in folder.iterdir() if f.is_file() and
                   (f.name.startswith('audio_original_') or f.name.startswith('audio_before_restore_'))
                   and f.suffix.lower() in ('.mp3','.wav','.m4a','.aac','.ogg','.flac')),
                  key=lambda f:(f.stat().st_mtime_ns,f.name),reverse=True)

@router.get('/animation/studio/audio-backups/{course_key}/{lesson_no}')
def calc_audio_undo_list(course_key:str,lesson_no:int):
    folder=_calc_dir(course_key,lesson_no)
    return {'ok':True,'backups':[{'name':f.name,'size':f.stat().st_size} for f in _audio_undo_files(folder)]}

@router.post('/animation/studio/audio-restore')
def calc_audio_undo_restore(req:_AudioUndoRequest):
    folder=_calc_dir(req.course_key,req.lesson_no)
    backups=_audio_undo_files(folder)
    if not backups:raise HTTPException(404,'Резервних копій аудіо немає. Відновлення неможливе.')
    if req.backup_name:
        matches=[f for f in backups if f.name==req.backup_name]
        if not matches:raise HTTPException(404,'Резервну копію не знайдено')
        backup=matches[0]
    else:backup=backups[0]
    current=[f for f in folder.iterdir() if f.is_file() and f.name in
             ('audio.mp3','audio.wav','audio.m4a','audio.aac','audio.ogg','audio.flac')]
    # Never overwrite backup. Keep current working audio for redo.
    stamp=_AudioUndoDatetime.now().strftime('%Y%m%d_%H%M%S_%f')
    for f in current:
        _audio_undo_shutil.copy2(f,folder/('audio_before_restore_'+stamp+f.suffix))
    target=folder/('audio'+backup.suffix)
    tmp=folder/('audio_restore_'+stamp+'.tmp')
    _audio_undo_shutil.copyfile(backup,tmp)
    if tmp.stat().st_size<100:raise HTTPException(400,'Резервна копія порожня')
    _audio_undo_os.replace(tmp,target)
    for f in current:
        if f!=target:f.unlink(missing_ok=True)
    return {'ok':True,'restored':backup.name,'current':target.name,'saved_previous':bool(current)}


# CALC_SYNC_EDITOR_V16
from pydantic import BaseModel as _CalcV16Model
from fastapi.responses import FileResponse as _CalcV16FileResponse
from datetime import datetime as _CalcV16Date
import shutil as _calc_v16_shutil
class _CalcV16Save(_CalcV16Model):
    course_key: str
    lesson_no: int
    date: str = ''
    cues: list
@router.post('/animation/studio/v16/save')
def calc_v16_save(req:_CalcV16Save):
    folder=_calc_dir(req.course_key,req.lesson_no)
    if not 1<=len(req.cues)<=100:raise HTTPException(400,'Допустимо 1–100 сцен')
    clean=[]
    for cue in req.cues:
        if not isinstance(cue,dict):raise HTTPException(400,'Некоректна сцена')
        try:start=float(cue['start'])
        except (KeyError,ValueError,TypeError):raise HTTPException(400,'Некоректний час сцени')
        if not 0<=start<=7200:raise HTTPException(400,'Час поза межами 0–7200 с')
        item=dict(cue)
        item['start']=start
        for field in ('title','formula','result'):
            item[field]=str(item.get(field,''))
            if len(item[field])>1500:raise HTTPException(400,'Текст сцени надто довгий')
        clean.append(item)
    clean.sort(key=lambda c:c['start'])
    path=folder/'plan.json'
    old={}
    if path.exists():
        try:old=json.loads(path.read_text(encoding='utf-8'))
        except Exception:pass
        backup=folder/('plan_before_v16_'+_CalcV16Date.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
        _calc_v16_shutil.copy2(path,backup)
    old.update({'date':req.date,'cues':clean})
    temp=folder/'plan_v16.tmp'
    temp.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(path)
    return {'ok':True,'cues':clean}


# CONTENT_AI_TELEGRAM_POST_V22
@router.post("/publish/post-v22")
def publish_post_v22(body: LessonPublishRequest):
    """Publish one saved post, its video, and on the last post the conclusion + methodology buttons."""
    if body.part_no < 1:
        raise HTTPException(status_code=400, detail="Некоректний номер поста")
    with db() as con:
        course_row = con.execute("SELECT * FROM course_projects WHERE course_key=?", (body.course_key,)).fetchone()
        table = "course_lessons" if body.part_no == 1 else "course_lesson_parts"
        where = "course_key=? AND lesson_no=?" + ("" if body.part_no == 1 else " AND part_no=?")
        args = (body.course_key, body.lesson_no) + (() if body.part_no == 1 else (body.part_no,))
        post_row = con.execute(f"SELECT * FROM {table} WHERE {where}", args).fetchone()
        assets = rows_to_dicts(con.execute("SELECT * FROM course_assets WHERE course_key=? AND lesson_no=? AND part_no=? ORDER BY id", (body.course_key, body.lesson_no, body.part_no)).fetchall())
        last = con.execute("SELECT MAX(part_no) AS n FROM course_lesson_parts WHERE course_key=? AND lesson_no=?", (body.course_key, body.lesson_no)).fetchone()
        last_no = max(1, int(last['n'] or 1))
        previous = con.execute("SELECT telegram_message_id FROM course_publications WHERE course_key=? AND lesson_no=? AND part_no=? AND status='published' ORDER BY id DESC LIMIT 1", (body.course_key, body.lesson_no, body.part_no)).fetchone()
        conclusion = con.execute("SELECT * FROM course_lesson_special_posts WHERE course_key=? AND lesson_no=? AND post_type='conclusion'", (body.course_key, body.lesson_no)).fetchone()
        cached_links = []
        try:
            cached_links = rows_to_dicts(con.execute("SELECT document_title, drive_url FROM course_methodology_drive_links WHERE course_key=? AND lesson_no=? ORDER BY document_title", (body.course_key, body.lesson_no)).fetchall())
        except sqlite3.OperationalError:
            pass
    if not course_row or not post_row:
        raise HTTPException(status_code=404, detail="Курс або пост не знайдено")
    if previous:
        raise HTTPException(status_code=409, detail="Цей пост уже публікували (message_id=" + str(previous['telegram_message_id']) + "). Для повторної публікації спершу узгодь стан Telegram.")
    token = (os.getenv('CLIENT_TELEGRAM_BOT_TOKEN') or os.getenv('TELEGRAM_BOT_TOKEN') or os.getenv('BOT_TOKEN') or '').strip()
    chat_id = (body.telegram_chat_id or course_row['telegram_chat_id'] or '').strip()
    if not token or not chat_id:
        raise HTTPException(status_code=400, detail="Не налаштовано токен або Telegram-канал")
    post = dict(post_row)
    text = str(post.get('telegram_post_text') or '').strip()
    videos = [a for a in assets if str(a.get('asset_type') or '').lower() == 'video']
    if not text and not videos:
        raise HTTPException(status_code=422, detail="Пост порожній: немає тексту або відео")
    if videos and len(text) > 1024:
        raise HTTPException(status_code=422, detail="Підпис відео довший за 1024 символи. Скороти його перед публікацією.")
    if not videos and len(text) > 4096:
        raise HTTPException(status_code=422, detail="Текст поста перевищує 4096 символів")
    path = None
    if videos:
        path = BASE_DIR / str(videos[0].get('file_path') or '')
        if not path.is_file() or path.stat().st_size == 0:
            raise HTTPException(status_code=422, detail="Відео поста не знайдено на диску")
    if body.part_no == last_no and cached_links and not (conclusion and str(conclusion['telegram_post_text'] or '').strip()):
        raise HTTPException(status_code=422, detail='Спочатку збережи висновок уроку. Методички мають іти лише після нього.')
    real_chat, thread = _split_chat_id_and_thread(chat_id)
    api_base = os.getenv('TELEGRAM_BOT_API_BASE', 'https://api.telegram.org').rstrip('/')
    def send_text_v22(value, reply_markup=None):
        payload = {'chat_id': real_chat, 'text': value}
        if thread: payload['message_thread_id'] = thread
        if reply_markup: payload['reply_markup'] = reply_markup
        req = urllib.request.Request(f'{api_base}/bot{token}/sendMessage', data=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={'Content-Type':'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode('utf-8'))
        if not result.get('ok'): raise RuntimeError('Telegram не підтвердив відправлення')
        return result
    try:
        if path:
            tg = _telegram_send_file(token, 'sendVideo', chat_id, 'video', path, {'caption':text, 'supports_streaming':'true'})
        else:
            tg = send_text_v22(text)
        if not tg.get('ok'): raise RuntimeError('Telegram не підтвердив публікацію поста')
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Помилка Telegram: {exc}') from exc
    message_id = str((tg.get('result') or {}).get('message_id') or '')
    # Record immediately: subsequent failures must never trigger a duplicate post on retry.
    with db() as con:
        con.execute("INSERT INTO course_publications (course_key, lesson_no, part_no, telegram_chat_id, telegram_message_id, status, error, created_at) VALUES (?, ?, ?, ?, ?, 'published', '', ?)", (body.course_key, body.lesson_no, body.part_no, chat_id, message_id, now_iso()))
        con.execute(f"UPDATE {table} SET status='published', published_at=?, updated_at=? WHERE {where}", (now_iso(), now_iso(), *args))
        con.commit()
    conclusion_sent = False
    methodology_sent = False
    # CONTENT_AI_TELEGRAM_ORDER_V23
    # Методички можна відправляти ТІЛЬКИ після підтвердженого висновку.
    # Last additional post -> conclusion -> methodology buttons.
    if body.part_no == last_no:
        if conclusion and str(conclusion['telegram_post_text'] or '').strip() and not str(conclusion['telegram_message_id'] or '').strip():
            ctext = str(conclusion['telegram_post_text']).strip()
            if len(ctext) > 4096:
                raise HTTPException(status_code=422, detail='Пост відправлено, але висновок довший за 4096 символів')
            ctg = send_text_v22(ctext)
            cid = str((ctg.get('result') or {}).get('message_id') or '')
            with db() as con:
                con.execute("UPDATE course_lesson_special_posts SET status='published', telegram_message_id=?, published_at=?, updated_at=? WHERE course_key=? AND lesson_no=? AND post_type='conclusion'", (cid, now_iso(), now_iso(), body.course_key, body.lesson_no))
                con.commit()
            conclusion_sent = True
        # Не відправляємо методички без фактично опублікованого висновку.
        with db() as con:
            conclusion_check = con.execute(
                "SELECT telegram_message_id FROM course_lesson_special_posts WHERE course_key=? AND lesson_no=? AND post_type='conclusion'",
                (body.course_key, body.lesson_no)
            ).fetchone()
        conclusion_published = bool(conclusion_check and str(conclusion_check['telegram_message_id'] or '').strip())
        if cached_links and conclusion_published:
            rows = [[{'text': '📚 ' + str(x['document_title'])[:35], 'url':x['drive_url']}] for x in cached_links if x.get('drive_url')]
            if rows:
                send_text_v22('📚 Методичні матеріали уроку', {'inline_keyboard': rows})
                methodology_sent = True
    export_all_to_backup()
    return {'ok': True, 'message_id': message_id, 'conclusion_sent': conclusion_sent, 'methodology_sent': methodology_sent}


# CONTENT_AI_FULL_LESSON_V24
# A separate, resumable full-lesson route. No messages are sent at install time.
@router.post('/publish/full-lesson-v24')
def publish_full_lesson_v24(body: LessonPublishRequest):
    import subprocess
    import threading
    import time
    import hashlib
    from contextlib import contextmanager

    if body.part_no != 1:
        body = LessonPublishRequest(course_key=body.course_key, lesson_no=body.lesson_no,
                                    part_no=1, telegram_chat_id=body.telegram_chat_id)
    token = (os.getenv('CLIENT_TELEGRAM_BOT_TOKEN') or os.getenv('TELEGRAM_BOT_TOKEN') or os.getenv('BOT_TOKEN') or '').strip()
    if not token:
        raise HTTPException(400, 'Telegram bot token missing')
    with db() as con:
        course = con.execute('SELECT * FROM course_projects WHERE course_key=?', (body.course_key,)).fetchone()
        main = con.execute('SELECT * FROM course_lessons WHERE course_key=? AND lesson_no=?', (body.course_key,body.lesson_no)).fetchone()
        parts = [dict(x) for x in con.execute('SELECT * FROM course_lesson_parts WHERE course_key=? AND lesson_no=? ORDER BY part_no', (body.course_key,body.lesson_no)).fetchall()]
        special = {x['post_type']:dict(x) for x in con.execute('SELECT * FROM course_lesson_special_posts WHERE course_key=? AND lesson_no=?', (body.course_key,body.lesson_no)).fetchall()}
        assets = [dict(x) for x in con.execute('SELECT * FROM course_assets WHERE course_key=? AND lesson_no=? ORDER BY part_no,id', (body.course_key,body.lesson_no)).fetchall()]
        con.execute("""CREATE TABLE IF NOT EXISTS course_full_lesson_v24 (
            course_key TEXT NOT NULL, lesson_no INTEGER NOT NULL, chat_id TEXT NOT NULL,
            step_key TEXT NOT NULL, message_id TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(course_key,lesson_no,chat_id,step_key))""")
        con.commit()
    if not course or not main:
        raise HTTPException(404, 'Курс або урок не знайдено')
    chat_id = str(body.telegram_chat_id or course['telegram_chat_id'] or '').strip()
    if not chat_id:
        raise HTTPException(400, 'Telegram-канал не вибрано')
    if not parts:
        raise HTTPException(422, 'Не знайдено жодного додаткового поста уроку')
    conclusion = special.get('conclusion') or {}
    if not str(conclusion.get('telegram_post_text') or '').strip():
        raise HTTPException(422, 'Спочатку збережи висновок уроку')
    # Preflight ALL post media before any Telegram send.
    grouped = {}
    for a in assets:
        grouped.setdefault(int(a['part_no']), []).append(a)
    for part in parts:
        number=int(part['part_no'])
        media=[a for a in grouped.get(number,[]) if str(a.get('asset_type') or '').lower()=='video']
        if len(media)>1:
            raise HTTPException(422, f'Пост {number}: кілька відео; потрібна ручна перевірка')
        caption=str(part.get('telegram_post_text') or '').strip()
        if media and len(caption)>1024:
            raise HTTPException(422, f'Пост {number}: підпис MP4 перевищує 1024 символи')
        if not media and len(caption)>4096:
            raise HTTPException(422, f'Пост {number}: текст перевищує 4096 символів')
        if not caption and not media:
            raise HTTPException(422, f'Пост {number} порожній')
        for a in media:
            p=BASE_DIR / str(a.get('file_path') or '')
            if not p.is_file() or not p.stat().st_size:
                raise HTTPException(422, f'Пост {number}: MP4 відсутній на диску')
    lecture_video = next((a for a in grouped.get(1,[]) if str(a.get('asset_type') or '').lower()=='video'), None)
    if not lecture_video:
        raise HTTPException(422, 'Не знайдено відеолекцію в першому пості')
    lecture_path=BASE_DIR / str(lecture_video.get('file_path') or '')
    if not lecture_path.is_file() or not lecture_path.stat().st_size:
        raise HTTPException(422, 'Відеолекція відсутня')
    if len(str(conclusion['telegram_post_text']))>4096:
        raise HTTPException(422, 'Висновок перевищує 4096 символів')
    # Video is checked before introduction; incompatible codec never silently publishes.
    def check_mp4(path, label):
        try:
            cp=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                'stream=codec_name,pix_fmt','-of','json',str(path)],capture_output=True,text=True,timeout=25)
        except FileNotFoundError:
            raise HTTPException(422, 'Для перевірки відео потрібен ffprobe (ffmpeg). Встанови: brew install ffmpeg')
        if cp.returncode:
            raise HTTPException(422, f'{label}: ffprobe не може прочитати відео: {cp.stderr[:300]}')
        streams=json.loads(cp.stdout or '{}').get('streams') or []
        if not streams or streams[0].get('codec_name')!='h264' or streams[0].get('pix_fmt')!='yuv420p':
            raise HTTPException(422, f'{label}: Telegram-сумісний MP4 потребує H.264/yuv420p. Перекодуй відео перед публікацією')
    check_mp4(lecture_path,'Відеолекція')
    for part in parts:
        for a in grouped.get(int(part['part_no']),[]):
            if str(a.get('asset_type') or '').lower()=='video':
                check_mp4(BASE_DIR / str(a.get('file_path') or ''),f"Пост {part['part_no']}")
    # The main lecture publisher prepares Google Drive links and video buttons.
    # We suppress its legacy intro only in full-mode via request-local context.
    real_chat, thread = _split_chat_id_and_thread(chat_id)
    base=os.getenv('TELEGRAM_BOT_API_BASE','https://api.telegram.org').rstrip('/')
    def send_message(text,markup=None):
        payload={'chat_id':real_chat,'text':text}
        if thread: payload['message_thread_id']=thread
        if markup: payload['reply_markup']=markup
        req=urllib.request.Request(f'{base}/bot{token}/sendMessage',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
        with urllib.request.urlopen(req,timeout=60) as response:
            data=json.loads(response.read().decode())
        if not data.get('ok') or not (data.get('result') or {}).get('message_id'):
            raise RuntimeError('Telegram не повернув message_id')
        return data
    def record(step, response):
        mid=str((response.get('result') or {}).get('message_id') or '')
        if not mid: raise RuntimeError(f'{step}: немає message_id')
        with db() as con:
            con.execute('INSERT INTO course_full_lesson_v24 VALUES (?,?,?,?,?,?)',
                (body.course_key,body.lesson_no,chat_id,step,mid,now_iso()))
            con.commit()
        return mid
    def existing(step):
        with db() as con:
            r=con.execute('SELECT message_id FROM course_full_lesson_v24 WHERE course_key=? AND lesson_no=? AND chat_id=? AND step_key=?',
                (body.course_key,body.lesson_no,chat_id,step)).fetchone()
        return str(r['message_id']) if r else None
    # Single-process guard; separate processes are protected by the persisted step log.
    done=[]
    def step_send(key, callback):
        previous=existing(key)
        if previous:
            done.append({'step':key,'message_id':previous,'skipped':True})
            return
        response=callback()
        mid=record(key,response)
        done.append({'step':key,'message_id':mid,'skipped':False})
    try:
        intro=str((special.get('intro') or {}).get('telegram_post_text') or main['telegram_post_text'] or '').strip()
        if intro:
            if len(intro)>4096: raise HTTPException(422,'Вступ довший за 4096 символів')
            step_send('intro',lambda:send_message(intro))
        def lecture_send():
            # Prepare Drive links and publish ONE lecture using existing implementation;
            # legacy intro is suppressed through a scoped context variable.
            marker=_v24_skip_legacy_intro.set(True)
            try:
                result=publish_lesson(body)
            finally:
                _v24_skip_legacy_intro.reset(marker)
            if not result.get('ok') or not result.get('message_id'):
                raise RuntimeError('Не вдалося опублікувати відеолекцію')
            return {'result':{'message_id':result['message_id']},'ok':True}
        step_send('lecture',lecture_send)
        for part in parts:
            n=int(part['part_no'])
            text=str(part.get('telegram_post_text') or '').strip()
            videos=[a for a in grouped.get(n,[]) if str(a.get('asset_type') or '').lower()=='video']
            def send_part(text=text,videos=videos):
                if videos:
                    path=BASE_DIR / str(videos[0].get('file_path') or '')
                    return _telegram_send_file(token,'sendVideo',chat_id,'video',path,{'caption':text,'supports_streaming':'true'})
                return send_message(text)
            step_send(f'post:{n}',send_part)
        step_send('conclusion',lambda:send_message(str(conclusion['telegram_post_text']).strip()))
        with db() as con:
            links=[dict(x) for x in con.execute('SELECT document_title,drive_url FROM course_methodology_drive_links WHERE course_key=? AND lesson_no=? ORDER BY document_title',
                (body.course_key,body.lesson_no)).fetchall()]
        if not links:
            raise HTTPException(422,'Методички не мають збережених Google Drive посилань')
        rows=[[{'text':'📚 '+str(x['document_title'])[:35],'url':str(x['drive_url'])}] for x in links if x.get('drive_url')]
        if not rows: raise HTTPException(422,'Немає робочих URL методичок')
        step_send('methodology',lambda:send_message('📚 Методичні матеріали уроку',{'inline_keyboard':rows}))
        return {'ok':True,'steps':done,'sent_count':sum(not x['skipped'] for x in done), 'completed':True}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502,f'Повна публікація зупинилася після {len(done)} кроків. Повторний запуск пропустить записані кроки. Помилка: {exc}') from exc
