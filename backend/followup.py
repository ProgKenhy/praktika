"""One next assignment per role, derived from observed work, never from log text."""

from datetime import date

from .shift import ROLES, labels


def plan(day, role):
    s = day.get("stories", {}).get(role)
    if not s or s.get("resolved"):
        return None
    phase, other, first = s["phase"], s["other"], s["first"]
    names = labels(role)
    marketing = role == "marketing"
    outcome = s.get("outcome")
    if phase == "closed" and not outcome:
        # Legacy closed stories do not say who handled the second request.
        return None
    if outcome == "handoff":
        task = other
        why = f"Второй разговор ({names[other]}) принял коллега. Теперь попробуй ответить самостоятельно."
    elif outcome == "rehearsed":
        task = other
        why = f"Репетиция завершена. Примени совет наставника в разговоре с семьёй ({names[other]})."
    elif outcome == "both":
        task = "live"
        why = "Обе семьи получили ответы. Попробуй импровизировать в новой ситуации без готового сценария."
    elif outcome in ("pair", "headline"):
        key = other if outcome == "pair" else first
        task = "review-" + key
        why = (
            "Готовы два макета. " if outcome == "pair" else "Заголовок изменён. "
        ) + f"Получи разбор «{names[key]}»."
    elif outcome == "reviewed":
        key = s["reviewed"]
        task = "draft-" + key
        why = f"Редактор разобрал «{names[key]}». Примени рекомендацию и сохрани новую версию."
    elif phase == "rehearse":
        task, why = (
            "live",
            "Репетиция перед вторым разговором ещё не завершена. Получи разбор тренировки.",
        )
    elif phase == "fork":
        task = "review-" + first if marketing else other
        why = (
            f"Макет «{names[first]}» остался без разбора. Отправь его на проверку."
            if marketing
            else f"В очереди осталась семья ({names[other]}). Возьми второе обращение."
        )
    else:
        key = s["target"]
        if marketing:
            task = ("review-" if phase == "review" else "draft-") + key
            why = f"В работе остался бриф «{names[key]}». " + (
                "Попробуй новый заголовок."
                if phase == "headline"
                else "Продолжи с сохранённой версии."
            )
        else:
            task = key
            why = f"Разговор с семьёй ({names[key]}) остался открытым. Проверь последнее сообщение."
    return {"date": day["date"], "task": task, "why": why}


def tomorrow(day, role):
    item = plan(day, role)
    if item:
        return item
    pending = day.get("carry", {}).get(role)
    if pending and pending["task"] not in day["done"]:
        return pending
    return None


def rollover(previous, day):
    if not previous or previous["date"] >= day["date"]:
        return
    for role in ROLES:
        item = tomorrow(previous, role)
        if (
            not item
            or (date.fromisoformat(day["date"]) - date.fromisoformat(item["date"])).days
            > 7
        ):
            continue
        order = day[role]
        # Leave room for both other briefs, even if the format changes.
        if role == "marketing":
            brief = item["task"].split("-", 1)[1]
            order.sort(key=lambda t: t.split("-", 1)[1] == brief)
        order.remove(item["task"])
        order.insert(0, item["task"])
        day.setdefault("carry", {})[role] = item
