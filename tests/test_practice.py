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
        self.assertEqual([x["status"] for x in r["feedback"]], ["wrong", "ok"])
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
