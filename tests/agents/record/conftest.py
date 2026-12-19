import json

import pytest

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
