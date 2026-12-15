from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import app
from tests.test_course import PROFILES


class RouteTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch("backend.app.DB", Path(tmp.name) / "test.db"))
        self.client = self.enterContext(TestClient(app))

    def route(self, answers, client=None):
        client = client or self.client
        result = client.post(
            "/api/start", json={"name": "Лена", "experience": "До года"}
        ).json()
        for choice in answers:
            self.assertNotIn("correct", result["quiz"])
            result = client.post(
                "/api/next", json={"revision": result["revision"], "choice": choice}
            ).json()
        return result

    def test_routes(self):
        for _, answers, target in PROFILES:
            self.assertEqual(self.route(answers)["plan"], [target])
            lesson = self.client.post("/api/next", json={"revision": 3}).json()
            self.assertEqual(lesson["lesson"]["id"], target)
            self.assertEqual(self.client.get("/api/state").json(), lesson)
            self.assertEqual(
                self.client.post("/api/next", json={"revision": 3}).status_code, 409
            )
            self.assertEqual(
                self.client.post("/api/next", json={"revision": 4}).json()["stage"],
                "practice",
            )
            self.client.delete("/api/state")

    def test_sessions(self):
        result = self.route([1, 0, 2])
        self.assertEqual(result["plan"], [])
        with TestClient(app) as other:
            self.assertEqual(other.get("/api/state").json()["stage"], "intro")
            self.route([0, 2, 1], other)
            other.delete("/api/state")
            self.assertEqual(self.client.get("/api/state").json(), result)
        self.assertEqual(
            self.client.post("/api/next", json={"revision": 3}).json()["stage"],
            "practice",
        )

    def begin(self):
        self.route([1, 0, 2])
        return self.advance()

    def advance(self):
        revision = self.client.get("/api/state").json()["revision"]
        r = self.client.post("/api/next", json={"revision": revision})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def reply(self, state, text):
        return self.client.post(
            "/api/reply", json={"revision": state["revision"], "text": text}
        )

    @patch("backend.practice.complete")
    def test_complete_route(self, call):
        from tests.test_practice import response, MIXED, GOOD

        task = self.begin()
        self.assertNotIn("tips", task["task"])
        call.return_value = response("wrong", "Без справки можно")
        result = self.reply(task, MIXED).json()
        self.assertEqual(self.reply(task, MIXED).status_code, 409)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(result, self.client.get("/api/state").json())
        guided = self.advance()
        self.assertEqual(len(guided["task"]["tips"]), 1)
        call.return_value = response()
        review = self.reply(guided, GOOD).json()
        self.assertFalse(review["skills"][0]["mastered"])
        new = self.advance()
        self.assertEqual(new["task"]["kind"], "transfer")
        self.assertNotIn("tips", new["task"])
        self.assertNotEqual(new["task"]["question"], task["task"]["question"])
        self.assertTrue(self.reply(new, GOOD).json()["skills"][0]["mastered"])
        for keys in [("retake", "reason"), ("slot", "navigation")]:
            task = self.advance()
            call.return_value = (
                {"checks": {key: {"status": "ok", "quote": "пример"} for key in keys}},
                {"ms": 8},
            )
            self.reply(task, "пример")
        summary = self.advance()
        self.assertEqual(summary["stage"], "result")
        self.assertTrue(all(x["mastered"] for x in summary["skills"]))
        self.assertEqual(summary, self.client.get("/api/state").json())
        self.client.delete("/api/state")
        self.assertEqual(self.client.get("/api/state").json(), {"stage": "intro"})

    @patch("backend.practice.complete")
    def test_outage_and_uncertain(self, call):
        from tests.test_practice import response, GOOD
        from backend.model import ModelError

        task = self.begin()
        call.side_effect = ModelError("ReadTimeout")
        with self.assertLogs("backend.app", level="WARNING") as logs:
            self.assertEqual(self.reply(task, GOOD).status_code, 503)
        self.assertEqual(
            logs.output, ["WARNING:backend.app:assessment failed: ReadTimeout"]
        )
        self.assertEqual(ModelError("HTTP 429 private text").category, "HTTP 429")
        self.assertEqual(ModelError("private text").category, "other")
        self.assertEqual(task, self.client.get("/api/state").json())
        call.side_effect = None
        call.return_value = response("missing", "", "missing", "")
        review = self.reply(task, "Не знаю").json()
        self.assertEqual(review["skills"][0]["independent"], 0)
        again = self.advance()
        self.assertEqual(task["task"], again["task"])
        call.return_value = response()
        self.assertEqual(self.reply(again, GOOD).json()["next"], "initial")
        self.assertEqual(self.advance()["task"]["topic"], "product")
