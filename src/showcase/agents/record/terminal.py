"""Turn one terminal shot into clip events: a prompt, the command typed, then its output.

Typing goes at a steady human pace so the viewer can read the command. The
output is replayed from what the run stage captured; nothing is invented.
"""

from __future__ import annotations

from showcase.agents.record.cast import Cast

PROMPT = "$ "
TYPING_CPS = 18.0  # characters a second: quick, but readable on a video
PAUSE_BEFORE_TYPING = 0.4
PAUSE_AFTER_ENTER = 0.3
MAX_TYPING_SECONDS = 4.0  # a long command is typed faster rather than eating the clip


def type_command(cast: Cast, at: float, command: str, cps: float = TYPING_CPS,
                 prompt: str = PROMPT) -> float:
    """Show the prompt, type ``command`` a character at a time, press Enter.

    Returns the time the output may start. A long command is typed faster so
    typing never takes more than ``MAX_TYPING_SECONDS``.
    """
    if cps <= 0:
        raise ValueError(f"typing speed must be above 0, got {cps}")
    cast.write(at, prompt)
    t = at + PAUSE_BEFORE_TYPING
    if command:
        step = min(1.0 / cps, MAX_TYPING_SECONDS / len(command))
        for ch in command:
            cast.write(t, ch)
            t += step
    cast.write(t, "\n")
    return round(t + PAUSE_AFTER_ENTER, 3)


HOLD_AT_END = 1.0  # the last screen stays up long enough to be read


def print_lines(cast: Cast, at: float, lines: list[str], until: float) -> float:
    """Print ``lines`` evenly between ``at`` and ``until`` less a short hold at the end.

    The real step may have taken minutes; the clip shows its output at a pace
    that fits the shot's screen time. Returns when the last line was printed.
    """
    if not lines:
        return at
    window = max(0.0, until - at - HOLD_AT_END)
    gap = window / len(lines) if len(lines) > 1 else 0.0
    t = at
    for line in lines:
        cast.write(t, line + "\n")
        t += gap
    return cast.duration
