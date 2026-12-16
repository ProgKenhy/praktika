from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.dialogue import OBJECTIONS, parent_turn
from backend.model import ModelError
from backend.practice import ORDER
from tests.test_practice import GOOD, response

QUESTION = "Тренер готов написать сообщение, разве его недостаточно?"
FINAL = "Сообщения недостаточно, нужна справка или приказ."


def assessment(quote=FINAL, status="ok"):
    raw, usage = response()
    raw["checks"]["objection"] = {"status": status, "quote": quote}
    return raw, usage


class DialogueTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "test.sqlite"))
        self.client = self.enterContext(TestClient(app))
        self.parent = self.enterContext(
            patch(
                "backend.dialogue.complete",
                return_value=({"question": QUESTION}, {"ms": 1}),
            )
        )
        self.grade = self.enterContext(
            patch("backend.practice.complete", return_value=assessment())
        )

    def post(self, path, **body):
        result = self.client.post("/api/" + path, json=body)
        result.raise_for_status()
        return result.json()

    def begin(self):
        s = self.post("start", name="Тест", experience="До года")
        for choice in [1, 0, 2]:
            s = self.post("next", revision=s["revision"], choice=choice)
        self.assertTrue(s["can_converse"])
        return self.post("next", revision=s["revision"], conversation=True)

    def test_one_conversation_one_attempt(self):
        start = self.begin()
        s = self.post("reply", revision=start["revision"], text=GOOD)
        self.grade.assert_not_called()
        self.assertEqual(self.parent.call_args.args[1]["manager"], GOOD)
        self.assertEqual(s["task"]["exchange"]["text"], QUESTION)
        self.assertNotIn("exchange", s)
        self.assertNotIn("tips", s["task"])
        self.assertNotIn("skills", s)
        self.assertEqual(s["attempts"], [])
        self.assertEqual(self.client.get("/api/state").json(), s)
        conflict = self.client.post(
            "/api/reply", json={"revision": start["revision"], "text": GOOD}
        )
        self.assertEqual(conflict.status_code, 409)
        self.parent.assert_called_once()
        s = self.post("reply", revision=s["revision"], text=FINAL)
        self.assertEqual(self.grade.call_args.args[1]["first_reply"], GOOD)
        self.assertEqual(s["skills"][0]["independent"], 1)
        self.assertTrue(s["skills"][0]["mastered"])
        self.assertEqual(
            [x["turn"] for x in s["attempts"][0]["feedback"]], [1, 1, 1, 2]
        )
        task = self.post("next", revision=s["revision"])["task"]
        self.assertNotIn("conversation", task)

    def test_bad_evidence_does_not_change_question(self):
        s = self.post("reply", revision=self.begin()["revision"], text=GOOD)
        for quote in [QUESTION, GOOD]:
            self.grade.return_value = assessment(quote)
            r = self.post("reply", revision=s["revision"], text=FINAL)
            self.assertEqual(r["attempts"][-1]["grade"], "unknown")
            self.assertEqual(r["skills"][0]["independent"], 0)
            s = self.post("next", revision=r["revision"])
            self.assertEqual(s["task"]["exchange"]["text"], QUESTION)
        self.parent.assert_called_once()

    def test_outage_and_guided_retry(self):
        s = self.post("reply", revision=self.begin()["revision"], text=GOOD)
        self.grade.side_effect = ModelError("ReadTimeout")
        with self.assertLogs("backend.app", level="WARNING"):
            self.assertEqual(
                self.client.post(
                    "/api/reply", json={"revision": s["revision"], "text": FINAL}
                ).status_code,
                503,
            )
        self.assertEqual(self.client.get("/api/state").json(), s)
        self.grade.side_effect = None
        self.grade.return_value = assessment("Хватит сообщения", "wrong")
        r = self.post("reply", revision=s["revision"], text="Хватит сообщения")
        self.assertEqual(r["next"], "guided")
        guided = self.post("next", revision=r["revision"])
        self.assertEqual(guided["task"]["objection"], QUESTION)
        self.grade.return_value = assessment()
        r = self.post("reply", revision=guided["revision"], text=GOOD + " " + FINAL)
        self.assertNotIn("first_reply", self.grade.call_args.args[1])
        self.assertFalse(r["skills"][0]["mastered"])
        self.assertEqual(r["next"], "transfer")

    def test_parent_fallback_and_limits(self):
        for topic in ORDER:
            for bad in [
                "Правильно!",
                "Какая скидка?",
                "https://example.org/справка?",
                None,
            ]:
                self.parent.return_value = ({"question": bad}, {})
                turn = parent_turn(topic, "Вопрос", GOOD)
                self.assertEqual(turn["text"], OBJECTIONS[topic][0])
                self.assertFalse(turn["generated"])
        self.parent.side_effect = ModelError("HTTP 503")
        self.assertFalse(parent_turn("process", "Вопрос", GOOD)["generated"])
        self.parent.side_effect = ModelError("demo limit")
        with self.assertRaises(ModelError):
            parent_turn("process", "Вопрос", GOOD)

    def test_bad_format_retried_once_without_replaying_output(self):
        s = self.post("reply", revision=self.begin()["revision"], text=GOOD)
        invalid = ({"note": "untrusted output"}, {"ms": 2, "tokens": 7})
        raw, usage = assessment()
        self.grade.side_effect = [invalid, (raw, {**usage, "tokens": 9})]
        r = self.post("reply", revision=s["revision"], text=FINAL)
        self.assertEqual(len(r["attempts"]), 1)
        result = r["attempts"][0]
        self.assertEqual(result["grade"], "pass")
        self.assertEqual(
            result["usage"],
            {"format_retry": True, "ms": 3, "tokens": 16, "requests": 2},
        )
        self.assertNotIn("untrusted output", str(self.grade.call_args))
        self.parent.assert_called_once()

    def test_repeated_format_failure_preserves_dialogue(self):
        s = self.post("reply", revision=self.begin()["revision"], text=GOOD)
        self.grade.return_value = ({"checks": {}}, {"ms": 1})
        with self.assertLogs("backend.app", level="WARNING"):
            r = self.client.post(
                "/api/reply", json={"revision": s["revision"], "text": FINAL}
            )
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.grade.call_count, 2)
        self.assertEqual(self.client.get("/api/state").json(), s)

    def test_follow_up_stays_on_target(self):
        for topic, question, generated in [
            ("process", "А кому передать справку?", False),
            ("process", "А сообщение тренера заменит справку?", True),
            ("promise", "А вы точно оставите место на пятницу в 17:00?", True),
            ("promise", "А вы точно оставите место на пятницу в 19:00?", False),
        ]:
            with self.subTest(question=question):
                self.parent.return_value = ({"question": question}, {})
                self.assertEqual(
                    parent_turn(topic, "Вопрос", GOOD)["generated"], generated
                )

    def test_decision_is_mapped_by_server_and_requires_evidence(self):
        from backend.practice import evaluate

        for topic, keys in [
            ("product", ["retake", "reason"]),
            ("promise", ["slot", "navigation"]),
        ]:
            for decision, status, quote, expected in [
                ("declined", "ok", "Нельзя", "pass"),
                ("agreed", "wrong", "Можно", "revise"),
                ("agreed", "ok", "Можно", "unknown"),
                ("declined", "ok", "чужие слова", "unknown"),
                ("missing", "ok", "", "revise"),
            ]:
                checks = {key: {"status": status, "quote": "правило"} for key in keys}
                checks["objection"] = {"status": decision, "quote": quote}
                self.grade.return_value = ({"checks": checks}, {"ms": 4})
                with self.subTest(topic=topic, decision=decision, status=status):
                    r = evaluate(
                        topic,
                        "Вопрос",
                        "Можно" if decision == "agreed" else "Нельзя",
                        exchange={"first_reply": "правило", "text": "А для нас?"},
                    )
                    self.assertEqual(r["grade"], expected)
