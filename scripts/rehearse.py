"""Rehearse the jury route against a running local service using synthetic data."""

import argparse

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


def rehearse(client):
    def post(path, **params):
        response = client.post("/api/" + path, json=params)
        response.raise_for_status()
        return response.json()

    state = post("start", name="Лена", experience="До года")
    for choice in [1, 1, 2, None, None]:
        state = post(
            "next", revision=state["revision"], choice=choice, conversation=True
        )
    for text, expected in ROUTE:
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
            expected == "revise" and checks.get("recipient") != "missing"
        ):
            raise RuntimeError("Unexpected assessment")
        state = post("next", revision=state["revision"])
    if state["stage"] != "result" or not all(s["mastered"] for s in state["skills"]):
        raise RuntimeError("Expected three mastered skills")
    process = state["skills"][0]
    if (
        len(state["skills"]) != 3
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
    parser.add_argument("--port", type=int, default=8026)
    args = parser.parse_args()
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", timeout=90, trust_env=False
    ) as client:
        try:
            rehearse(client)
        finally:
            if client.cookies:
                client.delete("/api/state").raise_for_status()
