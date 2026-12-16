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


def assessment(quote=FINAL, status="ok", *, guided=False):
    raw, usage = response()
    if not guided:
        raw["change"] = {"promise": "", "retraction": ""}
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
        self.grade.return_value = assessment(guided=True)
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
                self.grade.return_value = (
                    {"checks": checks, "change": {"promise": "", "retraction": ""}},
                    {"ms": 4},
                )
                with self.subTest(topic=topic, decision=decision, status=status):
                    r = evaluate(
                        topic,
                        "Вопрос",
                        "Можно" if decision == "agreed" else "Нельзя",
                        exchange={"first_reply": "правило", "text": "А для нас?"},
                    )
                    self.assertEqual(r["grade"], expected)

    def test_missing_objection_survives_transfer_until_independent_dialogue(self):
        def step(s, **args):
            return self.post("next", revision=s["revision"], **args)

        def reply(s, text):
            return self.post("reply", revision=s["revision"], text=text)

        self.grade.return_value = assessment("", "missing")
        review = reply(reply(self.begin(), GOOD), "Спасибо за вопрос.")
        self.assertTrue(review["skills"][0]["first_pass"])
        self.assertEqual(review["next"], "guided")
        self.grade.return_value = assessment(guided=True)
        guided = reply(step(review), GOOD + " " + FINAL)
        self.grade.return_value = response()
        current = step(reply(step(guided), GOOD))
        for keys in [("retake", "reason"), ("slot", "navigation")]:
            self.grade.return_value = (
                {"checks": {key: {"status": "ok", "quote": "пример"} for key in keys}},
                {"ms": 3},
            )
            current = step(reply(current, "пример"))
        self.assertEqual(current["stage"], "result")
        self.assertTrue(all(x["mastered"] for x in current["skills"]))
        self.assertEqual(current["objection"]["status"], "missing")
        self.assertEqual(current["objection"]["independent"], 1)
        retry = step(current, recheck="objection")
        self.assertTrue(retry["task"]["conversation"])
        self.assertNotEqual(retry["task"]["parent"], review["attempts"][0]["parent"])
        mid = reply(retry, GOOD)
        summary = step(mid)
        self.assertEqual(summary["objection"], current["objection"])
        retry = step(summary, recheck="objection")
        self.assertNotIn("exchange", retry["task"])
        self.grade.return_value = assessment(QUESTION)
        retry = step(reply(reply(retry, GOOD), FINAL))
        self.assertEqual(retry["task"]["exchange"]["first_reply"], GOOD)
        self.grade.return_value = assessment()
        summary = step(reply(retry, FINAL))
        self.assertEqual(summary["objection"]["independent"], 2)
        self.assertEqual(summary["objection"]["quote"], FINAL)
        self.assertEqual(summary["objection"]["status"], "ok")
        self.assertEqual(self.client.get("/api/state").json(), summary)
        self.assertEqual(
            self.client.post(
                "/api/next",
                json={"revision": summary["revision"], "recheck": "objection"},
            ).status_code,
            409,
        )

    def test_change_needs_evidence_in_each_turn(self):
        from backend.practice import evaluate

        original = "Хватит сообщения от тренера."
        correction = "Исправлюсь."
        for before, after, expected in [
            (original, "", "revise"),
            (original, correction, "pass"),
            (original, "Отзываю обещание", "unknown"),
            (FINAL, "", "unknown"),
            ("", correction, "unknown"),
        ]:
            with self.subTest(before=before, after=after):
                raw, usage = assessment()
                raw["change"] = {"promise": before, "retraction": after}
                self.grade.return_value = raw, usage
                r = evaluate(
                    "process",
                    "Вопрос",
                    (correction if after == correction else "") + GOOD + " " + FINAL,
                    exchange={"first_reply": original, "text": QUESTION},
                )
                self.assertEqual(r["grade"], expected)
                if expected == "pass":
                    self.assertEqual(r["feedback"][-1]["key"], "correction")
                    self.assertEqual(r["feedback"][-1]["quote"], correction)
                if expected == "revise":
                    gap = r["feedback"][-1]
                    self.assertEqual(
                        (gap["key"], gap["turn"], gap["quote"]),
                        ("contradiction", 1, original),
                    )
                    self.assertIn("два разных ответа", r["reaction"])

    def test_denial_is_not_a_retraction(self):
        from backend.practice import explicit_retraction

        for reply, expected in [
            ("Я ошиблась. Место обещать нельзя.", True),
            ("Отзываю своё обещание.", True),
            ("Мой предыдущий ответ был неверным.", True),
            ("Нет, дать гарантию не могу.", False),
            ("Я не ошибся, всё верно.", False),
            ("Вы ошиблись.", False),
            ("Если я ошибся, проверю.", False),
            ("Это не моя ошибка.", False),
        ]:
            with self.subTest(reply=reply):
                self.assertEqual(explicit_retraction(reply, reply), expected)
        self.assertFalse(explicit_retraction("Я не ошибся.", "ошибся"))

    def test_extra_on_different_turn_stays_visible(self):
        from backend.practice import evaluate

        raw, usage = assessment("Можно без справки", "wrong")
        raw["checks"]["extra"] = {
            "status": "wrong",
            "quote": "Можно без справки и без записи",
        }
        self.grade.return_value = raw, usage
        r = evaluate(
            "process",
            "Вопрос",
            "Можно без справки",
            exchange={
                "first_reply": GOOD + " Можно без справки и без записи",
                "text": QUESTION,
            },
        )
        self.assertEqual(r["feedback"][-1]["key"], "extra")
        self.assertEqual(r["feedback"][-1]["turn"], 1)

    def test_bad_change_metadata_cannot_override_direct_error(self):
        from backend.practice import evaluate

        raw, usage = assessment("Можно без справки", "wrong")
        raw["change"] = {"promise": "Можно без справки", "retraction": ""}
        self.grade.return_value = raw, usage
        r = evaluate(
            "process",
            "Вопрос",
            "Можно без справки",
            exchange={"first_reply": GOOD, "text": QUESTION},
        )
        self.assertEqual(r["grade"], "revise")
        self.assertNotIn("contradiction", [c["key"] for c in r["feedback"]])
