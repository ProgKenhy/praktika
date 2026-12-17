"""Role-specific daily practice, deliberately separate from course grades."""

from datetime import datetime, timedelta, timezone

from . import shift, followup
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
    day = {
        "date": date.isoformat(),
        "sales": sales,
        "marketing": marketing,
        "done": [],
    }
    followup.rollover(stored, day)
    return day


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
        "carry": day.get("carry", {}),
        "tomorrow": {role: followup.plan(day, role) for role in shift.ROLES},
        "stories": {role: shift.view(day, role) for role in shift.ROLES},
    }


def observe(state, role, key, result, tip="", title=""):
    day = state["day"] = schedule(state)
    story = day.get("stories", {}).get(role)
    if story and story["phase"] == "closed":
        plan = followup.plan(day, role)
        if plan and result in ("pass", "finish", "draft", "review"):
            actions = [key] if role == "sales" else [result + "-" + key]
            if result == "review":
                actions.append("draft-" + key)
            if plan["task"] in actions:
                story["resolved"] = True
        return
    shift.observe(day, role, key, result, tip, LOCAL, title)
