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

    def test_unusable_generation(self):
        for reason, content, category in [
            ("length", None, "truncated"),
            ("max_tokens", "{}", "truncated"),
            ("stop", None, "empty content"),
        ]:
            response = httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.invalid"),
                json={
                    "choices": [
                        {"finish_reason": reason, "message": {"content": content}}
                    ]
                },
            )
            with patch("backend.model.httpx.post", return_value=response) as post:
                with self.assertRaises(ModelError) as err:
                    complete("test", {})
                self.assertEqual(err.exception.category, category)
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

    def test_http500_fallback_once(self):
        request = httpx.Request("POST", "https://example.invalid")
        outage = httpx.Response(500, request=request, json={})
        from backend.model import config

        config()["OPENROUTER_API_KEY"] = "test-secondary"
        with (
            patch("backend.model.reserve_request") as reserve,
            patch("backend.model.httpx.post", return_value=outage) as post,
        ):
            with self.assertRaises(ModelError):
                complete("test", {})
            self.assertEqual(post.call_count, 2)
            reserve.assert_called_once()

    def test_budget_and_fallback(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from backend.model import reserve_request, config

        request = httpx.Request("POST", "https://example.invalid")
        outage = httpx.Response(
            503, request=request, json={"error": {"code": "overloaded_error"}}
        )
        ok = httpx.Response(
            200, request=request, json={"choices": [{"message": {"content": "{}"}}]}
        )
        config()["OPENROUTER_API_KEY"] = "test-secondary"
        with (
            TemporaryDirectory() as tmp,
            patch("backend.model.BUDGET", Path(tmp) / "limit.sqlite"),
            patch("backend.model.httpx.post", side_effect=[outage, ok]) as post,
        ):
            _, usage = complete("test", {})
            first, second = post.call_args_list
            self.assertEqual(first.kwargs["headers"]["Authorization"], "Bearer private")
            self.assertEqual(
                second.kwargs["headers"]["Authorization"], "Bearer test-secondary"
            )
            self.assertEqual(
                second.args[0], "https://openrouter.ai/api/v1/chat/completions"
            )
            self.assertTrue(usage["model"].endswith(":free"))
            for _ in range(49):
                reserve_request()
            with self.assertRaises(ModelError):
                reserve_request()


class RouterProfileTests(TestCase):
    def test_isolated_router(self):
        from backend.model import config, ROUTER, FREE_MODEL

        with patch.dict(
            "os.environ",
            {
                "PRAKTIKA_PROFILE": "openrouter",
                "PRAKTIKA_ENV": "/nonexistent",
                "OPENROUTER_API_KEY": "test",
                "OPENAI_API_KEY": "primary",
            },
            clear=True,
        ):
            settings = config()
            self.assertEqual(settings["OPENAI_API_KEY"], "test")
            self.assertEqual(settings["LLM_MODEL"], FREE_MODEL)
            self.assertEqual(settings["OPENAI_BASE_URL"], ROUTER)
