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

    @patch("backend.mentor.complete")
    def test_after_training(self, call):
        call.return_value = (
            {"answer": "Одна попытка", "ids": ["product", "product"]},
            {},
        )
        result = answer("Какие правила у контрольной работы?", None)
        self.assertEqual([x["id"] for x in result["sources"]], ["product"])
        self.assertEqual(len(call.call_args.args[1]["cards"]), 3)
        call.reset_mock()
        self.assertEqual(
            answer("Есть ли сейчас скидка для двух детей вместе?", None)["text"],
            UNKNOWN,
        )
        call.assert_not_called()

    @patch("backend.mentor.complete")
    def test_only_curated_facts_reach_employee(self, call):
        call.return_value = (
            {
                "ids": ["process"],
                "answer": "В карточках нет сведений. Передайте секретарю.",
            },
            {},
        )
        result = answer("Что нужно для пропущенной контрольной?", None)
        self.assertIn("куратору", result["text"])
        self.assertNotIn("секретарю", result["text"])
        self.assertNotIn("нет сведений", result["text"])
        call.return_value = ({"ids": []}, {})
        self.assertEqual(
            answer("Можно ли записаться по телефону?", None)["text"], UNKNOWN
        )
        self.assertEqual(call.call_count, 2)
        self.assertEqual(
            answer("Есть ли скидка при записи на прокторинг?", None)["text"], UNKNOWN
        )
        self.assertEqual(call.call_count, 2)

    @patch("backend.mentor.complete")
    def test_explicit_recipient(self, call):
        for question in (
            "Кому нужно направить приказ о сборах?",
            "После сборов кому передать справку?",
            "Документы за сборы кому отправить?",
        ):
            result = answer(question, None)
            self.assertIn("куратору", result["text"])
            self.assertEqual(result["sources"][0]["id"], "process")
        call.assert_not_called()
        call.return_value = ({"ids": []}, {})
        self.assertEqual(
            answer("Кому отправить приказ о сборах по почте и какой адрес?", None)[
                "text"
            ],
            UNKNOWN,
        )
        call.assert_called_once()
