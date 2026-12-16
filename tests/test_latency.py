"""Simulate slow upstream I/O on loopback. No provider keys or external traffic."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.app import app
from tests.test_practice import GOOD, response


class LatencyTests(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("backend.app.DB", Path(tmp) / "latency.sqlite"))
        self.client = self.enterContext(TestClient(app))
        self.started, self.release = Event(), Event()
        started, release = self.started, self.release
        self.calls = []
        calls = self.calls

        class Provider(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                calls.append(self.path)
                started.set()
                if not release.wait(5):
                    return
                content = json.dumps(response()[0])
                body = json.dumps(
                    {"choices": [{"message": {"content": content}}]}
                ).encode()
                try:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Provider))
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(release.set)
        self.cfg = {
            "OPENAI_BASE_URL": f"http://127.0.0.1:{server.server_port}",
            "LLM_MODEL": "test",
            "OPENAI_API_KEY": "fake",
            "LLM_TIMEOUT_SECONDS": "4",
        }
        self.enterContext(patch("backend.model.config", return_value=self.cfg))
        state = self.client.post(
            "/api/start", json={"name": "Тест", "experience": "До года"}
        ).json()
        for choice in [1, 0, 2, None]:
            state = self.client.post(
                "/api/next", json={"revision": state["revision"], "choice": choice}
            ).json()
        self.state = state

    def send(self):
        return self.client.post(
            "/api/reply", json={"revision": self.state["revision"], "text": GOOD}
        )

    def test_slow_duplicate_does_not_spend_second_request(self):
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.send)
            try:
                self.assertTrue(self.started.wait(2))
                self.assertEqual(self.client.get("/healthz").status_code, 200)
                with TestClient(app) as other:
                    self.assertEqual(other.get("/api/state").json(), {"stage": "intro"})
                self.assertEqual(self.client.get("/api/state").json(), self.state)
                self.assertEqual(self.send().status_code, 409)
            finally:
                self.release.set()
            result = future.result(timeout=3).json()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(result, self.client.get("/api/state").json())

    def test_read_timeout_and_manual_retry(self):
        self.cfg["LLM_TIMEOUT_SECONDS"] = "0.25"
        with self.assertLogs("backend.app", level="WARNING"):
            failure = self.send()
        self.assertEqual(failure.status_code, 503)
        self.assertTrue(self.started.is_set())
        self.assertEqual(self.client.get("/api/state").json(), self.state)
        self.release.set()
        result = self.send().json()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(result["attempts"][0]["grade"], "pass")

    def test_reset_during_inference_discards_late_result(self):
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.send)
            try:
                self.assertTrue(self.started.wait(2))
                self.client.delete("/api/state").raise_for_status()
            finally:
                self.release.set()
            self.assertEqual(future.result(timeout=3).status_code, 409)
        self.assertEqual(self.client.get("/api/state").json(), {"stage": "intro"})
