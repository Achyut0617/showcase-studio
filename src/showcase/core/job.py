"""The job folder: one per showcase run, shared by every agent through its files."""

from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from showcase.core.source import project_name_from_source

JOB_SUBDIRS = ("input", "clips", "narration", "video", "docs", "publish", "logs")
STATUSES = frozenset({"pending", "running", "done", "failed", "waiting_approval"})
JOB_FILE = "job.json"


class JobError(Exception):
    """A job folder is missing or its job.json cannot be read."""


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Job:
    path: Path
    project_name: str
    source: str
    created_at: str
    stages: dict[str, dict] = field(default_factory=dict)
    voice: str = "espeak-ng"
    preview: str | None = None
    review_digest: str | None = None

    @classmethod
    def create(cls, source: str, jobs_root: Path, now: datetime | None = None) -> Job:
        now = now or datetime.now()
        name = project_name_from_source(source)
        if source.strip() in (".", ".."):
            source = str(Path(source.strip()).resolve())
        base = f"{name}-{now:%Y%m%d-%H%M%S}"
        jobs_root = Path(jobs_root)
        jobs_root.mkdir(parents=True, exist_ok=True)
        path, n = jobs_root / base, 1
        while True:
            try:
                path.mkdir()  # atomic claim: fails if another job took this name
                break
            except FileExistsError:
                n += 1
                path = jobs_root / f"{base}-{n}"
        for sub in JOB_SUBDIRS:
            (path / sub).mkdir()
        job = cls(path, name, source, now.isoformat(timespec="seconds"))
        job.save()
        return job

    @classmethod
    def load(cls, path: Path) -> Job:
        """Load a job from its folder (or from the path of its job.json)."""
        path = Path(path)
        if path.name == JOB_FILE and path.is_file():
            path = path.parent
        file = path / JOB_FILE
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            stages = data.get("stages", {})
            if not isinstance(stages, dict):
                raise ValueError("stages must be an object")
            for name, entry in stages.items():
                seconds = entry.get("seconds", 0)
                if (type(seconds) not in (int, float) or seconds < 0
                        or not math.isfinite(seconds)):
                    raise ValueError(f"stage {name!r} has an invalid duration")
                if entry.get("status") not in STATUSES:
                    raise ValueError(f"stage {name!r} has unknown status {entry.get('status')!r}")
            return cls(
                path=path,
                project_name=data["project_name"],
                source=data["source"],
                created_at=data["created_at"],
                stages=stages,
                voice=data.get("voice", "espeak-ng"),
                preview=data.get("preview"),
                review_digest=data.get("review_digest"),
            )
        except FileNotFoundError as exc:
            raise JobError(f"no {JOB_FILE} found in {path}") from exc
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError, OSError) as exc:
            raise JobError(f"{file} is not a valid {JOB_FILE}: {exc}") from exc

    def save(self) -> None:
        data = asdict(self)
        data.pop("path")
        fd, tmp = tempfile.mkstemp(dir=self.path, prefix=".job-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            os.replace(tmp, self.path / JOB_FILE)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)  # never leave .job-*.tmp litter behind
            raise

    def set_stage(
        self, name: str, status: str, error: str | None = None, seconds: float | None = None
    ) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown stage status {status!r}; expected one of {sorted(STATUSES)}")
        entry = {"status": status, "updated_at": _now_iso()}
        if error is not None:
            entry["error"] = error
        if seconds is not None:
            entry["seconds"] = round(seconds, 2)
        self.stages[name] = entry
        self.save()

    def status_of(self, name: str) -> str:
        return self.stages.get(name, {}).get("status", "pending")

    def reset_from(self, name: str, order: Sequence[str]) -> list[str]:
        """Forget ``name`` and every stage after it in ``order`` so they run again.

        Returns the stages that were reset (those that had any record). Their
        output files stay in place; the stages overwrite them when they re-run.
        """
        if name not in order:
            raise ValueError(f"unknown stage {name!r}; expected one of {', '.join(order)}")
        later = order[list(order).index(name):]
        cleared = [n for n in later if n in self.stages]
        if "edit_video" in later:
            self.preview = None
        if "review" in later:
            self.review_digest = None
        for n in cleared:
            del self.stages[n]
        self.save()
        return cleared

    def publish_dir(self) -> Path:
        path = self.path / "publish"
        if path.resolve() != self.path.resolve() / "publish":
            raise ValueError("Publish folder must be inside the job")
        return path

    def total_seconds(self) -> float:
        """Time spent across every stage that recorded a duration."""
        return round(sum(float(e.get("seconds", 0)) for e in self.stages.values()), 2)

    def next_stage(self, order: Iterable[str]) -> str | None:
        """The first stage in ``order`` that is not done, or None when all are."""
        return next((n for n in order if self.status_of(n) != "done"), None)
