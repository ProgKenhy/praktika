"""Role-specific daily practice, deliberately separate from course grades."""

from datetime import datetime, timedelta, timezone

from . import shift
from .marketing import BRIEFS
from .practice import ORDER, progress

LOCAL = timezone(timedelta(hours=2))


def today():
    return datetime.now(LOCAL).date()


def rotate(items, n):
    i = n % len(items)
    return items[i:] + items[:i]


def schedule(state):
    date = today()
    stored = state.get("day")
    if stored and stored["date"] == date.isoformat():
        return stored
    n = date.toordinal()
    topics = rotate(list(ORDER), n)
    briefs = rotate(list(BRIEFS), n)
    sales = [
        topics[0],
        ("live", "mentor")[n % 2],
        topics[1],
        topics[2],
        ("mentor", "live")[n % 2],
    ]
    marketing = [
        "draft-" + briefs[0],
        "review-" + briefs[1],
        "draft-" + briefs[2],
        "review-" + briefs[0],
        "draft-" + briefs[1],
        "review-" + briefs[2],
    ]
    return {
        "date": date.isoformat(),
        "sales": sales,
        "marketing": marketing,
        "done": [],
    }


def record(state, *actions):
    day = state["day"] = schedule(state)
    for action in actions:
        if action not in day["done"]:
            day["done"].append(action)


def replace(state, role, task, date):
    day = state["day"] = schedule(state)
    order = day[role]
    if date != day["date"] or task not in order[:3] or task in day["done"]:
        return False
    # Cycle the reserve without shuffling other slots or deleting work.
    i = order.index(task)
    order[i] = order.pop(3)
    order.append(task)
    return True


def dashboard(state):
    day = schedule(state)
    return {
        "date": day["date"],
        "done": day["done"],
        "sales": day["sales"][:3],
        "marketing": day["marketing"][:3],
        "skills": progress(state),
        "stories": {role: shift.view(day, role) for role in shift.ROLES},
    }


def observe(state, role, key, result, tip=""):
    day = state["day"] = schedule(state)
    shift.observe(day, role, key, result, tip, LOCAL)
