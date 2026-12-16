from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app
from tests.test_practice import GOOD, response


class InboxTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "inbox.db"))
        self.client = self.enterContext(TestClient(app))

    def test_isolated_dialogues(self):
        c = self.client
        self.assertEqual(c.get("/api/library").status_code, 401)
        start = c.post(
            "/api/start", json={"name": "Лена", "experience": "До года"}
        ).json()
        self.assertEqual(len(start["inbox"]), 3)
        self.assertEqual(len(c.get("/api/library").json()), 3)

        def send(topic, rev, text):
            return c.post(
                "/api/reply", json={"topic": topic, "revision": rev, "text": text}
            )

        turn = {"text": "А сообщения хватит?", "generated": False, "usage": None}
        with patch("backend.practice.parent_turn", return_value=turn) as generate:
            self.assertEqual(send("process", 0, GOOD).status_code, 200)
            self.assertEqual(send("product", 0, "Нет").status_code, 409)
            self.assertEqual(send("product", 1, "Нет").status_code, 200)
            self.assertEqual(generate.call_count, 2)
        state = c.get("/api/state").json()
        self.assertEqual(state["inbox"][0]["exchange"]["first_reply"], GOOD)
        self.assertEqual(state["inbox"][1]["exchange"]["first_reply"], "Нет")
        self.assertNotIn("exchange", state)
        self.assertEqual(
            c.post(
                "/api/question",
                json={
                    "text": "Кому передать справку со сборов?",
                    "workspace": True,
                    "revision": 2,
                },
            ).status_code,
            200,
        )
        c.post("/api/next", json={"revision": 2, "choice": 1})
        raw, stats = response()
        raw["checks"]["objection"] = {"status": "ok", "quote": "Сообщения мало"}
        raw["change"] = {"promise": "", "retraction": ""}
        with patch("backend.practice.complete", return_value=(raw, stats)):
            state = send("process", 3, "Сообщения мало").json()
        self.assertEqual(state["inbox"][0]["last"]["grade"], "pass")
        self.assertNotIn("exchange", state["inbox"][0])
        self.assertIn("exchange", state["inbox"][1])
        self.assertEqual(state["attempts"], [])
        self.assertIn("process", state["day"]["done"])
        self.assertEqual(state["answers"], [1])
        self.assertEqual(c.get("/api/state").json(), state)
        c.delete("/api/state")
        self.assertEqual(c.get("/api/state").json(), {"stage": "intro"})
