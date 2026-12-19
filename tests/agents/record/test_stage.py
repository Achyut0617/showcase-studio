import json

import pytest

from showcase.agents.record.cast import read_cast
from showcase.agents.record.stage import CLIPS_MANIFEST, RecordStage
from showcase.core.job import Job


def plan(simulated=False, shots=None):
    shots = shots or [
        {"kind": "title", "what": "NearbyConnect", "seconds": 3},
        {"kind": "terminal", "what": "start it", "command": "npm start", "seconds": 6,
         "simulated": simulated},
        {"kind": "code", "what": "entry", "path": "app/main.py", "seconds": 5},
    ]
    return {"version": 1, "project": "NearbyConnect", "simulated": simulated,
            "simulated_reason": "Docker is not installed" if simulated else None,
            "total_seconds": 14, "dropped": [],
            "chapters": [{"id": "run", "title": "Run", "goal": "g", "priority": 1,
                          "source": "run_report.json", "seconds": 14, "shots": shots}]}


@pytest.fixture
def job(tmp_path):
    j = Job.create(str(tmp_path / "NearbyConnect"), tmp_path / "jobs")
    repo = j.path / "input" / "repo" / "app"
    repo.mkdir(parents=True)
    (repo / "main.py").write_text("def main():\n    serve()\n")
    (j.path / "ingest.json").write_text(json.dumps({"repo_dir": "input/repo", "files": []}))
    (j.path / "code_map.json").write_text("{}")
    (j.path / "run_report.json").write_text(json.dumps({
        "simulated": False, "steps": [{"command": "npm start", "kind": "run",
                                        "status": "still_running", "exit_code": 124,
                                        "seconds": 30, "stdout_tail": "listening on 3000",
                                        "stderr_tail": ""}]}))
    return j


def save(job, data):
    (job.path / "demo_script.json").write_text(json.dumps(data))


def manifest(job):
    return json.loads((job.path / CLIPS_MANIFEST).read_text())


def test_one_clip_per_terminal_and_code_shot(job):
    save(job, plan())
    RecordStage().run(job)
    m = manifest(job)
    assert [(c["kind"], c["file"]) for c in m["clips"]] == [
        ("terminal", "clips/01-run-02.cast"), ("code", "clips/01-run-03.cast")]
    term = read_cast((job.path / "clips/01-run-02.cast").read_text())
    assert "listening on 3000" in "".join(t for _, t in term.events)
    assert m["clips"][0]["simulated"] is False and m["total_seconds"] == 11
    assert "2 clip(s)" in (job.path / "logs" / "record.log").read_text()


def test_a_simulated_plan_records_labelled_clips(job):
    save(job, plan(simulated=True))
    RecordStage().run(job)
    m = manifest(job)
    assert m["simulated"] is True and m["clips"][0]["simulated"] is True
    text = (job.path / "clips/01-run-02.cast").read_text()
    assert "SIMULATED" in text and "listening" not in text
    assert "labelled simulated" in (job.path / "logs" / "record.log").read_text()


def test_a_command_missing_from_the_run_report_is_simulated(job):
    save(job, plan(shots=[{"kind": "terminal", "what": "w", "command": "make go",
                           "seconds": 5, "simulated": False}]))
    RecordStage().run(job)
    assert manifest(job)["clips"][0]["simulated"] is True
    assert "no such step" in (job.path / "clips/01-run-01.cast").read_text()


def test_a_bad_code_path_is_skipped_with_why_and_old_clips_go(job):
    (job.path / "clips" / "stale.cast").write_text("old")
    save(job, plan(shots=[{"kind": "code", "what": "w", "path": "../../job.json",
                           "seconds": 5}]))
    RecordStage().run(job)
    m = manifest(job)
    assert m["clips"] == [] and "outside the repo" in m["skipped"][0]["why"]
    assert not (job.path / "clips" / "stale.cast").exists()
    assert "[skipped]" in (job.path / "logs" / "record.log").read_text()


def test_needs_a_valid_plan(job):
    with pytest.raises(ValueError, match="run the plan_demo stage"):
        RecordStage().run(job)
    save(job, {"version": 1, "simulated": False, "chapters": []})
    with pytest.raises(ValueError, match="problem"):
        RecordStage().run(job)


def test_typing_speed_comes_from_the_environment(job, monkeypatch):
    save(job, plan())
    monkeypatch.setenv("SHOWCASE_TYPING_CPS", "5")
    RecordStage().run(job)
    slow = read_cast((job.path / "clips/01-run-02.cast").read_text())
    RecordStage(typing_cps=60).run(job)
    fast = read_cast((job.path / "clips/01-run-02.cast").read_text())
    first_output = [t for t, x in slow.events if "listening" in x][0]
    assert first_output > [t for t, x in fast.events if "listening" in x][0]


@pytest.mark.parametrize("raw, msg", [("fast", "a number"), ("100", "5 to 60")])
def test_a_bad_typing_speed_is_refused_with_its_name(monkeypatch, raw, msg):
    monkeypatch.setenv("SHOWCASE_TYPING_CPS", raw)
    with pytest.raises(ValueError, match=f"SHOWCASE_TYPING_CPS must be {msg}"):
        RecordStage()
