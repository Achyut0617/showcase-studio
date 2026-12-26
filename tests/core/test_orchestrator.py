import json
from datetime import datetime

import pytest

from showcase.core.job import Job
from showcase.core.orchestrator import approve, reset, run_job
from showcase.core.stages import STAGE_ORDER, StubStage, default_stages

pytestmark = pytest.mark.usefixtures("fake_media")


@pytest.fixture
def make_job(sample_source):
    def _make(tmp_path):
        return Job.create(sample_source, tmp_path / "jobs", now=datetime(2026, 11, 30, 9, 0, 0))

    return _make


def test_stage_order_is_fixed():
    assert STAGE_ORDER == (
        "analyze", "research_style", "write_docs", "run", "plan_demo", "record",
        "write_script", "voice", "edit_video", "review", "publish",
    )


def test_full_run_waits_for_approval(tmp_path, make_job):
    job = make_job(tmp_path)
    assert run_job(job, default_stages()) == "waiting_approval"
    for name in STAGE_ORDER[:-1]:
        assert job.status_of(name) == "done"
        assert (job.path / "logs" / f"{name}.log").exists()
    assert job.status_of("publish") == "waiting_approval"
    assert Job.load(job.path).status_of("publish") == "waiting_approval"


def test_approve_then_resume_finishes(tmp_path, make_job):
    job = make_job(tmp_path)
    run_job(job, default_stages())
    approve(job)
    approval = json.loads((job.path / "publish" / "approval.json").read_text())
    assert approval["approved_by"] == "achyut"
    assert "approved_at" in approval
    assert run_job(Job.load(job.path), default_stages()) == "done"


class Boom(StubStage):
    def run(self, job):
        raise RuntimeError("boom")


def test_failure_stops_and_records_error(tmp_path, make_job):
    job = make_job(tmp_path)
    stages = default_stages()
    stages[3] = Boom("run")
    assert run_job(job, stages) == "failed"
    assert job.stages["run"]["status"] == "failed"
    assert job.stages["run"]["error"] == "boom"
    for name in STAGE_ORDER[4:]:
        assert job.status_of(name) == "pending"


def test_resume_skips_done_and_reruns_running(tmp_path, make_job):
    job = make_job(tmp_path)
    job.set_stage("analyze", "done")
    job.set_stage("research_style", "running")  # simulates a crash mid-stage
    run_job(job, default_stages())
    assert not (job.path / "logs" / "analyze.log").exists()  # skipped
    assert (job.path / "logs" / "research_style.log").exists()  # re-run
    assert job.status_of("research_style") == "done"


def test_finished_stages_record_duration(tmp_path, make_job):
    job = make_job(tmp_path)
    run_job(job, [StubStage("analyze")])
    seconds = job.stages["analyze"]["seconds"]
    assert isinstance(seconds, float) and seconds >= 0


def test_default_pipeline_writes_docs(tmp_path, sample_source):
    from showcase.agents.docs.writer import WriteDocsStage
    from showcase.core.job import Job
    from showcase.core.orchestrator import run_job
    from showcase.core.stages import default_stages

    stages = default_stages()
    assert any(isinstance(s, WriteDocsStage) for s in stages)
    job = Job.create(sample_source, tmp_path / "jobs")
    assert run_job(job, stages) == "waiting_approval"
    assert job.status_of("write_docs") == "done"
    assert (job.path / "docs" / "README.md").exists()


def test_ctrl_c_marks_the_stage_failed_and_reraises(tmp_path, make_job):
    job = make_job(tmp_path)

    class Interrupted(StubStage):
        def run(self, job):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_job(job, [Interrupted("analyze")])
    reloaded = Job.load(job.path)
    assert reloaded.status_of("analyze") == "failed"
    assert reloaded.stages["analyze"]["error"] == "interrupted"


def test_approve_rejects_a_blank_reviewer(tmp_path, make_job):
    job = make_job(tmp_path)
    with pytest.raises(ValueError):
        approve(job, by="   ")
    assert not (job.path / "publish" / "approval.json").exists()


def test_approve_recreates_a_missing_publish_folder(tmp_path, make_job):
    job = make_job(tmp_path)
    assert run_job(job, default_stages(), until="review") == "stopped"
    (job.path / "publish").rmdir()
    approve(job, by="achyut")
    record = json.loads((job.path / "publish" / "approval.json").read_text())
    assert record["approved_by"] == "achyut"


def test_reset_withdraws_approval_and_reruns(tmp_path, make_job):
    job = make_job(tmp_path)
    run_job(job, default_stages())
    approve(job)
    assert run_job(job, default_stages()) == "done"
    cleared, withdrawn = reset(job, "write_docs")
    assert cleared[0] == "write_docs" and cleared[-1] == "publish"
    assert withdrawn
    assert job.status_of("analyze") == "done"
    assert run_job(job, default_stages()) == "waiting_approval"


def test_reset_without_approval_reports_none_withdrawn(tmp_path, make_job):
    job = make_job(tmp_path)
    run_job(job, default_stages())
    assert reset(job, "analyze")[1] is False


def test_until_stops_after_the_named_stage(tmp_path, make_job):
    job = make_job(tmp_path)
    assert run_job(job, default_stages(), until="write_docs") == "stopped"
    assert job.status_of("write_docs") == "done"
    assert job.status_of("run") == "pending"
    assert run_job(job, default_stages(), until="write_docs") == "stopped"  # already there
    assert run_job(job, default_stages()) == "waiting_approval"


def test_until_unknown_stage_raises_before_running(tmp_path, make_job):
    job = make_job(tmp_path)
    with pytest.raises(ValueError, match="unknown stage"):
        run_job(job, default_stages(), until="nope")
    assert job.stages == {}


def test_default_pipeline_writes_a_run_report(tmp_path, sample_source):
    import json

    from showcase.agents.runner.availability import Readiness
    from showcase.agents.runner.stage import RUN_REPORT, RunStage
    from showcase.core.job import Job
    from showcase.core.orchestrator import run_job
    from showcase.core.stages import default_stages

    stages = [RunStage(ready=lambda _i: Readiness(False, "docker is not installed"))
              if s.name == "run" else s for s in default_stages()]
    job = Job.create(sample_source, tmp_path / "jobs")
    assert run_job(job, stages) == "waiting_approval"
    assert job.status_of("run") == "done"
    report = json.loads((job.path / RUN_REPORT).read_text())
    assert report["simulated"] is True  # the sample has no manifest to run
