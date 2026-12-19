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


_ENDING = {
    "ok": "exit 0",
    "still_running": "still running when the time limit stopped it (a server that started)",
    "timeout": "stopped at the time limit",
    "failed": "failed",
    "error": "could not be started",
}


def step_output(step: dict) -> list[str]:
    """The lines the run stage captured for one step: stdout, then stderr."""
    out = []
    for key in ("stdout_tail", "stderr_tail"):
        text = step.get(key)
        if isinstance(text, str) and text.strip():
            out.extend(text.rstrip("\n").split("\n"))
    return out


def ending_line(step: dict) -> str:
    status = step.get("status")
    text = _ENDING.get(status, str(status))
    code = step.get("exit_code")
    if status == "failed" and isinstance(code, int):
        text = f"failed with exit code {code}"
    return f"[{text}]"


def terminal_clip(command: str, step: dict, seconds: float,
                  cps: float = TYPING_CPS) -> Cast:
    """A clip of ``command`` replaying the output the run stage really captured."""
    cast = Cast(title=command)
    start = type_command(cast, 0.0, command, cps=cps)
    print_lines(cast, start, step_output(step) + [ending_line(step)], until=seconds)
    return cast


SIMULATED_BANNER = "# SIMULATED - this step was not run for real; no output is shown"


def simulated_clip(command: str, reason: str | None, seconds: float,
                   cps: float = TYPING_CPS) -> Cast:
    """A clip for a step that never ran for real: the command and a clear label, nothing more.

    The video must never pass a prediction off as a recording, so the label is
    on screen from the first frame and no output is made up.
    """
    cast = Cast(title=f"{command} (simulated)")
    cast.write(0.0, SIMULATED_BANNER + "\n")
    if reason:
        cast.write(0.0, f"# why: {reason}\n")
    start = type_command(cast, 0.2, command, cps=cps)
    print_lines(cast, start, ["[not run - shown for illustration only]"], until=seconds)
    return cast
