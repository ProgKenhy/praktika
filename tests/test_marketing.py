from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import app


class MarketingTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "studio.sqlite"))
        self.client = self.enterContext(TestClient(app))
        self.start = self.client.post(
            "/api/start", json={"name": "Лена", "experience": "До года"}
        ).json()
        self.model = self.enterContext(patch("backend.marketing.complete"))
        self.result = {
            "quote": "Переезд",
            "strength": "Есть тема",
            "advice": "Уточни срок",
            "rewrite": "Смена школы за неделю?",
        }
        self.model.return_value = (self.result, {})

    def send(self, revision, **args):
        data = {
            "brief": "move",
            "title": "Переезд",
            "body": "Нужна памятка?",
            "cta": "Скачать",
            "revision": revision,
            "action": "review",
            **args,
        }
        return self.client.post("/api/campaign", json=data)

    def state(self):
        return self.client.get("/api/state").json()

    def test_isolated_drafts_and_versions(self):
        self.assertEqual(len(self.start["briefs"]), 3)
        self.assertEqual(self.send(0, action="save", body="").status_code, 200)
        self.assertEqual(self.send(0).status_code, 409)
        self.assertEqual(self.send(1, body=" ").status_code, 422)
        self.model.assert_not_called()
        self.assertEqual(self.send(1).status_code, 200)
        self.assertEqual(self.send(2).status_code, 409)
        self.assertEqual(self.model.call_count, 1)
        for i in range(2, 5):
            self.assertEqual(self.send(i, title=f"Переезд {i}").status_code, 200)
        self.assertEqual(
            self.model.call_args.args[1]["previous"]["draft"]["title"], "Переезд 3"
        )
        self.send(5, action="save", brief="sport")
        after = self.state()
        self.assertEqual(len(after["campaigns"]["move"]["versions"]), 3)
        self.assertEqual(after["campaigns"]["sport"]["versions"], [])
        for key in ["attempts", "answers", "stage"]:
            self.assertEqual(self.start[key], after[key])
        self.client.delete("/api/state")
        self.assertNotIn("campaigns", self.state())

    def test_quote_and_brief(self):
        self.assertEqual(self.send(0, brief="other").status_code, 422)
        self.result["quote"] = "Чужая цитата"
        self.assertEqual(self.send(0).status_code, 503)
        self.assertEqual(self.state(), self.start)
