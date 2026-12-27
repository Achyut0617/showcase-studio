"""How long each shot stays on screen.

Simple rules, so the length of the demo can be predicted before anything is
recorded: a title card stays long enough to read at about 150 words a minute,
code and diagrams long enough to point at one thing, and a terminal clip as
long as the real step took, within limits.
"""

from __future__ import annotations

from showcase.agents.demo.script import DemoScript, Shot

WORDS_PER_SECOND = 2.5
TITLE_MIN, TITLE_MAX = 3.0, 8.0
DIAGRAM_SECONDS = 8.0
CODE_SECONDS = 10.0
TERMINAL_SECONDS = {"install": 5.0, "run": 12.0, "test": 8.0}
TERMINAL_MIN, TERMINAL_MAX = 4.0, 15.0


def shot_seconds(shot: Shot, ran_for: float | None = None, kind: str | None = None) -> float:
    """Screen time for one shot. ``ran_for`` is how long a terminal step really took."""
    if shot.kind == "title":
        words = len(shot.what.split())
        return round(min(TITLE_MAX, max(TITLE_MIN, 1.5 + words / WORDS_PER_SECOND)), 1)
    if shot.kind == "diagram":
        return DIAGRAM_SECONDS
    if shot.kind == "code":
        return CODE_SECONDS
    base = TERMINAL_SECONDS.get(kind or "", TERMINAL_SECONDS["test"])
    if ran_for is not None and ran_for > 0:
        base = ran_for  # a real step is shown at its own pace, sped up or held within limits
    return round(min(TERMINAL_MAX, max(TERMINAL_MIN, base)), 1)


def time_script(script: DemoScript, run_report: dict | None = None) -> DemoScript:
    """Fill in ``seconds`` on every shot; terminal shots use the run report's timings."""
    took: dict[str, tuple[float | None, str | None]] = {}
    for step in (run_report or {}).get("steps", []):
        if isinstance(step, dict) and isinstance(step.get("command"), str):
            seconds = step.get("seconds")
            took[step["command"].strip()] = (
                float(seconds) if isinstance(seconds, (int, float)) else None, step.get("kind"))
    for plan_step in (run_report or {}).get("plan", {}).get("steps", []):
        if isinstance(plan_step, dict) and isinstance(plan_step.get("command"), str):
            took.setdefault(plan_step["command"].strip(), (None, plan_step.get("kind")))
    for chapter in script.chapters:
        for shot in chapter.shots:
            ran_for, kind = took.get(shot.command or "", (None, None))
            shot.seconds = shot_seconds(shot, ran_for, shot.step_kind or kind)
    return script


DEFAULT_MAX_SECONDS = 120


def _shot_order(shots: list[Shot]) -> list[int]:
    """Prefer real footage, then runs over tests and setup. Keep ties in plan order."""
    def rank(i: int) -> tuple[bool, int]:
        shot = shots[i]
        role = {"run": 0, "test": 1, "install": 2}.get(shot.step_kind, 1)
        return shot.simulated, role

    return sorted(range(len(shots)), key=rank)


def _keep_order(script: DemoScript) -> list[tuple[int, int]]:
    """Reserve the title, style lead and one run before supporting details."""
    first, rest = [], []
    simulated_command = None
    # On tied priorities the earlier chapter is cut first.
    chapters = sorted(reversed(range(len(script.chapters))),
                      key=lambda ci: script.chapters[ci].priority)
    for ci in chapters:
        chapter = script.chapters[ci]
        if not chapter.shots:
            continue
        indices = _shot_order(chapter.shots)
        # apply_style promotes the chosen lead to priority 2 after the intro.
        lead = chapter.priority == 2 and chapter.id in ("architecture", "entry")
        if chapter.id == "intro" or lead:
            first.append((ci, indices.pop(0)))
        elif chapter.id == "run":
            # A successful install should never stand in for the start command.
            # Choose a real run where possible, retaining the label on a fallback.
            runs = (i for i in indices if chapter.shots[i].step_kind == "run")
            if (start := next(runs, None)) is not None:
                first.append((ci, start))
                indices.remove(start)
                if chapter.shots[start].simulated:
                    simulated_command = chapter.shots[start].command
        rest.extend((ci, si) for si in indices)
    if simulated_command:
        # With no captured output, a documented example can explain the command.
        # Keep the introduction ahead of it and leave bare commands at normal priority.
        for ci, si in rest:
            chapter = script.chapters[ci]
            text = chapter.shots[si].what
            if (chapter.id == "outro" and f"`{simulated_command}`" in text
                    and text.strip("` ") != simulated_command):
                rest.remove((ci, si))
                at = sum(script.chapters[i].id == "intro" for i, _ in rest)
                rest.insert(at, (ci, si))
                break
    return first + rest


def fit_to_length(script: DemoScript, max_seconds: float = DEFAULT_MAX_SECONDS) -> DemoScript:
    """Allocate time in priority order and play the surviving shots in plan order.

    When a long shot will not fit, shorter ones can still use the remaining time.
    The intro title always stays. Report cuts from least to most important.
    """
    if script.total_seconds <= max_seconds:
        return script

    remaining = max_seconds
    cuts = []
    for ci, si in _keep_order(script):
        chapter = script.chapters[ci]
        shot = chapter.shots[si]
        if shot.seconds <= remaining or (chapter.id == "intro" and si == 0):
            remaining = round(remaining - shot.seconds, 1)
        else:
            cuts.append((ci, si))

    for ci, si in reversed(cuts):
        chapter = script.chapters[ci]
        shot = chapter.shots[si]
        script.dropped.append({"chapter": chapter.id, "what": shot.what,
                               "seconds": shot.seconds, "why": f"over {max_seconds:g}s"})
    for ci, si in sorted(cuts, reverse=True):
        script.chapters[ci].shots.pop(si)
    script.chapters[:] = [c for c in script.chapters if c.shots]
    return script
