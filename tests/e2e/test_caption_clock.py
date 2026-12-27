"""Exercise the pilot offline by default and in the real sandbox in sandbox-e2e."""

import json
import os
from pathlib import Path

from showcase.agents.runner.availability import Readiness
from showcase.agents.runner.stage import RunStage
from showcase.core.job import Job
from showcase.core.orchestrator import run_job
from showcase.core.stages import default_stages

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "caption-clock"


def test_caption_clock_walkthrough(tmp_path, monkeypatch):
    real = os.environ.get("SHOWCASE_E2E") == "1"
    monkeypatch.setenv("SHOWCASE_DEMO_SECONDS", "55")
    job = Job.create(str(SAMPLE), tmp_path / "jobs")
    stages = default_stages()
    if not real:
        offline = RunStage(ready=lambda image: Readiness(False, "offline test"))
        stages = [offline if stage.name == "run" else stage for stage in stages]
    assert run_job(job, stages, until="write_script") == "stopped"

    report = json.loads((job.path / "run_report.json").read_text("utf-8"))
    assert report["simulated"] == (not real), report["reason"]
    plan = json.loads((job.path / "demo_script.json").read_text("utf-8"))
    assert plan["total_seconds"] <= 55
    commands = [shot["command"] for chapter in plan["chapters"] for shot in chapter["shots"]
                if shot["kind"] == "terminal"]
    assert "npm start" in commands
    clips = json.loads((job.path / "clips.json").read_text("utf-8"))
    terminal = [clip for clip in clips["clips"] if clip["kind"] == "terminal"]
    assert terminal and all(clip["simulated"] == (not real) for clip in terminal)
    replay = "".join((job.path / clip["file"]).read_text("utf-8") for clip in terminal)
    if real:
        assert [(s["kind"], s["status"]) for s in report["steps"]] == [
            ("install", "ok"), ("run", "ok"), ("test", "ok"),
        ]
        assert "00:01:02,500" in report["steps"][1]["stdout_tail"]
        assert "5 checks passed" in report["steps"][2]["stdout_tail"]
        assert "00:01:02,500" in replay
    else:
        assert report["steps"] == []
        assert "SIMULATED" in replay
        assert "00:01:02,500" not in replay
