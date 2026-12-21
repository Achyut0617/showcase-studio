"""Readable final frames for the slide renderer. Never execute cast text."""

import re
from pathlib import Path

from showcase.agents.record.cast import read_cast

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def snapshot(root: Path, row: dict) -> str:
    if not row["file"]:
        return ""
    path = (root / row["file"]).resolve()
    if path.parent != root.resolve() / "clips" or path.suffix != ".cast":
        raise ValueError("Expected a recording directly inside clips/")
    cast = read_cast(path.read_text(encoding="utf-8"))
    raw = ANSI.sub("", "".join(text for _, text in cast.events))
    lines = ["".join(c for c in line.expandtabs(4) if c.isprintable())[:85]
             for line in raw.splitlines() if line.strip()]
    return "\n".join(lines[-12:])
