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

    def decide(self, state, role, option):
        return self.c.post(
            "/api/decision",
            json=dict(
                revision=state["revision"],
                date=state["day"]["date"],
                role=role,
                option=option,
            ),
        )

    def test_decisions_are_scoped_and_expire(self):
        day = self.start["day"]
        key = day["stories"]["sales"]["pair"][1]
        self.assertEqual(self.decide(self.start, "sales", "handoff").status_code, 409)
        self.assertEqual(self.decide(self.start, "marketing", key).status_code, 409)
        state = self.decide(self.start, "sales", key).json()
        self.assertEqual(state, self.state())
        self.assertEqual(state["day"]["stories"]["sales"]["target"], key)
        self.assertEqual(
            day["stories"]["marketing"], state["day"]["stories"]["marketing"]
        )
        self.assertEqual(self.decide(self.start, "sales", key).status_code, 409)
        self.clock.return_value += timedelta(days=1)
        self.assertEqual(self.decide(state, "sales", key).status_code, 409)
        self.assertEqual(self.state()["day"]["stories"]["sales"]["log"], [])

    def test_draft_then_second_or_review(self):
        a, b = self.start["day"]["stories"]["marketing"]["pair"]
        data = dict(
            action="save", brief=a, title="Проба", body="", cta="Читать", revision=0
        )

        def submit(**kwargs):
            return self.c.post("/api/campaign", json={**data, **kwargs}).json()["day"][
                "stories"
            ]["marketing"]

        self.assertEqual(submit()["phase"], "start")
        data.update(body="Содержание")
        self.assertEqual(submit(revision=1)["phase"], "fork")
        self.assertEqual(
            self.decide(self.state(), "marketing", "next").json()["day"]["stories"][
                "marketing"
            ]["target"],
            b,
        )
        self.assertEqual(submit(revision=3, brief=b)["phase"], "closed")
        self.assertEqual(self.state()["day"]["stories"]["sales"]["log"], [])
        self.clock.return_value += timedelta(days=1)
        data.update(brief=b, title="Новая проба")
        self.assertEqual(submit(revision=4)["phase"], "fork")
        self.assertEqual(
            self.decide(self.state(), "marketing", "review").json()["day"]["stories"][
                "marketing"
            ]["target"],
            b,
        )
        with patch("backend.app.assess", return_value={"advice": "Добавь пользу"}):
            result = submit(revision=6, action="review")
        self.assertEqual(result["phase"], "closed")
        self.assertEqual(result["log"][-1]["text"], "Добавь пользу")

    def test_family_fork_requires_success(self):
        from backend import shift

        for option in ("next", "handoff"):
            data = {"attempts": []}
            a, b = workday.dashboard(data)["stories"]["sales"]["pair"]
            for result in ("exchange", "unknown", "revise"):
                workday.observe(data, "sales", a, result, "Уточни")
                self.assertEqual(shift.view(data["day"], "sales")["options"], [])
            workday.observe(data, "sales", a, "pass")
            day = data["day"]
            self.assertTrue(shift.decide(day, "sales", option, workday.LOCAL))
            if option == "next":
                self.assertEqual(shift.view(day, "sales")["target"], b)
                workday.observe(data, "sales", b, "pass")
            self.assertEqual(shift.view(day, "sales")["phase"], "closed")
            self.assertFalse(shift.decide(day, "sales", option, workday.LOCAL))
            self.assertEqual(day["done"], [])

    def test_sales_choices_change_next_day(self):
        from backend import shift

        for branch in ("next", "handoff", "rehearse"):
            data = {"attempts": []}
            a, b = workday.dashboard(data)["stories"]["sales"]["pair"]
            workday.observe(data, "sales", a, "pass")
            self.assertTrue(shift.decide(data["day"], "sales", branch, workday.LOCAL))
            if branch == "next":
                workday.observe(data, "sales", b, "pass")
            elif branch == "rehearse":
                self.assertEqual(
                    workday.dashboard(data)["tomorrow"]["sales"]["task"], "live"
                )
                workday.observe(data, "sales", "live", "finish")
            plan = workday.dashboard(data)["tomorrow"]["sales"]
            expected = "live" if branch == "next" else b
            self.assertEqual(plan["task"], expected)
            self.clock.return_value += timedelta(days=1)
            day = workday.dashboard(data)
            self.assertEqual(day["carry"], {"sales": plan})
            self.assertEqual(day["sales"][0], expected)
            self.assertEqual(len(set(day["sales"])), 3)
            self.assertEqual(day["done"], [])
            self.assertFalse(any(s["mastered"] for s in day["skills"]))
            workday.record(data, expected)
            self.clock.return_value += timedelta(days=1)
            self.assertEqual(workday.dashboard(data)["carry"], {})

    def test_headline_then_review_across_midnight(self):
        a, b = self.start["day"]["stories"]["marketing"]["pair"]

        def save(title, body):
            current = self.state()
            return self.c.post(
                "/api/campaign",
                json=dict(
                    revision=current["revision"],
                    brief=a,
                    title=title,
                    body=body,
                    cta="Открыть",
                    action="save",
                ),
            ).json()

        first = save("Привет", "Как дела?")
        self.assertEqual(self.decide(first, "marketing", "headline").status_code, 200)
        same = save("ПРИВЕТ", "Новый текст")
        self.assertEqual(same["day"]["stories"]["marketing"]["phase"], "headline")
        saved = save("Вопрос семьи", "Новый текст")
        self.assertEqual(saved["day"]["stories"]["marketing"]["phase"], "closed")
        plan = saved["day"]["tomorrow"]["marketing"]
        self.assertEqual(plan["task"], "review-" + a)
        self.clock.return_value += timedelta(days=1)
        nextday = self.state()
        self.assertEqual(nextday, self.state())
        self.assertEqual(nextday["day"]["carry"], {"marketing": plan})
        self.assertEqual(nextday["day"]["marketing"][0], "review-" + a)
        self.assertEqual(len({t.split("-")[1] for t in nextday["day"]["marketing"]}), 3)
        self.assertEqual(nextday["campaigns"][a]["draft"]["title"], "Вопрос семьи")
        self.assertEqual(self.decide(saved, "marketing", b).status_code, 409)
        self.c.delete("/api/state")
        self.assertEqual(self.state(), {"stage": "intro"})

    def test_followup_can_be_done_early(self):
        from backend import shift

        state = {"attempts": []}
        a, b = workday.dashboard(state)["stories"]["sales"]["pair"]
        workday.observe(state, "sales", a, "pass")
        shift.decide(state["day"], "sales", "handoff", workday.LOCAL)
        workday.observe(state, "sales", b, "exchange", "Подскажи")
        self.assertTrue(workday.dashboard(state)["tomorrow"]["sales"])
        workday.observe(state, "sales", b, "pass")
        self.assertIsNone(workday.dashboard(state)["tomorrow"]["sales"])

    def test_pending_survives_other_role_and_expires(self):
        state = {"attempts": []}
        a, b = workday.dashboard(state)["stories"]["marketing"]["pair"]
        workday.observe(state, "marketing", a, "draft")
        workday.observe(state, "marketing", b, "draft")
        plan = workday.dashboard(state)["tomorrow"]["marketing"]
        self.assertEqual(plan["task"], "review-" + b)
        self.clock.return_value += timedelta(days=1)
        workday.record(state, "mentor")
        self.clock.return_value += timedelta(days=2)
        self.assertEqual(workday.dashboard(state)["carry"], {"marketing": plan})
        self.clock.return_value += timedelta(days=5)
        self.assertEqual(workday.dashboard(state)["carry"], {})
