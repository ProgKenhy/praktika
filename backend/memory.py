"""Opt-in snapshots. Recovery secrets never enter the learner or model context."""

import hashlib
import secrets
import time

from fastapi import HTTPException

from . import followup, shift

TTL = 30 * 86400


def prepare(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS memories (
        digest TEXT PRIMARY KEY, sid TEXT UNIQUE, expires INTEGER NOT NULL,
        data TEXT NOT NULL, session_end INTEGER NOT NULL)""")
    now = int(time.time())
    # Invalidate the old cookie even if a browser replays it after expiry.
    conn.execute(
        "DELETE FROM learners WHERE id IN (SELECT sid FROM memories WHERE session_end<=? OR expires<=?)",
        (now, now),
    )
    conn.execute("DELETE FROM memories WHERE expires<=?", (now,))


def digest(code):
    return hashlib.sha256(code.strip().encode()).hexdigest()


def remember(state):
    """Keep the latest situation per role and day, without copying conversations."""
    day = state.get("day", {})
    history = state.setdefault("decisions", [])
    for role, s in day.get("stories", {}).items():
        plan = followup.plan(day, role)
        entry = {
            "date": day["date"],
            "role": role,
            "first": shift.labels(role)[s["first"]],
            "decision": s.get("decision", "first"),
            "status": next(
                (e["text"] for e in reversed(s["log"]) if not e["mentor"]),
                "Задача в работе",
            ),
            "next": plan["why"] if plan else "",
        }
        history = [h for h in history if (h["role"], h["date"]) != (role, day["date"])]
        history.append(entry)
    state["decisions"] = history[-60:]


def enable(conn, sid, data, lifetime):
    code = secrets.token_urlsafe(24)
    now = int(time.time())
    if not conn.execute("SELECT 1 FROM memories WHERE sid=?", (sid,)).fetchone():
        if conn.execute("SELECT count(*) FROM memories").fetchone()[0] >= 100:
            raise HTTPException(
                429, "Нет места для нового профиля. Гостевой режим доступен."
            )
    conn.execute("DELETE FROM memories WHERE sid=?", (sid,))
    conn.execute(
        "INSERT INTO memories VALUES(?,?,?,?,?)",
        (digest(code), sid, now + TTL, data, now + lifetime),
    )
    return code


def update(conn, sid, data):
    if not conn.execute(
        "UPDATE memories SET data=?,expires=? WHERE sid=?",
        (data, int(time.time()) + TTL, sid),
    ).rowcount:
        raise HTTPException(409, "Выполни вход ещё раз.")


def restore(conn, code, sid, lifetime, public):
    row = conn.execute(
        "SELECT sid,data FROM memories WHERE digest=?", (digest(code),)
    ).fetchone()
    if not row:
        raise HTTPException(401, "Проверь код. Возможно, срок хранения истёк.")
    old, data = row
    now = int(time.time())
    end = now + lifetime
    if public:
        # Keep the existing allowance through logouts and browser changes.
        moved = conn.execute("UPDATE demo_sessions SET id=? WHERE id=?", (sid, old))
        if not moved.rowcount:
            if conn.execute("SELECT count(*) FROM demo_sessions").fetchone()[0] >= 100:
                raise HTTPException(
                    429, "Сейчас слишком много участников. Попробуй позже."
                )
            conn.execute(
                "INSERT INTO demo_sessions(id,expires) VALUES(?,?)", (sid, end)
            )
    conn.execute("DELETE FROM learners WHERE id=?", (old,))
    conn.execute(
        "UPDATE memories SET sid=?,expires=?,session_end=? WHERE digest=?",
        (sid, now + TTL, end, digest(code)),
    )
    rev = secrets.randbits(48)
    conn.execute("INSERT INTO learners VALUES(?,?,?)", (sid, rev, data))
    return rev, data
