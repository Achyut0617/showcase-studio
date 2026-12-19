"""Write terminal clips as asciicast v2 files (the format asciinema plays and converts).

One header line of JSON, then one ``[seconds, "o", text]`` line per piece of
output. It is plain text, so a clip can be checked in review, played with
``asciinema play`` and turned into a GIF or video by the editor stage later.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

CAST_VERSION = 2


@dataclass
class Cast:
    width: int = 80
    height: int = 24
    title: str | None = None
    events: list[tuple[float, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.width < 1 or self.height < 1:
            raise ValueError(f"a clip needs a positive size, got {self.width}x{self.height}")

    @property
    def duration(self) -> float:
        return self.events[-1][0] if self.events else 0.0

    def write(self, at: float, text: str) -> None:
        """Print ``text`` at ``at`` seconds. Times never go backwards; lines end in CR LF."""
        if at < 0:
            raise ValueError(f"time must be 0 or more, got {at}")
        at = max(round(at, 3), self.duration)
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
        if text:
            self.events.append((at, text))

    def hold(self, until: float) -> None:
        """Keep the last frame on screen until ``until``: an empty event players wait for."""
        if until > self.duration:
            self.events.append((round(until, 3), ""))

    def header(self) -> dict:
        head: dict = {"version": CAST_VERSION, "width": self.width, "height": self.height,
                      "env": {"TERM": "xterm-256color", "SHELL": "/bin/bash"}}
        if self.title:
            head["title"] = self.title
        return head

    def to_text(self) -> str:
        lines = [json.dumps(self.header(), ensure_ascii=False)]
        lines += [json.dumps([t, "o", text], ensure_ascii=False) for t, text in self.events]
        return "\n".join(lines) + "\n"


def read_cast(text: str) -> Cast:
    """Parse an asciicast v2 file back into a Cast (used by checks and tests)."""
    rows = [line for line in text.splitlines() if line.strip()]
    if not rows:
        raise ValueError("the clip is empty")
    head = json.loads(rows[0])
    if not isinstance(head, dict) or head.get("version") != CAST_VERSION:
        raise ValueError(f"not an asciicast v{CAST_VERSION} file")
    cast = Cast(width=head["width"], height=head["height"], title=head.get("title"))
    for row in rows[1:]:
        at, kind, data = json.loads(row)
        if kind == "o":
            cast.events.append((float(at), data))
    return cast
