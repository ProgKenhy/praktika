"""Small server-only adapter. No SDK debug logs, redirection or environment export."""

import json
import os
import re
import time
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

FIELDS = ("OPENAI_BASE_URL", "OPENAI_API_KEY", "LLM_MODEL", "LLM_TIMEOUT_SECONDS")


class ModelError(Exception):
    @property
    def category(self):
        # Log only fixed labels, even if an adapter includes raw provider text.
        label = str(self)
        status = re.match(r"HTTP [45][0-9]{2}\b", label)
        if status:
            return status.group()
        if label in {
            "truncated",
            "empty content",
            "invalid assessment",
            "invalid criteria",
            "invalid extra",
            "format",
            "JSONDecodeError",
            "ReadTimeout",
            "ConnectTimeout",
            "ConnectError",
            "OpenRouter limit",
            "demo limit",
            "budget unavailable",
            "settings",
            "endpoint",
            "free models only",
            "KeyError",
            "IndexError",
            "TypeError",
            "AttributeError",
        }:
            return label
        return "other"


ROUTER = "https://openrouter.ai/api/v1"
FREE_MODEL = "nvidia/nemotron-3.5-super-vl:free"
BUDGET = Path(__file__).resolve().parents[1] / "data" / "openrouter.sqlite"


def reserve_request():
    reserve_slot(BUDGET, 50, "OpenRouter limit")


def reserve_slot(path, limit, error):
    """Atomic rolling limit across processes. Even failed requests consume a slot."""
    try:
        path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE IF NOT EXISTS calls (at REAL NOT NULL)")
            now = time.time()
            conn.execute("DELETE FROM calls WHERE at<=?", (now - 86400,))
            if conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0] >= limit:
                raise ModelError(error)
            conn.execute("INSERT INTO calls VALUES (?)", (now,))
    except (sqlite3.Error, OSError):
        raise ModelError("budget unavailable") from None


def config():
    path = Path(os.environ.get("PRAKTIKA_ENV", ".env")).expanduser()
    values = dotenv_values(path, interpolate=False) if path.is_file() else {}
    cfg = {key: values.get(key) if path.is_file() else os.getenv(key) for key in FIELDS}
    cfg["OPENROUTER_API_KEY"] = os.getenv("OPENROUTER_API_KEY") or values.get(
        "OPENROUTER_API_KEY"
    )
    if os.getenv("PRAKTIKA_PROFILE") == "openrouter":
        cfg.update(
            OPENAI_BASE_URL=ROUTER,
            OPENAI_API_KEY=cfg["OPENROUTER_API_KEY"],
            LLM_MODEL=FREE_MODEL,
        )
    if os.getenv("PRAKTIKA_PROFILE") == "eval":
        for field, suffix in zip(FIELDS[:3], ("BASE_URL", "API_KEY", "MODEL")):
            cfg[field] = values.get("EVAL_LLM_" + suffix)
    if override := os.getenv("PRAKTIKA_MODEL"):
        cfg["LLM_MODEL"] = override
    if not all(cfg[key] for key in FIELDS[:3]):
        raise ModelError("settings")
    url = urlsplit(cfg["OPENAI_BASE_URL"])
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.query
        or url.fragment
    ):
        raise ModelError("endpoint")
    return cfg


def failure(response):
    # Never include raw provider messages, request URLs or headers in errors.
    known = {
        "overloaded_error",
        "service_unavailable",
        "invalid_api_key",
        "key_limit_exceeded",
        "insufficient_quota",
        "model_not_found",
        "rate_limit_exceeded",
        "upstream_error",
        "upstream_timeout",
    }
    label = f"HTTP {response.status_code}"
    try:
        error = response.json().get("error", {})
        code = error.get("code") or error.get("type")
        if isinstance(code, str) and code in known:
            label += " " + code
        if isinstance(error.get("retryable"), bool):
            label += f" retryable={error['retryable']}"
    except (ValueError, AttributeError):
        pass
    return ModelError(label)


def catalog():
    cfg = config()
    try:
        response = httpx.get(
            cfg["OPENAI_BASE_URL"].rstrip("/") + "/models",
            headers={"Authorization": "Bearer " + cfg["OPENAI_API_KEY"]},
            timeout=10,
            trust_env=False,
        )
        if not response.is_success:
            raise failure(response)
        models = response.json()["data"]
        selected = next((m for m in models if m["id"] == cfg["LLM_MODEL"]), None)
        available = selected.get("currently_available") if selected else None
        return {
            "listed": selected is not None,
            "currently_available": available if isinstance(available, bool) else None,
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ModelError(type(exc).__name__) from None


def complete(instruction, data, *, max_tokens=900):
    cfg = config()
    payload = {
        "model": cfg["LLM_MODEL"],
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "max_tokens": max_tokens,
        "stream": False,
    }
    start = time.monotonic()
    try:
        public = bool(os.getenv("PRAKTIKA_ORIGIN"))
        fallback_key = None if public else cfg.get("OPENROUTER_API_KEY")
        endpoint = cfg["OPENAI_BASE_URL"].rstrip("/")
        key = cfg["OPENAI_API_KEY"]
        for attempt in range(2):
            if urlsplit(endpoint).hostname == "openrouter.ai":
                if not payload["model"].endswith(":free"):
                    raise ModelError("free models only")
                if payload["model"] == FREE_MODEL:
                    payload.update(
                        temperature=0,
                        reasoning={"enabled": False},
                        max_tokens=max(850, max_tokens),
                    )
                reserve_request()
            if public:
                reserve_slot(
                    Path(os.environ["PRAKTIKA_DB"]).with_name("demo-budget.sqlite"),
                    30,
                    "demo limit",
                )
            result = httpx.post(
                endpoint + "/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json=payload,
                timeout=min(float(cfg["LLM_TIMEOUT_SECONDS"] or 30), 45),
                trust_env=False,
            )
            if (
                endpoint == ROUTER
                or attempt
                or result.status_code not in (500, 503)
                or "Retry-After" in result.headers
            ):
                break
            error = str(failure(result))
            if fallback_key and endpoint != ROUTER and "retryable=False" not in error:
                key = fallback_key
                endpoint = ROUTER
                payload = {**payload, "model": FREE_MODEL}
                continue
            if error not in {
                "HTTP 503 overloaded_error",
                "HTTP 503 overloaded_error retryable=True",
            }:
                break
            time.sleep(1.5)
        result.raise_for_status()
        body = result.json()
        choice = body["choices"][0]
        if choice.get("finish_reason") in ("length", "max_tokens"):
            raise ModelError("truncated")
        content = choice["message"].get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelError("empty content")
        output = content.strip()
        if output.startswith("```"):
            output = output.split("\n", 1)[1].removesuffix("```").strip()
        obj = json.loads(output)
        if not isinstance(obj, dict):
            raise ModelError("format")
        return obj, {
            "model": payload["model"],
            "requests": attempt + 1,
            "ms": round((time.monotonic() - start) * 1000),
            "tokens": (body.get("usage") or {}).get("total_tokens"),
        }
    except httpx.HTTPStatusError as exc:
        raise failure(exc.response) from None
    except (
        httpx.HTTPError,
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise ModelError(type(exc).__name__) from None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--catalog",
        action="store_true",
        help="Проверить только наличие модели, без генерации",
    )
    args = parser.parse_args()
    try:
        print("GET /models", catalog(), flush=True)
    except ModelError as error:
        print("GET /models", error, flush=True)
        if args.catalog:
            raise SystemExit(1)
    if args.catalog:
        raise SystemExit(0)
    started = time.monotonic()
    try:
        answer, usage = complete(
            'Верни только JSON {"ok":true}', {"test": "Проверка связи"}, max_tokens=64
        )
        if answer.get("ok") is not True:
            raise ModelError("unexpected answer")
        print("OK", usage)
    except ModelError as error:
        raise SystemExit(
            f"POST /chat/completions {error} ({time.monotonic() - started:.2f}s)"
        )
