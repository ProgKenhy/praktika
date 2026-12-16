from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app


class CoachTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "coach.sqlite"))
        self.client = self.enterContext(TestClient(app))
        self.start = self.client.post(
            "/api/start", json={"name": "Лена", "experience": "До года"}
        ).json()
        self.call = self.enterContext(patch("backend.coach.complete"))

    def send(self, action, text="", output=None, code=200, **extra):
        self.call.return_value = (output, {})
        data = {
            "action": action,
            "text": text,
            "revision": self.state()["revision"],
            **extra,
        }
        res = self.client.post("/api/coach", json=data)
        self.assertEqual(res.status_code, code, res.text)
        if code == 200:
            self.assertEqual(res.json(), self.state())
        return res.json()

    def state(self):
        return self.client.get("/api/state").json()

    def create(self):
        self.send(
            "create",
            "Трудный разговор",
            {"text": "Можно пересдать?", "parent": "Олег", "topic": "product"},
        )

    def test_followup_is_private_and_resettable(self):
        reply = {"text": "Только одна попытка.", "refs": ["product"]}
        self.send("ask", "Как ответить?", reply)
        self.send("ask", "А короче?", reply)
        ctx = self.call.call_args.args[1]
        self.assertEqual(ctx["history"][0]["mentor"], reply["text"])
        self.assertNotIn("name", ctx)
        with TestClient(app) as visitor:
            self.assertEqual(visitor.get("/api/state").json(), {"stage": "intro"})
        self.send("forget")
        self.assertNotIn("coach", self.state())

    def test_no_invented_sources_or_irrelevant_prices(self):
        self.send("ask", "Стоимость обучения?", None)
        self.call.assert_not_called()
        before = self.state()
        self.send("ask", "Ещё?", {"text": "Ага", "refs": ["private"]}, 503)
        self.assertEqual(before, self.state())

    def test_free_turns_no_course_credit_and_grounded_review(self):
        self.create()
        self.send("create", code=409)
        self.send("finish", code=422)
        for i in range(3):
            self.send("say", f"Реплика {i}", {"text": "Может быть?"})
        self.assertEqual(len(self.call.call_args.args[1]["turns"]), 2)
        self.send(
            "ask",
            "Что сказать?",
            {"text": "Объясни правило.", "refs": ["product"]},
            source="live",
        )
        self.assertEqual(self.call.call_args.args[1]["situation"]["count"], 3)
        review = {
            "text": "Объясни причину",
            "focus": "Отказ",
            "quote": "Можно пересдать?",
        }
        before = self.state()
        self.send("finish", "Нет", review, 503)
        self.assertEqual(before, self.state())
        review["quote"] = "Нет"
        after = self.send("finish", "Нет", review)
        self.assertNotIn("scene", after["coach"])
        self.assertIn("live", after["day"]["done"])
        self.assertEqual(after["coach"]["archive"][0]["review"], review)
        for key in ["attempts", "answers", "stage", "plan"]:
            self.assertEqual(after[key], self.start[key])
        self.send(
            "create",
            "Ещё одна пересдача",
            {"parent": "Ира", "text": "А ещё раз?", "topic": "product"},
        )
        self.assertEqual(self.call.call_args.args[1]["previous"][0]["focus"], "Отказ")
        self.send("discard")
        self.assertEqual(len(self.state()["coach"]["archive"]), 1)

    def test_revision_and_bounds(self):
        self.create()
        self.send("say", "Старое", revision=0, code=409)
        self.assertEqual(self.call.call_count, 1)
        for i in range(14):
            self.send("say", str(i), {"text": "Понятно"})
        scene = self.state()["coach"]["scene"]
        self.assertEqual(scene["count"], 14)
        self.assertEqual(len(scene["turns"]), 12)
        self.client.delete("/api/state")
        self.assertEqual(self.state(), {"stage": "intro"})

    def test_auto_rotation_survives_discard(self):
        for topic, tag, line in [
            ("process", "Ира", "Сын пропустил контрольную из-за сборов."),
            ("product", "Лев", "Можно изменить оценку за написанную работу?"),
            ("promise", "Яна", "Подтвердите время на субботу."),
        ]:
            self.send("create", "", {"parent": tag, "topic": topic, "text": line})
            self.assertEqual(self.call.call_args.args[1]["target"], topic)
            self.send("discard")
        self.send(
            "create",
            "Снова про сборы",
            {
                "parent": "Олег",
                "topic": "process",
                "text": "Сын пропустил контрольную из-за сборов!",
            },
        )
        self.assertEqual(self.call.call_args.args[1]["target"], "process")
        self.assertTrue(self.state()["coach"]["scene"]["prepared"])

    def test_bad_promise_uses_distinct_prepared_scenario(self):
        self.send(
            "create",
            "Хочу запись",
            {"parent": "Ева", "topic": "promise", "text": "А можно без надзора?"},
        )
        scene = self.state()["coach"]["scene"]
        self.assertTrue(scene["prepared"])
        self.assertNotIn("надзор", scene["opening"]["text"])
        self.send(
            "finish",
            "Проверим расписание",
            {"quote": "Проверим", "focus": "Расписание", "text": "Без гарантий"},
        )
        self.assertEqual(list(self.call.call_args.args[1]["rules"]), ["promise"])
        self.assertIsInstance(self.call.call_args.args[1]["opening"], str)

    def test_explicit_time_takes_priority(self):
        self.send(
            "create",
            "Только четверг 14:30",
            {"parent": "Ева", "topic": "process", "text": "Сын был на сборах."},
        )
        self.assertEqual(self.call.call_args.args[1]["target"], "promise")
        self.assertEqual(self.state()["coach"]["scene"]["opening"]["topic"], "promise")

        self.assertIn(
            "четверг 14:30", self.state()["coach"]["scene"]["opening"]["text"]
        )

    def test_bad_review_format_is_retried_only_once(self):
        self.create()
        self.call.reset_mock()
        self.call.side_effect = [
            ({"text": "недостаточно"}, {}),
            (
                {
                    "quote": "Привет",
                    "text": "Нужно ответить на вопрос.",
                    "focus": "Ответ",
                },
                {},
            ),
        ]
        self.send("finish", "Привет")
        self.assertEqual(self.call.call_count, 2)
        self.assertNotIn("недостаточно", str(self.call.call_args))
