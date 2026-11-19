"""Idempotent reconciliation from legacy courses to universal generation registry.

Legacy content.db is the authority for course and lesson existence.
Registry sidecar can be reconciled after interruption. Never overwrites profiles/grants.
"""
from __future__ import annotations
import pathlib, sqlite3
from services import generation_profiles_v1 as gp


def _paths(base):
    base=pathlib.Path(base)
    # LESSON_ADD_DB_AND_DOUBLE_CLICK_FIX_V1
    # LESSON_DB_PRIORITY_FIX_V2
    # Prefer the actual course DB; a stale project-root DB may also exist.
    server_db = base / 'server/data/content.db'
    local_db = base / 'data/content.db'
    if server_db.is_file():
        legacy = server_db
    elif local_db.is_file():
        legacy = local_db
    else:
        raise FileNotFoundError('Course database not found')
    # Keep registry under the original server root when called with project root.
    registry_base = base / 'server' if (base / 'server/data/content.db').is_file() else base
    return legacy, gp.db_path(registry_base)


def sync_course(base, course_key):
    legacy, registry = _paths(base)
    with sqlite3.connect(str(legacy)) as c:
        row=c.execute('SELECT course_key,title FROM course_projects WHERE course_key=?',(course_key,)).fetchone()
    if row is None: return False
    gp.initialize(registry)
    gp.ensure_course(registry,str(row[0]),str(row[1] or row[0]))
    return True


def sync_lesson(base, course_key, lesson_no):
    legacy, registry = _paths(base)
    with sqlite3.connect(str(legacy)) as c:
        row=c.execute('SELECT l.course_key,l.lesson_no,l.title,c.title FROM course_lessons l '
                      'JOIN course_projects c ON c.course_key=l.course_key '
                      'WHERE l.course_key=? AND l.lesson_no=?',(course_key,lesson_no)).fetchone()
    if row is None: return False
    gp.initialize(registry)
    gp.ensure_course(registry,str(row[0]),str(row[3] or row[0]))
    gp.ensure_lesson(registry,str(row[0]),str(row[1]),str(row[2] or f"Урок {row[1]}"))
    return True


def reconcile(base):
    legacy, registry = _paths(base)
    gp.initialize(registry)
    stats={'courses':0,'lessons':0}
    with sqlite3.connect(str(legacy)) as c:
        courses=c.execute('SELECT course_key,title FROM course_projects ORDER BY course_key').fetchall()
        lessons=c.execute('SELECT course_key,lesson_no,title FROM course_lessons ORDER BY course_key,lesson_no').fetchall()
    for key,title in courses:
        gp.ensure_course(registry,str(key),str(title or key));stats['courses']+=1
    for key,no,title in lessons:
        gp.ensure_lesson(registry,str(key),str(no),str(title or f"Урок {no}"));stats['lessons']+=1
    return stats
