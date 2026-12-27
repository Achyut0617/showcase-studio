"""The fixed stage order and the stage contract."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Protocol

from showcase.agents.analyzer.schema import BRIEF_SCHEMA
from showcase.agents.analyzer.stage import AnalyzeStage
from showcase.agents.demo.stage import PlanDemoStage
from showcase.agents.docs.writer import WriteDocsStage
from showcase.agents.narration import WriteScriptStage
from showcase.agents.production import EditVideoStage, ReviewStage, VoiceStage, checked_review
from showcase.agents.record.stage import RecordStage
from showcase.agents.release import package
from showcase.agents.runner.stage import RunStage
from showcase.agents.style import ResearchStyleStage
from showcase.core.job import Job
from showcase.core.settings import llm_from_env

STAGE_ORDER: tuple[str, ...] = (
    "analyze",
    "research_style",
    "write_docs",
    "run",
    "plan_demo",
    "record",
    "write_script",
    "voice",
    "edit_video",
    "review",
    "publish",
)

APPROVAL_FILE = "approval.json"


def read_approval(job: Job) -> dict | None:
    """Return a valid local review record. Missing or damaged files grant no approval."""
    try:
        path = job.publish_dir() / APPROVAL_FILE
        if path.is_symlink():
            return None
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            return None
        reviewer = record.get("approved_by")
        stamp = record.get("approved_at")
        if not isinstance(reviewer, str) or not reviewer.strip():
            return None
        if not isinstance(stamp, str) or "T" not in stamp:
            return None
        datetime.fromisoformat(stamp)
        if record.get("review_digest") != checked_review(job):
            return None
    except (OSError, ValueError):
        return None
    return record


class Stage(Protocol):
    name: str

    def run(self, job: Job) -> None: ...


class ApprovalRequired(Exception):
    """Raised by the publish stage until the author has approved the job."""


class StubStage:
    """Placeholder agent: records that it ran. Replaced stage by stage from S1 on."""

    def __init__(self, name: str) -> None:
        self.name = name

    def run(self, job: Job) -> None:
        stamp = datetime.now().isoformat(timespec="seconds")
        (job.path / "logs" / f"{self.name}.log").write_text(
            f"stub: {self.name} ran at {stamp}\n", encoding="utf-8"
        )


class PublishStage:
    """Refuses to run until publish/approval.json contains a valid review record."""

    name = "publish"

    def run(self, job: Job) -> None:
        if read_approval(job) is None:
            raise ApprovalRequired("waiting for approval: run `showcase approve <job>`")
        archive = package(job)
        (job.path / "logs/publish.log").write_text(f"Local release: {archive}\n", "utf-8")


def default_stages(*, personal: bool = False) -> list[Stage]:
    real: dict[str, Stage] = {
        "analyze": AnalyzeStage(llm=llm_from_env(response_schema=BRIEF_SCHEMA)),
        "research_style": ResearchStyleStage(),
        "write_docs": WriteDocsStage(),
        "run": RunStage(),
        "plan_demo": PlanDemoStage(),
        "record": RecordStage(),
        "write_script": WriteScriptStage(),
        "voice": VoiceStage(personal=personal),
        "edit_video": EditVideoStage(),
        "review": ReviewStage(),
        "publish": PublishStage(),
    }
    return [real[n] for n in STAGE_ORDER]
