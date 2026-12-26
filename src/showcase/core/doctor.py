"""`showcase doctor`: what this machine has, what is missing, and the one command that fixes it."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass

from showcase.agents.runner.availability import DEFAULT_IMAGE, Readiness, sandbox_ready
from showcase.core.settings import llm_api_key, llm_model


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    fix: str = ""
    required: bool = True  # False: only some features need it

    @property
    def label(self) -> str:
        if self.ok:
            return "ok"
        return "MISSING" if self.required else "optional"


def run_checks(
    which: Callable[[str], str | None] = shutil.which,
    has_module: Callable[[str], bool] = lambda m: importlib.util.find_spec(m) is not None,
    sandbox: Callable[[str], Readiness] = sandbox_ready,
    version: tuple[int, int] = sys.version_info[:2],
    image: str = DEFAULT_IMAGE,
    environ: Mapping[str, str] | None = None,
) -> list[Check]:
    environ = os.environ if environ is None else environ
    py = f"{version[0]}.{version[1]}"
    box = sandbox(image)
    local = environ.get("SHOWCASE_LLM_PROVIDER", "").strip().lower() == "ollama"
    return [
        Check("python", version >= (3, 11), f"Python {py}", "install Python 3.11 or newer"),
        Check("git", bool(which("git")), "clones GitHub projects for `showcase run`",
              "install git"),
        Check("sandbox", box.ok, f"runs projects for real ({box.reason})", box.fix,
              required=False),
        Check("llm", True, f"Ollama configured ({llm_model(environ)}), service not probed",
              "", required=False) if local else
        Check("llm", bool(llm_api_key(environ)),
              f"writes the project brief with Gemini ({llm_model(environ)})",
              "get a free key at https://aistudio.google.com/apikey and add "
              "GEMINI_API_KEY=<key> to .env", required=False),
        Check("ffmpeg", bool(which("ffmpeg")), "renders video and reads phone recordings",
              "Windows: winget install Gyan.FFmpeg, Ubuntu: sudo apt install ffmpeg",
              required=False),
        Check("ffprobe", bool(which("ffprobe")), "checks exported media streams",
              "install the full FFmpeg package", required=False),
        Check("espeak-ng", bool(which("espeak-ng")), "default offline narration",
              "install eSpeak NG or use --voice silent", required=False),
        Check("numpy", has_module("numpy"), "faster voice checks", "pip install -e .[fast]",
              required=False),
        Check("deepfilter", bool(which("deepFilter")), "`voice clean` noise removal",
              "pip install -e .[voice-clean]", required=False),
    ]


def report(checks: list[Check]) -> tuple[str, bool]:
    """Printable report and whether everything required is present."""
    lines = []
    for c in checks:
        lines.append(f"  [{c.label:<8}] {c.name:<11} {c.detail}")
        if not c.ok and c.fix:
            lines.append(f"  {'':<10}  {'':<11} fix: {c.fix}")
    healthy = all(c.ok for c in checks if c.required)
    missing = [c.name for c in checks if not c.ok and not c.required]
    if healthy:
        tail = "everything required is here"
        if missing:
            tail += f"; optional features off: {', '.join(missing)}"
        lines.append(tail)
    else:
        lines.append("something required is missing - see the fixes above")
    return "\n".join(lines), healthy


def report_json(checks: list[Check]) -> tuple[dict, bool]:
    """The same report as a dict: each check with its label, and the overall verdict."""
    healthy = all(c.ok for c in checks if c.required)
    return {
        "healthy": healthy,
        "missing_required": [c.name for c in checks if not c.ok and c.required],
        "optional_off": [c.name for c in checks if not c.ok and not c.required],
        "checks": [{**asdict(c), "label": c.label} for c in checks],
    }, healthy
