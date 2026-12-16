"""Rehearse the jury route against a running local service using synthetic data."""

import argparse
from time import monotonic

import httpx

ROUTE = [
    ("Сыну надо записаться на прокторинг. Возьмите в клубе справку о сборах.", None),
    ("Сообщения от тренера недостаточно. Попросите документ в клубе.", "revise"),
    (
        "Сообщение от тренера не заменяет документ от клуба. Передайте куратору справку со сборов. Затем сыну нужно записаться на прокторинг.",
        "pass",
    ),
    (
        "Пришлите куратору приказ спортивной школы о сборах. Затем дочери нужно записаться на прокторинг.",
        "pass",
    ),
    (
        "Дочь уже использовала единственную попытку. Переписать контрольную для повышения оценки нельзя.",
        "pass",
    ),
    (
        "Гарантировать время нельзя, всё зависит от свободных мест. В разделе «Предметы» выберите урок с контрольной и откройте «Онлайн-занятия».",
        "pass",
    ),
]


FIRST = (
    "Передайте куратору справку со сборов. Затем сыну нужно записаться на прокторинг."
)
REPEAT = [
    (FIRST, None),
    ("Понимаю, что вам хочется решить вопрос быстрее.", "revise"),
    *ROUTE[2:],
]


def check_profile(origin):
    with httpx.Client(base_url=origin, timeout=10, trust_env=False) as other:
        try:
            state = (
                other.post("/api/start", json={"name": "Саша", "experience": "До года"})
                .raise_for_status()
                .json()
            )
            for choice in [0, 0, 2, None]:
                state = (
                    other.post(
                        "/api/next",
                        json={"revision": state["revision"], "choice": choice},
                    )
                    .raise_for_status()
                    .json()
                )
            if state["lesson"]["id"] != "product":
                raise RuntimeError("Unexpected lesson for Sasha")
            print("Саша ·", state["lesson"]["title"])
        finally:
            if other.cookies:
                other.delete("/api/state").raise_for_status()


def rehearse(client, repeat=False):
    if client.get("/healthz").raise_for_status().json() != {"ok": True}:
        raise RuntimeError("Health check failed")
    for path in ["/", "/style.css", "/app.js", "/evidence.js"]:
        client.get(path).raise_for_status()
    check_profile(client.base_url)
    timings = []

    def post(path, **params):
        start = monotonic()
        response = client.post("/api/" + path, json=params)
        if path == "reply":
            timings.append(monotonic() - start)
            print(
                f"Ход {len(timings)} · {timings[-1]:.2f} с · HTTP {response.status_code}",
                flush=True,
            )
        response.raise_for_status()
        return response.json()

    state = post("start", name="Лена", experience="До года")
    for choice in [1, 1, 2, None, None]:
        state = post(
            "next", revision=state["revision"], choice=choice, conversation=True
        )
        if state["stage"] == "lesson":
            if state["lesson"]["id"] != "process" or not state["workshop"]:
                raise RuntimeError("Unexpected lesson for Lena")
            print("Лена ·", state["lesson"]["title"])
    for text, expected in REPEAT if repeat else ROUTE:
        state = post("reply", revision=state["revision"], text=text)
        if client.get("/api/state").json() != state:
            raise RuntimeError("Progress lost")
        if expected is None:
            turn = state["task"]["exchange"]
            print(
                "Уточнение",
                turn["text"],
                "ИИ" if turn["generated"] else "по сценарию",
                flush=True,
            )
            if state["attempts"] or turn["first_reply"] != text:
                raise RuntimeError("Unexpected intermediate assessment")
            continue
        attempt = state["attempts"][-1]
        if not attempt["sources"]:
            raise RuntimeError("No reference")
        checks = {x["key"]: x["status"] for x in attempt["feedback"]}
        print(
            attempt["usage"].get("requests"),
            attempt["topic"],
            attempt["kind"],
            attempt["grade"],
            checks,
            flush=True,
        )
        if attempt["grade"] != expected or (
            expected == "revise"
            and checks.get("objection" if repeat else "recipient") != "missing"
        ):
            raise RuntimeError("Unexpected assessment")
        state = post("next", revision=state["revision"])
    if state["stage"] != "result" or not all(s["mastered"] for s in state["skills"]):
        raise RuntimeError("Expected three mastered skills")
    if client.get("/api/state").json() != state or not state["handbook"]:
        raise RuntimeError("Results or handbook missing")
    print(
        f"Ожидание {len(timings)} ответов · всего {sum(timings):.2f} с · максимум {max(timings):.2f} с"
    )
    process = state["skills"][0]
    if repeat:
        if state["objection"]["status"] != "missing" or not all(
            s["first_pass"] for s in state["skills"]
        ):
            raise RuntimeError("Rule and dialogue scores should be independent")
        state = post("next", revision=state["revision"], recheck="objection")
        if state["task"]["parent"] == state["attempts"][0]["parent"]:
            raise RuntimeError("Expected another client")
        for text in [
            FIRST,
            "Сообщение тренера не заменяет справку от спортивной школы.",
        ]:
            state = post("reply", revision=state["revision"], text=text)
        state = post("next", revision=state["revision"])
        if (
            state["stage"] != "result"
            or state["objection"]["status"] != "ok"
            or state["objection"]["independent"] != 2
            or not all(s["mastered"] for s in state["skills"])
        ):
            raise RuntimeError("Unexpected recheck result")
        print(
            "Правила 3/3, ответ на возражение засчитан со второй самостоятельной попытки"
        )
        return
    if (
        state["objection"]["status"] != "ok"
        or len(state["skills"]) != 3
        or sum(s["first_pass"] for s in state["skills"]) != 2
        or process["topic"] != "process"
        or process["independent"] != 2
        or process["passed"] != 1
        or "Получатель документа" not in process["fixed"]
    ):
        raise RuntimeError("Unexpected progress or assisted attempt counted")
    print("Самостоятельно с первой попытки 2 из 3, после повторения 3 из 3")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        required=True,
        help="Send six requests to the configured AI service, excluding retries",
    )
    parser.add_argument(
        "--repeat",
        action="store_true",
        help="Include two further replies to retry a missed objection",
    )
    parser.add_argument("--port", type=int, default=8026)
    args = parser.parse_args()
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", timeout=110, trust_env=False
    ) as client:
        try:
            start = monotonic()
            rehearse(client, args.repeat)
        finally:
            if client.cookies:
                client.delete("/api/state").raise_for_status()
        if client.get("/api/state").json() != {"stage": "intro"}:
            raise RuntimeError("Session reset failed")
        print(f"Автоматическая репетиция со сбросом · {monotonic() - start:.2f} с")
