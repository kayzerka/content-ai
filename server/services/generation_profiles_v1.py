"""Universal course/lesson generation profiles, isolated from existing AI routes.

Persistent registry is a sidecar SQLite DB. No hardcoded lesson count.
A lesson's knowledge access is the union of explicitly assigned lesson sources
and course sources marked inheritable. Default deny for everything else.
"""
from __future__ import annotations
import contextlib, datetime, hashlib, json, pathlib, sqlite3, uuid
from dataclasses import dataclass

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS gp_courses (
 course_id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gp_lessons (
 lesson_id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES gp_courses(course_id),
 external_lesson_key TEXT NOT NULL, title TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(course_id,external_lesson_key)
);
CREATE TABLE IF NOT EXISTS gp_profiles (
 profile_id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES gp_courses(course_id),
 lesson_id TEXT REFERENCES gp_lessons(lesson_id), version INTEGER NOT NULL,
 prompt TEXT NOT NULL, model_settings_json TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(course_id,lesson_id,version)
);
CREATE TABLE IF NOT EXISTS gp_active_profiles (
 scope_key TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES gp_profiles(profile_id)
);
CREATE TABLE IF NOT EXISTS gp_sources (
 source_id TEXT PRIMARY KEY, kind TEXT NOT NULL, locator TEXT NOT NULL,
 metadata_json TEXT NOT NULL DEFAULT '{}', UNIQUE(kind,locator)
);
CREATE TABLE IF NOT EXISTS gp_grants (
 course_id TEXT NOT NULL REFERENCES gp_courses(course_id),
 lesson_id TEXT REFERENCES gp_lessons(lesson_id), source_id TEXT NOT NULL REFERENCES gp_sources(source_id),
 inherit_to_lessons INTEGER NOT NULL DEFAULT 0,
 UNIQUE(course_id,lesson_id,source_id)
);
CREATE TABLE IF NOT EXISTS gp_runs (
 run_id TEXT PRIMARY KEY, course_id TEXT NOT NULL, lesson_id TEXT NOT NULL,
 profile_id TEXT, source_ids_json TEXT NOT NULL, request_hash TEXT NOT NULL,
 context_hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS gp_grants_course ON gp_grants(course_id,lesson_id);
"""

def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def uid(): return str(uuid.uuid4())
def dumps(v): return json.dumps(v,ensure_ascii=False,sort_keys=True)
def db_path(root): return pathlib.Path(root)/'data/generation_profiles_v1.sqlite'

@contextlib.contextmanager
def transaction(path):
    path=pathlib.Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(str(path),timeout=15)
    conn.row_factory=sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        conn.executescript(SCHEMA) if False else None
        yield conn
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

def initialize(path):
    path=pathlib.Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(str(path)) as c:
        c.executescript(SCHEMA)

def create_course(path,course_id,title):
    if not course_id or not title: raise ValueError('course_id and title required')
    with transaction(path) as c:
        c.execute('INSERT INTO gp_courses VALUES(?,?,?)',(course_id,title,utc()))
    return course_id

def create_lesson(path,course_id,external_lesson_key,title):
    if not external_lesson_key or not title: raise ValueError('lesson key and title required')
    lesson_id=uid()
    with transaction(path) as c:
        c.execute('INSERT INTO gp_lessons VALUES(?,?,?,?,?)',
                  (lesson_id,course_id,str(external_lesson_key),title,utc()))
    return lesson_id

def ensure_course(path,course_id,title):
    with transaction(path) as c:
        c.execute('INSERT OR IGNORE INTO gp_courses VALUES(?,?,?)',(course_id,title,utc()))

def ensure_lesson(path,course_id,external_lesson_key,title):
    with transaction(path) as c:
        row=c.execute('SELECT lesson_id FROM gp_lessons WHERE course_id=? AND external_lesson_key=?',
                      (course_id,str(external_lesson_key))).fetchone()
        if row: return row['lesson_id']
        lesson_id=uid()
        c.execute('INSERT INTO gp_lessons VALUES(?,?,?,?,?)',
                  (lesson_id,course_id,str(external_lesson_key),title,utc()))
        return lesson_id

def set_profile(path,course_id,lesson_id,prompt,model_settings=None):
    if not prompt.strip(): raise ValueError('empty prompt')
    with transaction(path) as c:
        if lesson_id:
            row=c.execute('SELECT 1 FROM gp_lessons WHERE lesson_id=? AND course_id=?',
                          (lesson_id,course_id)).fetchone()
            if not row: raise ValueError('lesson not in course')
        scope=f'{course_id}:{lesson_id or "_course"}'
        row=c.execute('SELECT MAX(version) FROM gp_profiles WHERE course_id=? AND lesson_id IS ?',
                      (course_id,lesson_id)).fetchone()
        version=(row[0] or 0)+1
        pid=uid()
        c.execute('INSERT INTO gp_profiles VALUES(?,?,?,?,?,?,?)',
                  (pid,course_id,lesson_id,version,prompt,dumps(model_settings or {}),utc()))
        c.execute('INSERT INTO gp_active_profiles(scope_key,profile_id) VALUES(?,?) '
                  'ON CONFLICT(scope_key) DO UPDATE SET profile_id=excluded.profile_id',(scope,pid))
    return {'profile_id':pid,'version':version}

def register_source(path,kind,locator,metadata=None):
    if not kind or not locator: raise ValueError('source kind/locator required')
    with transaction(path) as c:
        c.execute('INSERT OR IGNORE INTO gp_sources VALUES(?,?,?,?)',
                  (uid(),kind,locator,dumps(metadata or {})))
        return c.execute('SELECT source_id FROM gp_sources WHERE kind=? AND locator=?',
                         (kind,locator)).fetchone()[0]

def grant_source(path,course_id,source_id,lesson_id=None,inherit=False):
    with transaction(path) as c:
        if lesson_id and not c.execute('SELECT 1 FROM gp_lessons WHERE lesson_id=? AND course_id=?',
                                     (lesson_id,course_id)).fetchone():
            raise ValueError('cross-course grant denied')
        c.execute('INSERT INTO gp_grants(course_id,lesson_id,source_id,inherit_to_lessons) VALUES(?,?,?,?) '
                  'ON CONFLICT DO UPDATE SET inherit_to_lessons=excluded.inherit_to_lessons',
                  (course_id,lesson_id,source_id,int(bool(inherit))))

def resolve(path,course_id,lesson_id):
    with sqlite3.connect(str(path)) as c:
        c.row_factory=sqlite3.Row
        lesson=c.execute('SELECT 1 FROM gp_lessons WHERE course_id=? AND lesson_id=?',
                         (course_id,lesson_id)).fetchone()
        if not lesson: raise ValueError('lesson not found in course')
        prompts=[]; profile_ids=[]
        for scope in (f'{course_id}:_course',f'{course_id}:{lesson_id}'):
            row=c.execute('SELECT p.* FROM gp_active_profiles a JOIN gp_profiles p '
                          'ON p.profile_id=a.profile_id WHERE a.scope_key=?',(scope,)).fetchone()
            if row: prompts.append(row['prompt']); profile_ids.append(row['profile_id'])
        sources=[dict(row) for row in c.execute("""
          SELECT DISTINCT s.source_id,s.kind,s.locator,s.metadata_json FROM gp_sources s
          JOIN gp_grants g ON g.source_id=s.source_id
          WHERE g.course_id=? AND ((g.lesson_id=?) OR
          (g.lesson_id IS NULL AND g.inherit_to_lessons=1))
          ORDER BY s.source_id""",(course_id,lesson_id))]
        return {'course_id':course_id,'lesson_id':lesson_id,'system_rules':'\n\n'.join(prompts),
                'profile_ids':profile_ids,'sources':sources}

def record_run(path,context,request):
    payload=dumps(context)
    run_id=uid()
    with transaction(path) as c:
        c.execute('INSERT INTO gp_runs VALUES(?,?,?,?,?,?,?,?)',
                  (run_id,context['course_id'],context['lesson_id'],
                   context['profile_ids'][-1] if context['profile_ids'] else None,
                   dumps([x['source_id'] for x in context['sources']]),
                   hashlib.sha256(request.encode()).hexdigest(),
                   hashlib.sha256(payload.encode()).hexdigest(),utc()))
    return run_id

def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/'registry.sqlite'; initialize(p)
        create_course(p,'course-a','Course A'); create_course(p,'course-b','Course B')
        a1=create_lesson(p,'course-a','1','Intro'); a2=create_lesson(p,'course-a','2','Next')
        b1=create_lesson(p,'course-b','1','Intro')
        set_profile(p,'course-a',None,'Course A rules')
        set_profile(p,'course-a',a1,'Lesson A1 rules')
        set_profile(p,'course-b',None,'Course B rules')
        src=register_source(p,'sqlite','expert/chrzanowska.sqlite')
        grant_source(p,'course-a',src,inherit=True)
        a=resolve(p,'course-a',a1); b=resolve(p,'course-b',b1)
        assert 'Lesson A1 rules' in a['system_rules']
        assert 'Lesson A1 rules' not in resolve(p,'course-a',a2)['system_rules']
        assert 'Course A rules' not in b['system_rules'] and not b['sources']
        assert len(a['sources'])==1
        v=set_profile(p,'course-a',a1,'Lesson A1 rules v2')
        assert v['version']==2
        assert 'rules v2' in resolve(p,'course-a',a1)['system_rules']
        try: grant_source(p,'course-b',src,lesson_id=a1)
        except ValueError: pass
        else: raise AssertionError('cross-course grant must fail')
        record_run(p,a,'create methodology')
        with sqlite3.connect(str(p)) as c:
            assert c.execute('SELECT count(*) FROM gp_runs').fetchone()[0]==1
    return True
