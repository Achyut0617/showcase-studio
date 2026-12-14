"""Google Gemini adapter for ``LLMClient`` (D-001: plain Python, Gemini API free tier).

Talks to the Gemini REST API with the standard library only, so the app still has no
runtime dependencies. The API key travels in a header, never in the URL, and never
appears in an error message.

Free-tier calls cost nothing, but ``price`` is the model's paid-tier list price: the
usage log then shows what a job would cost with billing on, and the per-job budget cap
keeps working if billing is ever switched on.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from showcase.core.llm import LLMResult, Message, Price, Usage

API_BASE = "https://generativelanguage.googleapis.com/v1beta"

DEFAULT_MODEL = "gemini-3.5-flash-lite"

# USD per million tokens on the paid tier (output includes thinking tokens), read from
# Google's pricing page on 2026-12-14. Free-tier use of these models costs nothing.
KNOWN_PRICES: dict[str, Price] = {
    "gemini-3.5-flash-lite": Price(0.30, 2.50),
    "gemini-3.1-flash-lite": Price(0.25, 1.50),
    "gemini-2.5-flash-lite": Price(0.10, 0.40),
}

# Busy or rate-limited (free tier: requests per minute): worth waiting and trying again.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_WAIT_S = 60.0


class GeminiError(Exception):
    """The Gemini API refused the call or gave no usable reply."""


@dataclass(frozen=True)
class HttpReply:
    status: int
    headers: Mapping[str, str]
    body: bytes


# (url, headers, body, timeout_s) -> reply. Raises OSError when the network fails.
Transport = Callable[[str, dict[str, str], bytes, float], HttpReply]


def urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> HttpReply:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return HttpReply(resp.status, dict(resp.headers.items()), resp.read())
    except urllib.error.HTTPError as exc:  # 4xx/5xx still carry Google's JSON error body
        return HttpReply(exc.code, dict(exc.headers.items()) if exc.headers else {}, exc.read())


def _to_request(messages: list[Message], max_tokens: int) -> dict:
    system = [m.content for m in messages if m.role == "system"]
    contents = [
        {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
        for m in messages
        if m.role != "system"
    ]
    if not contents:
        raise ValueError("Gemini needs at least one user message")
    body: dict = {"contents": contents, "generationConfig": {"maxOutputTokens": max_tokens}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system)}]}
    return body


def _error_message(reply: HttpReply) -> tuple[str, str]:
    """Google's error ``status`` and ``message`` from a failed reply, if it sent them."""
    try:
        err = json.loads(reply.body)["error"]
        return str(err.get("status", "")), str(err.get("message", "")).strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", reply.body[:200].decode("utf-8", "replace").strip()


def _retry_delay(reply: HttpReply | None, attempt: int) -> float:
    """How long to wait: Retry-After or Google's RetryInfo when given, else 2, 4, 8 ... s."""
    if reply is not None:
        for name, value in reply.headers.items():
            if name.lower() == "retry-after":
                try:
                    return min(float(value), _MAX_WAIT_S)
                except ValueError:
                    break
        try:
            for detail in json.loads(reply.body)["error"].get("details", []):
                match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay", "")))
                if match:
                    return min(float(match.group(1)), _MAX_WAIT_S)
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return min(2.0 * 2**attempt, _MAX_WAIT_S)


class GeminiClient:
    """``LLMClient`` for the Gemini API's ``generateContent`` endpoint."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_MODEL,
        price: Price | None = None,
        timeout_s: float = 120.0,
        max_retries: int = 3,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("GeminiClient needs an API key (GEMINI_API_KEY in .env)")
        if price is None:
            if model not in KNOWN_PRICES:
                raise ValueError(
                    f"no price known for Gemini model {model!r}: set SHOWCASE_LLM_PRICE_IN "
                    "and SHOWCASE_LLM_PRICE_OUT (USD per million tokens) in .env"
                )
            price = KNOWN_PRICES[model]
        self.model = model
        self.price = price
        self._key = api_key.strip()
        self._timeout = timeout_s
        self._max_retries = max_retries
        self._transport = transport
        self._sleep = sleep

    def __repr__(self) -> str:  # never show the key
        return f"GeminiClient(model={self.model!r})"

    def complete(self, messages: list[Message], *, max_tokens: int = 2048) -> LLMResult:
        url = f"{API_BASE}/models/{self.model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._key}
        body = json.dumps(_to_request(messages, max_tokens)).encode("utf-8")
        for attempt in range(self._max_retries + 1):
            last = attempt == self._max_retries
            try:
                reply = self._transport(url, headers, body, self._timeout)
            except OSError as exc:  # no network, DNS, timeout
                if last:
                    raise GeminiError(f"could not reach the Gemini API: {exc}") from exc
                self._sleep(_retry_delay(None, attempt))
                continue
            if reply.status == 200:
                return self._parse(reply)
            if reply.status in RETRY_STATUSES and not last:
                self._sleep(_retry_delay(reply, attempt))
                continue
            raise self._http_error(reply, attempts=attempt + 1)
        raise AssertionError("unreachable")  # the loop always returns or raises

    def _http_error(self, reply: HttpReply, *, attempts: int) -> GeminiError:
        status, message = _error_message(reply)
        text = f"Gemini API error {reply.status}"
        if status:
            text += f" {status}"
        if message:
            text += f": {message}"
        if reply.status in (400, 401, 403) and "key" in message.lower():
            text += " (check GEMINI_API_KEY in .env)"
        elif reply.status == 404:
            text += f" (is SHOWCASE_LLM_MODEL={self.model!r} a Gemini model name?)"
        elif reply.status == 429:
            text += f" (free-tier rate limit; gave up after {attempts} tries)"
        return GeminiError(text.replace(self._key, "***"))

    def _parse(self, reply: HttpReply) -> LLMResult:
        try:
            data = json.loads(reply.body)
        except ValueError as exc:
            raise GeminiError("Gemini API sent a reply that is not JSON") from exc
        blocked = (data.get("promptFeedback") or {}).get("blockReason")
        if blocked:
            raise GeminiError(f"Gemini refused the prompt ({blocked})")
        candidates = data.get("candidates") or []
        if not candidates:
            raise GeminiError("Gemini API reply has no candidates")
        first = candidates[0]
        parts = (first.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        finish = first.get("finishReason", "")
        if not text:
            hint = " - raise max_tokens" if finish == "MAX_TOKENS" else ""
            reason = finish or "unknown"
            raise GeminiError(f"Gemini returned no text (finish reason {reason}{hint})")
        meta = data.get("usageMetadata") or {}
        usage = Usage(
            input_tokens=int(meta.get("promptTokenCount", 0)),
            # thinking tokens are billed as output
            output_tokens=int(meta.get("candidatesTokenCount", 0))
            + int(meta.get("thoughtsTokenCount", 0)),
        )
        return LLMResult(text=text, model=data.get("modelVersion") or self.model, usage=usage)
