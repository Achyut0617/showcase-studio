import json
from unittest.mock import patch

import pytest

from showcase.core.llm import Message, Usage
from showcase.core.ollama import OllamaClient
from showcase.core.settings import llm_from_env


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
