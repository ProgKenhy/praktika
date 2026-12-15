from unittest import TestCase
from unittest.mock import patch
from backend.mentor import answer, ModelError, UNKNOWN


class MentorTests(TestCase):
    @patch("backend.mentor.complete")
    def test_unknown(self, call):
        self.assertEqual(answer("Есть ли скидка?", "product")["text"], UNKNOWN)
        call.assert_not_called()

    @patch("backend.mentor.complete")
    def test_evidence(self, call):
        call.return_value = ({"answer": "Куратору", "ids": ["process"]}, {})
        result = answer("Кому отдать справку?", "product")
        self.assertIn("куратору", result["sources"][0]["rule"])
        call.return_value = ({"answer": "Куратору", "ids": ["missing"]}, {})
        with self.assertRaises(ModelError):
            answer("Кому отдать справку?", "product")

    @patch("backend.mentor.complete", side_effect=ModelError("HTTP 503"))
    def test_cards_on_outage(self, call):
        result = answer("Кому отдать справку?", "product")
        self.assertIn("ИИ не ответил", result["text"])
        self.assertIn("куратору", result["sources"][0]["rule"])
        self.assertIsNone(result["usage"])
