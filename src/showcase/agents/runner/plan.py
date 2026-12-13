"""Decide what to run inside the sandbox, from the steps the docs agent already found.

Only commands backed by a manifest are tried, never guessed ones. Commands that
need Docker itself (a Dockerfile or compose file) cannot run inside the sandbox,
so they are listed as skipped with the reason rather than silently dropped.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from showcase.agents.docs.writer import Analysis, setup_steps

# Inside the sandbox there is no Docker daemon, no device to flash and no phone,
# emulator or screen to start an app on.
_CANNOT_RUN = (
    ("docker ", "needs Docker inside the sandbox"),
    ("pio run --target upload", "flashes a board, which the sandbox has no access to"),
    ("flutter run", "needs a phone, emulator or browser, which the sandbox has none of"),
)
MAX_STEPS = {"install": 2, "run": 1, "test": 1}


@dataclass
class PlannedStep:
    command: str
    kind: str  # "install" | "run" | "test"
    source: str  # manifest the command came from


@dataclass
class RunPlan:
    steps: list[PlannedStep] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)  # {"command", "source", "why"}

    @property
    def empty(self) -> bool:
        return not self.steps

    def to_dict(self) -> dict:
        return {"steps": [asdict(s) for s in self.steps], "skipped": list(self.skipped)}


def _why_not(command: str) -> str | None:
    return next((why for marker, why in _CANNOT_RUN if marker in command), None)


def plan_run(analysis: Analysis) -> RunPlan:
    """Pick install, then run, then test commands - root manifests first, a few of each."""
    plan = RunPlan()
    taken = {kind: 0 for kind in MAX_STEPS}
    for step in setup_steps(analysis):
        why = _why_not(step.command)
        if why:
            plan.skipped.append({"command": step.command, "source": step.source, "why": why})
            continue
        if taken[step.kind] >= MAX_STEPS[step.kind]:
            continue
        taken[step.kind] += 1
        plan.steps.append(PlannedStep(step.command, step.kind, step.source))
    order = {"install": 0, "run": 1, "test": 2}
    plan.steps.sort(key=lambda s: order[s.kind])  # stable: manifest order kept within a kind
    return plan
