"""Local brief generation using Ollama's non-streaming chat API."""

import json
from dataclasses import asdict
from http.client import HTTPConnection, HTTPException

from showcase.core.llm import LLMResult, Message, Price, Usage

DEFAULT_LOCAL_MODEL = "qwen2.5:3b"


def _request_error(status: int, body: bytes, model: str) -> str:
    # Do not copy server text into job.json. It may contain parts of the request.
    prefix = f"Ollama HTTP {status}."
    if status == 404:
        return f"{prefix} Check the model name with ollama list or run ollama pull {model}."
    if b"token repeat limit" in body.lower():
        return f"{prefix} Generation hit the token repeat limit. Try a different local model."
    if status in {429, 503}:
        return f"{prefix} The model server is busy. Retry when capacity is available."
    return f"{prefix} Check the local Ollama server logs."


def _token_count(data: dict, key: str) -> int:
    count = data.get(key, 0)
    if type(count) is not int or count < 0:
        raise ValueError("Invalid Ollama token count")
    return count


class OllamaClient:
    price = Price(0, 0)

    def __init__(self, model: str = DEFAULT_LOCAL_MODEL, host: str = "127.0.0.1",
                 *, response_schema: dict | None = None):
        if host not in {"127.0.0.1", "localhost", "ollama"}:
            raise ValueError("SHOWCASE_OLLAMA_HOST must be 127.0.0.1, localhost or ollama")
        self.response_schema = response_schema
        self.host = host
        self.model = model

    def complete(self, messages: list[Message], *, max_tokens: int = 2048) -> LLMResult:
        payload = {
            "model": self.model, "stream": False, "format": self.response_schema or "json",
            "messages": [asdict(m) for m in messages],
            "options": {"temperature": 0, "num_predict": max_tokens},
        }
        conn = HTTPConnection(self.host, 11434, timeout=180)
        try:
            conn.request("POST", "/api/chat", json.dumps(payload),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(_request_error(response.status, response.read(4096), self.model))
            body = response.read(4_000_001)
            if len(body) > 4_000_000:
                raise ValueError("Ollama chat response exceeds 4 MB")
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("Unexpected Ollama chat response")
            if data.get("done") is False or data.get("done_reason") == "length":
                raise ValueError("Incomplete Ollama generation. Check context and token limits.")
            content = data["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Ollama returned empty content")
            usage = Usage(_token_count(data, "prompt_eval_count"), _token_count(data, "eval_count"))
            return LLMResult(content, self.model, usage)
        except (HTTPException, OSError) as exc:
            raise ValueError("Cannot reach Ollama. Check the service on port 11434.") from exc
        except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Unexpected Ollama chat response") from exc
        finally:
            conn.close()
