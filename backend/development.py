"""Small comparable histories, separate from independent course credit."""

from .marketing import BRIEFS
from .practice import CASES

WINDOW = 6
COPY = {
    "benefit": ("Польза для семьи", "Назови конкретный результат для семьи из брифа."),
    "claim": ("Обоснованность обещаний", "Сопоставь каждое обещание с фактами брифа."),
    "cta": (
        "Призыв к действию",
        "Начни кнопку с глагола и сверь действие с целью брифа.",
    ),
}


def collect(store, group, key, label, tip, status, quote, source, target, date):
    row = store.setdefault(group, {}).setdefault(
        key, {"label": label, "tip": tip, "points": []}
    )
    point = {
        "status": status,
        "quote": quote[:150],
        "source": source,
        "target": target,
        "date": date,
    }
    row["points"] = [*row["points"], point][-WINDOW:]


def sales(store, attempt, source, date):
    if attempt["grade"] == "unknown" or attempt.get("kind") == "guided":
        return
    topic = attempt["topic"]
    for c in attempt["feedback"]:
        if c["key"] not in CASES[topic].criteria and c["key"] != "objection":
            continue
        if c["status"] in ("ok", "wrong", "missing"):
            collect(
                store,
                topic,
                c["key"],
                c["label"],
                c["tip"],
                c["status"],
                c.get("quote", ""),
                source,
                topic,
                date,
            )


def history(state):
    if "growth" in state:
        return state["growth"]
    # Old course attempts have order but no dates. A family's last rehearsal
    # has no known order relative to the course, so never splice them together.
    store = {}
    for a in state["attempts"]:
        sales(store, a, "Курс", None)
    for topic, chat in state.get("chats", {}).items():
        if topic not in store and chat.get("last"):
            sales(store, chat["last"], "Тренировка", None)
    return store


def record_review(store, brief, result, date):
    for key, check in result.get("checks", {}).items():
        label, tip = COPY[key]
        collect(
            store,
            "marketing",
            key,
            label,
            tip,
            check["status"],
            check["quote"],
            BRIEFS[brief]["title"],
            brief,
            date,
        )


def summarize(row):
    points = row["points"]
    errors = sum(p["status"] != "ok" for p in points)
    latest = points[-1]
    if latest["status"] != "ok":
        trend = "repeat" if errors >= 2 else "gap"
    elif len(points) > 1 and points[-2]["status"] != "ok":
        trend = "fixed"
    else:
        trend = "steady" if len(points) > 1 else "initial"
    return {**row, "errors": errors, "trend": trend, "target": latest["target"]}


def plan(state, marketing=False):
    store = history(state)
    groups = ["marketing"] if marketing else list(CASES)
    rows = [summarize(row) for group in groups for row in store.get(group, {}).values()]
    priority = ["repeat", "gap", "fixed", "initial", "steady"]
    return sorted(rows, key=lambda row: (priority.index(row["trend"]), -row["errors"]))


def notes(state):
    return [
        {
            "topic": r["target"],
            "criterion": r["label"],
            "errors": r["errors"],
            "checks": len(r["points"]),
            "trend": r["trend"],
        }
        for r in plan(state)
        if r["trend"] in ("repeat", "gap", "fixed")
    ][:4]
