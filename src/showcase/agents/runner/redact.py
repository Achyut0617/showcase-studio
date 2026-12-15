"""Hide secrets that a project prints, before its output is saved or shown in a video.

A project under test may echo its config or a stack trace holding a key. The
run report is read by the later stages and can end up on screen, so anything
shaped like a credential is replaced with [REDACTED] first.
"""

from __future__ import annotations

import re

MASK = "[REDACTED]"

_TOKENS = re.compile(
    r"(?:"
    r"gh[pousr]_[A-Za-z0-9]{20,}"            # GitHub tokens
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-[A-Za-z0-9_-]{20,}"                # OpenAI / Anthropic style keys
    r"|AKIA[0-9A-Z]{16}"                     # AWS access key id
    r"|xox[abposr]-[A-Za-z0-9-]{10,}"        # Slack
    r"|AIza[0-9A-Za-z_-]{35}"                # Google API key
    r"|hf_[A-Za-z0-9]{30,}"                  # Hugging Face access token
    r"|npm_[A-Za-z0-9]{36}"                  # npm access token
    r"|[sr]k_(?:live|test)_[A-Za-z0-9]{20,}"  # Stripe secret / restricted key
    r"|glpat-[A-Za-z0-9_-]{20,}"             # GitLab personal access token
    r"|SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}"  # SendGrid API key
    r"|do[opr]_v1_[a-f0-9]{64}"              # DigitalOcean tokens
    r"|GOCSPX-[A-Za-z0-9_-]{28}"             # Google OAuth client secret
    r"|shp(?:at|ss|ca|pa)_[a-fA-F0-9]{32}"   # Shopify access tokens
    r"|pypi-AgE[A-Za-z0-9_-]{60,}"           # PyPI / TestPyPI upload tokens
    r"|gsk_[A-Za-z0-9]{48,}"                 # Groq API key
    r"|r8_[A-Za-z0-9]{37}"                   # Replicate API token
    r"|dapi[a-f0-9]{32}(?:-\d+)?"            # Databricks personal access token
    r"|\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b"      # Telegram bot token
    r"|lin_api_[A-Za-z0-9]{40}"              # Linear API key
    r"|ntn_[A-Za-z0-9]{46}"                  # Notion integration token
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"  # JWT
    r")"
)
# NAME=value or NAME: value where the name says it is secret. Hyphens are allowed so
# headers (X-Api-Key: ..., X-Auth-Token: ...) and flags (--api-key=...) count too.
_ASSIGN = re.compile(
    r"(?i)\b([A-Z0-9_-]*(?:SECRET|TOKEN|PASSWORD|PASSWD|API[_-]?KEY|PRIVATE[_-]?KEY)"
    r"[A-Z0-9_-]*)"
    r"(\s*[=:]\s*)(['\"]?)([^\s'\"]+)\3"
)
_PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
                  re.S)
# "Authorization: Bearer <token>" / "Basic <base64>" headers that a client logs, and a
# bare "Bearer <token>" when the token has a digit (so prose like "Bearer auth" stays).
_AUTH_HEADER = re.compile(
    r"(?i)(\bauthorization\s*[:=]\s*['\"]?(?:bearer|basic|token)\s+)([^\s'\"]+)"
)
_BEARER = re.compile(r"(?i)(\bbearer\s+)(?=[A-Za-z0-9._~+/=-]*\d)([A-Za-z0-9._~+/=-]{8,})")
_URL_PASSWORD = re.compile(r"(\w+://[^:/\s@]+:)([^@\s]+)(@)")
# Webhook URLs carry their secret in the path: anyone holding one can post as the app.
_WEBHOOK = re.compile(
    r"(https://(?:hooks\.slack\.com/(?:services|workflows|triggers)"
    r"|(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks)/)[\w/-]+"
)


def redact(text: str) -> str:
    """Return ``text`` with credential-shaped substrings masked."""
    if not text:
        return text
    text = _PEM.sub(MASK, text)
    text = _AUTH_HEADER.sub(rf"\g<1>{MASK}", text)
    text = _BEARER.sub(rf"\g<1>{MASK}", text)
    text = _URL_PASSWORD.sub(rf"\g<1>{MASK}\g<3>", text)
    text = _WEBHOOK.sub(rf"\g<1>{MASK}", text)
    text = _ASSIGN.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{MASK}{m.group(3)}", text)
    return _TOKENS.sub(MASK, text)
