import json

import pytest

from showcase.agents.runner.availability import Readiness
from showcase.agents.runner.execute import StepResult
from showcase.agents.runner.stage import RUN_REPORT, RunStage
from showcase.core.job import Job


@pytest.fixture
def job(tmp_path):
    j = Job.create(str(tmp_path / "NearbyConnect"), tmp_path / "jobs")
    return j


def give_project(job, files: dict[str, str]):
    repo = job.path / "input" / "repo"
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    ingest = {"source": job.source, "repo_dir": "input/repo", "manifests": sorted(files),
              "files": [], "languages": {}}
    (job.path / "ingest.json").write_text(json.dumps(ingest))
    (job.path / "code_map.json").write_text("{}")


def ready(_image):
    return Readiness(True, "ready")


def scripted(statuses: dict[str, str]):
    calls = []

    def step_runner(step, input_dir, image, limits, timeout_s):
        calls.append(step.command)
        status = statuses.get(step.kind, "ok")
        return StepResult(step.command, step.kind, status, 0, 1.5, "out", "")

    step_runner.calls = calls
    return step_runner


def report(job):
    return json.loads((job.path / RUN_REPORT).read_text())


GO = {"go.mod": "module x\n"}


def test_no_docker_means_simulated_with_a_fix(job):
    give_project(job, GO)
    RunStage(ready=lambda _i: Readiness(False, "docker is not installed", "install Docker"),
             step_runner=scripted({})).run(job)
    r = report(job)
    assert r["simulated"] is True and "docker is not installed" in r["reason"]
    assert r["fix"] == "install Docker" and r["steps"] == []
    assert "SIMULATED" in (job.path / "logs" / "run.log").read_text()


def test_project_that_starts_is_real(job):
    give_project(job, GO)
    RunStage(ready=ready, step_runner=scripted({"run": "still_running"})).run(job)
    r = report(job)
    assert r["simulated"] is False
    assert [s["command"] for s in r["steps"]] == ["go mod download", "go run ."]
    assert r["total_seconds"] == 3.0


def test_failed_install_skips_the_rest(job):
    give_project(job, GO)
    runner = scripted({"install": "failed"})
    RunStage(ready=ready, step_runner=runner).run(job)
    r = report(job)
    assert runner.calls == ["go mod download"]
    assert r["steps"][1]["status"] == "skipped"
    assert r["simulated"] is True and "install" in r["reason"]


def test_failed_run_is_simulated(job):
    give_project(job, GO)
    RunStage(ready=ready, step_runner=scripted({"run": "failed"})).run(job)
    assert report(job)["simulated"] is True


def test_nothing_to_run(job):
    give_project(job, {})
    RunStage(ready=ready, step_runner=scripted({})).run(job)
    r = report(job)
    assert r["simulated"] is True and "no manifest" in r["reason"]


def test_image_and_timeout_come_from_the_environment(job, monkeypatch):
    monkeypatch.setenv("SHOWCASE_SANDBOX_IMAGE", "my-sandbox:1")
    monkeypatch.setenv("SHOWCASE_RUN_TIMEOUT", "42")
    seen = {}

    def step_runner(step, input_dir, image, limits, timeout_s):
        seen.update(image=image, timeout=timeout_s)
        return StepResult(step.command, step.kind, "ok", 0, 0.1, "", "")

    give_project(job, GO)
    RunStage(ready=ready, step_runner=step_runner).run(job)
    assert seen == {"image": "my-sandbox:1", "timeout": 42}
    assert report(job)["image"] == "my-sandbox:1"


def test_report_names_the_container_user(job, monkeypatch):
    give_project(job, GO)
    monkeypatch.setattr("showcase.agents.runner.stage.sandbox_user", lambda _p: "1001:121")
    seen = []

    def step_runner(step, input_dir, image, limits, timeout_s):
        seen.append(limits.user)
        return StepResult(step.command, step.kind, "ok", 0, 1.0, "", "")

    RunStage(ready=ready, step_runner=step_runner).run(job)
    assert report(job)["user"] == "1001:121"
    assert set(seen) == {"1001:121"}


def test_limits_given_to_the_stage_keep_their_user(job):
    from showcase.agents.runner.sandbox import SandboxLimits
    give_project(job, GO)
    RunStage(ready=ready, step_runner=scripted({}),
             limits=SandboxLimits(user="runner")).run(job)
    assert report(job)["user"] == "runner"


def fake_network(name="showcase-test"):
    used = []

    from contextlib import contextmanager

    @contextmanager
    def network(job_name):
        used.append(job_name)
        yield name

    network.used = used
    return network


def test_default_network_is_none(job, monkeypatch):
    monkeypatch.delenv("SHOWCASE_RUN_NETWORK", raising=False)
    give_project(job, GO)
    net = fake_network()
    RunStage(ready=ready, step_runner=scripted({}), network=net).run(job)
    assert report(job)["network"] == "none" and net.used == []


def test_job_network_is_shared_by_the_steps(job):
    give_project(job, GO)
    net, seen = fake_network("showcase-nc"), []

    def step_runner(step, input_dir, image, limits, timeout_s):
        seen.append(limits.network_name)
        return StepResult(step.command, step.kind, "ok", 0, 1.0, "", "")

    RunStage(ready=ready, step_runner=step_runner, network_mode="job", network=net).run(job)
    assert report(job)["network"] == "showcase-nc"
    assert net.used == [job.path.name] and set(seen) == {"showcase-nc"}


def test_job_network_falls_back_to_none(job):
    give_project(job, GO)
    RunStage(ready=ready, step_runner=scripted({}), network_mode="job",
             network=fake_network(None)).run(job)
    assert report(job)["network"] == "none"


def test_unknown_network_mode_is_refused():
    with pytest.raises(ValueError, match="none or job"):
        RunStage(network_mode="host")


@pytest.mark.parametrize("raw", ["5m", "0", "-3", "99999"])
def test_bad_run_timeout_is_refused_clearly(monkeypatch, raw):
    monkeypatch.setenv("SHOWCASE_RUN_TIMEOUT", raw)
    with pytest.raises(ValueError, match="SHOWCASE_RUN_TIMEOUT"):
        RunStage()


def test_run_timeout_from_env(monkeypatch):
    monkeypatch.setenv("SHOWCASE_RUN_TIMEOUT", " 120 ")
    assert RunStage()._timeout_s == 120
