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


def _cut_index(shots: list[Shot]) -> int:
    """Keep real commands first, then prefer showing the project over setup.

    Break ties by trimming from the end, leaving playback order untouched.
    """
    def cost(i: int) -> tuple[bool, int, int]:
        shot = shots[i]
        role = {"run": 0, "test": 1, "install": 2}.get(shot.step_kind, 1)
        return shot.simulated, role, i

    return max(range(len(shots)), key=cost)


def fit_to_length(script: DemoScript, max_seconds: float = DEFAULT_MAX_SECONDS) -> DemoScript:
    """Cut shots until the demo fits, least important chapter first.

    The intro's title card is never cut, so even a very short demo says what it is.
    Every cut is listed in ``script.dropped`` so the author can see what went.
    """
    def droppable():
        order = sorted(script.chapters, key=lambda c: -c.priority)
        for chapter in order:
            floor = 1 if chapter.id == "intro" else 0
            if len(chapter.shots) > floor:
                return chapter
        return None

    while script.total_seconds > max_seconds:
        chapter = droppable()
        if chapter is None:
            break
        index = _cut_index(chapter.shots) if chapter.id == "run" else -1
        shot = chapter.shots.pop(index)
        script.dropped.append({"chapter": chapter.id, "what": shot.what,
                               "seconds": shot.seconds, "why": f"over {max_seconds:g}s"})
        if not chapter.shots:
            script.chapters.remove(chapter)
    return script
