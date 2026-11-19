# COURSE_VIDEO_LECTURE_V1
"""Independent course video transcription and lecture drafting; does not publish."""
import os
import json
import sqlite3
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
from datetime import datetime, timezone
from openai import OpenAI

JOBS = {}
LOCK = threading.Lock()


def _set(job_id, **changes):
    with LOCK:
        JOBS[job_id].update(changes)


def ensure_table(con):
    con.execute("""CREATE TABLE IF NOT EXISTS course_video_lectures (
      course_key TEXT NOT NULL, lesson_no INTEGER NOT NULL,
      asset_id INTEGER NOT NULL, transcript TEXT NOT NULL,
      draft_lecture TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY(course_key, lesson_no)
    )""")


def get_result(con, course_key, lesson_no):
    ensure_table(con)
    row = con.execute('SELECT asset_id, transcript, draft_lecture, created_at FROM course_video_lectures WHERE course_key=? AND lesson_no=?', (course_key, lesson_no)).fetchone()
    return dict(row) if row else None


def find_main_video(con, base_dir, course_key, lesson_no):
    rows = con.execute("""SELECT id, file_path, part_no FROM course_assets
      WHERE course_key=? AND lesson_no=? AND asset_type='video'
      AND COALESCE(part_no,1)=1 ORDER BY id ASC""", (course_key, lesson_no)).fetchall()
    if not rows:
        raise ValueError('Для першого поста уроку немає відео')
    # A lesson can contain multiple videos. Never silently transcribe the wrong one.
    if len(rows) != 1:
        raise ValueError('Знайдено кілька відео першого поста. Потрібно явно вибрати основне відео.')
    row = rows[0]
    raw = row['file_path']
    if not raw:
        raise ValueError('Відео не має локального шляху')
    path = Path(raw)
    if not path.is_absolute():
        path = base_dir / path
    path = path.resolve()
    uploads = (base_dir / 'uploads' / 'courses').resolve()
    if not path.is_relative_to(uploads):
        raise ValueError('Небезпечний шлях до відео')
    if not path.is_file():
        raise ValueError('Файл відео не знайдено на диску')
    return int(row['id']), path


def _run(job_id, db_path, base_dir, course_key, lesson_no, asset_id, video_path):
    try:
        client = OpenAI(api_key=os.environ['OPENAI_API_KEY'], timeout=180, max_retries=2)
        ffmpeg = os.getenv('FFMPEG_BIN', '/usr/local/bin/ffmpeg')
        ffprobe = str(Path(ffmpeg).with_name('ffprobe'))
        duration = float(subprocess.check_output([
            ffprobe, '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', str(video_path)
        ], text=True, timeout=45).strip())
        if duration <= 0:
            raise ValueError('Не вдалося визначити тривалість відео')
        total = int((duration + 599) // 600)
        transcript_parts = []
        with tempfile.TemporaryDirectory(prefix='regresolog_transcribe_') as temp:
            for index in range(total):
                _set(job_id, status='transcribing', progress=index, total=total)
                audio = Path(temp) / f'audio_{index:04d}.mp3'
                subprocess.run([
                    ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                    '-ss', str(index * 600), '-i', str(video_path), '-t', '600',
                    '-vn', '-ac', '1', '-ar', '16000', '-codec:a', 'libmp3lame',
                    '-b:a', '48k', str(audio)
                ], check=True, timeout=180)
                if not audio.is_file() or audio.stat().st_size == 0:
                    raise ValueError(f'Порожнє аудіо у фрагменті {index+1}')
                with audio.open('rb') as f:
                    result = client.audio.transcriptions.create(
                        model=os.getenv('OPENAI_TRANSCRIBE_MODEL', 'gpt-4o-mini-transcribe'),
                        file=f, language='uk'
                    )
                transcript_parts.append((result.text or '').strip())
                audio.unlink()
                _set(job_id, progress=index + 1)
        transcript = '\n\n'.join(t for t in transcript_parts if t)
        if not transcript.strip():
            raise ValueError('Розпізнавання не повернуло текст')
        _set(job_id, status='drafting')
        # Keep prompts small; edit each sequential transcript segment separately.
        draft_parts = []
        chunk = ''
        segments = []
        for para in transcript.split('\n\n'):
            if chunk and len(chunk) + len(para) > 11000:
                segments.append(chunk)
                chunk = ''
            chunk += ('\n\n' if chunk else '') + para
        if chunk:
            segments.append(chunk)
        for i, segment in enumerate(segments, 1):
            response = client.chat.completions.create(
                model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
                temperature=0.2,
                messages=[
                    {'role': 'system', 'content': (
                        'Ти редактор українських навчальних лекцій. Працюй ВИКЛЮЧНО з наданою транскрипцією. '
                        'Зберігай порядок думок, приклади та спеціальні терміни. '
                        'Структуруй абзацами та змістовими заголовками. '
                        'Прибирай мовні повтори, але не вигадуй фактів, не доповнюй зміст, '
                        'не приписуй автору невисловлених думок. '
                        'Неясні місця позначай [нерозбірливо]. Поверни лише текст лекції.'
                    )},
                    {'role': 'user', 'content': f'Частина {i} з {len(segments)}. Транскрипція:\n{segment}'}
                ]
            )
            draft_parts.append((response.choices[0].message.content or '').strip())
        draft = '\n\n'.join(draft_parts)
        # Avoid overwriting a newer job's result, if another job started meanwhile.
        with sqlite3.connect(db_path, timeout=30) as con:
            ensure_table(con)
            con.execute("""INSERT INTO course_video_lectures
              (course_key, lesson_no, asset_id, transcript, draft_lecture, created_at)
              VALUES (?, ?, ?, ?, ?, ?)
              ON CONFLICT(course_key, lesson_no) DO UPDATE SET
              asset_id=excluded.asset_id, transcript=excluded.transcript,
              draft_lecture=excluded.draft_lecture, created_at=excluded.created_at""",
              (course_key, lesson_no, asset_id, transcript, draft,
               datetime.now(timezone.utc).isoformat()))
        _set(job_id, status='done', transcript=transcript, draft_lecture=draft)
    except Exception as exc:
        _set(job_id, status='error', error=str(exc)[:1500])


def start(db_path, base_dir, course_key, lesson_no, asset_id, video_path):
    job_id = uuid.uuid4().hex
    with LOCK:
        JOBS[job_id] = dict(status='queued', progress=0, total=0,
                            course_key=course_key, lesson_no=lesson_no)
    thread = threading.Thread(target=_run, args=(job_id, str(db_path), str(base_dir),
        course_key, lesson_no, asset_id, str(video_path)), daemon=True)
    thread.start()
    return job_id


def status(job_id):
    with LOCK:
        return dict(JOBS[job_id]) if job_id in JOBS else None
