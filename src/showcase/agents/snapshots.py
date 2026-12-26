"""Replay the recorder's typed commands and scrolling output without executing them."""

import math
import re
import sys
from collections import deque
from pathlib import Path

from showcase.agents.captions import stamp
from showcase.agents.record.cast import Cast, read_cast

FPS = 25
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
FONT = {"win32": "Consolas", "darwin": "Menlo"}.get(sys.platform, "DejaVu Sans Mono")

# libass reads the timed screens as one local file. No clip text enters FFmpeg's
# filter graph, and even thousands of updates fit in one short command line.
_STYLE = (
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
    "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    f"Style: Default,{FONT},25,&H00EEDBC6,&H00000000,&H00000000,&H00000000,"
    "0,0,0,0,100,100,0,0,1,0,0,7,76,76,166,1"
)

_HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2

[V4+ Styles]
{_STYLE}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def screens(cast: Cast, *, pin_heading: bool = False) -> list[tuple[int, str]]:
    """Coalesce events at each frame, retaining a bounded scrolling viewport."""
    heading = []
    limit = 13 if pin_heading else 14
    lines: deque[str] = deque(maxlen=limit)
    pending = ""
    screens = []
    previous = 0.0
    for at, text in cast.events:
        if not previous <= at <= 3600 or not isinstance(text, str):
            raise ValueError("Invalid cast event time or text")
        previous = at
        if not text:  # recorder's hold marker
            continue
        frame = math.ceil(round(at * FPS, 9))
        chunks = (pending + text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
        # Beyond the first 84 columns output is elided, including long typed commands.
        pending = chunks.pop()[:512]
        if pin_heading and not heading and chunks:
            heading.append(_clean(chunks.pop(0)))
        lines.extend(_clean(line) for line in chunks)
        visible = list(lines)
        if pending:
            visible.append(_clean(pending))
        screen = "\n".join(heading + visible[-limit:])
        if screens and screens[-1][0] == frame:
            screens[-1] = frame, screen
        elif not screens or screens[-1][1] != screen:
            screens.append((frame, screen))
    if not screens:
        raise ValueError("Clip has no output to play")
    return screens


def _clean(line: str) -> str:
    plain = "".join(c for c in ANSI.sub("", line).expandtabs(4) if c.isprintable())
    return plain if len(plain) <= 84 else plain[:83] + "…"


def _literal(text: str) -> str:
    # Prevent literal \N, \h or override tags like {\pos(...)} in source code
    # from becoming subtitle syntax. Preserve indentation with hard spaces.
    return (text.replace("\\", "\\\u200b").replace("{", r"\{").replace("}", r"\}")
            .replace(" ", r"\h").replace("\n", r"\N"))


def _time(frame: int) -> str:
    return stamp(frame * (1000 // FPS), ".")[:-1]


def _load(root: Path, row: dict) -> list[tuple[int, str]]:
    path = (root / row["file"]).resolve()
    if path.parent != root.resolve() / "clips" or path.suffix != ".cast":
        raise ValueError("Expected a recording directly inside clips/")
    cast = read_cast(path.read_text(encoding="utf-8"))
    return screens(cast, pin_heading=row.get("kind") == "code")


def snapshot(root: Path, row: dict) -> str:
    """Return the last visible screen for callers needing a single frame."""
    return _load(root, row)[-1][1] if row["file"] else ""


def playback(root: Path, folder: Path, row: dict, duration: float) -> float:
    """Write timed screens and keep the last output readable on short shots."""
    frames = _load(root, row)
    end = max(math.ceil(round(duration * FPS, 9)), frames[-1][0] + FPS)
    with (folder / "playback.ass").open("w", encoding="utf-8") as out:
        out.write(_HEADER)
        for i, (start, text) in enumerate(frames):
            stop = frames[i + 1][0] if i + 1 < len(frames) else end
            if row["kind"] == "code":
                first, _, rest = text.partition("\n")
                # Keep the current file visible as the numbered lines scroll.
                display = r"{\c&HBFE360&}" + _literal(first) + r"{\c}\N" + _literal(rest)
            else:
                display = _literal(text)
            out.write(f"Dialogue: 0,{_time(start)},{_time(stop)},Default,,0,0,0,,"
                      + r"{\pos(76,166)\clip(76,150,1210,546)}" + display + "\n")
    return end / FPS
