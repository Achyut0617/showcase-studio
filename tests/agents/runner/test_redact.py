import subprocess

import pytest

from showcase.agents.runner.execute import run_step
from showcase.agents.runner.plan import PlannedStep
from showcase.agents.runner.redact import MASK, redact


@pytest.mark.parametrize("secret", [
    "ghp_" + "a" * 36,
    "github_pat_" + "B1_" * 10,
    "sk-" + "x" * 40,
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "xoxb-1234567890-abcdef",
    "hf_" + "AbCd1234" * 4,
    "npm_" + "Z9y8X7w6" * 4 + "abcd",
])
def test_known_token_shapes_are_masked(secret):
    out = redact(f"using {secret} now")
    assert secret not in out and MASK in out


def test_secret_looking_assignments_keep_the_name():
    out = redact("DB_PASSWORD=hunter2\napi_key: 'abc123'\nDEBUG=true")
    assert "hunter2" not in out and "abc123" not in out
    assert "DB_PASSWORD=" in out and "api_key: '" in out
    assert "DEBUG=true" in out


def test_password_in_a_url():
    assert redact("postgres://app:s3cret@db:5432/x") == f"postgres://app:{MASK}@db:5432/x"


def test_private_key_block():
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIE\nabc\n-----END RSA PRIVATE KEY-----"
    assert redact(f"key:\n{pem}\nafter") == f"key:\n{MASK}\nafter"


def test_plain_output_is_untouched():
    text = "Listening on http://0.0.0.0:8000\n3 passed in 0.1s"
    assert redact(text) == text


def test_step_output_is_redacted_before_it_is_kept(tmp_path):
    def runner(args, **kw):
        return subprocess.CompletedProcess(args, 0, "TOKEN=abc\n", "ghp_" + "z" * 36)

    r = run_step(PlannedStep("python app.py", "run", "x"), tmp_path, "img", runner=runner)
    assert "abc" not in r.stdout_tail and "ghp_" not in r.stderr_tail
