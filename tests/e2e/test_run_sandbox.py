"""End to end: the run stage tries a tiny project in the real sandbox image.

Needs Docker and the image (``make sandbox``), so it only runs with SHOWCASE_E2E=1,
as the CI ``sandbox-e2e`` job does. On a Linux runner the job folder belongs to a
uid other than the image's 1000, which is exactly the bind-mount case it checks.
"""

import json
import os

import pytest

from showcase.agents.runner.stage import RUN_REPORT, RunStage
from showcase.core.job import Job

pytestmark = pytest.mark.skipif(os.environ.get("SHOWCASE_E2E") != "1",
                                reason="set SHOWCASE_E2E=1 with Docker and the sandbox image")

PACKAGE = {
    "name": "tiny",
    "version": "1.0.0",
    "scripts": {"start": "node -e \"console.log('hello from the sandbox')\""},
}


def test_tiny_node_project_runs_for_real(tmp_path):
    job = Job.create(str(tmp_path / "tiny"), tmp_path / "jobs")
    repo = job.path / "input" / "repo"
    repo.mkdir(parents=True)
    (repo / "package.json").write_text(json.dumps(PACKAGE), encoding="utf-8")
    ingest = {"source": job.source, "repo_dir": "input/repo", "manifests": ["package.json"],
              "files": ["package.json"], "languages": {}}
    (job.path / "ingest.json").write_text(json.dumps(ingest), encoding="utf-8")
    (job.path / "code_map.json").write_text("{}", encoding="utf-8")

    RunStage(timeout_s=120).run(job)

    report = json.loads((job.path / RUN_REPORT).read_text(encoding="utf-8"))
    print(json.dumps(report, indent=2))  # shown by pytest -s or on failure
    assert report["simulated"] is False, report["reason"]
    assert [s["status"] for s in report["steps"]] == ["ok", "ok"]
    assert "hello from the sandbox" in report["steps"][1]["stdout_tail"]
    assert (repo / "package-lock.json").exists()  # the install step could write here


def test_job_network_is_made_and_removed(tmp_path):
    import subprocess

    job = Job.create(str(tmp_path / "tiny-net"), tmp_path / "jobs")
    repo = job.path / "input" / "repo"
    repo.mkdir(parents=True)
    (repo / "package.json").write_text(json.dumps(PACKAGE), encoding="utf-8")
    ingest = {"source": job.source, "repo_dir": "input/repo", "manifests": ["package.json"],
              "files": ["package.json"], "languages": {}}
    (job.path / "ingest.json").write_text(json.dumps(ingest), encoding="utf-8")
    (job.path / "code_map.json").write_text("{}", encoding="utf-8")

    RunStage(timeout_s=120, network_mode="job").run(job)

    report = json.loads((job.path / RUN_REPORT).read_text(encoding="utf-8"))
    assert report["simulated"] is False, report["reason"]
    assert report["network"].startswith("showcase-tiny-net")
    left = subprocess.run(["docker", "network", "ls", "-q", "--filter",
                           f"name={report['network']}"], capture_output=True, text=True)
    assert left.stdout.strip() == ""
