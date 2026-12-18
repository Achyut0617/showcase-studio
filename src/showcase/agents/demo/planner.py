"""Build the demo plan from what earlier stages found.

Every shot is backed by a file the job already has: the brief, the code map or
the run report. Nothing is invented: a fact the brief does not give is left
out of the plan, not guessed.
"""

from __future__ import annotations

from showcase.agents.demo.script import Chapter, DemoScript, Shot
from showcase.agents.docs.writer import Analysis


def _text(value) -> str | None:
    """A non-empty stripped string, or None."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _strings(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [s for s in (_text(v) for v in value) if s]


def intro_chapter(a: Analysis) -> Chapter:
    """Title card with the project name, then its one-liner and problem when known."""
    brief = a.brief or {}
    shots = [Shot("title", a.name)]
    if one := _text(brief.get("one_liner")):
        shots.append(Shot("title", one))
    if problem := _text(brief.get("problem")):
        shots.append(Shot("title", problem))
    source = "brief.json" if len(shots) > 1 else "ingest.json"
    return Chapter("intro", f"What {a.name} is", "say what the project does and for whom",
                   1, source, shots)


def outro_chapter(a: Analysis) -> Chapter:
    """How to try it yourself: the brief's run steps, or just where the code lives."""
    brief = a.brief or {}
    steps = _strings(brief.get("how_to_run"))[:3]
    shots = [Shot("title", step) for step in steps]
    shots.append(Shot("title", f"Source: {a.ingest.get('source', a.name)}"))
    return Chapter("outro", "Try it yourself", "leave the viewer with how to run it",
                   2, "brief.json" if steps else "ingest.json", shots)


def plan_demo(a: Analysis) -> DemoScript:
    """The full demo plan for one project."""
    report = a.run_report
    simulated = True if report is None else bool(report.get("simulated", True))
    if report is None:
        reason = "the run stage has not tried the project"
    else:
        reason = _text(report.get("reason")) if simulated else None
    chapters = [intro_chapter(a), outro_chapter(a)]
    return DemoScript(a.name, simulated, reason, chapters)
