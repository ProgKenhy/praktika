from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, db, allow_inference, HTTPException, COOKIE
from backend.coach import context


class MemoryTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "memory.sqlite"))
        self.clock = self.enterContext(
            patch("backend.workday.today", return_value=date(2026, 12, 17))
        )
        self.c = self.enterContext(TestClient(app))
        self.other = self.enterContext(TestClient(app))

    def start(self):
        return self.c.post(
            "/api/start", json={"name": "Лена", "experience": "До года"}
        ).json()

    def enable(self):
        self.start()
        return self.c.post("/api/memory", json={"revision": 0}).json()["code"]

    def test_restore_progress_decisions_and_drafts(self):
        code = self.enable()
        self.c.post("/api/next", json={"revision": 1, "choice": 1})
        self.c.post(
            "/api/decision",
            json={
                "revision": 2,
                "date": "2026-12-17",
                "role": "sales",
                "option": "process",
            },
        )
        last = self.c.post(
            "/api/campaign",
            json={
                "revision": 3,
                "brief": "lab",
                "action": "save",
                "title": "Свет",
                "body": "Спектр",
                "cta": "Записаться",
            },
        ).json()
        self.assertEqual(len(last["decisions"]), 2)
        self.assertNotIn(code, str(last))
        with db() as conn:
            self.assertNotIn(
                code, str(conn.execute("SELECT * FROM memories").fetchall())
            )
        self.assertEqual(
            self.other.post("/api/resume", json={"code": "Лена"}).status_code, 401
        )
        self.clock.return_value = date(2026, 12, 18)
        resumed = self.other.post("/api/resume", json={"code": code}).json()
        self.assertEqual(resumed["answers"], [1])
        self.assertEqual(resumed["day"]["sales"][0], "process")
        self.assertEqual(resumed["campaigns"], last["campaigns"])
        self.assertEqual(resumed["decisions"], last["decisions"])
        self.assertEqual(len(context(resumed)["decisions"]), 1)
        self.assertNotIn("Лена", str(context(resumed)))
        self.assertNotIn(code, str(context(resumed)))
        self.assertEqual(self.c.get("/api/state").json(), {"stage": "intro"})
        self.assertEqual(
            self.other.post("/api/resume", json={"code": code}).status_code, 409
        )

    def test_rotation_logout_delete_and_replay(self):
        code = self.enable()
        rotated = self.c.post("/api/memory", json={"revision": 1}).json()
        self.assertEqual(
            self.other.post("/api/resume", json={"code": code}).status_code, 401
        )
        code = rotated["code"]
        old = self.c.cookies.get(COOKIE)
        self.assertEqual(
            self.c.post("/api/logout", json={"revision": 1}).status_code, 409
        )
        self.assertEqual(
            self.c.post("/api/logout", json={"revision": 2}).status_code, 200
        )
        self.c.cookies.set(COOKIE, old)
        self.assertEqual(self.c.get("/api/state").json(), {"stage": "intro"})
        self.assertEqual(self.c.delete("/api/state?revision=2").status_code, 409)
        state = self.other.post("/api/resume", json={"code": code}).json()
        self.assertEqual(self.other.delete("/api/state").status_code, 409)
        self.assertEqual(
            self.other.delete(
                "/api/state?revision=" + str(state["revision"])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.c.post("/api/resume", json={"code": code}).status_code, 401
        )

    def test_local_expiry(self):
        code = self.enable()
        with db() as conn:
            conn.execute("UPDATE memories SET session_end=0")
        self.assertEqual(self.c.get("/api/state").json(), {"stage": "intro"})
        self.assertTrue(
            self.c.post("/api/resume", json={"code": code}).json()["persistent"]
        )
        with db() as conn:
            conn.execute("UPDATE memories SET expires=0")
        self.assertEqual(self.c.get("/api/state").json(), {"stage": "intro"})
        self.assertEqual(
            self.c.post("/api/resume", json={"code": code}).status_code, 401
        )

    def test_public_quota_and_expiry(self):
        origin = "https://demo.example.org"
        self.enterContext(patch("backend.app.ORIGIN", origin))
        self.c = self.enterContext(
            TestClient(app, base_url=origin, headers={"Origin": origin})
        )
        code = self.enable()
        for _ in range(12):
            allow_inference(self.c.cookies.get(COOKIE))
        self.c.post("/api/logout", json={"revision": 1})
        self.c.post("/api/resume", json={"code": code})
        with self.assertRaises(HTTPException):
            allow_inference(self.c.cookies.get(COOKIE))
        with db() as conn:
            conn.execute("UPDATE demo_sessions SET expires=0")
        self.assertEqual(self.c.get("/api/state").json(), {"stage": "intro"})
        self.assertTrue(
            self.c.post("/api/resume", json={"code": code}).json()["persistent"]
        )
        allow_inference(self.c.cookies.get(COOKIE))
