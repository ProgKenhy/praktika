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
            self.assertIn("workshop", lesson)
            self.assertNotIn("handbook", lesson)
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
        self.assertNotIn("workshop", task)
        self.assertNotIn("handbook", task)
        self.assertEqual(
            self.client.post(
                "/api/question",
                json={"revision": task["revision"], "text": "Как ответить?"},
            ).status_code,
            409,
        )
        call.return_value = response("wrong", "Без справки можно")
        result = self.reply(task, MIXED).json()
        self.assertEqual(self.reply(task, MIXED).status_code, 409)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(result, self.client.get("/api/state").json())
        guided = self.advance()
        self.assertEqual(len(guided["task"]["tips"]), 2)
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
        self.assertEqual(len(summary["handbook"]), 3)
        with patch(
            "backend.mentor.complete",
            return_value=({"answer": "Куратору", "ids": ["process"]}, {}),
        ):
            answer = self.client.post(
                "/api/question",
                json={"revision": summary["revision"], "text": "Кому отдать приказ?"},
            ).json()
        self.assertEqual(answer["sources"][0]["id"], "process")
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

    def test_weak_topics_first(self):
        self.route([0, 0, 1])
        self.assertEqual(self.advance()["lesson"]["id"], "product")
        self.assertEqual(self.advance()["lesson"]["id"], "promise")
        practice = self.advance()
        self.assertEqual(practice["practice_order"], ["product", "promise", "process"])
        self.assertEqual(practice["task"]["topic"], "product")
        self.assertEqual(practice["task"]["number"], 1)
        self.assertEqual(
            self.client.post(
                "/api/next",
                json={"revision": practice["revision"], "recheck": "process"},
            ).status_code,
            409,
        )

    @patch("backend.practice.complete")
    def test_recheck_only_failed_skill(self, call):
        from tests.test_practice import response, GOOD

        task = self.begin()
        for kind in ("initial", "guided", "transfer"):
            self.assertEqual(task["task"]["kind"], kind)
            call.return_value = (
                response(second="missing", other="") if kind != "guided" else response()
            )
            text = "Передайте справку куратору" if kind != "guided" else GOOD
            self.reply(task, text).raise_for_status()
            task = self.advance()
        for keys in [("retake", "reason"), ("slot", "navigation")]:
            call.return_value = (
                {"checks": {key: {"status": "ok", "quote": "пример"} for key in keys}},
                {"ms": 8},
            )
            self.reply(task, "пример").raise_for_status()
            task = self.advance()
        self.assertEqual(task["stage"], "result")
        self.assertIn("прокторинг", task["skills"][0]["focus"][0])

        def retry(summary, topic="process"):
            return self.client.post(
                "/api/next", json={"revision": summary["revision"], "recheck": topic}
            )

        self.assertEqual(retry(task, "product").status_code, 409)
        r = retry(task).json()
        self.assertNotIn("tips", r["task"])
        self.assertEqual(r, self.client.get("/api/state").json())
        self.assertEqual(retry(task).status_code, 409)
        self.assertEqual(self.advance()["attempts"], task["attempts"])
        r = retry(self.client.get("/api/state").json()).json()
        call.return_value = response("missing", "", "missing", "")
        self.reply(r, "Не знаю").raise_for_status()
        again = self.advance()
        self.assertEqual(again["task"], r["task"])
        call.return_value = response(second="missing", other="")
        self.reply(again, "Передайте справку куратору").raise_for_status()
        r2 = retry(self.advance()).json()
        self.assertNotEqual(r2["task"]["question"], r["task"]["question"])
        call.return_value = response()
        self.reply(r2, GOOD).raise_for_status()
        final = self.advance()
        self.assertEqual(final["stage"], "result")
        skill = final["skills"][0]
        self.assertTrue(skill["mastered"])
        self.assertEqual(skill["fixed"], ["Следующий шаг"])
        self.assertFalse(skill["first_pass"])
        self.assertEqual(skill["independent"], 4)
        self.assertEqual(final["skills"][1:], task["skills"][1:])
        self.assertEqual(retry(final).status_code, 409)
