"""One local service for the mentor API and static demo."""

import json
import os
import secrets
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt

from .mentor import answer
from .model import ModelError
from .course import COURSE, LESSONS, TASKS

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("PRAKTIKA_DB", ROOT / "data" / "sessions.sqlite"))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
COOKIE = "praktika_session"


@contextmanager
def db():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(DB)) as conn, conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS learners (id TEXT PRIMARY KEY, rev INTEGER, data TEXT)"
        )
        yield conn


def load(request):
    sid = request.cookies.get(COOKIE)
    with db() as conn:
        row = conn.execute(
            "SELECT rev,data FROM learners WHERE id=?", (sid,)
        ).fetchone()
    if not row:
        raise HTTPException(401, "Сессия истекла. Обнови страницу.")
    return sid, row[0], json.loads(row[1])


def save(sid, rev, state):
    with db() as conn:
        changed = conn.execute(
            "UPDATE learners SET rev=rev+1,data=? WHERE id=? AND rev=?",
            (json.dumps(state, ensure_ascii=False), sid, rev),
        )
        if not changed.rowcount:
            raise HTTPException(409, "Шаг уже изменился. Обнови страницу.")
    return present(rev + 1, state)


def present(rev, state):
    view = {"revision": rev, **state}
    view["topics"] = [{"id": x.id, "title": x.title} for x in COURSE]
    if state["stage"] == "quiz":
        unit = COURSE[len(state["answers"])]
        view["quiz"] = {"question": unit.question, "choices": unit.choices}
    if state["stage"] == "lesson":
        unit = LESSONS[state["plan"][state["index"]]]
        view["lesson"] = {
            k: getattr(unit, k)
            for k in ("id", "title", "scope", "rule", "tip", "source", "version")
        }
    if state["stage"] == "practice":
        view["task"] = TASKS[len(state["attempts"])][0]
    return view


@app.middleware("http")
async def headers(request, call_next):
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.get("/api/state")
def state(request: Request):
    try:
        _, rev, data = load(request)
    except HTTPException as error:
        if error.status_code != 401:
            raise
        return {"stage": "intro"}
    return present(rev, data)


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=32, pattern=r"^[a-zA-Zа-яА-ЯёЁ .-]+$")
    experience: Literal["Впервые в продажах", "До года", "Больше года"]


@app.post("/api/start")
def start(profile: Profile, request: Request, response: Response):
    if not any(c.isalpha() for c in profile.name):
        raise HTTPException(422, "Укажи имя или псевдоним.")
    if state(request)["stage"] != "intro":
        raise HTTPException(409, "Сначала заверши текущую сессию.")
    sid = secrets.token_urlsafe(32)
    data = {
        **profile.model_dump(),
        "name": profile.name.strip(),
        "stage": "quiz",
        "answers": [],
        "plan": [],
        "index": 0,
        "attempts": [],
    }
    with db() as conn:
        conn.execute("INSERT INTO learners VALUES(?,0,?)", (sid, json.dumps(data)))
    response.set_cookie(
        COOKIE,
        sid,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=7 * 86400,
    )
    return present(0, data)


Choice = Annotated[StrictInt, Field(ge=0, le=2)]


class Move(BaseModel):
    revision: StrictInt
    choice: Choice | None = None


def current(request, revision):
    sid, rev, data = load(request)
    if revision != rev:
        raise HTTPException(409, "Этот шаг уже пройден. Обнови страницу.")
    return sid, rev, data


@app.post("/api/next")
def advance(move: Move, request: Request):
    sid, rev, data = current(request, move.revision)
    match data["stage"]:
        case "quiz":
            if move.choice is None:
                raise HTTPException(422, "Выбери вариант ответа.")
            data["answers"].append(move.choice)
            if len(data["answers"]) == len(COURSE):
                data["plan"] = [
                    u.id for u, a in zip(COURSE, data["answers"]) if u.correct != a
                ]
                data["stage"] = "plan"
        case "plan":
            data["stage"] = "lesson" if data["plan"] else "practice"
        case "lesson":
            data["index"] += 1
            if data["index"] == len(data["plan"]):
                data["stage"] = "practice"
        case _:
            raise HTTPException(409, "Недоступный переход.")
    return save(sid, rev, data)


@app.delete("/api/state")
def reset(request: Request, response: Response):
    with db() as conn:
        conn.execute("DELETE FROM learners WHERE id=?", (request.cookies.get(COOKIE),))
    response.delete_cookie(COOKIE)
    return {"stage": "intro"}


class Question(BaseModel):
    revision: StrictInt
    text: str = Field(min_length=3, max_length=500)


@app.post("/api/question")
def ask(question: Question, request: Request):
    _, _, data = current(request, question.revision)
    if data["stage"] != "lesson":
        raise HTTPException(409, "Вопросы доступны в уроке.")
    try:
        return answer(question.text, data["plan"][data["index"]])
    except ModelError:
        raise HTTPException(
            503,
            "Не удалось получить подтверждённый ответ. Попробуй ещё раз или открой FAQ.",
        ) from None


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
