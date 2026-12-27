"""Settings from ``.env`` and the environment, and the LLM client they describe.

``load_env_file`` reads ``KEY=value`` lines into the environment without overwriting
anything already set, so a real environment variable always wins over ``.env``.
``llm_from_env`` builds the model client chosen in D-001, or returns None when no Gemini API
key is set for the default provider, in which case the analyze stage skips the brief.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, MutableMapping
from pathlib import Path

from showcase.core.gemini import DEFAULT_MODEL, GeminiClient
from showcase.core.llm import LLMClient, Price
from showcase.core.ollama import DEFAULT_LOCAL_MODEL, OllamaClient

PROVIDERS = ("gemini", "ollama")


def parse_env_text(text: str) -> dict[str, str]:
    """``KEY=value`` pairs; blank lines, ``#`` comments and an ``export`` prefix allowed."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key.isidentifier():
            continue
        if value[:1] in ("\"", "'") and value.find(value[0], 1) > 0:
            # quoted: the value ends at the closing quote; a comment may follow it
            value = value[1:value.find(value[0], 1)]
        elif " #" in value:  # unquoted value: a trailing comment is not part of it
            value = value.split(" #", 1)[0].rstrip()
        out[key] = value
    return out


def load_env_file(
    path: Path = Path(".env"), environ: MutableMapping[str, str] | None = None
) -> list[str]:
    """Put the file's settings into ``environ`` where not already set; return the names set."""
    environ = os.environ if environ is None else environ
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    added = []
    for key, value in parse_env_text(text).items():
        if key not in environ:
            environ[key] = value
            added.append(key)
    return added


def _price(environ: Mapping[str, str]) -> Price | None:
    raw_in = environ.get("SHOWCASE_LLM_PRICE_IN", "").strip()
    raw_out = environ.get("SHOWCASE_LLM_PRICE_OUT", "").strip()
    if not raw_in and not raw_out:
        return None
    try:
        return Price(float(raw_in), float(raw_out))
    except ValueError as exc:
        raise ValueError(
            "SHOWCASE_LLM_PRICE_IN and SHOWCASE_LLM_PRICE_OUT must both be numbers "
            "(USD per million tokens)"
        ) from exc


def llm_model(environ: Mapping[str, str] | None = None) -> str:
    environ = os.environ if environ is None else environ
    local = environ.get("SHOWCASE_LLM_PROVIDER", "").strip().lower() == "ollama"
    default = DEFAULT_LOCAL_MODEL if local else DEFAULT_MODEL
    return environ.get("SHOWCASE_LLM_MODEL", "").strip() or default


def llm_api_key(environ: Mapping[str, str] | None = None) -> str:
    """GEMINI_API_KEY, or GOOGLE_API_KEY (the name Google's own SDKs read) when unset."""
    environ = os.environ if environ is None else environ
    return (environ.get("GEMINI_API_KEY", "").strip()
            or environ.get("GOOGLE_API_KEY", "").strip())


def llm_from_env(
    environ: Mapping[str, str] | None = None, *, response_schema: dict | None = None
) -> LLMClient | None:
    """The configured model client, or None when no API key is set."""
    environ = os.environ if environ is None else environ
    provider = environ.get("SHOWCASE_LLM_PROVIDER", "").strip().lower() or "gemini"
    if provider not in PROVIDERS:
        raise ValueError(
            f"unknown SHOWCASE_LLM_PROVIDER {provider!r}; expected one of {', '.join(PROVIDERS)}"
        )
    if provider == "ollama":
        host = environ.get("SHOWCASE_OLLAMA_HOST", "").strip() or "127.0.0.1"
        return OllamaClient(llm_model(environ), host, response_schema=response_schema)
    key = llm_api_key(environ)
    if not key:
        return None
    return GeminiClient(key, model=llm_model(environ), price=_price(environ))
