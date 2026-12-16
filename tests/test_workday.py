from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.app import app
from backend import workday


class WorkdayTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "day.sqlite"))
        self.clock = self.enterContext(
            patch("backend.workday.today", return_value=date(2026, 12, 16))
        )
        self.c = self.enterContext(TestClient(app))
        self.start = self.c.post(
            "/api/start",
            json={"name": "Лена", "experience": "До года", "role": "marketing"},
        ).json()

    def state(self):
        return self.c.get("/api/state").json()

    def test_change_only_one_task(self):
        day = self.start["day"]
        task = day["sales"][0]
        body = dict(task=task, role="sales", revision=0, date=day["date"])
        changed = self.c.post("/api/swap", json=body).json()
        self.assertEqual(self.state(), changed)
        self.assertNotIn(task, changed["day"]["sales"])
        self.assertEqual(day["sales"][1:], changed["day"]["sales"][1:])
        self.assertEqual(day["marketing"], changed["day"]["marketing"])
        self.assertEqual(self.c.post("/api/swap", json=body).status_code, 409)
        self.clock.return_value += timedelta(days=1)
        body.update(revision=1, task=changed["day"]["sales"][0])
        self.assertEqual(self.c.post("/api/swap", json=body).status_code, 409)
        self.assertNotEqual(day["marketing"], self.state()["day"]["marketing"])

    def test_reset_only_today(self):
        day = self.start["day"]
        task = day["marketing"][0]
        brief = task.split("-")[1]
        data = dict(
            action="save", brief=brief, revision=0, title="Проба", body="", cta="Читать"
        )
        self.c.post("/api/campaign", json=data)
        self.assertEqual(self.state()["day"]["done"], [])
        data.update(revision=1, body="Текст")
        self.c.post("/api/campaign", json=data)
        self.assertEqual(self.state()["day"]["done"], [task])
        self.assertEqual(
            self.c.post(
                "/api/swap",
                json=dict(revision=2, role="marketing", task=task, date=day["date"]),
            ).status_code,
            409,
        )
        self.clock.return_value += timedelta(days=1)
        self.assertIn(brief, self.state()["campaigns"])
        data.update(revision=2)
        self.c.post("/api/campaign", json=data)
        self.assertEqual(self.state()["day"]["done"], [])

    def test_profile_is_scoped(self):
        self.assertEqual(self.start["role"], "marketing")
        body = dict(name="Анна", revision=0, role="sales")
        self.assertEqual(self.c.post("/api/profile", json=body).status_code, 200)
        self.assertEqual(self.state()["name"], "Анна")
        self.assertEqual(self.state()["role"], "sales")
        self.assertEqual(self.state()["day"], self.start["day"])
        with TestClient(app) as visitor:
            self.assertEqual(visitor.post("/api/profile", json=body).status_code, 401)

    def test_events_do_not_prove_skill(self):
        state = {"attempts": []}
        workday.record(state, "live", "mentor", "live")
        self.assertEqual(workday.dashboard(state)["done"], ["live", "mentor"])
        self.assertFalse(any(s["mastered"] for s in workday.dashboard(state)["skills"]))
