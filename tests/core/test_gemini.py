"""GeminiClient against a fake transport: no network and no real key needed."""

import json

import pytest

from showcase.core.gemini import (
    API_BASE,
    DEFAULT_MODEL,
    KNOWN_PRICES,
    GeminiClient,
    GeminiError,
    HttpReply,
    _retry_delay,
)
from showcase.core.llm import FakeLLM, LLMClient, Message, Price, UsageLog, call

KEY = "test-key-abc123"


def ok_body(text="hello", *, prompt=10, out=5, thoughts=None, finish="STOP", model=None,
            parts=None):
    usage = {"promptTokenCount": prompt, "candidatesTokenCount": out}
    if thoughts is not None:
        usage["thoughtsTokenCount"] = thoughts
    body = {
        "candidates": [{"content": {"role": "model", "parts": parts or [{"text": text}]},
                        "finishReason": finish}],
        "usageMetadata": usage,
    }
    if model:
        body["modelVersion"] = model
    return json.dumps(body).encode()


def error_body(code, status, message, details=None):
    err = {"code": code, "status": status, "message": message}
    if details is not None:
        err["details"] = details
    return json.dumps({"error": err}).encode()


class FakeTransport:
    """Hands out scripted replies (or raises scripted errors) and records each request."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, url, headers, body, timeout):
        self.requests.append({"url": url, "headers": headers, "body": json.loads(body),
                              "timeout": timeout})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client(*replies, **kw):
    transport = FakeTransport(*replies)
    sleeps = []
    c = GeminiClient(KEY, transport=transport, sleep=sleeps.append, **kw)
    return c, transport, sleeps


def test_satisfies_the_llm_client_protocol():
    c, _, _ = client()
    assert isinstance(c, GeminiClient)
    _: LLMClient = c  # type-checks as the shared interface
    assert c.model == DEFAULT_MODEL == "gemini-3.5-flash-lite"
    assert c.price == KNOWN_PRICES[DEFAULT_MODEL] == Price(0.30, 2.50)


def test_request_shape_roles_and_system_instruction():
    c, t, _ = client(HttpReply(200, {}, ok_body()))
    c.complete([Message("system", "be brief"), Message("system", "use JSON"),
                Message("user", "hi"), Message("assistant", "{}"), Message("user", "again")],
               max_tokens=321)
    req = t.requests[0]
    assert req["url"] == f"{API_BASE}/models/gemini-3.5-flash-lite:generateContent"
    assert req["body"]["systemInstruction"] == {"parts": [{"text": "be brief\n\nuse JSON"}]}
    assert [c["role"] for c in req["body"]["contents"]] == ["user", "model", "user"]
    assert req["body"]["contents"][1]["parts"] == [{"text": "{}"}]
    assert req["body"]["generationConfig"] == {"maxOutputTokens": 321}
    assert req["timeout"] == 120.0


def test_no_system_message_means_no_system_instruction():
    c, t, _ = client(HttpReply(200, {}, ok_body()))
    c.complete([Message("user", "hi")])
    assert "systemInstruction" not in t.requests[0]["body"]


def test_key_goes_in_a_header_never_in_the_url():
    c, t, _ = client(HttpReply(200, {}, ok_body()))
    c.complete([Message("user", "hi")])
    req = t.requests[0]
    assert req["headers"]["x-goog-api-key"] == KEY
    assert KEY not in req["url"] and "key=" not in req["url"]
    assert KEY not in repr(c)


def test_parses_text_usage_and_model_version():
    c, _, _ = client(HttpReply(200, {}, ok_body("the answer", prompt=1200, out=300,
                                                model="gemini-3.5-flash-lite-001")))
    r = c.complete([Message("user", "q")])
    assert r.text == "the answer"
    assert r.model == "gemini-3.5-flash-lite-001"
    assert (r.usage.input_tokens, r.usage.output_tokens) == (1200, 300)


def test_thinking_tokens_count_as_output_and_thought_parts_are_dropped():
    parts = [{"text": "let me think", "thought": True}, {"text": '{"a": '}, {"text": "1}"}]
    c, _, _ = client(HttpReply(200, {}, ok_body(parts=parts, out=40, thoughts=60)))
    r = c.complete([Message("user", "q")])
    assert r.text == '{"a": 1}'
    assert r.usage.output_tokens == 100
    assert r.model == DEFAULT_MODEL  # no modelVersion in the reply


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retries_busy_or_rate_limited_then_succeeds(status):
    busy = HttpReply(status, {}, error_body(status, "UNAVAILABLE", "try later"))
    c, t, sleeps = client(busy, busy, HttpReply(200, {}, ok_body("done")))
    assert c.complete([Message("user", "q")]).text == "done"
    assert len(t.requests) == 3
    assert sleeps == [2.0, 4.0]


def test_rate_limit_waits_as_long_as_google_says():
    details = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "17s"}]
    limited = HttpReply(429, {}, error_body(429, "RESOURCE_EXHAUSTED", "quota", details))
    c, _, sleeps = client(limited, HttpReply(200, {}, ok_body()))
    c.complete([Message("user", "q")])
    assert sleeps == [17.0]


def test_retry_after_header_wins_and_waits_are_capped():
    assert _retry_delay(HttpReply(503, {"Retry-After": "5"}, b""), 0) == 5.0
    assert _retry_delay(HttpReply(503, {"retry-after": "9999"}, b""), 0) == 60.0
    assert _retry_delay(None, 10) == 60.0


def test_gives_up_after_max_retries_with_a_rate_limit_hint():
    limited = HttpReply(429, {}, error_body(429, "RESOURCE_EXHAUSTED", "Quota exceeded"))
    c, t, sleeps = client(limited, limited, max_retries=1)
    with pytest.raises(GeminiError, match="429 RESOURCE_EXHAUSTED: Quota exceeded.*2 tries"):
        c.complete([Message("user", "q")])
    assert len(t.requests) == 2 and len(sleeps) == 1


def test_network_errors_are_retried_then_reported():
    c, t, _ = client(OSError("timed out"), TimeoutError("timed out"), max_retries=1)
    with pytest.raises(GeminiError, match="could not reach the Gemini API"):
        c.complete([Message("user", "q")])
    assert len(t.requests) == 2


def test_network_error_then_success():
    c, _, _ = client(ConnectionResetError("reset"), HttpReply(200, {}, ok_body("ok")))
    assert c.complete([Message("user", "q")]).text == "ok"


def test_bad_key_is_not_retried_and_points_to_env_without_leaking_it():
    bad = HttpReply(400, {}, error_body(400, "INVALID_ARGUMENT",
                                        f"API key not valid. Please pass a valid API key. {KEY}"))
    c, t, sleeps = client(bad)
    with pytest.raises(GeminiError) as info:
        c.complete([Message("user", "q")])
    assert "check GEMINI_API_KEY in .env" in str(info.value)
    assert KEY not in str(info.value)
    assert len(t.requests) == 1 and sleeps == []


def test_unknown_model_404_names_the_setting():
    c, _, _ = client(HttpReply(404, {}, error_body(404, "NOT_FOUND", "model not found")),
                     model="gemini-nope", price=Price(1, 1))
    with pytest.raises(GeminiError, match="SHOWCASE_LLM_MODEL='gemini-nope'"):
        c.complete([Message("user", "q")])


def test_non_json_error_body_still_gives_a_message():
    c, _, _ = client(HttpReply(403, {}, b"<html>Forbidden</html>"))
    with pytest.raises(GeminiError, match="403: <html>Forbidden"):
        c.complete([Message("user", "q")])


def test_blocked_prompt():
    body = json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode()
    c, _, _ = client(HttpReply(200, {}, body))
    with pytest.raises(GeminiError, match="refused the prompt.*SAFETY"):
        c.complete([Message("user", "q")])


def test_no_candidates_or_not_json():
    c, _, _ = client(HttpReply(200, {}, b"{}"), HttpReply(200, {}, b"not json"))
    with pytest.raises(GeminiError, match="no candidates"):
        c.complete([Message("user", "q")])
    with pytest.raises(GeminiError, match="not JSON"):
        c.complete([Message("user", "q")])


def test_empty_reply_cut_off_by_max_tokens_says_so():
    parts = [{"text": "thinking...", "thought": True}]
    c, _, _ = client(HttpReply(200, {}, ok_body(parts=parts, finish="MAX_TOKENS")))
    with pytest.raises(GeminiError, match="MAX_TOKENS - raise max_tokens"):
        c.complete([Message("user", "q")])


def test_needs_a_key_and_a_user_message():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiClient("  ")
    c, _, _ = client()
    with pytest.raises(ValueError, match="user message"):
        c.complete([Message("system", "only a system prompt")])


def test_unknown_model_needs_a_price_known_model_uses_the_table():
    with pytest.raises(ValueError, match="SHOWCASE_LLM_PRICE_IN"):
        GeminiClient(KEY, model="gemini-9-ultra")
    assert GeminiClient(KEY, model="gemini-9-ultra", price=Price(1, 2)).price == Price(1, 2)
    assert GeminiClient(KEY, model="gemini-2.5-flash-lite").price == Price(0.10, 0.40)


def test_usage_is_logged_and_counted_against_the_budget(tmp_path):
    c, _, _ = client(HttpReply(200, {}, ok_body(prompt=1_000_000, out=0)))
    log = UsageLog.for_job(tmp_path, budget_usd=1.0)
    call(c, [Message("user", "q")], agent="analyzer.brief", log=log)
    assert log.spent_usd == pytest.approx(0.30)
    entry = json.loads((tmp_path / "logs" / "llm_usage.jsonl").read_text())
    assert entry["model"] == DEFAULT_MODEL and entry["input_tokens"] == 1_000_000


def test_fake_llm_and_gemini_are_interchangeable():
    for llm in (FakeLLM(["x"]), client(HttpReply(200, {}, ok_body("x")))[0]):
        assert llm.complete([Message("user", "q")], max_tokens=10).text == "x"
