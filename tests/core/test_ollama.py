import json
from unittest.mock import patch

import pytest

from showcase.agents.analyzer.brief import BRIEF_KEYS, SCHEMA
from showcase.core.job import Job
from showcase.core.llm import Message, Usage
from showcase.core.ollama import OllamaClient
from showcase.core.settings import llm_from_env
from showcase.core.stages import default_stages


def test_local_provider():
    client = llm_from_env({"SHOWCASE_LLM_PROVIDER": "Ollama", "SHOWCASE_LLM_MODEL": "tiny"})
    assert isinstance(client, OllamaClient)
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "message": {"content": "{}"}, "eval_count": 3, "prompt_eval_count": 4,
        })
        result = client.complete([Message("user", "brief")], max_tokens=32)
        assert result.usage == Usage(4, 3)
        assert result.text == "{}"
        payload = json.loads(conn.request.call_args.args[2])
        assert payload["format"] == "json"
        assert payload["model"] == "tiny"
        assert payload["options"]["num_predict"] == 32
        assert payload["stream"] is False
        conn.close.assert_called_once()


def test_local_endpoint_and_connection_error():
    with pytest.raises(ValueError, match="HOST"):
        OllamaClient(host="other.example")
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        factory.return_value.request.side_effect = ConnectionRefusedError
        with pytest.raises(ValueError, match="Cannot reach"):
            OllamaClient().complete([])
        factory.return_value.close.assert_called_once()


@pytest.mark.parametrize(("status", "reason", "hint"), [
    (404, "model not found", "ollama pull tiny"),
    (500, "prediction aborted, token repeat limit reached", "token repeat limit"),
    (500, "unexpected", "server logs"),
    (503, "overloaded", "busy"),
])
def test_http_failure_explains_recovery_without_logging_the_body(status, reason, hint):
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = status
        response.read.return_value = json.dumps({"error": reason + " private-data"}).encode()
        with pytest.raises(ValueError, match=hint) as exc:
            OllamaClient("tiny").complete([])
        assert "private-data" not in str(exc.value)
        assert ("ollama pull" in str(exc.value)) == (status == 404)
        response.read.assert_called_once_with(4096)
        conn.close.assert_called_once()


@pytest.mark.parametrize(("extra", "hint"), [
    ({"done": False}, "Incomplete"),
    ({"done_reason": "length"}, "Incomplete"),
    ({"eval_count": -1}, "token count"),
    ({"prompt_eval_count": True}, "token count"),
    ({"message": {"content": "   "}}, "empty content"),
])
def test_invalid_generations_do_not_enter_the_usage_log(extra, hint):
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        response = factory.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"message": {"content": "{}"}, **extra})
        with pytest.raises(ValueError, match=hint):
            OllamaClient().complete([])


@pytest.mark.parametrize("body", [b"not json", b"[]", bytes([255]), b"x" * 4_000_001],
                         ids=["broken-json", "wrong-shape", "invalid-utf8", "oversize"])
def test_rejects_invalid_response_body(body):
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        response = factory.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = body
        with pytest.raises(ValueError, match="Ollama chat response"):
            OllamaClient().complete([])


def test_optional_schema_constrains_generation_without_changing_the_prompt():
    schema = {"type": "object", "properties": {"name": {"type": "string"}}}
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"message": {"content": '{"name":"tiny"}'}})
        client = OllamaClient(response_schema=schema)
        result = client.complete([Message("user", "Describe this project")])
        payload = json.loads(conn.request.call_args.args[2])
        assert payload["format"] == schema
        assert payload["messages"] == [{"role": "user", "content": "Describe this project"}]
        assert result.usage == Usage(0, 0)


def test_default_analysis_sends_the_full_brief_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOWCASE_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("SHOWCASE_LLM_MODEL", "tiny")
    repo = tmp_path / "sample"
    repo.mkdir()
    (repo / "main.py").write_text("print(42)", encoding="utf-8")
    job = Job.create(str(repo), tmp_path / "jobs")
    with patch("showcase.core.ollama.HTTPConnection") as factory:
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"message": {"content": SCHEMA}})
        default_stages()[0].run(job)
        schema = json.loads(conn.request.call_args.args[2])["format"]
    assert schema["required"] == list(BRIEF_KEYS)
    assert schema["additionalProperties"] is False
    fields = schema["properties"]
    assert fields["how_it_works"] == {"type": "array", "items": {"type": "string"}}
    assert fields["entry_points"]["items"]["required"] == ["path", "what"]
    files = fields["architecture"]["items"]["properties"]["files"]
    assert files == {"type": "array", "items": {"type": "string"}}
    assert json.loads((job.path / "brief.json").read_text("utf-8"))["model"] == "tiny"
