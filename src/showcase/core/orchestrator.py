"""The fixed backbone: runs stages in order, resumes, and stops at the approval gate."""

from __future__ import annotations

import json
import tempfile
import time
from datetime import datetime
from pathlib import Path

from showcase.agents.production import checked_review
from showcase.core.job import Job
from showcase.core.stages import APPROVAL_FILE, STAGE_ORDER, ApprovalRequired, Stage


def run_job(job: Job, stages: list[Stage], until: str | None = None) -> str:
    """Run every stage not yet done.

    With ``until`` set, stop once that stage is done and return "stopped" if
    later stages remain. Otherwise returns "done", "failed" or "waiting_approval".
    """
    names = [s.name for s in stages]
    if until is not None and until not in names:
        raise ValueError(f"unknown stage {until!r}; expected one of {', '.join(names)}")
    for stage in stages:
        if job.status_of(stage.name) == "done":
            if stage.name == until and stage is not stages[-1]:
                return "stopped"
            continue
        job.set_stage(stage.name, "running")
        started = time.monotonic()
        try:
            stage.run(job)
        except ApprovalRequired:
            job.set_stage(stage.name, "waiting_approval")
            return "waiting_approval"
        except KeyboardInterrupt:  # Ctrl-C: don't leave the stage stuck at "running"
            job.set_stage(
                stage.name, "failed", error="interrupted", seconds=time.monotonic() - started
            )
            raise
        except Exception as exc:  # any agent failure stops the job, resumable later
            job.set_stage(
                stage.name, "failed", error=str(exc), seconds=time.monotonic() - started
            )
            return "failed"
        job.set_stage(stage.name, "done", seconds=time.monotonic() - started)
        if stage.name == until and stage is not stages[-1]:
            return "stopped"
    return "done"


def approve(job: Job, by: str = "achyut") -> None:
    """Record the author's approval so the publish stage may run."""
    by = by.strip()
    if not by:
        raise ValueError("approve needs a reviewer name (--by)")
    record = {
        "approved_by": by, "approved_at": datetime.now().isoformat(timespec="seconds"),
        "review_digest": checked_review(job),
    }
    approval = job.publish_dir() / APPROVAL_FILE
    approval.parent.mkdir(exist_ok=True)  # an old or hand-made job may lack publish/
    with tempfile.TemporaryDirectory(dir=approval.parent) as tmp:
        candidate = Path(tmp) / APPROVAL_FILE
        candidate.write_text(json.dumps(record, indent=2), encoding="utf-8")
        candidate.replace(approval)


def reset(job: Job, from_stage: str) -> tuple[list[str], bool]:
    """Re-open ``from_stage`` and everything after it.

    Any approval is withdrawn as well: the output it approved is about to be
    regenerated, so it has to be reviewed again before it can be published.
    Returns the stages that were reset and whether an approval was removed.
    """
    cleared = job.reset_from(from_stage, STAGE_ORDER)
    approval = job.publish_dir() / APPROVAL_FILE
    withdrawn = approval.is_file()
    approval.unlink(missing_ok=True)
    return cleared, withdrawn
