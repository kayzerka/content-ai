"""Private local task planner, independent of Trello and the main content DB."""
from contextlib import contextmanager, closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4
import os
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "personal_tasks.sqlite3"
OWNERS = ("Олексій", "Дарія")
STATUSES = ("planned", "in_progress", "done")


def local_access(request: Request):
    # Private household data stays on the Mac; do not expose through public Render
    # or the Instagram tunnel. Mutation header blocks cross-origin HTML forms.
    peer = request.client.host if request.client else ""
    if (os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID") or
            peer not in ("127.0.0.1", "::1") or
            request.url.hostname not in ("localhost", "127.0.0.1", "::1")):
        raise HTTPException(403, "Планувальник доступний лише локально на Mac.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.url.netloc}"
        if request.headers.get("X-Personal-Tasks") != "1" or (origin and origin != expected):
            raise HTTPException(403, "Неприпустимий запит.")


# The mobile app mounts the same CRUD routes behind its Tailscale middleware.
shared_router = APIRouter(prefix="/api/personal-tasks", tags=["personal-tasks"])


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    due_date: date
    owner: Literal["Олексій", "Дарія"]
    title: str = Field(min_length=1, max_length=500)
    status: Literal["planned", "in_progress", "done"] = "planned"

    @field_validator("title")
    @classmethod
    def clean_title(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Введіть задачу.")
        return value


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH, timeout=10)) as con:
        con.row_factory = sqlite3.Row
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS personal_tasks (
                id TEXT PRIMARY KEY, due_date TEXT NOT NULL,
                owner TEXT NOT NULL CHECK(owner IN ('Олексій','Дарія')),
                title TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('planned','in_progress','done')),
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")
            yield con


def get_task(con, task_id):
    row = con.execute("SELECT * FROM personal_tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Задачу не знайдено.")
    return dict(row)


@shared_router.get("")
def list_tasks():
    with db() as con:
        rows = con.execute("""SELECT * FROM personal_tasks
            ORDER BY due_date, CASE owner WHEN 'Олексій' THEN 0 ELSE 1 END,
            created_at, id""").fetchall()
        return {"tasks": [dict(row) for row in rows]}


@shared_router.post("", status_code=201)
def create_task(body: TaskInput):
    task_id = uuid4().hex
    stamp = now()
    with db() as con:
        con.execute("INSERT INTO personal_tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (task_id, body.due_date.isoformat(), body.owner, body.title,
                     body.status, stamp, stamp))
        return get_task(con, task_id)


@shared_router.put("/{task_id}")
def update_task(task_id: str, body: TaskInput):
    with db() as con:
        get_task(con, task_id)
        con.execute("""UPDATE personal_tasks
            SET due_date=?, owner=?, title=?, status=?, updated_at=? WHERE id=?""",
                    (body.due_date.isoformat(), body.owner, body.title, body.status, now(), task_id))
        return get_task(con, task_id)


@shared_router.delete("/{task_id}")
def delete_task(task_id: str):
    with db() as con:
        get_task(con, task_id)
        con.execute("DELETE FROM personal_tasks WHERE id=?", (task_id,))
    return {"ok": True}


router = APIRouter(dependencies=[Depends(local_access)])
router.include_router(shared_router)
