"""One folder per recording session: what to read, who agreed, and how each take sounded.

    voice-samples/<speaker>-<YYYYMMDD>-part<N>/
      script.md      the page to read from (line 1 = consent)
      script.json    the same lines, for the tools
      consent.json   who, when, the exact consent sentence
      takes/         put the recorded WAV files here
      clean/         cleaned copies written by `showcase voice clean`
      quality.json   the latest `showcase voice check` results
"""

from __future__ import annotations

import json
import unicodedata
from datetime import date as date_type
from pathlib import Path

from showcase.voice_capture.quality import QualityReport
from showcase.voice_capture.script import build_script, estimate_minutes, render_markdown


def _slug(name: str) -> str:
    """Folder-safe name that keeps letters of any script, vowel signs included (अच्युत)."""
    out, dash = [], False
    for ch in name.lower():
        if unicodedata.category(ch)[0] in "LMN":
            out.append(ch)
            dash = False
        elif not dash:
            out.append("-")
            dash = True
    return "".join(out).strip("-") or "speaker"


def new_session(
    root: Path,
    name: str,
    projects: list[str] | None = None,
    minutes: float = 10.0,
    lang: str = "en",
    today: date_type | None = None,
    part: int = 1,
) -> Path:
    """Create the session folder. ``part`` 2, 3 ... continue the script with new lines."""
    today = today or date_type.today()
    lines = build_script(name, today.isoformat(), projects, minutes, lang, part)
    folder = Path(root) / f"{_slug(name)}-{today:%Y%m%d}-part{part}"
    if folder.exists():
        raise FileExistsError(f"{folder} already exists; record into it or remove it first")
    (folder / "takes").mkdir(parents=True)
    (folder / "script.md").write_text(render_markdown(lines, name, lang), encoding="utf-8")
    (folder / "script.json").write_text(
        json.dumps({"lang": lang, "part": part, "minutes": round(estimate_minutes(lines, lang), 1),
                    "lines": [line.to_dict() for line in lines]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (folder / "consent.json").write_text(
        json.dumps({"speaker": name, "date": today.isoformat(), "lang": lang,
                    "consent_text": lines[0].text,
                    "status": "pending - read line 1 aloud in your first take"},
                   indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return folder


def save_quality(folder: Path, reports: list[QualityReport]) -> Path:
    """Write quality.json next to the takes when the checked files live in a session."""
    out = folder / "quality.json"
    total = sum(r.seconds for r in reports if r.verdict != "redo")
    out.write_text(
        json.dumps({"usable_minutes": round(total / 60, 1),
                    "takes": [r.to_dict() for r in reports]}, indent=2),
        encoding="utf-8",
    )
    return out


def session_of(path: Path) -> Path | None:
    """The session folder a take or takes/ folder belongs to, if any."""
    for parent in [path, *path.parents]:
        if (parent / "consent.json").is_file():
            return parent
    return None
