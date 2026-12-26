import json

import pytest

from showcase import __version__
from showcase.cli import main

pytestmark = pytest.mark.usefixtures("fake_media")


def test_run_creates_job_and_waits(tmp_path, capsys, sample_source):
    code = main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    out = capsys.readouterr().out
    assert code == 0
    assert "waiting_approval" in out
    jobs = list((tmp_path / "jobs").iterdir())
    assert len(jobs) == 1 and jobs[0].name.startswith("nearbyconnect-")


def test_approve_and_resume_finish(tmp_path, capsys, sample_source):
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    assert main(["approve", job_dir]) == 0
    assert main(["resume", job_dir]) == 0
    assert "status: done" in capsys.readouterr().out


def test_status_bad_path_exits_2(tmp_path, capsys):
    code = main(["status", str(tmp_path / "missing")])
    assert code == 2
    assert "job.json" in capsys.readouterr().err


def test_run_bad_source_exits_2(tmp_path, capsys):
    code = main(["run", "   ", "--jobs-dir", str(tmp_path)])
    assert code == 2
    assert "cannot name a project" in capsys.readouterr().err


def test_failed_job_exits_1(tmp_path, monkeypatch, sample_source):
    from showcase import cli
    from showcase.core.stages import StubStage, default_stages

    class Boom(StubStage):
        def run(self, job):
            raise RuntimeError("boom")

    def broken():
        stages = default_stages()
        stages[0] = Boom("analyze")
        return stages

    monkeypatch.setattr(cli, "default_stages", broken)
    assert main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")]) == 1


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_status_shows_source(tmp_path, capsys, sample_source):
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    capsys.readouterr()
    assert main(["status", job_dir]) == 0
    assert f"source: {sample_source}" in capsys.readouterr().out


def test_approve_records_who(tmp_path, sample_source):
    import json

    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = next((tmp_path / "jobs").iterdir())
    assert main(["approve", str(job_dir), "--by", "reviewer"]) == 0
    record = json.loads((job_dir / "publish" / "approval.json").read_text())
    assert record["approved_by"] == "reviewer"


def test_status_shows_stage_durations(tmp_path, capsys, sample_source):
    import re

    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    out = capsys.readouterr().out
    assert re.search(r"analyze\s+done\s+\d+\.\ds", out)


def test_list_shows_where_each_job_stopped(tmp_path, capsys, sample_source):
    jobs = str(tmp_path / "jobs")
    main(["run", sample_source, "--jobs-dir", jobs])
    capsys.readouterr()
    assert main(["list", "--jobs-dir", jobs]) == 0
    out = capsys.readouterr().out
    assert "nearbyconnect-" in out and "publish: waiting_approval" in out


def test_list_json(tmp_path, capsys, sample_source):
    jobs = tmp_path / "jobs"
    main(["run", sample_source, "--jobs-dir", str(jobs)])
    (jobs / "broken").mkdir()
    (jobs / "broken" / "job.json").write_text("{not json")
    capsys.readouterr()
    assert main(["list", "--jobs-dir", str(jobs), "--json"]) == 0
    entries = json.loads(capsys.readouterr().out)
    good = next(e for e in entries if "error" not in e)
    assert good["project"] == "nearbyconnect"
    assert good["next_stage"] == "publish" and good["approved"] is False
    assert good["finished"] is False and good["failed_stages"] == []
    assert any(e["job"].endswith("broken") and "error" in e for e in entries)


def test_list_json_with_no_jobs_is_an_empty_list(tmp_path, capsys):
    assert main(["list", "--jobs-dir", str(tmp_path / "none"), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []


def test_list_empty_dir(tmp_path, capsys):
    assert main(["list", "--jobs-dir", str(tmp_path / "none")]) == 0
    assert "no jobs" in capsys.readouterr().out


def test_docs_command_rewrites_pages(tmp_path, sample_source, capsys):
    from showcase.agents.analyzer.stage import AnalyzeStage
    from showcase.cli import main
    from showcase.core.job import Job

    job = Job.create(sample_source, tmp_path / "jobs")
    AnalyzeStage().run(job)
    assert main(["docs", str(job.path)]) == 0
    assert "wrote README.md, SETUP.md, ARCHITECTURE.md, TUTORIAL.md" in capsys.readouterr().out
    assert (job.path / "docs" / "SETUP.md").exists()


def test_docs_command_before_analyze_is_a_clean_error(tmp_path, sample_source, capsys):
    from showcase.cli import main
    from showcase.core.job import Job

    job = Job.create(sample_source, tmp_path / "jobs")
    assert main(["docs", str(job.path)]) == 2
    assert "ingest.json not found" in capsys.readouterr().err


def test_ctrl_c_exits_130_with_a_resume_hint(tmp_path, monkeypatch, capsys, sample_source):
    from showcase import cli
    from showcase.core.stages import StubStage, default_stages

    class Interrupted(StubStage):
        def run(self, job):
            raise KeyboardInterrupt

    def stages():
        s = default_stages()
        s[0] = Interrupted("analyze")
        return s

    monkeypatch.setattr(cli, "default_stages", stages)
    assert main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")]) == 130
    assert "showcase resume" in capsys.readouterr().err


def test_jobs_dir_defaults_to_env_var(tmp_path, monkeypatch, capsys, sample_source):
    monkeypatch.setenv("SHOWCASE_JOBS_DIR", str(tmp_path / "elsewhere"))
    assert main(["run", sample_source]) == 0
    assert len(list((tmp_path / "elsewhere").iterdir())) == 1
    capsys.readouterr()
    main(["list"])
    assert "nearbyconnect-" in capsys.readouterr().out


def test_status_shows_who_approved(tmp_path, capsys, sample_source):
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    capsys.readouterr()
    main(["status", job_dir])
    assert "approval: not yet approved" in capsys.readouterr().out
    main(["approve", job_dir, "--by", "reviewer"])
    capsys.readouterr()
    main(["status", job_dir])
    assert "approval: approved by reviewer at " in capsys.readouterr().out


def test_status_shows_total_time_and_next_stage(tmp_path, capsys, sample_source):
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    capsys.readouterr()
    assert main(["status", job_dir]) == 0
    out = capsys.readouterr().out
    assert "total: " in out and "next stage: publish" in out


def test_reset_command_reopens_stages(tmp_path, capsys, sample_source):
    from showcase.core.job import Job

    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    main(["approve", job_dir])
    capsys.readouterr()
    assert main(["reset", job_dir, "--from", "write_docs"]) == 0
    out = capsys.readouterr().out
    assert "approval withdrawn" in out and "showcase resume" in out
    job = Job.load(job_dir)
    assert job.status_of("analyze") == "done" and job.status_of("write_docs") == "pending"


def test_reset_rejects_unknown_stage(tmp_path, capsys, sample_source):
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    with pytest.raises(SystemExit):
        main(["reset", job_dir, "--from", "nope"])


def test_run_until_stops_early_and_resume_continues(tmp_path, capsys, sample_source):
    code = main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs"), "--until", "analyze"])
    out = capsys.readouterr().out
    assert code == 0 and "status: stopped" in out and "showcase resume" in out
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    assert main(["resume", job_dir, "--until", "write_docs"]) == 0
    assert "status: stopped" in capsys.readouterr().out
    assert main(["resume", job_dir]) == 0
    assert "waiting_approval" in capsys.readouterr().out


def test_status_json_is_parseable(tmp_path, capsys, sample_source):
    import json

    main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    main(["approve", job_dir, "--by", "reviewer"])
    capsys.readouterr()
    assert main(["status", job_dir, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["project"] == "nearbyconnect"
    assert data["stages"]["analyze"]["status"] == "done"
    assert data["stages"]["publish"]["status"] == "waiting_approval"
    assert data["next_stage"] == "publish"
    assert data["approval"]["approved_by"] == "reviewer"


def test_stages_command_lists_pipeline_in_order(capsys):
    from showcase.core.stages import STAGE_ORDER

    assert main(["stages"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[1] for line in lines] == list(STAGE_ORDER)
    assert "agent" in lines[0]  # analyze is built
    assert all("agent" in line for line in lines[:-1])
    assert "agent" in lines[STAGE_ORDER.index("run")]  # the runner is built
    assert "agent" in lines[STAGE_ORDER.index("plan_demo")]  # so is the demo planner
    assert "agent" in lines[STAGE_ORDER.index("record")]  # and the clip recorder
    assert "gate" in lines[-1]


def test_list_shows_time_and_approval(tmp_path, capsys, sample_source):
    jobs = str(tmp_path / "jobs")
    main(["run", sample_source, "--jobs-dir", jobs])
    job_dir = str(next((tmp_path / "jobs").iterdir()))
    capsys.readouterr()
    main(["list", "--jobs-dir", jobs])
    line = capsys.readouterr().out.strip()
    assert "publish: waiting_approval" in line and line.split()[-1].endswith("s")
    main(["approve", job_dir])
    capsys.readouterr()
    main(["list", "--jobs-dir", jobs])
    assert capsys.readouterr().out.rstrip().endswith("approved")


def test_status_says_whether_the_project_really_ran(tmp_path, capsys, sample_source):
    import json

    jobs = tmp_path / "jobs"
    main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "write_docs"])
    job_dir = next(jobs.iterdir())
    capsys.readouterr()
    main(["status", str(job_dir)])
    assert "run:" not in capsys.readouterr().out  # no report before the run stage

    (job_dir / "run_report.json").write_text(
        json.dumps({"simulated": True, "reason": "docker is not installed"}))
    main(["status", str(job_dir)])
    assert "run: SIMULATED - docker is not installed" in capsys.readouterr().out
    main(["status", str(job_dir), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["run"] == {"simulated": True, "reason": "docker is not installed"}

    (job_dir / "run_report.json").write_text("{broken")
    main(["status", str(job_dir), "--json"])
    assert json.loads(capsys.readouterr().out)["run"]["simulated"] is True


def test_doctor_exit_code_follows_required_checks(capsys, monkeypatch):
    from showcase import cli
    from showcase.core.doctor import Check

    monkeypatch.setattr(cli, "run_checks", lambda: [Check("git", True, "found")])
    assert main(["doctor"]) == 0
    assert "[ok      ] git" in capsys.readouterr().out
    monkeypatch.setattr(cli, "run_checks", lambda: [Check("git", False, "", "install git")])
    assert main(["doctor"]) == 1
    assert "fix: install git" in capsys.readouterr().out


def test_doctor_json(capsys, monkeypatch):
    from showcase import cli
    from showcase.core.doctor import Check

    checks = [Check("git", True, "found"),
              Check("ffmpeg", False, "reads phone audio", "install ffmpeg", required=False)]
    monkeypatch.setattr(cli, "run_checks", lambda: checks)
    assert main(["doctor", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["healthy"] is True
    ffmpeg = data["checks"][1]
    assert ffmpeg["label"] == "optional" and ffmpeg["fix"] == "install ffmpeg"
    monkeypatch.setattr(cli, "run_checks", lambda: [Check("git", False, "", "install git")])
    assert main(["doctor", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["healthy"] is False


def test_default_stages_use_gemini_only_when_a_key_is_set(monkeypatch):
    from showcase.core.gemini import GeminiClient
    from showcase.core.stages import default_stages

    analyze = default_stages()[0]
    assert analyze.name == "analyze" and analyze._llm is None
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert isinstance(default_stages()[0]._llm, GeminiClient)


def test_main_reads_settings_from_dot_env(tmp_path, monkeypatch, capsys):
    from showcase import cli
    from showcase.core import settings

    monkeypatch.setattr(cli, "load_env_file", settings.load_env_file)
    monkeypatch.setenv("SHOWCASE_JOBS_DIR", "")  # so the undo removes what .env sets
    monkeypatch.delenv("SHOWCASE_JOBS_DIR")
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("SHOWCASE_JOBS_DIR=from-dotenv\n")
    assert main(["list"]) == 0
    assert "no jobs in from-dotenv" in capsys.readouterr().out


def test_status_json_says_whether_the_job_finished_or_failed(tmp_path, monkeypatch, capsys,
                                                            sample_source):
    import json

    from showcase import cli
    from showcase.core.stages import StubStage, default_stages

    main(["run", sample_source, "--jobs-dir", str(tmp_path / "ok")])
    ok_dir = str(next((tmp_path / "ok").iterdir()))
    main(["approve", ok_dir])
    main(["resume", ok_dir])
    capsys.readouterr()
    main(["status", ok_dir, "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["finished"] is True and data["failed_stages"] == []

    class Boom(StubStage):
        def run(self, job):
            raise RuntimeError("boom")

    def broken():
        stages = default_stages()
        stages[0] = Boom("analyze")
        return stages

    monkeypatch.setattr(cli, "default_stages", broken)
    main(["run", sample_source, "--jobs-dir", str(tmp_path / "bad")])
    bad_dir = str(next((tmp_path / "bad").iterdir()))
    capsys.readouterr()
    main(["status", bad_dir, "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["finished"] is False and data["failed_stages"] == ["analyze"]


def test_a_failed_run_says_which_stage_stopped_and_how_to_resume(tmp_path, monkeypatch, capsys,
                                                                 sample_source):
    from showcase import cli
    from showcase.core.stages import StubStage, default_stages

    class Boom(StubStage):
        def run(self, job):
            raise RuntimeError("boom")

    def broken():
        stages = default_stages()
        stages[0] = Boom("analyze")
        return stages

    monkeypatch.setattr(cli, "default_stages", broken)
    assert main(["run", sample_source, "--jobs-dir", str(tmp_path / "jobs")]) == 1
    out = capsys.readouterr().out
    assert "status: failed" in out
    assert "next: fix what stopped analyze" in out and "showcase resume" in out


def test_stages_json_lists_each_stage_with_its_kind(capsys):
    import json

    from showcase.core.stages import STAGE_ORDER

    assert main(["stages", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [s["name"] for s in data] == list(STAGE_ORDER)
    assert {s["kind"] for s in data} <= {"agent", "stub", "gate"}
    assert data[-1] == {"name": "publish", "kind": "gate"}


def test_demo_replans_and_checks(tmp_path, capsys, sample_source):
    jobs = tmp_path / "jobs"
    main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "plan_demo"])
    job_dir = next(jobs.iterdir())
    assert (job_dir / "demo_script.json").is_file() and (job_dir / "demo_plan.md").is_file()
    capsys.readouterr()

    assert main(["demo", str(job_dir), "--check"]) == 0
    assert "demo_script.json: ok" in capsys.readouterr().out

    data = json.loads((job_dir / "demo_script.json").read_text())
    data["chapters"][0]["shots"][0]["kind"] = "browser"
    (job_dir / "demo_script.json").write_text(json.dumps(data))
    assert main(["demo", str(job_dir), "--check"]) == 1
    out = capsys.readouterr().out
    assert "kind must be one of" in out and "1 problem(s)" in out

    assert main(["demo", str(job_dir)]) == 0  # re-planning replaces the broken edit
    assert "plan_demo:" in capsys.readouterr().out
    assert main(["demo", str(job_dir), "--check"]) == 0


def test_a_run_until_record_writes_clips(tmp_path, sample_source):
    jobs = tmp_path / "jobs"
    assert main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "record"]) == 0
    job_dir = next(jobs.iterdir())
    clips = json.loads((job_dir / "clips.json").read_text())
    assert clips["clips"] and all((job_dir / c["file"]).is_file() for c in clips["clips"])
    # no sandbox here, so every terminal clip says it is simulated
    assert all(c["simulated"] for c in clips["clips"] if c["kind"] == "terminal")
    assert "record:" in (job_dir / "logs" / "record.log").read_text()


def test_record_rerecords_and_checks(tmp_path, capsys, sample_source):
    jobs = tmp_path / "jobs"
    main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "plan_demo"])
    job_dir = next(jobs.iterdir())
    capsys.readouterr()

    assert main(["record", str(job_dir), "--check"]) == 1  # nothing recorded yet
    assert "record the clips first" in capsys.readouterr().out
    assert main(["record", str(job_dir)]) == 0
    assert "record:" in capsys.readouterr().out
    assert main(["record", str(job_dir), "--check"]) == 0
    assert "clips.json: ok" in capsys.readouterr().out


def test_demo_check_without_a_plan(tmp_path, capsys, sample_source):
    jobs = tmp_path / "jobs"
    main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "analyze"])
    job_dir = next(jobs.iterdir())
    assert main(["demo", str(job_dir), "--check"]) == 2
    assert "no demo_script.json yet" in capsys.readouterr().err


@pytest.mark.parametrize("raw", [
    "{broken",
    "[]",
    "{}",
    '{"approved_by":"  ","approved_at":"2026-12-21T10:00:00"}',
    '{"approved_by":"reviewer","approved_at":"bad date"}',
])
def test_damaged_approval_blocks_publish_until_reapproved(tmp_path, sample_source, capsys, raw):
    from showcase.core.job import Job
    from showcase.core.orchestrator import run_job
    from showcase.core.stages import PublishStage, default_stages

    job = Job.create(sample_source, tmp_path)
    path = str(job.path)
    (job.path / "publish" / "approval.json").write_text(raw, encoding="utf-8")
    assert run_job(job, default_stages(), until="review") == "stopped"
    stages = [PublishStage()]
    assert run_job(job, stages) == "waiting_approval"
    assert not (job.path / "logs" / "publish.log").exists()
    assert main(["status", path]) == 0
    assert "approval: not approved" in capsys.readouterr().out
    assert main(["status", path, "--json"]) == 0
    assert "error" in json.loads(capsys.readouterr().out)["approval"]
    assert main(["list", "--jobs-dir", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["approved"] is False
    assert main(["approve", path, "--by", "reviewer"]) == 0
    assert run_job(job, stages) == "done"


def test_list_keeps_healthy_jobs_when_one_duration_is_invalid(tmp_path, sample_source, capsys):
    from showcase.core.job import Job

    good = Job.create(sample_source, tmp_path)
    bad = Job.create(sample_source, tmp_path)
    bad.stages["run"] = {"status": "done", "seconds": "unknown"}
    bad.save()
    assert main(["list", "--jobs-dir", str(tmp_path), "--json"]) == 0
    rows = {row["job"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows[str(good.path)]["total_seconds"] == 0
    assert "invalid duration" in rows[str(bad.path)]["error"]


def test_invalid_simulation_flag_cannot_claim_a_real_run(tmp_path, sample_source, capsys):
    from showcase.core.job import Job

    job = Job.create(sample_source, tmp_path)
    job.set_stage("run", "done")
    (job.path / "run_report.json").write_text(
        '{"simulated":null,"reason":"ok"}', encoding="utf-8"
    )
    assert main(["status", str(job.path), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)["run"]
    assert report["simulated"] is True
    assert "unreadable" in report["reason"]
