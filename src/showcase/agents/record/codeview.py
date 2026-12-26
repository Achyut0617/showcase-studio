"""Code shots: read a file from the job's copy of the repo and pick the lines to show.

The path comes from demo_script.json, which the author may edit by hand, so a
path that leaves the repo (``../``, an absolute path, a symlink out) is refused
rather than read.
"""

from __future__ import annotations

import re
from pathlib import Path

from showcase.agents.runner.redact import redact

MAX_FILE_BYTES = 1_000_000
EXCERPT_LINES = 18
CONTEXT_ABOVE = 2

# The first line that starts something worth showing, in the languages the analyzer reads.
_DEFINITION = re.compile(
    r"^\s*(?:async\s+def|def|class|function|export\s|func|fn|pub\s+fn|public\s|"
    r"int\s+main|const\s+\w+\s*=\s*(?:async\s*)?\(|app\s*=)"
)


class CodeViewError(ValueError):
    """The file for a code shot cannot be shown (outside the repo, missing, binary)."""


def read_repo_file(repo: Path, rel: str) -> str:
    """The text of ``rel`` inside ``repo``, refusing anything that resolves outside it."""
    repo = Path(repo).resolve()
    if not rel or Path(rel).anchor:
        raise CodeViewError(f"{rel!r} must be a path inside the repo")
    path = (repo / rel).resolve()
    if path != repo and repo not in path.parents:
        raise CodeViewError(f"{rel!r} points outside the repo")
    if not path.is_file():
        raise CodeViewError(f"{rel!r} is not a file in the repo")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise CodeViewError(f"{rel!r} is over {MAX_FILE_BYTES // 1000} kB")
    raw = path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise CodeViewError(f"{rel!r} is a binary file")
    return raw.decode("utf-8", errors="replace")


def excerpt(text: str, lines: int = EXCERPT_LINES) -> tuple[int, list[str]]:
    """(first line number, lines): a window starting just above the first definition.

    Files that open with imports and licence headers would otherwise show only
    those. With no definition found, the top of the file is shown.
    """
    rows = text.splitlines()
    start = 0
    for i, row in enumerate(rows):
        if _DEFINITION.match(row):
            start = max(0, i - CONTEXT_ABOVE)
            break
    window = rows[start: start + lines]
    while window and not window[-1].strip():
        window.pop()
    return start + 1, window


REVEAL_SECONDS = 1.5  # the excerpt scrolls in over this long, then holds


def numbered(first: int, lines: list[str]) -> list[str]:
    """Lines with right-aligned line numbers, as an editor's gutter shows them."""
    width = len(str(first + len(lines) - 1))
    return [f"{n:>{width}} \u2502 {line}" for n, line in enumerate(lines, start=first)]


def code_clip(repo: Path, rel: str, seconds: float):
    """A clip of one file: its path as a heading, then the excerpt with line numbers."""
    from showcase.agents.record.cast import Cast
    from showcase.agents.record.terminal import fit_screen

    first, lines = excerpt(redact(read_repo_file(repo, rel)))
    heading = f"\u2500\u2500 {rel} \u2500\u2500"
    width, height, shown = fit_screen([heading, *numbered(first, lines)])
    cast = Cast(width=width, height=height, title=rel)
    cast.write(0.0, shown[0] + "\n")
    body = shown[1:]
    gap = REVEAL_SECONDS / len(body) if body else 0.0
    for i, line in enumerate(body):
        cast.write(0.2 + i * gap, line + "\n")
    cast.hold(seconds)
    return cast
