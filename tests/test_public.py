from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from backend.app import app, db, allow_inference, HTTPException
from backend.model import complete, ModelError

ORIGIN = "https://demo.example.org"


class PublicTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        path = Path(tmp) / "demo.sqlite"
        self.enterContext(patch("backend.app.DB", path))
        self.enterContext(patch("backend.app.ORIGIN", ORIGIN))
        self.enterContext(
            patch.dict(
                "os.environ", {"PRAKTIKA_DB": str(path), "PRAKTIKA_ORIGIN": ORIGIN}
            )
        )
        self.client = self.enterContext(
            TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
        )

    def test_isolation(self):
        c = self.client
        self.assertEqual(c.get("/healthz").json(), {"ok": True})
        self.assertEqual(c.get("/.env").status_code, 404)
        self.assertEqual(
            c.get("/api/state", headers={"Host": "other.example"}).status_code, 403
        )
        self.assertEqual(
            c.post(
                "/api/start", headers={"Origin": "https://other.example"}
            ).status_code,
            403,
        )
        self.assertEqual(c.post("/api/start", content="x" * 8200).status_code, 413)
        response = c.post("/api/start", json={"name": "Тест", "experience": "До года"})
        self.assertEqual(response.status_code, 200)
        for field in ("Secure", "HttpOnly", "SameSite=strict"):
            self.assertIn(field, response.headers["set-cookie"])
        sid = c.cookies.get("praktika_session")
        for _ in range(12):
            allow_inference(sid)
        with self.assertRaises(HTTPException) as ctx:
            allow_inference(sid)
        self.assertEqual(ctx.exception.status_code, 429)
        with db() as conn:
            conn.execute("UPDATE demo_sessions SET expires=0")
        self.assertEqual(c.get("/api/state").json(), {"stage": "intro"})

    def test_budget(self):
        cfg = {
            "OPENAI_BASE_URL": "https://example.invalid",
            "OPENAI_API_KEY": "test",
            "OPENROUTER_API_KEY": "unused",
            "LLM_MODEL": "test",
            "LLM_TIMEOUT_SECONDS": "1",
        }
        response = httpx.Response(
            503, request=httpx.Request("POST", "https://example.invalid"), json={}
        )
        with (
            patch("backend.model.config", return_value=cfg),
            patch("backend.model.httpx.post", return_value=response) as post,
        ):
            for _ in range(30):
                with self.assertRaisesRegex(ModelError, "HTTP 503"):
                    complete("test", {})
            with self.assertRaisesRegex(ModelError, "demo limit"):
                complete("test", {})
            self.assertEqual(post.call_count, 30)
