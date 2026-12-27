import json

import pytest

from showcase.agents.demo.stage import DEMO_SCRIPT, PlanDemoStage
from showcase.core.job import Job

from .conftest import BRIEF


@pytest.fixture
def job(tmp_path):
    j = Job.create(str(tmp_path / "NearbyConnect"), tmp_path / "jobs")
    repo = j.path / "input" / "repo"
    for rel in ("app/main.py", "app/api.py", "app/match.py"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("x = 1\n", encoding="utf-8")
    ingest = {"source": j.source, "repo_dir": "input/repo",
              "files": [{"path": p} for p in ("app/main.py", "app/api.py", "app/match.py")]}
    (j.path / "ingest.json").write_text(json.dumps(ingest))
    (j.path / "code_map.json").write_text("{}")
    (j.path / "brief.json").write_text(json.dumps(BRIEF))
    return j


def written(job):
    return json.loads((job.path / DEMO_SCRIPT).read_text())


def test_writes_a_timed_plan_and_a_log(job):
    (job.path / "run_report.json").write_text(json.dumps({
        "simulated": False, "reason": "it started",
        "steps": [{"command": "npm start", "kind": "run", "status": "ok", "seconds": 6}],
        "plan": {"steps": []}}))
    PlanDemoStage(max_seconds=300).run(job)
    data = written(job)
    assert [c["id"] for c in data["chapters"]] == [
        "intro", "run", "architecture", "entry", "notable", "outro"]
    assert data["simulated"] is False and data["total_seconds"] > 0
    log = (job.path / "logs" / "plan_demo.log").read_text()
    assert "6 chapters" in log and "real run" in log
    assert (job.path / "demo_plan.md").read_text().startswith("# Demo plan: NearbyConnect")


def test_a_short_budget_cuts_and_logs_the_cuts(job):
    PlanDemoStage(max_seconds=15).run(job)
    data = written(job)
    assert data["total_seconds"] <= 15 and data["dropped"]
    assert data["simulated"] is True
    log = (job.path / "logs" / "plan_demo.log").read_text()
    assert "[cut]" in log and "labelled simulated" in log


def test_needs_the_analysis(tmp_path):
    j = Job.create(str(tmp_path / "X"), tmp_path / "jobs")
    with pytest.raises(Exception, match="ingest.json not found"):
        PlanDemoStage(max_seconds=60).run(j)


@pytest.mark.parametrize("raw, msg", [("abc", "whole seconds"), ("5", "15 to 600")])
def test_bad_length_setting_is_refused_by_name(monkeypatch, raw, msg):
    monkeypatch.setenv("SHOWCASE_DEMO_SECONDS", raw)
    with pytest.raises(ValueError, match=f"SHOWCASE_DEMO_SECONDS.*{msg}"):
        PlanDemoStage()


def test_length_setting_is_read(monkeypatch, job):
    monkeypatch.setenv("SHOWCASE_DEMO_SECONDS", "20")
    PlanDemoStage().run(job)
    assert written(job)["total_seconds"] <= 20


def test_short_architecture_led_preview_keeps_the_simulated_start(job):
    (job.path / "style.json").write_text(json.dumps({
        "lead": "architecture", "code_seconds": 10, "diagram_seconds": 8, "title_min": 3}))
    (job.path / "run_report.json").write_text(json.dumps({
        "simulated": True, "reason": "Docker offline",
        "plan": {"steps": [{"command": "npm install", "kind": "install"},
                           {"command": "npm start", "kind": "run"},
                           {"command": "npm test", "kind": "test"}]}}))
    # Only enough room for title, first code shot and start.
    PlanDemoStage(max_seconds=25).run(job)
    plan = written(job)
    assert plan["total_seconds"] == 25
    assert [chapter["id"] for chapter in plan["chapters"]] == ["intro", "architecture", "run"]
    start, = plan["chapters"][-1]["shots"]
    assert start["command"] == "npm start"
    assert start["simulated"] and start["status"] == "not_run"
    assert "Docker offline" in (job.path / "demo_plan.md").read_text(encoding="utf-8")
