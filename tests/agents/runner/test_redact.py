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
    "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "rk_test_" + "a1B2c3D4e5F6g7H8i9J0k1L2",
    "glpat-" + "xYz12_AbC-34dEf56GhI",
    "SG." + "a" * 22 + "." + "B" * 43,
    "dop_v1_" + "0f" * 32,
    "GOCSPX-" + "Ab1_" * 7,
    "shpat_" + "c0ffee12" * 4,
    "pypi-AgEIcHlwaS5vcmc" + "CJGFiYzEyMy1kZWY0" * 6,
    "pypi-AgENdGVzdC5weXBpLm9yZw" + "Ix_-Ab12" * 8,
    "gsk_" + "Wq3Rt7Yp" * 6 + "Zx90",
    "r8_" + "Ab3dEf6hIj" * 3 + "Kl9mNo1",
    "dapi" + "0123456789abcdef" * 2,
    "dapi" + "fedcba9876543210" * 2 + "-2",
    "123456789:AA" + "Hd3Kf8_-Lm2Np5Qr7St9Vw1Xy4Za6Bc0D",
    "lin_api_" + "Q1w2E3r4T5" * 4,
    "ntn_" + "Ab1Cd2Ef3G" * 4 + "h4Ij5K",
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


def test_stripe_publishable_key_is_left_alone():
    text = "pk_live_" + "a" * 24  # meant to be public, shown in the browser
    assert redact(text) == text


def test_authorization_headers_keep_the_scheme():
    out = redact("Authorization: Bearer abc.def.ghi9\nauthorization: Basic dXNlcjpwYXNz")
    assert out == f"Authorization: Bearer {MASK}\nauthorization: Basic {MASK}"


def test_bare_bearer_token_is_masked_but_prose_is_not():
    assert redact("sent Bearer t0ken12345") == f"sent Bearer {MASK}"
    assert redact("uses Bearer authentication") == "uses Bearer authentication"


def test_hyphenated_header_and_flag_names_are_masked():
    out = redact("X-Api-Key: abc123def\nx-auth-token: zz99yy\nrun --api-key=s3cr3t now")
    assert "abc123def" not in out and "zz99yy" not in out and "s3cr3t" not in out
    assert "X-Api-Key: " + MASK in out and "--api-key=" + MASK in out
    assert redact("Content-Type: application/json") == "Content-Type: application/json"


@pytest.mark.parametrize("url, kept", [
    ("https://hooks.slack.com/services/T0001/B0002/XyZsecret123",
     "https://hooks.slack.com/services/"),
    ("https://discord.com/api/webhooks/123456789/abc-DEF_token",
     "https://discord.com/api/webhooks/"),
    ("https://discordapp.com/api/webhooks/42/tok3n", "https://discordapp.com/api/webhooks/"),
])
def test_webhook_urls_keep_the_host_but_lose_the_secret_path(url, kept):
    out = redact(f"posting to {url} ok")
    assert out == f"posting to {kept}{MASK} ok"


def test_twine_log_masks_a_pypi_token_but_not_a_bare_prefix():
    token = "pypi-AgEIcHlwaS5vcmc" + "Q" * 70
    out = redact(f"Uploading with token {token}\nUsing pypi-AgE short")
    assert token not in out and "pypi-AgE short" in out


def test_ai_platform_key_prefixes_alone_are_not_masked():
    text = "set gsk_ in .env; see r8_ docs; dapi is the prefix"
    assert redact(text) == text


def test_a_clock_time_or_port_is_not_taken_for_a_telegram_token():
    text = "listening on 127.0.0.1:8080 at 2026-12-15 21:40:04, build 20261215:AAbc"
    assert redact(text) == text
