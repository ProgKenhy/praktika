from unittest import TestCase
from unittest.mock import patch
import httpx
from backend.model import ModelError, catalog, complete, failure


class ProbeTests(TestCase):
    def setUp(self):
        self.enterContext(
            patch(
                "backend.model.config",
                return_value={
                    "OPENAI_BASE_URL": "https://example.invalid/v1",
                    "LLM_MODEL": "mentor",
                    "OPENAI_API_KEY": "private",
                    "LLM_TIMEOUT_SECONDS": "5",
                },
            )
        )

    def test_listing_does_not_prove_inference(self):
        listing = httpx.Response(
            200, json={"data": [{"id": "mentor", "currently_available": True}]}
        )
        with patch("backend.model.httpx.get", return_value=listing):
            self.assertTrue(catalog()["currently_available"])
        response = httpx.Response(
            503,
            request=httpx.Request("POST", "https://example.invalid"),
            json={
                "error": {
                    "message": "private",
                    "code": "service_unavailable",
                    "retryable": True,
                }
            },
        )
        with patch("backend.model.httpx.post", return_value=response) as post:
            with self.assertRaises(ModelError) as err:
                complete("test", {})
            self.assertEqual(
                str(err.exception), "HTTP 503 service_unavailable retryable=True"
            )
            post.assert_called_once()

    def test_sanitized_errors(self):
        for body in ["private", '{"error":{"code":"private"}}', '{"error":null}']:
            self.assertEqual(str(failure(httpx.Response(502, text=body))), "HTTP 502")

    def test_recovery(self):
        response = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.invalid"),
            json={
                "choices": [{"message": {"content": '{"ok":true}'}}],
                "usage": {"total_tokens": 12},
            },
        )
        with patch("backend.model.httpx.post", return_value=response):
            answer, usage = complete("test", {})
            self.assertTrue(answer["ok"])
            self.assertEqual(usage["tokens"], 12)

    @patch("backend.model.time.sleep")
    def test_overload_bounded(self, sleep):
        response = httpx.Response(
            503,
            request=httpx.Request("POST", "https://example.invalid"),
            json={"error": {"code": "overloaded_error"}},
        )
        with patch("backend.model.httpx.post", return_value=response) as post:
            with self.assertRaises(ModelError):
                complete("test", {})
            self.assertEqual(post.call_count, 2)
            sleep.assert_called_once()
