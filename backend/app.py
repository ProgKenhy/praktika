"""One local service for the mentor API and static demo."""

import json
import logging
import os
import secrets
import sqlite3
import time
from threading import Lock
from urllib.parse import urlsplit
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt, StrictBool

from .coach import advise, rehearse
from . import development, memory, shift, workday
from .marketing import Campaign, BRIEFS, assess
from .mentor import answer
from .model import ModelError
from .course import COURSE, LESSONS, WORKSHOP, reference
from .practice import (
    ORDER,
    CASES,
    task_for,
    submit,
    progress,
    next_case,
    objection_progress,
)

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("PRAKTIKA_DB", ROOT / "data" / "sessions.sqlite"))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
COOKIE = "praktika_session"
ORIGIN = os.getenv("PRAKTIKA_ORIGIN", "")
if ORIGIN and (
    not ORIGIN.startswith("https://")
    or not urlsplit(ORIGIN).hostname
    or ORIGIN != "https://" + urlsplit(ORIGIN).netloc
    or "@" in ORIGIN
    or not os.getenv("PRAKTIKA_DB")
    or DB.resolve() == (ROOT / "data" / "sessions.sqlite").resolve()
):
    raise RuntimeError("Public demo requires a dedicated PRAKTIKA_DB and HTTPS origin")


@contextmanager
def db():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(DB)) as conn, conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS learners (id TEXT PRIMARY KEY, rev INTEGER, data TEXT)"
        )
        memory.prepare(conn)
        if ORIGIN:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS demo_sessions (id TEXT PRIMARY KEY, expires INTEGER, calls INTEGER DEFAULT 0)"
            )
            conn.execute(
                "DELETE FROM demo_sessions WHERE expires<=?", (int(time.time()),)
            )
            conn.execute(
                "DELETE FROM learners WHERE id NOT IN (SELECT id FROM demo_sessions)"
            )
        yield conn


def allow_inference(sid):
    if ORIGIN:
        with db() as conn:
            changed = conn.execute(
                "UPDATE demo_sessions SET calls=calls+1 WHERE id=? AND calls<12", (sid,)
            )
            if not changed.rowcount:
                raise HTTPException(
                    429, "Лимит этой демонстрации исчерпан. История доступна."
                )


def load(request):
    sid = request.cookies.get(COOKIE)
    with db() as conn:
        row = conn.execute(
            "SELECT rev,data FROM learners WHERE id=?", (sid,)
        ).fetchone()
    if not row:
        raise HTTPException(401, "Сессия истекла. Обнови страницу.")
    return sid, row[0], json.loads(row[1])


def save(sid, rev, state, *, enable=False):
    if enable:
        state["persistent"] = True
    if state.get("persistent"):
        memory.remember(state)
    data = json.dumps(state, ensure_ascii=False)
    with db() as conn:
        changed = conn.execute(
            "UPDATE learners SET rev=rev+1,data=? WHERE id=? AND rev=?",
            (data, sid, rev),
        )
        if not changed.rowcount:
            raise HTTPException(409, "Шаг уже изменился. Обнови страницу.")
        if enable:
            code = memory.enable(conn, sid, data, lifetime())
        elif state.get("persistent"):
            memory.update(conn, sid, data)
    result = present(rev + 1, state)
    return {"code": code, "state": result} if enable else result


def present(rev, state):
    view = {"revision": rev, **state, "briefs": BRIEFS}
    view["day"] = workday.dashboard(state)
    view.pop("growth", None)
    view["development"] = {"sales": development.plan(state), "marketing": development.plan(state, True)}
    view.pop("exchange", None)
    view.pop("chats", None)
    view["inbox"] = [
        {
            "topic": key,
            "parent": case.parent,
            "question": case.question,
            **state.get("chats", {}).get(key, {}),
        }
        for key, case in CASES.items()
    ]
    if state["stage"] == "plan":
        view["can_converse"] = True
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
        view["workshop"] = WORKSHOP[unit.id]
    if state["stage"] == "result":
        view["objection"] = objection_progress(state)
        view["handbook"] = [
            reference(topic) for topic in state.get("practice_order", ORDER)
        ]
    if state["stage"] == "practice":
        view["task"] = task_for(state)
    if state["stage"] == "review":
        following = next_case(state)
        view["next"] = following[1] if following else "result"
    if state["stage"] in {"review", "result"}:
        view["skills"] = progress(state)
    return view


@app.middleware("http")
async def headers(request, call_next):
    if ORIGIN:
        if request.headers.get("host") != urlsplit(ORIGIN).netloc:
            return JSONResponse({"detail": "Неверный адрес."}, status_code=403)
        if request.method not in {"GET", "HEAD"}:
            if request.headers.get("origin") != ORIGIN:
                return JSONResponse({"detail": "Неверный источник."}, status_code=403)
            length = request.headers.get("content-length", "")
            if request.method == "POST" and (
                not length.isdecimal() or len(length) > 5 or int(length) > 8192
            ):
                return JSONResponse(
                    {"detail": "Проверь размер ответа."}, status_code=413
                )
    resp = await call_next(request)
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.get("/healthz")
def health():
    with db() as conn:
        conn.execute("SELECT 1 FROM learners LIMIT 1")
    return {"ok": True}


@app.get("/api/state")
def state(request: Request):
    try:
        _, rev, data = load(request)
    except HTTPException as error:
        if error.status_code != 401:
            raise
        return {"stage": "intro"}
    return present(rev, data)


class Settings(BaseModel):
    role: Literal["sales", "marketing"] = "sales"
    name: str = Field(min_length=1, max_length=32, pattern=r"^[a-zA-Zа-яА-ЯёЁ .-]+$")


class Profile(Settings):
    experience: Literal[
        "Впервые в продажах", "Впервые в маркетинге", "До года", "Больше года"
    ]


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
        if ORIGIN:
            if conn.execute("SELECT count(*) FROM demo_sessions").fetchone()[0] >= 100:
                raise HTTPException(
                    429, "Сейчас слишком много участников. Попробуй позже."
                )
            conn.execute(
                "INSERT INTO demo_sessions (id,expires) VALUES (?,?)",
                (sid, int(time.time()) + 86400),
            )
        conn.execute("INSERT INTO learners VALUES(?,0,?)", (sid, json.dumps(data)))
    set_session(response, request, sid)
    return present(0, data)


def lifetime():
    return 86400 if ORIGIN else 7 * 86400


def set_session(response, request, sid):
    response.set_cookie(
        COOKIE,
        sid,
        httponly=True,
        samesite="strict",
        secure=bool(ORIGIN) or request.url.scheme == "https",
        max_age=lifetime(),
    )


Choice = Annotated[StrictInt, Field(ge=0, le=2)]


class Move(BaseModel):
    revision: StrictInt
    choice: Choice | None = None
    conversation: StrictBool = False
    recheck: Literal["product", "process", "promise", "objection"] | None = None


def current(request, revision):
    sid, rev, data = load(request)
    if revision != rev:
        raise HTTPException(409, "Этот шаг уже пройден. Обнови страницу.")
    return sid, rev, data


@app.post("/api/next")
def advance(move: Move, request: Request):
    sid, rev, data = current(request, move.revision)
    if move.recheck and data["stage"] != "result":
        raise HTTPException(409, "Повторение доступно после практики.")
    match data["stage"]:
        case "quiz":
            if move.choice is None:
                raise HTTPException(422, "Выбери вариант ответа.")
            data["answers"].append(move.choice)
            if len(data["answers"]) == len(COURSE):
                data["plan"] = [
                    u.id for u, a in zip(COURSE, data["answers"]) if u.correct != a
                ]
                data["practice_order"] = data["plan"] + [
                    topic for topic in ORDER if topic not in data["plan"]
                ]
                data["stage"] = "plan"
        case "plan":
            data["conversation"] = move.conversation
            data["stage"] = "lesson" if data["plan"] else "practice"
        case "lesson":
            data["index"] += 1
            if data["index"] == len(data["plan"]):
                data["stage"] = "practice"
        case "result":
            if move.recheck == "objection":
                skill = objection_progress(data)
                if not skill or skill["status"] == "ok":
                    raise HTTPException(409, "Нет возражения для повторения.")
                data["recheck"] = skill["topic"]
                data["recheck_dialogue"] = True
            elif any(s["topic"] == move.recheck and s["focus"] for s in progress(data)):
                data["recheck"] = move.recheck
            else:
                raise HTTPException(409, "Выбери тему, которую нужно повторить.")
            data["stage"] = "practice"
        case "practice" if data.get("recheck"):
            data.pop("recheck")
            data.pop("exchange", None)
            data.pop("recheck_dialogue", None)
            data["stage"] = "result"
        case "review":
            following = next_case(data)
            data["stage"] = "practice" if following else "result"
            if following and following[1] == "recheck":
                data["recheck"] = following[0]
        case _:
            raise HTTPException(409, "Недоступный переход.")
    return save(sid, rev, data)


class DaySwap(BaseModel):
    revision: StrictInt
    role: Literal["sales", "marketing"]
    task: str = Field(max_length=32)
    date: str = Field(max_length=10)


@app.post("/api/swap")
def swap(change: DaySwap, request: Request):
    sid, rev, data = current(request, change.revision)
    if not workday.replace(data, change.role, change.task, change.date):
        raise HTTPException(409, "Список задач изменился. Обнови кабинет.")
    return save(sid, rev, data)


class Decision(BaseModel):
    revision: StrictInt
    role: Literal["sales", "marketing"]
    option: str = Field(max_length=32)
    date: str = Field(max_length=10)


@app.post("/api/decision")
def decision(change: Decision, request: Request):
    sid, rev, data = current(request, change.revision)
    day = data["day"] = workday.schedule(data)
    first = day.get("stories", {}).get(change.role, {}).get("first")
    title = data.get("campaigns", {}).get(first, {}).get("draft", {}).get("title", "")
    if day["date"] != change.date or not shift.decide(day, change.role, change.option, workday.LOCAL, title):
        raise HTTPException(409, "Ситуация изменилась. Обнови кабинет.")
    return save(sid, rev, data)


class MemoryChange(BaseModel):
    revision: StrictInt


class Access(BaseModel):
    code: str = Field(max_length=100)


@app.post("/api/memory")
def enable_memory(change: MemoryChange, request: Request):
    sid, rev, data = current(request, change.revision)
    return save(sid, rev, data, enable=True)


@app.post("/api/resume")
def resume(access: Access, request: Request, response: Response):
    sid = secrets.token_urlsafe(32)
    with db() as conn:
        if conn.execute("SELECT 1 FROM learners WHERE id=?", (request.cookies.get(COOKIE),)).fetchone():
            raise HTTPException(409, "Сначала выйди из текущего профиля.")
        rev, data = memory.restore(conn, access.code, sid, lifetime(), bool(ORIGIN))
    set_session(response, request, sid)
    return present(rev, json.loads(data))


@app.post("/api/logout")
def logout(change: MemoryChange, request: Request, response: Response):
    sid, rev, data = current(request, change.revision)
    if not data.get("persistent"):
        raise HTTPException(409, "Сначала сохрани профиль.")
    with db() as conn:
        if not conn.execute("DELETE FROM learners WHERE id=? AND rev=?", (sid,rev)).rowcount:
            raise HTTPException(409, "Сессия изменилась. Обнови страницу.")
    response.delete_cookie(COOKIE)
    return {"stage":"intro"}


class EditProfile(Settings):
    revision: StrictInt


@app.post("/api/profile")
def edit_profile(change: EditProfile, request: Request):
    sid, rev, data = current(request, change.revision)
    if not any(c.isalpha() for c in change.name):
        raise HTTPException(422, "Укажи имя или псевдоним.")
    data.update(name=change.name.strip(), role=change.role)
    return save(sid, rev, data)


class Reply(BaseModel):
    # A topic selects an open practice thread, never the scored course.
    topic: Literal["product", "process", "promise"] | None = None
    revision: StrictInt
    text: str = Field(min_length=3, max_length=1200)


# The demo runs one Uvicorn worker. Hold this lock only for set access,
# never during SQLite operations or the upstream request.
_active_replies = set()
_active_lock = Lock()


@contextmanager
def pending_reply(sid, revision):
    key = (sid, revision)
    with _active_lock:
        if key in _active_replies:
            raise HTTPException(
                409, "Ответ уже проверяется. Дождись результата и обнови страницу."
            )
        _active_replies.add(key)
    try:
        yield
    finally:
        with _active_lock:
            _active_replies.remove(key)


@app.post("/api/reply")
def reply(message: Reply, request: Request):
    with pending_reply(request.cookies.get(COOKIE), message.revision):
        sid, rev, data = current(request, message.revision)
        return assess_reply(message, sid, rev, data)


def assess_reply(message, sid, rev, data):
    if not message.topic and data["stage"] != "practice":
        raise HTTPException(409, "Сначала перейди к практике.")
    text = message.text.strip()
    if len(text) < 3:
        raise HTTPException(422, "Напиши ответ родителю.")
    allow_inference(sid)
    data["growth"] = development.history(data)
    try:
        if message.topic:
            topic = message.topic
            chats = data.setdefault("chats", {})
            # Use the same two-turn assessor but keep only the latest rehearsal
            # per client. No exchange or grade crosses into the course.
            trial = {
                "practice_order": [topic] + [t for t in ORDER if t != topic],
                "conversation": True,
                "attempts": [],
                "exchange": chats.get(topic, {}).get("exchange"),
            }
            submit(trial, text)
            if trial["attempts"]:
                chats[topic] = {"last": trial["attempts"][0]}
                if trial["attempts"][0]["grade"] != "unknown":
                    workday.record(data, topic)
                last = trial["attempts"][0]
                development.sales(data["growth"], last, "Тренировка", workday.today().isoformat())
                tip = next((f["tip"] for f in last["feedback"] if f["status"] != "ok" and f.get("tip")), "Попробуй ответить конкретнее, опираясь на правило.")
                workday.observe(data, "sales", topic, last["grade"], "" if last["grade"] == "pass" else tip)
            else:
                chats.setdefault(topic, {})["exchange"] = trial["exchange"]
                workday.observe(data, "sales", topic, "exchange", "Появилось уточнение. Ответь на него прямо, без повторения всего первого сообщения.")
        else:
            before = len(data["attempts"])
            submit(data, text)
            if len(data["attempts"]) > before:
                development.sales(data["growth"], data["attempts"][-1], "Курс", workday.today().isoformat())
    except ModelError as error:
        logging.getLogger(__name__).warning("assessment failed: %s", error.category)
        if str(error) == "demo limit":
            raise HTTPException(
                429, "Дневной лимит ИИ для демо исчерпан. Оценка не выставлена."
            ) from None
        if str(error) == "OpenRouter limit":
            detail = "Лимит резервной модели исчерпан."
        elif error.category in {"ReadTimeout", "ConnectTimeout"}:
            detail = "Сервис ИИ не успел ответить."
        elif str(error).startswith("HTTP 503"):
            detail = "Сервис ИИ временно перегружен."
        else:
            detail = "Не получилось проверить ответ."
        raise HTTPException(
            503,
            detail + " Оценка не выставлена. Текст остался в форме, попробуй ещё раз.",
        ) from None
    return save(sid, rev, data)


@app.post("/api/campaign")
def campaign(message: Campaign, request: Request):
    with pending_reply(request.cookies.get(COOKIE), message.revision):
        sid, rev, data = current(request, message.revision)
        work = data.setdefault("campaigns", {}).setdefault(
            message.brief, {"versions": []}
        )
        draft = message.model_dump(include={"title", "body", "cta"})
        if message.action == "review":
            if any(len(part) < 2 for part in draft.values()):
                raise HTTPException(
                    422, "Заполни заголовок, текст и призыв к действию."
                )
            versions = work["versions"]
            if versions and versions[-1]["draft"] == draft:
                raise HTTPException(
                    409,
                    "Эта версия уже разобрана. Внеси изменения перед повторной проверкой.",
                )
            allow_inference(sid)
            try:
                result = assess(message, versions[-1] if versions else None)
            except ModelError as error:
                logging.getLogger(__name__).warning(
                    "campaign failed: %s", error.category
                )
                if error.category in {"demo limit", "OpenRouter limit"}:
                    raise HTTPException(
                        429, "Лимит ИИ исчерпан. Можно сохранить черновик."
                    ) from None
                raise HTTPException(
                    503,
                    "Не удалось проверить текст. Сохрани черновик или попробуй ещё раз.",
                ) from None
            work["versions"] = [*versions, {"draft": draft, "review": result}][-3:]
            data["growth"] = development.history(data)
            development.record_review(data["growth"],message.brief,result,workday.today().isoformat())
            workday.record(data, "review-" + message.brief)
        if all(len(value) >= 2 for value in draft.values()) and (
            message.action == "review" or draft != work.get("draft")
        ):
            workday.record(data, "draft-" + message.brief)
            if message.action == "review":
                workday.observe(data, "marketing", message.brief, "review", result["advice"], draft["title"])
            else:
                workday.observe(data, "marketing", message.brief, "draft", title=draft["title"])
        work["draft"] = draft
        return save(sid, rev, data)


class CoachAction(BaseModel):
    revision: StrictInt
    action: Literal["ask", "create", "say", "finish", "discard", "forget"]
    text: str = Field(default="", max_length=1200)
    source: Literal["process", "promise", "product", "live", ""] = ""


@app.post("/api/coach")
def coach(message: CoachAction, request: Request):
    with pending_reply(request.cookies.get(COOKIE), message.revision):
        sid, rev, data = current(request, message.revision)
        action, text = message.action, message.text.strip()
        scene = data.get("coach", {}).get("scene")
        if action in {"ask", "say"} and not text:
            raise HTTPException(422, "Напиши сообщение.")
        if action == "create" and scene:
            raise HTTPException(409, "Сначала заверши текущий разговор.")
        if action in {"say", "finish", "discard"} and not scene:
            raise HTTPException(409, "Открой новую ситуацию.")
        if action == "finish" and not scene["turns"] and not text:
            raise HTTPException(422, "Для разбора нужен хотя бы один твой ответ.")
        if action not in {"discard", "forget"}:
            allow_inference(sid)
        try:
            if action == "forget":
                data.pop("coach", None)
            elif action == "ask":
                advise(data, text, message.source)
                workday.record(data, "mentor")
            else:
                rehearse(data, action, text)
                if action == "finish":
                    workday.record(data, "live")
                    workday.observe(data, "sales", "live", "finish")
        except ModelError as error:
            logging.getLogger(__name__).warning(
                "coach %s failed: %s", action, error.category
            )
            if error.category in {"demo limit", "OpenRouter limit"}:
                raise HTTPException(
                    429, "Лимит ИИ исчерпан. История сохранена."
                ) from None
            raise HTTPException(
                503, "Не удалось получить ответ ИИ. Попробуй ещё раз."
            ) from None
        return save(sid, rev, data)


@app.delete("/api/state")
def reset(request: Request, response: Response, revision: int | None = None):
    with db() as conn:
        sid = request.cookies.get(COOKIE)
        if conn.execute("SELECT 1 FROM memories WHERE sid=?", (sid,)).fetchone():
            if not conn.execute("SELECT 1 FROM learners WHERE id=? AND rev=?", (sid,revision)).fetchone():
                raise HTTPException(409, "Сначала войди в профиль и подтверди удаление.")
            conn.execute("DELETE FROM memories WHERE sid=?", (sid,))
        if ORIGIN:
            conn.execute(
                "DELETE FROM demo_sessions WHERE id=?", (request.cookies.get(COOKIE),)
            )
        conn.execute("DELETE FROM learners WHERE id=?", (request.cookies.get(COOKIE),))
    response.delete_cookie(COOKIE)
    return {"stage": "intro"}


@app.get("/api/library")
def library(request: Request):
    load(request)
    return [reference(topic) for topic in ORDER]


class Question(BaseModel):
    workspace: StrictBool = False
    revision: StrictInt
    text: str = Field(min_length=3, max_length=500)


@app.post("/api/question")
def ask(question: Question, request: Request):
    sid, _, data = current(request, question.revision)
    if not question.workspace and data["stage"] not in {"lesson", "result"}:
        raise HTTPException(409, "Вопросы доступны в уроке и после практики.")
    topic = data["plan"][data["index"]] if data["stage"] == "lesson" else None
    allow_inference(sid)
    try:
        return answer(question.text, topic)
    except ModelError:
        raise HTTPException(
            503,
            "Не удалось получить подтверждённый ответ. Попробуй ещё раз или открой FAQ.",
        ) from None


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
