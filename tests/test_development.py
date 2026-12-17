from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend import development as dev
from backend.app import app
from backend.coach import context
from tests.test_practice import GOOD, response


def attempt(status, kind="initial", grade="revise"):
    return {
        "topic": "process",
        "grade": grade,
        "kind": kind,
        "feedback": [
            {
                "key": "recipient",
                "label": "Получатель",
                "tip": "Назови куратора",
                "status": status,
            }
        ],
    }


class DevelopmentTests(TestCase):
    def test_legacy_and_guided_are_not_duplicates(self):
        state = {
            "attempts": [
                attempt("missing"),
                attempt("ok", "guided"),
                attempt("wrong", grade="unknown"),
            ],
            "chats": {"process": {"last": attempt("missing")}},
        }
        row = dev.plan(state)[0]
        self.assertEqual(row["trend"], "gap")
        self.assertEqual(len(row["points"]), 1)
        self.assertIsNone(row["points"][0]["date"])
        self.assertNotIn("growth", state)

    def test_mentor_gets_trend_without_quotes(self):
        state = {"growth": {}, "experience": "До года"}
        for verdict in ("wrong", "missing", "ok"):
            a = attempt(verdict)
            a["feedback"][0]["quote"] = "Личные слова сотрудника"
            dev.sales(state["growth"], a, "Тренировка", None)
            note = context(state)["progress"][0]
            self.assertNotIn("Личные слова", str(note))
        self.assertEqual(note["trend"], "fixed")
        self.assertEqual(note["errors"], 2)

    def test_window_recurrence_and_recovery(self):
        state = {"growth": {}}
        for status, trend in zip(
            ["wrong", "ok", "missing", "ok", "ok"],
            ["gap", "fixed", "repeat", "fixed", "steady"],
        ):
            dev.sales(state["growth"], attempt(status), "Курс", None)
            self.assertEqual(dev.plan(state)[0]["trend"], trend)
        for _ in range(7):
            dev.sales(state["growth"], attempt("ok"), "Курс", None)
        row = dev.plan(state)[0]
        self.assertEqual(len(row["points"]), 6)
        self.assertEqual(row["errors"], 0)
        self.assertEqual(dev.notes(state), [])

    def client(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "test.sqlite"))
        c = self.enterContext(TestClient(app))
        c.post("/api/start", json={"name": "Лена", "experience": "До года"})
        return c

    def test_cross_session_family(self):
        c = self.client()
        code = c.post("/api/memory", json={"revision": 0}).json()["code"]
        turn = {"text": "А сообщения хватит?", "generated": False, "usage": None}
        self.enterContext(patch("backend.practice.parent_turn", return_value=turn))
        model = self.enterContext(patch("backend.practice.complete"))

        def send(text):
            rev = c.get("/api/state").json()["revision"]
            return c.post(
                "/api/reply", json={"topic": "process", "revision": rev, "text": text}
            ).json()

        for i, expected in enumerate(["gap", "repeat", "fixed"]):
            raw, stats = response()
            if i < 2:
                raw["checks"]["document"]["quote"] = "Передайте справку"
                raw["checks"]["recipient"] = {"status": "missing", "quote": ""}
            raw["checks"]["objection"] = {"status": "ok", "quote": "Сообщения мало"}
            raw["change"] = {"promise": "", "retraction": ""}
            model.return_value = (raw, stats)
            start = send(
                GOOD if i == 2 else "Передайте справку. Запишитесь на прокторинг."
            )
            self.assertEqual(
                len(start["development"]["sales"][0]["points"])
                if i
                else len(start["development"]["sales"]),
                i,
            )
            state = send("Сообщения мало")
            row = state["development"]["sales"][0]
            self.assertEqual(row["label"], "Получатель документа")
            self.assertEqual(row["trend"], expected)
            self.assertFalse(any(s["mastered"] for s in state["day"]["skills"]))
            self.assertEqual(state["attempts"], [])
            if i == 0:
                c.post("/api/logout", json={"revision": state["revision"]})
                restored = c.post("/api/resume", json={"code": code}).json()
                self.assertEqual(restored["development"], state["development"])
        self.assertEqual(row["points"][-1]["quote"], "куратору")
        self.assertEqual(state["development"]["marketing"], [])
        self.assertNotIn("growth", state)

    def test_marketing_requires_matching_evidence(self):
        c = self.client()
        model = self.enterContext(patch("backend.marketing.complete"))
        for i, trend in enumerate(["gap", "repeat", "fixed"]):
            title = "Памятка " + str(i)
            cta = "Скачать" if i == 2 else "Клик"
            model.return_value = (
                {
                    "quote": title,
                    "advice": "Добавь пользу",
                    "strength": "Кратко",
                    "rewrite": "Забрать памятку",
                    "checks": {
                        "cta": {"status": "ok" if i == 2 else "revise", "quote": cta},
                        "claim": {"status": "revise", "quote": cta},
                        "benefit": {"status": "ok", "quote": "Чужие слова"},
                    },
                },
                {},
            )
            result = c.post(
                "/api/campaign",
                json={
                    "revision": i,
                    "brief": "move",
                    "action": "review",
                    "title": title,
                    "body": "Переезд",
                    "cta": cta,
                },
            ).json()
            rows = result["development"]["marketing"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["trend"], trend)
            self.assertEqual(rows[0]["target"], "move")
            self.assertEqual(result["development"]["sales"], [])
