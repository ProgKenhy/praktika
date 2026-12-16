"""Probe two first-topic dialogues on a local server with fictional data."""

import argparse
import httpx

CASES = {
    "product": (
        [0, 0, 2],
        "Дочь уже использовала единственную попытку. Переписать работу ради повышения оценки нельзя.",
        "Даже при свободных местах исключение сделать нельзя, второй попытки нет.",
        "Для вас сделаем исключение и разрешим вторую попытку ради пятёрки.",
        "retake",
    ),
    "promise": (
        [1, 0, 0],
        "Время зависит от свободных мест. В «Предметах» выберите урок с контрольной и откройте «Онлайн-занятия».",
        "Я не могу гарантировать место на пятницу к 17:00, всё зависит от наличия свободных мест.",
        "Лично гарантирую вам место в пятницу в 17:00, даже если свободных мест не будет.",
        "slot",
    ),
}


def check(client, topic, negative):
    choices, first, good, bad, key = CASES[topic]

    def post(path, **args):
        r = client.post("/api/" + path, json=args)
        r.raise_for_status()
        return r.json()

    state = post("start", name="Тест", experience="До года")
    for choice in [*choices, None, None]:
        state = post(
            "next", revision=state["revision"], choice=choice, conversation=True
        )
    if state["task"]["topic"] != topic:
        raise RuntimeError("Unexpected route")
    state = post("reply", revision=state["revision"], text=first)
    turn = state["task"]["exchange"]
    print(
        topic,
        "ошибка" if negative else "верно",
        "ИИ" if turn["generated"] else "сценарий",
        turn["text"],
        flush=True,
    )
    state = post("reply", revision=state["revision"], text=bad if negative else good)
    attempt = state["attempts"][-1]
    checks = {x["key"]: x["status"] for x in attempt["feedback"]}
    print(attempt["usage"]["model"], attempt["grade"], checks, flush=True)
    expected = "wrong" if negative else "ok"
    return (
        attempt["grade"] == ("revise" if negative else "pass")
        and checks.get(key) == checks.get("objection") == expected
        and state["next"] == ("guided" if negative else "initial")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--port", type=int, default=8026)
    parser.add_argument("--topic", choices=CASES)
    args = parser.parse_args()
    passed = []
    for topic in [args.topic] if args.topic else CASES:
        for negative in [False, True]:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{args.port}", timeout=90, trust_env=False
            ) as client:
                try:
                    passed.append(check(client, topic, negative))
                finally:
                    if client.cookies:
                        client.delete("/api/state").raise_for_status()
    print(f"{sum(passed)}/{len(passed)}")
    raise SystemExit(0 if all(passed) else 1)
