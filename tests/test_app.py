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
