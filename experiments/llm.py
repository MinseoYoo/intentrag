"""Chat Completions adapter for the LLMMultiSelector experiment."""

import json
import os
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from llama_index.core.llms import CompletionResponse, CustomLLM, LLMMetadata
from pydantic import PrivateAttr

DEFAULT_ENV = Path(__file__).resolve().parents[2] / "velopers-weekly" / ".env"
FIELDS = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")


def settings():
    # Keep key and host from the same configuration source.
    if os.getenv("LLM_API_KEY"):
        values = {name: os.getenv(name, "") for name in FIELDS}
    else:
        file = Path(os.getenv("INTENTRAG_ENV_FILE", str(DEFAULT_ENV)))
        values = {}
        if file.is_file():
            for line in file.read_text().splitlines():
                k, sep, v = line.strip().removeprefix("export ").partition("=")
                if sep and k.strip() in FIELDS:
                    values[k.strip()] = v.strip().strip("'\"")
    if not values.get("LLM_API_KEY") or not values.get("LLM_MODEL"):
        raise RuntimeError("Configure LLM_MODEL and LLM_API_KEY together.")
    base = urlsplit(values.get("LLM_BASE_URL") or "https://api.openai.com/v1")
    if (
        base.scheme != "https"
        or not base.hostname
        or base.username
        or base.query
        or base.fragment
    ):
        raise ValueError("Expected HTTPS API base URL")
    return base, values["LLM_MODEL"], values["LLM_API_KEY"]


class ApiModel(CustomLLM):
    _raw = PrivateAttr(default="")
    _usage = PrivateAttr(default_factory=dict)
    _base = PrivateAttr()
    _name = PrivateAttr()
    _key = PrivateAttr()

    _limit = PrivateAttr(default=None)

    def __init__(self, *, max_completion_tokens=None):
        super().__init__()
        self._limit = max_completion_tokens
        self._base, self._name, self._key = settings()

    @property
    def metadata(self):
        return LLMMetadata(model_name=self._name)

    def complete(self, prompt, **kwargs):
        self._raw = ""
        self._usage = {}
        if not kwargs.get("verbatim", False):
            prompt = prompt.replace("{{", "{").replace("}}", "}")
        payload = {
            "model": self._name,
            "messages": [{"role": "user", "content": prompt}],
        }
        if self._limit is not None:
            payload["max_completion_tokens"] = self._limit
        body = json.dumps(payload)
        conn = HTTPSConnection(self._base.hostname, self._base.port, timeout=60)
        try:
            conn.request(
                "POST",
                self._base.path.rstrip("/") + "/chat/completions",
                body,
                {
                    "Authorization": f"Bearer {self._key}",
                    "Content-Type": "application/json",
                },
            )
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"LLM API HTTP {response.status}")
            data = json.loads(response.read())
        finally:
            conn.close()
        usage = data.get("usage") or {}
        self._usage = {
            "input": usage.get("prompt_tokens"),
            "output": usage.get("completion_tokens"),
        }
        self._raw = data["choices"][0]["message"]["content"] or ""
        return CompletionResponse(text=self._raw)

    def stream_complete(self, prompt, **kwargs):
        yield self.complete(prompt, **kwargs)
