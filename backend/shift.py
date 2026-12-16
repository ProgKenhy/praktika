"""One optional, action-driven simulation per role and local day."""

from datetime import date, datetime

from .marketing import BRIEFS
from .practice import CASES

ROLES = ("sales", "marketing")


def labels(role):
    if role == "sales":
        return {key: case.parent for key, case in CASES.items()}
    return {key: b["title"] for key, b in BRIEFS.items()}


def story(day, role):
    if role in day.get("stories", {}):
        return day["stories"][role]
    # Stable even if the user replaces a regular task before choosing.

    keys = list(labels(role))
    i = date.fromisoformat(day["date"]).toordinal() % len(keys)
    return {"pair": (keys[i:] + keys[:i])[:2], "phase": "start", "log": []}


def choices(s, role):
    if s["phase"] == "start":
        return s["pair"]
    if s["phase"] == "fork":
        return ["next", "review" if role == "marketing" else "handoff"]
    return []


def view(day, role):
    s = story(day, role)
    return {**s, "options": choices(s, role)}


def log(s, text, tz, mentor=False):
    s["log"] = [
        *s["log"][-11:],
        {
            "time": datetime.now(tz).strftime("%H:%M"),
            "text": text,
            "mentor": mentor,
        },
    ]


def start(s, role, key, tz):
    names = labels(role)
    other = next(k for k in s["pair"] if k != key)
    s.update(phase="first", target=key, first=key, other=other)
    if role == "sales":
        log(s, f"Первый разговор — {names[key]}. В очереди — {names[other]}.", tz)
        log(
            s,
            "Сначала ответь на главный вопрос семьи. Оставь место для уточнения.",
            tz,
            True,
        )
    else:
        log(s, f"В работу взяли «{names[key]}». «{names[other]}» пока в резерве.", tz)
        log(s, BRIEFS[key]["lesson"], tz, True)


def finish(s, text, tz):
    s["phase"] = "closed"
    s.pop("target", None)
    log(s, text, tz)


def decide(day, role, option, tz):
    s = story(day, role)
    if option not in choices(s, role):
        return False
    day.setdefault("stories", {})[role] = s
    if s["phase"] == "start":
        start(s, role, option, tz)
        return True
    other = labels(role)[s["other"]]
    if option == "next":
        s.update(phase="second", target=s["other"])
        if role == "sales":
            log(s, f"Следующий разговор лично у тебя — {other}.", tz)
            log(
                s,
                "Семье пришлось подождать. Поблагодари за терпение и предложи конкретное действие.",
                tz,
                True,
            )
        else:
            log(s, f"Редактор ждёт второй макет «{other}» для сравнения двух идей.", tz)
            log(s, BRIEFS[s["other"]]["lesson"], tz, True)
    elif option == "review":
        s.update(phase="review", target=s["first"])
        log(
            s,
            f"«{other}» остаётся в резерве. Редактор запросил проверку первого макета.",
            tz,
        )
        log(
            s,
            "Проверь, что обещание подтверждено брифом. Отправь макет на разбор.",
            tz,
            True,
        )
    else:
        finish(
            s,
            f"Коллега принял второй разговор ({other}). За тебя ответ не засчитан.",
            tz,
        )
        log(
            s,
            "При передаче отделяй вопрос семьи от своих предположений. Потренироваться с этой семьёй можно во входящих.",
            tz,
            True,
        )
    return True


def observe(day, role, key, result, tip, tz):
    """Advance only on actual work, including work begun outside the dashboard."""
    s = story(day, role)
    if key not in s["pair"] or s["phase"] == "closed":
        return
    day.setdefault("stories", {})[role] = s
    if s["phase"] == "start":
        start(s, role, key, tz)
    marketing = role == "marketing"
    name = labels(role)[key]
    if s["phase"] == "fork":
        if key == s["other"]:
            decide(day, role, "next", tz)
        elif marketing and result == "review":
            decide(day, role, "review", tz)
        else:
            return
    if key != s["target"]:
        # The employee changed priorities by doing the other task directly.
        if s["phase"] != "first":
            return
        start(s, role, key, tz)
    if s["phase"] == "review" and result != "review":
        return
    if result in ("exchange", "revise", "unknown"):
        log(
            s,
            f"{name} · "
            + {
                "exchange": "уточнение",
                "revise": "нужно уточнить ответ",
                "unknown": "без оценки",
            }[result],
            tz,
        )
        log(s, tip, tz, True)
        return
    log(
        s,
        (
            f"«{name}» · "
            + ("получен разбор" if result == "review" else "макет сохранён")
        )
        if marketing
        else f"{name} · ответ принят",
        tz,
    )
    if s["phase"] == "first" and result != "review":
        s.update(phase="fork")
        s.pop("target")
        log(
            s,
            "Осталось одно окно. Подготовишь второй вариант или проверишь первый?"
            if marketing
            else "Вторая семья всё ещё ждёт. Возьмёшь разговор или передашь коллеге?",
            tz,
            True,
        )
    else:
        finish(
            s,
            (
                "Редактор получил два макета для выбора."
                if result == "draft"
                else "Макет прошёл разбор. Публикации не было."
            )
            if marketing
            else "Обе семьи получили ответы от тебя.",
            tz,
        )
        log(
            s,
            tip
            or (
                "Сравни, как ты обращаешься к двум разным аудиториям."
                if marketing
                else "Загляни на карту и проверь навык самостоятельно."
            ),
            tz,
            True,
        )
