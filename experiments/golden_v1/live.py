"""OpenAI-compatible adapter using the existing workspace .env."""

import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


def complete(prompt, *, timeout=120, on_usage=None):
    config = {}
    path = Path(__file__).resolve().parents[3] / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            key, _, value = line.strip().removeprefix("export ").partition("=")
            if key in {"LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"}:
                config[key] = value.strip().strip("\"'")
    config.update(os.environ)
    body = {
        "model": config["LLM_MODEL"],
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
    }
    request = Request(
        config["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + config["LLM_API_KEY"],
        },
    )
    with urlopen(request, timeout=timeout) as response:
        data = json.load(response)
        if on_usage is not None:
            on_usage(data.get("usage") or {})
        return data["choices"][0]["message"]["content"]
