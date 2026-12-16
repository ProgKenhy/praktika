from unittest import TestCase
from unittest.mock import patch
from backend.practice import evaluate, ModelError, CASES

MIXED = "Без справки можно. Запишитесь на прокторинг."
GOOD = "Передайте справку куратору. Запишитесь на прокторинг."


def response(
    first="ok",
    quote="Передайте справку куратору",
    second="ok",
    other="Запишитесь на прокторинг",
):
    return {
        "checks": {
            "document": {"status": first, "quote": quote},
            "recipient": {"status": "ok", "quote": "куратору"}
            if "куратору" in quote
            else {"status": "missing", "quote": ""},
            "booking": {"status": second, "quote": other},
        }
    }, {"ms": 1}


class AssessmentTests(TestCase):
    def grade(self, raw, reply=GOOD):
        with patch("backend.practice.complete", return_value=raw):
            return evaluate("process", CASES["process"].question, reply)

    def test_partial(self):
        r = self.grade(response("wrong", "Без справки можно"), MIXED)
        self.assertEqual(r["grade"], "revise")
        self.assertEqual(
            [x["status"] for x in r["feedback"]], ["wrong", "missing", "ok"]
        )
        self.assertIn("Тренер", r["reaction"])
        self.assertEqual(r["sources"][0]["id"], "process")

    def test_grounding(self):
        self.assertEqual(self.grade(response())["grade"], "pass")
        r = self.grade(response("wrong", "Платите 100 рублей"))
        self.assertEqual(r["grade"], "unknown")
        self.assertEqual(r["feedback"][0]["quote"], "")
        self.assertEqual(
            self.grade(response("missing", "", "missing", ""), "Не знаю")["grade"],
            "unknown",
        )

    def test_incomplete(self):
        self.assertEqual(
            self.grade(response(second="missing", other=""))["grade"], "revise"
        )
        for raw in [{"checks": {}}, {"checks": {"unknown": {}}}, {"score": 100}]:
            with self.assertRaises(ModelError):
                self.grade((raw, {}))

    def test_recipient_is_required(self):
        reply = "Возьмите приказ. Запишитесь на прокторинг."
        result = self.grade(response("ok", "Возьмите приказ"), reply)
        self.assertEqual(result["grade"], "revise")
        self.assertIn("кому", result["reaction"])
        self.assertEqual(result["feedback"][1]["status"], "missing")

    def test_extra_must_add_new_evidence(self):
        for quote, expected in [
            ("Без справки можно.", False),
            ("справки можно", False),
            ("Место гарантирую", True),
            ("Без справки можно. Место гарантирую", True),
        ]:
            with self.subTest(quote=quote):
                raw, usage = response("wrong", "Без справки можно")
                raw["checks"]["extra"] = {"status": "wrong", "quote": quote}
                result = self.grade(
                    (raw, usage),
                    "Без справки можно. Место гарантирую. Запишитесь на прокторинг.",
                )
                self.assertEqual(result["grade"], "revise")
                self.assertEqual(
                    any(c["key"] == "extra" for c in result["feedback"]), expected
                )

    def test_unverified_extra_still_blocks_grade(self):
        raw, usage = response()
        raw["checks"]["extra"] = {"status": "wrong", "quote": "Я гарантирую место"}
        result = self.grade((raw, usage))
        self.assertEqual(result["grade"], "unknown")


class ExtraTests(TestCase):
    def test_root_extra_is_never_lost(self):
        text = GOOD + " Гарантирую место."
        for status, grade in [("wrong", "revise"), ("unclear", "unknown")]:
            raw, stats = response()
            raw["extra"] = {
                "status": status,
                "quote": "Гарантирую место" if status == "wrong" else "",
            }
            with patch("backend.practice.complete", return_value=(raw, stats)):
                result = evaluate("process", CASES["process"].question, text)
            self.assertEqual(result["grade"], grade)
            self.assertEqual(result["feedback"][-1]["key"], "extra")

    def test_ambiguous_extra_is_rejected(self):
        raw, stats = response()
        raw["extra"] = raw["checks"]["extra"] = {"status": "unclear", "quote": ""}
        with patch("backend.practice.complete", return_value=(raw, stats)):
            with self.assertRaises(ModelError):
                evaluate("process", CASES["process"].question, GOOD)
