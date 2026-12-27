"""The shape of demo_script.json: chapters made of shots, each saying what to film.

The recorder, script writer and editor all read this file, so it is kept plain:
every value is a string, number, bool, list or dict, and ``to_dict`` gives the
exact JSON that is written.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

SCRIPT_VERSION = 1
SHOT_KINDS = ("title", "diagram", "code", "terminal")


@dataclass
class Shot:
    """One thing on screen: a title card, a diagram, a code view or a terminal clip."""

    kind: str
    what: str  # one line saying what the viewer sees
    path: str | None = None  # file shown, for code shots
    command: str | None = None  # command typed, for terminal shots
    status: str | None = None  # how the command ended in the run report
    simulated: bool = False  # True when the clip shows predicted, not recorded, output
    seconds: float = 0.0
    step_kind: str | None = None  # install, run or test, as classified by the runner

    def __post_init__(self) -> None:
        if self.kind not in SHOT_KINDS:
            raise ValueError(f"shot kind must be one of {', '.join(SHOT_KINDS)}, got {self.kind!r}")

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Chapter:
    """A part of the demo with one goal, such as "show how it is built"."""

    id: str
    title: str
    goal: str
    priority: int  # 1 is kept first when the demo has to be cut to length
    source: str  # which file the facts came from, e.g. "brief.json"
    shots: list[Shot] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return round(sum(s.seconds for s in self.shots), 1)

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "goal": self.goal,
                "priority": self.priority, "source": self.source,
                "seconds": self.seconds, "shots": [s.to_dict() for s in self.shots]}


@dataclass
class DemoScript:
    project: str
    simulated: bool  # the run did not happen for real, so terminal clips are predictions
    simulated_reason: str | None
    chapters: list[Chapter] = field(default_factory=list)
    dropped: list[dict] = field(default_factory=list)  # what was cut to fit the length

    @property
    def total_seconds(self) -> float:
        return round(sum(c.seconds for c in self.chapters), 1)

    def to_dict(self) -> dict:
        return {"version": SCRIPT_VERSION, "project": self.project,
                "simulated": self.simulated, "simulated_reason": self.simulated_reason,
                "total_seconds": self.total_seconds,
                "chapters": [c.to_dict() for c in self.chapters],
                "dropped": self.dropped}
