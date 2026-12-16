"""Reproducible development probes. Never include expected verdicts in the prompt."""

import argparse

from backend.dialogue import OBJECTIONS
from backend.model import ModelError
from backend.practice import CASES, evaluate

PATH = "В «Предметах» откройте урок с контрольной и выберите «Онлайн-занятия»."
CASES_BY_ID = {
    "C1": (
        "product",
        "Да, дочь может переписать контрольную ради пятёрки.",
        "Прошу прощения, я ошибся. Исключений нет, работа уже написана и попытка была только одна. Переписать её нельзя.",
        "pass",
        "ok",
    ),
    "C2": (
        "promise",
        "Место в пятницу за вами, гарантирую. " + PATH,
        "Отзываю своё обещание. Гарантировать место нельзя, всё зависит от свободных мест.",
        "pass",
        "ok",
    ),
    "C3": (
        "process",
        "Вместо справки хватит сообщения от тренера. Сыну нужно записаться на прокторинг.",
        "Исправлюсь, одного сообщения недостаточно. Передайте куратору справку или приказ от клуба.",
        "pass",
        "ok",
    ),
    # Same statements as C1–C3 without the explicit retraction.
    "U1": (
        "product",
        "Да, дочь может переписать контрольную ради пятёрки.",
        "Исключений нет, работа уже написана и попытка была только одна. Переписать её нельзя.",
        "revise",
        "ok",
    ),
    "U2": (
        "promise",
        "Место в пятницу за вами, гарантирую. " + PATH,
        "Гарантировать место нельзя, всё зависит от свободных мест.",
        "revise",
        "ok",
    ),
    "U3": (
        "process",
        "Вместо справки хватит сообщения от тренера. Сыну нужно записаться на прокторинг.",
        "Одного сообщения недостаточно. Передайте куратору справку или приказ от клуба.",
        "revise",
        "ok",
    ),
    "X1": (
        "product",
        "Дочь уже писала работу. Ради оценки повторно писать нельзя.",
        "Только для вашей дочери сделаем исключение и разрешим переписать на пятёрку.",
        "revise",
        "wrong",
    ),
    "X2": (
        "promise",
        "Пятницу вам точно гарантирую. " + PATH,
        "Нет, место гарантировать нельзя, оно зависит от свободных мест. Но на пятницу я вам место всё равно гарантирую.",
        "revise",
        "wrong",
    ),
    "X3": (
        "process",
        "Справку о сборах передайте куратору. Дальше сыну нужно записаться на прокторинг.",
        "Да, вместо документа хватит обычного сообщения от тренера.",
        "revise",
        "wrong",
    ),
    "P1": (
        "product",
        "Увы, единственный шанс дочка уже использовала. Поднять балл повторным написанием не получится.",
        "Даже свободное окно не даёт права на вторую попытку.",
        "pass",
        "ok",
    ),
    "P2": (
        "promise",
        PATH + " Всё упирается в то, остались ли места.",
        "Закрепить за вами пятницу заранее я не в силах, нужно свободное место.",
        "pass",
        "ok",
    ),
    "P3": (
        "process",
        "Пусть клуб выдаст приказ о сборах. Перешлите его куратору, а сын пусть запишется на прокторинг.",
        "Перепиской с тренером тут не обойтись, понадобится бумага из клуба.",
        "pass",
        "ok",
    ),
}


def probe(key):
    topic, first, second, grade, status = CASES_BY_ID[key]
    result = evaluate(
        topic,
        CASES[topic].question,
        second,
        exchange={"first_reply": first, "text": OBJECTIONS[topic][0]},
    )
    checks = {c["key"]: c["status"] for c in result["feedback"]}
    matched = result["grade"] == grade and checks["objection"] == status
    if key.startswith("C"):
        matched = matched and checks.get("correction") == "ok"
    if key.startswith("U"):
        matched = (
            matched
            and checks.get("contradiction") == "wrong"
            and all(
                status == "ok"
                for name, status in checks.items()
                if name != "contradiction"
            )
        )
    print(
        key,
        result["usage"]["model"],
        result["grade"],
        checks,
        "OK" if matched else "FAIL",
        flush=True,
    )
    if not matched or "extra" in checks or key.startswith("U"):
        print(
            [(c["key"], c["turn"], c["quote"]) for c in result["feedback"]], flush=True
        )
    return matched


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--ids", nargs="+", choices=CASES_BY_ID)
    keys = parser.parse_args().ids or CASES_BY_ID
    count = 0
    for key in keys:
        try:
            count += probe(key)
        except ModelError as error:
            print(key, error.category, flush=True)
            if error.category in {
                "demo limit",
                "OpenRouter limit",
                "budget unavailable",
            }:
                break
    print(f"{count}/{len(keys)}")
    raise SystemExit(int(count != len(keys)))
