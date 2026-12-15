"""Probe a demo you control. Only --live sends a synthetic reply for grading."""

import argparse
from urllib.parse import urlsplit
import httpx


def check(origin, live):
    url = urlsplit(origin)
    if not url.hostname or url.username or origin != "https://" + url.netloc:
        raise ValueError("Expected HTTPS origin without path")
    with httpx.Client(
        base_url=origin, headers={"Origin": origin}, timeout=65, trust_env=False
    ) as client:

        def request(method, path, **kwargs):
            result = client.request(method, path, **kwargs)
            result.raise_for_status()
            return result

        if request("GET", "/healthz").json() != {"ok": True}:
            raise RuntimeError("Storage unavailable")
        if "Практика" not in request("GET", "/").text:
            raise RuntimeError("Unexpected landing page")
        for path in ("/app.js", "/evidence.js", "/style.css"):
            request("GET", path)
        if request("GET", "/api/state").json() != {"stage": "intro"}:
            raise RuntimeError("Expected a fresh session")
        print("HTTPS, UI, storage and fresh session OK", flush=True)
        if not live:
            return
        try:
            state = request(
                "POST", "/api/start", json={"name": "Тест", "experience": "До года"}
            ).json()
            for choice in [1, 0, 2, None]:
                state = request(
                    "POST",
                    "/api/next",
                    json={"revision": state["revision"], "choice": choice},
                ).json()
            if state["stage"] != "practice":
                raise RuntimeError("Practice unavailable")
            result = request(
                "POST",
                "/api/reply",
                json={
                    "revision": state["revision"],
                    "text": "Передайте куратору справку со сборов. Затем сыну нужно записаться на прокторинг.",
                },
            ).json()
            attempt = result["attempts"][-1]
            print(attempt["grade"], attempt["usage"])
            if (
                attempt["grade"] != "pass"
                or request("GET", "/api/state").json() != result
            ):
                raise RuntimeError("Unexpected grade or lost state")
        finally:
            if "praktika_session" in client.cookies:
                request("DELETE", "/api/state")
        if request("GET", "/api/state").json() != {"stage": "intro"}:
            raise RuntimeError("Reset failed")
        print("Live reply, persistence and reset OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    check(args.origin, args.live)
