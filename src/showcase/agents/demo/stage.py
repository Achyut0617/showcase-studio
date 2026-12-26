"""The plan_demo stage: write demo_script.json from the brief, code map and run report.

A readable copy goes to demo_plan.md, for the author to check before recording.

The plan is checked before it is saved, so the recorder never gets a broken
one. ``SHOWCASE_DEMO_SECONDS`` sets the length the plan is cut to (default 120).
"""

from __future__ import annotations

import json
import os

from showcase.agents.demo.planner import plan_demo
from showcase.agents.demo.render import render_plan
from showcase.agents.demo.timing import DEFAULT_MAX_SECONDS, fit_to_length, time_script
from showcase.agents.demo.validate import problems
from showcase.agents.docs.writer import load_analysis
from showcase.agents.style import apply_style
from showcase.core.job import Job

DEMO_SCRIPT = "demo_script.json"
DEMO_PLAN_PAGE = "demo_plan.md"
MIN_SECONDS, MAX_SECONDS = 15, 600


def _seconds_from_env() -> int:
    """SHOWCASE_DEMO_SECONDS in whole seconds; a typo fails here, with its name."""
    raw = (os.environ.get("SHOWCASE_DEMO_SECONDS") or str(DEFAULT_MAX_SECONDS)).strip()
    try:
        seconds = int(raw)
    except ValueError:
        raise ValueError(f"SHOWCASE_DEMO_SECONDS must be whole seconds, got {raw!r}") from None
    if not MIN_SECONDS <= seconds <= MAX_SECONDS:
        raise ValueError(f"SHOWCASE_DEMO_SECONDS must be {MIN_SECONDS} to {MAX_SECONDS} "
                         f"seconds, got {seconds}")
    return seconds


class PlanDemoStage:
    name = "plan_demo"

    def __init__(self, max_seconds: int | None = None) -> None:
        self._max_seconds = max_seconds or _seconds_from_env()

    def run(self, job: Job) -> None:
        analysis = load_analysis(job.path)
        script = time_script(plan_demo(analysis), analysis.run_report)
        apply_style(job.path, script)
        fit_to_length(script, self._max_seconds)
        data = script.to_dict()
        found = problems(data)
        if found:
            raise ValueError("the demo plan came out invalid: " + "; ".join(found))
        (job.path / DEMO_SCRIPT).write_text(json.dumps(data, indent=2), encoding="utf-8")
        (job.path / DEMO_PLAN_PAGE).write_text(render_plan(data), encoding="utf-8")
        self._log(job, data)

    def _log(self, job: Job, data: dict) -> None:
        label = "SIMULATED run" if data["simulated"] else "real run"
        lines = [f"plan_demo: {len(data['chapters'])} chapters, {data['total_seconds']:g}s "
                 f"of {self._max_seconds}s ({label})"]
        if data["simulated"] and data.get("simulated_reason"):
            lines.append(f"  terminal clips will be labelled simulated: "
                         f"{data['simulated_reason']}")
        for ch in data["chapters"]:
            lines.append(f"  {ch['id']:<13} {ch['seconds']:>5g}s  {len(ch['shots'])} shot(s)")
        for d in data["dropped"]:
            lines.append(f"  [cut] {d['chapter']}: {d['what']} ({d['why']})")
        (job.path / "logs" / f"{self.name}.log").write_text("\n".join(lines) + "\n", "utf-8")
