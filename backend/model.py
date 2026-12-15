"""Small server-only adapter. No SDK debug logs, redirection or environment export."""

import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

FIELDS = ("OPENAI_BASE_URL", "OPENAI_API_KEY", "LLM_MODEL", "LLM_TIMEOUT_SECONDS")


class ModelError(Exception):
    pass


def config():
    path = Path(os.environ.get("PRAKTIKA_ENV", ".env")).expanduser()
    values = dotenv_values(path, interpolate=False) if path.is_file() else {}
    cfg = {key: values.get(key) if path.is_file() else os.getenv(key) for key in FIELDS}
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


def complete(instruction, data):
    cfg = config()
    payload = {
        "model": cfg["LLM_MODEL"],
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "max_tokens": 900,
        "stream": False,
    }
    start = time.monotonic()
    try:
        result = httpx.post(
            cfg["OPENAI_BASE_URL"].rstrip("/") + "/chat/completions",
            headers={"Authorization": "Bearer " + cfg["OPENAI_API_KEY"]},
            json=payload,
            timeout=min(float(cfg["LLM_TIMEOUT_SECONDS"] or 30), 45),
            trust_env=False,
        )
        result.raise_for_status()
        body = result.json()
        output = body["choices"][0]["message"]["content"].strip()
        if output.startswith("```"):
            output = output.split("\n", 1)[1].removesuffix("```").strip()
        obj = json.loads(output)
        if not isinstance(obj, dict):
            raise ModelError("format")
        return obj, {
            "ms": round((time.monotonic() - start) * 1000),
            "tokens": (body.get("usage") or {}).get("total_tokens"),
        }
    except httpx.HTTPStatusError as exc:
        raise ModelError(f"status {exc.response.status_code}") from None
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
    try:
        answer, usage = complete(
            'Верни только JSON {"ok":true}', {"test": "Проверка связи"}
        )
        if answer.get("ok") is not True:
            raise ModelError("unexpected answer")
        print("OK", config()["LLM_MODEL"], usage)
    except ModelError as error:
        raise SystemExit(str(error))
