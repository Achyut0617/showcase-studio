"""Exercise the pilot offline by default and in the real sandbox in sandbox-e2e."""

import json
import os
from pathlib import Path

from showcase.agents.analyzer.stage import AnalyzeStage
from showcase.agents.runner.availability import Readiness
from showcase.agents.runner.stage import RunStage
from showcase.core.job import Job
from showcase.core.llm import FakeLLM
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


def test_short_walkthrough_keeps_the_example_after_a_brief_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOWCASE_DEMO_SECONDS", "55")
    job = Job.create(str(SAMPLE), tmp_path / "jobs")
    example = "Run `npm start` to convert 62500 milliseconds to 00:01:02,500."
    brief = {
        "name": "Caption Clock",
        "one_liner": "A command-line tool for converting milliseconds to SRT timestamps.",
        "problem": "Subtitle editors need a way to quickly convert time values.",
        "audience": "Subtitle editors",
        "how_it_works": ["index.js reads the input and clock.js formats the timestamp."],
        "architecture": [
            {"component": path, "files": [path], "role": role}
            for path, role in (("index.js", "Reads input"), ("clock.js", "Formats the value"),
                               ("test.js", "Checks output"))
        ],
        "tech_stack": ["Node.js"],
        "entry_points": [{"path": "index.js", "what": "Starts the command"}],
        "how_to_run": [example],
        "notable": [],
        "open_questions": [],
    }
    model = FakeLLM([json.dumps({**brief, "how_it_works": ["index.js"]}), json.dumps(brief)])
    overrides = {
        "analyze": AnalyzeStage(llm=model),
        "run": RunStage(ready=lambda image: Readiness(False, "offline test")),
    }
    stages = [overrides.get(stage.name, stage) for stage in default_stages()]
    assert run_job(job, stages, until="write_script") == "stopped"
    assert len(model.prompts) == 2
    narration = (job.path / "narration" / "script.txt").read_text("utf-8")
    assert example in narration
    assert "Simulated." in narration
    assert "00:01:02,500" not in (job.path / "run_report.json").read_text("utf-8")
