"""Plan a walkthrough from the code map and optional local preview reports."""

import json
import os
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from showcase.agents.demo.script import SHOT_KINDS, DemoScript
from showcase.agents.demo.timing import CODE_SECONDS, DIAGRAM_SECONDS, TITLE_MAX, TITLE_MIN
from showcase.agents.preview_bundle import load_review
from showcase.agents.preview_review import review_shots
from showcase.core.job import Job

PROFILE = "style.json"
GUIDE = "style_guide.md"
_HOLD_MIN, _HOLD_MAX = 5, 15
_LEADS = ("run", "architecture", "entry")


@dataclass(frozen=True)
class Style:
    lead: str
    code_seconds: float
    diagram_seconds: float
    title_min: float

    def __post_init__(self):
        if self.lead not in _LEADS:
            raise ValueError("Unknown lead chapter")
        for seconds, low, high in (
            (self.code_seconds, _HOLD_MIN, _HOLD_MAX),
            (self.diagram_seconds, _HOLD_MIN, _HOLD_MAX),
            (self.title_min, TITLE_MIN, TITLE_MAX),
        ):
            if type(seconds) not in (int, float) or not low <= seconds <= high:
                raise ValueError(f"Shot timing must be between {low} and {high} seconds")


def _references() -> tuple[Counter, dict[str, list[float]]]:
    """Only retain opening shot counts and durations. Never reuse reference text."""
    openings = Counter()
    durations = {kind: [] for kind in SHOT_KINDS}
    raw = os.environ.get("SHOWCASE_STYLE_REFERENCE", "")
    for item in raw.split(os.pathsep):
        if not item.strip():
            continue
        path = Path(item.strip()).expanduser()
        folder = path.parent if path.name == "review.json" else path
        try:
            shots = review_shots(load_review(folder))
            first = next((s["kind"] for s in shots if s["kind"] != "title"), "title")
            openings[first] += 1
            for shot in shots:
                if shot["kind"] not in durations:
                    raise ValueError("Unknown reference shot kind")
                durations[shot["kind"]].append(shot["seconds"])
        except (OSError, ValueError) as exc:
            raise ValueError(f"SHOWCASE_STYLE_REFERENCE requires a valid preview: {exc}") from exc
    return openings, durations


def _pace(samples: list[float], default: float, low=_HOLD_MIN, high=_HOLD_MAX) -> float:
    return round(max(low, min(high, median(samples))), 1) if samples else default


class ResearchStyleStage:
    name = "research_style"

    def run(self, job: Job) -> None:
        path = job.path / "code_map.json"
        summary = json.loads(path.read_text("utf-8")).get("summary", {}) if path.is_file() else {}
        edges = summary.get("dependency_edges", 0)
        entries = len(summary.get("entry_points", []))
        openings, durations = _references()
        lead = "architecture" if edges else "entry" if entries else "run"
        # A tie keeps the recommendation from the current repository.
        leaders = [k for k, n in openings.items() if n == max(openings.values())]
        if len(leaders) == 1:
            lead = {"terminal": "run", "diagram": "architecture",
                    "code": "entry" if entries else "architecture"}.get(leaders[0], lead)
        style = Style(
            lead=lead,
            code_seconds=_pace(durations["code"], CODE_SECONDS),
            diagram_seconds=_pace(durations["diagram"], DIAGRAM_SECONDS),
            title_min=_pace(durations["title"], TITLE_MIN, TITLE_MIN, TITLE_MAX),
        )
        lines = [
            "# Walkthrough style", "",
            f"After the introduction, lead with the `{lead}` chapter if available. "
            "Keep it ahead of supporting detail when cutting for length.", "",
            f"The code map shows {edges} internal imports and {entries} entry points.",
            f"Compared {openings.total()} local previews by their first non-title shot.",
            "",
            "| Shot | Openings | Samples | Planned duration |",
            "| --- | ---: | ---: | --- |",
        ]
        targets = {"code": f"{style.code_seconds:g}s", "diagram": f"{style.diagram_seconds:g}s",
                   "title": f"At least {style.title_min:g}s", "terminal": "Use run timing"}
        for kind, target in targets.items():
            lines.append(f"| {kind} | {openings[kind]} | {len(durations[kind])} | {target} |")
        lines += ["", "Use median reference timings within reading limits. "
                  "Keep the planner defaults where there are no examples. "
                  "Label all simulated output on screen.", ""]
        (job.path / PROFILE).write_text(json.dumps(asdict(style), indent=2), "utf-8")
        (job.path / GUIDE).write_text("\n".join(lines), "utf-8")
        log = f"Lead with {lead}. Used {openings.total()} reference previews. See {GUIDE}.\n"
        (job.path / "logs" / "research_style.log").write_text(log, "utf-8")


def apply_style(root: Path, script: DemoScript) -> None:
    """Apply the saved profile before fitting the plan to the time budget."""
    path = root / PROFILE
    if not path.exists():  # Earlier jobs and standalone planning use the original defaults.
        return
    try:
        style = Style(**json.loads(path.read_text("utf-8")))
    except (TypeError, ValueError, OSError) as exc:
        raise ValueError(f"Invalid {PROFILE}, re-run research_style: {exc}") from exc
    lead = next((c for c in script.chapters if c.id == style.lead), None)
    if lead:
        script.chapters.remove(lead)
        script.chapters.insert(1, lead)
        for chapter in script.chapters:
            if chapter is lead:
                chapter.priority = 2
            elif chapter.id != "intro":
                chapter.priority += 1
    for chapter in script.chapters:
        for shot in chapter.shots:
            if shot.kind == "code":
                shot.seconds = style.code_seconds
            elif shot.kind == "diagram":
                shot.seconds = style.diagram_seconds
            elif shot.kind == "title":
                shot.seconds = max(shot.seconds, style.title_min)
