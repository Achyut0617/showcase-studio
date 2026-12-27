"""Build the demo plan from what earlier stages found.

Every shot is backed by a file the job already has: the brief, the code map or
the run report. Nothing is invented: a fact the brief does not give is left
out of the plan, not guessed.
"""

from __future__ import annotations

import re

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


def _repo_files(a: Analysis) -> set[str]:
    return {f["path"] for f in a.ingest.get("files", []) if isinstance(f, dict) and "path" in f}


def _first_known(paths, known: set[str]) -> str | None:
    """The first path that really is in the repo, so a shot never points at nothing."""
    for p in paths if isinstance(paths, list) else []:
        if isinstance(p, str) and p in known:
            return p
    return None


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


def architecture_chapter(a: Analysis, max_parts: int = 4) -> Chapter | None:
    """How it is built: the import diagram, then one code shot per main part.

    Parts come from the brief's architecture list; without one, from the code
    map's hub modules. A part whose files are not in the repo is skipped.
    """
    known = _repo_files(a)
    shots: list[Shot] = []
    if a.code_map.get("dependencies"):
        shots.append(Shot("diagram", "how the modules import each other"))
    parts = (a.brief or {}).get("architecture")
    source = "brief.json"
    if isinstance(parts, list) and parts:
        for part in parts:
            if not isinstance(part, dict):
                continue
            path = _first_known(part.get("files"), known)
            name = _text(part.get("component"))
            if path and name:
                role = _text(part.get("role"))
                shots.append(Shot("code", f"{name}: {role}" if role else name, path=path))
    else:
        source = "code_map.json"
        for hub in a.code_map.get("summary", {}).get("hubs", []):
            if isinstance(hub, dict) and hub.get("path") in known:
                shots.append(Shot("code", f"{hub['path']}, used by many modules",
                                  path=hub["path"]))
    code = [s for s in shots if s.kind == "code"][:max_parts]
    shots = [s for s in shots if s.kind != "code"] + code
    if not shots:
        return None
    return Chapter("architecture", "How it is built", "show the main parts and how they connect",
                   3, source, shots)


def entry_chapter(a: Analysis, max_entries: int = 2) -> Chapter | None:
    """Where it starts: the entry point files, with what each one does."""
    known = _repo_files(a)
    shots: list[Shot] = []
    source = "brief.json"
    entries = (a.brief or {}).get("entry_points")
    if not (isinstance(entries, list) and entries):
        source = "code_map.json"
        entries = a.code_map.get("summary", {}).get("entry_points", [])
    seen: set[str] = set()
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        path = e.get("path")
        if path not in known or path in seen:
            continue
        seen.add(path)
        what = _text(e.get("what")) or _text(e.get("why")) or "where the program starts"
        shots.append(Shot("code", what, path=path))
    if not shots:
        return None
    return Chapter("entry", "Where it starts", "show the code a user's action first reaches",
                   4, source, shots[:max_entries])


_STEP_WHAT = {"install": "install the dependencies", "run": "start the project",
              "test": "run the tests"}
_REAL = {"ok", "still_running"}


def run_chapter(a: Analysis) -> Chapter | None:
    """It works: the terminal steps the run stage tried, in the order it ran them.

    A shot is ``simulated`` when the whole run was, or when that step did not end
    well: its clip must then be labelled as predicted output, never shown as real.
    When nothing ran, the planned commands are still shown, all simulated.
    """
    report = a.run_report
    if not report:
        return None
    whole_run_simulated = bool(report.get("simulated", True))
    steps = [s for s in report.get("steps", []) if isinstance(s, dict)
             and s.get("status") != "skipped" and _text(s.get("command"))]
    if not steps:
        planned = report.get("plan", {}).get("steps", [])
        steps = [{**s, "status": "not_run"} for s in planned
                 if isinstance(s, dict) and _text(s.get("command"))]
    shots = []
    for step in steps:
        status = step.get("status")
        step_kind = step.get("kind")
        shots.append(Shot("terminal", _STEP_WHAT.get(step_kind, "run a command"),
                          step_kind=step_kind,
                          command=step["command"].strip(), status=status,
                          simulated=whole_run_simulated or status not in _REAL))
    if not shots:
        return None
    return Chapter("run", "See it run", "show the project working in a terminal",
                   2, "run_report.json", shots)


_PATHLIKE = re.compile(r"[\w.\-/]+\.\w+")


def notable_chapter(a: Analysis, max_items: int = 3) -> Chapter | None:
    """Worth a closer look: the brief's notable points.

    A point that names a file in the repo becomes a code shot on that file; any
    other point is a title card, so nothing is pinned to code it may not be about.
    """
    known = _repo_files(a)
    shots = []
    for point in _strings((a.brief or {}).get("notable"))[:max_items]:
        path = next((m for m in _PATHLIKE.findall(point) if m in known), None)
        shots.append(Shot("code", point, path=path) if path else Shot("title", point))
    if not shots:
        return None
    return Chapter("notable", "Worth a closer look", "show the design choices that stand out",
                   5, "brief.json", shots)


def outro_chapter(a: Analysis) -> Chapter:
    """How to try it yourself: the brief's run steps, or just where the code lives."""
    brief = a.brief or {}
    steps = _strings(brief.get("how_to_run"))[:3]
    shots = [Shot("title", step) for step in steps]
    source = a.ingest.get("source", "")
    # Keep local usernames, filesystem paths and URL credentials out of the movie.
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", source):
        source = a.name
    shots.append(Shot("title", f"Source: {source}"))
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
    middle = [run_chapter(a), architecture_chapter(a), entry_chapter(a), notable_chapter(a)]
    chapters = [intro_chapter(a), *[c for c in middle if c], outro_chapter(a)]
    return DemoScript(a.name, simulated, reason, chapters)
